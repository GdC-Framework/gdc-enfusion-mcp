# Licensing

Copyright (c) 2025-2026 tanin69 / Grèce de canards. When reusing, credit **"tanin69 / Grèce de canards"**.

## Server license

`gdc-enfusion-mcp` is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License** as published by the Free Software Foundation, **either version 3 of the License, or (at your option) any later version** (`GPL-3.0-or-later`). It comes without any warranty. The full text, which alone is authoritative, is in [LICENSE](LICENSE).

This covers the whole repository: the Python code, the Workbench Enforce scripts (`src/gdc_enfusion_mcp/workbench/`), the tests and the documentation.

The GDC_EnfusionMCP scripts that `wb_handlers_install` copies into a mod are only used while working in the Workbench. `wb_handlers_remove` removes them before publishing: they are never part of a published mod, so the GPL places no obligation on users' mods.

## Code taken from enfusion-mcp

gdc-enfusion-mcp started as a Python port of the TypeScript server **enfusion-mcp**, during which many errors were fixed. It has since been greatly extended, following its own design rules (see [docs/design.md](docs/design.md)). Part of the code still derives from enfusion-mcp, in particular some of the Workbench scripts (`src/gdc_enfusion_mcp/workbench/handlers/*.c`, taken from commit `02673e2` and modified since). For those parts, the original notice still applies:

```
MIT License

Copyright (c) 2025 enfusion-mcp contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Bohemia Interactive content

The server neither contains nor redistributes any Bohemia Interactive content. It reads, on the user's machine, the files of the game and of the Arma Reforger Tools they installed. The data it generates from them (API documentation, community wiki pages) stays on that machine, in `%LOCALAPPDATA%\gdc-enfusion-mcp\data`. That content belongs to Bohemia Interactive and remains subject to its own terms.

Files obtained through the server, such as a texture exported as PNG by `texture_export` or a game file read with `game_read`, remain Bohemia Interactive content too. Use them to understand and build mods for Bohemia's games; do not redistribute them, nor use them outside Bohemia's games.

## Interoperability

The server exists to make modding Bohemia Interactive's games easier, which is the use the [Arma Reforger Tools EULA](https://store.steampowered.com/eula/1874910_eula_0) allows: "designing, developing, testing, and producing non-commercial game content for computer games developed by Us".

How the file formats described in [docs/formats.md](docs/formats.md) were established:

- **By observation only**: reading files that the user installed and is licensed to use (game, Tools, mods), and comparing them with what Workbench itself reads and writes. No Bohemia Interactive executable was decompiled or disassembled.
- **Through official interfaces** for driving Workbench: its Net API and Enforce scripts, as Bohemia documents them.
- **For interoperability**: so that a modder's tools can read and write the files their mods are made of. The server touches no online service and does not help cheating.

The Arma Reforger and Arma Reforger Tools EULAs forbid reverse engineering the software, its files and its data, and state that they are "valid to the maximum extent permitted by law and nothing in it limits any of Your rights set by the applicable law". The applicable law is Czech, hence European Union law, under which:

- a lawful user may observe, study or test how a program works to determine the ideas and principles behind it, while using it normally; a contract cannot exclude this ([Directive 2009/24/EC](https://eur-lex.europa.eu/eli/dir/2009/24/oj), articles 5(3) and 8);
- the format of the data files used by a program is not protected by copyright as such, and observing a program to understand it does not infringe its license ([CJEU, SAS Institute, C-406/10, 2012](https://curia.europa.eu/juris/liste.jsf?num=C-406/10)).

The documentation therefore describes formats, never Bohemia Interactive content. This section explains the project's approach; it is not legal advice. Questions or objections from Bohemia Interactive are welcome as an issue or by contacting Grèce de canards.
