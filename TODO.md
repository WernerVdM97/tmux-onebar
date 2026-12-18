# TODO

Strike through or tick items rather than renumbering.

## Bugs

- [ ] A finished agent's tab renders reversed (icons and padding wrong). Seen 17 Dec 2026, only after an agent finishes in a window you are not looking at; new and idle agents are fine
  - cause (confirmed on the live server): swarmdeck rings the bell when an agent finishes (`alert.py`, `alert_bell`), so the window gets `window_bell_flag=1`. The bar format applies `#{E:window-status-bell-style}` to that tab, and onebar never sets it, so tmux's default `reverse` flips every colour in the tab. The activity style defaults to `reverse` too. The tab's own format is fine: `#{T:window-status-format}` expands to plain `fg` styles
  - fix: set `window-status-bell-style` and `window-status-activity-style` in `lib/rebuild.sh` (next to `window-status-format`, `:140`) to something onebar owns, never `reverse`. Decide the look: `default` (no change), or a subtle marker such as the tab number box in `accent`/`yellow`. Add an option (`@onebar_bell_style`?) only if a user would want it off
  - test: `tests/test_tabs.py`, set `window_bell_flag` on a window and assert the expanded status line has no `reverse`; also check the copy-mode muted bar
  - check `window-status-last-style` too, same default risk
- [ ] Verify the tab note keeps its `%` (`30%`, not `30`). tmux runs tab text through `strftime` on each expansion and eats `%`. swarmdeck's old native tab had this bug (`render_tmux.py:126`); `@onebar_tab_note` goes through `_tb_clean` in `lib/tabs.sh` and may need the same extra `%`. Probe on a throwaway server with a real client, and test the muted copy-mode tab too

## srv mode

- [ ] Move the clock left and keep the right-hand side of the bar intact. Agents stay on the second row
- [ ] Add temperature (with fan PWM speed if it can be read) and uptime to the vitals strip (`bin/vitals`, `tiles/vitals.tile`)
- [ ] The av and ts tiles use onebar's hues, not p10k's (`docs/tiles.md`): match them if the difference bothers

## Tabs

- [ ] Stop the tab name changing with the focused pane. The dotfiles set `@onebar_tab_name` from `@cc_title` or `#W` in their `.tmux.conf`; decide whether the fix is onebar's (a title that is pinned until the window is renamed) or the dotfiles'

## swarmdeck integration

- [ ] Click the swd tile to open the dashboard. The tile needs a `#[range=user|swd]` in onebar's tile render (`lib/tile.sh`); its clicks arrive as `MouseDown1Status`, and the dotfiles' `switch-client -t =` breaks inside an `if` (the `MouseDown1Status` binding in their `.tmux.conf`). Probe on a throwaway server whether tab clicks survive an explicit target in the else branch; otherwise double-click or right-click on the tile; otherwise bind all of status-right
- [ ] Check the swd tile and tab icons on a narrow client (62 columns over a phone SSH client): plain tier, the tab icon plain fallback and `prefix a` popup with taps (swarmdeck's probes 5 and 6)
- [ ] swarmdeck's NF1: swd's Nerd glyph (U+F0BC9) is also nocap's model glyph, so the optional swd segment looks like a second model pill. Needs a glyph choice from you; touches the swd tile icon

## Release and channels

- [ ] Fast-forward `main` from `dev` and publish `v0.1.1` with a GitHub release (the installers read `releases/latest`, then the first tag). Your push and your call

## Palette and theme (phase 5)

- [ ] Palette input adapters. Decision 9: `sky` is Catppuccin's sapphire, so a palette with any Catppuccin-only key is read as Catppuccin and its `sky` maps to `cyan`. This is temporary until the adapters exist (`lib/palette.sh`)
- [ ] Recolour from the 16 hues plus roles throughout (review F4)

## Left behind on purpose

Not onebar's, so they are tracked with the dotfiles: dev mode colour (it feeds p10k, nocap and the bar, so it is a dotfiles change across three places), nocap items (including pointing nocap at the shared palette), the `*_REF` switches, pi status bar, p10k session counter, tmux thumbs, `/preview` images, and the swarmdeck state bugs (stray subagents, headless and background sessions, compaction, `idle` with live children, progress not clearing when done).
