#!/bin/bash
# run_compute_roof.sh - peak compute (GFLOP/s) and its average power.
source "$(dirname "$(realpath "$0")")/../common.sh"

DIR="$LAB3/utils/roofline/compute_roof"
build "$DIR" compute_roof
measure "the compute roof" "$DIR/build/compute_roof" 1e-8 1

report "Peak compute|$(get gflops) GFLOP/s"
