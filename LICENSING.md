# Licence

Copyright (c) 2025-2026 tanin69 / Grèce de canards. En cas de réutilisation, créditer **« tanin69 / Grèce de canards »**.

## Licence du serveur

`enfusion-mcp-py` est un logiciel libre : vous pouvez le redistribuer et le modifier selon les termes de la **GNU General Public License** publiée par la Free Software Foundation, **version 3 ou (à votre choix) toute version ultérieure** (`GPL-3.0-or-later`). Il est fourni sans aucune garantie. Le texte complet, seul à faire foi, est dans [LICENSE](LICENSE).

Cela couvre tout le dépôt : le code Python, les scripts Enforce du Workbench (`src/enfusion_mcp/workbench/`), les tests et la documentation.

Les scripts GDC_EnfusionMCP que `wb_handlers_install` copie dans un mod servent seulement pendant le travail dans le Workbench. `wb_handlers_remove` les retire avant publication : ils ne font jamais partie d'un mod publié, et la GPL n'impose donc rien aux mods des utilisateurs.

## Code repris d'enfusion-mcp

Ce serveur est un portage en Python du serveur TypeScript **enfusion-mcp**. Une partie du code en dérive, en particulier les scripts du Workbench (`src/enfusion_mcp/workbench/handlers/*.c`, repris du commit `02673e2`). Pour ces parties, la notice d'origine reste due :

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

## Contenu de Bohemia Interactive

Le serveur ne contient ni ne redistribue aucun contenu de Bohemia Interactive. Il lit, sur le poste de l'utilisateur, les fichiers du jeu et des Arma Reforger Tools qu'il a installés. Les données qu'il génère à partir d'eux (documentation de l'API, pages du wiki de la communauté) restent sur ce poste, dans `%LOCALAPPDATA%\enfusion-py\data`. Ce contenu appartient à Bohemia Interactive et reste soumis à ses propres conditions.
