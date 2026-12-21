"""One focus chain over a persistent menu and cached page widgets."""
from datetime import datetime
import os
import time

from gi.repository import Gdk, GLib, Gtk

from .ambient import Ambient
from . import ps2
from .afterhours import CARD, open_tv, read_screen
from .settings import show_settings
from .status_bar import StatusBar
from . import smart_controls as smart
from .catalog import APPS, PAGES, clock_text
from .navigation import neighbour
from .theme import GOLD, MOTION, set_image, stylesheet, load_fonts
from .widgets import column, label, style, tile


class Screen:
    def px(self, n):
        return max(1, round(n * self.scale))

    def build(self):
        load_fonts()
        self.appearance = smart.load_appearance()
        Gtk.Settings.get_default().set_property('gtk-enable-animations', not self.appearance['reduced'])
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.scale = 1
        self.dimensions = None
        self.last_switch = 0
        self.resume_motion = None
        self.remembered = dict.fromkeys(PAGES, 0)
        self.tabs, self.shelves, self.cards = {}, {}, {}
        self.page = 'Home'
        self.tiles = []
        self.root = Gtk.Overlay()
        self.add(self.root)
        self.background = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                                    transition_duration=MOTION)
        self.background.set_valign(Gtk.Align.START)
        self.root.add(self.background)
        for page in PAGES:
            scene = style(style(Gtk.Box(), 'scene'), page)
            self.background.add_named(scene, page)
        self.layout = column()
        self.root.add_overlay(self.layout)
        self.header = Gtk.Box()
        self.layout.add(self.header)
        self.brand = Gtk.Box(valign=Gtk.Align.CENTER)
        self.mark = Gtk.Image()
        self.brand.add(self.mark)
        self.brand.add(label('ADEGA', 'brand'))
        self.header.pack_start(self.brand, False, False, 0)
        self.nav = Gtk.Box(valign=Gtk.Align.CENTER)
        self.header.set_center_widget(self.nav)
        for key, page in PAGES.items():
            button = style(Gtk.Button(), 'nav')
            items = column()
            items.add(label(page[0], 'navtext'))
            bar = style(Gtk.Box(halign=Gtk.Align.CENTER), 'bar')
            bar.set_size_request(24, 3)
            items.add(bar)
            button.add(items)
            button.get_accessible().set_name(page[0])
            button.connect('clicked', lambda _, k=key: self.show_page(k))
            self.nav.add(button)
            self.tabs[key] = button
        self.clockbox = Gtk.Box(valign=Gtk.Align.CENTER)
        self.date = label('', 'date')
        self.clock = label('', 'time')
        self.indicators = StatusBar(self)
        self.clockbox.add(self.indicators)
        stamp = column()
        stamp.add(self.clock)
        stamp.add(self.date)
        self.clock.set_xalign(1)
        self.date.set_xalign(1)
        self.clockbox.add(stamp)
        self.gear = style(Gtk.Button(), 'gear')
        self.cog = Gtk.Image()
        self.gear.add(self.cog)
        self.gear.get_accessible().set_name('Definições')
        self.gear.set_tooltip_text('Definições')
        self.gear.connect('clicked', lambda _: show_settings(self))
        self.clockbox.add(self.gear)
        self.header.pack_end(self.clockbox, False, False, 0)

        self.hero = column()
        self.hero.set_valign(Gtk.Align.CENTER)
        eyebrow = Gtk.Box()
        self.rule = style(Gtk.Box(valign=Gtk.Align.CENTER), 'rule')
        eyebrow.add(self.rule)
        self.eyebrow = label('', 'eyebrow')
        eyebrow.add(self.eyebrow)
        self.hero.add(eyebrow)
        self.title = label('', 'headline')
        self.hero.add(self.title)
        self.subtitle = label('', 'deck')
        self.hero.add(self.subtitle)
        self.layout.pack_start(self.hero, True, True, 0)
        self.section = label('', 'shelf')
        self.layout.add(self.section)
        self.grid = Gtk.Stack()
        self.layout.add(self.grid)
        for page, data in PAGES.items():
            shelf = Gtk.Grid(column_homogeneous=True, row_homogeneous=True)
            keys = (('afterhours','ps2') if page=='Gaming' else ()) + data[-1]
            cols = 5 if len(keys)==5 else 4 if len(keys) == 8 else 3 if len(keys) in (3, 6) else 4
            self.shelves[page] = shelf
            self.cards[page] = []
            for index, key in enumerate(keys):
                app = ps2.CARD if key=='ps2' else CARD if key=='afterhours' else APPS[key]
                button = tile(key, app, len(keys) <= 5)
                button.app_key = key
                if key=='ps2':
                    button.connect('clicked',lambda _:self.console.open())
                elif key=='afterhours':
                    button.connect('clicked',lambda _:open_tv(self))
                else:
                    button.connect('clicked', self.launch, app[0], app[-1])
                button.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
                button.connect('motion-notify-event', self.hover_card)
                shelf.attach(button, index % cols, index // cols, 1, 1)
                self.cards[page].append(button)
            self.grid.add_named(shelf, page)
        self.footer = Gtk.Box()
        for key, desc in (('← ↑ ↓ →', 'Navegar'), ('Enter', 'Abrir')):
            self.footer.add(style(Gtk.Label(label=key, valign=Gtk.Align.CENTER), 'key'))
            self.footer.add(label(desc, 'hint'))
        self.status = label('', 'hint')
        self.status.set_name('status')
        self.status.set_halign(Gtk.Align.CENTER)
        self.footer.pack_start(self.status, True, True, 0)
        # Maintenance lives in Settings > Energy; the gear is the bottom navigation target.
        self.invite=style(Gtk.Button(label='After Hours   ·   Abrir sala   [F8]'),'key')
        self.invite.set_no_show_all(True)
        self.invite.get_child().show()
        self.invite.connect('clicked',lambda _:open_tv(self))
        self.footer.pack_end(self.invite,False,False,0)
        from .local import wake_monitor
        display=self.get_display()
        def monitor_added(*_):
            if not self.closed:
                self.indicators.changed()
                self.run_job(wake_monitor,lambda _:None)
        handler=display.connect('monitor-added',monitor_added)
        self.connect('destroy',lambda *_:display.disconnect(handler))
        self.probing=False
        timer=GLib.timeout_add_seconds(6,self.poll_room)
        self.connect('destroy',lambda *_:GLib.source_remove(timer))
        self.layout.add(self.footer)
        self.busy = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.CROSSFADE,
                                 transition_duration=130, halign=Gtk.Align.CENTER,
                                 valign=Gtk.Align.CENTER)
        self.busy_label = label('', 'notice')
        self.busy.add(self.busy_label)
        self.root.add_overlay(self.busy)
        self.root.set_overlay_pass_through(self.busy, True)
        self.shade = style(Gtk.Box(), 'shade')
        self.shade.set_no_show_all(True)
        self.root.add_overlay(self.shade)
        self.ambient = Ambient(self,self.appearance['ambient']*60) if self.appearance['ambient'] else None
        self.focused = None
        self.connect('set-focus', self.focus_changed)
        self.connect('key-press-event', self.on_key)
        self.connect('size-allocate', self.on_size)
        self.show_page('Home', focus=False)
        monitor = self.get_display().get_primary_monitor() or self.get_display().get_monitor(0)
        self.on_size(self, monitor.get_geometry())

    def on_size(self, widget, allocation):
        size = allocation.width, allocation.height
        if self.dimensions == size or min(size) < 200:
            return
        self.dimensions = size
        self.scale = min(size[0] / 1366, size[1] / 768)
        px = self.px
        self.provider.load_from_data(stylesheet(self.scale,self.appearance['scene']))
        self.background.set_size_request(-1, int(size[1] * .64))
        self.layout.set_margin_start(int(size[0] * .052))
        self.layout.set_margin_end(int(size[0] * .052))
        self.layout.set_margin_top(px(29))
        self.layout.set_margin_bottom(px(26))
        set_image(self.cog, 'settings', px(25), GOLD)
        self.indicators.resize()
        self.clockbox.set_spacing(px(12))
        self.brand.set_spacing(px(11))
        self.nav.set_spacing(px(3))
        self.rule.set_size_request(px(42), px(2))
        self.eyebrow.set_margin_start(px(14))
        self.section.set_margin_bottom(px(16))
        self.footer.set_spacing(px(12))
        self.footer.set_margin_top(px(19))
        self.grid.set_size_request(-1, px(252))
        set_image(self.mark, 'arch', px(42), GOLD)
        for page, shelf in self.shelves.items():
            shelf.set_column_spacing(px(18))
            shelf.set_row_spacing(px(18))
            for card in self.cards[page]:
                art, _, _, colour = APPS.get(card.app_key,ps2.CARD if card.app_key=="ps2" else CARD)[2:-1]
                width = 94 if len(self.cards[page]) > 4 else 135
                set_image(card.picture, art, px(width), colour)

    def apply_appearance(self, value):
        self.appearance = smart.normalise(value)
        Gtk.Settings.get_default().set_property('gtk-enable-animations',not self.appearance['reduced'])
        self.provider.load_from_data(stylesheet(self.scale,self.appearance['scene']))
        delay = self.appearance['ambient']
        if self.ambient:
            self.ambient.wake()
            self.ambient.delay = delay*60
        elif delay:
            self.ambient = Ambient(self,delay*60)

    def poll_room(self):
        def available():
            return self.page=='Home' and not (self.closed or self.opening or self.active_app or self.modal)
        if not available():
            self.invite.hide()
        elif not self.probing:
            self.probing=True
            def finish(result=None):
                self.probing=False
                self.invite.set_visible(bool(available() and result and result[0]['phase']=='lobby'))
            self.run_job(lambda:read_screen(display=False),finish,finish)
        return True

    def tick(self):
        self.indicators.refresh()
        now = datetime.now()
        greeting, time, date = clock_text(now)
        if self.ambient and self.appearance['ambient']:
            self.ambient.check(now, time, date)
        self.eyebrow.set_text(PAGES[self.page][2] or greeting)
        self.clock.set_text(time)
        self.date.set_text(date)
        return True

    def show_page(self, page, focus=True):
        if self.active_app is not None or self.opening or self.modal:
            return
        self.wake()
        position = self.remembered[page]
        self.invite.hide()
        self.page = page
        self.tiles = self.cards[page]
        self.columns = 5 if len(self.tiles)==5 else 3 if len(self.tiles) in (3, 6) else 4
        for key, button in self.tabs.items():
            style(button, 'active', key == page)
        _, _, _, lead, tail, subtitle, section, _ = PAGES[page]
        self.tick()
        self.title.set_markup(f'{lead}<i><span foreground="{GOLD}">{tail}</span></i>')
        self.subtitle.set_text(subtitle)
        self.section.set_text(section)
        # A burst of key presses should not queue expensive full-scene blends.
        now = time.monotonic()
        width, height = self.dimensions or (0, 0)
        large = width * height * self.get_scale_factor() ** 2 > 1920 * 1080
        quick = now - self.last_switch < .38
        mode = Gtk.StackTransitionType.NONE if large or quick or self.appearance['reduced'] else Gtk.StackTransitionType.CROSSFADE
        if quick:
            style(self.layout, 'rapid')
            if self.resume_motion:
                GLib.source_remove(self.resume_motion)
            self.resume_motion = GLib.timeout_add(400, self.finish_burst)
        self.background.set_visible_child_full(page, mode)
        self.last_switch = now
        self.grid.set_visible_child_name(page)
        self.status.set_text('')
        self.remembered[page] = position
        if focus:
            self.focus_card()

    def finish_burst(self):
        self.resume_motion = None
        if not self.closed:
            style(self.layout, 'rapid', False)
        return False

    def focus_card(self):
        self.tiles[self.remembered[self.page]].grab_focus()

    def focus_changed(self, window, focus):
        if self.focused is not None:
            style(self.focused, 'focused', False)
        self.focused = focus
        if focus is not None:
            style(focus, 'focused')
            if focus in self.tiles:
                self.remembered[self.page] = self.tiles.index(focus)

    def wake(self):
        return bool(self.ambient and self.ambient.wake())

    def hover_card(self, card, event):
        self.wake()
        if (card in self.tiles
                and not self.modal and not self.opening and not self.active_app):
            card.grab_focus()
        return False

    def availability(self, found):
        for cards in self.cards.values():
            for card in cards:
                key = card.app_key
                if key=="ps2": continue
                available = found.get(key, True)
                text = APPS.get(key,CARD)[1] if available else 'Indisponível'
                card.detail.set_text(text)
                style(card.detail, 'missing', not available)
                card.get_accessible().set_description(text)
        self.available = found

    def on_key(self, widget, event):
        if self.wake():
            return True
        key = event.keyval
        if getattr(self,"console",None) and self.console.page and not (self.opening or self.active_app):
            return self.console.key(Gdk.keyval_name(key))
        if self.active_app or self.opening or self.modal or self.maintenance_requested:
            return True
        if key==Gdk.KEY_F8 and self.invite.get_visible():
            open_tv(self)
            return True
        if key in (Gdk.KEY_Escape, Gdk.KEY_F11):
            return True
        if Gdk.KEY_1 <= key < Gdk.KEY_1 + len(PAGES):
            self.show_page(list(PAGES)[key - Gdk.KEY_1])
            return True
        focus = self.get_focus()
        nav = list(self.tabs.values())
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            if isinstance(focus, Gtk.Button) and focus.is_sensitive():
                focus.clicked()
            return True
        directions = {Gdk.KEY_Left: 'left', Gdk.KEY_Right: 'right',
                      Gdk.KEY_Up: 'up', Gdk.KEY_Down: 'down'}
        if key not in directions:
            return False
        direction = directions[key]
        if focus in self.tiles:
            to = neighbour(self.tiles.index(focus), direction, len(self.tiles), self.columns)
            if to == 'tabs':
                self.tabs[self.page].grab_focus()
            elif to == 'utility':
                self.gear.grab_focus()
            else:
                self.tiles[to].grab_focus()
        elif focus == self.gear:
            if direction == 'left':
                nav[-1].grab_focus()
            elif direction in ('up','down'):
                self.focus_card()
        elif focus == nav[-1] and direction == 'right':
            self.gear.grab_focus()
        elif focus in nav:
            if direction == 'down':
                self.show_page(list(PAGES)[nav.index(focus)])
            elif direction in ('left', 'right'):
                index = nav.index(focus) + (-1 if direction == 'left' else 1)
                nav[max(0, min(len(nav) - 1, index))].grab_focus()
        else:
            self.focus_card()
        return True
