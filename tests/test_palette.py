import os
import shutil
import subprocess
import tempfile
import time
import unittest

from tests import tmuxharness as h

ROOT = h.ROOT
FIX = os.path.join(ROOT, "tests", "fixtures", "palettes")
BASH = "/bin/bash"
HUES = "red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta pink rose".split()
ROLES = ("bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute fg_faint on_accent "
         "accent ok warn error info muted").split()

MOCHA = {
  "red": "#f38ba8", "coral": "#f2cdcd", "orange": "#fab387", "amber": "#facb97",
  "yellow": "#f9e2af", "lime": "#d8e29d", "green": "#a6e3a1", "teal": "#94e2d5",
  "cyan": "#89dceb", "sky": "#74c7ec", "blue": "#89b4fa", "indigo": "#b4befe",
  "purple": "#cba6f7", "magenta": "#e4b3ee", "pink": "#f5c2e7", "rose": "#eba0ac",
  "bg_sunk": "#181825", "bg": "#1e1e2e", "surface_1": "#313244", "surface_2": "#45475a",
  "surface_3": "#585b70", "border": "#6c7086", "fg": "#cdd6f4", "fg_dim": "#a6adc8",
  "fg_mute": "#7f849c", "fg_faint": "#6c7086", "on_accent": "#11111b", "accent": "#fab387",
  "ok": "#a6e3a1", "warn": "#f9e2af", "error": "#f38ba8", "info": "#74c7ec",
  "muted": "#7f849c",
}


def pal(script, env=None, bash=BASH):
  """Runs `script` in bash with lib/palette.sh sourced; returns (rc, stdout, stderr)."""
  e = {k: v for k, v in os.environ.items() if k not in ("ONEBAR_PALETTE",)}
  e.update(env or {})
  p = subprocess.run([bash, "-c", '. "%s/lib/palette.sh"; %s' % (ROOT, script)], env=e,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     universal_newlines=True, timeout=30)
  return p.returncode, p.stdout, p.stderr


def table(env=None, load="pal_load", bash=BASH):
  rc, out, err = pal("%s; pal_dump" % load, env, bash)
  assert rc == 0, err
  return dict(ln.split("=", 1) for ln in out.splitlines())


class BuiltinTest(unittest.TestCase):
  def test_there_are_sixteen_hues_and_seventeen_roles(self):
    self.assertEqual(len(HUES), 16)
    self.assertEqual(len(ROLES), 17)

  def test_every_name_resolves_to_a_hex(self):
    t = table()
    self.assertEqual(sorted(t), sorted(HUES + ROLES))
    for name, hexv in t.items():
      self.assertRegex(hexv, r"^#[0-9a-f]{6}$", name)

  def test_the_builtin_table_is_catppuccin_mocha(self):
    self.assertEqual(table(), MOCHA)

  def test_the_three_hues_catppuccin_lacks_are_fixed(self):
    t = table()
    self.assertEqual((t["amber"], t["lime"], t["magenta"]), ("#facb97", "#d8e29d", "#e4b3ee"))

  def test_resolve_sets_reply_without_a_subshell(self):
    rc, out, _ = pal("pal_load; pal_resolve purple; echo $REPLY; pal_resolve on_accent; echo $REPLY")
    self.assertEqual((rc, out), (0, "#cba6f7\n#11111b\n"))

  def test_resolve_loads_the_table_on_first_use(self):
    self.assertEqual(pal("pal_resolve red; echo $REPLY")[1], "#f38ba8\n")

  def test_a_name_that_is_neither_hue_nor_role_is_an_error(self):
    for name in ("mauve", "peach", "nord8", "base", "text", "", "Red", "bg-sunk"):
      rc, out, _ = pal("pal_load; pal_resolve '%s'; echo rc=$? REPLY=[$REPLY]" % name)
      self.assertEqual(out, "rc=1 REPLY=[]\n", name)

  def test_is_name(self):
    rc, out, _ = pal("pal_is_name teal && echo yes; pal_is_name mauve || echo no")
    self.assertEqual(out, "yes\nno\n")

  def test_no_source_is_reported_as_built_in(self):
    self.assertEqual(pal("pal_load; echo $PAL_SOURCE")[1], "built-in\n")


