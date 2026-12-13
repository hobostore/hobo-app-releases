#!/usr/bin/env bash
set -euo pipefail
[[ "$GITHUB_REPOSITORY" == hobostore/hobo-app-releases && "$GITHUB_ACTOR" == hobostore && "$GITHUB_TRIGGERING_ACTOR" == hobostore && "$GITHUB_REF" == refs/heads/main ]]
[[ "$TAG" =~ ^android-r[1-9][0-9]{0,8}$ && "$APK_NAME" =~ ^[a-z][a-z0-9-]{1,31}-[1-9][0-9]{0,9}\.apk$ && "$APK_SHA" =~ ^[a-f0-9]{64}$ ]]
[[ "$MODE" == check || "$MODE" == publish ]]
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/draft"
buildtools="$ANDROID_HOME/build-tools/34.0.0"
if [[ ! -x "$buildtools/aapt2" ]]; then
  sdkmanager=$(command -v sdkmanager || true)
  [[ -n "$sdkmanager" ]] || sdkmanager="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
  "$sdkmanager" --sdk_root="$ANDROID_HOME" "build-tools;34.0.0" </dev/null
fi
tools="$buildtools/aapt2"
[[ -x "$tools" && -f "${tools%/*}/lib/apksigner.jar" ]]
gh release view "$TAG" --json tagName,isDraft,isPrerelease,assets > "$tmp/release.json"
python release-tools/review.py "$tmp/release.json" "$TAG" "$APK_NAME" "$APK_SHA"
gh release download "$TAG" --pattern '*' --dir "$tmp/draft"
python release-tools/review.py "$tmp/release.json" "$TAG" "$APK_NAME" "$APK_SHA" --files "$tmp/draft"
previous=(--first)
[[ ! -f live/studio-apps.json ]] || previous=(--previous live/studio-apps.json)
# Allow a retry after a successful commit if deployment was interrupted, not an overwrite.
already=$(python - "$TAG" "$APK_SHA" <<'PY'
import json,sys
from pathlib import Path
ps=[Path('live/studio-apps.json'),Path('live/catalog.json')]
print('yes' if any(p.exists() and any(x['tag']==sys.argv[1] and x['sha256']==sys.argv[2] for x in json.loads(p.read_text())['apps']) for p in ps) else 'no')
PY
)
if [[ "$already" == no ]]; then
 if python -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["id"] not in json.load(open("release-tools/legacy-pins.json")))' "$tmp/draft/listing.json"; then
  python release-tools/stage-legacy-release.py --previous live/catalog.json --apk "$tmp/draft/$APK_NAME" --listing "$tmp/draft/listing.json" --icon "$tmp/draft/icon.png" --tag "$TAG" --out "$tmp/next" --aapt2 "$tools" --apksigner-jar "${tools%/*}/lib/apksigner.jar"
 else
 python release-tools/stage-studio-release.py "${previous[@]}" --apk "$tmp/draft/$APK_NAME" --listing "$tmp/draft/listing.json" --icon "$tmp/draft/icon.png" --tag "$TAG" --out "$tmp/next" --aapt2 "$tools" --apksigner-jar "${tools%/*}/lib/apksigner.jar"
 python - "$tmp/next/live/studio-apps.json" "$TAG" "$APK_SHA" <<'PY'
import json,sys
from pathlib import Path
load=lambda p:json.loads(Path(p).read_text())['apps']
studio=load(sys.argv[1])
community=load('live/community.json')
legacy=load('live/catalog.json')
legacy_pkg={'au.wattle.keys.tap','com.blackbox.app','social.hobo.stringlight','studio.sudonym.home','social.hobo.afterthebell.props102','org.waracing.vehiclelab.vulkan'}
ids={x['id'] for x in community+legacy}
packages={x['package'] for x in community}|legacy_pkg
changed=[x for x in studio if x['tag']==sys.argv[2] and x['sha256']==sys.argv[3]]
assert len(changed)==1 and changed[0]['id'] not in ids and changed[0]['package'] not in packages, 'First-party listing collides with existing app'
PY
 fi
 test -f "$tmp/next/releases/$TAG/$APK_NAME"
fi
printf 'Reviewed %s / %s at SHA-256 %s.\n' "$TAG" "$APK_NAME" "$APK_SHA" >> "$GITHUB_STEP_SUMMARY"
[[ "$MODE" == publish ]] || exit 0
# Never change releases if Pages has not first been switched and baseline deployment tested.
[[ "$(gh api "repos/$GITHUB_REPOSITORY/pages" --jq .build_type)" == workflow ]]
[[ "${PAGES_BASELINE_VERIFIED:-}" == yes ]] || { echo "Owner has not marked the baseline Pages deployment verified"; exit 1; }
gh release view "$TAG" --json tagName,isDraft,isPrerelease,assets > "$tmp/again.json"
cmp "$tmp/again.json" "$tmp/release.json" || { echo "Draft changed after review"; exit 1; }
if [[ "$(gh release view "$TAG" --json isDraft --jq .isDraft)" == true ]]; then
 gh release edit "$TAG" --draft=false --latest=false
fi
curl -fSL --retry 3 --retry-all-errors --max-time 120 "https://github.com/hobostore/hobo-app-releases/releases/download/$TAG/$APK_NAME" -o "$tmp/public.apk"
printf '%s  %s\n' "$APK_SHA" "$tmp/public.apk" | sha256sum -c -
if [[ "$already" == no ]]; then
 cp "$tmp/next/live/"* live/
 git add -- live/
 git -c user.name='Hobo Store Releases' -c user.email='41898282+github-actions[bot]@users.noreply.github.com' commit -m "Publish studio listing for $APK_NAME"
 git push origin HEAD:refs/heads/main
fi
printf 'sha=%s\n' "$(git rev-parse HEAD)" >> "$GITHUB_OUTPUT"
