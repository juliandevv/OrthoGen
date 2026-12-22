#!/usr/bin/env bash
# Inside a container: run one command, log it, record wall time, peak memory of all its processes (without file cache) and of the GPU card.
#   step.sh <name> <command...>   ->  /w/logs/<name>.log and .json
N="$1"; shift; mkdir -p /w/logs; T0=$(date +%s.%N); "$@" > "/w/logs/$N.log" 2>&1 & P=$!; M=0; G=0
while kill -0 $P 2>/dev/null; do
  m=$(awk '$1=="anon"||$1=="shmem"{s+=$2} END{printf "%d",s/1048576}' /sys/fs/cgroup/memory.stat); [ "${m:-0}" -gt "$M" ] && M=$m
  g=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | head -1); [[ "$g" =~ ^[0-9]+$ ]] && [ "$g" -gt "$G" ] && G=$g
  # a Python pool waits for ever when one of its workers is killed for memory: fail loudly instead
  if ! grep -q '^oom_kill 0' /sys/fs/cgroup/memory.events; then echo "OUT OF MEMORY: raise MEM" >> "/w/logs/$N.log"; kill -9 $P 2>/dev/null; break; fi; sleep 0.5
done
wait $P; R=$?; printf '{"stage":"%s","wall_s":%.1f,"peak_ram_mib":%d,"peak_gpu_mib":%d,"exit":%d}\n' "$N" "$(awk -v a=$T0 -v b=$(date +%s.%N) 'BEGIN{print b-a}')" $M $G $R | tee "/w/logs/$N.json"; exit $R
