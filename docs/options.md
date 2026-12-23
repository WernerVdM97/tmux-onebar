# Options

All options are tmux user options (`set -g @onebar_...`). Anything under `@onebar__` (two underscores) is internal. Live options take effect at the next draw; the others at the next `onebar rebuild`.

## Layout

| Option | Default | Meaning |
| --- | --- | --- |
| `@onebar_wrap` | `stack` | what happens below `@onebar_narrow_cols`, see below. Live. |
| `@onebar_narrow_cols` | `80` | the narrow threshold in columns. Live. |
| `@onebar_icons` | `nerd` | `plain` shows every tile's `plain` word instead of its glyph (at rebuild), and tabs use `@onebar_tab_icon_plain` (live). |
| `@onebar_copy_mute` | `on` | `off` keeps the bar's colours in copy mode. Live. |
| `@onebar_prompt_bar` | `on` | `off` gives tmux's own command prompt and messages back, see [Prompts and messages](#prompts-and-messages). At rebuild. |
| `@onebar_strip_bg` | `bg_sunk` | the colour of the strip: the status background, the top row and the active tab body. A role, a hue or `#rrggbb`. At rebuild. |
| `@onebar_text_bg` | `surface_1` | the colour behind every text block, tab bodies included. A role, a hue or `#rrggbb`. At rebuild. |
| `@onebar_tab_bg` | `@onebar_text_bg` | the inactive tab body, when it should differ from the text blocks. At rebuild. |

`@onebar_wrap` holds one mode:

