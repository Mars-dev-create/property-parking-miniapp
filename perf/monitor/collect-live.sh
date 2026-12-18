#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo "usage: $0 <existing-evidence-directory> <duration-seconds> [interval-seconds]" >&2
  exit 2
fi

evidence_dir="$(realpath "$1")"
duration_seconds="$2"
interval_seconds="${3:-5}"
if [[ ! -d "$evidence_dir" ]]; then
  echo "evidence directory must already exist" >&2
  exit 2
fi
if [[ ! "$duration_seconds" =~ ^[1-9][0-9]*$ || ! "$interval_seconds" =~ ^[1-9][0-9]*$ ]]; then
  echo "duration and interval must be positive integers" >&2
  exit 2
fi

sample_count=$((duration_seconds / interval_seconds + 1))
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
background_pids=()

cleanup() {
  for pid in "${background_pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

start_optional_sampler() {
  local command_name="$1"
  local output_name="$2"
  shift 2
  if command -v "$command_name" >/dev/null 2>&1; then
    "$@" >"$evidence_dir/${output_name}-${timestamp}.txt" 2>&1 &
    background_pids+=("$!")
  else
    echo "$command_name not installed" >"$evidence_dir/${output_name}-${timestamp}.not-verified.txt"
  fi
}

start_optional_sampler vmstat vmstat vmstat "$interval_seconds" "$sample_count"
start_optional_sampler mpstat mpstat mpstat -P ALL "$interval_seconds" "$sample_count"
start_optional_sampler iostat iostat iostat -xz "$interval_seconds" "$sample_count"
start_optional_sampler sar sar-network sar -n DEV,TCP,ETCP "$interval_seconds" "$sample_count"
start_optional_sampler pidstat pidstat pidstat -u -r -d -w "$interval_seconds" "$sample_count"

timeseries="$evidence_dir/live-core-${timestamp}.txt"
end_epoch=$(( $(date +%s) + duration_seconds ))
while (( $(date +%s) <= end_epoch )); do
  {
    echo "## $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    awk '/MemAvailable|SwapTotal|SwapFree|Dirty|Writeback/ {print}' /proc/meminfo
    cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io
    df -P -B1
    df -Pi
    ss -s
    awk '/Tcp:|TcpExt:/ {print}' /proc/net/snmp /proc/net/netstat
    if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
      docker stats --no-stream --format 'Container={{.Container}} CPU={{.CPUPerc}} Mem={{.MemUsage}} NetIO={{.NetIO}} BlockIO={{.BlockIO}} PIDs={{.PIDs}}'
      while IFS= read -r container_id; do
        docker inspect --format 'Container={{.Id}} Image={{.Image}} OOM={{.State.OOMKilled}} Restarts={{.RestartCount}} Pid={{.State.Pid}}' "$container_id"
        container_pid="$(docker inspect --format '{{.State.Pid}}' "$container_id")"
        cgroup_path="$(awk -F: '$1 == "0" {print $3}' "/proc/$container_pid/cgroup" 2>/dev/null || true)"
        if [[ -n "$cgroup_path" && -d "/sys/fs/cgroup$cgroup_path" ]]; then
          echo "Container=$container_id cpu.stat"
          cat "/sys/fs/cgroup$cgroup_path/cpu.stat" 2>/dev/null || true
          echo "Container=$container_id memory.events"
          cat "/sys/fs/cgroup$cgroup_path/memory.events" 2>/dev/null || true
        fi
      done < <(docker ps -q)
    else
      echo "docker runtime metrics: not verified"
    fi
  } >>"$timeseries"
  sleep "$interval_seconds"
done

for pid in "${background_pids[@]:-}"; do
  wait "$pid" || true
done
background_pids=()
echo "$timeseries"
