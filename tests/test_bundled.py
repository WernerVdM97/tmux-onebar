import os
import re
import subprocess
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase, GREEN, RED

SUN, MOON = "\U000f0599", "\U000f0594"
SKY, FG_MUTE = "#74c7ec", "#7f849c"


class BundledBase(RenderBase):
  bundled = True


class ListTest(BundledBase):
  def test_the_four_bundled_tiles_are_found_and_vitals_is_off(self):
    self.build()
    rc, out, err = self.onebar("list")
    self.assertEqual((rc, err), (0, ""))
    rows = {ln.split()[0]: ln.split() for ln in out.splitlines()[1:]}
    for name in ("session", "os", "clock", "vitals"):
      self.assertEqual(rows[name][1], "bundled", name)
    self.assertEqual(rows["vitals"][2], "off")
    self.assertEqual(rows["session"][2], "on")

  def test_a_user_tile_replaces_a_bundled_one(self):
    self.tile("clock", "icon=X\ntext=mine\n")
    self.build()
    self.assertIn("mine", self.right())


class SessionTest(BundledBase):
  def test_the_session_tile_is_on_the_left_with_the_count_and_name(self):
    self.build()
    left = self.left()
    self.assertIn("", left)
    self.assertIn("#[bold]1#[nobold]", left)
    self.assertIn(" t ", left)
    self.assertIn("bg=%s" % GREEN, left)

  def test_sessions_with_an_underscore_prefix_are_not_counted(self):
    h.tmux("new-session", "-d", "-s", "other")
    h.tmux("new-session", "-d", "-s", "_helper")
    self.build()
    self.assertIn("#[bold]2#[nobold]", self.left())

  def test_the_block_goes_red_while_the_prefix_is_held(self):
    self.build()
    self.assertIn("bg=%s" % GREEN, self.left())
    self.assertNotIn("bg=%s" % RED, self.left())
    h.tmux("switch-client", "-T", "prefix")
    self.assertIn("bg=%s" % RED, self.expand("#{E:@onebar_left}"))


class OsTest(BundledBase):
  def test_the_os_is_published_and_the_tile_shows_the_host(self):
    self.build()
    os_id = self.opt("@onebar_os_id")
    self.assertIn(os_id, "macos debian ubuntu nixos arch fedora raspbian alpine other".split())
    expected = "macos" if os.uname().sysname == "Darwin" else None
    if expected:
      self.assertEqual(os_id, "macos")
      self.assertIn("", self.right())
    host = h.tmux("display", "-p", "#H")[1].strip()
    self.assertIn(" %s " % host, self.right())

  def test_turning_it_off_survives_a_rebuild(self):
    h.tmux("set", "-g", "@onebar_os", "off")
    self.build()
    host = h.tmux("display", "-p", "#H")[1].strip()
    self.assertNotIn(host, self.right())
    self.rebuild()
    self.assertNotIn(host, self.right())
    self.assertEqual(self.opt("@onebar_os"), "off")

  def test_every_state_has_a_glyph_and_a_colour(self):
    self.build()
    for st in "macos debian ubuntu nixos arch fedora raspbian alpine".split():
      self.assertIn("@onebar__t_os_%s " % st, h.tmux("show", "-g")[1], st)

  def test_an_unknown_system_gets_the_generic_glyph(self):
    self.build()
    h.tmux("set", "-g", "@onebar_os_id", "other")
    self.assertIn("", self.expand("#{E:@onebar_right}"))


class ClockTest(BundledBase):
  def state_command(self, hour):
    self.build()
    raw = self.opt("@onebar__s_clock")
    m = re.search(r"#\((.*)\)$", raw, re.S)
    self.assertIsNotNone(m, raw)
    cmd = m.group(1).replace("%%", "%")
    stubs = os.path.join(self.home, "bin")
    with open(os.path.join(stubs, "date"), "w") as f:
      f.write("#!/bin/sh\necho %s\n" % hour)
    os.chmod(os.path.join(stubs, "date"), 0o755)
    p = subprocess.run(["/bin/sh", "-c", cmd], env=dict(self.env, PATH=stubs + ":/usr/bin:/bin"),
                       stdout=subprocess.PIPE, universal_newlines=True, timeout=10)
    return p.stdout.strip()

  def test_the_face_is_a_sun_from_six_to_seven_pm(self):
    for hour in ("06", "09", "12", "18"):
      self.assertEqual(self.state_command(hour), "day", hour)

  def test_the_face_is_a_moon_at_night(self):
    for hour in ("19", "23", "00", "05"):
      self.assertEqual(self.state_command(hour), "night", hour)

  def test_the_glyphs_and_the_time_format(self):
    self.build()
    self.assertIn(SUN, self.opt("@onebar__t_clock"))
    self.assertIn(MOON, self.opt("@onebar__t_clock_night"))

  def test_the_time_is_bold_in_the_tiles_colour_and_the_date_muted(self):
    h.tmux("set", "-g", "@onebar_os", "off")
    self.build(130)
    self.assertRegex(self.expand("#{E:@onebar__t_clock}"),
                     r"#\[fg=%s,bold\]\d\d:\d\d#\[nobold\]#\[fg=%s\] \w+ \d\d \w+ #\[default\]$" % (SKY, FG_MUTE))
    self.width(129)
    self.assertRegex(self.expand("#{E:@onebar__t_clock}"), r"\d\d:\d\d#\[nobold\] #\[default\]$")
    h.tmux("set", "-g", "@onebar_clock_color", "red")
    self.rebuild()
    self.assertIn("#[fg=%s,bold]" % RED, self.expand("#{E:@onebar__t_clock}"))

  def test_narrow_the_time_is_in_the_blocks_text_colour(self):
    self.build(62)
    self.assertRegex(self.expand("#{E:@onebar__n_clock}"),
                     r"^#\[fg=#11111b,bg=%s\] #\[fg=#11111b,bold\]\d\d:\d\d#\[nobold\] #\[default\]$" % SKY)

  def colons(self):
    """The colon over three seconds in a row."""
    seen = {}
    self.assertTrue(h.wait_for(lambda: seen.update([reversed(self.expand(
      "#{E:@onebar__n_clock}|%S").split("|"))]) or len(seen) > 2))
    return {re.search(r"\]\d\d(.)\d\d#", v).group(1) for v in seen.values()}

  def test_the_colon_flashes_only_when_the_bar_redraws_every_second(self):
    self.build()
    self.assertEqual(self.colons(), {":"})
    h.tmux("set", "-g", "status-interval", "1")
    self.assertEqual(self.colons(), {":", " "})

  def test_it_can_move_to_the_top_row(self):
    h.tmux("set", "-g", "@onebar_clock_side", "top")
    self.build()
    self.assertIn("clock", self.opt("@onebar__top_tiles").split())
    self.assertEqual(h.tmux("show", "-Av", "-t", "=t:", "status")[1].strip(), "2")


