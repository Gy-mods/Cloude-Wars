# Cloude Wars developer notes

Cloude Wars is an addon for [New Bedwars](https://github.com/l299l/NewBedwars-Free) by l299l (GPL-3.0, see
`LICENSE.txt`). Until 1.2.1 it was a fork of New Bedwars 2.4-beta; since 2.0.0 it is its own plugin that only uses New
Bedwars' addon API (`com.l299l.newbedwars.api`, documented in New Bedwars' `docs/api/`). 2.2.0 needs New Bedwars
3.0.0. The git history still has the fork; the `upstream` remote is New Bedwars' repository (branch `master`; handy for
reading its code, e.g. `git show upstream/master:newbedwars-plugin/...`). Never push its tags; `git fetch upstream
--no-tags` keeps them out (New Bedwars moved its `v2.6-beta` tag once, so fetching them can fail). The GitHub repository
is [Gy-mods/Cloude-Wars](https://github.com/Gy-mods/Cloude-Wars) (`origin`).

## New Bedwars versions and the API

- The API comes from JitPack (`com.github.l299l.NewBedwars-Free:newbedwars-api:v3.0.0`, see `pom.xml`). From 3.0.0 on
  it is stable: a 3.x release only adds to it, and removals are announced as deprecations and wait for 4.0. So a build
  for 3.0.0 runs on every 3.x; before using something newer, check `NewBedwarsAPI.getApiVersion()` (3 = 3.0.0).
- 3.0.0 removed what Cloude Wars 2.0 and 2.1 used (`TeamView.getColor`, `TeamEditor.setColor`, the `ShopGui`
  constructor with `closeOnTransaction`), so one build can't serve both. `CloudeWars.onEnable` refuses New Bedwars older
  than 3.0 (console error, plugin stays off); servers on 2.7-beta or 2.8-beta keep Cloude Wars 2.1.0.
- Team colors are strings now: New Bedwars' color ids are the vanilla text color names (`TeamView.getColorId()`, GOLD),
  while `cloudewars.yml` uses the block color names of `/bw createTeam` (orange). `TeamColors` translates; what players
  see (`teams.yml` colors, gradients) comes from `getDisplayNameComponent()` and `getTextColor()`.

## Code (`me.sirsz.cloudewars`)

- `CloudeWars`: the plugin. `onEnable` checks the New Bedwars version, loads `cloudewars.yml` and registers `/bw trim`
  (LOBBY and GAME), `/bw setBuildSymmetry` and `/bw syncSymmetry` (SETUP_BASIC), the `SNOW_GOLEM` shop logic and
  (`items.ShopItems`) the snow golem shop item. `reload()` (also `/cloudewars reload`) re-creates the features and
  their listeners; API registrations stay. It warns when it finds Cloude Wars 1.x Bedwars data
  (`plugins/CloudeWars/data/arenas`) that belongs in `plugins/NewBedwars`.
- `cosmetics`: armor trims. `ArmorTrims` listens to `ArmorEquipEvent` and adds the player's trims in the team color's
  material (`trims.materials`); choices are in `trims.yml` (per server). Pieces without a choice keep New Bedwars' own
  team trim (`Trim` in its `teams.yml`, `TeamView.getArmorTrim()`). `TrimCommand` is `/bw trim`.
- `teams`: `TeamBlocks` (white block -> color, oak -> team wood), `TeamWood` (`ShopItemStackEvent`: the shop shows and
  gives team planks), `TeamBlockMarks` (map maker team blocks: `#N#` items placed by a player in setup mode, saved in
  `teamblocks/<arena>.yml`, recolored at `GameStartEvent`), `TeamColorRandomizer` (before a round, when the first player
  joins a waiting arena, `TeamEditor.setColorId` gives the teams random colors from `team-colors` and `setDisplayName` a
  matching name; each team's set-up color id is kept in its extra data `base-color` for the team numbers; at game start
  each team's bed is painted), `GameListener` (the events).
- `items`: the snow golem (`SnowGolems`, `SnowGolemLogic` = shop logic `SNOW_GOLEM`; it comes back below the arena's
  quick void height, or after falling 3 blocks over nothing without one) and `ShopItems` (`registerShopItem` adds the
  `SnowGolem` item; the egg and `Wood` are put into every shop GUI once, after `Silverfish` / `Wool`, through the
  shop editor API; done GUIs are listed in `shop.yml`).
- `mapmaker`: symmetry (`BuildSymmetry`, `Layout`, `CopyRule`, `SymmetryCopy`, `Quarter`, `Half`, `Region`); see the
  README for what it does. Choices are in `symmetry/<arena>.yml`. After copying, `/bw save` updates New Bedwars' saved
  map copy (its map reset system since 2.5).

## Build and deploy

```bat
powershell -File tools\deploy.ps1
```

Runs `mvn package` (Maven from PATH, or the copy bundled with IntelliJ IDEA) and copies the jar to
`servers/bedwars1/plugins/CloudeWars.jar`. Stop `bedwars1` first: Windows keeps the loaded jar locked.

## Test network (`servers/`, only the start scripts are in git)

| Server | Address | RCON | What |
| --- | --- | --- | --- |
| `proxy` | **127.0.0.1:25575** | - | Velocity 4.3.0 (needs Java 25) + `NewBedwars-Proxy-<version>.jar`, offline mode, modern forwarding. Players connect here. |
| `lobby` | 127.0.0.1:25591 | 25592 | Paper 1.21.11 + New Bedwars, `Network.Mode: LOBBY` |
| `bedwars1` | 127.0.0.1:25593 | 25594 | Paper 1.21.11 + New Bedwars + Cloude Wars, `Network.Mode: GAME`, arena `mini` |

- Start everything: `servers\start-all.bat` (one window per server). Stop the Paper servers with `stop`, the proxy with `shutdown`.
- Players join a game from the lobby with `/bw join mini` (or `/bw join`); the proxy sends them to bedwars1.
- Console commands from outside: `python tools\rcon.py [--server lobby] "list"` (default server: `bedwars1`).
- Arena `mini`: two islands (1 player each, 2 needed to start, 10 s countdown) and a middle island with a diamond
  generator; its teams were set up as red and blue. The arena world's dimension is `minecraft:mini`; console
  teleports into it need `execute in minecraft:mini run tp ...`.
- The proxy is in offline mode and only listens on 127.0.0.1. Before letting other PCs or the internet in, turn on
  `online-mode` in `velocity.toml` and `proxies.velocity.online-mode` in each server's `config/paper-global.yml`.

## In-game tests (MCP Control)

`tools/mc_clients.py` starts offline clients through MCP Control (`../MCPControl`), each with its own bridge, and
drives them over MCP Control's HTTP API (run it from Bash; PowerShell mangles JSON arguments with spaces):

```bash
python tools/mc_clients.py launch Tester1 25582
python tools/mc_clients.py call 25582 connect_to_server '{"address":"localhost:25575"}'
python tools/mc_clients.py call 25582 run_command '{"command":"bw join mini"}'
python tools/mc_clients.py stop 25582
```

An optional third `launch` argument picks another SKLauncher version, e.g. `fabric-loader-0.19.5-26.3` for a 26.3
client (MCP Control has builds for Fabric 1.21.11 and 26.3 and NeoForge 1.21.1).

`tools/bot.py` is a scripted 1.21.11 player that needs almost no memory (a real client takes about 2 GB). It joins,
follows the proxy to other servers, runs commands, clicks menus, places blocks, uses items and prints what the server
told it. It sees no blocks and doesn't move by itself, so combine it with RCON:

```bash
python tools/bot.py run Tester1 127.0.0.1:25575 25571
python tools/bot.py do 25571 cmd "bw join mini"
```

`Claude` is an op on `bedwars1` (it has `newbedwars.network.bypass`, so it can stay there without a join ticket, e.g.
to set up arenas). If a command answers "Chat disabled in client options", the player is dead: `respawn` first.
Clients can't see chest contents; check them with RCON `data get block`.

New Bedwars 3.0 habits: players leave a game with `/bw lobby` (`/bw leave` is for setup), `/bw reload` only works for a
player outside arenas (not in the console), and New Bedwars saves its arenas on reload and shutdown, so edit
`data/arenas/<arena>.json` only while the server is off.

More test tools (each has its usage at the top):

- `tools/symmetry_test.py`: every symmetry kind in fresh test arenas on bedwars1, with team blocks placed by the player
  `Claude` (a real client, or `tools/bot.py` with the `bot` flag). Afterwards stop the server and delete the `sym*`
  worlds, their `arenas/` and `maps/` entries in New Bedwars' `data/`, and their `teamblocks/` / `symmetry/` files.
- `tools/snowball_watch.py`: counts the snow golems' snowballs and follows a player's position (knockback).
- `tools/load_test.py`: starts fresh Paper servers of other versions with plugin jars (downloads Paper), all at the
  same time, and reports how they loaded; the servers stay for a look at their files (e.g. the shop GUIs Cloude Wars
  changed).

## Other folders

- `archive/` (not in git): release jars and notes, the earlier Gradle addon attempt.
