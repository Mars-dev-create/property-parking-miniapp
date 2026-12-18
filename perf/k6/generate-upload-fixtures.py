"""Generate exact-size valid PNG fixtures for isolated k6 upload tests."""

from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind: bytes, data: bytes) -> bytes:
    payload = kind + data
    return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload))


def png_of_size(size: int) -> bytes:
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    idat = chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00", level=9))
    iend = chunk(b"IEND", b"")
    fixed_size = len(PNG_SIGNATURE) + len(ihdr) + len(idat) + len(iend) + 12
    padding_size = size - fixed_size
    if padding_size < 9:
        raise ValueError(f"target size {size} is too small")
    padding = b"Comment\x00" + b"x" * (padding_size - 8)
    result = PNG_SIGNATURE + ihdr + idat + chunk(b"tEXt", padding) + iend
    if len(result) != size:
        raise AssertionError(f"generated {len(result)} bytes, expected {size}")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("perf/k6/fixtures"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, size in (("perf-1mib.png", 1024 * 1024), ("perf-5mib.png", 5 * 1024 * 1024)):
        target = args.output / name
        target.write_bytes(png_of_size(size))
        print(f"{target}: {target.stat().st_size} bytes")


if __name__ == "__main__":
    main()