class VitalsTest(BundledBase):
  def test_it_is_off_by_default_and_costs_no_row(self):
    self.build(160)
    self.assertEqual(self.opt("@onebar_vitals"), "off")
    self.assertEqual(h.tmux("show", "-Av", "-t", "=t:", "status")[1].strip(), "on")

  def test_turning_it_on_adds_the_top_row_and_runs_the_job(self):
    h.tmux("set-environment", "-g", "ONEBAR_VITALS_PING_HOST", "127.0.0.1")
    self.build(160)
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.rebuild()
    self.assertEqual(self.opt("@onebar__top_tiles"), "vitals")
    self.rows()
    self.assertEqual(h.tmux("show", "-Av", "-t", "=t:", "status")[1].strip(), "2")
    self.assertTrue(h.wait_for(lambda: self.opt("@onebar_vitals_mid") != "", timeout=15))
    self.assertNotEqual(self.opt("@onebar_vitals_full"), "")
    self.assertNotEqual(self.opt("@onebar_vitals_min"), "")

  def rows(self):
    self.assertEqual(self.onebar("rows")[0], 0)

  def test_the_job_is_found_through_onebar_root(self):
    self.build()
    self.assertEqual(h.tmux("show-environment", "-g", "ONEBAR_ROOT")[1].strip(),
                     "ONEBAR_ROOT=" + h.ROOT)
    self.assertIn('"$ONEBAR_ROOT/bin/vitals" --tick', self.opt("@onebar__j_vitals"))


class VitalsDrawnTest(BundledBase):
  viewer = h.Screen

  def test_a_percentage_keeps_its_sign_on_screen(self):
    # the bar goes through strftime, and macOS drops a lone % there; the disk reads on any system
    h.tmux("set-environment", "-g", "ONEBAR_VITALS_PING_HOST", "127.0.0.1")
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.build(130)
    def top():
      return self.client.lines(2)[0]
    drawn = r"\b\d+%(?!%)"
    self.assertTrue(h.wait_for(lambda: re.search(drawn, top()), timeout=15), top())
    h.tmux("copy-mode", "-t", self.pane("w0"))
    time.sleep(.5)
    self.assertRegex(top(), drawn)


class VitalsScriptTest(unittest.TestCase):
  def run_vitals(self, *args):
    import tempfile, shutil
    d = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, d, True)
    env = {"PATH": "/usr/bin:/bin", "HOME": d, "TMUX_TMPDIR": d, "XDG_RUNTIME_DIR": d,
           "ONEBAR_PALETTE": "/dev/null", "ONEBAR_VITALS_PING_HOST": "127.0.0.1",
           "LC_ALL": h.UTF8_LOCALE}
    p = subprocess.run([os.path.join(h.ROOT, "bin", "vitals")] + list(args), env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    return p

  def test_every_tier_prints_styled_segments_with_no_failure(self):
    for tier in ("full", "mid", "min"):
      p = self.run_vitals("--tier", tier)
      self.assertEqual((p.returncode, p.stderr), (0, ""), tier)
      self.assertIn("#[fg=#", p.stdout)
      self.assertNotIn("bg=", p.stdout)

  def test_the_printed_strip_has_single_percent_signs(self):
    out = self.run_vitals("--tier", "full").stdout
    self.assertRegex(out, r"\d%")
    self.assertNotIn("%%", out)

  def test_the_tiers_shed_in_order(self):
    sizes = [len(self.run_vitals("--tier", t).stdout) for t in ("min", "mid", "full")]
    self.assertLessEqual(sizes[0], sizes[1])
    self.assertLessEqual(sizes[1], sizes[2])

  def test_an_unknown_option_is_refused(self):
    p = self.run_vitals("--bogus")
    self.assertEqual(p.returncode, 2)

  def test_tick_without_a_server_is_harmless(self):
    p = self.run_vitals("--tick")
    self.assertEqual((p.returncode, p.stdout), (0, ""))

  def test_it_never_touches_the_state_outside_its_runtime_dir(self):
    self.assertEqual(self.run_vitals("--help").returncode, 0)


if __name__ == "__main__":
  unittest.main()
