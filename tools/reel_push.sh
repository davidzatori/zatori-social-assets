#!/usr/bin/env bash
# Legt das Reel-Video auf einen eigenen Orphan-Branch (ohne Historie), damit main klein bleibt.
# Aufruf: tools/reel_push.sh posts/reels/2026-11-28-ki-abo-friedhof
# Branch: reel-<ordnername>. Nach dem Posten löschen: git push origin --delete reel-<ordnername>
set -euo pipefail
FOLDER="${1%/}"
NAME="$(basename "$FOLDER")"
BRANCH="reel-$NAME"
[ -f "$FOLDER/reel.mp4" ] || { echo "FEHLER: $FOLDER/reel.mp4 fehlt"; exit 1; }
TMP="$(mktemp -d)"
git worktree add --detach "$TMP" HEAD >/dev/null 2>&1
( cd "$TMP" && git checkout -q --orphan "$BRANCH" && git rm -rfq . >/dev/null 2>&1 || true
  mkdir -p "$FOLDER" && cp "$OLDPWD/$FOLDER/reel.mp4" "$FOLDER/reel.mp4"
  [ -f "$OLDPWD/$FOLDER/cover.jpg" ] && cp "$OLDPWD/$FOLDER/cover.jpg" "$FOLDER/cover.jpg"
  git add "$FOLDER" && git -c user.name="ZATORI Social Autopilot" -c user.email="noreply@zatoriai.com" commit -qm "Reel-Video $NAME"
  for i in 1 2 3 4; do git push -f origin "$BRANCH" && break || { echo "push retry $i"; sleep $((i*5)); }; done )
git worktree remove --force "$TMP"
git branch -D "$BRANCH" >/dev/null 2>&1 || true
echo "BRANCH=$BRANCH"
echo "VIDEO_URL=https://raw.githubusercontent.com/davidzatori/zatori-social-assets/$BRANCH/$FOLDER/reel.mp4"
