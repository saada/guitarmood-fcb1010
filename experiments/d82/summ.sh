#!/bin/bash
B=$1; L=$2; a=$(cat $B/$L.start); b=$(cat $B/$L.end)
echo "== $L"
awk -v a=$a -v b=$b '$1>=a && $1<=b {n=$NF} $1>=a && $1<=b && (n ~ /T3K|carla-bench/ || n=="alsa_input.hw_USB_0"){ if(!(n in f)) f[n]=$10; l[n]=$10; w=$8+0; q=$9+0; s[n]+=q; c[n]++; if(q>m[n])m[n]=q; if(w+q>e[n]) e[n]=w+q } END{for(k in l) printf "  %-22s dropouts %d  B/Q mean %.2f max %.2f  finish(W/Q+B/Q) max %.2f\n", k, l[k]-f[k], s[k]/c[k], m[k], e[k]}' $B/$L.pw
awk -v a=$a -v b=$b '$1>=a && $1<=b {t=$2/1000; s+=t; c++; if(t>m)m=t; fs+=$4; if(c==1)f=$3; l=$3} END{printf "  temp mean %.1f max %.1f C, clock %d MHz, throttle events %d\n", s/c, m, fs/c, l-f}' $B/$L.therm
