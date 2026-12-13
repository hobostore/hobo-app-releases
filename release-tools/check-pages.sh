#!/usr/bin/env bash
set -euo pipefail
base=https://hobostore.github.io/hobo-app-releases
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mapfile -t media < <(find live -maxdepth 1 -type f \( -name '*.png' -o -name '*.webp' \) | sort)
for delay in 0 5 10 20 30; do
 sleep "$delay"
 ok=yes
 for f in live/index.html live/catalog.json live/community.json live/store-update.json live/store-update-v2.json live/studio-apps.json store-test/index.html store-test/catalog.json "${media[@]}"; do
  [[ -f "$f" ]] || continue
  if ! curl -fsSL --max-time 12 "$base/$f?verify=$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT-$delay" -o "$tmp/current" || ! cmp -s "$f" "$tmp/current"; then ok=no;break;fi
 done
 if [[ "$ok" == yes ]]; then echo 'Verified served Pages files match release revision'; exit 0;fi
done
echo 'Pages was requested, but the expected revision has not been verified publicly.' >&2
exit 1
