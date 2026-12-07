#!/bin/bash
# calibrate.sh - Task 1.1: measure the Lab 3 roofs and idle power of this Pi and write them to config.json.
#   2400 MHz: idle power, memory roof (bandwidth + power), compute roof (GFLOP/s + power)
#   1500 MHz: idle power (the camera waits at this frequency, Task 4)
# Same programs and method as Lab 3. The Lab 1 ceilings and the intensities in config.json are kept.
source "$(dirname "$(realpath "$0")")/common.sh"

IDLE_RUNS=5                                            # idle power: median of 5 x 10 s (as in Lab 3)
ROOF_CFLAGS="-O3 -mcpu=cortex-a76 -ffp-contract=fast -fopenmp"   # Lab 3 flags: the roofs need vectorisation
ROOF="$LAB4/utils/roofline"
BAD=""                                                 # measurements with a throttling/load warning

build_roof() {
  mkdir -p "$ROOF/$1/build"
  gcc $ROOF_CFLAGS "$ROOF/$1/src/$1.c" -o "$ROOF/$1/build/$1" || exit 1
}

lock() { sudo "$LAB4/utils/frequency/set_freq.sh" "$1" > /dev/null || exit 1; }

# warned <name>: remember a measurement that throttled or ran with other programs
warned() { [[ -z "$THROTTLE_WARNING$LOAD_WARNING" ]] || BAD+=" $1"; THROTTLE_WARNING=""; LOAD_WARNING=""; }

# idle <MHz>: median idle power at that frequency -> IDLE
idle() {
  lock "$1"
  rest_state
  local before after values=() i
  before=$(throttled)
  load_start
  for i in $(seq $IDLE_RUNS); do
    echo -n "Idle power at $1 MHz: run $i of $IDLE_RUNS (10 s)... "
    OUT=$("$LAB4/utils/power/power_wrapper.sh" sleep 10) || exit 1
    values+=("$(printf '%.2f' "$(get AVG_POWER_W)")")
    echo "${values[-1]} W"
  done
  load_stop
  after=$(throttled)
  [[ "$after" == "$before" ]] && (( (after & 0xF) == 0 )) || THROTTLE_WARNING="$after"
  IDLE=$(printf '%s\n' "${values[@]}" | sort -n | sed -n "$(( (IDLE_RUNS + 1) / 2 ))p")
  warned "idle@$1"
}

build_roof memory_roof
build_roof compute_roof

idle 2400; IDLE_2400=$IDLE
measure "the memory roof at 2400 MHz" "$ROOF/memory_roof/build/memory_roof"
BW=$(get bandwidth_gb_s); P_BW=$(printf '%.2f' "$(get AVG_POWER_W)"); warned memory_roof
measure "the compute roof at 2400 MHz" "$ROOF/compute_roof/build/compute_roof" 1e-8 1
PEAK=$(get gflops); P_PEAK=$(printf '%.2f' "$(get AVG_POWER_W)"); warned compute_roof
idle 1500; IDLE_1500=$IDLE
lock 2400

echo "-------------------------------------------"
printf " %-28s : %s W\n" "Idle power, 2400 MHz" "$IDLE_2400"
printf " %-28s : %s GB/s at %s W\n" "Memory roof, 2400 MHz" "$BW" "$P_BW"
printf " %-28s : %s GFLOP/s at %s W\n" "Compute roof, 2400 MHz" "$PEAK" "$P_PEAK"
printf " %-28s : %s W\n" "Idle power, 1500 MHz" "$IDLE_1500"
echo "-------------------------------------------"

if [[ -n "$BAD" ]]; then
  echo "ERROR: throttling or other programs during:$BAD. config.json was NOT changed." >&2
  echo "Close other programs, check the fan (./run.sh status) and run ./run.sh calibrate again." >&2
  exit 1
fi
if ! awk -v i="$IDLE_2400" -v a="$P_BW" -v b="$P_PEAK" 'BEGIN {exit !(a > i && b > i)}'; then
  echo "ERROR: a roof power is not above the idle power. config.json was NOT changed: run it again." >&2
  exit 1
fi

python3 - "$LAB4/config.json" "$IDLE_2400" "$BW" "$P_BW" "$PEAK" "$P_PEAK" "$IDLE_1500" <<'EOF' || exit 1
import json, sys
path, idle, bw, p_bw, peak, p_peak, idle_1500 = sys.argv[1], *map(float, sys.argv[2:])
try:
    with open(path) as f:
        cfg = json.load(f)
except (OSError, json.JSONDecodeError):
    cfg = {}
cfg["lab3_2400"] = {"idle_power_w": idle,
                    "memory_roof": {"bandwidth_gb_s": bw, "power_w": p_bw},
                    "compute_roof": {"gflop_s": peak, "power_w": p_peak}}
cfg["lab3_1500"] = {"idle_power_w": idle_1500}
cfg.setdefault("lab1_ceilings", {"scalar_1_core_gflop_s": 9.59, "scalar_4_cores_gflop_s": 36.59})
cfg.setdefault("intensity", {"preproc": None, "conv": None})
with open(path, "w") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
EOF
echo "Saved to config.json. The frequency is back to 2400 MHz."
