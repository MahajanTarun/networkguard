#!/usr/bin/env bash
# M0 tests S1-S3: AdGuard Home with about 1.36 million rules, client tags and local lists.
# Runs on an internal Docker network, publishes no ports and never touches the host's DNS.
# Usage: ./run.sh [results-file]
set -euo pipefail
cd "$(dirname "$0")"
IMAGE=${IMAGE:-adguard/adguardhome:v1.0.3}; CPUS=${CPUS:-2}; MEM=${MEM:-3g}
OUT=${1:-/dev/null}; W=$(mktemp -d); PW=$(openssl rand -hex 12)
cleanup() {
  docker rm -f ng-m0-cli ng-m0-net ng-m0-side ng-m0-agh >/dev/null 2>&1 || true
  docker network rm ng-m0 >/dev/null 2>&1 || true
  docker volume rm ng-m0-files >/dev/null 2>&1 || true
  rm -rf "$W"
}
trap cleanup EXIT
py() { docker exec ng-m0-cli python -u "/d/$1" "${@:2}"; }
mem() { docker exec ng-m0-agh sh -c 'awk "/^anon /{printf \"in use %.0f MiB, \",\$2/1048576}" /sys/fs/cgroup/memory.stat; awk "{printf \"peak %.0f MiB\n\",\$1/1048576}" /sys/fs/cgroup/memory.peak'; }

main() {
  echo "date $(date -u +%FT%TZ), host $(uname -sm), image $IMAGE, limits $CPUS CPUs $MEM"
  mkdir "$W/raw"
  local base=https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/adblock pids=()
  for n in multi tif.mini nsfw gambling doh-vpn-proxy-bypass; do
    curl -sf --compressed --max-time 120 -o "$W/raw/$n.txt" "$base/$n.txt" & pids+=($!)
  done
  for p in "${pids[@]}"; do wait "$p"; done
  python3 -I prepare_lists.py "$W/raw" "$W/lists"

  docker network create --internal --subnet 10.231.0.0/16 ng-m0 >/dev/null
  docker volume create ng-m0-files >/dev/null
  { COPYFILE_DISABLE=1 tar -cf - -C "$W" lists; } | docker run --rm -i -v ng-m0-files:/d alpine:3.20 tar -xf - -C /d
  { COPYFILE_DISABLE=1 tar -cf - ./*.py; } | docker run --rm -i -v ng-m0-files:/d alpine:3.20 tar -xf - -C /d
  docker run -d --name ng-m0-agh --network ng-m0 --ip 10.231.0.2 --cpus "$CPUS" --memory "$MEM" "$IMAGE" >/dev/null
  docker run -d --name ng-m0-side --network container:ng-m0-agh -v ng-m0-files:/d:ro python:3.14-slim \
    sh -c 'ln -s /d/lists /lists; exec python -u /d/fake_upstream.py' >/dev/null
  docker run -d --name ng-m0-net --network ng-m0 --ip 10.231.0.3 --cap-add NET_ADMIN alpine:3.20 \
    sh -c 'for i in 10.5 20.5 30.5 99.5 49.5 50.5 66.5 50.9; do ip addr add 10.231.$i/16 dev eth0; done; sleep 3600' >/dev/null
  docker run -d --name ng-m0-cli --network container:ng-m0-net -e PW="$PW" -v ng-m0-files:/d:ro python:3.14-slim \
    sh -c 'ln -s /d/lists /lists; sleep 3600' >/dev/null
  sleep 3

  py setup_clients.py; echo "memory, no lists: $(mem)"
  for n in baseline nsfw gambling bypass; do py add_list.py "$n"; echo "memory after $n: $(mem)"; done
  # the API reports lists seconds before they are enforced; this also waits for enforcement
  py check_activation.py 3
  py check_policy.py
  py check_swap.py; echo "memory after list swap: $(mem)"
  docker run --rm -v ng-m0-files:/d alpine:3.20 sh -c 'echo "||brand-new-domain.test^\$ctag=user_child" >> /d/lists/nsfw.txt'
  py check_refresh.py; echo "memory after refresh: $(mem)"
  py check_restart.py & local r=$!; sleep 4; docker restart -t 5 ng-m0-agh >/dev/null; wait $r
  docker restart -t 1 ng-m0-side >/dev/null; sleep 5; echo "memory after restart: $(mem)"
  py latency.py full
}
main 2>&1 | tee "$OUT"
