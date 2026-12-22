"""Non-grabbing joydev input. Each device owns its own edges and chord."""

import os
import struct
from pathlib import Path
from gi.repository import Gio, GLib

BUTTONS = (
    "options",
    "back",
    "play",
    "star",
    "prev",
    "next",
    None,
    None,
    "select",
    "start",
)


class Pad:
    def __init__(self, emit):
        self.emit = emit
        self.down = set()
        self.timer = None

    def event(self, kind, number, value):
        if kind == 2 and number in (0, 1, 6, 7):
            for sign in (-1, 1):
                code = number, sign
                if value * sign < 10000:
                    self.down.discard(code)
                elif value * sign > 20000 and code not in self.down:
                    self.down.add(code)
                    self.emit((("left", "right"), ("up", "down"))[number % 2][sign > 0])
        if kind != 1 or number >= len(BUTTONS):
            return
        if not value:
            self.down.discard(number)
            if number in (8, 9):
                self.cancel()
        elif number not in self.down:
            self.down.add(number)
            if number in (8, 9):
                if {8, 9} <= self.down:
                    self.timer = GLib.timeout_add(2000, self.exit)
            elif BUTTONS[number]:
                self.emit(BUTTONS[number])

    def exit(self):
        self.timer = None
        self.emit("exit")
        return False

    def cancel(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None


class Pads:
    def __init__(self, emit, changed):
        self.items = {}
        self.emit, self.changed = emit, changed
        self.monitor = None
        try:
            self.monitor = Gio.File.new_for_path("/dev/input").monitor_directory(
                0, None
            )
            self.monitor.connect("changed", self.refresh)
        except GLib.Error:
            pass
        self.refresh()

    def refresh(self, *_):
        for path in Path("/dev/input").glob("js[0-9]*"):
            if path in self.items:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            except OSError:
                continue
            watch = GLib.io_add_watch(
                fd,
                GLib.PRIORITY_DEFAULT,
                GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR,
                self.read,
                path,
            )
            self.items[path] = fd, Pad(self.emit), watch
        self.changed(len(self.items))

    def read(self, fd, condition, path):
        try:
            data = os.read(fd, 512)
            if data:
                for _, v, t, n in struct.iter_unpack("IhBB", data):
                    self.items[path][1].event(t, n, v)
                return True
        except BlockingIOError:
            return True
        except OSError:
            pass
        self.items.pop(path)[1].cancel()
        os.close(fd)
        self.changed(len(self.items))
        return False

    def close(self):
        if self.monitor:
            self.monitor.cancel()
        for fd, pad, watch in self.items.values():
            GLib.source_remove(watch)
            pad.cancel()
            os.close(fd)
        self.items.clear()
