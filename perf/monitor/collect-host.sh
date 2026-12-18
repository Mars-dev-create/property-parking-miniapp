#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: $0 <existing-evidence-directory>" >&2
  exit 2
fi

evidence_dir="$(realpath "$1")"
if [[ ! -d "$evidence_dir" ]]; then
  echo "evidence directory must already exist" >&2
  exit 2
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$evidence_dir/host-$timestamp.txt"

{
  echo "# static host snapshot (UTC $timestamp)"
  uname -a
  cat /etc/os-release
  lscpu
  free -h
  swapon --show
  df -hT
  df -i
  lsblk -o NAME,TYPE,SIZE,ROTA,MOUNTPOINTS
  uptime
  ss -s
  echo "# pressure"
  cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io
  echo "# docker ps (no environment variables)"
  docker ps --format 'table {{.ID}}\t{{.Image}}\t{{.Status}}\t{{.Names}}'
  echo "# docker resource/restart/oom summary"
  while IFS= read -r container_id; do
    docker inspect --format 'Id={{.Id}} Image={{.Image}} Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}} OOM={{.State.OOMKilled}} Restarts={{.RestartCount}}' "$container_id"
  done < <(docker ps -q)
  docker stats --no-stream --format 'Container={{.Container}} CPU={{.CPUPerc}} Mem={{.MemUsage}} NetIO={{.NetIO}} BlockIO={{.BlockIO}} PIDs={{.PIDs}}'
  echo "# kernel oom/io errors from last 30 minutes"
  journalctl -k --since '-30 min' --no-pager | grep -Ei 'oom|out of memory|killed process|I/O error' || true
} >"$output"

echo "$output"
echo "For live sampling, run vmstat/mpstat/iostat/pidstat/sar at 1-5 second intervals into this directory."
