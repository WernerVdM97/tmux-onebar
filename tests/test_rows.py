import os
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase, ACCENT, ON, S1, FG, BG, GREEN


class RowsBase(RenderBase):
  def status(self, sess="t"):
    return h.tmux("show", "-Av", "-t", "=%s:" % sess, "status")[1].strip()

  def rows(self):
    rc, out, err = self.onebar("rows")
    self.assertEqual((rc, err), (0, ""))

  def second_client(self, cols):
    c = h.Client(self.env, cols)
    self.addCleanup(c.close)
    return c

  def fmt(self, n):
    return self.expand(self.opt("status-format[%d]" % n))


class RowCountTest(RowsBase):
  def test_one_row_for_a_wide_client(self):
    self.tile("a", "icon=A\n")
    self.build(100)
    self.rows()
    self.assertEqual(self.status(), "on")

  def test_two_rows_for_a_narrow_client_under_stack(self):
    self.tile("a", "icon=A\n")
    self.build(62)
    self.rows()
    self.assertEqual(self.status(), "2")

  def test_the_threshold_is_narrow_cols(self):
    self.build(79)
    self.rows()
    self.assertEqual(self.status(), "2")
    h.tmux("set", "-g", "@onebar_narrow_cols", "70")
    self.rows()
    self.assertEqual(self.status(), "on")

  def test_shed_and_clip_never_add_a_row_for_wrapping(self):
    self.build(62)
    for mode in ("shed", "clip"):
      h.tmux("set", "-g", "@onebar_wrap", mode)
      self.rows()
      self.assertEqual(self.status(), "on", mode)
    h.tmux("set", "-g", "@onebar_wrap", "stack")
    self.rows()
    self.assertEqual(self.status(), "2")

  def test_a_top_tile_gets_the_extra_row_on_any_width(self):
    self.tile("v", "side=top\nicon=T\n")
    self.build(160)
    self.assertEqual(self.status(), "2")
    for mode in ("shed", "clip"):
      h.tmux("set", "-g", "@onebar_wrap", mode)
      self.rows()
      self.assertEqual(self.status(), "2", mode)

  def test_a_top_tile_that_is_switched_off_gives_the_row_back(self):
    self.tile("v", "side=top\nicon=T\n")
    self.build(160)
    h.tmux("set", "-g", "@onebar_v", "off")
    self.rows()
    self.assertEqual(self.status(), "on")
    h.tmux("set", "-g", "@onebar_v", "on")
    self.rows()
    self.assertEqual(self.status(), "2")

  def test_the_narrowest_client_of_a_session_decides(self):
    self.build(160)
    self.second_client(62)
    h.wait_for(lambda: " 62" in h.tmux("list-clients", "-F", "#{client_session} #{client_width}")[1])
    self.rows()
    h.wait_for(lambda: self.status() == "2")
    self.assertEqual(self.status(), "2")

  def test_a_session_whose_bar_is_off_stays_off(self):
    self.build(62)
    # a picker the attach hook started may still be running and write over the first try
    for _ in range(10):
      h.tmux("set", "-t", "t", "status", "off")
      time.sleep(0.5)
      if self.status() == "off":
        break
    self.rows()
    self.assertEqual(self.status(), "off")

  def test_other_sessions_are_judged_by_their_own_clients(self):
    self.build(160)
    h.tmux("new-session", "-d", "-s", "other", "-x", "100", "-y", "30")
    c = h.Client(self.env, 62, target="other")
    self.addCleanup(c.close)
    h.wait_for(lambda: "other 62" in h.tmux("list-clients", "-F", "#{client_session} #{client_width}")[1])
    self.rows()
    # the attach and resize hooks run the same picker in the background and may land in between
    h.wait_for(lambda: self.status("other") == "2")
    self.assertEqual((self.status("t"), self.status("other")), ("on", "2"),
                     h.tmux("list-clients", "-F", "#{client_name} #{client_session} #{client_width}")[1])

  def test_a_session_starting_with_an_underscore_is_left_alone(self):
    self.tile("strip", "side=top\nicon=T\n")
    self.build(62)
    h.tmux("new-session", "-d", "-s", "_peek", "-x", "100", "-y", "30")
    c = h.Client(self.env, 40, target="_peek")
    self.addCleanup(c.close)
    h.wait_for(lambda: "_peek 40" in h.tmux("list-clients", "-F", "#{client_session} #{client_width}")[1])
    self.rows()
    h.wait_for(lambda: self.status("t") == "2")
    self.assertEqual((self.status("t"), self.status("_peek")), ("2", "on"))

  def test_running_it_with_no_client_is_harmless(self):
    self.run_plugin()
    self.rows()

  def test_rebuild_picks_the_rows_too(self):
    self.build(62)
    h.tmux("set", "-t", "t", "status", "on")
    self.rebuild()
    self.assertEqual(self.status(), "2")


