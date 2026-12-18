import os
import subprocess
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase

BASH = "/bin/bash"


def bash(script):
  p = subprocess.run([BASH, "-c", '. "%s/lib/jobs.sh"; %s' % (h.ROOT, script)],
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     universal_newlines=True, timeout=30)
  return p.returncode, p.stdout, p.stderr


class GuardStringTest(unittest.TestCase):
  def guard(self, name="demo", job="swd tick", every=10):
    rc, out, err = bash("jb_guard '%s' '%s' %s; printf '%%s' \"$REPLY\"" % (name, job, every))
    self.assertEqual(rc, 0, err)
    return out

  def test_one_hash_paren_job_with_the_stamp_and_interval(self):
    g = self.guard("my-tile", "swd tick", 30)
    self.assertTrue(g.startswith("#(") and g.endswith("; true)"), g)
    self.assertIn("@onebar_job_my-tile_at", g)
    self.assertIn("[ $d -ge 30 ]", g)
    self.assertIn("{ swd tick; } >/dev/null 2>&1", g)

  def test_the_clock_is_escaped_for_strftime(self):
    g = self.guard()
    self.assertIn("date +%%s", g)
    self.assertNotIn("date +%s", g.replace("date +%%s", ""))

  def test_a_clock_stepped_back_runs_too(self):
    self.assertIn("[ $d -lt 0 ]", self.guard())

  def test_the_guard_writes_only_its_stamp_and_never_refreshes(self):
    g = self.guard()
    self.assertEqual(g.count("tmux set"), 2)
    self.assertNotIn("refresh", g)
    self.assertIn("tmux set -g @onebar_job_demo_at $n", g)
    self.assertIn("tmux set -gu @onebar_job_demo_at;", g)

  def test_a_run_whose_tile_is_gone_takes_its_stamp_back_and_skips_the_job(self):
    g = self.guard()
    self.assertIn("m=$(tmux show -gqv @onebar__j_demo)", g)
    self.assertLess(g.index("tmux set -g @onebar_job_demo_at"), g.index("@onebar__j_demo"))
    self.assertLess(g.index("@onebar__j_demo"), g.index("{ swd tick; }"))
    self.assertNotIn("#", g[2:].replace("%%", ""))

  def test_the_parentheses_balance_so_tmux_finds_the_end(self):
    g = self.guard()
    self.assertEqual(g.count("("), g.count(")"))


