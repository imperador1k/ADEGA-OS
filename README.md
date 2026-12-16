# ADEGA OS

A living-room launcher for Linux. Pick a TV channel, start a game or play music, then return to the same full-screen menu. The launcher works locally and can also accept input from [ADEGA Remote for Android](https://github.com/imperador1k/Adega) through a companion service.

This repository contains the Linux session and launcher for a dedicated X11 kiosk. It runs on an existing Linux installation.

**Python 3 · GTK 3 · X11 · xfwm4 · Unix domain sockets**

## What happens when you open an app?

The tricky part is knowing when to bring the menu back. An app can hand off to another process and exit while its window is still on screen. It can also close a splash screen before opening its main window.

1. The [launcher](launcher.py) records the current X11 windows before starting an app such as Kodi, VLC or Steam.
2. The [window tracker](app_windows.py) watches for new windows. Once they disappear, it waits 400 ms before treating the app as closed. This gives a replacement window time to appear.
3. Pressing **← ADEGA** asks the window manager to close the new windows. The launcher keeps watching until they disappear.

The tracker treats **every window opened since launch** as part of the app. An unrelated window could receive a close request too. That is why the launcher needs a dedicated session.

## How the remote works

The [local bridge](backend/core_v2/kiosk_bridge.py) receives commands over a Unix domain socket. The [dispatcher](kiosk_remote.py) schedules launch and return actions on the GTK main loop. The [Linux adapter](backend/core_v2/linux_adapter.py) handles keyboard, pointer and audio controls. If the bridge fails to start, the local menu remains available.

## Before running the pilot

- Use a dedicated `adega-kiosk` account with an X11 display. [session.py](session.py) rewrites that account's XFCE shortcuts, starts xfwm4 and supervises the launcher. Five consecutive exits in under three seconds each stop the restart loop.
- The launcher uses PyGObject, GTK 3 and `wmctrl`. Remote input also requires `xdotool` and `pactl`.
- Check the application paths in [launcher.py](launcher.py). The menu expects separately installed apps and a dedicated Firefox executable under `/opt/adega-kiosk-pilot/`.
- The [desktop entry](reference/adega-kiosk.desktop) and [Firefox policies](reference/firefox-policies.json) are examples from the pilot. Review their paths and settings before using them.

## Try the window tracker without starting a kiosk

Run this from the repository root with Python 3. It simulates a splash screen giving way to a main window without opening or closing any real windows.

```sh
python3 - <<'PY'
from app_windows import WindowTracker

tracker = WindowTracker({1}, now=0)
assert tracker.observe({1, 2}, 0, 1.0) == "active"
assert tracker.observe({1}, 0, 1.1) == "waiting"
assert tracker.observe({1, 3}, 0, 1.3) == "active"
assert tracker.observe({1}, 0, 2.0) == "waiting"
assert tracker.observe({1}, 0, 2.5) == "done"
print("Window hand-off passed")
PY
```
