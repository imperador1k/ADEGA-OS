"""Optional, passive idle scene. Never asks the window manager for focus."""
import time

from gi.repository import Gdk, Gtk
from .widgets import column, label, style


class Ambient:
    def __init__(self, window, seconds):
        self.window = window
        self.delay = seconds
        self.last = time.monotonic()
        self.frame = style(style(Gtk.EventBox(), 'scene'), 'Home')
        self.frame.set_no_show_all(True)
        self.frame.add_events(Gdk.EventMask.POINTER_MOTION_MASK |
                              Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK)
        self.frame.connect('motion-notify-event', self.wake)
        self.frame.connect('button-press-event', self.wake)
        self.frame.connect('scroll-event', self.wake)
        self.panel = column()
        self.panel.set_halign(Gtk.Align.START)
        self.panel.set_valign(Gtk.Align.CENTER)
        self.panel.add(label('A D E G A', 'eyebrow'))
        self.clock = label('', 'headline')
        self.day = label('', 'deck')
        self.panel.add(self.clock)
        self.panel.add(self.day)
        self.panel.show_all()
        self.frame.add(self.panel)
        window.root.add_overlay(self.frame)
        window.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK)
        for event in ('motion-notify-event', 'button-press-event', 'scroll-event'):
            window.connect(event, self.wake)
        self.position = -1

    def wake(self, *_):
        self.last = time.monotonic()
        if self.frame.get_visible():
            self.frame.hide()
            return True
        return False

    def check(self, now, clock, day):
        w = self.window
        if w.opening or w.active_app or w.modal or not w.is_active():
            self.wake()
            return
        if time.monotonic() - self.last < self.delay:
            return
        self.clock.set_text(clock)
        self.day.set_text(day)
        # Shift the entire composition occasionally, without a continuous timer.
        slot = now.minute // 5
        if self.position != slot:
            self.position = slot
            for key in ('Home', 'Music', 'Gaming'):
                style(self.frame, key, key == ('Home', 'Music', 'Gaming')[slot % 3])
            self.panel.set_margin_start(w.px(84 + slot % 4 * 13))
            self.panel.set_margin_top(w.px(slot % 3 * 38))
        self.frame.show()
