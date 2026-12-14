"""Measure the local GTK process only. Run on a private Xvfb display with PYTHONPATH set."""
import os
import resource
import statistics
import time

if os.geteuid() == 0 or os.getenv('ADEGA_TEST_XVFB') != '1':
    raise SystemExit('Executa num Xvfb de teste como utilizador comum.')

start = time.perf_counter()
import launcher
from gi.repository import GLib, Gtk

window = launcher.AdegaLauncher()
timings = []


def usage():
    return (time.process_time() - cpu) * 100 / (time.monotonic() - wall)


def idle():
    global cpu, wall
    cpu, wall = time.process_time(), time.monotonic()
    GLib.timeout_add(3000, navigate)


def navigate():
    global cpu, wall
    print(f'idle {usage():.2f}%')
    cpu, wall = time.process_time(), time.monotonic()
    GLib.timeout_add(200, move)


def move():
    if len(timings) == 20:
        print(f'navigation {usage():.2f}%, peak RSS {resource.getrusage(0).ru_maxrss / 1024:.1f} MiB')
        print(f'show_page median {statistics.median(timings):.2f} ms')
        Gtk.main_quit()
        return False
    page = list(launcher.PAGES)[(len(timings) + 1) % 4]
    before = time.perf_counter()
    window.show_page(page)
    timings.append((time.perf_counter() - before) * 1000)
    return True


def mapped(*_):
    print(f'map {1000 * (time.perf_counter() - start):.1f} ms')
    GLib.timeout_add(1200, idle)


window.connect('map-event', mapped)
window.show_all()
window.tiles[0].grab_focus()
Gtk.main()
