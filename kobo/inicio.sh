#!/bin/sh
# NickelMenu starts this script on demand. Only the temporary gadget is managed here.
set -eu
PATH=/sbin:/bin:/usr/sbin:/usr/bin
export PATH
BASE=/mnt/onboard/.adds/tintakobo
D=/tmp/tintakobo
LOG=/tmp/tintakobo.log
case "${1:-}" in
  status|estado)
    if [ -f "$LOG" ]; then tail -n 10 "$LOG"; else echo 'Kopendraw is idle'; fi
    exit 0 ;;
  stop|parar)
    if [ -d "$D" ]; then : >"$D/stop"; echo 'Stopping Kopendraw...'
    else echo 'Kopendraw is idle'; fi
    exit 0 ;;
esac
umask 077
mkdir "$D" 2>/dev/null || exit 1
exec >"$LOG" 2>&1
G= NIC= PREV= UDC= MOUNTED= OWN= BOUND=
cleanup() {
  result=$?
  trap - EXIT INT TERM HUP
  set +e
  [ -z "$NIC" ] || ifconfig "$NIC" down
  if [ "$OWN" = yes ]; then
    [ -z "$BOUND" ] || echo '' >"$G/UDC"
    rm -f "$G/configs/c.1/rndis.usb0"
    for part in configs/c.1/strings/0x409 configs/c.1 functions/rndis.usb0 strings/0x409; do
      if [ -d "$G/$part" ]; then rmdir "$G/$part"; fi
    done
    rmdir "$G"
  fi
  if [ -n "$PREV" ] && [ -f "$PREV/UDC" ] && [ -z "$(cat "$PREV/UDC")" ]; then
    echo "$UDC" >"$PREV/UDC" || echo 'Restart the reader to restore USB.'
  fi
  [ -z "$MOUNTED" ] || umount "$MOUNTED"
  [ ! -d "$D/cfg" ] || rmdir "$D/cfg"
  rm -f "$D/stop" "$D/agente"
  rmdir "$D"
  echo "Kopendraw stopped ($result)."
  if [ -d "$BASE" ]; then cp "$LOG" "$BASE/estado.log"; fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 1' INT TERM HUP
fail() { echo "$*"; exit 1; }
echo 'Kopendraw USB · Elipsa 2E'
grep -q ' /mnt/onboard ' /proc/mounts || fail 'Reader storage unavailable.'
grep -q '000000000389' /mnt/onboard/.kobo/version || fail 'This reader is not an N605.'
cp "$BASE/tinta-arm" "$D/agente"
chmod 700 "$D/agente"
# Skip buttons, controllers and keyboards. Probe both axes with EVIOCGABS.
EV=
for item in /sys/class/input/event*/device/name; do
  [ -r "$item" ] || continue
  name=$(cat "$item")
  case "$name" in
    *[Ee][Ll][Aa][Nn]*|*Stylus*|*stylus*|*Digitizer*|*Pen*) ;;
    *) continue ;;
  esac
  event=${item%/device/name}
  event=/dev/input/${event##*/}
  [ -c "$event" ] || continue
  if "$D/agente" --probe "$event"; then
    EV=$event
    echo "$name · $EV"
    case "$name" in *[Ee][Ll][Aa][Nn]*) break;; esac
  fi
done
[ -n "$EV" ] || fail 'Digitizer not found. USB is unchanged.'
set -- /sys/class/udc/*
[ "$#" = 1 ] && [ -d "$1" ] || fail 'Expected one USB controller.'
UDC=${1##*/}
ROOT=$(awk '$3=="configfs" {print $2; exit}' /proc/mounts)
if [ -z "$ROOT" ]; then
  mkdir "$D/cfg"
  mount -t configfs none "$D/cfg" || fail 'Could not mount configfs.'
  ROOT="$D/cfg"
  MOUNTED=$ROOT
fi
ROOT="$ROOT/usb_gadget"
[ -d "$ROOT" ] || fail 'Missing usb_gadget in configfs.'
G="$ROOT/tintakobo"
[ ! -d "$G" ] || fail 'A USB gadget is still active. Restart the Kobo.'
# Leave exported storage and other active peripherals alone.
IDLE=
for alt in "$ROOT"/*; do
  [ -f "$alt/UDC" ] || continue
  [ "$(cat "$alt/UDC")" = "$UDC" ] || continue
  for link in "$alt"/configs/*/*; do
    [ -L "$link" ] || continue
    case "$(readlink "$link")" in
      */mass_storage.*) ;;
      *) fail 'Another USB function is active. Stop it and try again.' ;;
    esac
  done
  for lun in "$alt"/functions/mass_storage.*/lun.*/file; do
    [ -f "$lun" ] || continue
    [ -z "$(cat "$lun")" ] || fail 'Storage active. Eject the reader and tap Cancel when reconnecting.'
  done
  IDLE=$alt
done
mkdir "$G" || fail 'Firmware does not allow a second USB gadget.'
OWN=yes
echo 0x1d6b >"$G/idVendor"
echo 0x0104 >"$G/idProduct"
echo 0x0200 >"$G/bcdUSB"
echo 0x0100 >"$G/bcdDevice"
echo 0xef >"$G/bDeviceClass"
echo 0x02 >"$G/bDeviceSubClass"
echo 0x01 >"$G/bDeviceProtocol"
mkdir "$G/strings/0x409"
echo TintaKobo >"$G/strings/0x409/manufacturer"
echo 'TintaKobo USB' >"$G/strings/0x409/product"
echo 'TK389USB01' >"$G/strings/0x409/serialnumber"
mkdir "$G/configs/c.1"
mkdir "$G/configs/c.1/strings/0x409"
echo 'TintaKobo RNDIS' >"$G/configs/c.1/strings/0x409/configuration"
echo 250 >"$G/configs/c.1/MaxPower"
FUN="$G/functions/rndis.usb0"
mkdir "$FUN" || fail 'Kernel could not create rndis.usb0.'
echo '02:7a:4b:38:90:01' >"$FUN/host_addr"
echo '02:7a:4b:38:90:02' >"$FUN/dev_addr"
ln -s "$FUN" "$G/configs/c.1/rndis.usb0"
if [ -n "$IDLE" ]; then
  echo '' >"$IDLE/UDC" || fail 'USB busy. Disconnect the cable and try again.'
  PREV=$IDLE
fi
echo "$UDC" >"$G/UDC" || fail 'The controller rejected RNDIS.'
BOUND=yes
i=0
while [ -z "$NIC" ] && [ "$i" -lt 6 ]; do
  for a in /sys/class/net/*/address; do
    [ "$(cat "$a" 2>/dev/null || true)" = '02:7a:4b:38:90:02' ] || continue
    nic=${a%/address}
    NIC=${nic##*/}
    break
  done
  i=$((i+1))
  [ -n "$NIC" ] || sleep 1
done
[ -n "$NIC" ] || fail 'RNDIS interface unavailable.'
echo "USB: $UDC · $NIC"
ifconfig "$NIC" 192.168.241.2 netmask 255.255.255.252 up
# Use the cable only. Leave Wi-Fi, SSH and Telnet alone.
"$D/agente" "$EV" "$NIC" < "$BASE/clave"
