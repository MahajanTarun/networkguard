#!/bin/sh
# Copies the prepared bundle to the device and installs it. Asks for your sudo password there.
# Usage: deploy.sh user@address [reset] [ssh options...]
set -eu
[ $# -ge 1 ] || { sed -n 2,3p "$0"; exit 2; }
target=$1
shift
mode=
if [ "${1:-}" = reset ]; then
	mode=reset
	shift
fi
bundle="$(cd "$(dirname "$0")/../.." && pwd)/data/device/bundle"
[ -d "$bundle" ] || { echo "prepare the bundle first, see docs/SMALL-DEVICE.md" >&2; exit 1; }

dir=$(ssh "$@" "$target" 'umask 077; mktemp -d')
COPYFILE_DISABLE=1 tar -C "$bundle" -czf - . | ssh "$@" "$target" "tar -xzf - -C '$dir'"
status=0
ssh -t "$@" "$target" "sudo sh '$dir/install.sh' $mode" || status=$?
ssh "$@" "$target" "rm -rf '$dir'"
exit $status
