"""Textures (.edds): format module and texture_* tools, on synthetic files."""

import struct

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from PIL import Image

from builders import build_edds, lz4_literals, write_addon
from enfusion_mcp.formats import edds
from enfusion_mcp.tools import texture
from enfusion_mcp.workbench import local

GAME = 'GameProject {\n ID "ArmaReforger"\n GUID "58D0FB3206B6F859"\n}\n'
RGBA = bytes([255, 0, 0, 255]) * 16  # 4x4 red

# 90 bytes in three chained blocks: literals + overlapping match, a match into the previous
# block's output, then literals in the last block (flag 0x80).
BLOCK1 = bytes([0x4F]) + b"ABCD" + b"\x04\x00" + bytes([76 - 4 - 15])
BLOCK2 = bytes([0x04]) + b"\x08\x00"
LZ4_MIP = ("LZ4", 90, [(0, BLOCK1), (0, BLOCK2), (0x80, lz4_literals(b"XY"))])
LZ4_DATA = b"ABCD" * 20 + b"ABCDABCD" + b"XY"


def test_parse_and_decode():
    small = b"\x01\x02\x03\x04"
    d = build_edds(4, 4, [LZ4_MIP, b"\x05\x06\x07\x08", small], dxgi=98)
    t = edds.parse(d)
    assert (t.width, t.height, t.mip_count, t.format, len(t.header)) == (4, 4, 3, "BC7_UNORM", 148)
    assert [tag for tag, _ in t.table] == [b"COPY", b"COPY", b"LZ4 "]  # smallest first
    assert edds.mip(d, t, 0) == LZ4_DATA
    assert edds.mip(d, t, 2) == small
    assert edds.mips(d, t) == [small, b"\x05\x06\x07\x08", LZ4_DATA]
    assert t.mip_size(2) == (1, 1)
    with pytest.raises(edds.EddsFormatError, match="out of range"):
        edds.mip(d, t, 3)


def test_legacy_header():
    d = build_edds(2, 2, [b"\x00" * 16], fourcc=b"", bit_count=32)
    t = edds.parse(d)
    assert (len(t.header), t.dxgi, t.format) == (128, None, "uncompressed 32-bit")
    assert edds.mip(d, t) == b"\x00" * 16
    assert edds.parse(build_edds(4, 4, [b"\x00" * 8], fourcc=b"DXT1")).format == "DXT1"


def test_errors_and_write_copy():
    d = build_edds(4, 4, [LZ4_MIP, b"\x00" * 4])
    t = edds.parse(d)
    again = edds.write_copy(t.header, edds.mips(d, t))
    t2 = edds.parse(again)
    assert [tag for tag, _ in t2.table] == [b"COPY", b"COPY"] and edds.mip(again, t2) == LZ4_DATA
    with pytest.raises(edds.EddsFormatError, match="No DDS header|Not an"):
        edds.parse(b"XXXX" + b"\x00" * 200)
    with pytest.raises(edds.EddsFormatError, match="file size"):
        edds.parse(d + b"\x00")
    bad = build_edds(4, 4, [("LZ4", 99, [(0x80, lz4_literals(b"AB"))])])
    with pytest.raises(edds.EddsFormatError, match="instead of 99"):
        edds.mip(bad, edds.parse(bad))


@pytest.fixture
def sources(tmp_path, monkeypatch):
    game = tmp_path / "game"
    bc1_red = struct.pack("<HHI", 0xF800, 0, 0)  # one BC1 block, all colour 0
    write_addon(game, "data", GAME, {
        "Textures/Red.edds": build_edds(4, 4, [RGBA, bytes([255, 0, 0, 255]) * 4], dxgi=28),
        "Textures/Bgra.edds": build_edds(4, 4, [bytes([255, 0, 0, 255]) * 16], dxgi=91),  # blue in BGRA
        "Textures/Srgb.edds": build_edds(4, 4, [bc1_red], dxgi=72),
        "Textures/Mask.edds": build_edds(4, 4, [b"\x00" * 64], dxgi=42),
    })
    monkeypatch.setenv("ENFUSION_GAME_PATH", str(game))
    monkeypatch.setenv("ENFUSION_EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setenv("ENFUSION_BACKUP_DIR", str(tmp_path / "backups"))
    proj = tmp_path / "MyMod"
    (proj / "Data").mkdir(parents=True)
    (proj / "addon.gproj").write_text('GameProject {\n ID "MyMod"\n}\n')
    (proj / "Data" / "T.edds").write_bytes(build_edds(4, 4, [LZ4_MIP], dxgi=98))
    monkeypatch.setattr(local, "recent_projects", lambda: [proj / "addon.gproj"])
    return tmp_path


def test_info(sources):
    out = texture.info("game", "{0123456789ABCDEF}Textures/Red.edds")
    assert "Textures/Red.edds (game, addon data)" in out and "Size: 4 x 4" in out
    assert "R8G8B8A8_UNORM" in out and "Mips: 2 (2 x 2 smallest)" in out
    assert "stored 1 LZ4-compressed, 0 raw" in texture.info("project", "Data/T.edds", "MyMod")
    for args, msg in [(("game", "Textures/Nope.edds"), "not found"), (("game", "Prefabs/A.et"), "edds"),
                      (("project", "Data/T.edds"), "needs `where`")]:
        with pytest.raises(ToolError, match=msg):
            texture.info(*args)


def test_export(sources):
    out = texture.export("game", "Textures/Red.edds")
    png = sources / "exports" / "Red.png"
    assert f"Written: {png}" in out
    assert Image.open(png).convert("RGBA").getpixel((0, 0)) == (255, 0, 0, 255)
    texture.export("game", "Textures/Red.edds", mip=1)
    assert Image.open(sources / "exports" / "Red_mip1.png").size == (2, 2)
    texture.export("game", "Textures/Bgra.edds")
    assert Image.open(sources / "exports" / "Bgra.png").getpixel((0, 0))[:3] == (0, 0, 255)
    texture.export("game", "Textures/Srgb.edds")  # BC1 sRGB, refused by Pillow as such
    assert Image.open(sources / "exports" / "Srgb.png").convert("RGB").getpixel((1, 1)) == (255, 0, 0)

    target = sources / "mine.png"
    target.write_bytes(b"old")
    assert "Previous file saved to" in texture.export("game", "Textures/Red.edds", output=str(target))
    for kwargs, msg in [({"path": "Textures/Mask.edds"}, "cannot be exported"),
                        ({"path": "Textures/Red.edds", "mip": 2}, "out of range"),
                        ({"path": "Textures/Red.edds", "output": str(sources / "x.jpg")}, "png")]:
        with pytest.raises(ToolError, match=msg):
            texture.export("game", **kwargs)