class FileTest(unittest.TestCase):
  def setUp(self):
    self.dir = tempfile.mkdtemp(prefix="obpal")
    self.addCleanup(lambda: __import__("shutil").rmtree(self.dir, True))

  def file(self, text, name="p.env"):
    path = os.path.join(self.dir, name)
    with open(path, "w") as f:
      f.write(text)
    return path

  def test_a_palette_file_overrides_the_builtin(self):
    path = self.file("red=#010203\n")
    t = table(load="pal_load '%s'" % path)
    self.assertEqual(t["red"], "#010203")
    self.assertEqual(t["error"], "#010203")
    self.assertEqual(t["green"], MOCHA["green"])

  def test_the_path_can_come_from_the_environment(self):
    path = self.file("green=#00ff00\n")
    self.assertEqual(table(env={"ONEBAR_PALETTE": path})["ok"], "#00ff00")

  def test_an_explicit_path_beats_the_environment(self):
    a, b = self.file("green=#00ff00\n", "a.env"), self.file("green=#00aa00\n", "b.env")
    t = table(env={"ONEBAR_PALETTE": a}, load="pal_load '%s'" % b)
    self.assertEqual(t["green"], "#00aa00")

  def test_a_role_the_file_leaves_out_follows_its_hue(self):
    path = self.file("orange=#010101\ngreen=#020202\nyellow=#030303\nred=#040404\ncyan=#050505\n"
                     "fg_mute=#060606\nbg_sunk=#070707\n")
    t = table(load="pal_load '%s'" % path)
    self.assertEqual([t[n] for n in "accent ok warn error info muted on_accent".split()],
                     ["#0%d0%d0%d" % (i, i, i) for i in range(1, 8)])

  def test_a_role_in_the_file_beats_its_hue_and_the_rest_stays_built_in(self):
    t = table(load="pal_load '%s'" % self.file("accent=#777777\norange=#333333\n"))
    self.assertEqual((t["accent"], t["orange"]), ("#777777", "#333333"))
    self.assertEqual((t["info"], t["on_accent"]), (MOCHA["info"], MOCHA["on_accent"]))

  def test_a_catppuccin_file_is_left_alone_and_points_to_huemax(self):
    latte = self.file("red=#d20f39\nsky=#04a5e5\nbase=#eff1f5\ntext=#4c4f69\naccent=#1e66f5\nmode=light\n")
    for path in (os.path.join(FIX, "catppuccin-mocha.env"), latte):
      with self.subTest(path=path):
        load = "pal_load '%s'" % path
        self.assertEqual(table(load=load), MOCHA)
        out = pal(load + '; echo "$PAL_SOURCE $PAL_MODE [$PAL_UNKNOWN]"; echo "$PAL_ERROR"')[1].splitlines()
        self.assertEqual(out[0], "built-in dark []")
        self.assertIn(path + " has Catppuccin's colour names, which huemax reads", out[1])

  def test_one_catppuccin_name_does_not_make_it_a_catppuccin_file(self):
    for name in ("text", "base", "mauve", "peach", "crust"):
      with self.subTest(name=name):
        path = self.file("bg=#000000\nred=#010101\norange=#020202\n%s=#030303\n" % name)
        want = dict(MOCHA, bg="#000000", red="#010101", error="#010101", orange="#020202", accent="#020202")
        self.assertEqual(table(load="pal_load '%s'" % path), want)
        out = pal("pal_load '%s'; echo \"$PAL_SOURCE [$PAL_UNKNOWN] $PAL_ERROR\"" % path)[1]
        self.assertEqual(out, "%s [%s] \n" % (path, name))

  def test_catppuccin_accents_without_base_and_text_are_read_for_the_names_we_share(self):
    path = self.file("red=#010101\nsky=#020202\nmauve=#030303\npeach=#040404\n")
    want = dict(MOCHA, red="#010101", error="#010101", sky="#020202")
    self.assertEqual(table(load="pal_load '%s'" % path), want)
    self.assertEqual(pal("pal_load '%s'; echo $PAL_UNKNOWN $PAL_ERROR" % path)[1], "mauve peach\n")

  def test_our_bg_and_fg_make_it_our_file(self):
    path = self.file("bg=#000000\nfg=#ffffff\nbase=#111111\ntext=#111111\nsky=#222222\n")
    t = table(load="pal_load '%s'" % path)
    self.assertEqual((t["bg"], t["purple"], t["sky"], t["cyan"]), ("#000000", MOCHA["purple"], "#222222", MOCHA["cyan"]))
    self.assertEqual(pal("pal_load '%s'; echo $PAL_UNKNOWN $PAL_ERROR" % path)[1], "base text\n")

  def test_the_omarchy_quoted_style_and_our_names(self):
    t = table(load="pal_load '%s'" % os.path.join(FIX, "ours.env"))
    self.assertEqual((t["red"], t["cyan"], t["purple"], t["accent"], t["bg"], t["fg"]),
                     ("#aa0000", "#00aaaa", "#8800cc", "#ff8800", "#ffffff", "#111111"))
    self.assertEqual(t["sky"], "#0099ff")

  def test_unknown_keys_are_ignored_and_listed(self):
    rc, out, _ = pal("pal_load '%s'; echo $PAL_UNKNOWN" % os.path.join(FIX, "ours.env"))
    self.assertEqual(out, "base00 colour_of_the_year\n")
    self.assertEqual(table(load="pal_load '%s'" % os.path.join(FIX, "ours.env"))["pink"],
                     MOCHA["pink"])

  def test_mode_is_read(self):
    self.assertEqual(pal("pal_load '%s'; echo $PAL_MODE" % os.path.join(FIX, "ours.env"))[1],
                     "light\n")
    self.assertEqual(pal("pal_load; echo $PAL_MODE")[1], "dark\n")

  def test_comments_blank_lines_crlf_uppercase_and_trailing_comments(self):
    path = self.file("# comment\n\r\nRED = \"#AABBCC\"\r\ngreen=#00FF00   # note\n  blue=#010101\n"
                     "teal=notahex\nyellow=#12345\nbroken line\n")
    t = table(load="pal_load '%s'" % path)
    self.assertEqual((t["red"], t["green"], t["blue"]), ("#aabbcc", "#00ff00", "#010101"))
    self.assertEqual((t["teal"], t["yellow"]), (MOCHA["teal"], MOCHA["yellow"]))

  def test_a_missing_file_falls_back_to_the_builtin_and_says_so(self):
    rc, out, _ = pal("pal_load '%s/none.env'; echo \"$PAL_SOURCE|$PAL_ERROR\"" % self.dir)
    self.assertEqual(out, "built-in|palette file not readable: %s/none.env\n" % self.dir)
    self.assertEqual(table(load="pal_load '%s/none.env'" % self.dir), MOCHA)

  def test_a_file_is_never_executed(self):
    marker = os.path.join(self.dir, "ran")
    path = self.file("red=#010101\n$(touch %s)\n`touch %s`\n" % (marker, marker))
    table(load="pal_load '%s'" % path)
    self.assertFalse(os.path.exists(marker))

  def test_loading_again_forgets_the_previous_file(self):
    a = self.file("red=#010101\n", "a.env")
    rc, out, _ = pal("pal_load '%s'; pal_load; pal_resolve red; echo $REPLY; echo $PAL_SOURCE" % a)
    self.assertEqual(out, "#f38ba8\nbuilt-in\n")

  def test_the_source_is_the_file(self):
    path = self.file("red=#010101\n")
    self.assertEqual(pal("pal_load '%s'; echo $PAL_SOURCE" % path)[1], path + "\n")

  def huemax(self, state, text):
    """A current huemax theme under `state`, laid out as huemax set leaves it."""
    folder = os.path.join(state, "huemax", "themes", "t")
    os.makedirs(folder)
    with open(os.path.join(folder, "palette.env"), "w") as f:
      f.write(text)
    os.symlink(os.path.join("themes", "t"), os.path.join(state, "huemax", "current"))
    return os.path.join(state, "huemax", "current", "palette.env")

  def test_the_current_huemax_theme_is_the_default(self):
    path = self.huemax(self.dir, "mode=dark\nred=#030303\n")
    rc, out, err = pal("pal_load; pal_resolve red; echo $REPLY; echo $PAL_SOURCE", env={"XDG_STATE_HOME": self.dir})
    self.assertEqual(out, "#030303\n%s\n" % path)

  def test_a_relative_xdg_state_home_still_finds_huemax(self):
    self.huemax(os.path.join(self.dir, ".local", "state"), "red=#030303\n")
    t = table(env={"HOME": self.dir, "XDG_STATE_HOME": "relative"})
    self.assertEqual(t["red"], "#030303")

  def test_the_environment_beats_huemax(self):
    self.huemax(self.dir, "red=#030303\n")
    t = table(env={"XDG_STATE_HOME": self.dir, "ONEBAR_PALETTE": self.file("red=#050505\n")})
    self.assertEqual(t["red"], "#050505")


