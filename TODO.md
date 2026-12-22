# TODO

Strike through or tick items rather than renumbering.

## Bugs

- [x] A finished agent's tab has no padding to the left of its icons: the ghost, the tick and the name sit flush against the left edge of their blocks. Seen 17 Dec 2026, fixed 22 Dec 2026. The reversed look itself is wanted and stays
  - cause: swarmdeck rings the bell (`alert.py`, `alert_bell`) and tmux reverses a belled tab, so each text colour becomes a block. onebar wrote the space between two icons before the colour change, so it landed in the block on the left
  - fix: with the bell flag set, every block (icons, name, note) carries its own space on both sides (`TB_PAD` and `TB_GAP` in `lib/tabs.sh`). The tab grows by a cell for each icon and for the note; a tab without a bell is unchanged, cell for cell
  - `lib/rebuild.sh` sets `window-status-bell-style reverse` itself, and `window-status-activity-style default`, so activity alone is not marked. `window-status-last-style` is `default` in tmux and is left alone
  - tests: `AlertTest` in `tests/test_tabs.py`
- [x] The tab note keeps its `%` (`30%`, not `30`). Checked 22 Dec 2026, no fix needed: a real client on a throwaway server (tmux 3.7b) drew `30%`, and even `%H 7%d`, unchanged in normal, current and muted copy-mode tabs. tmux runs `strftime` on format text, not on a value read with a plain `#{@option}`, so a note needs one plain `%`. Guarded by `PercentTest` in `tests/test_tabs.py`
- [x] Copy mode moves everything on the bar to the left. Reported and fixed 22 Dec 2026, reproduced with a real client
  - cause: the muted text collapsed runs of spaces (`mu_wrap` in `lib/mute.sh`), so all padding went; and tmux's default `automatic-rename-format` renames a window to `[tmux]` in any mode, so an auto-named tab changed width
  - fix: muting only strips styles, and onebar drops the `[tmux]` part from `automatic-rename-format` while it is still tmux's default (a value the user set is kept)
  - tests: `ColumnsTest` and `RenameTest` in `tests/test_copymode.py`, on the drawn cells before, during and after
- [x] Copy mode sometimes does not switch off. Reported and fixed 22 Dec 2026, reproduced with a real client
  - cause: nothing went stale. Muting followed each tab's own window, so a window left in copy mode kept a muted tab after switching away (`on_accent` text on the dark strip, so invisible with the dotfiles' colours), and other tabs did not mute at all. `choose-tree` and the clock also counted as copy mode
  - fix: the whole bar follows the current window's active pane, and only copy and view mode count (`MU_COND` in `lib/mute.sh`). Escape, `q`, a yank and the mouse wheel already ended it correctly, so there is no polling and no new binding
  - copy mode opened over view mode (command output) needs Escape twice, because the pane is still in view mode after the first
  - tests: `LeavingTest` and `ScopeTest` in `tests/test_copymode.py`
- [x] The bar looks broken while tmux's command prompt is open. Reported and fixed 22 Dec 2026, reproduced with a real client
  - cause: the dotfiles' `message-style` has `align=centre` and no `fill`. Since tmux 3.7 that centres the `:`, starts the typed text at the left and leaves the tabs showing around both
  - fix: a prompt row of onebar's own (`lib/prompt.sh`): a `purple` block with an icon and `cmd` or the prompt's label, `warn` for a confirmation, `info` for a message, then the input on `surface_1` over the whole row. `@onebar_prompt_bar off` turns it off
  - tmux 3.2 to 3.6 have no `message-format`, so there it is a plain filled row
  - a `message-style` the user set is kept, so the dotfiles need `set -gu message-style` and `set -gu message-command-style` in place of their two `set -gF` lines before it shows
  - tests: `tests/test_prompt.py`

## srv mode

- [ ] Move the clock left and keep the right-hand side of the bar intact. Agents stay on the second row
- [ ] Add temperature (with fan PWM speed if it can be read) and uptime to the vitals strip (`bin/vitals`, `tiles/vitals.tile`)
- [ ] The av and ts tiles use onebar's hues, not p10k's (`docs/tiles.md`): match them if the difference bothers

## Tabs

- [x] Stop the tab name changing with the focused pane. The dotfiles set `@onebar_tab_name` from `@cc_title` or `#W` in their `.tmux.conf`; decide whether the fix is onebar's (a title that is pinned until the window is renamed) or the dotfiles'. Done 22 Dec 2026: an automatic name follows the window's first pane (`mu_rename` in `lib/mute.sh`), and the dotfiles find the Claude title in any pane of the window

## swarmdeck integration

- [ ] Click the swd tile to open the dashboard. The tile needs a `#[range=user|swd]` in onebar's tile render (`lib/tile.sh`); its clicks arrive as `MouseDown1Status`, and the dotfiles' `switch-client -t =` breaks inside an `if` (the `MouseDown1Status` binding in their `.tmux.conf`). Probe on a throwaway server whether tab clicks survive an explicit target in the else branch; otherwise double-click or right-click on the tile; otherwise bind all of status-right
- [ ] Check the swd tile and tab icons on a narrow client (62 columns over a phone SSH client): plain tier, the tab icon plain fallback and `prefix a` popup with taps (swarmdeck's probes 5 and 6)
- [x] swarmdeck's NF1: swd's Nerd glyph (U+F0BC9) is also nocap's model glyph, so the optional swd segment looks like a second model pill. Decided by the user on 22 Dec 2026: keep both glyphs, nothing to change

## Release and channels

- [ ] Fast-forward `main` from `dev` and publish `v0.1.1` with a GitHub release (the installers read `releases/latest`, then the first tag). Your push and your call

## Palette and theme (phase 5)

- [ ] Palette input adapters. Decision 9: `sky` is Catppuccin's sapphire, so a palette with any Catppuccin-only key is read as Catppuccin and its `sky` maps to `cyan`. This is temporary until the adapters exist (`lib/palette.sh`)
- [ ] Recolour from the 16 hues plus roles throughout (review F4)

## Left behind on purpose

Not onebar's, so they are tracked with the dotfiles: dev mode colour (it feeds p10k, nocap and the bar, so it is a dotfiles change across three places), nocap items (including pointing nocap at the shared palette), the `*_REF` switches, pi status bar, p10k session counter, tmux thumbs, `/preview` images, and the swarmdeck state bugs (stray subagents, headless and background sessions, compaction, `idle` with live children, progress not clearing when done).
