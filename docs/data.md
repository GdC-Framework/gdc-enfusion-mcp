# API and wiki data

The `api_search`, `api_class`, `component_search`, `wiki_search` and `wiki_read` tools read data **generated on the user's machine**: the Enforce API documentation and the BI community wiki pages belong to Bohemia Interactive, and this repository does not redistribute them.

## Location

`%LOCALAPPDATA%\gdc-enfusion-mcp\data\` by default (`ENFUSION_DATA_DIR` variable for another folder):

- `api/`: `enfusion-classes.json`, `arma-classes.json`, `hierarchy.json`, `groups.json`, `enums.json`;
- `wiki/`: `pages.json` (BI wiki pages and engine documentation pages), and the original `export.xml` if kept.

Each command backs up the files it replaces (`%LOCALAPPDATA%\gdc-enfusion-mcp\backups\`).

## Enforce API: `gdc-enfusion-mcp-api-scrape`

It reads:

- the Doxygen documentation installed with the Tools: `<Arma Reforger Tools>\Workbench\docs\EnfusionScriptAPI` or `EnfusionScriptAPIPublic` (engine) and `ArmaReforgerScriptAPIPublic` (game);
- the game's `.c` scripts, inside the `.pak` files, for the **enumerations**, which the public documentation does not define (808 in 1.9.0.42).

It also writes the 24 tutorial pages of the engine documentation (`Page_*.html`) into `wiki/pages.json`, keeping the BI wiki pages already there. Run it again **after each game or Tools update**. `--dry-run <file>` writes the result to a separate file, for comparison.

Defects of the original TypeScript scraper, fixed here:

- method name = text of the **first** link of the signature (the old one concatenated all links: more than 10,000 glued names such as `OnGameModeEndSCR_GameModeEndData`);
- inherited members are no longer counted as the class's own (the data goes from 58 to 26 MB);
- template class names, and parameters split while respecting `<…>`;
- parents and children taken from `hierarchy.html` (the old one guessed them from the coordinates of the diagram image);
- detailed descriptions matched by anchor, `D:/jenkins/…` paths removed;
- 4 names exist both in the engine and in the game (`RplComponent`, `RplComponentClass`, `GraphNode`, `ServerInfo`): the two entries complement each other, and `api_class` shows both.

## BI wiki: `gdc-enfusion-mcp-wiki-convert <export.xml>`

### Why a manual export

The `community.bistudio.com` site blocks automated access: the pages and the content queries of the MediaWiki API (`list=allpages`, `action=query&export`) return the Cloudflare anti-bot challenge (403). The project does not try to bypass this control. Refreshing is therefore done by hand, in the browser.

### Procedure

1. Open `https://community.bistudio.com/wiki?title=Special:AllPages&namespace=5050&hideredirects=1` (the whole `Arma Reforger:` namespace, no. 5050) and save the page as HTML (then the following ones, if there is a "Next page").
2. Extract the list of full titles, one per line (`titles.txt`). Claude can do this from the saved HTML pages.
3. On `https://community.bistudio.com/wiki/Special:Export`, paste `titles.txt`, tick *current revision only* and *Save as file*, **untick** *Include templates*.
4. Run `gdc-enfusion-mcp-wiki-convert <export.xml>`. It backs up the old `pages.json` and replaces the BI wiki pages, keeping the engine documentation ones.

Order of magnitude (November 2026): about 265 pages, three empty ones dropped.

### Markup conversion

`src/gdc_enfusion_mcp/wiki_convert.py` produces text close to Markdown. What to know to evolve it:

- lists are processed **before** headings (`== x ==` → `## x`), otherwise the numbered-list rule catches the headings;
- **templates** are parsed with their nesting and converted according to their meaning: `{{Controls|Ctrl|O}}` → `Ctrl+O`, `{{GVI|armaR|1.6.0}}` → `(since 1.6.0)`, `{{hl}}` → `` `x` ``, `{{Feature}}` → **Note:**, `{{Icon|checked}}` → ✔… An unclosed template (wiki error) stops at the end of its paragraph;
- **code** (`<enforce>`, `<syntaxhighlight>`, `<pre>`, `<code>`, `<nowiki>`) is protected during conversion: otherwise `array<string>` becomes `array`;
- tables are rendered as Markdown tables (`||` and `!!` cells, `{{!}}` inside a template, nested tables flattened). Known limit: merged cells (`colspan`, `rowspan`) shift the columns.

### The wiki does not always follow the engine

Example: several terrain pages still state "5 surfaces per block" ("As of v0.9.5"), whereas terrains saved with Workbench 1.9 have up to 7. **Check against real data** (game files, files saved by the Workbench, API) before trusting a figure from the wiki.
