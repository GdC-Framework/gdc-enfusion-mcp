# gdc-enfusion-mcp

*[English](README.md) · Français*

Serveur [MCP](https://modelcontextprotocol.io) en Python pour **Arma Reforger** et son moteur **Enfusion**. Il donne à une IA (Claude ou tout autre client MCP) un accès direct et vérifiable aux fichiers du jeu, aux mods, aux terrains, à la documentation et au Workbench, pour le modding et le mission making.

Il est né d'un constat : sans lui, l'IA redécouvre à chaque session le format des `.pak` ou les pièges du Workbench, ou répond de mémoire. Avec lui, elle lit les vraies données de **votre** installation.

## Principe : uniquement des services de base

Chaque outil fait **une seule opération, bien définie et vérifiable** : lire un fichier du jeu, donner le GUID d'une ressource, lister les entités d'un calque, ajouter une entité avec sauvegarde. C'est l'IA qui les assemble, et cet assemblage reste visible dans la conversation. Il n'y a pas d'outil du type « créer un mod complet » : vous gardez la compréhension de ce qui se fait.

- **Lecture et écriture séparées**, un outil par domaine.
- **Sauvegarde avant toute écriture**, hors du mod : `%LOCALAPPDATA%\gdc-enfusion-mcp\backups\<horodatage>_<action>\`.
- **Le Workbench n'est jamais tué.** Il n'est lancé (`wb_launch`) qu'à votre demande, et `wb_close` ne ferme qu'un Workbench lancé ainsi, comme la croix de sa fenêtre.
- **Aucun contenu de Bohemia Interactive n'est redistribué** : la documentation de l'API et du wiki est générée sur votre poste (voir plus bas).

## Prérequis

- Windows, avec **Arma Reforger** et **Arma Reforger Tools** installés par Steam.
- [`uv`](https://docs.astral.sh/uv/) (il installe lui-même le Python nécessaire) : `winget install --id=astral-sh.uv -e`, puis redémarrer VS Code pour qu'il trouve `uv` dans le PATH.
- Un client MCP : [Claude Code](https://claude.com/claude-code) (extension VS Code ou terminal), ou un autre.

## Installation

### Claude Code : le plugin

Dans Claude Code (la zone de saisie de l'extension VS Code, ou le terminal) :

```
/plugin marketplace add GdC-Framework/gdc-enfusion-mcp
/plugin install gdc-enfusion-mcp@gdc-enfusion-mcp
```

Avec Claude Code 2.1.275 ou plus récent, une seule commande suffit : `/plugin install gdc-enfusion-mcp --marketplace GdC-Framework/gdc-enfusion-mcp`.

Le plugin apporte :

- **le serveur**, lancé par `uvx` à la version du plugin (le premier lancement le télécharge, environ 10 s). Ses outils s'appellent `mcp__plugin_gdc-enfusion-mcp_enfusion__<outil>` ;
- **quatre *skills*** qui disent à Claude comment enchaîner les outils : `workbench-setup` (préparer le Workbench pour les outils `wb_*`), `terrain-painting` (peindre une forme, puis le coup de pinceau dans le Workbench), `data-setup` (données de l'API et du wiki), `mod-release` (contrôles, build et test avant de publier un mod). Claude les charge quand il en a besoin ; vous pouvez aussi les appeler, par exemple `/gdc-enfusion-mcp:terrain-painting`.

Avec le plugin, les commandes de préparation des données de la section suivante passent par `uvx` :

```bash
uvx --from git+https://github.com/GdC-Framework/gdc-enfusion-mcp@v0.3.1 gdc-enfusion-mcp-api-scrape
```

Ne déclarez pas en plus le serveur à la main (section suivante) : ses outils apparaîtraient en double.

#### Mises à jour

Le plugin fixe la version du serveur : **mettre à jour le plugin met aussi à jour le serveur**.

- **Automatique (conseillé)** : `/plugin`, onglet *Marketplaces*, sélectionner `gdc-enfusion-mcp`, activer la mise à jour automatique. Elle est désactivée par défaut pour les marketplaces autres que celle d'Anthropic. Ensuite, dans une session interactive, dans les dix minutes qui suivent votre premier message, Claude Code rafraîchit la marketplace et met le plugin à jour. Quand `Plugin updated: gdc-enfusion-mcp · Run /reload-plugins to apply` s'affiche, tapez `/reload-plugins` ; sinon, la nouvelle version se charge au lancement suivant.
- **À la main** : `/plugin`, onglet *Marketplaces*, `gdc-enfusion-mcp`, *Update marketplace* (cela met aussi le plugin à jour). Depuis un terminal : `claude plugin marketplace update gdc-enfusion-mcp`, puis `claude plugin update gdc-enfusion-mcp@gdc-enfusion-mcp`.
- Les variables d'environnement `DISABLE_UPDATES`, `DISABLE_AUTOUPDATER` ou `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` coupent la mise à jour automatique (sauf si `FORCE_AUTOUPDATE_PLUGINS=1` est aussi défini).

Pour être prévenu des nouvelles versions, quel que soit votre client : sur GitHub, *Watch* › *Custom* › *Releases* sur ce dépôt. Les changements sont décrits dans le [CHANGELOG](CHANGELOG.md).

### Autres clients MCP, ou sans le plugin

Avec `uv`, le serveur s'installe depuis ce dépôt, sans le cloner :

```bash
uv tool install git+https://github.com/GdC-Framework/gdc-enfusion-mcp
```

Cela installe trois commandes : `gdc-enfusion-mcp` (le serveur), `gdc-enfusion-mcp-api-scrape` et `gdc-enfusion-mcp-wiki-convert` (la préparation des données). Il n'y a pas de mise à jour automatique de cette façon : pour mettre à jour, `uv tool upgrade gdc-enfusion-mcp`, puis redémarrer le client (ou reconnecter le serveur). S'abonner aux versions du dépôt (plus haut) dit quand le faire.

Puis déclarez le serveur dans votre client. Pour Claude Code, une fois pour tous vos projets :

```bash
claude mcp add --scope user gdc-enfusion-mcp -- gdc-enfusion-mcp
```

Pour [Codex](https://developers.openai.com/codex/mcp) (la CLI et l'extension VS Code partagent la même configuration) :

```bash
codex mcp add gdc-enfusion-mcp -- gdc-enfusion-mcp
```

ou, dans `~/.codex/config.toml` :

```toml
[mcp_servers.gdc-enfusion-mcp]
command = "gdc-enfusion-mcp"
```

Pour un autre client, la configuration habituelle est :

```json
{ "mcpServers": { "gdc-enfusion-mcp": { "command": "gdc-enfusion-mcp" } } }
```

Les *skills* du plugin Claude Code ne sont pas disponibles dans les autres clients ; les instructions du serveur lui-même (des règles comme ne jamais lancer le Workbench sans demande), si.

### Variables d'environnement (facultatives)

| Variable | Rôle | Par défaut |
|---|---|---|
| `ENFUSION_GAME_PATH` | Dossier d'Arma Reforger | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger` |
| `ENFUSION_WORKBENCH_PATH` | Dossier d'Arma Reforger Tools | `C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger Tools` |
| `ENFUSION_DATA_DIR` | Données générées (API, wiki) | `%LOCALAPPDATA%\gdc-enfusion-mcp\data` |
| `ENFUSION_BACKUP_DIR` | Sauvegardes | `%LOCALAPPDATA%\gdc-enfusion-mcp\backups` |
| `ENFUSION_PROJECT_DIRS` | Dossiers de projets locaux, séparés par `;` (chaque sous-dossier qui contient un `.gproj` est un projet, comme avec le `-addonsDir` du jeu), trouvés en plus des projets récents du Workbench | aucun |
| `ENFUSION_WORKBENCH_PROFILE` | Profil du Workbench (dossiers `addons`, `logs`, `profile`) | `<Documents>\My Games\ArmaReforgerWorkbench`, avec le dossier Documents que connaît Windows (déplacé par OneDrive, par exemple) |
| `ENFUSION_GAME_PROFILE` | Profil du jeu (dossier `addons`) | `<Documents>\My Games\ArmaReforger` |
| `ENFUSION_SNAPSHOT_DIR` | Copies de mods gardées par `addon_snapshot` | `%LOCALAPPDATA%\gdc-enfusion-mcp\snapshots` |
| `ENFUSION_WORKBENCH_HOST`, `ENFUSION_WORKBENCH_PORT` | Net API du Workbench | `127.0.0.1`, `5775` |

## Préparer les données de l'API et du wiki

Les outils `api_*` et `wiki_*` lisent des données générées chez vous. Sans elles, ils répondent avec la commande à lancer.

- **API Enforce** (classes, méthodes, enums) et pages de la doc du moteur, à partir de la doc installée avec les Tools et des scripts du jeu. Quelques minutes, à relancer après chaque mise à jour du jeu :

  ```bash
  gdc-enfusion-mcp-api-scrape
  ```

- **Wiki de la communauté BI** : à partir d'un export XML du wiki (*Special:Export*), que le site ne permet pas d'automatiser. La procédure est dans [docs/data.md](docs/data.md) :

  ```bash
  gdc-enfusion-mcp-wiki-convert chemin\vers\export.xml
  ```

## Préparer le Workbench (outils `wb_*`)

Les outils `wb_*` pilotent le Workbench par sa **Net API**, avec des scripts Enforce qu'il faut installer dans le mod ouvert.

1. Activer la Net API : *File > Options > General > Net API* (port 5775).
2. Installer les scripts dans le mod sur lequel vous travaillez : demander à l'IA `wb_handlers_install` (ils vont dans `<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/`).
3. Ouvrir le Workbench **sur ce mod** (`wb_launch`, ou vous-même avec `-gproj <chemin du .gproj>`) : les scripts se compilent à l'ouverture du projet.
4. **Avant de publier le mod, retirer les scripts** avec `wb_handlers_remove`. `mod_validate` signale des scripts oubliés, et `mod_build` refuse de construire tant qu'ils sont là.

## Les outils

| Domaine | Outils | Ce qu'ils font |
|---|---|---|
| Jeu de base | `game_browse`, `game_read`, `asset_search`, `game_resource` | Parcourir et lire les `.pak` du jeu (vue fusionnée de core, data et rally), chercher une ressource, convertir chemin ↔ GUID. |
| Mods téléchargés | `addon_browse`, `addon_read`, `addon_search` | Lire les mods des profils Workbench et jeu ; « quels mods remplacent ce fichier ? ». |
| Mises à jour de mods | `addon_snapshot`, `addon_diff`, `addon_exposure` | Garder une copie d'un mod avant une mise à jour ; comparer deux versions (fichiers, classes de script, GUID, dépendances, diff d'un fichier) ; ce qu'un projet local utilise dans un mod. |
| Projets locaux | `project_browse`, `project_read`, `project_write`, `project_resource` | Lire et écrire les fichiers d'un mod en développement, avec sauvegarde ; références `{GUID}chemin`. |
| Mod | `workshop_info`, `mod_validate`, `mod_build`, `server_config`, `mod_conflicts` | Identité et dépendances, contrôles sans build, build des données, config de serveur dédié de test, conflits entre les mods d'une liste dans l'ordre de chargement. |
| Textures | `texture_info`, `texture_export` | En-tête d'une `.edds`, export d'un mip en PNG pour la regarder. |
| Terrain | `terrain_info`, `terrain_height`, `terrain_surface`, `terrain_surface_map`, `terrain_paint_shape`, `world_link` | Grille et matériaux, altitude, matériaux peints en un point ou sur une zone (PNG), peinture d'une forme, lien `enfusion://` qui ouvre le World Editor au-dessus d'un point. |
| Documentation | `wiki_search`, `wiki_read`, `api_search`, `api_class`, `component_search` | Wiki hors ligne et API Enforce. |
| Logs | `log_summary` | Résumé d'un `console.log` (client, serveur, Workbench) : versions, chronologie, erreurs regroupées. |
| Workbench, gestion | `wb_status`, `wb_recent_projects`, `wb_handlers_install`, `wb_handlers_remove`, `wb_launch`, `wb_close` | État, scripts, lancement et fermeture. |
| Workbench, lecture | `wb_state`, `wb_entities_list`, `wb_entity_get`, `wb_layers_list`, `wb_shape_points`, `wb_terrain_get`, `wb_script_editor_get`, `wb_localization_get` | Lire le monde ouvert et les éditeurs. |
| Workbench, écriture | `wb_entity_create`, `wb_entity_delete`, `wb_entity_set`, `wb_component_set`, `wb_selection_set`, `wb_layers_set`, `wb_clipboard`, `wb_editor`, `wb_open_resource`, `wb_world_save`, `wb_prefab_create`, `wb_resource_register`, `wb_resource_rebuild`, `wb_reload`, `wb_script_editor_open`, `wb_localization_open`, `wb_localization_set`, `wb_localization_save` | Modifier le monde ouvert (annulable jusqu'à l'enregistrement), créer des prefabs, enregistrer des ressources, recharger les scripts, éditer les tables de traduction. |

