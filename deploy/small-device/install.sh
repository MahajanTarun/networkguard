#!/bin/sh
# Installs or updates NetworkGuard's DNS filter as an OpenRC service on a small Linux device.
# Run as root from the bundle folder. An existing configuration is kept, so changes made in the
# dashboard survive; use "install.sh reset" to replace it with the one in the bundle.
set -eu
APP=/opt/networkguard
DATA=/var/lib/networkguard
cd "$(dirname "$0")"

[ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
if ! rc-service -q networkguard status 2>/dev/null && netstat -lnu | grep -q ':53 '; then
	echo "another DNS server already uses port 53" >&2
	exit 1
fi
chmod 755 AdGuardHome
./AdGuardHome --version # stops here if this processor or kernel cannot run it

rc-service -q networkguard stop 2>/dev/null || true
umask 077
mkdir -p "$APP" "$DATA/userfilters" "$DATA/data/filters"
cp AdGuardHome start.sh "$APP/"
chmod 755 "$APP" "$APP/AdGuardHome" "$APP/start.sh"
if [ "${1:-}" = reset ] || [ ! -s "$DATA/AdGuardHome.yaml" ]; then
	cp AdGuardHome.yaml "$DATA/AdGuardHome.yaml"
fi
cp compact.txt "$DATA/userfilters/ng-compact.txt"
# Also put the list where AdGuard Home loads it from, so it applies at once.
id=$(awk '/^filters:/{f=1;next} /^[^ ]/{f=0} f&&/name: /{n=$NF} f&&/ id: /&&n=="ng:compact"{print $NF}' "$DATA/AdGuardHome.yaml")
[ -z "$id" ] || cp compact.txt "$DATA/data/filters/$id.txt"

cp networkguard.initd /etc/init.d/networkguard
chmod 755 /etc/init.d/networkguard
rc-update -q add networkguard default
rc-service networkguard start

i=0
until nslookup example.com 127.0.0.1 >/dev/null 2>&1; do
	i=$((i + 1))
	[ "$i" -lt 30 ] || { echo "it does not answer; see /var/log/networkguard.log" >&2; exit 1; }
	sleep 1
done
echo "NetworkGuard is running"
