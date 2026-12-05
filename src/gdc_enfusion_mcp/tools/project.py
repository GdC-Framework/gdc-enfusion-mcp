"""Block 5: files of a mod project (a folder holding a .gproj).

A project is designated by its gproj ID ("SandBox"), the path of its .gproj, or its
folder. IDs are resolved through Workbench's recent-projects list. Paths inside the
project are relative and may not leave it. Writing backs the previous file up first.

GUIDs of project resources come from their .meta files ("Name \"{GUID}path\"").
"""

from __future__ import annotations

import os
import posixpath
import re
from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.tools.game import FILE_TYPES, MAX_READ_BYTES, _format_size
from gdc_enfusion_mcp.workbench import local

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)

_META_NAME = re.compile(r'^\s*Name\s+"\{([0-9A-Fa-f]{16})\}([^"]*)"', re.M)
_GUID = re.compile(r"^\{?([0-9A-Fa-f]{16})\}?$")
_GUID_REF = re.compile(r"^\{([0-9A-Fa-f]{16})\}(.*)$")

Project = Annotated[str, Field(description="Project: gproj ID (e.g. 'SandBox', see wb_recent_projects), "
                                            "path of its .gproj, or its folder.")]


def project_dir(project: str) -> Path:
    p = Path(project.strip())
    if p.suffix.lower() == ".gproj" and p.is_file():
        return p.parent
    if p.is_dir() and any(p.glob("*.gproj")):
        return p
    dirs = local.project_dirs()
    if project in dirs:
        return dirs[project]
    known = ", ".join(sorted(dirs)) or "none"
    raise ToolError(f"Unknown project '{project}': give a .gproj path, a project folder, or a recent project ID ({known}).")


def inside(root: Path, rel: str) -> Path:
    rel = rel.strip().replace("\\", "/").lstrip("/")
    if any(part == ".." for part in rel.split("/")):
        raise ToolError("'..' is not allowed in a project path.")
    target = (root / rel).resolve() if rel else root.resolve()
    if target != root.resolve() and root.resolve() not in target.parents:
        raise ToolError(f"'{rel}' is outside the project.")
    return target


def meta_info(file: Path) -> tuple[str, str] | None:
    """(GUID, path recorded in the .meta) of a registered file, or None."""
    meta = file.with_name(file.name + ".meta")
    if not meta.is_file():
        return None
    m = _META_NAME.search(meta.read_text(encoding="utf-8", errors="replace"))
    return (m.group(1).upper(), m.group(2)) if m else None


def _rel(file: Path, root: Path) -> str:
    return file.resolve().relative_to(root.resolve()).as_posix()


def meta_ref(file: Path, root: Path) -> str | None:
    """"{GUID}path" of a registered file: GUID from its .meta, path = where the file really is.

    The path written in a .meta is where the file was first registered; Workbench does not
    update it when the file moves, and its resource database uses the real path (checked on
    Zimnitrita: 375 of 378 differing .meta; the 3 others are files with mis-encoded names).
    """
    info = meta_info(file)
    return f"{{{info[0]}}}{_rel(file, root)}" if info else None


def stale_meta_note(file: Path, root: Path) -> str:
    info = meta_info(file)
    return f" (its .meta still records the former path {info[1]})" if info and info[1] != _rel(file, root) else ""


def _ext(name: str) -> str:
    return posixpath.splitext(name)[1].lower()


def _pattern_ext(pattern: str) -> str:
    p = pattern.strip().lstrip("*").lower()
    return p if p.startswith(".") else "." + p


