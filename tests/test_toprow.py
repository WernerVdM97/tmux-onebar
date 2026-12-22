import os
import unittest

from tests import tmuxharness as h
from tests.test_render import RenderBase

BG, TEXT_BG = "#181825", "#313244"


class RealBundledBase(RenderBase):
  """The real tiles/ folder, which the rest of the suite hides behind an empty one."""

  bundled = True

  def status(self, sess="t"):
    return h.tmux("show", "-Av", "-t", "=%s:" % sess, "status")[1].strip()

  def fmt(self, n):
    return self.expand(self.opt("status-format[%d]" % n))

  def rows(self):
    self.assertEqual(self.onebar("rows")[0], 0)


class EmptyTopRowTest(RealBundledBase):
  def test_vitals_off_leaves_one_row_and_the_bar_on_row_zero(self):
    self.build(160)
    self.assertEqual(self.opt("@onebar_vitals"), "off")
    self.assertEqual(self.status(), "on")
    row0 = self.fmt(0)
    self.assertIn("1 ", row0)
    self.assertIn("w1", row0)
    self.assertIn("#[", self.opt("status-format[0]"))
    self.assertIn("#{W:", self.opt("status-format[0]"))

  def test_the_bar_is_drawn_at_every_width_with_the_bundled_tiles(self):
    self.build(160)
    for cols in (160, 100, 80, 79, 62):
      self.width(cols)
      self.assertIn("w1", self.fmt(0), cols)

  def test_a_stale_row_count_never_hides_the_bar(self):
    self.build(160)
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.assertEqual(self.status(), "on")
    self.assertIn("w1", self.fmt(0))

  def test_turning_vitals_on_makes_the_second_row_and_off_gives_it_back(self):
    h.tmux("set-environment", "-g", "ONEBAR_VITALS_PING_HOST", "127.0.0.1")
    self.build(160)
    h.tmux("set", "-g", "@onebar_vitals", "on")
    self.rows()
    self.assertEqual(self.status(), "2")
    self.assertNotIn("w1", self.fmt(0))
    self.assertIn("w1", self.fmt(1))
    h.tmux("set", "-g", "@onebar_vitals", "off")
    self.rows()
    self.assertEqual(self.status(), "on")
    self.assertIn("w1", self.fmt(0))

  def test_a_top_tile_hidden_by_its_when_gives_no_row(self):
    self.tile("strip", "side=top\nicon=T\nwhen=#{@never}\n")
    self.build(160)
    self.assertEqual(self.status(), "on")
    self.assertIn("w1", self.fmt(0))
    h.tmux("set", "-g", "@never", "1")
    self.rows()
    self.assertEqual(self.status(), "2")

  def test_a_when_with_a_job_counts_as_visible(self):
    self.tile("strip", "side=top\nicon=T\nwhen=#(true)\n")
    self.build(160)
    self.assertEqual(self.status(), "2")


class TopRightTest(RealBundledBase):
  def setUp(self):
    super().setUp()
    self.tile("lead", "side=top\nrank=10\nicon=L\ntext=lead\n")
    self.tile("ra", "side=top-right\nrank=10\nicon=A\nplain=a\ntext=ra\n")
    self.tile("rb", "side=top-right\nrank=20\nicon=B\nplain=b\ntext=rb\n")
    self.tile("host", "side=right\nrank=90\nicon=H\nplain=h\ntext=hh\n")

  def test_the_side_is_accepted(self):
    self.build(160)
    rc, out, err = self.onebar("doctor")
    self.assertIn("0 skipped", out)

  def test_wide_row_zero_has_the_left_part_then_the_right_aligned_tiles(self):
    self.build(160)
    self.assertEqual(self.status(), "2")
    fmt = self.opt("status-format[0]")
    self.assertIn("#[align=right]", fmt)
    row0 = self.fmt(0)
    self.assertLess(row0.index(" lead "), row0.index(" ra "))
    self.assertLess(row0.index(" ra "), row0.index(" rb "))
    self.assertEqual(self.expand("#{E:@onebar_top}").count(" lead "), 1)
    self.assertNotIn(" ra ", self.expand("#{E:@onebar_top}"))

  def test_a_higher_rank_sits_nearer_the_right_edge(self):
    self.build(160)
    self.assertLess(self.expand("#{E:@onebar_top_right}").index(" ra "),
                    self.expand("#{E:@onebar_top_right}").index(" rb "))

  def test_wide_the_bar_row_keeps_only_the_right_tiles(self):
    self.build(160)
    row1 = self.fmt(1)
    self.assertIn(" hh ", row1)
    self.assertNotIn(" ra ", row1)
    self.assertIn("w1", row1)

  def test_below_the_threshold_they_stack_with_the_right_group_in_rank_order(self):
    self.build(62)
    self.assertEqual(self.status(), "2")
    row0, row1 = self.fmt(0), self.fmt(1)
    self.assertIn("w1", row0)
    self.assertNotIn(" lead ", row0 + row1)
    # plain forms, ranks 10, 20, 90
    self.assertEqual([row1.index(x) for x in (" a ", " b ", " h ")],
                     sorted(row1.index(x) for x in (" a ", " b ", " h ")))
    self.assertNotIn(" A ", row1)  # spaced: the host name is in this row too

  def test_shed_puts_them_on_row_zero_status_right_and_clip_too(self):
    for mode in ("shed", "clip"):
      h.tmux("set", "-g", "@onebar_wrap", mode)
      self.build(62)
      right = self.expand("#{E:status-right}")
      self.assertIn(" ra ", right, mode)
      self.assertIn(" hh ", right, mode)
      self.assertEqual(self.fmt(1), "", mode)

  def test_shed_hides_a_top_right_tile_below_its_min_cols(self):
    self.tile("ra", "side=top-right\nrank=10\nicon=A\ntext=ra\nmin_cols=70\n")
    h.tmux("set", "-g", "@onebar_wrap", "shed")
    self.build(62)
    self.assertNotIn(" ra ", self.expand("#{E:status-right}"))

  def test_top_still_means_the_left_part_with_a_higher_rank_further_left(self):
    self.tile("lead2", "side=top\nrank=20\nicon=M\ntext=mm\n")
    self.build(160)
    top = self.expand("#{E:@onebar_top}")
    self.assertLess(top.index(" mm "), top.index(" lead "))

  def test_only_top_right_tiles_still_make_the_row(self):
    for n in ("lead",):
      os.unlink(os.path.join(self.tiles_dir, n + ".tile"))
    self.build(160)
    self.assertEqual(self.status(), "2")
    self.assertIn(" ra ", self.fmt(0))

  def test_the_side_can_be_set_by_override(self):
    h.tmux("set", "-g", "@onebar_host_side", "top-right")
    self.build(160)
    self.assertIn(" hh ", self.fmt(0))
    self.assertNotIn(" hh ", self.fmt(1))

  def test_a_job_of_a_top_right_tile_still_runs_when_stacked(self):
    self.stub("tick", 'echo ran >> "$HOME/tick.log"')
    self.tile("ra", "side=top-right\nrank=10\nicon=A\njob=tick\nevery=100\n")
    self.build(62)
    self.assertTrue(h.wait_for(lambda: os.path.exists(os.path.join(self.home, "tick.log"))))

  def test_muted_in_copy_mode_on_both_halves(self):
    self.build(160)
    h.tmux("copy-mode", "-t", self.pane("w0"))
    row0 = self.fmt(0)
    self.assertNotIn("bg=", row0)
    self.assertIn(" lead ", row0)
    self.assertIn(" rb ", row0)


