#!/bin/sh
# Speichert Ergebnisse ins Repository: sh sichern.sh "Nachricht" Ordner...
set -e
msg="$1"; shift
git config user.name "ki-video-bot"
git config user.email "bot@users.noreply.github.com"
git add "$@"
git diff --cached --quiet && exit 0
git commit -qm "$msg"
git pull -q --rebase --autostash -X theirs
git push -q
