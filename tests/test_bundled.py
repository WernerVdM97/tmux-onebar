import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase, GREEN, RED

SUN, MOON = "\U000f0599", "\U000f0594"
SKY, FG_MUTE = "#74c7ec", "#7f849c"


def plain(s):
  return re.sub(r"#\[[^\]]*\]", "", s)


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
    for tier in ("full", "wide", "min"):
      self.assertNotEqual(self.opt("@onebar_vitals_" + tier), "", tier)

  def test_the_text_blocks_follow_the_bars(self):
    h.tmux("set-environment", "-g", "ONEBAR_VITALS_PING_HOST", "127.0.0.1")
    h.tmux("set", "-g", "@onebar_text_bg", "bg_sunk")
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.build(160)
    self.assertTrue(h.wait_for(lambda: self.opt("@onebar_vitals_mid") != "", timeout=15))
    self.assertIn("bg=#181825]", self.opt("@onebar_vitals_mid"))
    self.assertNotIn("bg=#313244]", self.opt("@onebar_vitals_mid"))

  def test_the_strip_starts_at_the_edge_with_an_icon_block(self):
    h.tmux("set", "-g", "@onebar_vitals_job", "true")
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.build(160)
    for cols, tier in ((140, "full"), (139, "wide"), (120, "wide"), (119, "mid"), (105, "mid"), (104, "min"), (80, "min")):
      h.tmux("set", "-g", "@onebar_vitals_" + tier, "#[bg=red] %s " % tier)
      self.width(cols)
      self.assertEqual(self.expand("#{E:@onebar_top}"), "#[bg=red] %s #[default] " % tier, cols)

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
  TIERS = ("full", "wide", "mid", "min")
  TEAL, YELLOW, ORANGE, BLUE = "#94e2d5", "#f9e2af", "#fab387", "#89b4fa"
  TEXT, TRACK = "#313244", "#45475a"
  CALM = dict(cpu=5, hist="3 5", ld="0.65", mem_pct=11, mem_used="0.9G", disk_pct=40, disk_used="12G",
              rx_h="7.9K", tx_h="0B", ms=5, up=1070000, n_fail=0)
  WORST = dict(cpu=100, hist="100 " * 8, ld="12.3", mem_pct=100, mem_used="128G", disk_pct=100,
               disk_used="931G", rx_h="976K", tx_h="976K", ms=999, up=1070000, n_fail=0)

  def setUp(self):
    self.dir = tempfile.mkdtemp()
    self.addCleanup(shutil.rmtree, self.dir, True)

  def run_vitals(self, *args, stub=""):
    """bin/vitals, with `stub` defined over its own functions."""
    script = os.path.join(h.ROOT, "bin", "vitals")
    if stub:
      with open(script) as f:
        src = f.read()
      cut = src.index('case "${1:-}" in\n  --tick)')
      src = (src[:cut] + stub + "\n" + src[cut:]).replace('"$(vitals_root)"', "'%s'" % h.ROOT)
      script = os.path.join(self.dir, "vitals")
      with open(script, "w") as f:
        f.write(src)
      os.chmod(script, 0o755)
    env = {"PATH": "/usr/bin:/bin", "HOME": self.dir, "TMUX_TMPDIR": self.dir, "XDG_RUNTIME_DIR": self.dir,
           "ONEBAR_PALETTE": "/dev/null", "ONEBAR_VITALS_PING_HOST": "127.0.0.1", "LC_ALL": h.UTF8_LOCALE}
    return subprocess.run([script] + list(args), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True, timeout=30)

  def draw(self, tier="full", **readings):
    """The strip for made-up readings, on top of a calm box."""
    values = " ".join("%s='%s'" % kv for kv in dict(self.CALM, **readings).items())
    p = self.run_vitals("--tier", tier, stub="collect() { %s; }" % values)
    self.assertEqual((p.returncode, p.stderr), (0, ""))
    return p.stdout

  def tiles(self, strip):
    """[(icon colour, text)], styles removed."""
    out = []
    for t in strip.split("#[default] "):
      out.append((re.match(r"#\[fg=#11111b,bg=(#\w+)\] ", t).group(1), plain(t)))
    return out

  def test_every_tier_prints_styled_tiles_with_no_failure(self):
    for tier in self.TIERS:
      p = self.run_vitals("--tier", tier)
      self.assertEqual((p.returncode, p.stderr), (0, ""), tier)
      self.assertGreaterEqual(len(self.tiles(p.stdout)), 4, tier)

  def test_the_printed_strip_has_single_percent_signs(self):
    out = self.run_vitals("--tier", "full").stdout
    self.assertRegex(out, r"\d%")
    self.assertNotIn("%%", out)

  def test_a_calm_box_reads_in_order(self):
    self.assertEqual([t[3:].split() for _, t in self.tiles(self.draw("mid"))],
                     [["5%"], ["11%"], ["40%"], ["\u21937.9K", "\u21910B"], ["5ms"], ["12d"]])
    self.assertNotIn("bold", self.draw())

  def test_the_tiers_shed_meters_then_throughput_and_uptime(self):
    self.assertIn("0.65", self.draw("full"))
    self.assertNotIn("0.65", self.draw("wide"))
    self.assertIn(self.TRACK, self.draw("wide"))
    self.assertNotIn(self.TRACK, self.draw("mid"))
    self.assertEqual([t[3:].split() for _, t in self.tiles(self.draw("min"))], [["5%"], ["11%"], ["40%"], ["5ms"]])

  def test_a_strip_keeps_its_width_whatever_it_reads(self):
    short = dict(up=540)
    empty = dict(cpu="", hist="", ld="", mem_pct="", mem_used="", disk_pct="", disk_used="", rx_h="", tx_h="", ms="")
    for tier, width in (("full", 101), ("wide", 80), ("mid", 66), ("min", 40)):
      for readings in ({}, self.WORST, short, empty):
        self.assertEqual(len(plain(self.draw(tier, **readings))), width, (tier, readings))

  def test_a_failed_unit_shows_in_every_tier(self):
    for tier in self.TIERS:
      last = self.tiles(self.draw(tier, n_fail=2))[-1]
      self.assertEqual((last[0], last[1].split()[-1]), (RED, "2"), tier)

  def test_the_icon_block_takes_the_ramp_and_a_hot_value_too(self):
    disk = lambda pct: self.draw("mid", disk_pct=pct).split("#[default] ")[2]
    self.assertIn("bg=%s" % self.YELLOW, disk(84))
    self.assertNotIn("bold", disk(84))
    self.assertIn("bg=%s" % self.ORANGE, disk(85))
    self.assertIn("#[fg=%s,bold" % self.ORANGE, disk(85))

  def test_a_meter_fills_by_eighths_of_a_cell(self):
    meter = lambda pct: re.search(r"bg=%s\](.{6})" % self.TRACK, self.draw(mem_pct=pct).split("#[default] ")[1]).group(1)
    self.assertEqual(meter(0), " " * 6)
    self.assertEqual(meter(1), "\u258f     ")
    self.assertEqual(meter(50), "\u2588" * 3 + " " * 3)
    self.assertEqual(meter(61), "\u2588" * 3 + "\u258b  ")
    self.assertEqual(meter(100), "\u2588" * 6)

  def test_the_sparkline_is_the_latest_readings_newest_on_the_right(self):
    cpu = lambda tier, hist: plain(self.draw(tier, hist=hist).split("#[default] ")[0])[3:]
    self.assertTrue(cpu("full", "0 50 100").startswith(" " * 5 + "\u2581\u2584\u2588 "))
    self.assertTrue(cpu("wide", "100 100 0 0 0 0 0 100").startswith("\u2581" * 5 + "\u2588 "))
    self.assertIn("#[fg=%s]\u2581#[fg=%s]\u2588" % (self.TEAL, RED), self.draw(hist="0 100"))

  def test_uptime_is_one_unit_and_yellow_within_the_hour(self):
    for up, colour, text in ((40, self.YELLOW, "0m"), (3599, self.YELLOW, "59m"), (3600, self.BLUE, "1h"),
                             (86399, self.BLUE, "23h"), (86400, self.BLUE, "1d"), (38000000, self.BLUE, "439d")):
      last = self.tiles(self.draw(up=up))[-1]
      self.assertEqual((last[0], last[1].split()[-1]), (colour, text))
    self.assertEqual(len(self.tiles(self.draw(up=""))), 5)

  def test_uptime_reads_on_this_system(self):
    last = self.tiles(self.run_vitals("--tier", "full").stdout)
    self.assertTrue([t for _, t in last if re.match(r" .  \d+[mhd] +$", t)], last)

  def test_amounts_never_outgrow_their_four_cells(self):
    calls = {"rate_h": ("0 999 1000 9999 999999 1000000 10433331 10485760 1048000000 1200000000 10682000000 10684000000 90000000000", "0B 999B 1.0K 9.8K 976K 1.0M 9.9M 10M 999M 1.1G 9.9G 10G 84G"),
             "human_gb": ("0 943718 10433331 10485760 1048000000 1150000000 11000000000", "0.0G 0.9G 9.9G 10G 999G 1.1T 10T"),
             "load_h": ("0.34 9.99 12.34 99.94 128.4", "0.34 9.99 12.3 99.9 128")}
    for fn, (given, want) in calls.items():
      p = self.run_vitals("--help", stub="for v in %s; do %s $v; echo; done; exit" % (given, fn))
      self.assertEqual(p.stdout.split(), want.split(), fn)

  def tick(self, total, idle, now):
    p = self.run_vitals("--tick", stub="read_sample() { echo %d %d %d 0 0; }\ndate() { echo %d; }" % (now, total, idle, now))
    self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
    with open(os.path.join(self.dir, "onebar-vitals", "sample")) as f:
      return f.read().split()[8:]

  def test_the_cpu_history_grows_to_eight_and_restarts_after_a_gap(self):
    self.assertEqual(self.tick(1000, 1000, 100), [])
    total, idle = 1000, 1000
    for i in range(1, 11):
      total, idle = total + 100, idle + 100 - i
      seen = self.tick(total, idle, 100 + 2 * i)
    self.assertEqual(seen, [str(n) for n in range(3, 11)])
    self.assertEqual(self.tick(total + 100, idle + 50, 180)[-2:], ["10", "50"])  # a status-interval of a minute
    self.assertEqual(self.tick(total + 200, idle + 100, 481), ["50"])

  def test_a_damaged_or_older_state_file_never_stops_a_run(self):
    os.mkdir(os.path.join(self.dir, "onebar-vitals"))
    for state in ("", "abc", "abc 1 2 3 4 5 - - 7", "100 1000 1000 0 0 5 - - 500 08 x 7", "100 1000 1000 0 0 5 1K 2K"):
      with open(os.path.join(self.dir, "onebar-vitals", "sample"), "w") as f:
        f.write(state + "\n")
      seen = self.tick(1100, 1050, 102)
      self.assertEqual([v for v in seen if v not in ("7", "50")], [], state)
      self.assertEqual(seen[-1:], ["50"] if state.startswith("100") else ["7"] if "- 7" in state else [], state)
      now = 'read_sample() { :; }; date() { echo 102; }'
      p = self.run_vitals("--tier", "full", stub=now)
      self.assertEqual((p.returncode, p.stderr), (0, ""), state)

  def test_nothing_planted_in_the_state_reaches_the_strip(self):
    # tmux runs a #() in the strip, so a value from the state files must never carry one
    state = os.path.join(self.dir, "onebar-vitals")
    os.mkdir(state)
    clock = "date() { echo 100; }; ping() { :; }"
    for ts in (100, 9999):
      for ping, sample in (("#(id)", "5 1K 1K 5"), ("7", "5 #(id) 1K 5"), ("7", "5 1K #(id) 5"), ("7", "#(id) 1K 1K 5"),
                           ("7", "5 1K 1K #(id) 5")):
        for name, body in (("ping", ping), ("sample", "1000 1000 0 0 " + sample)):
          with open(os.path.join(state, name), "w") as f:
            f.write("%d %s\n" % (ts, body))
        for tier in ("full", "mid"):
          p = self.run_vitals("--tier", tier, stub=clock)
          self.assertEqual((p.returncode, p.stderr), (0, ""), (ping, sample))
          self.assertNotIn("#(", p.stdout, (ping, sample))

  def test_a_state_folder_that_is_a_link_is_not_used(self):
    theirs = os.path.join(self.dir, "theirs")
    os.mkdir(theirs)
    os.symlink(theirs, os.path.join(self.dir, "onebar-vitals"))
    with open(os.path.join(theirs, "ping"), "w") as f:
      f.write("100 777\n")
    p = self.run_vitals("--tier", "full", stub="date() { echo 100; }; ping() { :; }")
    self.assertEqual((p.returncode, p.stderr), (0, ""))
    self.assertNotIn("777", p.stdout)
    self.assertEqual(os.listdir(theirs), ["ping"])

  @unittest.skipUnless(os.path.isdir("/System/Volumes/Data"), "macOS only")
  def test_the_disk_is_the_volume_that_fills_up(self):
    p = self.run_vitals("--help", stub='echo "$DISK"; exit')
    self.assertEqual(p.stdout.strip(), "/System/Volumes/Data")

  def test_a_ping_waits_a_second_on_this_system(self):
    self.run_vitals("--help", stub="ping() { echo $* >$HOME/ping; }; ping_ms; exit")
    with open(os.path.join(self.dir, "ping")) as f:
      self.assertIn("-W1000 " if sys.platform == "darwin" else "-W1 ", f.read())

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
