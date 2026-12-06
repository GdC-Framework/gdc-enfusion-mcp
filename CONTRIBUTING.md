# Contributing to gdc-enfusion-mcp

Issues and pull requests are welcome from everyone, inside or outside the Grèce de canards (GDC) community. This page says how the project works, so that a contribution fits in.

## Before you start

- **Bugs**: open an issue with the *Bug report* form. Say which tool, with which parameters, what you expected and what you got.
- **A missing tool or a limit of an existing one**: open an issue with the *Tool idea or limitation* form, **with the real case that prompted it** (what you were doing, what was missing, how you worked around it). Ideas are judged on such cases; the planned ones are in the [BACKLOG](BACKLOG.md).
- **Before a large pull request** (a new tool, a new file format), open an issue first, so that we agree on what the tool does before you write it.

## Principles of the project

Read [docs/design.md](docs/design.md). In short:

- **Basic services only.** Each tool does one well-defined, verifiable operation. No abstract tools such as "create a mod": the AI combines the tools, and the user keeps understanding what is done.
- **Reading and writing are separate**, one tool per domain.
- **Backup before any write**, outside the mod.
- **Never kill Workbench**, never launch it unprompted.
- **No Bohemia Interactive content in the repository**: the API and wiki data are generated on each user's machine.
- **Check against real data**, including what the wiki states.
- **Accurate tool descriptions**: the AI chooses the tool and its parameters from them.

## Development setup

Windows, with Arma Reforger and Arma Reforger Tools installed, and Python 3.12.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest
```

To use your working copy from Claude Code, see [docs/maintenance.md](docs/maintenance.md) (and do not install the plugin at the same time: its tools would appear twice).

## What a pull request should contain

- **One tool, or one fix, per pull request**, with its **tests** (`tests/`). The `wb_*` tools are tested against the fake Net API server (`tests/fake_workbench.py`).
- **Validated on real data**: say in the pull request what you tried it on (game version, mod, terrain…). A `wb_*` tool must also be tried **live in Workbench**; `workbench-project/` is an empty test mod for that (see [docs/maintenance.md](docs/maintenance.md)).
- **Formats and Workbench behaviour**: start from [docs/formats.md](docs/formats.md) and [docs/workbench.md](docs/workbench.md), never from memory, and add what you discover to them.
- **Documentation updated** with the change:
  - the tools table and known limits of the README, in **both** `README.md` and `README.fr.md` (if you do not write French, say so in the pull request and we will translate);
  - the plugin skills (`plugin/skills/`) that describe the tool, and the server's instructions (`INSTRUCTIONS` in `server.py`) for a rule that must always apply;
  - a line in the `Unreleased` section of the [CHANGELOG](CHANGELOG.md), and the matching item removed from the BACKLOG.
- **English** everywhere (code, comments, documentation), except `README.fr.md`.
- **Naming**: new Enforce scripts, classes and Net API functions start with `GDC_` (Workbench handlers: `GDC_EMCP_WB_<Name>`).
- `pytest` passes, and `claude plugin validate .` if you touched the plugin.

AI-assisted contributions are fine; you remain responsible for having checked the result on real data.

## License

By contributing, you agree that your contribution is distributed under the project's license, GPL-3.0-or-later (see [LICENSING.md](LICENSING.md)). Do not submit code you do not have the right to share, nor any Bohemia Interactive content (game files, API documentation, wiki pages).
