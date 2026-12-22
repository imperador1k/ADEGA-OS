#!/usr/bin/env python3
"""ADEGA television launcher. Only the GTK main loop owns UI and session state."""
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gdk, GLib, Gtk

from app_windows import WindowTracker, list_windows, close_window
from adega_ui.catalog import APPS, PAGES, installed
from adega_ui.screen import Screen
from adega_ui.widgets import dialog

VERSION = '0.10.0-cinematic'


def start_process(name, argv, directory, request):
    baseline = list_windows()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW
    fd = os.open(directory / 'launch.log', flags, 0o600)
    with os.fdopen(fd, 'ab') as log:
        log.write(f'\n--- {name} {datetime.now().isoformat()} ---\n'.encode())
        log.flush()
        if not request.set_running_or_notify_cancel():
            return None
        child = subprocess.Popen(argv, start_new_session=True, stdout=log, stderr=subprocess.STDOUT)
    return name, child, WindowTracker(baseline, time.monotonic())


def close_targets(active):
    _, child, tracker = active
    targets = tracker.targets(list_windows())
    if targets:
        for target in sorted(targets):
            close_window(target)
    elif not tracker.seen and child.poll() is None:
        # Only the dedicated process group of a launch still starting.
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


class AdegaLauncher(Gtk.Window, Screen):
    def __init__(self):
        super().__init__(title='ADEGA')
        self.set_name('adega')
        self.maintenance_requested = False
        self.children = []
        self.active_app = self.return_bar = self.modal = self.opening = None
        self.inspecting = self.return_requested = self.closed = False
        self.available = {}
        self.log_dir = Path.home() / '.local/state/adega'
        self.worker = ThreadPoolExecutor(max_workers=2, thread_name_prefix='adega')
        self.build()
        from adega_ui.console import Console
        self.console = Console(self)
        self.set_default_size(*self.dimensions)
        self.fullscreen()
        self.connect('destroy', self.shutdown)
        self.timers = [GLib.timeout_add_seconds(15, self.tick),
                       GLib.timeout_add_seconds(3, self.reap),
                       GLib.timeout_add(200, self.monitor_app)]
        self.run_job(installed, self.availability)

    def shutdown(self, *_):
        if self.closed:
            return
        self.closed = True
        if self.opening:
            self.opening.cancel()
        for source in self.timers:
            GLib.source_remove(source)
        if self.return_bar:
            self.return_bar.destroy()
        self.worker.shutdown(wait=False, cancel_futures=True)
        Gtk.StyleContext.remove_provider_for_screen(self.get_screen(), self.provider)
        if Gtk.main_level():
            Gtk.main_quit()

    def run_job(self, task, success, failure=None):
        def finish(job):
            if self.closed:
                return False
            try:
                result = job.result()
            except Exception as error:
                print('ADEGA:', type(error).__name__, error, file=sys.stderr)
                if failure:
                    failure()
            else:
                success(result)
            return False
        self.worker.submit(task).add_done_callback(lambda job: GLib.idle_add(finish, job))

    def message(self, title, detail, maintenance=False):
        if self.modal:
            return
        previous = self.get_focus()

        def respond(box, response):
            self.modal = None
            box.destroy()
            self.shade.hide()
            if maintenance and response == Gtk.ResponseType.OK:
                self.maintenance_requested = True
                Gtk.main_quit()
            elif previous is not None:
                previous.grab_focus()
            else:
                self.focus_card()
        self.shade.show()
        self.modal = dialog(self, title, detail, maintenance, respond)

    def request_maintenance(self, *_):
        if not (self.active_app or self.opening):
            self.message('Terminar a sessão ADEGA?',
                         'Vais regressar ao ecrã de início de sessão. Para fazer manutenção, '
                         'terás de iniciar sessão com a tua conta Linux.', True)

    def set_pending(self, text):
        self.busy_label.set_text(text)
        self.busy.set_reveal_child(bool(text))

    def launch(self, button, name, argv):
        if Path('/opt/adega-update/runtime/maintenance').exists() or self.active_app or self.opening or self.modal or self.maintenance_requested or self.closed:
            return None
        self.wake()
        key = next((k for k, item in APPS.items() if (item[0], item[-1]) == (name, argv)), None)
        if key is None:
            return None
        if self.available.get(key) is False:
            self.message(f'{name} indisponível', 'Esta aplicação não está disponível nesta sessão. '
                         'Escolhe outra ou pede ajuda ao anfitrião.')
            return None
        if button in self.tiles:
            button.grab_focus()
        self.origin = self.get_focus()
        self.opening = request = Future()
        self.layout.set_sensitive(False)
        self.clockbox.set_opacity(0)
        self.status.set_text('')
        self.set_pending(f'A abrir {name}…')
        self.show_return_bar()

        def started(active):
            self.opening = None
            if active is None:
                self.restore()
                if not request.cancelled():
                    request.set_result(False)
                    self.launch_error(name)
                return
            self.active_app = active
            self.children.append(active[1])
            request.set_result(True)
            if self.return_requested:
                self.return_to_adega()
        self.run_job(lambda: start_process(name, APPS[key][-1], self.log_dir, request),
                     started, lambda: started(None))
        return request

    def launch_error(self, name):
        self.message(f'Não foi possível abrir {name}',
                     'Tenta novamente. Se o problema continuar, pede ajuda ao anfitrião.')

    def show_return_bar(self):
        if self.return_bar is None:
            bar = Gtk.Window(type=Gtk.WindowType.POPUP)
            bar.set_name('adega-return')
            bar.set_accept_focus(False)
            bar.set_focus_on_map(False)
            bar.set_resizable(False)
            bar.set_decorated(False)
            button = Gtk.Button(label='←  ADEGA')
            button.get_accessible().set_name('Voltar à ADEGA')
            button.connect('clicked', self.return_to_adega)
            bar.add(button)
            self.return_bar = bar
            self.return_button = button
        self.return_bar.show_all()
        self.position_return_bar()

    def position_return_bar(self):
        bar = self.return_bar
        if not bar or not bar.get_visible():
            return
        display = self.get_display()
        monitor = display.get_monitor_at_window(self.get_window()) or display.get_primary_monitor()
        if monitor is not None:
            rect = monitor.get_geometry()
            width = max(bar.get_size()[0], bar.get_preferred_width()[1])
            bar.move(rect.x + rect.width - width - self.px(26), rect.y + self.px(17))
        if bar.get_window():
            bar.get_window().raise_()

    def return_to_adega(self, *_):
        if self.opening:
            self.return_requested = True
            self.opening.cancel()
            return
        if not self.active_app:
            return
        if self.console.session:
            self.console.confirm()
            return
        self.return_requested = True
        self.monitor_app()

    def monitor_app(self):
        if self.active_app is None or self.inspecting or self.closed:
            return True
        if self.console.session:
            self.console.poll()
            return True
        self.position_return_bar()
        self.inspecting = True
        active = self.active_app
        name, child, tracker = active
        closing = self.return_requested
        self.return_requested = False

        def failed():
            self.inspecting = False
            self.status.set_text('Não foi possível verificar as janelas. Tenta voltar novamente.')
            self.set_pending('')

        def observed(windows):
            self.inspecting = False
            if self.active_app is not active:
                return
            if closing:
                tracker.closing = True
                tracker.empty_since = None
            if self.return_requested and not closing:
                self.monitor_app()
                return
            result = tracker.observe(windows, child.poll(), time.monotonic())
            if result in ('done', 'failed'):
                self.restore()
                if result == 'failed':
                    print('ADEGA:', name, 'exit', child.returncode, file=sys.stderr)
                    self.launch_error(name)
            elif result == 'active':
                self.set_pending('')
            elif time.monotonic() - tracker.started > 12:
                self.set_pending('A demorar mais do que o habitual. Podes voltar à ADEGA.')

        def inspect():
            if closing:
                close_targets(active)
            return list_windows()
        self.run_job(inspect, observed, failed)
        return True

    def restore(self):
        self.wake()
        self.active_app = None
        self.return_requested = False
        self.return_bar.hide()
        self.set_pending('')
        self.status.set_text('')
        self.layout.set_sensitive(True)
        self.clockbox.set_opacity(1)
        self.fullscreen()
        self.present()
        if self.origin is not None:
            self.origin.grab_focus()
        else:
            self.focus_card()

    def reap(self):
        self.children = [process for process in self.children if process.poll() is None]
        return True


def main():
    if os.geteuid() == 0:
        print('A ADEGA requer uma sessão sem privilégios de administrador.', file=sys.stderr)
        return 1
    window = AdegaLauncher()
    from adega_ui import system_update
    system_update.watch(window)
    window.show_all()
    window.focus_card()
    bridge = None
    try:
        try:
            from kiosk_remote import start
            bridge = start(window, APPS, GLib.idle_add)
        except Exception as exc:
            print('ADEGA bridge unavailable:', type(exc).__name__, file=sys.stderr)
        Gtk.main()
    finally:
        if bridge is not None:
            bridge.close()
        window.shutdown()
    return 42 if window.maintenance_requested else 0


if __name__ == '__main__':
    sys.exit(main())