def browse(project: str, path: str = "", pattern: str | None = None) -> str:
    root = project_dir(project)
    target = inside(root, path)
    if not target.is_dir():
        raise ToolError(f"Not a directory in the project: {path}" if target.exists() else f"Directory not found: {path}")
    want = _pattern_ext(pattern) if pattern else None
    dirs, files = [], []
    for entry in sorted(target.iterdir(), key=lambda e: e.name.lower()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            dirs.append(f"  {entry.name}/")
            continue
        ext = _ext(entry.name)
        if ext == ".meta" or (want and ext != want):
            continue
        tag = f"[{FILE_TYPES[ext]}]" if ext in FILE_TYPES else ""
        ref = meta_ref(entry, root)
        files.append(f"  {entry.name:<40} {tag:<12} {_format_size(entry.stat().st_size):>9}" + (f"  {ref}" if ref else ""))
    rel = target.relative_to(root.resolve()).as_posix() if target != root.resolve() else ""
    lines = [f"Project: {root}", f"Path: {rel or '(root)'}", ""] + dirs + files
    lines += ["", f"Total: {len(files)} files, {len(dirs)} directories (.meta files hidden; GUIDs shown when registered)"]
    return "\n".join(lines)


def read(project: str, path: str) -> str:
    root = project_dir(project)
    target = inside(root, path)
    if not target.is_file():
        raise ToolError(f"'{path}' is a directory: use project_browse." if target.is_dir() else f"File not found: {path}")
    size = target.stat().st_size
    if size > MAX_READ_BYTES:
        raise ToolError(f"File too large: {path} ({size // 1024} KB). Maximum is 500 KB.")
    raw = target.read_bytes()
    if b"\x00" in raw[:8192]:
        raise ToolError(f"Binary file: {path} ({_ext(path)}, {size} bytes). Only text files can be read.")
    header = [f"// {target}"]
    ref = meta_ref(target, root)
    if ref:
        header.append(f"// Resource: {ref}{stale_meta_note(target, root)}")
    header.append(f"// {size} bytes, {'CRLF' if b'\r\n' in raw else 'LF'} line endings")
    return "\n".join(header) + "\n\n" + raw.decode("utf-8-sig", "replace")


def write(project: str, path: str, content: str, create_directories: bool = True) -> str:
    root = project_dir(project)
    target = inside(root, path)
    if target.is_dir():
        raise ToolError(f"'{path}' is a directory.")
    if not target.parent.is_dir():
        if not create_directories:
            raise ToolError(f"Folder does not exist: {target.parent} (set create_directories).")
        target.parent.mkdir(parents=True)
    data = content.encode("utf-8")
    notes = []
    saved = None
    if target.exists():
        old = target.read_bytes()
        if old == data:
            return f"Unchanged: {target} already has this content."
        saved = backup([target], "project_write")
        old_crlf, new_crlf = b"\r\n" in old, b"\r\n" in data
        if old_crlf != new_crlf:
            notes.append(f"Line endings changed: {'CRLF' if old_crlf else 'LF'} -> {'CRLF' if new_crlf else 'LF'}.")
    target.write_bytes(data)
    lines = [f"Written: {target} ({len(data)} bytes)"]
    if saved:
        lines.append(f"Previous version saved to {saved}")
    else:
        lines.append("New file: register it in Workbench (wb_resource_register) to give it a GUID, if it is a resource.")
    return "\n".join(lines + notes)


def walk_files(root: Path):
    """Files of a project, skipping hidden folders (.git, .NavData...) without entering them."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if not name.startswith("."):
                yield Path(dirpath) / name


def _metas(root: Path):
    for f in walk_files(root):
        if f.name.endswith(".meta"):
            yield f


def resource(project: str, ref: str) -> str:
    root = project_dir(project)
    ref = ref.strip()
    m = _GUID.match(ref)
    if m:
        guid = m.group(1).upper()
        for meta in _metas(root):
            n = _META_NAME.search(meta.read_text(encoding="utf-8", errors="replace"))
            if n and n.group(1).upper() == guid:
                file = meta.with_suffix("")
                return f"{meta_ref(file, root)}{stale_meta_note(file, root)}\nFile: {file}"
        raise ToolError(f"No resource of project {root.name} has GUID {guid}.")
    m = _GUID_REF.match(ref)
    path = m.group(2) if m else ref
    target = inside(root, path)
    if not target.is_file():
        raise ToolError(f"File not found: {path}")
    found = meta_ref(target, root)
    if not found:
        raise ToolError(f"{path} has no .meta: it is not registered (wb_resource_register).")
    found += stale_meta_note(target, root)
    if m and m.group(1).upper() != found[1:17]:
        return f"{found}\nWARNING: the given GUID {m.group(1).upper()} does not match."
    return found


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def project_browse(
        project: Project,
        path: Annotated[str, Field(description="Folder inside the project, e.g. 'Prefabs'. Empty for the root.")] = "",
        pattern: Annotated[str | None, Field(description="Keep only files with this extension, e.g. '*.et'.")] = None,
    ) -> str:
        """List one folder of a mod project: sub-folders, files with type and size, and the {GUID}path
        reference of each registered file (from its .meta). .meta files themselves are hidden."""
        return browse(project, path, pattern)

    @server.tool(annotations=READ_ONLY)
    def project_read(
        project: Project,
        path: Annotated[str, Field(description="File path inside the project, e.g. 'Scripts/Game/MyScript.c'.")],
    ) -> str:
        """Read one text file of a mod project. The header gives its {GUID}path reference (when registered),
        size and line-ending style. Binary files and files over 500 KB are refused."""
        return read(project, path)

    @server.tool(annotations=WRITES)
    def project_write(
        project: Project,
        path: Annotated[str, Field(description="File path inside the project.")],
        content: Annotated[str, Field(description="The whole new content of the file (UTF-8, written as given).")],
        create_directories: Annotated[bool, Field(description="Create missing folders.")] = True,
    ) -> str:
        """Write one file of a mod project with the given content. An existing file is backed up first;
        a change of line-ending style is reported. Does not register the file in Workbench. Files read by
        Workbench (.layer, .et, .conf, .st) should follow Workbench's canonical form (see docs/formats.md of gdc-enfusion-mcp)."""
        return write(project, path, content, create_directories)

    @server.tool(annotations=READ_ONLY)
    def project_resource(
        project: Project,
        ref: Annotated[str, Field(description="A file path in the project, a GUID, or a '{GUID}path' reference.")],
    ) -> str:
        """Resolve one resource reference of a mod project from its .meta files: path -> {GUID}path,
        GUID -> {GUID}path and file, {GUID}path -> checks that the GUID matches."""
        return resource(project, ref)
