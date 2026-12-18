#!/usr/bin/env bash

resolve_kb_python() {
  local candidate
  if [[ -n "${KB_PYTHON_BIN:-}" ]] && "$KB_PYTHON_BIN" --version >/dev/null 2>&1; then
    printf '%s\n' "$KB_PYTHON_BIN"
    return 0
  fi
  for candidate in python3.12 python3 python.exe python; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" --version >/dev/null 2>&1; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}
