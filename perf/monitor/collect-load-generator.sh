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
output="$evidence_dir/load-generator-$timestamp.txt"
{
  echo "# load generator snapshot (UTC $timestamp)"
  uname -a
  lscpu
  free -h
  ulimit -n
  df -hT
  ss -s
  ip -s link
  cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io
} >"$output"

echo "$output"
echo "Capture mpstat, vmstat, pidstat and sar while k6 runs; saturation invalidates the result."
