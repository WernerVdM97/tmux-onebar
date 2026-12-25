# Tiles

A tile is one segment of the bar: a coloured icon block and a text block. It is one `KEY=value` file named `<name>.tile`. The file is parsed, never sourced, so it cannot run anything by itself. Names match `[a-z0-9-]+`, which is why `_` always separates a name from a key in option names. Lines starting with `#` are comments, unknown keys are ignored (`onebar doctor` notes them), and values are trimmed.

```ini
# ~/.config/onebar/tiles/vpn.tile
tile=1
rank=40
side=right
icon=\xf3\xb0\x96\x82
color=accent
text=#(~/bin/vpnstat)
state=#(~/bin/vpnstat)
```

After adding or editing a file run `onebar rebuild`.

## Where tiles come from

Later wins on a name clash:

1. bundled: `tiles/` in the repo (`session`, `os`, `clock`, `vitals`)
2. registry: `registry/<name>` entries for tools that ship a tile, used when the tool is installed
3. TPM plugins: `${TMUX_PLUGIN_MANAGER_PATH:-~/.tmux/plugins}/*/tiles/*.tile`
4. providers: `${XDG_DATA_HOME:-~/.local/share}/onebar/tiles/*.tile`, where a tool writes its own tile
5. you: `${XDG_CONFIG_HOME:-~/.config}/onebar/tiles/*.tile`

A tile of the same name in a later source replaces the earlier one, even if the later one is invalid (it is then skipped, not the earlier one revived). A registry entry is a small file: `detect=<command>` (the tile is skipped when it fails), `tile=<command printing a tile>` and `homepage=`. The output is cached under `${XDG_CACHE_HOME:-~/.cache}/onebar/registry/` until the next rebuild.

## Keys

