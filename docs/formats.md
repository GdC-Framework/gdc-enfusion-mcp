# Enfusion file formats

What the project decoded and verified on real data (Arma Reforger 1.9). **Before writing code that reads or writes one of these formats, start from here**: several were rediscovered more than once, with errors.

The matching code is in `src/gdc_enfusion_mcp/formats/`.

## Locations

- Game data: `<Arma Reforger>\addons\{core,data,rally}\`. Each subfolder contains `*.pak` files, a `resourceDatabase.rdb` and a `.gproj`.
- Workbench profile: `<Documents>\My Games\ArmaReforgerWorkbench\` (`addons\`, `logs\`, `profile\` folders). The game's: `…\My Games\ArmaReforger\`. `<Documents>` is the Windows known folder (`FOLDERID_Documents`), not always `%USERPROFILE%\Documents`: OneDrive can move it to `%USERPROFILE%\OneDrive\Documents`. The server reads it with `SHGetKnownFolderPath`; `ENFUSION_WORKBENCH_PROFILE` and `ENFUSION_GAME_PROFILE` override the profiles (a profile started with `-profile`, for example).
- Downloaded mods: `<profile>\addons\<Name>_<GUID>\`, with a `ServerData.json` (name, version) and `.pak` files.

## `.pak` archives (PAC1)

`formats/pak.py`.

- **Header**: `FORM`, a size (u32 BE), then `PAC1`.
- **Sections**: `HEAD`, `DATA` and `FILE`, each with a u32 BE size.
- **Tree** (`FILE` section): each entry starts with a u8 type (0 = folder, 1 = file), then the name length (u8) and the name.
  - A folder continues with a u32 LE: the number of children.
  - A file continues with `<IIIIHBBI`: offset, compressed size, size, ?, ?, compression flag, level, timestamp.
- **A file's offset is absolute within the `.pak`**, not relative to the `DATA` section. (The original TypeScript server took it as relative, which shifted all its reads by 56 bytes.)
- Compressed files use zlib.
- `.pak` files contain **no** `.meta` files.
- Dates in the index are packing dates, not file modification dates.

### Overrides between game addons

34 paths exist in several game addons. According to the `.gproj` files, the chain is `core` ← `ArmaReforger` (`data` folder) ← `RallyDLC`, the latter declared as `AdditionalContent`. The version that counts is the base game's: `data` wins over `core`, and the DLC only provides what nobody else has.

## `resourceDatabase.rdb` resource database

`formats/rdb.py`. It is the only source of the game's GUIDs. Format verified down to the last byte on `data`, `core` and a project database.

### Version 7

- **Header**: `FORM`, size (u32 BE), `RDBC`, version (u32 LE = 7), total file size, a u32 at 0.
- **String table**: a string count, then each string {u32 length, null-terminated text}. Examples: `spruce`, `EBTPermissiveExport`.
- **Entries**: their count, then each entry:
  - u32 length, full null-terminated path;
  - u8 flags (0x01 = folder, 0x04 = file, 0x02 = extra block);
  - 5 unknown bytes;
  - u32 LE low part, then u32 LE high part of the GUID;
  - 8 extra bytes if `flags & 0x02`.
- **GUID** = hex(high part) followed by hex(low part); 0 means "no GUID".
- Control reference: `{A3BAF78F6F03315B}Prefabs/World/Game/TimeAndWeatherManager.et`.

### Version 6 (old mods)

Same structure, with two differences (established on 78 old mods):

- each entry has **8 more bytes**, always present, after the GUID; they start with a timestamp (`c240d162` = July 2022);
- the flags differ: folders `0x05`, files `0x06`, sometimes `0x02` or `0x04` alone. The 8-byte extra block only exists if `0x02` **and** `0x04` are present. Only `0x01` tells a folder from a file in both versions.

Verification: the 390 `.rdb` files of downloaded mods (312 v7, 78 v6) read with no leftover byte.

### Project database and `.meta`

- The Workbench keeps the open project's `resourceDatabase.rdb` up to date. The game and the dedicated server **load this cache** ("ResourceDB: loading cache"): a file added outside the Workbench, with its `.meta`, may be ignored until the cache is rebuilt (open the project in the Workbench, or set the `.rdb` aside).
- **The path written in a `.meta` (`Name "{GUID}path"`) is the one of the first registration.** The Workbench does not update it when the file is moved (378 `.meta` files out of 2,374 in a terrain project). The project's `.rdb` then gives the real path. A reference is therefore built from the `.meta`'s GUID and the file's real path.
- A file whose name is damaged by an encoding problem (`Ã©` instead of `é`) has a `.meta`, but its GUID is missing from the `.rdb`: the Workbench does not know it.
- `.c` and `.layer` files normally have no `.meta`.

## `.edds` textures

`formats/edds.py`. Verified on 300 game textures and on mod textures.

- A DDS header: **128 bytes**, or **148** if the pixel format's FourCC is `DX10`. About 80% of the game's textures are DX10 (mostly BC7, then BC1, BC4, BC5, BGRA). The others have the classic header: `DXT1`, `DXT5` or uncompressed 32-bit RGB.
- Then a table of one (tag, size) pair per mip: `COPY` (raw data) or `LZ4 ` (compressed).
- Then the mips, in table order, **smallest first** (the reverse of a `.dds`).
- An `LZ4 ` mip: u32 decompressed size, then blocks (u24 compressed size, u8 flags, LZ4 block). Blocks are **chained**: a copy can reach back into the output of previous blocks. Flag `0x80` marks the last block.
- Pure-Python decompression: 0.4 s for a 4096 × 4096 BC7 texture.
- PNG export with Pillow (≥ 11). Pillow refuses `BC1/BC2/BC3_UNORM_SRGB`: they are relabelled as non-sRGB (same bytes). It does not know BGRA, converted separately.

## Terrain: `.terr`, `.ttile` tiles, paint masks

`formats/terrain.py`. Verified on a mod terrain and on Arland.

- `.terr` and `.ttile` are **IFF** files: `FORM`, u32 BE size, `TERR` type, then sections (4-byte tag, u32 BE size, data). **No padding byte** after an odd-sized section, unlike classic IFF.

### `Terrain.terr` (version 9, `VERS` section)

- `HEAD` (32 bytes): u32 vertices in X, u32 vertices in Z, u32 vertices per block side (33), u32 blocks per tile side (4), f32 cell size (m), f32 height scale (1/32), f32 height offset (**−204.78125**, not −204.8), u32 (9).
  - A tile is (33 − 1) × 4 = 128 cells: 512 m with a 4 m cell, 256 m on Arland (2 m cell).
  - Tiles are numbered `tz × tiles_x + tx`. Arland has 16 × 16 tiles, Eden and Cain 50 × 50.
- `MATS`: u16 version (5 or 8 depending on the terrain), then up to the end, entries {u32 length **including the final zero**, name, zero}. These are the `{GUID}…emat` references of the materials, in the order of their number.
- The terrains of the editor's "slots" are version 5, with another structure: they are not read.
- A world's `.terr` is under the `.ent`'s folder: `Terrain/Terrain.terr` (Arland), `Eden/Eden.terr` (Eden).

### Tiles `<folder>/.Data/<.terr name>_<n>.ttile`

Sections `HGHT`, `BERR`, `GCTD` (not always present), `LRS2`, `TMAT`.

- **`HGHT`**: 129 × 129 u16, edges shared with neighbouring tiles. Height = value × scale + offset (from `HEAD`). The game triangulates each cell along the (i+1, j)–(i, j+1) diagonal.
- **`LRS2`**: for each block, u16 block number (`bx + bz × blocks_x` over the whole terrain), u16 0, u16 n, then n × u16 material numbers, **sorted**. Arland: 1 to 5 materials per block; a terrain saved in 1.9: up to 7.
- **`TMAT`**: one `BMAT` subsection per block: u16 bx, u16 bz (global block coordinates), u16 n, n × u16 materials **actually present** (subset of `LRS2`), then **packed data, not decoded yet**: probably each point's material. It drives the physical surfaces and **footstep sounds**. It is derived from the mask.
- **`GCTD`**: role unknown. Ground vegetation follows the mask, not `GCTD`.

### Paint mask `<folder>/.Data/<name>_<n>_layer.edds`

- Missing when each block of the tile has a single material. Rows in increasing Z, columns in increasing X, about 1 m per point.
- The first material of a block's `LRS2` list is the **implicit base**: its weight is what remains. Field k is the weight of material k + 1 of the list.
- **Two encodings**, recognised by the texture format:
  - `R32_UINT` (DX10): 6 fields of 5 bits, total 31, at most 7 materials per block (terrains saved with Workbench 1.9);
  - uncompressed 32-bit (classic header): 4 fields of 8 bits, total 255, at most 5 materials per block (Arland).
- Verified with no inconsistency (sum ≤ total, no weight outside the list) on 9.7 million points of a mod terrain and 16.6 million of Arland.
- The `.Data` mask (`.edds`, the one the game loads and the only one shipped in the `.pak` files) is identical to `.EditorData/<name>_<n>_layer.dds`.
- The wiki still states "5 surfaces per block": wrong since the `R32_UINT` encoding.

### What the Workbench does when a tile is modified outside it

Observed while painting with `terrain_paint_shape`:

- it **does not rewrite** a tile modified only on disk, neither when opening nor when saving after an entity change;
- it does not allow saving after a brush stroke that changes nothing (same material at 100%);
- after a real brush stroke, it **only recomputes `TMAT` for the block painted with the brush**: the other blocks are rewritten unchanged. The mask is recompressed in LZ4, `.EditorData` and `.Data` stay identical.

Hence the limit of `terrain_paint_shape`: until the tool can write `TMAT`, a brush stroke must be made in each affected block.

### Polylines and splines

- A spline's tangents (`SplinePointData`: `InTangent`, `OutTangent`) are only saved on points edited by hand.
- Elsewhere, the engine uses **Catmull-Rom tangents: (next point − previous point) / 2**. With them, the computed outline matches the engine's (`ShapeEntity.GenerateTesselatedShape`) within 1 mm; without the division by 2, the gap reaches 4.5 m.
- Saved tangents have not been compared with the engine yet.

## Enfusion text format

`formats/enfusion_text.py`. Used by `.et`, `.conf`, `.layer`, `.ent`, `.meta`, `.emat`, `.gproj`, `.st` files… The parser accepts the 41,541 files in this format found on a development machine (game, mods, projects), including:

- multi-value properties, quoted keys, `$grp` blocks and anonymous blocks;
- in strings, **only `\"` is an escape**: the Workbench does not escape the backslash;
- a **`\` at the end of a line** continues the line (localization tables);
- a tolerant mode for truncated files (4 game `.emat` files).

## Writing `.layer` files: the Workbench 1.9 canonical form

Established by having the Workbench save a hand-written `.layer` twice, then comparing.

- A `.layer` generated by a script must be written **directly in the canonical form**. Otherwise, the first save in the Workbench rewrites it entirely, and the git diff becomes meaningless.
- Observed rules:
  - **one array element per line** (for example `PlanetPreset { … }`);
  - **flags in hexadecimal**, as two words: `Layers 0x80 0`, not `Layers 128` (the decimal form is accepted when reading);
  - **rotation: `angles x y z`**. The old `angleX`/`angleY`/`angleZ` form is accepted when reading and converted when saving;
  - some entity scripts set variables when loaded in the editor, which the Workbench then writes even at their default value. Example: `TimeAndWeatherManager` adds `"Internal variant transition" 0`, `"Internal subvariant 0" 0` and `"Internal subvariant 1" 0`;
  - entity order is rearranged on the first save, then **stable**: a second save without changes is identical byte for byte.
- **Reliable reference**: a file saved by Workbench 1.9 itself. The game's worlds in the `.pak` files are **compiled to binary** (`EBIN` header). The wiki does not describe this syntax.
- Never write a `.layer` from memory.

## Text-format worlds (Workbench 1.9)

- A world's `.ent` is **empty** (0 bytes): the content is in the layers (`<world>_Layers/`), and the terrain is declared there by a `GenericTerrainEntity` without a path.
- A subscene (mission world on top of a terrain) designates its parent world through the `Parent` of its `.ent`.

## `.st` localization tables

Canonical form (saved by the Workbench): entries **sorted by identifier**; a created entry gets `Modified`, `Author` and `LastChanged`, an entry that was only modified does not.

## `enfusion://` links

`enfusion://WorldEditor/~<project ID>:<world .ent>;x,y,z;pitch,yaw,0` opens the World Editor on a world, camera at the given point (no `~<ID>:` prefix for a base game world; yaw 0 = north). `world_link` puts the camera 40 m above the ground and 30 m south of the point, facing north.

## Mod load order

`tools/mod_conflicts.py`. Checked against the `Loaded addons` lines of dedicated server logs for the GDC modset (about 60 mods).

- **Order**: the order of the server's mod list (`game.mods`), each mod preceded by its dependencies not loaded yet, recursively, in the order of the `Dependencies` of its `.gproj`. The base game comes first.
- **`modded class`**: the override of the last loaded mod runs first; `super` calls the previous one. An override that does not call `super` ends the chain: the overrides of the mods loaded before it never run.
- **Same path in two mods**: prefabs, configs and layouts (`.et`, `.conf`, `.layout`, `.ct`) are written as property deltas over their parent and merged, so two mods only conflict where they set the same property of the same object differently; the last loaded wins. Other files (materials, particles, animation graphs, scripts...) are replaced whole by the last loaded mod.
