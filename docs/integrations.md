# Shipping a tile with your tool

A tool puts a tile on the bar by shipping a `.tile` file ([tiles.md](tiles.md)). There are three ways, from least to most effort for the user.

## 1. A registry entry

Open a pull request adding `registry/<tool>`:

```ini
detect=command -v swd
tile=swd integration onebar
homepage=https://github.com/WernerVdM97/swarmdeck
```

onebar runs `detect` at every rebuild. When it succeeds, `tile` is run and its output is the tile. The user installs your tool and the tile appears at the next rebuild; remove the tool and it goes. The tile is printed by your tool, so it can change with your releases without touching this repo. Keep `tile` fast and side-effect free: it runs on rebuild and its output is cached until the next one.

## 2. A provider directory

At install (or first run), write the tile to `${XDG_DATA_HOME:-~/.local/share}/onebar/tiles/<tool>.tile`, then rebuild if onebar is there:

```sh
command -v onebar >/dev/null 2>&1 && onebar rebuild
```

A provider tile beats a registry tile of the same name, and the user's own `~/.config/onebar/tiles/<tool>.tile` beats both, so people can always customise.

## 3. A TPM plugin

If your tool is a tmux plugin, put the tile in `tiles/<tool>.tile` in the plugin. onebar reads `${TMUX_PLUGIN_MANAGER_PATH:-~/.tmux/plugins}/*/tiles/`.

## Clicks

Give the tile a `click` ([tiles.md](tiles.md#clicks)) and it does something when clicked. Do not bind a mouse key from your tool: onebar has one binding for all tiles and leaves tab clicks and the user's own bindings intact.

```ini
click=display-popup -E -w 90% -h 90% lidless
```

Put the whole command in the tile rather than in an option that another file sets. Then it works whichever of the two was installed or loaded first. An older onebar ignores the key and still shows the tile.

## Tab content

If your tool knows something about a window, set window options and onebar styles them (see [options.md](options.md) for the fallbacks):

```sh
tmux set -w -t "$window" @onebar_tab_icon "yellow:$glyph"
tmux set -w -t "$window" @onebar_tab_icon_plain "yellow:!"
tmux set -w -t "$window" @onebar_tab_note "1/2"
```

Only touch these when `@onebar_version` is set (`tmux show -gqv @onebar_version` is non-empty), so nothing changes for people without onebar. onebar strips styles from your text, so send plain text and a colour name (a hue or role, never hex).

## Example: swarmdeck

swarmdeck is the reference integration.

- The registry entry is `registry/swd` (above).
- `swd integration onebar` prints the tile. It has a `state` (`#{@swd_tile_state}`) with one colour per agent state (`color.waiting=yellow`, `color.error=red`, ...), `text=#{E:@swd_tile_text}`, and a guarded `job=swd tick` with `every=10`, so the data refreshes without anything else running.
- With `@onebar_version` set, swarmdeck also sets `@onebar_tab_icon`, `@onebar_tab_icon_plain` and `@onebar_tab_note` on the windows that have agents.
- It runs fine without onebar: without `@onebar_version` it appends its own guarded tick instead.

## Rules for a good tile

- Hide when there is nothing to say: an empty `state` hides the tile, so a tool that is not running costs no space.
- Use role and hue names, never hex, so the tile follows the user's palette.
- Give every state a colour and `plain` a short word, for narrow clients.
- Put any command that polls in `job` with a sensible `every`, never in a bare `#()` that writes options.
- Test with a real client attached: `display-message -p` does not run `#()`.
