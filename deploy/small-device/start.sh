#!/bin/sh
# Under memory pressure, other programs should go before the DNS server.
echo -900 >/proc/self/oom_score_adj 2>/dev/null
# Go keeps a lot of spare memory unless told not to.
export GOMEMLIMIT=150MiB GOGC=30
# The dashboard answers on this device only.
exec /opt/networkguard/AdGuardHome --no-check-update --work-dir /var/lib/networkguard \
	--config /var/lib/networkguard/AdGuardHome.yaml --web-addr 127.0.0.1:3000
