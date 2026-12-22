#!/usr/bin/env bash
# Read-only preflight. Run with the maintenance account on the kiosk host.
set -euo pipefail
user=${ADEGA_KIOSK_USER:-adega-kiosk}
root=${ADEGA_PS2_ROOT:-/srv/adega/games/ps2}
app=net.pcsx2.PCSX2
uid=$(id -u "$user")
home=$(getent passwd "$user" | cut -d: -f6)
config=${ADEGA_PS2_CONFIG:-"$home/.var/app/$app/config/PCSX2"}
[[ $uid != 0 && $root = /* && $config = /* ]]
as_kiosk() {
  if [[ $(id -u) == "$uid" ]]; then "$@"
  else sudo -H -u "$user" -- env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"
  fi
}
as_kiosk flatpak info "$app" --show-version
as_kiosk flatpak info "$app" --show-permissions
as_kiosk test -r "$config/inis/PCSX2.ini"
as_kiosk test -r "$root/games"
as_kiosk test -x "$root/games"
as_kiosk python -B -c 'from gi.repository import Gio, GLib; import sqlite3'
for j in /dev/input/js[0-9]*; do
  if as_kiosk test -r "$j"; then echo "Comando acessível $j"; else echo "Sem acesso a $j"; fi
done
as_kiosk df -h "$home" "$root/games"
running=$(as_kiosk flatpak ps --columns=application)
if grep -Fxq "$app" <<<"$running"; then echo 'Fecha primeiro o PCSX2.'; exit 1; fi
# The v2.8.2 parser compares against -help, not --help.
help=$(as_kiosk timeout 15 flatpak run --env=QT_QPA_PLATFORM=offscreen "$app" -help 2>&1 || true)
for flag in -batch -fullscreen -bigpicture; do
  grep -F -- "$flag:" <<<"$help" || { echo "Não foi possível confirmar $flag"; exit 1; }
done
echo 'Pré-verificação concluída. Testa a BIOS, as gravações e os dois comandos na TV.'