class TmuxOptionTest(h.ServerBase):
  load = False

  def test_the_palette_comes_from_the_option(self):
    path = self.write("p.env", "red=#0a0b0c\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    rc, out, err = self.script("pal_load; pal_resolve red; echo $REPLY; echo $PAL_SOURCE")
    self.assertEqual(out, "#0a0b0c\n%s\n" % path)

  def test_the_environment_beats_the_option(self):
    a, b = self.write("a.env", "red=#0a0b0c\n"), self.write("b.env", "red=#0d0e0f\n")
    h.tmux("set", "-g", "@onebar_palette", a)
    self.env["ONEBAR_PALETTE"] = b
    self.assertEqual(self.script("pal_load; pal_resolve red; echo $REPLY")[1], "#0d0e0f\n")

  def test_the_option_beats_huemax(self):
    self.write(".local/state/huemax/themes/t/palette.env", "red=#030303\n")
    os.symlink(os.path.join("themes", "t"), os.path.join(self.env["XDG_STATE_HOME"], "huemax", "current"))
    self.assertEqual(self.script("pal_load; pal_resolve red; echo $REPLY")[1], "#030303\n")
    h.tmux("set", "-g", "@onebar_palette", self.write("p.env", "red=#0a0b0c\n"))
    self.assertEqual(self.script("pal_load; pal_resolve red; echo $REPLY")[1], "#0a0b0c\n")

  def test_a_tilde_path_expands(self):
    self.write("p.env", "red=#0a0b0c\n")
    h.tmux("set", "-g", "@onebar_palette", "~/p.env")
    self.assertEqual(self.script("pal_load; pal_resolve red; echo $REPLY")[1], "#0a0b0c\n")

  def script(self, body):
    p = subprocess.run([BASH, "-c", '. "%s/lib/palette.sh"; %s' % (ROOT, body)],
                       env=h.clean_env(self.env), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    return p.returncode, p.stdout, p.stderr


class OtherBashTest(unittest.TestCase):
  """Bash 3.2 (/bin/bash on macOS) and bash 4 or 5 must give the same table.

  On macOS the second bash is Homebrew's; in the Linux containers /bin/bash is already bash 5.
  """

  @staticmethod
  def major(b):
    p = subprocess.run([b, "-c", "echo ${BASH_VERSINFO[0]}"], stdout=subprocess.PIPE,
                       universal_newlines=True, timeout=10)
    return int(p.stdout.strip() or 0)

  def test_same_table_under_every_bash_found(self):
    found = []
    for b in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", "/bin/bash", "/usr/bin/bash"):
      if os.path.exists(b) and os.path.realpath(b) not in [os.path.realpath(x) for x in found]:
        found.append(b)
    modern = [b for b in found if self.major(b) >= 4]
    if not modern:
      self.skipTest("no bash 4 or 5 installed")
    path = os.path.join(FIX, "ours.env")
    for b in found:
      got = table(load="pal_load '%s'" % path, bash=b)
      self.assertEqual(got, table(load="pal_load '%s'" % path), b)
      self.assertEqual(got, table(load="pal_load '%s'" % path, bash=modern[0]), b)


class SpeedTest(unittest.TestCase):
  """Regular expressions cost about 2 ms a match in a UTF-8 locale on macOS, so parses run in C."""

  def run_bash(self, body):
    env = {"PATH": os.environ["PATH"], "LC_ALL": h.UTF8_LOCALE, "ONEBAR_PALETTE": "/dev/null"}
    script = ". '%s/lib/palette.sh'\n. '%s/lib/tile.sh'\n%s" % (ROOT, ROOT, body)
    t = time.time()
    p = subprocess.run(["/bin/bash", "-c", script], env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    self.assertEqual(p.returncode, 0, p.stderr)
    return p.stdout, time.time() - t

  def test_a_palette_parse_is_fast_and_leaves_the_locale_alone(self):
    d = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, d, True)
    path = os.path.join(d, "p.env")
    with open(path, "w") as f:
      for i in range(60):
        f.write("name%d=#aabbcc\n" % i)
    out, _ = self.run_bash('echo "${LC_ALL-unset}"; _pal_read "%s"; echo "${LC_ALL-unset}"' % path)
    self.assertEqual(out.split(), [h.UTF8_LOCALE, h.UTF8_LOCALE])
    _, base = self.run_bash("true")
    _, took = self.run_bash('_pal_read "%s"' % path)
    self.assertLess(took - base, 0.05, (took, base))

  def test_a_tile_parse_is_fast_and_leaves_the_locale_alone(self):
    d = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, d, True)
    path = os.path.join(d, "demo.tile")
    with open(path, "w") as f:
      f.write("tile=1\n" + "".join("# note %d\n" % i for i in range(20)) +
              "icon=\\xee\\x9e\\x95\ncolor=green\ntext=héllo\nstate=#{@x}\n"
              "color.a=red\ncolor.b=blue\nicon.a=\\xee\\x9e\\x95\n")
    out, _ = self.run_bash('tile_parse "%s"; echo "${LC_ALL-unset}"; tile_get text; echo "$REPLY"' % path)
    self.assertEqual(out.split(), [h.UTF8_LOCALE, "héllo"])
    _, base = self.run_bash("true")
    _, took = self.run_bash('tile_parse "%s"' % path)
    self.assertLess(took - base, 0.05, (took, base))


if __name__ == "__main__":
  unittest.main()
