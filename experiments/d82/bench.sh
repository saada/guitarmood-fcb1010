#!/bin/bash
# bench.sh B mode label: link the Scarlett input to every T3K input, settle 10 s, record 60 s of pw-top and thermals.
B=$1; label=$3
SRC=$(pw-link -o | grep -E "Scarlett.*Mic1__source:capture_MONO$" | head -1)
for p in $(pw-link -i | grep -E "T3K-[a-z]+:input_1$"); do pw-link "$SRC" "$p"; done
for l in $(pw-link -o | grep -E "T3K-[a-z]+:output_[12]$"); do pw-link -l | grep -q "^$l" && echo "WARN output linked: $l"; done
thr(){ cat /sys/devices/system/cpu/cpu*/thermal_throttle/*_throttle_count | awk '{s+=$1} END{print s}'; }
pw-top -b 2>/dev/null | awk '{print systime(), $0; fflush()}' > $B/$label.pw &
( while :; do echo "$(date +%s) $(cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1) $(thr) $(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq | awk '{s+=$1} END{printf "%d", s/NR/1000}')"; sleep 1; done > $B/$label.therm ) & SM=$!
sleep 10; echo $(date +%s) > $B/$label.start; sleep 60; echo $(date +%s) > $B/$label.end
kill $SM; pkill -x pw-top -n
