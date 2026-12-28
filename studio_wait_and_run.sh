#!/bin/sh
# Runs ON the Studio, from ~/idea4005/companion: waits for every job already running and every waiter already queued, then runs the grid.
# start with: nohup caffeinate -s -i sh studio_wait_and_run.sh > ../run.log 2>&1 &
cd "$(dirname "$0")" || exit 1
V="$HOME/idea4005/venv"
# waiters queued before this one keep their place: this run starts only after they have exited
AHEAD=$(ps -Ao pid,command | grep -E '[w]ait_and_run|[w]ait_then|[r]cd_after' | awk '{print $1}' | while read -r p; do
  d=$(lsof -a -p "$p" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p'); echo "$d" | grep -q idea4005 || echo "$p"; done | tr '\n' ' ')
echo "$(date) queued behind waiters: ${AHEAD:-none}"
busy() {
  n=$(ps -Ao command | grep -iE '[p]ython|[l]lama-|[m]lx_lm|[r]un_both' | grep -v 'idea4005' | grep -v 'http.server' | grep -c .)
  for p in $AHEAD; do kill -0 "$p" 2>/dev/null && n=$((n + 1)); done
  echo "$n"
}
free=0
while [ "$free" -lt 2 ]; do
  b=$(busy)
  if [ "$b" -eq 0 ]; then free=$((free + 1)); else free=0; echo "$(date) busy: $b other job processes"; fi
  [ "$free" -lt 2 ] && sleep 300
done
echo "$(date) free; starting on $(hostname)"
PY="$V/bin/python" WORKERS=12 sh run_all.sh ../raw ../work || echo "RUN FAILED $(date)"