La description de chaque outil, que lit l'IA, détaille ses paramètres et ses garde-fous.

## Limites connues

- **Boîtes de dialogue du Workbench.** Une question posée par le Workbench (« Do you want to save changes? », autorisation de script…) bloque toute la Net API jusqu'à votre réponse. Aucune API ne dit si un monde a des modifications non enregistrées.
- **`wb_reload(scripts="workbench")`** recharge aussi le monde ouvert : le Workbench demande alors d'enregistrer.
- **`wb_clipboard duplicate`** passe par le presse-papiers et l'écrase.
- **`wb_close`** ne ferme qu'un Workbench lancé par `wb_launch` ; un Workbench que vous avez ouvert, c'est à vous de le fermer.
- **`terrain_paint_shape`** :
  - n'écrit que Workbench fermé, et seulement sur des masques au format `R32_UINT` (terrains enregistrés avec le Workbench 1.9) ;
  - **ne régénère pas la section `TMAT` des tuiles**, qui donne le bruit des pas : dans les blocs que l'outil indique, donnez un vrai coup de pinceau dans le Workbench, puis enregistrez. La végétation au sol, elle, suit bien la peinture.
- **Mondes du jeu** : ils sont compilés en binaire (`EBIN`) dans les `.pak` et ne se lisent pas en texte. Les mondes des projets (format texte du Workbench 1.9) se lisent par leurs calques.
- **`addon_diff`** ne compare le contenu que des fichiers texte : les fichiers binaires (textures, modèles, sons) sont comparés par leur taille, et un instantané ne les garde pas. Les classes sont trouvées en lisant les scripts comme du texte, sans les compiler.
- **`mod_conflicts`** repère les appels à `super` en lisant les scripts comme du texte : un appel conditionnel compte comme un appel. Il ne voit que les surcharges dans les blocs `modded class`.
- **Pages et fichiers longs** : `wiki_read` se lit par morceaux (`offset`) ; `game_read` et `addon_read` peuvent dépasser la limite de réponse sur les très gros scripts.