class SurfaceColourTest(RealBundledBase):
  def setUp(self):
    super().setUp()
    self.tile("demo", "icon=D\ncolor=green\ntext=hello\n")
    self.note = None

  def test_the_defaults_are_bg_sunk_and_surface_1(self):
    self.build(100)
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=#cdd6f4" % BG)
    self.assertIn("bg=%s] hello" % TEXT_BG, self.right())
    self.assertIn("bg=%s" % TEXT_BG, self.expand("#{E:window-status-format}"))
    self.assertIn("bg=%s" % BG, self.expand("#{E:window-status-current-format}", "w1"))

  def test_a_role_a_hue_or_hex_each_work(self):
    for value, hexv in (("on_accent", "#11111b"), ("purple", "#cba6f7"), ("#112233", "#112233")):
      h.tmux("set", "-g", "@onebar_strip_bg", value)
      h.tmux("set", "-g", "@onebar_text_bg", value)
      self.build(100)
      self.rebuild()
      self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=#cdd6f4" % hexv, value)
      self.assertIn("bg=%s] hello" % hexv, self.right(), value)

  def test_the_strip_colour_reaches_the_active_tab_and_the_text_colour_the_blocks(self):
    h.tmux("set", "-g", "@onebar_strip_bg", "#010203")
    h.tmux("set", "-g", "@onebar_text_bg", "#040506")
    self.build(100)
    cur = self.expand("#{E:window-status-current-format}", "w1")
    self.assertIn("#[bg=#010203]", cur)
    self.assertIn("bg=#040506", self.expand("#{E:window-status-format}"))
    self.assertIn("bg=#040506] t ", self.left())

  def test_the_tab_body_follows_the_text_colour_unless_tab_bg_is_set(self):
    h.tmux("set", "-g", "@onebar_text_bg", "#040506")
    self.build(100)
    self.assertIn("#[bg=#040506]", self.expand("#{E:window-status-format}"))
    h.tmux("set", "-g", "@onebar_tab_bg", "surface_1")
    self.rebuild()
    self.assertIn("#[bg=%s]" % TEXT_BG, self.expand("#{E:window-status-format}"))
    self.assertIn("bg=#040506] hello", self.right())

  def test_the_top_row_blocks_use_them_too(self):
    self.tile("strip", "side=top\nicon=T\ntext=vit\n")
    h.tmux("set", "-g", "@onebar_text_bg", "#040506")
    self.build(160)
    self.assertIn("bg=#040506] vit", self.top())

  def test_a_bad_value_falls_back_and_doctor_says_so(self):
    h.tmux("set", "-g", "@onebar_strip_bg", "nonsense")
    self.build(100)
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=#cdd6f4" % BG)
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    self.assertIn("@onebar_strip_bg: 'nonsense' is not a hue, a role or #rrggbb", out)

  def test_the_palette_decides_a_role_name(self):
    path = self.write("p.env", "surface_1=#0a0b0c\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    h.tmux("set", "-g", "@onebar_text_bg", "surface_1")
    self.build(100)
    self.assertIn("bg=#0a0b0c] hello", self.right())


class MinColsOverrideTest(RealBundledBase):
  def test_min_cols_keeps_a_top_right_tile_off_the_stacked_row(self):
    self.tile("ra", "side=top-right\nicon=A\nplain=a\ntext=ra\n")
    h.tmux("set", "-g", "@onebar_ra_min_cols", "80")
    self.build(160)
    self.assertIn(" ra ", self.fmt(0))
    self.width(62)
    self.assertNotIn(" a ", self.fmt(1))
    self.assertNotIn(" ra ", self.fmt(0) + self.fmt(1))


if __name__ == "__main__":
  unittest.main()
