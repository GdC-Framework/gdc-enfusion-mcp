"""Parser for Enfusion resource databases (resourceDatabase.rdb, versions 6 and 7).

Layout (see docs/formats.md, "resourceDatabase.rdb"):

    "FORM"  u32BE size  "RDBC"
    u32LE version (6 or 7), u32LE total file size, u32LE unknown (0)
    u32LE string count, then each: u32LE length, NUL-terminated text
    u32LE entry count, then each entry:
      u32LE length, NUL-terminated full path ("" for the root)
      u8    flags (0x01 directory, 0x04 file, 0x02 extra block)
      u8[5] unknown
      u32LE GUID low, u32LE GUID high
      u8[8] version 6 only: always present (starts with a timestamp)
      u8[8] extra, only when flags & 0x02 (version 6: only when flags & 0x06 == 0x06)

Version 6 (older mods) also flags directories 0x05 and files 0x06: only 0x01
tells a directory from a file in both versions.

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
    if version not in (6, 7):
        raise RdbFormatError(f"unsupported version {version} (expected 6 or 7)")
    per_entry = 14 + (8 if version == 6 else 0)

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
        need(per_entry)
        flags = buf[pos]
        low, high = struct.unpack_from("<II", buf, pos + 6)
        pos += per_entry
        # Version 6: the extra block needs both 0x02 and 0x04 (checked on 78 mods).
        extra = flags & FLAG_EXTRA_BLOCK and (version == 7 or flags & FLAG_FILE)
        if extra:
            need(8)
            pos += 8
        guid = None if low == 0 and high == 0 else f"{high:08X}{low:08X}"
        entries.append(RdbEntry(path, flags, guid))
    if pos != len(buf):
        raise RdbFormatError(f"{len(buf) - pos} trailing bytes after the last entry")
    return ResourceDatabase(version, strings, entries)