class HookTest(RowsBase):
  def test_the_four_hooks_are_registered_once_in_slot_10(self):
    self.build()
    hooks = h.tmux("show-hooks", "-g")[1]
    for name in ("client-resized", "client-attached", "client-detached", "client-session-changed"):
      lines = [ln for ln in hooks.splitlines() if ln.startswith(name + "[10]")]
      self.assertEqual(len(lines), 1, (name, hooks))
      self.assertIn("bin/onebar' rows", lines[0])
      self.assertIn(">/dev/null 2>&1; true", lines[0])
    self.run_plugin()
    self.assertEqual(h.tmux("show-hooks", "-g")[1], hooks)

  def test_other_hooks_in_other_slots_are_left_alone(self):
    h.tmux("set-hook", "-g", "client-resized[3]", "display-message mine")
    self.build()
    self.assertIn("client-resized[3] display-message mine", h.tmux("show-hooks", "-g")[1])

  def test_resizing_a_client_re_picks_the_rows(self):
    self.build(100)
    self.assertTrue(h.wait_for(lambda: self.status() == "on"))
    self.width(62)
    self.assertTrue(h.wait_for(lambda: self.status() == "2"), self.status())
    self.width(100)
    self.assertTrue(h.wait_for(lambda: self.status() == "on"), self.status())

  def test_attaching_a_narrow_client_re_picks_the_rows(self):
    self.run_plugin()
    self.attach(62)
    self.assertTrue(h.wait_for(lambda: self.status() == "2"), self.status())

  def test_the_hooks_never_re_query_the_tiles(self):
    self.tile("a", "icon=A\n")
    self.build(100)
    self.tile("late", "icon=L\n")
    self.width(62)
    h.wait_for(lambda: self.status() == "2")
    self.assertEqual(self.opt("@onebar__t_late"), "")
    self.assertNotIn(" L ", self.opt("@onebar_right"))

  def test_a_resize_does_not_loop(self):
    h.tmux("set-hook", "-g", "client-resized[11]",
           "run-shell -b 'echo r >> \"%s/resized.log\"'" % self.home)
    self.build(100)
    self.width(62)
    h.wait_for(lambda: self.status() == "2")
    time.sleep(1.5)
    with open(os.path.join(self.home, "resized.log")) as f:
      first = len(f.read().splitlines())
    time.sleep(2)
    with open(os.path.join(self.home, "resized.log")) as f:
      self.assertEqual(len(f.read().splitlines()), first)
    self.assertLessEqual(first, 4)


class WrapTest(RowsBase):
  def group(self, text):
    return " A " in text

  def setUp(self):
    super().setUp()
    self.tile("a", "icon=A\nplain=A\n")

  def test_stack_moves_the_group_to_row_two_below_the_threshold(self):
    self.build(100)
    self.assertTrue(self.group(self.expand("#{E:status-right}")))
    self.assertEqual(self.fmt(1), "")
    self.width(62)
    self.assertEqual(self.expand("#{E:status-right}"), "")
    self.assertTrue(self.group(self.fmt(1)), self.fmt(1))

  def test_stack_is_the_default_and_an_unknown_value_stacks(self):
    self.build(62)
    self.assertEqual(self.expand("#{E:status-right}"), "")
    h.tmux("set", "-g", "@onebar_wrap", "weird")
    self.assertEqual(self.expand("#{E:status-right}"), "")

  def test_shed_and_clip_keep_the_group_on_row_one_at_any_width(self):
    self.build(62)
    for mode in ("shed", "clip"):
      h.tmux("set", "-g", "@onebar_wrap", mode)
      self.assertTrue(self.group(self.expand("#{E:status-right}")), mode)
      self.assertEqual(self.fmt(1), "", mode)

  def test_the_narrow_row_is_right_aligned(self):
    self.build(62)
    self.assertTrue(self.opt("status-format[1]").count("#[align=right]") == 1)

  def test_the_wrap_option_is_live(self):
    self.build(62)
    self.assertEqual(self.expand("#{E:status-right}"), "")
    h.tmux("set", "-g", "@onebar_wrap", "shed")
    self.assertTrue(self.group(self.expand("#{E:status-right}")))


