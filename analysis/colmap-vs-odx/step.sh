#!/usr/bin/env bash
# Runs inside the COLMAP container: run one command, log it, record wall time and peak memory.
#   step.sh <name> <command...>   ->  /w/logs/<name>.log and /w/logs/<name>.json
NAME="$1"; shift
mkdir -p /w/logs
T0=$(date +%s.%N)
"$@" > "/w/logs/$NAME.log" 2>&1 &
PID=$!
HWM=0; GPU=0
while kill -0 $PID 2>/dev/null; do
  M=$(awk '/VmHWM/{print $2}' /proc/$PID/status 2>/dev/null); [ "${M:-0}" -gt "$HWM" ] && HWM=$M
  G=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1)
  [[ "$G" =~ ^[0-9]+$ ]] && [ "$G" -gt "$GPU" ] && GPU=$G
  sleep 0.5
done
wait $PID; RC=$?
T1=$(date +%s.%N)
awk -v n="$NAME" -v a="$T0" -v b="$T1" -v m="$HWM" -v g="$GPU" -v r="$RC" 'BEGIN{
  printf "{\"step\":\"%s\",\"wall_s\":%.1f,\"peak_rss_mib\":%.0f,\"peak_gpu_mib_whole_card\":%d,\"exit\":%d}\n",n,b-a,m/1024,g,r}' \
  | tee "/w/logs/$NAME.json"
exit $RC
