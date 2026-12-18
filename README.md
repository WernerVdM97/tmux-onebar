# tmux-onebar

> One bar to rule them all, one bar to find them,
> one bar to bring them all and in tmux bind them.

A tmux status bar that hosts other tools instead of competing with them. Install a tool that ships a tile and it shows up. Write your own in a few lines.

## Features

- Tiles: one small `KEY=value` file per segment. Bundled, yours, or shipped by other tools.
- Finds installed integrations by itself ([swarmdeck](https://github.com/WernerVdM97/swarmdeck) today).
- Responsive: stacks or sheds tiles on narrow clients, down to a phone over SSH.
- Live toggles, no reload: `tmux set -g @onebar_vitals on`.
- Square, pixel-flavoured look; colours from your palette, or from [hue-maxxing](https://github.com/WernerVdM97/hue-maxxing) when it is installed.
- Bundled tiles: session, os, clock, server vitals.

## Install

With [TPM](https://github.com/tmux-plugins/tpm):

```tmux
set -g @plugin 'WernerVdM97/tmux-onebar'
```

Without:

```sh
curl -fsSL https://raw.githubusercontent.com/WernerVdM97/tmux-onebar/main/install.sh | bash
```

Details: [docs/install.md](docs/install.md).

## Your first tile

```ini
# ~/.config/onebar/tiles/vpn.tile
tile=1
rank=40
side=right
icon=\xf3\xb0\x96\x82
color=accent
text=#(~/bin/vpnstat)
requires=vpnstat
```

Then `onebar rebuild`. Every key: [docs/tiles.md](docs/tiles.md).

## Options

Wrapping, widths, toggles and overrides: [docs/options.md](docs/options.md).

## Ship a tile with your tool

[docs/integrations.md](docs/integrations.md)

## License

[MIT](LICENSE)
