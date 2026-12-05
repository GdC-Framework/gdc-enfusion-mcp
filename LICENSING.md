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
