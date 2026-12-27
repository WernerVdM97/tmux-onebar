# Install

tmux-onebar needs tmux 3.2 or newer and bash. It is tested on tmux 3.2a (Ubuntu 22.04), 3.3a (Debian 12) and current releases, on macOS (bash 3.2) and Linux (bash 5). Below 3.2 `onebar.tmux` prints one line and changes nothing.

## With TPM

```tmux
set -g @plugin 'WernerVdM97/tmux-onebar'
```

Then press `prefix` + `I`. TPM runs `onebar.tmux`, which builds the bar. Run `bin/onebar` from the plugin folder (`~/.tmux/plugins/tmux-onebar/bin/onebar`) for the commands, or link it onto your `PATH` yourself.

## With the installer

```sh
curl -fsSL https://raw.githubusercontent.com/WernerVdM97/tmux-onebar/main/install.sh | bash
```

Or download it, read it, run it. It needs no sudo and writes only under `~/.local`:

| Path | What |
| --- | --- |
| `~/.local/share/tmux-onebar/<version>/` | the release |
| `~/.local/share/tmux-onebar/current` | link to the installed version |
| `~/.local/bin/onebar` | link to `current/bin/onebar` |

(`$XDG_DATA_HOME` replaces `~/.local/share` when it is set.) The installer prints every path it writes, then the line to add to `tmux.conf`:

```tmux
run-shell ~/.local/share/tmux-onebar/current/onebar.tmux
```

Options:

- `--ref REF` installs a branch or tag. The default is the latest release tag.
- `--uninstall` removes what the installer wrote.
- `--help` prints the usage.

Running it again is safe. An upgrade replaces the old version and moves `current`; older versions are removed. It refuses to overwrite an `onebar` in `~/.local/bin` that is not its own link. If `~/.local/bin` is not on your `PATH` it says so.

## Stable and dev

`main` is stable, and the installer's default is the latest release made from it. `dev` is the cutting edge and may break. To follow it, use `set -g @plugin 'WernerVdM97/tmux-onebar#dev'` with TPM, or:

```sh
curl -fsSL https://raw.githubusercontent.com/WernerVdM97/tmux-onebar/dev/install.sh | bash -s -- --ref dev
```

Run that again to pick up new commits; run the plain installer to go back to stable.

## Uninstall

```sh
install.sh --uninstall
```

removes the version folder, `current` and the `onebar` link (and `~/.local/bin` if the installer created it and it is empty). Remove the `run-shell` or `@plugin` line yourself. Your tiles (`~/.config/onebar`, `~/.local/share/onebar/tiles`) and the registry cache (`~/.cache/onebar`) stay.

## Load order

onebar owns `status-left`, `status-right`, `status-format[0..1]` and the window formats. Load it after plugins that write those, and before tmux-continuum: onebar keeps any `#(...)` it finds in the current `status-right` (continuum's save job) and re-appends it, but only the ones that exist when it rebuilds.

## The mouse

Tiles can be clicked, and so can tabs, once tmux has the mouse on. It is off by default before tmux 3.8 and onebar leaves that to you, because it also changes scrolling and text selection:

```tmux
set -g mouse on
```

When a tile can be clicked and the mouse is off, `onebar doctor` prints one line to paste into your shell. It adds the option to the config file tmux loaded and turns it on at once:

```sh
echo 'set -g mouse on' >> ~/.tmux.conf && tmux set -g mouse on
```

If your config already sets the option to `off`, doctor names that line instead, so you can change it. onebar never edits the file itself.

## Check it

```sh
onebar doctor
```

prints the tmux version against the minimum, the palette source, the tiles loaded and skipped (with the reason), whether tiles can be clicked and any foreign jobs kept.

## Run the tests

`python3 -m unittest discover -s tests -t .` runs the suite, as CI does. `python3 tests/run.py` runs the same tests in a fraction of the time: one process per test file, several at once. Add names to run only the files, classes or tests that contain them. A check that compares the end of the suite with its start sees only its own file here; `discover` covers the whole run.

| Setting | Meaning | Default |
| --- | --- | --- |
| `-j N` or `TEST_JOBS` | test files at once, never more than there are slots | one per core, at most 6 |
| `TEST_SLOTS=N` or `auto` | share N slots with every other run of yours on the machine; `auto` is one per core, at most 6 | off |
| `TEST_SLOTS_DIR` | the folder with the slots | `/tmp/test-slots-<uid>` |

`TEST_SLOTS` helps when several test runs go on at once, in this project or in others: together they never run more test files than there are slots, and they take turns. Use the same number everywhere, as `auto` does: a run with fewer slots can hold up one with more. Any tool can join, the rules are at the top of `tests/run.py`.