| Key | Meaning |
| --- | --- |
| `tile` | contract version, `1`. Required. |
| `rank` | an integer, default `0`. A higher rank sits nearer the bar's outer edge and drops last. On `top`, a higher rank sits further left; on `top-right`, nearer the right edge. |
| `side` | `left`, `right` (default), `top` or `top-right` |
| `icon` | the glyph in the icon block, written as `\xHH` byte escapes (`\xf3\xb0\x96\x82`), because a file with raw glyphs breaks easily. A tmux format is allowed after decoding. |
| `color` | a hue or role name for the icon block, default `accent`. Anything else is a parse error and the tile is skipped. |
| `text` | tmux format for the text block. May hold `#()`, `#{E:@option}`, strftime codes such as `%H:%M` and [styles](#colours-in-the-text). |
| `plain` | the narrow or no-Nerd-Font variant: shown in the icon block in place of the glyph. With no `plain`, the text goes inside the coloured block instead. |
| `bare` | `1` draws `text` as it is, for a tile that makes several blocks of its own: no icon, no padding, no background, and the same text on a narrow client |
| `when` | a tmux condition evaluated live; false hides the tile |
| `requires` | a command that must be on PATH at rebuild; otherwise the tile is skipped with a reason |
| `min_cols` | hide the tile below this client width (see `@onebar_wrap` in [options.md](options.md): `clip` ignores it) |
| `state` | a tmux format giving a state word. Empty hides the tile. |
| `icon.<state>`, `color.<state>`, `text.<state>` | overrides for one state word |
| `job`, `every` | a command run at most once per `every` seconds. `job` needs `every`. |
| `click` | a tmux command run when the tile is clicked, see [Clicks](#clicks) |

## Shape

The icon block is `fg=on_accent` on the tile's colour; the text block is `fg` on `surface_1`; the bar strip is `bg_sunk`. Blocks are square with hard edges, with a space of padding each side, and tiles are one space apart. A tile with an icon and no text is just the coloured block; one with text and no icon is just the text block.

The left group runs from the left edge with the highest rank first. The right group sits at the right edge with the highest rank outermost. The `top` group is its own row above the bar, from the left edge. `top-right` tiles sit on that row at the right edge, low rank first, so a higher rank is nearer the edge. The row exists only while one of them is visible. Below `@onebar_narrow_cols` the `top-right` tiles join the right group instead (stacked in their plain form, shed or clipped like `right` tiles), and `top` tiles are dropped.

## Colours in the text

`text` may hold tmux styles. After `fg=`, `bg=`, `us=` or `fill=` in one, `@` and a hue or role name is that colour from the palette, and `@color` is the tile's own colour in its current state:

```ini
text=#[fg=@color,bold]%H:%M#[nobold]#[fg=@fg_mute] %a %d %b
```

A name that is neither is an error and the tile is skipped, as with `color`. Styles without an `@` are tmux's own, so `fg=red` is the terminal's red.

Put a condition around the style, not in it: `#{?@up,#[fg=@green],#[fg=@red]}`. Inside, as in `#[fg=#{?@up,...}]`, `@name` is a tmux option.

When the text goes inside the coloured block (see `plain`), the palette colours in it become the block's own, so it stays readable. tmux's own colours stay as they are: do not mix the two in one style.

## States

`state` is a format whose result picks the overrides. With `state=#{@mytool_state}` and `color.error=red`, the tile is red while the option holds `error`, base-coloured for any other word, and hidden while it is empty. The word is the whole result, so spaces are fine (`dn kr`), but a word with no override just uses the base keys.

## Jobs

A tile that needs fresh data sets `job` and `every`:

```ini
job=swd tick
every=10
```

onebar writes one guarded `#()` per tile into `status-right`. A `#()` is rerun on every refresh, so an unguarded job that publishes an option would re-trigger itself; the guard keeps a stamp option (`@onebar_job_<name>_at`) and runs the job at most once per `every` seconds, including under `refresh-client -S` storms. A job must not refresh the client or write options other than its own data; its output is discarded. A tile switched off runs no job.

## Clicks

`click` makes a tile clickable. It holds what you would write after `bind-key <key>`, on one line (join commands with ` ; `), and needs no binding of your own:

```ini
click=display-popup -E -w 80% -h 80% htop
```

- It is a tmux command. For a shell command use `run-shell -b '...'`, for several put `;` between them.
- It runs for the client that was clicked, so a popup or a menu opens there and `#{client_width}` is that client's.
- Formats work where the command takes them, as in a key binding. `display-popup -w` and `-h` do not; wrap the command in `run -C "..."`, which expands all of it first.
- Text that others control (a pane title, a branch name) does not belong in a `run -C`, where it would be read as part of the command. In a shell command quote it with `#{q:...}`.
- One command per tile. When it depends on the state, test it in the command: `click=if -F '#{@mytool_up}' 'run-shell -b "mytool stop"' 'run-shell -b "mytool start"'`.
- `@onebar_<name>_click` replaces it, like any key.

The whole tile takes the click, in every layout and in copy mode; the space around it does not. A hidden tile is not on the bar, so it takes none. Tabs, the session block and the rest of the bar keep their own clicks.

A command that tmux cannot parse, or a name longer than 14 characters, costs the tile its click but not its place on the bar; `onebar doctor` says why.

Clicks need tmux 3.4 or newer and `set -g mouse on`. On an older tmux the tile is drawn as usual and the key does nothing. How onebar takes the mouse key, and what to do when you bound it yourself, is in [options.md](options.md#clicks).

## Overriding a tile without editing it

- `@onebar_<name> on|off`: switch a tile live (only `off` hides).
- `@onebar_<name>_<key>`: replace a key at the next rebuild. A dotted key uses `_`: `set -g @onebar_swd_color_waiting yellow`, `set -g @onebar_clock_side top`.

## Things to know when writing tiles

- No top-level comma inside a `#()` in `when` or `state`. tmux splits `#{==:#(cmd a,b),x}` at the comma, so the command is cut in half. Commas inside `#{...}` or `$(...)` are fine; write `#(cmd a b)`.
- In a `job`, write `%%` for a literal `%`: the whole format goes through strftime, so `date +%s` would turn into the epoch and make the command different on every draw. Use `date +%%s`. In `text` and `state`, a single `%H` is strftime on purpose; inside a `#()` there it is still `%%H`.
- `requires` is checked against the tmux server's PATH at rebuild, not your shell's. A tool in `~/bin` that your shell finds may not be there.
- `tmux display-message -p` does not run `#()` jobs. To test a tile, draw it: attach a client, or run the `#()` command by hand. `display -p '#{E:@onebar_right}'` shows everything else, with `#()` left unexpanded.
- A `#()` in `text` must never write options or refresh the client. Anything that does belongs in `job`.
- `color` and every `color.<state>` are checked when the file is read: `onebar doctor` lists a skipped tile and why.

## Bundled tiles

| Tile | Side | Shows |
| --- | --- | --- |
| `session` | left | the session name and how many sessions there are (names starting with `_` are not counted). Red while the prefix is held. |
| `os` | right | the distribution glyph and hostname. Detection is `@onebar_os_id`, published at each rebuild. |
| `clock` | right | the time in the tile's colour (and the date, muted, from 130 columns), a sun glyph by day and a moon by night. The colon flashes when `status-interval` is `1`. |
| `vitals` | top | one block each for cpu, memory, disk, throughput, latency, uptime and failed units, see [Vitals](#vitals). Off by default: `set -g @onebar_vitals on`. |

Switch any of them off with `@onebar_<name> off`, or replace one by writing a tile of the same name.

### Vitals

The colour of an icon block is how the reading is doing: teal, green, yellow, orange, rose, red. From orange up the value is coloured too. Blue is a reading without a good or bad end, grey one that has not arrived yet.

- cpu: the last 8 readings as a sparkline, then the percentage and the load average. tmux takes a reading each time it redraws the bar, so every `status-interval` seconds (15 by default) and at most every 2: `set -g status-interval 2` makes the row live.
- memory and disk: a meter, the percentage and the amount used
- throughput down and up, per second
- latency to `ONEBAR_VITALS_PING_HOST`
- uptime, yellow for the first hour after a boot
- failed systemd units, a red block that is only there when there are some

The strip sheds as the client narrows: load and amounts go below 140 columns, the meters below 120, throughput and uptime below 105. Most readings come from `/proc`, so macOS has only disk, latency and uptime. The icons are Nerd Font glyphs in every mode, `@onebar_icons plain` included, and the memory one needs Nerd Fonts 3.3 or newer.