## Documentation

La documentation détaillée est en anglais.

- [docs/formats.md](docs/formats.md) : formats de fichiers décodés (`.pak`, `.rdb`, `.edds`, terrain, format texte, `.layer`…).
- [docs/workbench.md](docs/workbench.md) : le Workbench et sa Net API, ce qu'on a appris en direct.
- [docs/data.md](docs/data.md) : génération des données de l'API et du wiki.
- [docs/design.md](docs/design.md) : décisions de conception, pour les contributeurs.
- [docs/maintenance.md](docs/maintenance.md) : tests, projet de test, routine après une mise à jour du jeu.
- [docs/mcp-servers-survey.md](docs/mcp-servers-survey.md) : les autres serveurs MCP pour Arma Reforger.
- [BACKLOG.md](BACKLOG.md) : travaux prévus et idées ; [CHANGELOG.md](CHANGELOG.md) : versions publiées.
- [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais) : signaler un bug, proposer un outil, contribuer du code.

## Licence

GPL v3 ou ultérieure. Crédit : **tanin69 / Grèce de canards**. Le projet est parti d'un portage en Python d'[enfusion-mcp](https://github.com/Articulated7/enfusion-mcp) (MIT), dont il garde quelques parties. Détails dans [LICENSING.md](LICENSING.md).