class ForeignScanTest(unittest.TestCase):
  def scan(self, text):
    p = subprocess.run([BASH, "-c", '. "%s/lib/jobs.sh"; jb_foreign "$T"; printf "%%s" "$REPLY"' % h.ROOT],
                       env=dict(os.environ, T=text), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    self.assertEqual(p.returncode, 0, p.stderr)
    return [ln for ln in p.stdout.split("\n") if ln]

  def test_none(self):
    self.assertEqual(self.scan("#{E:@onebar_right} plain"), [])

  def test_one(self):
    self.assertEqual(self.scan("a #(echo hi) b"), ["#(echo hi)"])

  def test_several_in_order(self):
    self.assertEqual(self.scan("#(one)x#(two)"), ["#(one)", "#(two)"])

  def test_nested_command_substitution_and_arithmetic_stay_whole(self):
    job = "#(n=$(date +%%s) && d=$((n - ${l:-0})) && { [ $d -ge 10 ]; } && x; true)"
    self.assertEqual(self.scan("pre" + job + "post"), [job])

  def test_duplicates_are_dropped(self):
    self.assertEqual(self.scan("#(a)#(b)#(a)"), ["#(a)", "#(b)"])

  def test_an_unbalanced_one_is_ignored(self):
    self.assertEqual(self.scan("#(ok) #(broken"), ["#(ok)"])

  def test_a_job_inside_a_conditional(self):
    self.assertEqual(self.scan("#{?x,#(job),}"), ["#(job)"])


class JobBase(RenderBase):
  def setUp(self):
    super().setUp()
    # like swarmdeck's tick, a publishing job ends by refreshing every client
    self.stub("tick", 'printf "tick\\n" >> "$HOME/tick.log"\n'
              "tmux list-clients -F '#{client_name}' | while read -r c; do\n"
              '  tmux refresh-client -S -t "$c"\n'
              "done")

  def ran(self, log="tick.log"):
    try:
      with open(os.path.join(self.home, log)) as f:
        return f.read().splitlines()
    except OSError:
      return []

  def ticks(self):
    return self.ran().count("tick")

  def refresh_until(self, fn, timeout=10, step=0.2):
    def attempt():
      h.tmux("refresh-client", "-S", "-t", self.cname)
      return fn()
    return h.wait_for(attempt, timeout=timeout, step=step)


class JobTest(JobBase):
  def test_status_right_carries_the_job_outside_the_width_switch(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    sr = self.opt("status-right")
    self.assertTrue(sr.startswith("#{?#{!=:#{@onebar_poller},off},#{E:@onebar__j_poller},}"), sr)
    self.assertIn("#{E:@onebar_right}", sr)
    self.assertLess(sr.index("@onebar__j_poller"), sr.index("client_width"))
    self.assertIn("@onebar_job_poller_at", self.opt("@onebar__j_poller"))

  def test_a_tile_without_a_job_has_none(self):
    self.tile("plain", "icon=\\x41\n")
    self.build()
    self.assertNotIn("@onebar__j_", self.opt("status-right"))
    self.assertEqual(self.opt("@onebar__j_plain"), "")

  def test_runs_once_per_interval_under_a_refresh_storm(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")
    for _ in range(15):
      h.tmux("refresh-client", "-S", "-t", self.cname)
      time.sleep(0.05)
    time.sleep(1)
    self.assertEqual(self.ticks(), 1, self.ran())

  def test_a_publishing_job_does_not_trigger_itself(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")
    time.sleep(4)
    self.assertEqual(self.ticks(), 1, self.ran())

  def test_it_runs_again_once_the_stamp_is_old(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")
    h.tmux("set", "-g", "@onebar_job_poller_at", "0")
    self.assertTrue(self.refresh_until(lambda: self.ticks() >= 2), self.ran())
    time.sleep(1)
    self.assertEqual(self.ticks(), 2, self.ran())

  def test_the_command_string_is_stable_across_draws(self):
    self.stub("date", 'echo "$*" >> "$HOME/date.log"\nexec /bin/date "$@"')
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")
    with open(os.path.join(self.home, "date.log")) as f:
      args = f.read().split()
    self.assertIn("+%s", args)
    self.assertEqual([a for a in args if a.startswith("+") and a[1:].isdigit()], [])

  def test_it_runs_when_the_clock_stepped_back(self):
    now = 2000000000
    self.stub("date", "echo %d" % now)
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")

    def again():
      if self.ticks() >= 2:
        return True
      h.tmux("set", "-g", "@onebar_job_poller_at", str(now + 1000))
      h.tmux("refresh-client", "-S", "-t", self.cname)
      return False

    self.assertTrue(h.wait_for(again, timeout=15, step=0.5), self.ran())
    self.assertEqual(self.opt("@onebar_job_poller_at"), str(now))

  def test_a_narrow_client_runs_it_too(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build(62)
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")

  def test_a_job_with_operators_is_grouped(self):
    self.tile("poller", "icon=\\x41\njob=false || echo ok >> \"$HOME/ok.log\"; echo two >> \"$HOME/ok.log\"\nevery=10\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: self.ran("ok.log") == ["ok", "two"]), self.ran("ok.log"))

  def test_the_job_writes_no_option_but_its_stamp(self):
    self.stub("quiet", 'echo ran >> "$HOME/quiet.log"')
    self.tile("poller", "icon=\\x41\njob=quiet\nevery=10\n")
    self.run_plugin()
    # no client yet, so nothing has drawn and the job has not run
    before = set(l.split(" ", 1)[0] for l in h.tmux("show", "-g")[1].splitlines())
    self.attach(100)
    self.assertTrue(h.wait_for(lambda: self.ran("quiet.log")), "job never ran")
    after = set(l.split(" ", 1)[0] for l in h.tmux("show", "-g")[1].splitlines())
    self.assertEqual(after - before, {"@onebar_job_poller_at"})

  def test_tiles_keep_their_own_stamps_and_intervals(self):
    self.stub("one", 'echo one >> "$HOME/j.log"')
    self.stub("two", 'echo two >> "$HOME/j.log"')
    self.tile("a", "icon=\\x41\njob=one\nevery=1000\n")
    self.tile("b", "icon=\\x42\njob=two\nevery=1\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: set(self.ran("j.log")) == {"one", "two"}))
    time.sleep(1.2)
    self.assertTrue(self.refresh_until(lambda: self.ran("j.log").count("two") >= 2))
    self.assertEqual(self.ran("j.log").count("one"), 1)
    self.assertNotEqual(self.opt("@onebar_job_a_at"), "")
    self.assertNotEqual(self.opt("@onebar_job_b_at"), "")

  def test_a_hyphenated_tile_name(self):
    self.tile("my-tile", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: self.ticks()), "job never ran")
    self.assertNotEqual(self.opt("@onebar_job_my-tile_at"), "")

  def test_the_interval_can_be_overridden_by_an_option(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=1000\n")
    h.tmux("set", "-g", "@onebar_poller_every", "5")
    self.build()
    self.assertIn("[ $d -ge 5 ]", self.opt("@onebar__j_poller"))

  def test_the_toggle_stops_the_job(self):
    h.tmux("set", "-g", "@onebar_poller", "off")
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    time.sleep(1.5)
    h.tmux("refresh-client", "-S", "-t", self.cname)
    time.sleep(0.5)
    self.assertEqual(self.ticks(), 0)
    self.assertEqual(self.opt("@onebar_job_poller_at"), "")
    h.tmux("set", "-g", "@onebar_poller", "on")
    self.assertTrue(self.refresh_until(lambda: self.ticks() >= 1), self.ran())

  def test_a_skipped_tile_runs_no_job(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\ncolor=nope\n")
    self.build()
    time.sleep(1)
    self.assertEqual(self.ticks(), 0)
    self.assertNotIn("poller", self.opt("status-right"))

  def test_a_removed_tile_leaves_no_stamp_or_job_behind(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: self.opt("@onebar_job_poller_at")))
    os.unlink(os.path.join(self.tiles_dir, "poller.tile"))
    self.rebuild()
    shown = h.tmux("show", "-g")[1]
    self.assertNotIn("@onebar_job_poller_at", shown)
    self.assertNotIn("@onebar__j_poller", shown)
    self.assertNotIn("poller", self.opt("status-right"))

  def test_a_state_published_by_the_job_shows_the_tile(self):
    # the swarmdeck pattern: the tile is hidden until its job publishes the state
    self.stub("pub", 'tmux set -g @pub_state up')
    self.tile("poller", "icon=\\x41\nstate=#{@pub_state}\njob=pub\nevery=10\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: self.opt("@pub_state") == "up"), "state never published")
    self.assertIn(" A ", self.right())


class ForeignJobTest(JobBase):
  CONTINUUM = '#(echo save >> "$HOME/continuum.log"; true)'
  SWD_TICK = ('#(command -v swd >/dev/null 2>&1 && n=$(date +%%s) && l=$(tmux show -gqv @swd_tick_at) '
              '&& d=$((n - ${l:-0})) && { [ $d -ge 10 ] || [ $d -lt 0 ]; } && tmux set -g @swd_tick_at $n '
              '&& swd tick >/dev/null 2>&1; true)')

  def occurrences(self, text, piece):
    return text.count(piece)

  def test_a_continuum_style_job_survives_two_rebuilds_without_duplicates(self):
    h.tmux("set", "-g", "status-right", "%H:%M " + self.CONTINUUM)
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    self.rebuild()
    self.rebuild()
    sr = self.opt("status-right")
    self.assertEqual(self.occurrences(sr, self.CONTINUUM), 1, sr)
    self.assertTrue(sr.endswith(self.CONTINUUM), sr)

  def test_the_foreign_job_still_runs(self):
    h.tmux("set", "-g", "status-right", self.CONTINUUM)
    self.build()
    self.assertTrue(h.wait_for(lambda: self.ran("continuum.log")), "foreign job never ran")

  def test_swarmdecks_fallback_tick_survives_as_one_piece(self):
    h.tmux("set", "-g", "status-right", "#{E:status-left}" + self.SWD_TICK)
    self.build()
    self.rebuild()
    sr = self.opt("status-right")
    self.assertEqual(self.occurrences(sr, self.SWD_TICK), 1, sr)

  def test_two_foreign_jobs_keep_their_order(self):
    h.tmux("set", "-g", "status-right", self.CONTINUUM + " x " + self.SWD_TICK)
    self.build()
    self.rebuild()
    sr = self.opt("status-right")
    self.assertLess(sr.index(self.CONTINUUM), sr.index(self.SWD_TICK))
    self.assertEqual(self.occurrences(sr, self.CONTINUUM), 1)
    self.assertEqual(self.occurrences(sr, self.SWD_TICK), 1)

  def test_a_foreign_job_added_after_the_first_load_is_kept_on_the_next_rebuild(self):
    self.build()
    h.tmux("set", "-ag", "status-right", self.CONTINUUM)
    self.rebuild()
    self.rebuild()
    self.assertEqual(self.occurrences(self.opt("status-right"), self.CONTINUUM), 1)

  def test_our_own_jobs_are_never_mistaken_for_foreign_ones(self):
    self.tile("poller", "icon=\\x41\njob=tick\nevery=10\n")
    self.build()
    for _ in range(3):
      self.rebuild()
    self.assertEqual(self.opt("status-right").count("#("), 0)
    self.assertEqual(self.opt("@onebar__j_poller").count("#("), 1)

  def test_the_foreign_job_sits_after_the_group_so_a_narrow_client_still_runs_it(self):
    h.tmux("set", "-g", "status-right", self.CONTINUUM)
    self.build(62)
    self.assertTrue(h.wait_for(lambda: self.ran("continuum.log")), "foreign job never ran")

  SWARMDECK = os.path.join(h.REAL_HOME, "projects", "swarmdeck", "swarmdeck.tmux")

  @unittest.skipUnless(os.path.exists(SWARMDECK), "swarmdeck checkout not present")
  def test_the_real_swarmdeck_fallback_tick_survives_onebar_loading_after_it(self):
    self.stub("swd", "exit 0")
    rc, out, err = h.tmux("run-shell", self.SWARMDECK)
    self.assertEqual(rc, 0, err)
    before = self.opt("status-right")
    if "#(" not in before:
      self.skipTest("this swarmdeck version adds no fallback tick")
    self.build()
    self.rebuild()
    after = self.opt("status-right")
    self.assertEqual(after.count("#("), before.count("#("), (before, after))
    self.assertIn("swd tick", after)


if __name__ == "__main__":
  unittest.main()
