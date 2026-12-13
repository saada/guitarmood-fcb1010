#!/bin/bash
# ab.sh OUT RIGD CONFIG ORDER...: alternate the rig hosts (q = Qtractor via qtractor_rig.py up, r = rigd run --silent,
# c = D82's Carla, one client per TONE3000 VST3, with the chunks of d82/states.py + wrap.py in $CHUNKS).
# Each run waits for the CPU to cool below 65 °C (max 180 s), settles 10 s, records 60 s of pw-top and thermals, stops.
OUT=$1; RIGD=$2; CFG=$3; shift 3
thr(){ cat /sys/devices/system/cpu/cpu*/thermal_throttle/*_throttle_count | awk '{s+=$1} END{print s}'; }
temp(){ cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1; }
n=0
for host in "$@"; do
  n=$((n+1)); L=$n-$host
  for i in $(seq 1 180); do [ "$(temp)" -lt 65000 ] && break; sleep 1; done
  echo "$L: start at $(($(temp)/1000)) C"
  if [ $host = q ]; then
    uv run qtractor_rig.py up > $OUT/$L.log 2>&1
  elif [ $host = c ]; then
    rm -f $OUT/$L.stop
    PIPEWIRE_QUANTUM=512/48000 python3 experiments/d82/host.py 1 $CHUNKS $OUT/$L.stop > $OUT/$L.log 2>&1 < /dev/null &
    for i in $(seq 1 60); do grep -q "^plugins:" $OUT/$L.log && break; sleep 1; done
    SRC=$(pw-link -o | grep -E "Scarlett.*Mic1__source:capture_MONO$" | head -1)
    for p in $(pw-link -i | grep -E "T3K-[a-z]+:input_1$"); do pw-link "$SRC" "$p"; done
  else
    PIPEWIRE_QUANTUM=512/48000 setsid $RIGD run $CFG --silent > $OUT/$L.log 2>&1 < /dev/null &
    RP=$!
    for i in $(seq 1 30); do grep -q "in parallel" $OUT/$L.log && break; sleep 1; done
  fi
  pw-top -b 2>/dev/null | awk '{print systime(), $0; fflush()}' > $OUT/$L.pw &
  ( while :; do echo "$(date +%s) $(temp) $(thr) $(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq | awk '{s+=$1} END{printf "%d", s/NR/1000}')"; sleep 1; done > $OUT/$L.therm ) & SM=$!
  sleep 10; date +%s > $OUT/$L.start; sleep 60; date +%s > $OUT/$L.end
  kill $SM; pkill -x pw-top -n
  if [ $host = q ]; then uv run qtractor_rig.py down >> $OUT/$L.log 2>&1
  elif [ $host = c ]; then touch $OUT/$L.stop; for i in $(seq 1 30); do grep -q "^closed" $OUT/$L.log && break; sleep 1; done; sleep 2
  else kill -TERM $RP; sleep 2; fi
  [ -n "$RP" ] && kill -0 $RP 2>/dev/null && echo "WARN rigd still running"; RP=; pgrep -x qtractor > /dev/null && echo "WARN qtractor still running"; pgrep -f "[d]82/host.py" > /dev/null && echo "WARN carla still running"
done
exit 0