- `stack`: below `@onebar_narrow_cols` the right group moves to a second row (right aligned, in each tile's plain form), and tiles still hide below their own `min_cols`.
- `shed`: never a second row for wrapping. Tiles hide below their `min_cols`.
- `clip`: never a second row, and `min_cols` is ignored, so tmux truncates.

Any other value is read as `stack`. A visible `side=top` or `side=top-right` tile gets the extra row on a wide client, in every mode. Below `@onebar_narrow_cols` the `top-right` tiles join the right group (stacked in their plain form, or in `status-right` under `shed` and `clip`) and `top` tiles are not shown.

The number of status rows is a session option (`status`) while the width belongs to each client. onebar sets `status` to 2 for a session when a `top` or `top-right` tile is visible (not switched off, and its `when` true; a `when` that runs a job counts as true), or under `stack` when the session's narrowest attached client is below the threshold, and to `on` otherwise. A session whose bar is off stays off, and so does a session whose name starts with `_` (a popup such as `_peek`), which is not counted by the session tile either. The `client-resized`, `client-attached`, `client-detached` and `client-session-changed` hooks (slot `[10]`) only re-pick the row count; they re-read tiles only when you have bound the mouse key since, see [Clicks](#clicks). `onebar rows` does the same by hand, and is what to run after switching a top tile on or off. The row itself is drawn only while a top tile shows, so with the count stale the bar is still on the first row, never missing.

Each client lays its own formats out, so a phone and a desktop attached to one session each get the layout that fits them.

## Copy mode

While the current window's active pane is in copy or view mode, the whole bar turns to an accent background with `on_accent` text and no tile colours. Only the colours change: every tile and tab stays in its columns. It is generated from the live formats, so a tile needs no plain-text twin, and nothing is swapped when you enter or leave. The current tab stays bold. A window left in copy mode does not mute the bar while you are in another one, and a picker (`choose-tree`) or the clock never does.

tmux names an automatic window after the pane you focus, and `[tmux]` in any mode, so its tab would keep changing. onebar sets `automatic-rename-format` to follow the window's first pane instead, only while the option is still tmux's default; a value you set yourself is kept. `rename-window` still pins a name for good.

## Prompts and messages

While tmux asks for something, its row becomes a block that names the mode, then the input on `surface_1` over the whole width. With two status rows the other one stays as it is (`message-line` picks the row and is left alone).

| Block | Colour | When |
| --- | --- | --- |
| `cmd` | `purple` | the command prompt (`prefix :`) |
| the prompt's own label | `purple` | every other prompt: `rename-window`, `search down`, `command-prompt -p "Join into window:"` |
| `confirm` | `warn` | a yes or no question: `confirm-before`, and killing something from a picker |
| an icon, `msg` in plain | `info` | `display-message` |

Plain mode (`@onebar_icons plain`, or a client under `@onebar_tab_narrow_cols`) drops the icons and keeps the words. With `status-keys vi`, Escape hollows the block out and dims the input while keys are commands rather than text.

The block needs tmux 3.7, the first with `message-format`. Older versions draw a prompt in one style, so there the row is `surface_1` with `purple` text and tmux's own label. tmux 3.8 draws copy-mode searches and picker prompts inside the pane; they look the same there.

onebar sets `message-style`, `message-command-style` and `message-format` only while all three are tmux's defaults or its own. Set one yourself and all three are yours. To hand them back, remove your line, and since a running server keeps the old value, also run `set -gu message-style` (or put that in your `.tmux.conf`), then rebuild. A `message-style` with `align=centre` and no `fill`, as the Catppuccin plugin sets it, breaks the prompt on tmux 3.7: the label is centred, the typed text starts at the left, and the tabs show around both.

## Tiles

| Option | Meaning |
| --- | --- |
| `@onebar_<name> on\|off` | switch a tile. Live; only `off` hides it. A tile that is off runs no job. |
| `@onebar_<name>_<key>` | override a tile key, at rebuild. A dotted key uses `_`: `@onebar_swd_color_waiting`. |
| `@onebar_vitals` | the bundled `vitals` tile ships `off`; `on` shows it (and adds the top row). |
| `@onebar_clock_side` | the override pattern in use: `top-right` moves the bundled clock to the right of the top row. |

Every tile key is in [tiles.md](tiles.md).

## Clicks

| Option | Default | Meaning |
| --- | --- | --- |
| `@onebar_click` | `on` | `off` makes no tile clickable and gives the mouse key back. At rebuild. |

A tile with a [`click` key](tiles.md#clicks) runs a command when it is clicked. tmux only sees clicks with `set -g mouse on`, which is off by default. onebar does not turn it on, because it also changes how you scroll and select text; when it is off, `onebar doctor` prints a line to paste that turns it on now and adds it to the config file tmux loaded. It also needs tmux 3.4, the first with mouse ranges that carry a name.

tmux sends a click on such a tile and a click on a tab to the same key, `MouseDown1Status`. onebar binds it once a tile has a `click`, and only while it still holds tmux's default, which stays in place for everything that is not a clickable tile. When the last such tile goes, the default comes back. The wheel and the right button on the status line get the same care: tmux's defaults for them (previous and next window, the window menu) keep working on the tabs and do nothing on a clickable tile, as on any other tile. A binding of your own on one of those keys is not touched and does see a clickable tile; a `...StatusRight` or `...StatusLeft` one does not, because tmux counts the tile as a place of its own.

If you bound (or unbound) `MouseDown1Status` yourself, onebar leaves it alone and no tile is clickable. `onebar doctor` prints the line that has both, with your command in the last braces:

```tmux
bind -T root MouseDown1Status if -F '#{E:@onebar_clicked}' { run -C '#{E:@onebar_clicked}' } { your-command }
```

`@onebar_clicked` is a format: the command of the clicked tile, or empty. It makes no difference where in `tmux.conf` the line is; after typing it on a running server, run `onebar rebuild`.

## Tabs

| Window option | Meaning |
| --- | --- |
| `@onebar_tab_icon` | space-separated `colour:glyphs` tokens before the title. Colour is a hue or role name. A token without `colour:` uses the tab's normal colour. |
| `@onebar_tab_icon_plain` | the same for plain mode and narrow clients |
| `@onebar_tab_text` | replacement title |
| `@onebar_tab_note` | dim text after the title |

`@onebar_tab_name` is a global option, a tmux format expanded per window with the default `#W`. It is the title of a window that has no `@onebar_tab_text`, and it may use conditionals, `#{E:@other}` and the pane title, for example `set -g @onebar_tab_name "#{?#{m/r:^[0-9.]+$,#{pane_current_command}},#{pane_title},#W}"`. Its result is cleaned like provider text (`#[...]` stripped, a stray `#[` escaped), and an empty result shows the window name.

Each option falls back on its own. None set gives the index block and the window name (`#I #W`). Only `@onebar_tab_text` set gives the index and that text (a window without one shows `@onebar_tab_name`). Only an icon set gives the index, the icon and the window name. Provider text is cleaned: `#[...]` is stripped and a stray `#[` is escaped, so a tool can never restyle the bar.

| Option | Default | Meaning |
| --- | --- | --- |
| `@onebar_tab_narrow_cols` | `63` | below this client width tabs use `@onebar_tab_icon_plain` (none when unset, never a Nerd Font glyph) |

The tab shape: an index block (`on_accent` on the tab's colour), then the icon, title and note. The current tab is `accent` and bold; the others are `fg_mute`. A window that rang the bell is drawn reversed until you visit it: each colour becomes a block with one space on both sides, so the tab grows by a cell for each icon and for the note. Activity alone is not marked. Clicking the session block opens the session picker (`MouseDown1StatusLeft` is bound to `choose-tree -Zs`, whatever `@onebar_click` says). Clicks on tabs stay tmux's own.

## Colour and the palette

Tiles and tabs name colours, never hex: 16 hues (`red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta pink rose`) and 17 roles (`bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute fg_faint on_accent accent ok warn error info muted`). With no configuration they come from the current [huemax](https://github.com/WernerVdM97/hue-maxxing) theme, `${XDG_STATE_HOME:-~/.local/state}/huemax/current/palette.env`, and without huemax from a built-in Catppuccin Mocha table.

| Option | Meaning |
| --- | --- |
| `@onebar_palette` | path of a palette file (`~` is expanded). The environment variable `ONEBAR_PALETTE` wins over it; both win over huemax. |

The bar takes its colours at rebuild. `huemax set` runs `onebar rebuild` itself, so it needs no hook; delete the `50-onebar` hook if you added one. After editing a palette file by hand, run `onebar rebuild`.

A palette file has one `name=#rrggbb` per line (`name = "#rrggbb"` also works, as in Omarchy's `colors.toml`), `#` comments, and an optional `mode=dark|light`. Keys can be our hue and role names or Catppuccin names. Unknown keys are ignored (`onebar doctor` lists them); a file that cannot be read falls back to the built-in table, and doctor says so. A missing hue or role keeps its built-in value.

Hue to Catppuccin: `red` red, `coral` flamingo, `orange` peach, `yellow` yellow, `green` green, `teal` teal, `cyan` sky, `sky` sapphire, `blue` blue, `indigo` lavender, `purple` mauve, `pink` pink, `rose` maroon. `amber`, `lime` and `magenta` have no Catppuccin colour and use fixed values (`#facb97`, `#d8e29d`, `#e4b3ee`). Roles: `bg_sunk` is `bar` when set, else mantle; `bg` base; `surface_1`..`surface_3` surface0..surface2; `border` overlay0; `fg` text; `fg_dim` subtext0; `fg_mute` and `muted` overlay1; `fg_faint` overlay0; `on_accent` crust; `accent` peach; `ok` green; `warn` yellow; `error` red; `info` sapphire.

### The `sky` clash

Catppuccin has a colour called `sky`, but our `sky` hue is Catppuccin's sapphire (our `cyan` is Catppuccin's sky). A palette file saying `sky=#...` is ambiguous, so onebar decides by the rest of the file. If the file contains any key only Catppuccin uses (`rosewater flamingo mauve maroon peach sapphire lavender text subtext0 subtext1 overlay0 overlay1 overlay2 surface0 surface1 surface2 base mantle crust bar`), its `sky` is read as Catppuccin's sky and feeds `cyan`. Otherwise `sky` is our hue and feeds `sky`. A Catppuccin file therefore keeps its own meaning, and a file that only uses our names (or any other theme's) is never misread.

## Tmux options onebar owns

`status-left`, `status-right`, `status-style`, `status-format[0]`, `status-format[1]`, `window-status-format`, `window-status-current-format`, `window-status-bell-style`, `window-status-activity-style` and each session's `status`. `status-left-length` and `status-right-length` are raised to 100 and 200 only while they are still tmux's defaults (10 and 40), `automatic-rename-format` is changed only from its default (see [Copy mode](#copy-mode)), and so are `message-style`, `message-command-style` and `message-format` (see [Prompts and messages](#prompts-and-messages)). `window-status-separator` is left alone, and `MouseDown1Status` changes only as [Clicks](#clicks) says. A `#(...)` that onebar did not write is kept in `status-right`.

## Environment

| Variable | Meaning |
| --- | --- |
| `ONEBAR_PALETTE` | palette file, wins over `@onebar_palette` |
| `ONEBAR_VITALS_PING_HOST` | host the `vitals` latency probe pings (default `1.1.1.1`) |
| `ONEBAR_BUNDLED_TILES`, `ONEBAR_REGISTRY_DIR` | point the bundled tiles and the registry elsewhere; for tests |

## Commands

| Command | Does |
| --- | --- |
| `onebar rebuild` | read every tile and rewrite the bar. Run after adding or editing a tile. |
| `onebar rows` | re-pick the status row count from the attached clients; rebuilds when you have bound `MouseDown1Status` since the last rebuild |
| `onebar list` | tiles found, where from (`bundled`, `registry`, `plugin`, `provider`, `user`) and whether they are on, off or skipped |
| `onebar doctor` | skipped tiles and why, the tmux version, the palette, clickable tiles and what keeps them from working, foreign jobs. Exits 1 when a tile is skipped, tmux is too old, the palette cannot be read, or a colour option is not a role, a hue or `#rrggbb`. On a terminal each label is coloured from the `ok`, `warn`, `error` and `muted` roles: green when fine, yellow for notes such as unknown keys, red for whatever makes it exit 1, muted for registry tools that are not installed. Piped or with `NO_COLOR` set it prints plain text. |
| `onebar --version` | print the version |
