import os
import unittest

from tests import tmuxharness as h

ON, FG, S1, BG = "#11111b", "#cdd6f4", "#313244", "#181825"
GREEN, BLUE, RED, YELLOW = "#a6e3a1", "#89b4fa", "#f38ba8", "#f9e2af"
ACCENT = "#fab387"
GLYPH = "\ue765"


def block(color, icon, text):
  out = ""
  if icon:
    out += "#[fg=%s,bg=%s] %s " % (ON, color, icon)
  if text:
    out += "#[fg=%s,bg=%s] %s " % (FG, S1, text)
  return out + "#[default]"


class RenderBase(h.ServerBase):
  load = False

  def setUp(self):
    super().setUp()
    self.tiles_dir = os.path.join(self.home, ".config", "onebar", "tiles")

  def tile(self, name, body, where=None):
    path = os.path.join(where or self.tiles_dir, name + ".tile")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
      f.write("tile=1\n" + body)

  def build(self, cols=100):
    """Load the plugin (which rebuilds) and attach."""
    self.run_plugin()
    if self.client is None:
      self.attach(cols)
    return self

  def rebuild(self):
    rc, out, err = self.onebar("rebuild")
    self.assertEqual((rc, err), (0, ""))

  def right(self):
    return self.expand("#{E:@onebar_right}")

  def left(self):
    return self.expand("#{E:@onebar_left}")

  def top(self):
    return self.expand("#{E:@onebar_top}")

  def narrow(self):
    return self.expand("#{E:@onebar_right_narrow}")


