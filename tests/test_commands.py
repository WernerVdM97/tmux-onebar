import os
import pty
import re
import select
import subprocess
import sys
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase

BASH = "/bin/bash"
SWD_TILE = "tile=1\nrank=40\nicon=S\ncolor=accent\ntext=swd-text\njob=swd tick\nevery=10\n"


def rows(text):
  """`onebar list` output as {name: (source, enabled)}."""
  out = {}
  for ln in text.splitlines()[1:]:
    name, source, enabled = ln.split()
    out[name] = (source, enabled)
  return out


class VersionTest(unittest.TestCase):
  def run_bash(self, script):
    p = subprocess.run([BASH, "-c", '. "%s/lib/common.sh"; %s' % (h.ROOT, script)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    return p.returncode

  def test_ob_version_ge(self):
    for a, b, want in (("3.2", "3.2", True), ("3.3", "3.2", True), ("3.10", "3.9", True),
                       ("3.1", "3.2", False), ("2.9", "3.2", False), ("4.0", "3.9", True),
                       ("3.9", "3.10", False)):
      self.assertEqual(self.run_bash("ob_version_ge %s %s" % (a, b)) == 0, want, (a, b))

  def test_version_strings_read_as_major_dot_minor(self):
    for text, want in (("tmux 3.7b", "3.7"), ("tmux 3.2a", "3.2"), ("tmux next-3.5", "3.5"),
                       ("tmux 3.3a", "3.3")):
      p = subprocess.run([BASH, "-c", '. "%s/lib/common.sh"; tmux() { echo "%s"; }; '
                          "ob_tmux_version; printf %%s \"$REPLY\"" % (h.ROOT, text)],
                         stdout=subprocess.PIPE, universal_newlines=True, timeout=30)
      self.assertEqual(p.stdout, want, text)


class RegistryBase(RenderBase):
  """A registry entry of our own, in the test's private copy of the registry."""

  @property
  def ENTRY(self):
    return os.path.join(self.registry, "zzz-test-only")

  def entry(self, detect="command -v zzzcmd", tile="zzzcmd tile", extra=""):
    with open(self.ENTRY, "w") as f:
      f.write("detect=%s\ntile=%s\nhomepage=https://example.invalid/zzz\n%s" % (detect, tile, extra))
    self.addCleanup(lambda: os.path.exists(self.ENTRY) and os.unlink(self.ENTRY))

  def cache(self, name="zzz-test-only"):
    return os.path.join(self.home, ".cache", "onebar", "registry", name + ".tile")

  def calls(self):
    try:
      with open(os.path.join(self.home, "zzz.log")) as f:
        return f.read().splitlines()
    except OSError:
      return []

  def zzzcmd(self, tile_body="tile=1\nicon=Z\ncolor=green\n"):
    self.stub("zzzcmd", 'echo "$*" >> "$HOME/zzz.log"\ncat <<\'TILE\'\n%sTILE' % tile_body)


class RegistryTest(RegistryBase):
  def test_a_detected_tool_shows_its_tile_with_no_config(self):
    self.entry()
    self.zzzcmd()
    self.build()
    self.assertIn(" Z ", self.right())
    self.assertEqual(rows(self.onebar("list")[1])["zzz-test-only"], ("registry", "on"))

  def test_a_tool_that_is_not_installed_shows_nothing(self):
    self.entry()
    self.build()
    self.assertEqual(self.right(), "")
    self.assertNotIn("zzz-test-only", self.onebar("list")[1])
    self.assertEqual(self.calls(), [])

  def test_the_tile_disappears_after_a_rebuild_once_the_tool_is_gone(self):
    self.entry()
    self.zzzcmd()
    self.build()
    self.assertIn(" Z ", self.right())
    self.assertTrue(os.path.exists(self.cache()))
    os.unlink(os.path.join(self.home, "bin", "zzzcmd"))
    self.rebuild()
    self.assertEqual(self.right(), "")
    self.assertFalse(os.path.exists(self.cache()))

  def test_the_output_is_cached_until_the_next_rebuild(self):
    self.entry()
    self.zzzcmd()
    self.build()
    self.assertEqual(self.calls(), ["tile"])
    for cmd in ("list", "doctor", "list"):
      self.onebar(cmd)
    self.assertEqual(self.calls(), ["tile"])
    self.rebuild()
    self.assertEqual(self.calls(), ["tile", "tile"])

  def test_list_and_doctor_work_before_any_rebuild_cache(self):
    self.entry()
    self.zzzcmd()
    self.build()
    os.unlink(self.cache())
    self.assertIn("zzz-test-only", self.onebar("list")[1])
    self.assertEqual(self.calls(), ["tile", "tile"])

  def test_a_changed_tile_is_picked_up_on_the_next_rebuild(self):
    self.entry()
    self.zzzcmd()
    self.build()
    self.zzzcmd("tile=1\nicon=Y\ncolor=green\n")
    self.assertIn(" Z ", self.right())
    self.rebuild()
    self.assertIn(" Y ", self.right())

  def test_a_user_tile_of_the_same_name_wins_over_the_registry(self):
    self.entry()
    self.zzzcmd()
    self.tile("zzz-test-only", "icon=U\n")
    self.build()
    self.assertIn(" U ", self.right())
    self.assertNotIn(" Z ", self.right())

  def test_a_tpm_plugin_tile_wins_over_the_registry_and_a_provider_over_both(self):
    self.entry()
    self.zzzcmd()
    plug = os.path.join(self.home, ".tmux", "plugins", "foo", "tiles")
    provider = os.path.join(self.home, ".local", "share", "onebar", "tiles")
    self.tile("zzz-test-only", "icon=T\n", where=plug)
    self.build()
    self.assertIn(" T ", self.right())
    self.tile("zzz-test-only", "icon=P\n", where=provider)
    self.rebuild()
    self.assertIn(" P ", self.right())

  def test_a_failing_tile_command_is_reported_by_doctor(self):
    self.entry()
    self.stub("zzzcmd", "exit 3")
    self.build()
    self.assertEqual(self.right(), "")
    rc, out, err = self.onebar("doctor")
    self.assertIn("absent  zzz-test-only (registry): tile command gave no tile", out)

  def test_a_tool_that_prints_nothing_gives_no_tile(self):
    self.entry()
    self.stub("zzzcmd", "exit 0")
    self.build()
    self.assertEqual(self.right(), "")
    self.assertFalse(os.path.exists(self.cache()))

  def test_a_tile_a_tool_prints_that_is_invalid_is_skipped_with_its_reason(self):
    self.entry()
    self.zzzcmd("tile=1\nicon=Z\ncolor=nope\n")
    self.build()
    self.assertEqual(self.right(), "")
    self.assertIn("skipped zzz-test-only (registry): color: unknown colour 'nope'",
                  self.onebar("doctor")[1])

  def test_an_entry_missing_its_commands_is_reported(self):
    with open(self.ENTRY, "w") as f:
      f.write("homepage=https://example.invalid/zzz\n")
    self.addCleanup(lambda: os.path.exists(self.ENTRY) and os.unlink(self.ENTRY))
    self.build()
    self.assertIn("registry entry needs detect and tile", self.onebar("doctor")[1])

  def test_the_bundled_swd_entry_is_there(self):
    entry = os.path.join(h.ROOT, "registry", "swd")
    with open(entry) as f:
      text = f.read()
    self.assertIn("detect=command -v swd", text)
    self.assertIn("tile=swd integration onebar", text)
    self.assertIn("homepage=https://github.com/WernerVdM97/swarmdeck", text)

  def test_the_swd_tile_appears_with_swd_on_path_and_goes_without_it(self):
    self.stub("swd", 'if [ "$1 $2" = "integration onebar" ]; then cat <<\'T\'\n' + SWD_TILE + "T\nfi")
    self.build()
    self.assertEqual(rows(self.onebar("list")[1])["swd"], ("registry", "on"))
    self.assertIn(" S ", self.right())
    self.assertIn("swd-text", self.right())
    os.unlink(os.path.join(self.home, "bin", "swd"))
    self.rebuild()
    self.assertEqual(self.right(), "")
    self.assertNotIn("swd", rows(self.onebar("list")[1]))
    self.assertEqual(self.opt("@onebar__j_swd"), "")


@h.needs_swarmdeck
class RealSwarmdeckTest(RegistryBase):
  def swd(self):
    return os.path.join(h.SWARMDECK, "bin", "swd")

  def swd_env(self):
    env = dict(os.environ, HOME=self.home, SWD_STATE_DIR=os.path.join(self.home, "swdstate"),
               PATH=os.path.dirname(sys.executable) + os.pathsep + "/usr/bin:/bin")
    for k in ("TMUX", "TMUX_PANE", "SWD_CONFIG", "SWD_PALETTE"):
      env.pop(k, None)
    env.update(XDG_CONFIG_HOME=os.path.join(self.home, ".config"),
               XDG_STATE_HOME=os.path.join(self.home, ".local", "state"))
    return env

  def test_the_real_tile_parses_and_validates(self):
    p = subprocess.run([self.swd(), "integration", "onebar"], env=self.swd_env(),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    self.assertEqual(p.returncode, 0, p.stderr)
    path = self.write("tiles/swd.tile", p.stdout)
    q = subprocess.run([BASH, "-c", '. "%s/lib/tile.sh"; tile_parse "%s"; rc=$?; '
                        'echo "$rc"; echo "$TL_ERROR"; echo "$TL_UNKNOWN"; echo "$TL_STATES"; '
                        "tile_get side; echo $REPLY; tile_get every; echo $REPLY; "
                        "tile_get job; echo $REPLY" % (h.ROOT, path)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    rc, err, unknown, states, side, every, job = q.stdout.split("\n")[:7]
    self.assertEqual((rc, err, unknown), ("0", "", ""))
    self.assertEqual((side, job), ("right", "swd tick"))
    self.assertTrue(every.isdigit())
    self.assertIn("waiting", states.split())

  def test_the_real_tile_through_discovery_and_the_renderer(self):
    self.stub("swd", 'exec "%s" "$@"' % self.swd())
    self.build()
    self.assertEqual(rows(self.onebar("list")[1])["swd"], ("registry", "on"))
    self.assertEqual(self.onebar("doctor")[0], 0, self.onebar("doctor")[1])
    self.assertIn("@onebar_job_swd_at", self.opt("@onebar__j_swd"))
    self.assertIn("@onebar__t_swd", self.opt("@onebar_right"))
    # no state published yet: the tile is hidden until swd says there is one
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@swd_tile_state", "waiting")
    h.tmux("set", "-g", "@swd_tile_text", "2 waiting")
    self.assertIn("2 waiting", self.right())


class ListTest(RegistryBase):
  def test_list_names_each_tile_its_source_and_whether_it_is_on(self):
    plug = os.path.join(self.home, ".tmux", "plugins", "foo", "tiles")
    provider = os.path.join(self.home, ".local", "share", "onebar", "tiles")
    self.tile("one", "icon=A\n")
    self.tile("two", "icon=B\n", where=provider)
    self.tile("three", "icon=C\n", where=plug)
    self.tile("four", "icon=D\n")
    self.tile("five", "icon=E\ncolor=nope\n")
    h.tmux("set", "-g", "@onebar_four", "off")
    self.build()
    rc, out, err = self.onebar("list")
    self.assertEqual((rc, err), (0, ""))
    self.assertEqual(out.splitlines()[0].split(), ["name", "source", "enabled"])
    self.assertEqual(rows(out), {"one": ("user", "on"), "two": ("provider", "on"),
                                 "three": ("plugin", "on"), "four": ("user", "off"),
                                 "five": ("user", "skipped")})

  def test_list_is_sorted_by_name(self):
    for n in ("c", "a", "b"):
      self.tile(n, "icon=A\n")
    self.build()
    self.assertEqual(list(rows(self.onebar("list")[1])), ["a", "b", "c"])

  def test_toggling_a_tile_shows_in_list_without_a_rebuild(self):
    self.tile("one", "icon=A\n")
    self.build()
    h.tmux("set", "-g", "@onebar_one", "off")
    self.assertEqual(rows(self.onebar("list")[1])["one"], ("user", "off"))

  def test_nothing_installed_lists_only_the_header(self):
    self.build()
    self.assertEqual(self.onebar("list")[1].split(), ["name", "source", "enabled"])


class DoctorTest(RegistryBase):
  def test_a_clean_setup_exits_zero(self):
    self.tile("one", "icon=A\n")
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual((rc, err), (0, ""))
    self.assertRegex(out, r"(?m)^tmux +\d+\.\d+ \(minimum \d+\.\d+\)$")
    self.assertIn("palette   built-in", out)
    self.assertIn("tiles     1 loaded, 0 skipped", out)
    self.assertIn("no other jobs in status-right", out)

  def test_skipped_tiles_are_listed_with_their_reasons_and_exit_one(self):
    self.tile("bad", "color=nope\nrank=x\n")
    self.tile("needs", "icon=A\nrequires=nosuchcmd\n")
    self.tile("ok", "icon=A\n")
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    self.assertIn("tiles     1 loaded, 2 skipped", out)
    self.assertIn("skipped bad (user): rank: 'x' is not an integer; color: unknown colour 'nope'", out)
    self.assertIn("skipped needs (user): requires: nosuchcmd is not on PATH", out)

  def test_unknown_keys_are_noted_but_are_not_a_failure(self):
    self.tile("one", "icon=A\nbogus=1\nnope=2\n")
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 0)
    self.assertIn("note    one (user): unknown keys ignored: bogus nope", out)

  def test_the_palette_source_is_reported(self):
    path = self.write("p.env", "red=#010203\nmystery=#111111\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 0)
    self.assertIn("palette   " + path, out)
    self.assertIn("unknown keys ignored: mystery", out)

  def test_an_unreadable_palette_falls_back_and_is_a_problem(self):
    h.tmux("set", "-g", "@onebar_palette", os.path.join(self.home, "missing.env"))
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    self.assertIn("built-in (palette file not readable:", out)

  def test_a_catppuccin_palette_points_to_huemax_here_and_not_in_the_bar(self):
    path = self.write("mocha.env", "base=#1e1e2e\ntext=#cdd6f4\nmauve=#cba6f7\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    self.tile("one", "icon=A\n")
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    self.assertIn("palette   built-in (%s has Catppuccin's colour names, which huemax reads: https://" % path, out)
    for scope in ("-g", "-gw", ""):
      self.assertNotIn("huemax", h.tmux("show", *filter(None, [scope])))

  def test_foreign_jobs_are_listed(self):
    h.tmux("set", "-g", "status-right", "#(echo save; true)")
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertIn("foreign   jobs kept in status-right:", out)
    self.assertIn("  #(echo save; true)", out)

  def test_a_registry_entry_that_is_not_detected_is_informational(self):
    self.entry()
    self.build()
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 0)
    self.assertIn("absent  zzz-test-only (registry): not detected (command -v zzzcmd failed), see https://example.invalid/zzz", out)

  def test_list_and_doctor_write_no_options(self):
    self.tile("one", "icon=A\nbogus=1\n")
    self.build()
    before = h.tmux("show", "-g")[1]
    self.onebar("list")
    self.onebar("doctor")
    self.assertEqual(h.tmux("show", "-g")[1], before)

  def test_an_old_tmux_is_reported(self):
    self.build()
    real = os.path.realpath(os.path.join(self.home, "bin", "tmux"))
    os.unlink(os.path.join(self.home, "bin", "tmux"))
    self.stub("tmux", 'if [ "$1" = "-V" ]; then echo "tmux 2.9"; exit 0; fi\nexec "%s" "$@"' % real)
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    self.assertIn("tmux      2.9 is older than the minimum", out)


def sgr(rgb):
  return "\x1b[38;2;%d;%d;%dm" % rgb


# the built-in palette's ok, warn, error and muted roles
OK, WARN, BAD, MUTE = (sgr((166, 227, 161)), sgr((249, 226, 175)), sgr((243, 139, 168)),
                       sgr((127, 132, 156)))
OFF = "\x1b[0m"
ESCAPES = re.compile(r"\x1b\[[0-9;]*m")


class DoctorColourTest(RegistryBase):
  def onebar_tty(self, *args, **env):
    """bin/onebar with stdout on a pty, so `[ -t 1 ]` holds."""
    master, slave = pty.openpty()
    self.addCleanup(os.close, master)
    try:
      with subprocess.Popen([h.ONEBAR] + list(args), stdin=subprocess.DEVNULL, stdout=slave,
                            stderr=subprocess.PIPE, env=h.clean_env(dict(self.env, **env))) as p:
        buf, end = bytearray(), time.time() + 30
        # the parent keeps the slave open, so nothing written is lost when the child exits
        while time.time() < end:
          if select.select([master], [], [], 0.2)[0]:
            buf += os.read(master, 65536)
          elif p.poll() is not None:
            break
        err = p.stderr.read().decode()
    finally:
      os.close(slave)
    return p.returncode, buf.decode().replace("\r\n", "\n"), err

  def mixed(self):
    """A setup with every kind of verdict."""
    path = self.write("p.env", "mystery=#111111\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    h.tmux("set", "-g", "status-right", "#(echo save; true)")
    self.tile("bad", "rank=x\n")
    self.tile("odd", "icon=A\nbogus=1\n")
    self.entry()
    self.build()

  def test_piped_output_has_no_escapes(self):
    self.mixed()
    rc, out, err = self.onebar("doctor")
    self.assertEqual((rc, err), (1, ""))
    self.assertNotIn("\x1b", out)
    self.assertIn("tiles     1 loaded, 1 skipped\n  skipped bad (user):", out)

  def test_a_terminal_gets_each_verdict_coloured(self):
    self.mixed()
    rc, out, err = self.onebar_tty("doctor")
    self.assertEqual((rc, err), (1, ""))
    self.assertRegex(out, r"(?m)^%s +\d+\.\d+ \(minimum " % re.escape(OK + "tmux" + OFF))
    for want in (WARN + "palette" + OFF + "   ", "          unknown keys ignored: mystery",
                 BAD + "tiles" + OFF + "     1 loaded, 1 skipped",
                 "  " + BAD + "skipped" + OFF + " bad (user):",
                 "  " + WARN + "note" + OFF + "    odd (user): unknown keys ignored: bogus",
                 "  " + MUTE + "absent" + OFF + "  zzz-test-only (registry):",
                 OK + "foreign" + OFF + "   jobs kept in status-right:\n  #(echo save; true)"):
      self.assertIn(want, out)

  def test_the_columns_survive_the_escapes(self):
    self.mixed()
    plain = self.onebar("doctor")[1]
    out = self.onebar_tty("doctor")[1]
    self.assertNotEqual(out, plain)
    self.assertEqual(ESCAPES.sub("", out), plain)

  def test_a_clean_setup_is_all_green(self):
    self.tile("one", "icon=A\n")
    self.build()
    rc, out, err = self.onebar_tty("doctor")
    self.assertEqual((rc, err), (0, ""))
    self.assertIn(OK + "palette" + OFF + "   built-in", out)
    self.assertIn(OK + "tiles" + OFF + "     1 loaded, 0 skipped", out)
    self.assertNotIn(BAD, out)
    self.assertNotIn(WARN, out)

  def test_an_unreadable_palette_and_a_bad_option_are_red(self):
    h.tmux("set", "-g", "@onebar_palette", os.path.join(self.home, "missing.env"))
    h.tmux("set", "-g", "@onebar_strip_bg", "nonsense")
    self.build()
    rc, out, err = self.onebar_tty("doctor")
    self.assertEqual(rc, 1)
    self.assertIn(BAD + "palette" + OFF + "   built-in (palette file not readable:", out)
    self.assertIn(BAD + "option" + OFF + "    @onebar_strip_bg: 'nonsense' is not", out)

  def test_no_color_keeps_a_terminal_plain(self):
    self.mixed()
    plain = self.onebar("doctor")
    self.assertEqual(self.onebar_tty("doctor", NO_COLOR="1"), plain)
    self.assertIn("\x1b", self.onebar_tty("doctor", NO_COLOR="")[1])


class CommandLineTest(unittest.TestCase):
  def test_help_lists_the_commands(self):
    p = subprocess.run([h.ONEBAR, "--help"], stdout=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    for word in ("rebuild", "list", "doctor", "--version"):
      self.assertIn(word, p.stdout)


if __name__ == "__main__":
  unittest.main()
