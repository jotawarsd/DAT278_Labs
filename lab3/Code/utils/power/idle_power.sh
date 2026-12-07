#!/bin/bash
# idle_power.sh - constant power: the Pi doing nothing, 5 x 10 s; reports the median.
source "$(dirname "$(realpath "$0")")/../common.sh"

RUNS=5
rest_state
before=$(throttled)
load_start
values=(); time_s=0; samples=0
for i in $(seq $RUNS); do
  echo -n "Measuring idle power: run $i of $RUNS (10 s)... "
  OUT=$("$LAB3/utils/power/power_wrapper.sh" sleep 10) || exit 1
  values+=("$(printf '%.2f' "$(get AVG_POWER_W)")")
  time_s=$(awk -v a="$time_s" -v b="$(get EXEC_TIME_S)" 'BEGIN {print a + b}')
  samples=$(( samples + $(get POWER_SAMPLES) ))
  echo "${values[-1]} W"
done
load_stop
TEMP_END=$(temp)
after=$(throttled)
[[ "$after" == "$before" ]] && (( (after & 0xF) == 0 )) || THROTTLE_WARNING="$after"
median=$(printf '%s\n' "${values[@]}" | sort -n | sed -n "$(( (RUNS + 1) / 2 ))p")

echo "-------------------------------------------"
echo " Idle Power          : $median W   (median of $RUNS runs)"
printf " Time                : %.2f s\n" "$time_s"
echo " Power samples       : $samples"
footer
