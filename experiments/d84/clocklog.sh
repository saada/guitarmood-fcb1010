#!/bin/bash
# clocklog.sh OUT SECONDS: every 0.25 s, what a user can read about why the CPU is slow, as CSV.
# t, busiest core's and mean clock (MHz), package temp (°C), the kernel's throttle counts and total
# throttled ms (thermal), the battery's power and status (does the adapter run short on AC?), the
# MMIO RAPL long/short-term limits (W; the EC can move them), and the fan (rpm).
OUT=$1; N=$(( $2 * 4 ))
R=/sys/class/powercap/intel-rapl-mmio:0
FAN=$(grep -l thinkpad /sys/class/hwmon/*/name | head -1 | xargs dirname)/fan1_input
echo "t,clk_max,clk_mean,temp_c,throttle_count,throttle_ms,bat_uw,bat_status,pl1_w,pl2_w,fan_rpm" > $OUT
for i in $(seq 1 $N); do
  f=$(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq | awk '{s+=$1; if($1>m)m=$1} END{printf "%d,%d", m/1000, s/NR/1000}')
  tc=$(cat /sys/devices/system/cpu/cpu*/thermal_throttle/*_throttle_count | awk '{s+=$1} END{print s}')
  tm=$(cat /sys/devices/system/cpu/cpu*/thermal_throttle/*_throttle_total_time_ms | awk '{s+=$1} END{print s}')
  echo "$(date +%s.%N | cut -c1-14),$f,$(( $(cat /sys/class/thermal/thermal_zone*/temp | sort -n | tail -1) / 1000 )),$tc,$tm,$(cat /sys/class/power_supply/BAT0/power_now),$(cat /sys/class/power_supply/BAT0/status | tr ' ' _),$(( $(cat $R/constraint_0_power_limit_uw) / 1000000 )),$(( $(cat $R/constraint_1_power_limit_uw) / 1000000 )),$(cat $FAN)" >> $OUT
  sleep 0.25
done
