#!/bin/bash
# common.sh - sourced by the run scripts: build a C program and run it on all cores under the power wrapper.

LAB3="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export OMP_NUM_THREADS=$(nproc)

# -O3 includes vectorisation (NEON). Never add -ffast-math: it lets the compiler rewrite the FLOPs.
CFLAGS="-O3 -mcpu=cortex-a76 -ffp-contract=fast -fopenmp"

# Rest state before every measurement: both conditions must hold for REST_SECONDS in a row
BUSY_LIMIT=5         # %: CPU use by anything (sampled every second)
TEMP_LIMIT=59        # C: maximum chip temperature
REST_SECONDS=5       # s: consecutive seconds both conditions must hold
REST_MAX=180         # s: give up waiting after this
OTHER_LIMIT=5        # %: warn if other programs used more CPU than this during a run

POLICY=/sys/devices/system/cpu/cpufreq/policy0
HZ=$(getconf CLK_TCK)

[[ $EUID -ne 0 ]] || { echo "ERROR: do not run this with sudo." >&2; exit 1; }

# build <dir> <name>: <dir>/src/<name>.c -> <dir>/build/<name>
build() {
  mkdir -p "$1/build"
  gcc $CFLAGS "$1/src/$2.c" -o "$1/build/$2" || exit 1
}

temp() { vcgencmd measure_temp | tr -dc '0-9.'; }
throttled() { vcgencmd get_throttled | cut -d= -f2; }
frequency() { echo "$(( $(cat $POLICY/scaling_cur_freq) / 1000 )) MHz ($(cat $POLICY/scaling_governor))"; }

# cpu_busy: % of CPU time not idle over the next second
cpu_busy() {
  local a b
  a=$(head -1 /proc/stat); sleep 1; b=$(head -1 /proc/stat)
  awk -v a="$a" -v b="$b" 'BEGIN {
    split(a, x); split(b, y)
    for (i = 2; i <= 9; i++) total += y[i] - x[i]          # user .. steal
    idle = (y[5] - x[5]) + (y[6] - x[6])                     # idle + iowait
    printf "%d", (total > 0) ? 100 * (total - idle) / total : 0 }'
}

# rest_state: wait until the CPU is idle AND the chip has cooled down,
# both holding for REST_SECONDS consecutive seconds
rest_state() {
  local ok=0 waited=0 busy t
  while (( ok < REST_SECONDS )); do
    busy=$(cpu_busy); t=$(temp)                           # cpu_busy takes 1 s
    if (( busy <= BUSY_LIMIT )) && awk -v a="$t" -v b="$TEMP_LIMIT" 'BEGIN {exit !(a <= b)}'; then
      (( ok++ ))
    else
      ok=0
    fi
    printf "\rWaiting for rest state: CPU %2d%% busy (limit %d%%), %s C (limit %s C) - %d/%d s   " "$busy" "$BUSY_LIMIT" "$t" "$TEMP_LIMIT" "$ok" "$REST_SECONDS"
    if (( ++waited >= REST_MAX && ok < REST_SECONDS )); then
      echo; echo "ERROR: no rest state after $REST_MAX s. Close other programs (browser, VS Code, ...) and check the fan (./run.sh status)." >&2
      exit 1
    fi
  done
  echo
  FREQ=$(frequency); TEMP_START=$t
}

# load_start / load_stop: CPU used by OTHER programs during a run, in % of all cores.
# Total CPU busy time (/proc/stat) minus the CPU time of our own children (benchmark + sampler).
busy_seconds() { awk -v hz=$HZ 'NR == 1 {print ($2 + $3 + $4 + $7 + $8 + $9) / hz}' /proc/stat; }
child_seconds() { awk -v hz=$HZ '{print ($16 + $17) / hz}' /proc/$$/stat; }   # cutime + cstime of this script
load_start() { LOAD_BUSY=$(busy_seconds); LOAD_OURS=$(child_seconds); LOAD_T=$(date +%s.%N); }
load_stop() {
  OTHER_PCT=$(awk -v b0=$LOAD_BUSY -v b1=$(busy_seconds) -v o0=$LOAD_OURS -v o1=$(child_seconds) \
                  -v t0=$LOAD_T -v t1=$(date +%s.%N) -v n=$(nproc) \
                  'BEGIN {v = 100 * ((b1 - b0) - (o1 - o0)) / ((t1 - t0) * n); printf "%.1f", v < 0 ? 0 : v}')
  awk -v v=$OTHER_PCT -v l=$OTHER_LIMIT 'BEGIN {exit !(v > l)}' && LOAD_WARNING=$OTHER_PCT
}

# measure <label> <command> [args]: run under the power wrapper; the output is kept in OUT
measure() {
  local label="$1"; shift
  rest_state
  local before; before=$(throttled)
  echo "Measuring $label..."
  load_start
  OUT=$("$LAB3/utils/power/power_wrapper.sh" "$@") || exit 1
  load_stop
  TEMP_END=$(temp)
  local after; after=$(throttled)
  local t; t=$(get threads)
  if [[ -n "$t" && "$t" != "$OMP_NUM_THREADS" ]]; then
    echo "ERROR: used $t threads, expected $OMP_NUM_THREADS." >&2
    exit 1
  fi
  [[ "$after" == "$before" ]] && (( (after & 0xF) == 0 )) || THROTTLE_WARNING="$after"
}

# get <key>: value of key=<value> in OUT
get() { awk -F= -v k="$1" '$1 == k {print $2}' <<< "$OUT"; }

# report "<name>|<value>"...: the results, then the run's power, time, samples, frequency and temperature
report() {
  echo "-------------------------------------------"
  local line
  for line in "$@"; do printf " %-19s : %s\n" "${line%%|*}" "${line#*|}"; done
  printf " %-19s : %.2f W   (average over the run)\n" "Power" "$(get AVG_POWER_W)"
  printf " %-19s : %.2f s\n" "Time" "$(get EXEC_TIME_S)"
  printf " %-19s : %s\n" "Power samples" "$(get POWER_SAMPLES)"
  footer
}

# footer: frequency, temperature, closing line and throttling warning (also used by idle_power)
footer() {
  printf " %-19s : %s\n" "Frequency" "$FREQ"
  printf " %-19s : %s -> %s C\n" "Temperature" "$TEMP_START" "$TEMP_END"
  printf " %-19s : %s%% of the CPU\n" "Other programs" "$OTHER_PCT"
  echo "-------------------------------------------"
  [[ -z "$THROTTLE_WARNING" ]] || echo "WARNING: the CPU throttled during this run ($THROTTLE_WARNING): the results are not valid, run it again." >&2
  [[ -z "$LOAD_WARNING" ]] || echo "WARNING: other programs used $LOAD_WARNING% of the CPU during this run (limit $OTHER_LIMIT%): close them and run it again." >&2
}
