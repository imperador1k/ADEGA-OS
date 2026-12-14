#!/usr/bin/env python3
"""ADEGA 2.0 v0.2 — native GTK3 entertainment launcher."""
from datetime import datetime
import subprocess
import os
import signal
import time
from pathlib import Path
from app_windows import WindowTracker, list_windows, close_window
import sys
import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango

VERSION = '0.9.6-kiosk-bridge'
RESTRICTED_FIREFOX = '/opt/adega-kiosk-pilot/firefox-restricted/firefox'
# Each application has a title, subtitle, icon, colour palette and argv list.
APPS = {
    'kodi': ('Kodi', 'Media centre', 'film', '#153c59', '#102333', '#8adfff', ['kodi']),
    'spotify': ('Spotify', 'Music & playlists', 'spotify', '#164f34', '#112c25', '#54ee96', ['flatpak', 'run', 'com.spotify.Client']),
    'youtube': ('YouTube', 'Videos & live', 'youtube', '#652632', '#321b27', '#ff858b', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://www.youtube.com/']),
    'steam': ('Steam', 'Big Picture', 'gamepad', '#284970', '#192a47', '#adddff', ['steam', '-bigpicture']),
    'rtp': ('RTP Play', 'Portuguese television', 'tv', '#185363', '#142e3d', '#80e3f3', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://www.rtp.pt/play/direto']),
    'radio': ('Radio', 'Discover stations', 'radio', '#69462f', '#3a2926', '#ffd29e', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://www.radio-browser.info/']),
    'lutris': ('Lutris', 'PC game library', 'gamepad', '#633c59', '#34283e', '#f4b3de', ['lutris']),
    'retroarch': ('RetroArch', 'Retro gaming', 'joystick', '#493e78', '#292744', '#cbbdff', ['retroarch']),
    'sic': ('OPTO SIC', 'TV & programmes', 'tv', '#51413e', '#30272d', '#ffca9b', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://opto.sic.pt/']),
    'tvi': ('TVI Player', 'TV & programmes', 'tv', '#4b386b', '#29273d', '#d2bcff', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://tviplayer.iol.pt/']),
    'vlc': ('VLC', 'Local media', 'play', '#69422a', '#36282a', '#ffc089', ['vlc']),
    'antena': ('Antena 1', 'RTP live radio', 'radio', '#35594e', '#21362f', '#b0e8bf', [RESTRICTED_FIREFOX, '--no-remote', '--kiosk', '--new-window', 'https://www.rtp.pt/play/direto/antena1']),
    'kodi_music': ('Kodi', 'Local music library', 'music', '#153c59', '#102333', '#8adfff', ['kodi']),
}
PAGES = {
    'Home': ('YOUR PERSONAL RETREAT', 'Make yourself at home.', 'Watch. Listen. Play. Unwind.', 'Your favourites', ['kodi','spotify','youtube','steam','rtp','radio','lutris','retroarch']),
    'Television': ('THE BIG SCREEN', 'Tonight is yours.', 'Live television, videos and your own media.', 'Watch something', ['rtp','sic','tvi','youtube','kodi','vlc']),
    'Music': ('FIND YOUR SOUND', 'Set the mood.', 'Your favourite playlists, radio and local music.', 'Listen now', ['spotify','radio','antena','kodi_music']),
    'Gaming': ('GAME ON', 'Good times start here.', 'PC classics, Steam and retro gaming.', 'Choose your platform', ['steam','lutris','retroarch']),
}
# Original, simple vector pictograms; no external image downloads required.
ICONS = {
    'flame': '<path d="M32 5c4 13-6 15-3 25 4-2 7-6 9-11 8 8 13 16 13 24a19 19 0 0 1-38 0c0-12 9-21 19-38Z"/><path d="M32 36c-6 8-9 10-9 15a9 9 0 0 0 18 0c0-5-3-9-9-15Z"/>',
    'film': '<rect x="8" y="17" width="48" height="39" rx="5"/><path d="m8 17 42-11 4 14-46 12M19 14l9 12M36 9l9 12M8 32h48"/><path d="m27 39 12 6-12 6Z" fill="currentColor" stroke="none"/>',
    'spotify': '<circle cx="32" cy="32" r="25" fill="currentColor" stroke="none"/><g stroke="#102e23"><path d="M17 25c11-4 23-3 31 3"/><path d="M20 33c9-3 18-2 25 3"/><path d="M23 41c7-2 13-1 19 2"/></g>',
    'youtube': '<rect x="5" y="13" width="54" height="38" rx="11" fill="currentColor" stroke="none"/><path d="m27 23 16 9-16 9Z" fill="#42202a" stroke="none"/>',
    'gamepad': '<path d="M19 20h26c9 0 15 9 16 20 1 8-3 11-8 9l-12-10H23L11 49C6 51 2 48 3 40c1-11 7-20 16-20Z"/><path d="M20 25v13M13.5 31.5h13"/><circle cx="45" cy="28" r="2.4" fill="currentColor"/><circle cx="51" cy="35" r="2.4" fill="currentColor"/>',
    'tv': '<rect x="5" y="14" width="54" height="38" rx="7"/><path d="m20 5 12 9L44 5M24 59h16"/><path d="m27 24 14 9-14 9Z" fill="currentColor" stroke="none"/>',
    'radio': '<rect x="6" y="20" width="52" height="34" rx="6"/><path d="M14 20 49 6M13 29h18M13 36h18M13 43h18"/><circle cx="44" cy="37" r="7"/>',
    'joystick': '<rect x="7" y="44" width="50" height="13" rx="4"/><path d="m27 44 5-28"/><circle cx="32" cy="12" r="8" fill="currentColor"/><circle cx="46" cy="50" r="2" fill="currentColor"/>',
    'play': '<circle cx="32" cy="32" r="25"/><path d="m26 20 19 12-19 12Z" fill="currentColor" stroke="none"/>',
    'music': '<path d="M25 47V15l29-6v32M25 24l29-6"/><ellipse cx="16" cy="48" rx="9" ry="6" fill="currentColor"/><ellipse cx="45" cy="42" rx="9" ry="6" fill="currentColor"/>',
}

CSS = '''
window#adega { background-color: #111217; background-image: linear-gradient(130deg, #242229, #111217 58%, #171e28); color: #f5f4f6; font-family: Sans; }
label { color: #f5f4f6; }
window.adega-dialog, window.adega-dialog box { background-color: #24252e; color: #f5f4f6; }
window.adega-dialog label { color: #f5f4f6; }
window.adega-dialog button { background-color: #3b414a; color: #fff; border: 1px solid #777; }
window#adega-return { background-color: #252b29; }
#adega-return button { background-color: #252b29; color: #f8e0be; border: 1px solid #c8a77c; border-radius: 6px; padding: 3px 7px; }
#adega-return button label { color: #f8e0be; font-weight: bold; font-size: 12px; }
#adega-return button:hover { background-color: #414b43; }
#brand { font-size: 30px; font-weight: 800; letter-spacing: -1px; }
#brand_sub { font-size: 10px; font-weight: bold; color: #d3b18a; letter-spacing: 2px; }
#clock { font-size: 23px; font-weight: bold; }
#date { font-size: 11px; color: #b6b5c1; }
#eyebrow { font-size: 11px; font-weight: bold; color: #edc69c; letter-spacing: 2px; }
#hero_title { font-size: 34px; font-weight: 800; letter-spacing: -1px; }
#hero_sub { font-size: 14px; color: #c6c1ca; }
.hero { background-color: #2a252d; background-image: linear-gradient(110deg, #413037, #292935 55%, #202c37); border-radius: 22px; border: 1px solid #47404c; padding: 14px 22px; }
#section_title { font-size: 19px; font-weight: bold; }
#hint, #footer { color: #b3b4c0; font-size: 11px; }
button { background-image: none; background-color: transparent; color: #f5f4f6; box-shadow: none; text-shadow: none; border: 2px solid transparent; border-radius: 14px; padding: 6px 12px; }
button.nav { font-size: 14px; font-weight: bold; color: #b4b4c0; border-radius: 22px; padding: 5px 16px; }
button.nav label { color: #b4b4c0; }
button.nav.active { background-color: #363943; }
button.nav.active label { color: #ffffff; }
button.nav:hover, button.nav:focus, button.utility:hover, button.utility:focus { background-color: #3c414c; border-color: #e7d2b6; }
button.tile { border-radius: 19px; border: 2px solid rgba(255,255,255,0.13); padding: 8px 13px; }
button.tile:hover, button.tile:focus { border-color: #f5f1eb; box-shadow: 0 0 0 2px rgba(255,255,255,0.19); }
button.tile:active { border-color: #eac89b; }
.tile_title { font-size: 18px; font-weight: bold; }
.tile_sub { font-size: 11px; color: #e2e0e8; }
button.utility { font-size: 12px; font-weight: bold; border-color: #44444f; background-color: #24252e; padding: 5px 12px; }
.compact #hero_title { font-size: 27px; }
.compact #brand { font-size: 24px; }
.compact .hero { padding: 8px 16px; }
.compact .tile_title { font-size: 15px; }
.compact .tile_sub { font-size: 10px; }
.compact button.tile { padding: 4px 9px; }
'''
for key, (_, _, _, start, end, _, _) in APPS.items():
    CSS += f'\nbutton.tile.{key} {{ background-color: {end}; background-image: linear-gradient(145deg, {start}, {end}); }}'


def label(text, name=None, css_class=None):
    widget = Gtk.Label(label=text)
    widget.set_xalign(0)
    if name:
        widget.set_name(name)
    if css_class:
        widget.get_style_context().add_class(css_class)
    widget.set_ellipsize(Pango.EllipsizeMode.END)
    return widget


def icon(name, colour, size):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
           f'<g color="{colour}" fill="none" stroke="{colour}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round">'
           f'{ICONS[name]}</g></svg>')
    try:
        loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(size, size)
        loader.write(svg.encode('utf-8'))
        loader.close()
        return Gtk.Image.new_from_pixbuf(loader.get_pixbuf())
    except (GLib.Error, TypeError):
        fallback = Gtk.Image.new_from_icon_name('applications-multimedia', Gtk.IconSize.DIALOG)
        fallback.set_pixel_size(size)
        return fallback


class AdegaLauncher(Gtk.Window):
    def __init__(self):
        super().__init__(title='ADEGA 2.0')
        self.set_name('adega')
        self.set_default_size(1100, 680)
        self.is_fullscreen = True
        self.maintenance_requested = False
        self.fullscreen()
        self.connect('destroy', Gtk.main_quit)
        self.connect('key-press-event', self.on_key)
        self.children = []
        self.active_app = None
        self.return_bar = None
        self.log_dir = Path.home() / ".local/state/adega"
        self.tiles = []
        self.tabs = {}
        self.page = 'Home'
        self.compact = False
        self.provider = Gtk.CssProvider()
        self.provider.load_from_data(CSS.encode('utf-8'))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.root.set_border_width(24)
        self.add(self.root)
        header = Gtk.Box(spacing=10)
        header.pack_start(icon('flame', '#eac89b', 42), False, False, 0)
        brand = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        brand.pack_start(label('adega.', 'brand'), False, False, 0)
        brand.pack_start(label('THE GOOD LIFE', 'brand_sub'), False, False, 0)
        header.pack_start(brand, False, False, 0)
        clockbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.clock = label('', 'clock')
        self.date = label('', 'date')
        self.clock.set_xalign(1)
        self.date.set_xalign(1)
        clockbox.pack_start(self.clock, False, False, 0)
        clockbox.pack_start(self.date, False, False, 0)
        header.pack_end(clockbox, False, False, 0)
        self.root.pack_start(header, False, False, 0)

        nav = Gtk.Box(spacing=8)
        nav.set_halign(Gtk.Align.CENTER)
        for page in PAGES:
            btn = Gtk.Button(label=page)
            btn.get_style_context().add_class('nav')
            btn.connect('clicked', lambda _btn, p=page: self.show_page(p))
            self.tabs[page] = btn
            nav.pack_start(btn, False, False, 0)
        self.root.pack_start(nav, False, False, 0)

        self.hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.hero.get_style_context().add_class('hero')
        self.eyebrow = label('', 'eyebrow')
        self.hero_title = label('', 'hero_title')
        self.hero_sub = label('', 'hero_sub')
        for item in (self.eyebrow, self.hero_title, self.hero_sub):
            self.hero.pack_start(item, False, False, 0)
        self.root.pack_start(self.hero, False, False, 0)

        heading = Gtk.Box(spacing=8)
        self.section = label('', 'section_title')
        heading.pack_start(self.section, True, True, 0)
        heading.pack_end(label('All your entertainment', 'hint'), False, False, 0)
        self.root.pack_start(heading, False, False, 0)

        self.grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True, row_homogeneous=True)
        self.root.pack_start(self.grid, True, True, 0)
        footer = Gtk.Box(spacing=12)
        self.status = label('ADEGA 2.0  /  v' + VERSION + '   •   Ready', 'footer')
        footer.pack_start(self.status, True, True, 0)
        self.desktop = Gtk.Button(label='Maintenance · Sign out')
        self.desktop.get_style_context().add_class('utility')
        self.desktop.connect('clicked', self.request_maintenance)
        footer.pack_end(self.desktop, False, False, 0)
        footer.pack_end(label('Arrows · Enter', 'hint'), False, False, 0)
        self.root.pack_end(footer, False, False, 0)
        self.connect('size-allocate', self.on_size)
        self.tick()
        GLib.timeout_add_seconds(1, self.tick)
        GLib.timeout_add_seconds(3, self.reap)
        GLib.timeout_add(200, self.monitor_app)
        self.show_page('Home')

    def tick(self):
        now = datetime.now()
        self.clock.set_text(now.strftime('%H:%M'))
        self.date.set_text(now.strftime('%a, %d %b'))
        return True

    def on_size(self, widget, allocation):
        compact = allocation.height < 760
        if compact != self.compact:
            self.compact = compact
            context = self.get_style_context()
            if compact:
                context.add_class('compact')
            else:
                context.remove_class('compact')
            self.root.set_border_width(16 if compact else 28)
            self.root.set_spacing(8 if compact else 14)
            self.grid.set_row_spacing(9 if compact else 14)

    def show_page(self, page):
        self.page = page
        eyebrow, title, sub, section, keys = PAGES[page]
        for name, button in self.tabs.items():
            context = button.get_style_context()
            if page == name:
                context.add_class('active')
            else:
                context.remove_class('active')
        self.eyebrow.set_text(eyebrow)
        self.hero_title.set_text(title)
        self.hero_sub.set_text(sub)
        self.section.set_text(section)
        for child in self.grid.get_children():
            self.grid.remove(child)
        self.tiles = []
        for index, key in enumerate(keys):
            name, detail, symbol, _, _, colour, argv = APPS[key]
            tile = Gtk.Button()
            tile.get_style_context().add_class('tile')
            tile.get_style_context().add_class(key)
            tile.set_hexpand(True)
            tile.set_vexpand(True)
            tile.set_tooltip_text(name + ' — ' + detail)
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            picture = icon(symbol, colour, 43)
            picture.set_halign(Gtk.Align.CENTER)
            picture.set_valign(Gtk.Align.CENTER)
            content.pack_start(picture, True, True, 0)
            name_label = label(name, css_class='tile_title')
            detail_label = label(detail, css_class='tile_sub')
            content.pack_start(name_label, False, False, 0)
            content.pack_start(detail_label, False, False, 0)
            tile.add(content)
            tile.connect('clicked', self.launch, name, argv)
            self.grid.attach(tile, index % 4, index // 4, 1, 1)
            self.tiles.append(tile)
        # Preserve consistent card widths and two-row rhythm on smaller sections.
        for index in range(len(keys), 8):
            placeholder = Gtk.Box()
            placeholder.set_hexpand(True)
            placeholder.set_vexpand(True)
            self.grid.attach(placeholder, index % 4, index // 4, 1, 1)
        self.grid.show_all()
        if self.tiles:
            self.tiles[0].grab_focus()

    def error_dialog(self, title, detail):
        dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                   message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.OK, text=title)
        dialog.get_style_context().add_class('adega-dialog')
        dialog.format_secondary_text(detail)
        dialog.run()
        dialog.destroy()

    def launch(self, button, name, argv):
        if self.active_app is not None:
            return
        try:
            baseline = list_windows()
            self.log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            logpath = self.log_dir / 'launch.log'
            fd = os.open(logpath, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, 'ab') as log:
                log.write(('\n--- ' + name + ' ' + datetime.now().isoformat() + ' ---\n').encode())
                log.flush()
                child = subprocess.Popen(argv, start_new_session=True, stdout=log, stderr=subprocess.STDOUT)
            self.children.append(child)
            self.active_app = (name, child, WindowTracker(baseline, time.monotonic()))
            self.grid.set_sensitive(False)
            self.desktop.set_sensitive(False)
            self.status.set_text('Opening ' + name + '  •  Voltar à ADEGA')
            self.show_return_bar()
        except (OSError, subprocess.SubprocessError) as error:
            self.error_dialog('Unable to open ' + name, str(error))

    def show_return_bar(self):
        if self.return_bar is None:
            bar = Gtk.Window(type=Gtk.WindowType.POPUP)
            bar.set_name('adega-return')
            bar.set_accept_focus(False)
            bar.set_focus_on_map(False)
            bar.set_resizable(False)
            bar.set_decorated(False)
            button = Gtk.Button(label='← ADEGA')
            button.set_tooltip_text('Voltar à ADEGA')
            button.connect('clicked', self.return_to_adega)
            bar.add(button)
            self.return_bar = bar
            self.return_button = button
        self.return_bar.show_all()
        self.position_return_bar()

    def position_return_bar(self):
        bar = self.return_bar
        if bar is None or not bar.get_visible():
            return
        display = self.get_display()
        monitor = display.get_monitor_at_window(self.get_window()) or display.get_primary_monitor()
        if monitor is not None:
            rect = monitor.get_geometry()
            width = max(bar.get_size()[0], bar.get_preferred_width()[1])
            bar.move(rect.x + rect.width - width - 12, rect.y + 8)
        window = bar.get_window()
        if window is not None:
            window.raise_()

    def return_to_adega(self, *_):
        if self.active_app is None:
            return
        name, child, tracker = self.active_app
        try:
            targets = tracker.targets(list_windows())
            tracker.closing = True
            tracker.empty_since = None
            if targets:
                for target in sorted(targets):
                    try:
                        close_window(target)
                    except (OSError, subprocess.SubprocessError) as error:
                        self.status.set_text('Close request failed: ' + str(error))
            elif child.poll() is None:
                # Explicit cancellation during startup; only this launch's own group.
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            self.return_button.set_label('← ADEGA')
            # Inspect immediately after sending close requests; the regular
            # timer continues to wait if a window is still present.
            self.monitor_app()
        except (OSError, subprocess.SubprocessError) as error:
            self.status.set_text('Cannot inspect app windows: ' + str(error))

    def monitor_app(self):
        if self.active_app is None:
            return True
        name, child, tracker = self.active_app
        self.position_return_bar()
        try:
            result = tracker.observe(list_windows(), child.poll(), time.monotonic())
        except (OSError, subprocess.SubprocessError) as error:
            self.status.set_text('Cannot inspect app windows: ' + str(error))
            return True
        if result in ('done', 'failed'):
            self.active_app = None
            if self.return_bar is not None:
                self.return_bar.hide()
            self.grid.set_sensitive(True)
            self.desktop.set_sensitive(True)
            self.fullscreen()
            self.present()
            self.status.set_text('Ready' if result == 'done' else name + ' did not open')
            if result == 'failed':
                # Use idle callback so the monitor timer does not run inside a nested dialog.
                GLib.idle_add(self.show_launch_failure, name, child.returncode)
        return True

    def show_launch_failure(self, name, code):
        self.error_dialog(name + ' did not open', 'Exit code: ' + str(code) + '\nLog: ' + str(self.log_dir / 'launch.log'))
        return False

    def request_maintenance(self, *_):
        if self.active_app is not None:
            return
        dialog = Gtk.MessageDialog(transient_for=self, modal=True,
                                   message_type=Gtk.MessageType.QUESTION,
                                   buttons=Gtk.ButtonsType.OK_CANCEL,
                                   text='Leave entertainment mode?')
        dialog.get_style_context().add_class('adega-dialog')
        dialog.format_secondary_text('Maintenance requires signing in to your Linux account at the login screen.')
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            self.maintenance_requested = True
            Gtk.main_quit()

    def reap(self):
        self.children = [process for process in self.children if process.poll() is None]
        return True

    def on_key(self, widget, event):
        key = event.keyval
        if self.active_app is not None:
            return True
        if key in (Gdk.KEY_Escape, Gdk.KEY_F11):
            return True
        pages = list(PAGES)
        if key in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3, Gdk.KEY_4):
            self.show_page(pages[key - Gdk.KEY_1])
            return True
        focus = self.get_focus()
        nav = list(self.tabs.values())
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and isinstance(focus, Gtk.Button):
            focus.clicked()
            return True
        if focus in self.tiles and key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            index = self.tiles.index(focus)
            if key == Gdk.KEY_Up and index < 4:
                self.tabs[self.page].grab_focus()
            elif key == Gdk.KEY_Down and index + 4 >= len(self.tiles):
                self.desktop.grab_focus()
            else:
                delta = {Gdk.KEY_Left:-1, Gdk.KEY_Right:1, Gdk.KEY_Up:-4, Gdk.KEY_Down:4}[key]
                target = index + delta
                if 0 <= target < len(self.tiles):
                    self.tiles[target].grab_focus()
            return True
        if focus in nav and key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Down):
            if key == Gdk.KEY_Down:
                self.tiles[0].grab_focus()
            else:
                i = nav.index(focus) + (-1 if key == Gdk.KEY_Left else 1)
                nav[i % len(nav)].grab_focus()
            return True
        if focus == self.desktop and key == Gdk.KEY_Up:
            self.tiles[-1].grab_focus()
            return True
        return False


if __name__ == '__main__':
    window = AdegaLauncher()
    window.show_all()
    window.tiles[0].grab_focus()
    bridge = None
    try:
        from kiosk_remote import start
        bridge = start(window, APPS, GLib.idle_add)
    except Exception as exc:
        # Local entertainment remains usable even if remote setup is incomplete.
        print('ADEGA bridge unavailable:', type(exc).__name__, file=sys.stderr)
    try:
        Gtk.main()
    finally:
        if bridge is not None:
            bridge.close()
    sys.exit(42 if window.maintenance_requested else 0)
