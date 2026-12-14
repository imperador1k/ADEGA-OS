#!/usr/bin/python
"""Local-only session pilot. No remote backend or password handling."""
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path

LAUNCHER = Path(__file__).resolve().with_name('launcher.py')

def supervise(wm, launch, sleep=time.sleep, clock=time.monotonic):
    short_failures = 0
    while wm.poll() is None:
        start = clock()
        with launch() as child:
            while child.poll() is None and wm.poll() is None:
                sleep(0.25)
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                return 1
            code = child.returncode
        if wm.poll() is not None:
            return 1
        if code == 42:
            return 0
        short_failures = short_failures + 1 if clock() - start < 3 else 0
        if short_failures >= 5:
            print('ADEGA: repeated launcher failures; returning to login.', file=sys.stderr)
            return 1
        sleep(0.5)
    return 1

def configure_shortcuts(run=subprocess.run):
    """Use kiosk account's own xfconf profile; do not modify system defaults."""
    base = ['/usr/bin/xfconf-query', '-c', 'xfce4-keyboard-shortcuts']
    result = run(base + ['-l'], check=True, capture_output=True, text=True)
    for provider in ('commands', 'xfwm4'):
        prefix = f'/{provider}/custom'
        if any(line.startswith(prefix + '/') for line in result.stdout.splitlines()):
            run(base + ['-p', prefix, '-r', '-R'], check=True)
        run(base + ['-p', prefix + '/override', '-n', '-t', 'bool', '-s', 'true'], check=True)
    # Keep normal window closing; directional input is handled by applications.
    for key, action in (('<Alt>F4', 'close_window_key'), ('Escape', 'cancel_key'),
                        ('Left', 'left_key'), ('Right', 'right_key'),
                        ('Up', 'up_key'), ('Down', 'down_key')):
        run(base + ['-p', '/xfwm4/custom/' + key, '-n', '-t', 'string', '-s', action], check=True)


def main():
    if pwd.getpwuid(os.getuid()).pw_name != 'adega-kiosk' or not os.environ.get('DISPLAY'):
        print('Only run from the ADEGA kiosk account in an X11 session.', file=sys.stderr)
        return 1
    try:
        configure_shortcuts()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f'ADEGA shortcut configuration failed: {exc}', file=sys.stderr)
        return 1
    # Keep the new session separate from XFCE's panel and desktop processes.
    with subprocess.Popen(['/usr/bin/xfwm4', '--compositor=off']) as wm:
        try:
            time.sleep(1)
            return supervise(wm, lambda: subprocess.Popen(['/usr/bin/python', str(LAUNCHER)]))
        finally:
            if wm.poll() is None:
                wm.terminate()
                try:
                    wm.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    wm.kill()
                    wm.wait()

if __name__ == '__main__':
    sys.exit(main())
