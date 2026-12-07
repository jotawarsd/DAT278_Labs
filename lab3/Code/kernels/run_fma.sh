#!/bin/bash
# run_fma.sh <iters> - the fma kernel: performance (GFLOP/s) and its average power.
source "$(dirname "$(realpath "$0")")/../utils/common.sh"

[[ "$1" =~ ^[0-9]+$ && "$1" -gt 0 ]] || { echo "usage: $0 <iters>" >&2; exit 1; }

DIR="$LAB3/kernels/fma"
build "$DIR" fma
measure "fma with $1 iters" "$DIR/build/fma" "$1"

report "Kernel|fma_$1" "Performance|$(get gflops) GFLOP/s"