class MinColsTest(RowsBase):
  def setUp(self):
    super().setUp()
    self.tile("wide", "icon=W\nmin_cols=90\n")
    self.tile("any", "icon=N\n")

  def test_stack_hides_a_tile_below_its_own_min_cols(self):
    self.build(100)
    self.assertIn(" W ", self.right())
    self.width(89)
    self.assertNotIn(" W ", self.right())
    self.assertIn(" N ", self.right())

  def test_shed_hides_a_tile_below_its_own_min_cols(self):
    h.tmux("set", "-g", "@onebar_wrap", "shed")
    self.build(100)
    self.width(89)
    self.assertNotIn(" W ", self.right())
    self.assertIn(" N ", self.right())
    self.assertIn(" N ", self.expand("#{E:status-right}"))

  def test_clip_ignores_min_cols(self):
    h.tmux("set", "-g", "@onebar_wrap", "clip")
    self.build(100)
    self.width(70)
    self.assertIn(" W ", self.right())
    self.assertIn(" N ", self.right())


class MuteTest(RowsBase):
  def setUp(self):
    super().setUp()
    self.tile("a", "icon=\\xee\\x9d\\xa5\ncolor=green\ntext=hello\n")
    self.tile("lft", "side=left\nicon=L\ncolor=red\ntext=sess\n")
    self.build(100)
    self.pane_w1 = self.pane("w1")

  def mode(self, on, win="w0"):
    if on:
      h.tmux("copy-mode", "-t", self.pane(win))
    else:
      h.tmux("send-keys", "-t", self.pane(win), "-X", "cancel")

  def test_nothing_is_muted_outside_copy_mode(self):
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (BG, FG))
    self.assertIn("bg=%s" % GREEN, self.expand("#{E:status-right}"))

  def test_the_bar_goes_accent_with_on_accent_text_in_copy_mode(self):
    self.mode(True)
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (ACCENT, ON))
    self.mode(False)
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (BG, FG))

  def test_every_group_is_stripped_of_its_tile_colours(self):
    self.mode(True)
    for fmt in ("status-left", "status-right"):
      out = self.expand("#{E:%s}" % fmt)
      self.assertEqual(out.count("#["), 1, (fmt, out))
      self.assertTrue(out.startswith("#[fg=%s]" % ON), out)
    self.assertEqual(self.expand("#{E:status-right}"), "#[fg=%s]    hello " % ON)
    self.assertEqual(self.expand("#{E:status-left}"), "#[fg=%s] L  sess  " % ON)

  def test_the_top_strip_is_muted_too(self):
    self.tile("v", "side=top\nicon=T\ncolor=blue\ntext=vit\n")
    self.rebuild()
    self.mode(True)
    self.width(100)
    row0 = self.expand(self.opt("status-format[0]"))
    self.assertIn("T  vit", row0)
    self.assertNotIn("bg=", row0)

  def test_tabs_are_muted_and_the_current_one_stays_bold(self):
    self.mode(True)
    w1 = self.expand("#{E:window-status-format}")
    cur = self.expand("#{E:window-status-current-format}")
    self.assertEqual(w1, "#[fg=%s] 1  w1 " % ON)
    self.assertTrue(cur.startswith("#[fg=%s]#[bold]" % ON), cur)
    self.assertTrue(cur.endswith("#[nobold]"), cur)
    self.assertNotIn("bg=", cur)

  def test_a_provider_tab_is_muted_the_same_way(self):
    h.tmux("set", "-w", "-t", "t:w1", "@onebar_tab_icon", "purple:A")
    h.tmux("set", "-w", "-t", "t:w1", "@onebar_tab_note", "n")
    self.mode(True)
    out = self.expand("#{E:window-status-format}")
    self.assertEqual(out, "#[fg=%s] 1  A w1 n " % ON)

  def test_only_the_current_windows_mode_counts(self):
    self.mode(True, "w2")
    for win in ("w0", "w1", "w2"):
      self.assertEqual(self.expand("#{E:status-style}", win), "bg=%s,fg=%s" % (BG, FG))
    h.tmux("select-window", "-t", "t:w2")
    for win in ("w0", "w1", "w2"):
      self.assertEqual(self.expand("#{E:status-style}", win), "bg=%s,fg=%s" % (ACCENT, ON))

  def test_the_option_turns_muting_off(self):
    h.tmux("set", "-g", "@onebar_copy_mute", "off")
    self.mode(True)
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (BG, FG))
    self.assertIn("bg=%s" % GREEN, self.expand("#{E:status-right}"))
    h.tmux("set", "-g", "@onebar_copy_mute", "on")
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (ACCENT, ON))

  def test_a_rebuild_in_copy_mode_changes_nothing_visible(self):
    self.mode(True)
    before = self.expand("#{E:status-right}")
    self.rebuild()
    self.assertEqual(self.expand("#{E:status-right}"), before)

  def test_a_hidden_tile_stays_hidden_when_muted(self):
    self.tile("c", "icon=C\nwhen=#{@never}\n")
    self.rebuild()
    self.mode(True)
    self.assertNotIn("C", self.expand("#{E:status-right}"))


