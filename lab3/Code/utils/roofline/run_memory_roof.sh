#!/bin/bash
# run_memory_roof.sh - DRAM bandwidth (GB/s) and its average power.
source "$(dirname "$(realpath "$0")")/../common.sh"

DIR="$LAB3/utils/roofline/memory_roof"
build "$DIR" memory_roof
measure "the memory roof" "$DIR/build/memory_roof"

report "Sustained Bandwidth|$(get bandwidth_gb_s) GB/s"