class ShapeTest(RenderBase):
  def test_icon_block_then_text_block_in_square_cells(self):
    self.tile("demo", "side=right\nicon=\\xee\\x9d\\xa5\ncolor=green\ntext=hello\n")
    self.build()
    self.assertEqual(self.right(), " " + block(GREEN, GLYPH, "hello"))

  def test_the_strip_is_bg_sunk_and_the_bar_text_is_fg(self):
    self.build()
    self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (BG, FG))

  def test_status_left_and_right_read_the_groups(self):
    self.build()
    self.assertIn("#{E:@onebar_left}", self.opt("status-left"))
    self.assertIn("#{E:@onebar_right}", self.opt("status-right"))

  def test_an_icon_only_tile(self):
    self.tile("demo", "icon=\\x41\ncolor=blue\n")
    self.build()
    self.assertEqual(self.right(), " " + block(BLUE, "A", ""))

  def test_a_bare_tile_draws_its_own_blocks(self):
    body = "bare=1\nicon=X\ncolor=green\ntext=#[fg=@on_accent,bg=@color] a #[default] #[bg=@red] b \n"
    self.tile("demo", body)
    self.build()
    want = " #[fg=%s,bg=%s] a #[default] #[bg=%s] b#[default]" % (ON, GREEN, RED)
    self.assertEqual(self.right(), want)
    self.assertEqual(self.narrow(), want)

  def test_only_bare_1_is_bare(self):
    self.tile("demo", "bare=0\ntext=hi\n")
    self.build()
    self.assertEqual(self.right(), " " + block("", "", "hi"))

  def test_a_text_only_tile(self):
    self.tile("demo", "text=hi\n")
    self.build()
    self.assertEqual(self.right(), " " + block(ACCENT, "", "hi"))

  def test_a_tile_with_nothing_to_show_leaves_no_gap(self):
    self.tile("demo", "color=red\n")
    self.build()
    self.assertEqual(self.right(), "")

  def test_provider_text_is_used_as_given(self):
    self.tile("demo", "icon=\\x41\ntext=#[fg=red,bold]hot#[default] 100%% done;\n")
    self.build()
    self.assertIn("#[fg=red,bold]hot#[default] 100%% done;", self.opt("@onebar__t_demo"))

  def test_a_value_ending_in_a_semicolon_survives(self):
    self.tile("demo", "text=tail;\n")
    self.build()
    self.assertIn(" tail; ", self.opt("@onebar__t_demo"))

  def test_commas_and_jobs_in_text_reach_the_job_intact(self):
    # display-message never runs #() jobs, so the status line draw is what runs it
    self.stub("say", 'echo "$*" >> "$HOME/say.log"')
    self.tile("demo", "icon=\\x41\ntext=#(say a,b c) (x)\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: os.path.exists(os.path.join(self.home, "say.log"))))
    with open(os.path.join(self.home, "say.log")) as f:
      self.assertIn("a,b c", f.read().splitlines())

  def test_a_hyphenated_tile_name(self):
    self.tile("my-tile", "icon=\\x41\ncolor=green\ntext=t\n")
    self.build()
    self.assertEqual(self.right(), " " + block(GREEN, "A", "t"))
    h.tmux("set", "-g", "@onebar_my-tile", "off")
    self.assertEqual(self.right(), "")


class PaletteTest(RenderBase):
  def test_colours_come_from_the_palette_file(self):
    path = self.write("p.env", "green=#010203\non_accent=#040506\nfg=#070809\nsurface_1=#0a0b0c\n"
                      "bg_sunk=#0d0e0f\n")
    h.tmux("set-environment", "-g", "ONEBAR_PALETTE", path)
    self.tile("demo", "icon=\\x41\ncolor=green\ntext=t\n")
    self.build()
    self.assertEqual(self.right(),
                     " #[fg=#040506,bg=#010203] A #[fg=#070809,bg=#0a0b0c] t #[default]")
    self.assertEqual(self.expand("#{E:status-style}"), "bg=#0d0e0f,fg=#070809")

  def test_the_palette_option_is_read_at_rebuild(self):
    path = self.write("p.env", "green=#010203\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    self.tile("demo", "icon=\\x41\ncolor=green\n")
    self.build()
    self.assertIn("bg=#010203", self.right())


class TextColourTest(RenderBase):
  def test_a_name_with_an_at_sign_is_a_palette_colour(self):
    path = self.write("p.env", "fg_mute=#010203\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    self.tile("demo", "icon=A\ncolor=green\ntext=x#[bold,fg=@fg_mute]y#[bg=@red,fg=blue]z\n")
    self.build()
    self.assertEqual(self.right(), " " + block(GREEN, "A", "x#[bold,fg=#010203]y#[bg=%s,fg=blue]z" % RED))

  def test_at_color_is_the_tiles_own_colour_in_its_state(self):
    self.tile("demo", "icon=A\ncolor=green\ncolor.bad=red\nstate=#{@s}\ntext=#[fg=@color]x\n")
    h.tmux("set", "-g", "@s", "ok")
    self.build()
    self.assertEqual(self.right(), " " + block(GREEN, "A", "#[fg=%s]x" % GREEN))
    h.tmux("set", "-g", "@s", "bad")
    self.assertEqual(self.right(), " " + block(RED, "A", "#[fg=%s]x" % RED))

  def test_a_name_may_end_a_condition(self):
    self.tile("demo", "text=#[#{?@x,fg=@red,fg=@blue}]x\n")
    self.build()
    self.assertIn("#[#{?@x,fg=%s,fg=%s}]x" % (RED, BLUE), self.opt("@onebar__t_demo"))

  def test_text_without_a_palette_colour_is_used_as_given_in_every_layout(self):
    text = ("#[fg=#{?#{m/r:^[0-9]+$,#{@x}},red,blue}]a#[bold,range=user|foo]b#[norange]c##[x]"
            "#[fg=#{?#{m:*=@home,#{@x}},red,#{@mine}}]d @red =@red")
    self.tile("demo", "icon=A\ncolor=green\ntext=%s\n" % text)
    self.build()
    self.assertIn(" %s #[default]" % text, self.opt("@onebar__t_demo"))
    self.assertIn(" %s #[default]" % text, self.opt("@onebar__n_demo"))

  def test_inside_the_coloured_block_palette_colours_become_the_blocks_own(self):
    self.tile("demo", "icon=A\ncolor=green\ntext=#[fg=@color,bold]a#[bg=@red]b#[fg=blue]c\n")
    self.build(62)
    want = " #[fg=%s,bg=%s] #[fg=%s,bold]a#[bg=%s]b#[fg=blue]c #[default]" % (ON, GREEN, ON, GREEN)
    self.assertEqual(self.narrow(), want)
    h.tmux("set", "-g", "@onebar_icons", "plain")
    self.rebuild()
    self.assertEqual(self.right(), want)

  def test_an_unknown_name_skips_the_tile_and_doctor_says_why(self):
    self.tile("one", "icon=A\ntext=#[fg=@mauve]x\n")
    self.tile("two", "icon=A\ntext=#[bold,bg=@redX]x\n")
    self.tile("three", "icon=A\ntext=x\ntext.bad=#[us=@peach]x\n")
    self.build()
    self.assertEqual(self.right(), "")
    rc, out, err = self.onebar("doctor")
    self.assertEqual(rc, 1)
    for why in ("text: unknown colour '@mauve'", "text: unknown colour '@redX'",
                "text.bad: unknown colour '@peach'"):
      self.assertIn(why, out)


class OrderTest(RenderBase):
  def names(self, text):
    return "".join(c for c in text if c in "ABCD")

  def test_right_group_runs_low_rank_to_high_rank_towards_the_edge(self):
    self.tile("a", "rank=10\nicon=A\n")
    self.tile("b", "rank=30\nicon=B\n")
    self.tile("c", "rank=20\nicon=C\n")
    self.build()
    self.assertEqual(self.names(self.right()), "ACB")

  def test_left_group_puts_high_rank_towards_the_left_edge(self):
    self.tile("a", "side=left\nrank=10\nicon=A\n")
    self.tile("b", "side=left\nrank=30\nicon=B\n")
    self.tile("c", "side=left\nrank=20\nicon=C\n")
    self.build()
    self.assertEqual(self.names(self.left()), "BCA")

  def test_top_group_puts_high_rank_further_left(self):
    self.tile("a", "side=top\nrank=1\nicon=A\n")
    self.tile("b", "side=top\nrank=2\nicon=B\n")
    self.build()
    self.assertEqual(self.names(self.top()), "BA")

  def test_equal_ranks_fall_back_to_the_name(self):
    self.tile("b", "rank=5\nicon=B\n")
    self.tile("a", "rank=5\nicon=A\n")
    self.build()
    self.assertEqual(self.names(self.right()), "AB")

  def test_negative_and_large_ranks_sort_numerically(self):
    self.tile("a", "rank=-5\nicon=A\n")
    self.tile("b", "rank=100\nicon=B\n")
    self.tile("c", "rank=9\nicon=C\n")
    self.build()
    self.assertEqual(self.names(self.right()), "ACB")

  def test_each_side_keeps_to_its_own_group(self):
    self.tile("a", "side=left\nicon=A\n")
    self.tile("b", "side=right\nicon=B\n")
    self.tile("c", "side=top\nicon=C\n")
    self.build()
    self.assertEqual((self.names(self.left()), self.names(self.right()), self.names(self.top())),
                     ("A", "B", "C"))

  def test_gaps_sit_on_the_inner_side(self):
    self.tile("a", "side=left\nicon=A\n")
    self.tile("b", "side=right\nicon=B\n")
    self.tile("c", "side=top\nicon=C\n")
    self.build()
    self.assertTrue(self.left().endswith("#[default] "))
    self.assertTrue(self.right().startswith(" #["))
    self.assertTrue(self.top().endswith("#[default] "))

  def test_a_hidden_tile_leaves_no_double_gap(self):
    self.tile("a", "rank=1\nicon=A\n")
    self.tile("b", "rank=2\nicon=B\n")
    self.tile("c", "rank=3\nicon=C\nwhen=#{@show}\n")
    self.build()
    h.tmux("set", "-g", "@show", "")
    self.assertNotIn("  ", self.right())
    self.assertEqual(self.names(self.right()), "AB")
    self.assertTrue(self.right().endswith("#[default]"))


class LiveConditionTest(RenderBase):
  def test_when_hides_the_tile_live(self):
    self.tile("demo", "icon=\\x41\nwhen=#{==:#{@mode},work}\n")
    self.build()
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@mode", "work")
    self.assertIn(" A ", self.right())
    h.tmux("set", "-g", "@mode", "me")
    self.assertEqual(self.right(), "")

  def test_when_may_hold_a_job(self):
    self.stub("x", 'echo "$*" >> "$HOME/x.log"; echo yes')
    self.tile("demo", "icon=\\x41\nwhen=#{==:#(x a b),yes}\n")
    self.build()
    self.assertTrue(h.wait_for(lambda: os.path.exists(os.path.join(self.home, "x.log"))))
    with open(os.path.join(self.home, "x.log")) as f:
      self.assertIn("a b", f.read().splitlines())

  def test_the_toggle_option_hides_and_shows_live(self):
    self.tile("demo", "icon=\\x41\n")
    self.build()
    self.assertIn(" A ", self.right())
    h.tmux("set", "-g", "@onebar_demo", "off")
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@onebar_demo", "on")
    self.assertIn(" A ", self.right())
    h.tmux("set", "-gu", "@onebar_demo")
    self.assertIn(" A ", self.right())

  def test_an_empty_state_hides_the_tile(self):
    self.tile("demo", "icon=\\x41\nstate=#{@demo_state}\n")
    self.build()
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@demo_state", "up")
    self.assertIn(" A ", self.right())
    h.tmux("set", "-g", "@demo_state", "")
    self.assertEqual(self.right(), "")

  def test_per_state_icon_colour_and_text(self):
    self.tile("demo", "icon=\\x41\ncolor=blue\ntext=base\nstate=#{@demo_state}\n"
              "color.up=green\nicon.down=\\x44\ncolor.down=red\ntext.down=bad\n")
    self.build()
    h.tmux("set", "-g", "@demo_state", "up")
    self.assertEqual(self.right(), " " + block(GREEN, "A", "base"))
    h.tmux("set", "-g", "@demo_state", "down")
    self.assertEqual(self.right(), " " + block(RED, "D", "bad"))
    h.tmux("set", "-g", "@demo_state", "other")
    self.assertEqual(self.right(), " " + block(BLUE, "A", "base"))

  def test_a_state_format_may_hold_commas(self):
    self.tile("demo", "icon=\\x41\nstate=#{?#{@on},up,}\ncolor.up=green\n")
    self.build()
    self.assertEqual(self.right(), "")
    h.tmux("set", "-g", "@on", "1")
    self.assertEqual(self.right(), " " + block(GREEN, "A", ""))

  def test_min_cols_hides_below_that_width(self):
    self.tile("demo", "icon=\\x41\nmin_cols=90\n")
    self.build(100)
    self.assertIn(" A ", self.right())
    self.width(89)
    self.assertEqual(self.right(), "")
    self.width(90)
    self.assertIn(" A ", self.right())

  def test_all_conditions_combine(self):
    self.tile("demo", "icon=\\x41\nwhen=#{@w}\nstate=#{@s}\nmin_cols=50\n")
    self.build(100)
    for w, s, want in (("1", "x", True), ("", "x", False), ("1", "", False)):
      h.tmux("set", "-g", "@w", w)
      h.tmux("set", "-g", "@s", s)
      self.assertEqual(" A " in self.right(), want, (w, s))
    h.tmux("set", "-g", "@w", "1")
    h.tmux("set", "-g", "@s", "x")
    h.tmux("set", "-g", "@onebar_demo", "off")
    self.assertEqual(self.right(), "")


class PlainTest(RenderBase):
  def test_narrow_uses_the_plain_word_in_the_icon_block(self):
    self.tile("demo", "icon=\\xee\\x9d\\xa5\ncolor=green\nplain=dm\ntext=hi\n")
    self.build()
    self.assertEqual(self.right(), " " + block(GREEN, GLYPH, "hi"))
    self.assertEqual(self.narrow(), " " + block(GREEN, "dm", "hi"))

  def test_narrow_without_a_plain_word_puts_the_text_in_the_coloured_block(self):
    self.tile("demo", "icon=\\xee\\x9d\\xa5\ncolor=green\ntext=net\n")
    self.build()
    self.assertEqual(self.narrow(), " #[fg=%s,bg=%s] net #[default]" % (ON, GREEN))

  def test_narrow_has_no_nerd_glyph_at_all(self):
    self.tile("demo", "icon=\\xee\\x9d\\xa5\ncolor=green\ntext=net\n")
    self.tile("two", "icon=\\xee\\x9d\\xa5\nplain=ab\ntext=x\nicon.up=\\xee\\x9d\\xa6\nstate=#{@s}\n")
    self.build()
    self.assertNotIn("\ue765", self.narrow())
    h.tmux("set", "-g", "@s", "up")
    self.assertNotIn("\ue765", self.narrow())
    self.assertNotIn("\ue766", self.narrow())

  def test_icons_plain_applies_to_the_wide_groups_too(self):
    h.tmux("set", "-g", "@onebar_icons", "plain")
    self.tile("demo", "icon=\\xee\\x9d\\xa5\nplain=dm\ntext=hi\n")
    self.tile("lft", "side=left\nicon=\\xee\\x9d\\xa5\ntext=sess\ncolor=green\n")
    self.build()
    self.assertEqual(self.right(), " " + block(ACCENT, "dm", "hi"))
    self.assertEqual(self.left(), "#[fg=%s,bg=%s] sess #[default] " % (ON, GREEN))

  def test_only_right_tiles_get_a_narrow_variant(self):
    self.tile("demo", "side=left\nicon=A\n")
    self.build()
    self.assertEqual(self.opt("@onebar__n_demo"), "")
    self.assertEqual(self.narrow(), "")


class RequiresTest(RenderBase):
  def test_a_missing_command_skips_the_tile(self):
    self.tile("demo", "icon=\\x41\nrequires=nosuchcmd\n")
    self.build()
    self.assertEqual(self.right(), "")

  def test_a_present_command_keeps_it(self):
    self.stub("havecmd", "exit 0")
    self.tile("demo", "icon=\\x41\nrequires=havecmd\n")
    self.build()
    self.assertIn(" A ", self.right())

  def test_it_is_checked_at_rebuild_not_live(self):
    self.stub("havecmd", "exit 0")
    self.tile("demo", "icon=\\x41\nrequires=havecmd\n")
    self.build()
    os.unlink(os.path.join(self.home, "bin", "havecmd"))
    self.assertIn(" A ", self.right())
    self.rebuild()
    self.assertEqual(self.right(), "")


class SkipAndOverrideTest(RenderBase):
  def test_a_bad_tile_is_skipped_and_the_rest_render(self):
    self.tile("bad", "icon=\\x41\ncolor=mauve\n")
    self.tile("good", "icon=\\x42\n")
    self.build()
    self.assertIn(" B ", self.right())
    self.assertNotIn(" A ", self.right())

  def test_an_override_option_applies_at_rebuild(self):
    self.tile("demo", "icon=\\x41\ncolor=green\n")
    h.tmux("set", "-g", "@onebar_demo_color", "red")
    self.build()
    self.assertIn("bg=%s" % RED, self.right())

  def test_a_state_override_option_applies(self):
    self.tile("demo", "icon=\\x41\nstate=#{@s}\n")
    h.tmux("set", "-g", "@onebar_demo_color_waiting", "yellow")
    self.build()
    h.tmux("set", "-g", "@s", "waiting")
    self.assertIn("bg=%s" % YELLOW, self.right())


class SourceTest(RenderBase):
  def test_a_user_tile_beats_a_provider_tile_of_the_same_name(self):
    provider = os.path.join(self.home, ".local", "share", "onebar", "tiles")
    self.tile("demo", "icon=P\ncolor=green\n", where=provider)
    self.tile("demo", "icon=U\ncolor=red\n")
    self.build()
    self.assertIn(" U ", self.right())
    self.assertNotIn(" P ", self.right())

  def test_a_provider_tile_beats_a_tpm_plugin_tile(self):
    plug = os.path.join(self.home, ".tmux", "plugins", "foo", "tiles")
    provider = os.path.join(self.home, ".local", "share", "onebar", "tiles")
    self.tile("demo", "icon=T\n", where=plug)
    self.build()
    self.assertIn(" T ", self.right())
    self.tile("demo", "icon=P\n", where=provider)
    self.rebuild()
    self.assertIn(" P ", self.right())

  def test_a_user_tile_beats_a_bundled_one(self):
    bdir = os.path.join(self.home, "no-bundled-tiles")
    os.makedirs(bdir)
    with open(os.path.join(bdir, "zzz-test-only.tile"), "w") as f:
      f.write("tile=1\nicon=B\n")
    self.build()
    self.assertIn(" B ", self.right())
    self.tile("zzz-test-only", "icon=U\n")
    self.rebuild()
    self.assertIn(" U ", self.right())
    self.assertNotIn(" B ", self.right())

  def test_a_later_invalid_tile_still_wins_the_name(self):
    provider = os.path.join(self.home, ".local", "share", "onebar", "tiles")
    self.tile("demo", "icon=P\n", where=provider)
    self.tile("demo", "icon=U\ncolor=nope\n")
    self.build()
    self.assertEqual(self.right(), "")

  def test_tpm_plugins_follow_the_plugin_manager_path(self):
    plug = os.path.join(self.home, "plugs", "foo", "tiles")
    self.tile("demo", "icon=T\n", where=plug)
    h.tmux("set-environment", "-g", "TMUX_PLUGIN_MANAGER_PATH", os.path.join(self.home, "plugs") + "/")
    self.build()
    self.assertIn(" T ", self.right())


class RebuildTest(RenderBase):
  def test_rebuilding_twice_changes_nothing(self):
    self.tile("demo", "icon=\\x41\nstate=#{@s}\ncolor.up=green\n")
    self.build()
    before = h.tmux("show", "-g")[1]
    self.rebuild()
    self.rebuild()
    self.assertEqual(h.tmux("show", "-g")[1], before)

  def test_a_removed_tile_is_gone_after_a_rebuild(self):
    self.tile("demo", "icon=\\x41\nstate=#{@s}\ncolor.up=green\nwhen=#{@w}\n")
    self.build()
    self.assertNotEqual(self.opt("@onebar__t_demo"), "")
    os.unlink(os.path.join(self.tiles_dir, "demo.tile"))
    self.rebuild()
    names = h.tmux("show", "-g")[1]
    self.assertNotIn("@onebar__t_demo", names)
    self.assertNotIn("@onebar__s_demo", names)
    self.assertNotIn("@onebar__w_demo", names)
    self.assertEqual(self.opt("@onebar_right"), "")

  def test_a_changed_tile_is_picked_up(self):
    self.tile("demo", "icon=\\x41\ncolor=green\n")
    self.build()
    self.tile("demo", "icon=\\x41\ncolor=red\n")
    self.rebuild()
    self.assertIn("bg=%s" % RED, self.right())

  def test_no_server_is_an_error(self):
    self.env["ONEBAR_SOCKET"] = "onebar-no-such-server"
    rc, out, err = self.onebar("rebuild")
    self.assertEqual(rc, 1)
    self.assertIn("no tmux server", err)

  def test_lengths_are_raised_from_tmuxs_defaults_but_not_over_a_users(self):
    self.build()
    self.assertEqual((self.opt("status-left-length"), self.opt("status-right-length")),
                     ("100", "200"))
    h.tmux("set", "-g", "status-left-length", "33")
    self.rebuild()
    self.assertEqual(self.opt("status-left-length"), "33")

  def test_the_narrow_switch_empties_status_right(self):
    self.tile("demo", "icon=\\x41\n")
    self.build(100)
    self.assertIn(" A ", self.expand("#{E:status-right}"))
    self.width(62)
    self.assertEqual(self.expand("#{E:status-right}"), "")
    self.assertEqual(self.opt("@onebar_narrow_cols"), "80")
    h.tmux("set", "-g", "@onebar_narrow_cols", "50")
    self.assertIn(" A ", self.expand("#{E:status-right}"))


class RowsTest(RenderBase):
  def test_without_a_top_tile_row_zero_is_tmuxs_own_and_row_one_is_the_narrow_group(self):
    self.build()
    main = self.opt("@onebar__fmt_main")
    self.assertIn("#{T;=/#{status-left-length}:status-left}", main)
    self.assertEqual(self.opt("status-format[0]"), main)
    self.assertIn("#{E:@onebar_right_narrow}", self.opt("status-format[1]"))

  def test_with_a_top_tile_row_zero_is_the_strip_on_a_wide_client(self):
    self.tile("v", "side=top\nicon=T\n")
    self.build()
    main = self.opt("@onebar__fmt_main")
    f0, f1 = self.opt("status-format[0]"), self.opt("status-format[1]")
    self.assertIn("#{E:@onebar_top}", f0)
    self.assertIn(main, f0)
    self.assertIn(main, f1)
    self.assertIn("#{E:@onebar_right_narrow}", f1)

  def test_the_captured_main_is_tmuxs_not_ours(self):
    self.tile("v", "side=top\nicon=T\n")
    self.build()
    self.rebuild()
    self.assertNotIn("@onebar_top", self.opt("@onebar__fmt_main"))
    os.unlink(os.path.join(self.tiles_dir, "v.tile"))
    self.rebuild()
    self.assertEqual(self.opt("status-format[0]"), self.opt("@onebar__fmt_main"))


if __name__ == "__main__":
  unittest.main()
