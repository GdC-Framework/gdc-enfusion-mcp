import pytest

from builders import build_pak, build_rdb
from gdc_enfusion_mcp.formats import pak, rdb


def test_pak_index_and_read(tmp_path):
    files = {"Prefabs/A.et": b"A {\n}\n", "Prefabs/Sub/B.conf": b"B" * 300, "root.txt": b"r"}
    p = tmp_path / "x.pak"
    p.write_bytes(build_pak(files, compress={"Prefabs/Sub/B.conf"}))
    index = {e.path: e for e in pak.read_index(p)}
    assert set(index) == set(files)
    assert index["Prefabs/Sub/B.conf"].compressed
    assert index["Prefabs/Sub/B.conf"].size == 300
    for path, content in files.items():
        assert pak.read_file(index[path]) == content


def test_pak_rejects_other_files(tmp_path):
    p = tmp_path / "bad.pak"
    p.write_bytes(b"FORM\x00\x00\x00\x04XXXX")
    with pytest.raises(pak.PakFormatError):
        pak.read_index(p)


def test_rdb_parse():
    buf = build_rdb(
        [("", 0x01, None), ("Prefabs", 0x01, None), ("Prefabs/A.et", 0x04, "A3BAF78F6F03315B"),
         ("Prefabs/B.et", 0x06, "00000001FFFFFFFF")],
        strings=["spruce"],
    )
    db = rdb.parse(buf)
    assert db.version == 7 and db.strings == ["spruce"]
    assert [(e.path, e.guid) for e in db.entries] == [
        ("", None), ("Prefabs", None), ("Prefabs/A.et", "A3BAF78F6F03315B"), ("Prefabs/B.et", "00000001FFFFFFFF")]


def test_rdb_version_6():
    # Older mods: 8 more bytes per entry; directories 0x05, files 0x06 (extra block) or 0x02/0x04 (none).
    entries = [("", 0x05, None), ("Prefabs", 0x05, "C502C0D612FB13CE"), ("Prefabs/A.et", 0x06, "84C5CC249E4C6A0F"),
               ("Assets/B.xob", 0x02, "ACF59E4AC0CB4142"), ("W_Layers/default.layer", 0x04, None)]
    db = rdb.parse(build_rdb(entries, version=6))
    assert db.version == 6
    assert [(e.path, e.flags, e.guid) for e in db.entries] == entries


def test_rdb_rejects_trailing_bytes_and_bad_version():
    buf = build_rdb([("A.et", 0x04, "0000000000000001")])
    with pytest.raises(rdb.RdbFormatError):
        rdb.parse(buf + b"\x00")
    with pytest.raises(rdb.RdbFormatError):
        rdb.parse(buf[:12] + b"\x05" + buf[13:])
