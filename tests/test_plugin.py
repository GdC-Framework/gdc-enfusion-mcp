"""Claude Code plugin and marketplace: manifests and version pins stay consistent."""
import json
import re
import tomllib
from pathlib import Path

import gdc_enfusion_mcp

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
PIN = f"git+https://github.com/GdC-Framework/gdc-enfusion-mcp@v{VERSION}"


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_versions_match():
    assert gdc_enfusion_mcp.__version__ == VERSION
    assert _json(PLUGIN / ".claude-plugin" / "plugin.json")["version"] == VERSION


def test_marketplace_points_to_the_plugin():
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    [entry] = market["plugins"]
    assert entry["name"] == _json(PLUGIN / ".claude-plugin" / "plugin.json")["name"]
    assert (ROOT / entry["source"] / ".claude-plugin" / "plugin.json").is_file()
    assert "version" not in entry  # the version lives in plugin.json only


def test_server_and_skills_pin_this_version():
    server = _json(PLUGIN / ".claude-plugin" / "plugin.json")["mcpServers"]["enfusion"]
    assert server["command"] == "uvx" and server["args"] == ["--from", PIN, "gdc-enfusion-mcp"]
    docs = [*PLUGIN.glob("skills/*/SKILL.md"), ROOT / "README.md", ROOT / "README.fr.md"]
    for doc in docs:
        for pin in re.findall(r"git\+https://github\.com/GdC-Framework/gdc-enfusion-mcp@\S+", doc.read_text(encoding="utf-8")):
            assert pin == PIN, (doc, pin)


def test_skills_have_frontmatter():
    skills = sorted(PLUGIN.glob("skills/*/SKILL.md"))
    assert skills
    for skill in skills:
        text = skill.read_text(encoding="utf-8")
        head = text.split("---")[1]
        assert text.startswith("---\n")
        assert f"name: {skill.parent.name}\n" in head
        assert re.search(r"^description: .{50,}", head, re.M)
        assert len(text.splitlines()) < 500