class MutedNarrowTest(RowsBase):
  def test_the_stacked_row_is_muted_and_keeps_its_spaces(self):
    self.tile("a", "icon=A\nplain=A\ncolor=green\ntext=hello\n")
    self.build(62)
    h.tmux("copy-mode", "-t", self.pane("w0"))
    row1 = self.expand(self.opt("status-format[1]"))
    self.assertEqual(row1, "#[align=right]#[fg=%s]  A  hello " % ON)


class TopRowTest(RowsBase):
  def setUp(self):
    super().setUp()
    self.tile("strip", "side=top\nicon=V\ncolor=blue\ntext=load\n")
    self.tile("a", "icon=A\nplain=A\n")

  def test_the_captured_main_is_tmuxs_own_and_row_zero_carries_the_strip_when_wide(self):
    self.build(160)
    main = self.opt("@onebar__fmt_main")
    self.assertIn("#{T;=/#{status-left-length}:status-left}", main)
    self.assertNotIn("@onebar_top", main)
    self.assertIn(main, self.opt("status-format[0]"))
    self.assertEqual(self.status(), "2")

  def test_wide_row_zero_is_the_strip_and_row_one_the_bar(self):
    self.build(160)
    self.assertIn("load", self.fmt(0))
    self.assertNotIn("window-status", self.fmt(0))
    self.assertIn("#{W:", self.opt("status-format[1]"))

  def test_a_narrow_client_keeps_the_bar_on_row_zero_and_the_group_on_row_one(self):
    self.build(62)
    self.assertNotIn("load", self.fmt(0))
    self.assertIn(" A ", self.fmt(1))
    self.assertEqual(self.status(), "2")

  def test_without_a_top_tile_a_wide_client_has_one_row(self):
    os.unlink(os.path.join(self.tiles_dir, "strip.tile"))
    self.build(160)
    self.assertEqual(self.status(), "on")
    self.assertEqual(self.fmt(1), "")

  def test_the_strip_is_muted_in_copy_mode(self):
    self.build(160)
    h.tmux("copy-mode", "-t", self.pane("w0"))
    row0 = self.expand(self.opt("status-format[0]"))
    self.assertIn("V  load", row0)
    self.assertNotIn("bg=", row0)

  def test_switching_the_tile_off_and_on_moves_the_rows(self):
    self.build(160)
    h.tmux("set", "-g", "@onebar_strip", "off")
    self.rows()
    self.assertEqual(self.status(), "on")
    self.assertIn("#{W:", self.opt("status-format[0]"))


class PillTest(RowsBase):
  """The swarmdeck-style tile: a glyph block until the client is narrow, then the plain word."""

  def setUp(self):
    super().setUp()
    self.tile("pill", "icon=\\xee\\x9d\\xa5\nplain=pl\ncolor=yellow\nstate=#{@pill_state}\n"
              "text=#{@pill_text}\n")

  def test_hidden_until_a_state_is_published(self):
    self.build(100)
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@pill_state", "waiting")
    h.tmux("set", "-g", "@pill_text", "1")
    self.assertIn("", self.right())

  def test_wide_group_shows_the_glyph_and_the_narrow_row_the_word(self):
    h.tmux("set", "-g", "@pill_state", "waiting")
    h.tmux("set", "-g", "@pill_text", "1")
    self.build(100)
    self.assertIn("", self.right())
    self.assertNotIn("", self.narrow())
    self.assertIn(" pl ", self.narrow())
    self.assertIn(" 1 ", self.narrow())

  def test_the_pill_leads_the_group_with_one_space(self):
    h.tmux("set", "-g", "@pill_state", "waiting")
    h.tmux("set", "-g", "@pill_text", "1")
    self.tile("other", "rank=100\nicon=O\n")
    self.build(100)
    self.assertTrue(self.right().startswith(" #["))
    self.assertNotIn("  #[", self.right())

  def test_stacked_at_62_the_pill_is_on_row_one_in_plain(self):
    h.tmux("set", "-g", "@pill_state", "waiting")
    h.tmux("set", "-g", "@pill_text", "1")
    self.build(62)
    self.assertEqual(self.expand("#{E:status-right}"), "")
    row1 = self.fmt(1)
    self.assertIn(" pl ", row1)
    self.assertNotIn("", row1)


if __name__ == "__main__":
  unittest.main()
