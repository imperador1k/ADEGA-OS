"""Track windows opened during one launch in the dedicated X11 pilot.
Not an authorization boundary; the kiosk session must remain isolated.
"""
import subprocess

# Short settling periods keep the overlay responsive without treating every
# temporary gap between application windows as a completed launch.
CLOSE_SETTLE_SECONDS = 0.20
WINDOW_SETTLE_SECONDS = 0.40


def parse_windows(output):
    result = set()
    for line in output.splitlines():
        fields = line.split(maxsplit=1)
        if fields and fields[0].lower().startswith('0x'):
            try:
                value = int(fields[0], 16)
            except ValueError:
                continue
            if 0 < value <= 0xffffffff:
                result.add(value)
    return result


def list_windows():
    result = subprocess.run(['wmctrl', '-l'], check=True, capture_output=True,
                            text=True, timeout=1)
    return parse_windows(result.stdout)


def close_window(window_id):
    # WM_DELETE_WINDOW via the window manager; no shell or force kill.
    if not isinstance(window_id, int) or not 0 < window_id <= 0xffffffff:
        raise ValueError('Invalid X11 window ID')
    subprocess.run(['wmctrl', '-ic', hex(window_id)], check=True,
                   capture_output=True, timeout=1)


class WindowTracker:
    def __init__(self, baseline, now):
        self.baseline = set(baseline)
        self.started = now
        self.seen = False
        self.empty_since = None
        self.closing = False

    def targets(self, windows):
        return set(windows) - self.baseline

    def observe(self, windows, child_code, now):
        if self.targets(windows):
            self.seen = True
            self.empty_since = None
            return 'active'
        if self.empty_since is None:
            self.empty_since = now
        if self.closing and now - self.empty_since >= CLOSE_SETTLE_SECONDS:
            return 'done'
        if self.seen and now - self.empty_since >= WINDOW_SETTLE_SECONDS:
            return 'done'
        if child_code is not None and now - self.empty_since >= 5 and now - self.started >= 5:
            return 'failed'
        return 'waiting'
