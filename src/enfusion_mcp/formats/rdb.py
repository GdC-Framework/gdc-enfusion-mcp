"""Parser for Enfusion resource databases (resourceDatabase.rdb, version 7).

Layout (see PLAN.md, "Format resourceDatabase.rdb"):

    "FORM"  u32BE size  "RDBC"
    u32LE version (7), u32LE total file size, u32LE unknown (0)
    u32LE string count, then each: u32LE length, NUL-terminated text
    u32LE entry count, then each entry:
      u32LE length, NUL-terminated full path ("" for the root)
      u8    flags (0x01 directory, 0x04 file, 0x02 extra block)
      u8[5] unknown
      u32LE GUID low, u32LE GUID high
      u8[8] extra, only when flags & 0x02

GUID = hex(high) + hex(low), uppercase, 16 chars; 0 means "no GUID".
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

FLAG_DIRECTORY = 0x01
FLAG_EXTRA_BLOCK = 0x02
FLAG_FILE = 0x04


class RdbFormatError(ValueError):
    """The data is not a valid version 7 resource database."""


@dataclass(frozen=True, slots=True)
class RdbEntry:
    path: str
    flags: int
    guid: str | None  # 16 uppercase hex chars, or None


@dataclass(frozen=True, slots=True)
class ResourceDatabase:
    version: int
    strings: list[str]
    entries: list[RdbEntry]


def parse(buf: bytes) -> ResourceDatabase:
    if len(buf) < 24 or buf[:4] != b"FORM" or buf[8:12] != b"RDBC":
        raise RdbFormatError("missing FORM/RDBC header")
    (version,) = struct.unpack_from("<I", buf, 12)
    if version != 7:
        raise RdbFormatError(f"unsupported version {version} (expected 7)")

    pos = 24

    def need(n: int) -> None:
        if pos + n > len(buf):
            raise RdbFormatError(f"truncated at offset {pos}")

    def u32() -> int:
        nonlocal pos
        need(4)
        (v,) = struct.unpack_from("<I", buf, pos)
        pos += 4
        return v

    def string() -> str:
        nonlocal pos
        n = u32()
        need(n)
        if n == 0 or buf[pos + n - 1] != 0:
            raise RdbFormatError(f"malformed string at offset {pos - 4}")
        s = buf[pos : pos + n - 1].decode("utf-8")
        pos += n
        return s

    strings = [string() for _ in range(u32())]
    entries: list[RdbEntry] = []
    for _ in range(u32()):
        path = string()
        need(14)
        flags = buf[pos]
        low, high = struct.unpack_from("<II", buf, pos + 6)
        pos += 14
        if flags & FLAG_EXTRA_BLOCK:
            need(8)
            pos += 8
        guid = None if low == 0 and high == 0 else f"{high:08X}{low:08X}"
        entries.append(RdbEntry(path, flags, guid))
    if pos != len(buf):
        raise RdbFormatError(f"{len(buf) - pos} trailing bytes after the last entry")
    return ResourceDatabase(version, strings, entries)
