"""TV settings. Keep GTK updates on the main loop, probes off it."""
import threading
import time
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
from . import system, smart_controls as smart, display_trial
from .approval import request_host
from .widgets import column, label, style
from .picker import Choice, style_popup
from . import web_connect

SECTIONS = ('ADEGA Connect', 'Rede e Internet', 'Som', 'Imagem', 'Estado do sistema', 'Energia', 'Personalização')


class Settings(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(transient_for=parent, modal=True, decorated=False, resizable=False)
        self.tv = parent
        self.px = px = parent.px
        self.set_title('Definições')
        self.picker = None
        style(self, 'preferences')
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_default_size(px(1110), px(630))
        body = self.get_content_area()
        body.set_border_width(px(26))
        row = Gtk.Box(spacing=px(24))
        body.pack_start(row, True, True, 0)
        left = style(column(), 'pref-sidebar')
        left.set_spacing(px(6))
        left.set_size_request(px(242), -1)
        left.add(label('A D E G A', 'eyebrow'))
        left.add(label('Definições', 'pref-title'))
        self.tabs = []
        symbols = ('network-wireless-symbolic','network-workgroup-symbolic','audio-volume-high-symbolic',
                   'video-display-symbolic','utilities-system-monitor-symbolic','system-shutdown-symbolic','preferences-desktop-wallpaper-symbolic')
        for i, text in enumerate(SECTIONS):
            tab = style(Gtk.Button(), 'pref-nav')
            item = Gtk.Box(spacing=px(10))
            item.add(Gtk.Image.new_from_icon_name(symbols[i], Gtk.IconSize.BUTTON))
            item.add(label(text, 'pref-tab'))
            tab.add(item)
            tab.get_accessible().set_name(text)
            tab.connect('clicked', lambda _, index=i: self.select(index))
            left.add(tab)
            self.tabs.append(tab)
        left.pack_end(label('ADEGA OS  /  SISTEMA', 'pref-footnote'), False, False, 0)
        row.add(left)
        row.add(Gtk.Separator())
        right = style(column(), 'pref-main')
        right.set_spacing(px(14))
        row.pack_start(right, True, True, 0)
        heading = Gtk.Box(spacing=px(12))
        self.title = label('', 'pref-title')
        heading.pack_start(self.title, True, True, 0)
        self.close_button = style(Gtk.Button(label='×'), 'pref-close')
        self.close_button.get_accessible().set_name('Fechar definições')
        self.close_button.set_tooltip_text('Fechar definições (Esc)')
        self.close_button.connect('clicked', lambda _: self.request_close())
        heading.pack_end(self.close_button, False, False, 0)
        right.add(heading)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content = style(column(), 'pref-content')
        self.content.set_spacing(px(11))
        self.scroll.add(self.content)
        right.pack_start(self.scroll, True, True, 0)
        self.feedback = label(' ', 'connect-message')
        self.feedback.set_line_wrap(True)
        self.feedback.set_max_width_chars(55)
        right.add(self.feedback)
        self.connect('response', lambda *_: self.request_close())
        self.connect('destroy', self.dispose)
        self.connect('key-press-event', self.key)
        self.cancel = threading.Event()
        self.page = self.previous_cpu = self.last = None
        self.revision = 0
        self.awaiting = False
        self.loading = False
        self.display_busy = False
        self.trial = None
        self.sound_pending = {}
        self.sound_busy = self.sound_sync = False
        self.sound_timer = self.sound_epoch = 0
        self.last_scan = 0
        self.timer = GLib.timeout_add_seconds(3, self.tick)
        self.select(0)
        self.show_all()
        self.tabs[0].grab_focus()

    def request_close(self):
        if self.picker is not None:
            self.picker.destroy()
        elif not self.display_busy:
            self.destroy()

    def key(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.request_close()
            return True
        focus = self.get_focus()
        if event.keyval == Gdk.KEY_Up and focus == self.tabs[0]:
            self.close_button.grab_focus()
            return True
        if event.keyval == Gdk.KEY_Down and focus == self.close_button:
            self.tabs[self.page].grab_focus()
            return True
        if event.keyval == Gdk.KEY_Left and not isinstance(focus, Gtk.Range):
            self.tabs[self.page].grab_focus()
            return True
        if event.keyval == Gdk.KEY_Right and self.get_focus() in self.tabs:
            self.content.child_focus(Gtk.DirectionType.TAB_FORWARD)
            return True
        return False

    def dispose(self, *_):
        self.cancel.set()
        if self.picker is not None:
            self.picker.destroy()
        if self.sound_timer:
            GLib.source_remove(self.sound_timer)
            self.sound_timer = 0
        self.flush_sound()
        if self.trial is not None:
            self.trial.stdin.close()
            self.trial = None
        GLib.source_remove(self.timer)
        self.tv.modal = None
        if not self.tv.closed:
            self.tv.shade.hide()
            self.tv.gear.grab_focus()

    def select(self, page):
        if self.awaiting or self.picker is not None:
            return
        self.page, self.last = page, None
        self.network_widgets = self.sound_widgets = None
        self.title.set_text(SECTIONS[page])
        for i, button in enumerate(self.tabs):
            style(button, 'chosen', i == page)
        self.feedback.set_text(' ')
        self.clear()
        self.content.add(label('A consultar…', 'hint'))
        self.content.show_all()
        self.scroll.get_vadjustment().set_value(0)
        self.refresh(scan=page == 1)

    def clear(self):
        for widget in self.content.get_children():
            widget.destroy()

    def tick(self):
        if self.picker is None and not self.awaiting and not self.loading and self.page in (0,1,2,3,4):
            if self.page != 2 or not (self.sound_pending or self.sound_busy):
                self.refresh(scan=self.page == 1 and time.monotonic()-self.last_scan >= 20)
        return True

    def refresh(self, scan=False):
        self.revision += 1
        revision = self.revision
        self.loading = True
        if scan:
            self.last_scan = time.monotonic()
        epoch = self.sound_epoch
        probe = (web_connect.connect, lambda: smart.wifi(scan), smart.audio,
                 lambda: (display_trial.query(),), system.metrics, lambda: (), lambda: ())[self.page]

        def finish(data):
            if self.cancel.is_set() or revision != self.revision:
                return
            self.loading = False
            if self.picker is not None:
                return
            if self.page == 2 and epoch != self.sound_epoch:
                return
            if data is None:
                self.network_widgets = self.sound_widgets = None
                self.clear()
                self.content.add(label('Não foi possível consultar o sistema.', 'hint'))
                self.last = None
            elif data != self.last:
                self.last = data
                if not ((self.page == 1 and self.network_widgets) or (self.page == 2 and self.sound_widgets)):
                    self.clear()
                (self.connect_page, self.network_page, self.sound_page, self.picture_page,
                 self.system_page, self.power_page, self.appearance_page)[self.page](*data)
            self.content.show_all()
        self.tv.run_job(probe, finish, lambda: finish(None))

    def row(self, title, value):
        row = style(Gtk.Box(spacing=self.px(16)), 'pref-row')
        row.add(label(title, 'hint'))
        detail = label(value, 'pref-value')
        detail.set_ellipsize(3)
        detail.set_max_width_chars(36)
        row.pack_end(detail, False, False, 0)
        self.content.add(row)
        return detail

    def button(self, text, callback):
        button = Gtk.Button(label=text)
        button.get_child().set_ellipsize(3)
        button.get_child().set_max_width_chars(44)
        button.connect('clicked', lambda _: callback())
        self.content.add(button)
        return button

    def action(self, request):
        if self.awaiting:
            return
        self.awaiting = True
        self.content.set_sensitive(False)
        self.feedback.set_text('Autorização local: Ctrl+Alt+F3, conta pessoal, adega-autorizar. Expira em 2 min.')
        # The owner may authenticate on a separate local virtual terminal, or via SSH.
        def work():
            if not request_host(request, self.cancel) or self.cancel.is_set():
                return False
            if request.startswith(('sink ', 'volume ')):
                system.change_sound(request)
            return True
        def finish(done):
            if not self.cancel.is_set():
                self.awaiting = False
                self.content.set_sensitive(True)
                if done and request == 'maintenance':
                    self.destroy()
                    self.tv.maintenance_requested = True
                    Gtk.main_quit()
                    return
                self.feedback.set_text('Pedido concluído.' if done else 'Pedido não autorizado, expirado ou sem resposta.')
                self.refresh()
        self.tv.run_job(work, finish, lambda: finish(False))

    def services(self, ready, published):
        self.row('Core · Ponte · TLS', 'Operacionais' if ready else 'Sem confirmação')
        self.row('Descoberta local', 'Publicador ativo' if published else 'Sem confirmação')

    def connect_page(self, ip, ready, published, png, web_status='Por validar', ios=b''):
        cards = Gtk.Box(spacing=self.px(18))
        self.content.add(cards)

        def platform(title, code, instructions):
            card = style(column(), 'pref-row')
            card.set_spacing(self.px(8))
            card.add(label(title,'eyebrow'))
            if code:
                loader = GdkPixbuf.PixbufLoader.new_with_type('png')
                loader.write(code)
                loader.close()
                size = self.px(176)
                pix = loader.get_pixbuf()
                # Integer scaling preserves the QR modules and quiet zone.
                factor = max(1,size//pix.get_width())
                if pix.get_width()>size:
                    pix = pix.scale_simple(size,size,GdkPixbuf.InterpType.NEAREST)
                elif factor>1:
                    pix = pix.scale_simple(pix.get_width()*factor,pix.get_height()*factor,GdkPixbuf.InterpType.NEAREST)
                card.add(Gtk.Image.new_from_pixbuf(pix))
            else:
                placeholder = label('QR indisponível','hint')
                placeholder.set_size_request(-1,self.px(176))
                placeholder.set_xalign(.5)
                card.add(placeholder)
            for text in instructions:
                detail = label(text,'hint')
                detail.set_line_wrap(True)
                detail.set_max_width_chars(24)
                card.add(detail)
            cards.pack_start(card,True,True,0)

        platform('ANDROID',png,('Abre ADEGA Remote.','Escolhe Ler QR Code.'))
        platform('IPHONE / IPAD',ios,('Lê com a Câmara.','Safari → Partilhar → Adicionar ao ecrã principal.'))
        self.row('Endereço IP', ip or 'Sem ligação')
        self.services(ready,published)
        self.row('Comando web',web_status)
        info = label('Na mesma rede Wi-Fi. O anfitrião continua a autorizar a entrada.','hint')
        info.set_line_wrap(True)
        self.content.add(info)

    def network_page(self, ip, devices, points, saved, radio):
        if self.network_widgets is None:
            info = [self.row(title,'') for title in ('Endereço IP','Ethernet','Wi-Fi','Rádio Wi-Fi')]
            scan = self.button('Atualizar redes Wi-Fi', lambda: self.refresh(True))
            self.content.add(label('REDES DISPONÍVEIS · pesquisa automática', 'eyebrow'))
            listing = column()
            listing.set_spacing(self.px(7))
            self.content.add(listing)
            known = label('', 'hint')
            known.set_line_wrap(True)
            known.set_max_width_chars(55)
            self.content.add(known)
            self.content.add(label('Alterações de rede: autoriza na consola local (Ctrl+Alt+F3) ou por SSH.', 'hint'))
            self.network_widgets = (info, scan, listing, known, {})
        info, scan, listing, known, buttons = self.network_widgets
        active = next((f'{name} · {signal}%' for used, _, signal, name, _ in points if used), None)
        for widget,value in zip(info,(ip or 'Sem ligação', devices.get('ethernet','Indisponível'),
                                      active or devices.get('wifi','Sem ligação'),radio)):
            widget.set_text(value)
        scan.set_sensitive(radio == 'Ativo')
        known.set_text('Perfis guardados: ' + (', '.join(saved) or 'Nenhum visível nesta sessão'))
        visible = {mac for used,mac,_,_,_ in points if not used}
        for mac in tuple(buttons):
            if mac not in visible:
                if buttons[mac].is_focus():
                    scan.grab_focus()
                buttons.pop(mac).destroy()
        for used,mac,signal,name,security in points:
            if used:
                continue
            if mac not in buttons:
                button = Gtk.Button()
                button.connect('clicked',lambda _,b=mac:self.action('wifi '+b))
                listing.add(button)
                buttons[mac] = button
            buttons[mac].set_label(f'{name} · {signal}% · {security}')
            buttons[mac].get_child().set_ellipsize(3)
            buttons[mac].get_child().set_max_width_chars(43)
        listing.show_all()

    def queue_sound(self, kind, value):
        if self.sound_sync or self.cancel.is_set():
            return
        self.sound_epoch += 1
        self.sound_pending[kind] = value
        if self.sound_timer:
            GLib.source_remove(self.sound_timer)
        self.sound_timer = GLib.timeout_add(150, self.flush_sound)

    def flush_sound(self):
        self.sound_timer = 0
        if self.sound_busy or not self.sound_pending:
            return False
        pending, self.sound_pending = self.sound_pending, {}
        self.sound_busy = True
        def work():
            # Output first; subsequent volume and mute target the selected output.
            for kind in ('sink','volume','mute'):
                if kind in pending:
                    smart.change_audio(kind,pending[kind])
        def finish(ok):
            self.sound_busy = False
            if not self.cancel.is_set() and self.page == 2:
                self.feedback.set_text(' ' if ok else 'Não foi possível ajustar o áudio.')
                self.last = None
            if self.sound_pending and not self.sound_timer:
                self.flush_sound()
            elif not self.cancel.is_set() and self.page == 2 and not self.sound_pending and not self.sound_timer:
                self.refresh()
        self.tv.run_job(work, lambda _: finish(True), lambda: finish(False))
        return False

    def sound_page(self, volume, muted, sinks):
        if self.sound_widgets is None:
            value = self.row('Volume','')
            scale = style(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,100,1),'volume-scale')
            scale.set_draw_value(False)
            scale.set_hexpand(True)
            scale.set_size_request(-1,self.px(48))
            def move(widget):
                if not self.sound_sync:
                    target = round(widget.get_value())
                    value.set_text(f'{target}%')
                    self.queue_sound('volume',target)
            scale.connect('value-changed',move)
            self.content.add(scale)
            mute = Gtk.ToggleButton(label='Silenciar')
            def toggle(widget):
                if not self.sound_sync:
                    widget.set_label('Reativar som' if widget.get_active() else 'Silenciar')
                    self.queue_sound('mute',widget.get_active())
            mute.connect('toggled',toggle)
            self.content.add(mute)
            self.content.add(label('SAÍDA DE ÁUDIO','eyebrow'))
            output = Choice(self,'Saída de áudio',changed=lambda ident:self.queue_sound('sink',int(ident)))
            self.content.add(output)
            self.content.add(label('Controlo imediato na sessão ADEGA, sem SSH.', 'hint'))
            self.sound_widgets = (value,scale,mute,output,())
        value,scale,mute,output,previous = self.sound_widgets
        self.sound_sync = True
        try:
            value.set_text(f'{volume}%' if volume is not None else 'Indisponível')
            scale.set_sensitive(volume is not None)
            if volume is not None:
                scale.set_value(min(100,max(0,volume)))
            mute.set_sensitive(muted is not None)
            mute.set_active(bool(muted))
            mute.set_label('Reativar som' if muted else 'Silenciar')
            signature = tuple((index,name) for index,name,_ in sinks)
            if signature != previous:
                output.set_options(signature)
                self.sound_widgets = (value,scale,mute,output,signature)
            active = next((str(index) for index,_,used in sinks if used),None)
            if active:
                output.set_active_id(active)
            else:
                output.set_active_id(None)
            output.set_sensitive(bool(signature))
        finally:
            self.sound_sync = False

    def picture_page(self, screens):
        active = [name for name,info in screens.items() if info['active']]
        for name,info in screens.items():
            current = info['current']
            self.row(name + (' · principal' if info['primary'] else ''),
                     f'{current[0]} · {current[1]} Hz' if current else 'Ligado, inativo')
        if len(active) != 1 or not screens[active[0]]['current']:
            self.content.add(label('A alteração de modo exige apenas um ecrã ativo. Configurações com vários ecrãs ficam para manutenção.', 'hint'))
            return
        output = active[0]
        self.content.add(label('RESOLUÇÃO E FREQUÊNCIA', 'eyebrow'))
        modes = screens[output]['modes']
        active = str(modes.index(screens[output]['current'])) if screens[output]['current'] in modes else None
        combo = Choice(self,'Resolução e frequência',
                       [(str(i),f'{mode} · {rate} Hz') for i,(mode,rate) in enumerate(modes)],active)
        self.content.add(combo)
        def apply():
            ident = combo.get_active_id()
            index = int(ident) if ident is not None else -1
            if 0 <= index < len(modes) and modes[index] != screens[output]['current']:
                self.try_display(output,*modes[index])
        style(self.button('Experimentar modo',apply),'pref-primary')
        self.content.add(label('O ecrã regressa ao modo anterior após 15 segundos sem confirmação. A alteração é apenas para esta sessão.', 'hint'))

    def try_display(self, output, mode, rate):
        if self.awaiting:
            return
        self.awaiting = self.display_busy = True
        self.content.set_sensitive(False)
        self.close_button.set_sensitive(False)
        self.feedback.set_text('A experimentar o modo de imagem…')
        def reset(message):
            if self.cancel.is_set():
                return
            self.awaiting = self.display_busy = False
            self.content.set_sensitive(True)
            self.close_button.set_sensitive(True)
            self.feedback.set_text(message)
            self.refresh()
        def started(child):
            if self.cancel.is_set():
                child.stdin.close()
                return
            self.trial = child
            box = Gtk.MessageDialog(transient_for=self, modal=True,
                      message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
                      text='Manter esta imagem?')
            style_popup(box)
            box.format_secondary_text('O modo anterior regressa automaticamente se não confirmares.')
            box.add_button('Reverter',Gtk.ResponseType.CANCEL)
            box.add_button('Manter',Gtk.ResponseType.OK)
            box.set_default_response(Gtk.ResponseType.CANCEL)
            deadline = time.monotonic()+14
            def expire():
                if child.poll() is not None or time.monotonic() >= deadline:
                    box.response(Gtk.ResponseType.CANCEL)
                    return False
                return True
            timer = GLib.timeout_add(250,expire)
            reply = box.run()
            if GLib.MainContext.default().find_source_by_id(timer):
                GLib.source_remove(timer)
            box.destroy()
            self.trial = None
            def finished(code):
                reset('Modo confirmado para esta sessão.' if code == 0 else
                      'Modo anterior restaurado.' if code == 2 else 'Não foi possível confirmar a recuperação.')
            self.tv.run_job(lambda: display_trial.finish_trial(child,reply==Gtk.ResponseType.OK),
                            finished,lambda:reset('Verifica a imagem ou regressa à sessão de manutenção.'))
        self.tv.run_job(lambda:display_trial.start_trial(output,mode,rate),started,
                        lambda:reset('Não foi possível experimentar este modo.'))

    def appearance_page(self):
        current = self.tv.appearance
        self.content.add(label('CENÁRIO DO INÍCIO', 'eyebrow'))
        scene = Choice(self,'Cenário do início',
                       zip(smart.SCENES,('Sala','Cinema','Música','Xadrez')),current['scene'])
        self.content.add(scene)
        self.content.add(label('MODO AMBIENTE', 'eyebrow'))
        ambient = Choice(self,'Modo ambiente',
                         [(str(delay),f'{delay} minutos' if delay else 'Desativado') for delay in smart.DELAYS],
                         str(current['ambient']))
        self.content.add(ambient)
        reduced = Gtk.CheckButton(label='Reduzir animações')
        reduced.set_active(current['reduced'])
        self.content.add(reduced)
        def apply():
            value = {'scene':scene.get_active_id(),'ambient':int(ambient.get_active_id() or 0),
                     'reduced':reduced.get_active()}
            try:
                smart.save_appearance(value)
                self.tv.apply_appearance(value)
                self.feedback.set_text('Preferências guardadas.')
            except OSError:
                self.feedback.set_text('Não foi possível guardar as preferências.')
        style(self.button('Aplicar preferências',apply),'pref-primary')

    def system_page(self, cpu, used, total, free, temp, services):
        old = self.previous_cpu
        self.previous_cpu = cpu
        load = 100*(1-(cpu[1]-old[1])/(cpu[0]-old[0])) if old and cpu[0]>old[0] else None
        self.row('CPU', 'A medir…' if load is None else f'{load:.0f}%')
        self.row('Memória',f'{used:.1f} de {total:.1f} GiB')
        self.row('Armazenamento',f'{free:.1f} GiB livres')
        self.row('Temperatura',f'{temp:.0f} °C' if temp else 'Sem sensor')
        self.services(*services)

    def power_page(self):
        self.content.add(label('Autorização do anfitrião na consola local ou por SSH.', 'hint'))
        self.button('Reiniciar o Acer', lambda: self.action('reboot'))
        self.button('Desligar o Acer', lambda: self.action('poweroff'))
        self.content.add(label('MANUTENÇÃO', 'eyebrow'))
        self.content.add(label('Termina a sessão ADEGA após autorização do anfitrião.', 'hint'))
        self.button('Terminar sessão ADEGA', self.maintenance)

    def maintenance(self):
        self.action('maintenance')


def show_settings(tv):
    if not (tv.modal or tv.opening or tv.active_app or tv.maintenance_requested or tv.closed):
        tv.shade.show()
        tv.modal = Settings(tv)
