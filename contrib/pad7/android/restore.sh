#!/bin/bash
# Restores everything the debloat removed. Usage: ./restore.sh <adb-serial> [list...]
# Default: both batches (debloat-list.txt, debloat2-list.txt). Pass a list file to restore just that batch.
ADB=${ADB:-adb}
S=${1:?usage: restore.sh <adb-serial> [list...]}; shift
D=$(dirname "$(readlink -f "$0")")
lists=("$@"); [ ${#lists[@]} -gt 0 ] || lists=("$D/debloat-list.txt" "$D/debloat2-list.txt")
for l in "${lists[@]}"; do
  for p in $(grep -v -E "^(#|$)" "$l"); do "$ADB" -s "$S" shell cmd package install-existing "$p"; done
done
