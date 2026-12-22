<div align="center">

<h1>💍<br>tmux-onebar</h1>

*One bar to rule them all, one bar to find them,<br>
one bar to bring them all and in tmux bind them.*

A tmux status bar that hosts your other tools instead of competing with them.

<img alt="tmux 3.2 or later" src="https://img.shields.io/badge/tmux-3.2%2B-a6e3a1?style=flat-square&labelColor=1e1e2e">
<img alt="bash 3.2 or later" src="https://img.shields.io/badge/bash-3.2%2B-89b4fa?style=flat-square&labelColor=1e1e2e">
<img alt="Runs on macOS and Linux" src="https://img.shields.io/badge/runs%20on-macOS%20%C2%B7%20Linux-cba6f7?style=flat-square&labelColor=1e1e2e">
<a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-fab387?style=flat-square&labelColor=1e1e2e"></a>

[Install](#install) · [Your first tile](#your-first-tile) · [Works with](#works-with) · [Docs](#docs)

<img src="docs/assets/hero.png" alt="tmux with onebar: server vitals and the clock on the top row; session, tabs with agent states, the swarmdeck tile and the host below" width="100%">

<sub>Vitals on top. Below: the session, your tabs, and a tile that swarmdeck brought along.</sub>

</div>

## Why

<table>
<tr>
<td width="33%" valign="top">

### 🧩 One small file per tile

A few `KEY=value` lines. No plugin to write.

</td>
<td width="33%" valign="top">

### 🔍 It finds your tools

Install swarmdeck and its tile turns up at the next rebuild.

</td>
<td width="33%" valign="top">

### 📱 Fits your phone

Narrow clients get a second row and plain labels.

</td>
</tr>
<tr>
<td valign="top">

### 🎛️ Live switches

`tmux set -g @onebar_clock off` and it is gone. No reload.

</td>
<td valign="top">

### 🚦 Shows the mode

Prefix, prompts, confirms and copy mode each look different.

</td>
<td valign="top">

### 🎨 Your colours

Tiles name a colour, your palette decides what it is.

</td>
</tr>
</table>

<p align="center">
<img src="docs/assets/modes.png" alt="The bar at rest, with the prefix held, at the command prompt, at a confirm prompt and in copy mode" width="100%">
<br>
<sub>The prompt blocks need tmux 3.7. Older versions get a plainer prompt.</sub>
</p>

## Install

With [TPM](https://github.com/tmux-plugins/tpm), add this to `tmux.conf` and press <kbd>prefix</kbd> <kbd>I</kbd>:

```tmux
set -g @plugin 'WernerVdM97/tmux-onebar'
```

Without it:

```sh
curl -fsSL https://raw.githubusercontent.com/WernerVdM97/tmux-onebar/main/install.sh | bash
```

That prints the one line to add to `tmux.conf`. `onebar doctor` checks the result. More: [docs/install.md](docs/install.md).

## Your first tile

```ini
# ~/.config/onebar/tiles/vpn.tile
tile=1
rank=60
side=right
icon=\xf3\xb0\x96\x82
color=teal
text=#(~/bin/vpnstat)
requires=vpnstat
```

Run `onebar rebuild` and there it is:

<p align="center">
<img src="docs/assets/tile.png" alt="The bar with the new vpn tile, reading amsterdam" width="80%">
</p>

Session, host, clock and server vitals are built in. Vitals is off until you run `tmux set -g @onebar_vitals on`, and reads most of its numbers from Linux.

Made a tool? It can bring its own tile: [docs/integrations.md](docs/integrations.md).

## On a small screen

<table>
<tr>
<td width="46%"><img src="docs/assets/phone.png" alt="onebar on a 52-column client: tabs on one row, tiles on the next"></td>
<td width="54%" valign="top">

Every client gets its own layout, so a phone and a desktop can share a session.

`@onebar_wrap` picks what happens under 80 columns:

- `stack` moves the tiles to a second row
- `shed` hides the ones that do not fit
- `clip` lets tmux cut them off

No Nerd Font? `@onebar_icons plain` swaps the glyphs for words.

</td>
</tr>
</table>

## Works with

| | |
| --- | --- |
| 👾 [swarmdeck](https://github.com/WernerVdM97/swarmdeck) | the dashboard for your agents; its tile and tab icons appear on their own |
| 🧢 [nocap](https://github.com/WernerVdM97/nocap) | the Claude Code statusline, in the same colours |
| 🎨 [hue-maxxing](https://github.com/WernerVdM97/hue-maxxing) | one theme for all of it; `huemax set nord` and the bar follows |

## Docs

| | |
| --- | --- |
| [Install](docs/install.md) | TPM, installer, dev channel, load order, uninstall |
| [Tiles](docs/tiles.md) | every key, states, jobs |
| [Options](docs/options.md) | layout, tabs, prompts, colours, commands |
| [Integrations](docs/integrations.md) | ship a tile with your tool |

## Licence

[MIT](LICENSE)
