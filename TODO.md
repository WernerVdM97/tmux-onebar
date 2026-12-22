# TODO

Strike through or tick items rather than renumbering.

## Bugs

None open.

## srv mode

- [ ] Move the clock left and keep the right-hand side of the bar intact. Agents stay on the second row
- [ ] Add temperature (with fan PWM speed if it can be read) and uptime to the vitals strip (`bin/vitals`, `tiles/vitals.tile`)
- [ ] The av and ts tiles use onebar's hues, not p10k's (`docs/tiles.md`): match them if the difference bothers

## swarmdeck integration

- [ ] Click the swd tile to open the dashboard. The tile needs a `#[range=user|swd]` in onebar's tile render (`lib/tile.sh`); its clicks arrive as `MouseDown1Status`, and the dotfiles' `switch-client -t =` breaks inside an `if` (the `MouseDown1Status` binding in their `.tmux.conf`). Probe on a throwaway server whether tab clicks survive an explicit target in the else branch; otherwise double-click or right-click on the tile; otherwise bind all of status-right
- [ ] Check the swd tile and tab icons on a narrow client (62 columns over a phone SSH client): plain tier, the tab icon plain fallback and `prefix a` popup with taps (swarmdeck's probes 5 and 6)

## Release and channels

- [ ] Fast-forward `main` from `dev` and publish `v0.1.1` with a GitHub release (the installers read `releases/latest`, then the first tag). Your push and your call

## Palette and theme (phase 5)

- [ ] Palette input adapters. Decision 9: `sky` is Catppuccin's sapphire, so a palette with any Catppuccin-only key is read as Catppuccin and its `sky` maps to `cyan`. This is temporary until the adapters exist (`lib/palette.sh`)
- [ ] Recolour from the 16 hues plus roles throughout (review F4)

## Left behind on purpose

Not onebar's, so they are tracked with the dotfiles: dev mode colour (it feeds p10k, nocap and the bar, so it is a dotfiles change across three places), nocap items (including pointing nocap at the shared palette), the `*_REF` switches, pi status bar, p10k session counter, tmux thumbs, `/preview` images, and the swarmdeck state bugs (stray subagents, headless and background sessions, compaction, `idle` with live children, progress not clearing when done).
