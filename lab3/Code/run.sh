#!/bin/bash
# run.sh - Lab 3 entry point. Run without arguments for the list of commands.

cd "$(dirname "$(realpath "$0")")"

usage() {
  cat <<EOF
Usage: ./run.sh <command>

  set_freq <MHz>     lock all cores to one frequency (asks for your password)
  set_freq default   back to the default governor (ondemand)
  status             current frequency, temperature and throttling
  idle_power         constant power: the Pi doing nothing for 10 s
  memory_roof        DRAM bandwidth and its power
  compute_roof       peak compute and its power
  fma <iters>        the fma kernel with <iters> FMAs per element
EOF
  exit 1
}

[[ $EUID -ne 0 ]] || { echo "ERROR: run ./run.sh without sudo; set_freq asks for the password itself." >&2; exit 1; }

case "$1" in
  set_freq)
    [[ -n "$2" ]] || usage
    if [[ "$2" == default ]]; then
      sudo utils/frequency/set_governor.sh ondemand
    else
      sudo utils/frequency/set_freq.sh "$2"
    fi ;;
  status)       utils/frequency/status.sh ;;
  idle_power)   utils/power/idle_power.sh ;;
  memory_roof)  utils/roofline/run_memory_roof.sh ;;
  compute_roof) utils/roofline/run_compute_roof.sh ;;
  fma)          kernels/run_fma.sh "$2" ;;
  *)            usage ;;
esac
