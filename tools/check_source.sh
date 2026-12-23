#!/bin/bash
# Run a fresh check of the sheriff's page and print the status. A healthy page takes under a
# minute; a dead one takes about 16 (exit 3 = still running after 100 s, so read it again later).
R=repos/jkburnett0808/spartanburg-mugshots-bot
WF=$R/actions/workflows/watch-source.yml
old=$(gh api "$WF/runs?per_page=1" --jq '.workflow_runs[0].id')
gh api -X POST "$WF/dispatches" -f ref=main || exit 1
for _ in $(seq 20); do
  sleep 5
  s=$(gh api "$WF/runs?per_page=1" --jq '.workflow_runs[0]|"\(.id) \(.status) \(.conclusion)"')
  [[ $s != "$old "* && $s == *" completed "* ]] && done=1 && break
done
echo "run: $s"
gh api "$R/contents/status.json?ref=source-status" -H "Accept: application/vnd.github.raw+json" | python3 -c 'import json,sys; d=json.load(sys.stdin); d.pop("known"); print(json.dumps(d))'
[ -n "$done" ] || exit 3
