#!/bin/sh
# Full study on a machine with >= 12 cores. usage: PY=python3 WORKERS=16 sh run_all.sh <raw data dir> <work dir>
set -e
cd "$(dirname "$0")"
PY=${PY:-python3}; RAW=$1; W=$2; N=${WORKERS:-12}; GTFO=$RAW/gtfo/_gtfobins
for t in test_shellcmd test_miner test_lists; do "$PY" tests/$t.py; done
[ -s "$W/derived/openhands.npz" ] || "$PY" -m allowmine.extract "$RAW" "$W/derived" --workers 4
mkdir -p "$W/pilot"; "$PY" -m allowmine.pilot_subset "$W/derived" "$W/pilot"
"$PY" -m allowmine.keep_typos "$W/derived" "$W/typos"
for j in "$W/derived sweagent" "$W/derived openhands" "$W/typos sweagent"; do set -- $j; [ -s "$1/$2.idx.npz" ] || "$PY" -m allowmine.index "$1" "$2"; done
"$PY" -m allowmine.study "$W/derived" "$GTFO" "$W/out" --workers "$N" --reps "${REPS:-10}"
"$PY" -m allowmine.study "$W/typos" "$GTFO" "$W/out_typos" --workers "$N" --reps "${REPS:-10}" --datasets sweagent
echo "ALL FINISHED $(date)"
