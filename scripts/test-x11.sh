#!/bin/sh
# Use a private display, account settings and D-Bus. Never start session.py.
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
trap 'sleep .4; rm -rf -- "$temp"' EXIT
export HOME=$temp XDG_CACHE_HOME=$temp/cache XDG_CONFIG_HOME=$temp/config XDG_RUNTIME_DIR=$temp
export GDK_BACKEND=x11 NO_AT_BRIDGE=1 PYTHONDONTWRITEBYTECODE=1
xvfb-run -a -s "-screen 0 ${SIZE:-1366x768}x24 -nolisten tcp" dbus-run-session -- sh -ec '
  xfwm4 --compositor=off &
  for n in 1 2 3 4 5 6 7 8 9 10; do
    wmctrl -m 2>/dev/null | grep -iq xfwm && break
    sleep .5
  done
  wmctrl -m | grep -iq xfwm
  ADEGA_TEST_XVFB=1 "${PYTHON:-python3}" -m unittest discover -s tests -v
'
