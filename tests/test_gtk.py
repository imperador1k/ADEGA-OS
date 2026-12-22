"""Opt-in, isolated Xvfb only. Never opens a real entertainment application."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ISOLATED = os.environ.get('ADEGA_TEST_XVFB') == '1'
if ISOLATED:
    import launcher as L
    from gi.repository import Gdk, GLib, Gtk
    import kiosk_remote
    from backend.core_v2.identity import ApiError
    from backend.core_v2.kiosk_bridge import KioskAdapter, KioskAgent


@unittest.skipUnless(ISOLATED, 'requires scripts/test-x11.sh')
class ScreenTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.available = patch.object(L, 'installed', return_value=dict.fromkeys(L.APPS, True))
        self.available.start()
        self.addCleanup(self.available.stop)
        with patch.dict(os.environ, ADEGA_AMBIENT_MINUTES='5'):
            self.w = w = L.AdegaLauncher()
        self.addCleanup(w.destroy)
        w.log_dir = self.directory
        w.show_all()
        w.focus_card()
        self.wait(lambda: w.is_active() and w.available)

    def wait(self, condition, timeout=5):
        until = time.monotonic() + timeout
        while not condition():
            if time.monotonic() > until:
                self.fail('Timed out waiting for GTK event')
            Gtk.main_iteration_do(False)
            time.sleep(.003)

    def key(self, code):
        self.assertTrue(self.w.on_key(self.w, SimpleNamespace(keyval=code)))

    def test_missing_assets_are_optional(self):
        from adega_ui import theme
        with patch.object(theme, 'ASSETS', self.directory):
            self.assertIsNone(theme.picture('missing', 80, '#ffffff'))
            self.assertNotIn(b'url(', theme.stylesheet(1))

    def test_process_ends_before_window(self):
        w = self.w
        child = Mock(returncode=1)
        child.poll.return_value = 1
        tracker = L.WindowTracker({1}, time.monotonic() - 10)
        tracker.empty_since = time.monotonic() - 8
        w.origin = w.tiles[0]
        w.active_app = 'Kodi', child, tracker
        w.show_return_bar()
        with patch.object(L, 'list_windows', return_value={1}):
            w.monitor_app()
            self.wait(lambda: w.modal)
        self.assertIsNone(w.active_app)
        self.assertFalse(w.return_bar.get_visible())
        w.modal.response(Gtk.ResponseType.CANCEL)

    def test_idle_only_when_free_and_first_key_consumed(self):
        w = self.w
        w.ambient.last -= 360
        w.tick()
        self.assertTrue(w.ambient.frame.get_visible())
        with patch.object(L, 'start_process') as spawn:
            self.key(Gdk.KEY_Return)
            spawn.assert_not_called()
        self.assertFalse(w.ambient.frame.get_visible())
        w.request_maintenance()
        w.ambient.last -= 360
        w.tick()
        self.assertFalse(w.ambient.frame.get_visible())
        w.modal.response(Gtk.ResponseType.CANCEL)

    def test_focus_and_boundaries(self):
        w = self.w
        self.key(Gdk.KEY_Right)
        self.key(Gdk.KEY_Down)
        self.assertIs(w.get_focus(), w.tiles[5])
        self.key(Gdk.KEY_Down)
        self.assertIs(w.get_focus(), w.gear)
        self.key(Gdk.KEY_Up)
        self.assertIs(w.get_focus(), w.tiles[5])
        self.key(Gdk.KEY_Up)
        self.key(Gdk.KEY_Up)
        self.key(Gdk.KEY_Right)
        self.key(Gdk.KEY_Return)
        self.assertEqual(w.page, 'Television')
        self.assertIs(w.get_focus(), w.tiles[0])
        self.key(Gdk.KEY_1)
        self.assertIs(w.get_focus(), w.tiles[1])
        self.key(Gdk.KEY_F11)
        self.key(Gdk.KEY_Escape)
        self.assertFalse(w.maintenance_requested)

    def test_dialog_and_unavailable(self):
        w = self.w
        w.gear.grab_focus()
        w.request_maintenance()
        self.assertEqual(w.modal.get_focus().get_label(), 'Cancelar')
        w.modal.response(Gtk.ResponseType.CANCEL)
        self.assertFalse(w.maintenance_requested)
        self.assertIs(w.get_focus(), w.gear)
        w.availability({'kodi': False})
        with patch.object(L, 'start_process') as spawn:
            w.tiles[0].clicked()
            self.assertIn('indisponível', w.modal.get_title())
            w.modal.response(Gtk.ResponseType.CANCEL)
            self.assertIsNone(w.launch(None, 'Kodi', ['other']))
            spawn.assert_not_called()

    def test_failed_spawn_unblocks_controls(self):
        w = self.w
        with patch.object(L, 'start_process', side_effect=OSError('simulated')):
            w.tiles[0].clicked()
            self.wait(lambda: w.modal)
            self.assertTrue(w.layout.get_sensitive())
            self.assertFalse(w.return_bar.get_visible())
            w.modal.response(Gtk.ResponseType.CANCEL)
            self.assertIs(w.get_focus(), w.tiles[0])

    def test_cancel_during_startup(self):
        w = self.w
        gate = threading.Event()
        with patch.object(L, 'list_windows', side_effect=lambda: gate.wait(2)), \
                patch.object(subprocess, 'Popen') as spawn:
            w.tiles[0].clicked()
            self.assertTrue(w.busy.get_reveal_child())
            self.assertIsNone(w.launch(None, 'Kodi', ['kodi']))
            w.return_button.clicked()
            gate.set()
            self.wait(lambda: not w.opening)
            spawn.assert_not_called()
            self.assertIsNone(w.active_app)

    def test_remote_and_overlay_with_real_x11_windows(self):
        w = self.w
        local = Mock()
        dispatch = kiosk_remote.make_dispatch(w, L.APPS, GLib.idle_add, local)
        socket = self.directory / 'test.sock'
        agent = KioskAgent(dispatch, socket, os.getuid()).start()
        self.addCleanup(agent.close)
        client = KioskAdapter(socket, os.getuid())
        pool = ThreadPoolExecutor(1)
        self.addCleanup(pool.shutdown)

        def call(action, args):
            reply = pool.submit(client.dispatch, action, args)
            self.wait(reply.done)
            return reply.result()

        # Substitute only the test catalogue entry. wmctrl, Xfwm4, Unix socket,
        # process creation and focus restoration run through production paths.
        w.tiles[2].grab_focus()
        for mode in ('fullscreen', 'maximize'):
            argv = [sys.executable, '-c', f"""
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, GLib
window = Gtk.Window(title='ADEGA TEST')
window.connect('destroy', Gtk.main_quit)
window.{mode}()
window.show_all()
GLib.timeout_add_seconds(9, Gtk.main_quit)
Gtk.main()
"""]
            app = (*L.APPS['kodi'][:-1], argv)
            with patch.dict(L.APPS, {'kodi': app}):
                self.assertEqual(call('app.launch', {'id': 'kodi'}), 'launched')
                self.wait(lambda: w.active_app and w.active_app[2].seen)
                w.ambient.last -= 360
                w.tick()
                self.assertFalse(w.ambient.frame.get_visible())
                self.assertTrue(w.return_bar.get_visible())
                self.assertFalse(w.return_bar.get_accept_focus())
                with self.assertRaises(ApiError):
                    call('app.launch', {'id': 'kodi'})
                if mode == 'fullscreen':
                    self.assertEqual(call('app.home', {}), 'dispatched')
                else:
                    w.return_button.clicked()
                self.wait(lambda: not w.active_app and w.is_active())
                self.assertIs(w.get_focus(), w.tiles[2])
                self.assertFalse(w.return_bar.get_visible())
                self.wait(lambda: all(child.poll() is not None for child in w.children))
                w.reap()


@unittest.skipUnless(ISOLATED, 'requires scripts/test-x11.sh')
class MainTest(unittest.TestCase):
    def test_maintenance_exit_closes_bridge(self):
        bridge = Mock()

        def start(window, apps, idle):
            def leave():
                window.request_maintenance()
                window.modal.response(Gtk.ResponseType.OK)
                return False
            idle(leave)
            return bridge
        with patch.object(kiosk_remote, 'start', start), patch.object(L, 'installed', return_value={}):
            self.assertEqual(L.main(), 42)
        bridge.close.assert_called_once()

@unittest.skipUnless(ISOLATED, 'requires scripts/test-x11.sh')
class SettingsTest(unittest.TestCase):
    wait = ScreenTest.wait
    setUp = ScreenTest.setUp

    def test_system_experience(self):
        from adega_ui import telemetry as t
        w=self.w
        self.wait(lambda:not w.indicators.busy)
        power=dict(state='A carregar',pct=76,ac=True,full='36,5 Wh',design='42,0 Wh',health='87%')
        if os.getenv("ADEGA_PREVIEW"):
            display = Gdk.Display.get_default()
            display.get_default_seat().get_pointer().warp(Gdk.Screen.get_default(), 2, 2)
        bar=(power,87,True,'enabled','42',False)
        meta=dict(title='ADEGA · Sala',signal='87%',wifi='wlan0',profiles=[('uid','Sala')],
                  internet='Com Internet',gateway='10.1.1.1',dns='10.1.1.1',speed='433 Mbit/s',route='Ethernet')
        network=('10.1.1.8',{'ethernet':'eth0 · ligado'},[],('Sala',),'Ativo',meta)
        qr=t.system.command(os.getenv('QR_BINARY',t.system.QR),'-t','PNG','-o','-','ADEGA:1:10.1.1.8',binary=True)
        status=dict(dns='Aponta para IP público',https='Ligação privada validada',cert='Válido',
                    web='Operacional',party='Catálogo acessível',core='Operacional')
        def shot(name):
            target=os.getenv('ADEGA_PREVIEW')
            deadline=time.monotonic()+.42
            self.wait(lambda:time.monotonic()>deadline)
            if target:
                root=Gdk.get_default_root_window()
                Gdk.pixbuf_get_from_window(root,0,0,root.get_width(),root.get_height()).savev(
                    str(Path(target)/('system-'+name+'.png')),'png',[],[])
        with patch.object(t,'indicators',return_value=bar),patch.object(t,'battery',return_value=power),patch.object(
                t,'diagnostics',return_value=('10.1.1.8',True,True,qr,status,b'')),patch.object(t,'network',return_value=network) as wifi:
            w.indicators.update(bar)
            shot('menu')
            self.assertEqual(w.get_size(),w.dimensions)
            self.assertLessEqual(w.header.get_preferred_width()[0],w.get_size()[0]*.90)
            w.gear.clicked()
            dialog=w.modal
            self.wait(lambda:not dialog.loading)
            shot('connect')
            dialog.scroll.get_vadjustment().set_value(1000)
            shot('diagnostics')
            dialog.select(1)
            self.wait(lambda:not dialog.loading)
            shot('network')
            switch=dialog.network_widgets[6]
            with patch.object(dialog,'action') as action:
                self.assertTrue(switch.get_active())
                switch.set_active(False)
                self.assertIsNotNone(dialog.picker)
                action.assert_not_called()
                shot('confirm')
                dialog.picker.response(Gtk.ResponseType.CANCEL)
                self.assertTrue(switch.get_active())
                action.assert_not_called()
                switch.set_active(False)
                dialog.picker.response(Gtk.ResponseType.OK)
                action.assert_called_once_with('radio-off')
                wifi.return_value=(None,{},[],(),'Desativado',dict(meta,title='Wi-Fi desligado',wifi=None,
                     profiles=[],signal='—',gateway='—',dns='—',route='—',speed='—',internet='Sem ligação'))
                dialog.refresh()
                self.wait(lambda:not dialog.loading)
                self.assertFalse(switch.get_active())
                shot('offline')
                switch.set_active(True)
                self.assertEqual(action.call_args.args,('radio-on',))
            dialog.select(5)
            self.wait(lambda:not dialog.loading)
            self.assertEqual(dialog.power_widgets[1].get_fraction(),.76)
            shot('energy')
            with patch.object(dialog,'action') as power_action:
                dialog.confirm_network('poweroff')
                shot('poweroff')
                dialog.picker.response(Gtk.ResponseType.CANCEL)
                power_action.assert_not_called()
                dialog.confirm_network('reboot')
                dialog.picker.response(Gtk.ResponseType.OK)
                power_action.assert_called_once_with('reboot')
            with patch.object(t.smart,'audio',return_value=(42,False,[(1,'HDMI · TV',True),(2,'Saída analógica',False)])):
                dialog.select(2)
                self.wait(lambda:not dialog.loading)
                shot('sound')
            self.assertLessEqual(dialog.get_size()[1],w.get_size()[1])
            dialog.destroy()
            low=(dict(power,state='Em descarga',pct=12,ac=False),None,False,'disabled','32',True)
            w.indicators.update(low)
            self.assertTrue(w.indicators.alert.get_visible())
            timer=w.indicators.hide_timer
            w.indicators.update(low)
            self.assertEqual(timer,w.indicators.hide_timer)
            shot('low')
            w.indicators.update(bar)
            self.assertFalse(w.indicators.alert.get_visible())

    def test_settings(self):
        from adega_ui import system
        def capture(name):
            target = os.getenv('ADEGA_PREVIEW')
            if target:
                deadline = time.monotonic()+.45
                self.wait(lambda: time.monotonic() > deadline)
                root = Gdk.get_default_root_window()
                Gdk.pixbuf_get_from_window(root,0,0,root.get_width(),root.get_height()).savev(
                    str(Path(target)/(name+'.png')),'png',[],[])
        w = self.w
        capture('menu')
        with patch('adega_ui.telemetry.secure_get',side_effect=TimeoutError), patch.object(system,'current_ip',return_value='10.0.0.7'), patch.object(
                system,'QR',os.getenv('QR_BINARY',system.QR)):
            w.gear.clicked()
            dialog = w.modal
            self.wait(lambda: not dialog.loading)
            self.assertEqual(dialog.last[0],'10.0.0.7')
            capture('connect')
            for n in range(1,7):
                dialog.tabs[n].clicked()
                self.wait(lambda: not dialog.loading)
                self.assertIsNotNone(dialog.last)
                self.assertTrue(dialog.content.get_children())
                capture('settings'+str(n))
            for code,title in [('current','Sistema atualizado'),('checking','A procurar atualizações'),('download','A transferir'),('staged','Pronto para instalar'),('install','A instalar e validar'),('recover','Recuperação automática'),('error','Assinatura inválida')]:
                report=dict(summary=title+' · Beta · Ensaio\nADEGA OS 1.0-rc9 · Core 1.0-rc9\nAfter Hours · Web · Conteúdos 1.0-rc9\nMelhorias na sala de espera',candidate='test' if code=='staged' else '',size=3000000,free=4000000000)
                with patch('adega_ui.system_update.request',return_value=report):
                    dialog.select(7)
                    self.wait(lambda: not dialog.loading)
                    self.assertIn(title,dialog.update_label.get_text())
                    capture('update-'+code)
            from adega_ui.picker import Choice
            from adega_ui import smart_controls
            dialog.tabs[6].clicked()
            self.wait(lambda: not dialog.loading)
            choices = [widget for widget in dialog.content.get_children() if isinstance(widget,Choice)]
            self.assertEqual(len(choices),2)
            scene = choices[0]
            before = scene.get_active_id()
            scene.clicked()
            self.assertIsNotNone(dialog.picker)
            self.assertEqual(dialog.picker.get_name(),'adega-popup')
            surface = dialog.picker.get_content_area()
            self.assertTrue(surface.get_style_context().has_class('picker-surface'))
            capture('picker')
            dialog.picker.response(Gtk.ResponseType.CANCEL)
            self.assertIsNone(dialog.picker)
            self.assertEqual(scene.get_active_id(),before)
            scene.clicked()
            def visit(widget):
                yield widget
                if isinstance(widget,Gtk.Container):
                    for child in widget.get_children():
                        yield from visit(child)
            options = [w for w in visit(dialog.picker) if isinstance(w,Gtk.Button) and w.get_style_context().has_class('picker-option')]
            self.assertEqual(len(options),4)
            options[1].clicked()
            self.assertIsNone(dialog.picker)
            self.assertEqual(scene.get_active_id(),'cinema')
            self.assertIs(dialog.get_focus(),scene)
            self.assertEqual(dialog.close_button.get_label(),'×')
            self.assertFalse(hasattr(w,'desktop'))
            dialog.close_button.clicked()
            self.assertIsNone(w.modal)

@unittest.skipUnless(ISOLATED, 'requires scripts/test-x11.sh')
class AfterHoursTest(unittest.TestCase):
    wait = ScreenTest.wait
    setUp = ScreenTest.setUp

    def test_invite_without_interrupting(self):
        w=self.w
        with patch("adega_ui.screen.read_screen",return_value=({"phase":"lobby"},b"")) as read:
            w.poll_room()
            self.wait(lambda:w.invite.get_visible())
            self.assertIsNone(w.modal)
            w.opening=True
            try:
                w.poll_room()
                self.assertFalse(w.invite.get_visible())
                self.assertEqual(read.call_count,1)
            finally:
                w.opening=None
            w.show_page("Gaming")
            w.poll_room()
            self.assertEqual(read.call_count,1)

    def test_game(self):
        import json
        from adega_ui import afterhours as ah
        w=self.w
        w.show_page('Gaming')
        self.assertEqual([t.app_key for t in w.tiles], ["afterhours","ps2","steam","lutris","retroarch"])
        self.assertEqual(w.tiles[0].app_key,'afterhours')
        path=os.environ.get('AFTER_FIXTURE')
        scenes=json.loads(Path(path).read_text()) if path else [
            dict(phase='idle',games={'quiz':'Quiz da Adega'},categories=['Portugal']),
            dict(phase='lobby',pin='123456',rounds=3,title='Quiz',players=[]),
            dict(phase='answer',options=['Lisboa','Porto'],prompt='Uma cidade?',title='Quiz',round=1,rounds=3),
            dict(phase='podium',ranking=[],title='Quiz',round=1,rounds=3)]
        index=0
        def read():
            state=scenes[index]
            return state,ah.qr(state.get('pin'))
        with patch.object(ah,'read_screen',read),patch.object(ah,'chime'),patch.object(
                ah.system,'QR',os.getenv('QR_BINARY',ah.system.QR)):
            w.tiles[0].clicked()
            view=w.modal
            for index,scene in enumerate(scenes):
                view.refresh()
                self.wait(lambda:view.last and view.last[0]==scene['phase'])
                self.assertEqual(view.get_size(),w.get_size())
                if path:
                    end=time.monotonic()+.55
                    self.wait(lambda:time.monotonic()>end)
                    root=Gdk.get_default_root_window()
                    Gdk.pixbuf_get_from_window(root,0,0,root.get_width(),root.get_height()).savev(
                        str(Path(path).parent/'preview'/(scene['phase']+'.png')),'png',[],[])
            view.destroy()
            self.assertIsNone(w.modal)

@unittest.skipUnless(ISOLATED,'X11')
class ConsoleTest(unittest.TestCase):
    wait=ScreenTest.wait
    setUp=ScreenTest.setUp

    def test_console(self):
        w=self.w
        c=w.console
        self.wait(lambda:not c.running)
        from adega_ui.ps2 import Library
        root=self.directory
        c.lib=Library(root,root/'config',root/'state')
        c.lib.games.mkdir()
        c.lib.installed=lambda:True
        c.refresh()
        self.wait(lambda:not c.running)
        for name in ['Alvorada','Horizonte','Cobalto','Luar','Circuito','Veludo','Aurora']:
            (c.lib.games/(name+'.iso')).write_bytes(bytes(32768)+b'\x01CD001'+bytes(74)+bytes([24])+bytes(32000))
        (c.lib.games/'Alvorada.json').write_text('{"genre":"Aventura","players":2,"description":"Uma viagem pelas montanhas ao nascer do sol."}')
        self.wait(lambda:len(c.games)==7,8)
        w.show_page('Gaming')
        def capture(name):
            if os.environ.get('ADEGA_PREVIEW'):
                end=time.monotonic()+.55
                self.wait(lambda:time.monotonic()>end)
                root=Gdk.get_default_root_window()
                Gdk.pixbuf_get_from_window(root,0,0,root.get_width(),root.get_height()).savev(
                    str(Path(os.environ['ADEGA_PREVIEW'])/(name+'.png')),'png',[],[])
        capture('ps2-menu')
        c.card.clicked()
        capture('ps2')
        self.assertEqual(c.game.title,'Alvorada')
        c.input('options')
        self.assertTrue(c.tools.get_visible())
        c.input('back')
        c.input('right')
        self.assertEqual(c.game.title,'Aurora')
        c.input('star')
        self.wait(lambda:c.stats(c.game)[0])
        c.lib.prepare=lambda g:['/bin/sleep','1.25']
        c.play.clicked()
        c.launch(c.game)
        self.wait(lambda:c.session)
        c.input('right')
        self.assertEqual(c.game.title,'Aurora')
        c.input('exit')
        self.assertIsNotNone(c.prompt)
        c.input('back')
        self.wait(lambda:not c.session and c.stats(c.game)[1])
        self.assertEqual(w.get_focus(),c.play)
        self.assertEqual(c.game.title,'Aurora')
        c.lib.prepare=lambda g:[sys.executable,'-c',"""
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, GLib
w=Gtk.Window(title='PCSX2 fixture')
w.set_wmclass('pcsx2','PCSX2')
w.connect('destroy',Gtk.main_quit)
w.show_all()
GLib.timeout_add_seconds(12,Gtk.main_quit)
Gtk.main()
"""]
        c.play.clicked()
        self.wait(lambda:c.session and 'PCSX2 fixture' in subprocess.check_output(['wmctrl','-lx'],text=True))
        w.return_to_adega()
        c.prompt.response(2)
        self.wait(lambda:not c.session and w.is_active())
        self.assertEqual(w.get_focus(),c.play)
        c.lib.prepare=lambda g:['/bin/false']
        c.play.clicked()
        self.wait(lambda:'inesperadamente' in c.note.get_text())
        c.input('back')
        self.assertEqual(w.get_focus(),c.card)
