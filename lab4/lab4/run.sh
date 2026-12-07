#!/bin/bash
# run.sh - Lab 4 entry point. Run without arguments for the list of commands.

cd "$(dirname "$(realpath "$0")")"
source utils/common.sh

RESULTS=data/results.csv
HEADER=stage,variant,freq_mhz,governor,threads,latency_ms,gflops,power_w,energy_mj,valid
SECONDS_PER_RUN=3                       # each measurement runs the stage back-to-back for 3 s
SWEEP_FREQS="1500 1800 2000 2200"       # 2400 MHz is measured in Tasks 1-2

usage() {
  cat <<EOF
Usage: ./run.sh <command>

  set_freq <MHz>     lock all cores to one frequency (asks for your password)
  set_freq default   back to the default governor (ondemand)
  status             current frequency, temperature and throttling
  calibrate          Task 1: measure the roofs and idle power of this Pi, write them to config.json
  preproc <1-4>      measure variant P<n> of stage 1 (sensor calibration)
  conv <1-5>         measure variant C<n> of stage 2 (feature filter)
  sweep <Px> <Cy>    Task 4: measure your variants at $SWEEP_FREQS MHz (e.g. sweep P1 C1)
  results [variants] show the measurements used by the plots (e.g. results P2 C5)
  roofline           Tasks 1-3: plot the measured variants on the Lab 3 rooflines
  pipeline           Task 4: combine the swept variants, check the deadlines, energy per frame
EOF
  exit 1
}

# locked_mhz: the locked frequency, or exit if the frequency is not locked
locked_mhz() {
  if [[ "$(cat $POLICY/scaling_governor)" == userspace ]]; then
    echo $(( $(cat $POLICY/scaling_cur_freq) / 1000 ))
  else
    echo "ERROR: the frequency is not locked. Run ./run.sh set_freq 2400 first." >&2
    exit 1
  fi
}

# stage <preproc|conv> <variant>: check the output, measure, save one row in $RESULTS
stage() {
  local name=$1 v=$2 letter max
  [[ $name == preproc ]] && { letter=P; max=4; } || { letter=C; max=5; }
  [[ "$v" =~ ^[0-9]+$ ]] && (( v >= 1 && v <= max )) || usage
  local mhz; mhz=$(locked_mhz) || exit 1

  build "$name"
  local check; check=$("kernels/build/$name" "$v" check) || { echo "$check"; echo "ERROR: $letter$v gives a wrong result." >&2; exit 1; }

  THROTTLE_WARNING=""; LOAD_WARNING=""
  measure "$letter$v at $mhz MHz" "kernels/build/$name" "$v" "$SECONDS_PER_RUN"
  local lat gf p e valid=1
  lat=$(get latency_ms); gf=$(get gflops); p=$(get AVG_POWER_W)
  e=$(awk -v a="$lat" -v b="$p" 'BEGIN {printf "%.3f", a * b}')       # ms * W = mJ
  [[ -z "$THROTTLE_WARNING$LOAD_WARNING" ]] || valid=0

  mkdir -p data
  [[ -s $RESULTS ]] || echo "$HEADER" > $RESULTS
  printf "%s,%s,%s,%s,%s,%s,%s,%.3f,%s,%s\n" "$name" "$letter$v" "$mhz" "$(cat $POLICY/scaling_governor)" \
         "$(get threads)" "$lat" "$gf" "$p" "$e" "$valid" >> $RESULTS

  report "Variant|$letter$v ($(get threads) thread(s))" "Latency|$lat ms per frame" \
         "Performance|$gf GFLOP/s" "Energy|$e mJ per frame"
  (( valid )) || echo "This row is saved as not valid and is ignored by the plots." >&2
}

case "$1" in
  set_freq)
    [[ -n "$2" ]] || usage
    if [[ "$2" == default ]]; then
      sudo utils/frequency/set_governor.sh ondemand
    else
      sudo utils/frequency/set_freq.sh "$2"
    fi ;;
  status)   utils/frequency/status.sh ;;
  calibrate) utils/calibrate.sh ;;
  preproc)  stage preproc "$2" ;;
  conv)     stage conv "$2" ;;
  sweep)
    variants="${*:2}"; variants="${variants^^}"
    for v in $variants; do
      [[ $v =~ ^P[1-4]$ || $v =~ ^C[1-5]$ ]] || { echo "ERROR: unknown variant $v (P1-P4, C1-C5)." >&2; exit 1; }
    done
    [[ " $variants" == *" P"* && " $variants" == *" C"* ]] \
      || { echo "ERROR: give one variant of each stage, e.g. ./run.sh sweep P1 C1" >&2; exit 1; }
    echo "Sweep: $variants at $SWEEP_FREQS MHz."
    mkdir -p data && echo "$variants" > data/sweep.txt
    for f in $SWEEP_FREQS; do
      sudo utils/frequency/set_freq.sh "$f" > /dev/null || exit 1
      for v in $variants; do
        if [[ $v == P* ]]; then ( stage preproc "${v#P}" ) || exit 1
        else ( stage conv "${v#C}" ) || exit 1; fi
      done
    done
    sudo utils/frequency/set_freq.sh 2400 > /dev/null
    echo "Sweep done: the frequency is back to 2400 MHz." ;;
  results)  python3 results.py "${@:2}" ;;
  roofline) python3 roofline.py "${@:2}" ;;
  pipeline) python3 pipeline.py ;;
  *)        usage ;;
esac
