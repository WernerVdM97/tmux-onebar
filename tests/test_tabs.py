import json
import os
import re
import subprocess
import sys
import unittest

from tests import tmuxharness as h
from tests.test_palette import MOCHA
from tests.test_render import RenderBase

ON, MUTE, S1, ACCENT, SUNK = "#11111b", "#7f849c", "#313244", "#fab387", "#181825"
DIM, FAINT = "#a6adc8", "#6c7086"
PURPLE, YELLOW, RED, BLUE = "#cba6f7", "#f9e2af", "#f38ba8", "#89b4fa"
HUES = "red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta pink rose".split()
ROLES = ("bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute fg_faint on_accent "
         "accent ok warn error info muted").split()


def inactive(idx, body):
  return "#[fg=%s]#[bg=%s] %s #[fg=%s]#[bg=%s]%s " % (ON, MUTE, idx, MUTE, S1, body)


def active(idx, body):
  return "#[fg=%s]#[bg=%s]#[bold] %s #[fg=%s]#[bg=%s]%s#[nobold] " % (ON, ACCENT, idx, ACCENT, SUNK, body)


class TabBase(RenderBase):
  def setUp(self):
    super().setUp()
    self.build(100)

  def set(self, win, **opts):
    for k, v in opts.items():
      h.tmux("set", "-w", "-t", "t:" + win, "@onebar_tab_" + k, v)

  def tab(self, win="w1", current=False):
    name = "window-status-current-format" if current else "window-status-format"
    return self.expand("#{E:%s}" % name, win)

  def row(self):
    return self.expand(self.opt("status-format[0]"), "w0")

  def drawn(self, last=b"w2"):
    """The bytes a full redraw sends to the attached client, up to `last` (the last tab)."""
    del self.client.buf[:]
    h.tmux("refresh-client", "-t", self.cname)
    self.assertTrue(h.wait_for(lambda: last in self.client.buf), "the bar was not drawn")
    return bytes(self.client.buf)


class FallbackTest(TabBase):
  def test_nothing_set_is_the_index_and_the_window_name(self):
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))
    self.assertEqual(self.tab("w2", current=True), active("2", " w2"))

  def test_only_text_gives_the_index_and_that_text(self):
    self.set("w1", text="named")
    self.assertEqual(self.tab("w1"), inactive("1", " named"))

  def test_only_an_icon_gives_the_index_the_icon_and_the_name(self):
    self.set("w1", icon="purple:A")
    self.assertEqual(self.tab("w1"), inactive("1", " #[fg=%s]A #[fg=%s]w1" % (PURPLE, MUTE)))

  def test_only_a_note_gives_the_index_the_name_and_the_note(self):
    self.set("w1", note="1/2")
    self.assertEqual(self.tab("w1"), inactive("1", " w1 #[fg=%s]#[nobold]1/2" % FAINT))

  def test_icon_text_and_note_together(self):
    self.set("w1", icon="purple:A", text="named", note="n")
    self.assertEqual(self.tab("w1"), inactive(
      "1", " #[fg=%s]A #[fg=%s]named #[fg=%s]#[nobold]n" % (PURPLE, MUTE, FAINT)))

  def test_each_option_falls_back_on_its_own(self):
    combos = [dict(), dict(icon="red:I"), dict(text="T"), dict(note="N"),
              dict(icon="red:I", text="T"), dict(icon="red:I", note="N"), dict(text="T", note="N"),
              dict(icon="red:I", text="T", note="N")]
    for i, combo in enumerate(combos):
      h.tmux("set", "-wu", "-t", "t:w1", "@onebar_tab_icon")
      h.tmux("set", "-wu", "-t", "t:w1", "@onebar_tab_text")
      h.tmux("set", "-wu", "-t", "t:w1", "@onebar_tab_note")
      self.set("w1", **combo)
      out = self.tab("w1")
      self.assertEqual("I" in out.replace("#[fg", ""), "icon" in combo or False, (combo, out))
      self.assertIn(" 1 ", out)
      self.assertEqual("T" in out.split("#[bg=%s]" % S1)[1], "text" in combo, combo)
      self.assertEqual("w1" in out.split("#[bg=%s]" % S1)[1], "text" not in combo, combo)
      self.assertEqual("N" in out, "note" in combo, combo)

  def test_an_empty_option_counts_as_unset(self):
    self.set("w1", icon="", text="", note="")
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))

  def test_the_other_windows_are_untouched(self):
    self.set("w1", icon="red:I", text="T", note="N")
    self.assertEqual(self.tab("w2"), inactive("2", " w2"))


class TabNameTest(TabBase):
  def name(self, fmt):
    h.tmux("set", "-g", "@onebar_tab_name", fmt)

  def test_the_default_is_the_window_name(self):
    self.assertEqual(self.opt("@onebar_tab_name"), "#W")
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))

  def test_a_format_is_expanded_per_window(self):
    self.name("#I-#W")
    self.assertEqual(self.tab("w1"), inactive("1", " 1-w1"))
    self.assertEqual(self.tab("w2", current=True), active("2", " 2-w2"))

  def test_a_conditional_format_like_a_claude_title_works(self):
    title = "#{s/^[^ ]+ ([^ ]+( [^ ]+)?).*/\\1/:pane_title}"
    fmt = ("#{?#{!=:#{s/^[^ ]+ //:pane_title},Claude Code},"
           "#{=/16/\u2026:%s},#W}" % title)
    self.name(fmt)
    h.tmux("select-pane", "-t", "t:w1", "-T", "* Fix the failing tests today")
    h.tmux("select-pane", "-t", "t:w2", "-T", "* Claude Code")
    self.assertEqual(self.tab("w1"), inactive("1", " Fix the"))
    self.assertEqual(self.tab("w2"), inactive("2", " w2"))

  def test_a_nested_option_in_the_format_is_expanded(self):
    h.tmux("set", "-g", "@pick", "#{?#{==:#W,w1},first,#W}")
    self.name("#{E:@pick}")
    self.assertEqual(self.tab("w1"), inactive("1", " first"))
    self.assertEqual(self.tab("w2"), inactive("2", " w2"))

  def test_the_window_text_wins_over_the_format(self):
    self.name("#I-#W")
    self.set("w1", text="named")
    self.assertEqual(self.tab("w1"), inactive("1", " named"))
    self.assertEqual(self.tab("w2"), inactive("2", " 2-w2"))

  def test_icon_and_note_still_wrap_the_format(self):
    self.name("N#I")
    self.set("w1", icon="purple:A", note="n")
    self.assertEqual(self.tab("w1"), inactive(
      "1", " #[fg=%s]A #[fg=%s]N1 #[fg=%s]#[nobold]n" % (PURPLE, MUTE, FAINT)))

  def test_a_tool_cannot_restyle_the_bar_through_a_pane_title(self):
    self.name("#{pane_title}")
    h.tmux("select-pane", "-t", "t:w1", "-T", "x#[bg=red]y #[fg=blue")
    out = self.tab("w1")
    self.assertNotIn("bg=red", out)
    self.assertNotIn("#[fg=blue", out)
    self.assertIn("xy [fg=blue", out)

  def test_an_empty_result_falls_back_to_the_window_name(self):
    self.name("")
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))
    self.name("#{?#{==:#W,zzz},x,}")
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))

  def test_rebuild_keeps_a_set_format(self):
    self.name("#I-#W")
    self.rebuild()
    self.assertEqual(self.opt("@onebar_tab_name"), "#I-#W")
    self.assertEqual(self.tab("w1"), inactive("1", " 1-w1"))


class StyleTest(TabBase):
  def test_current_tab_pops_in_accent_and_bold(self):
    out = self.tab("w1", current=True)
    self.assertTrue(out.startswith("#[fg=%s]#[bg=%s]#[bold] 1 " % (ON, ACCENT)), out)
    self.assertIn("#[fg=%s]#[bg=%s]" % (ACCENT, SUNK), out)
    self.assertTrue(out.endswith("#[nobold] "))

  def test_inactive_tab_is_muted(self):
    out = self.tab("w1")
    self.assertTrue(out.startswith("#[fg=%s]#[bg=%s] 1 " % (ON, MUTE)), out)
    self.assertNotIn("bold", out)

  def test_a_note_is_dim_on_both(self):
    self.set("w1", note="n")
    self.assertIn("#[fg=%s]#[nobold]n" % FAINT, self.tab("w1"))
    self.assertIn("#[fg=%s]#[nobold]n" % DIM, self.tab("w1", current=True))

  def test_a_token_without_a_colour_uses_the_tabs_normal_colour(self):
    self.set("w1", icon="plain purple:X bare")
    self.assertEqual(self.tab("w1"), inactive(
      "1", " #[fg=%s]plain #[fg=%s]X #[fg=%s]bare #[fg=%s]w1" % (MUTE, PURPLE, MUTE, MUTE)))
    self.assertIn("#[fg=%s]plain" % ACCENT, self.tab("w1", current=True))

  def test_every_hue_and_role_resolves(self):
    for name in HUES + ROLES:
      self.set("w1", icon="%s:X" % name)
      out = self.tab("w1")
      self.assertIn("#[fg=%s]X" % MOCHA[name], out, name)

  def test_the_names_map_to_the_palette(self):
    self.set("w1", icon="purple:A yellow:B red:C on_accent:D accent:E fg_faint:F")
    out = self.tab("w1")
    for hexv, ch in ((PURPLE, "A"), (YELLOW, "B"), (RED, "C"), (ON, "D"), (ACCENT, "E"),
                     (FAINT, "F")):
      self.assertIn("#[fg=%s]%s" % (hexv, ch), out)

  def test_an_unknown_colour_name_stays_visible_as_text(self):
    self.set("w1", icon="mauve:A")
    self.assertIn("mauve:A", self.tab("w1"))

  def test_the_palette_decides_the_colours(self):
    path = self.write("p.env", "purple=#010203\nfg_mute=#040506\n")
    h.tmux("set", "-g", "@onebar_palette", path)
    self.rebuild()
    self.set("w1", icon="purple:A")
    out = self.tab("w1")
    self.assertIn("#[fg=#010203]A", out)
    self.assertIn("#[bg=#040506] 1 ", out)


class AlertTest(TabBase):
  """A bell reverses the tab, so each text colour becomes a block that needs its own padding."""

  def output(self, win, data):
    tty = h.tmux("display", "-p", "-t", self.pane(win), "#{pane_tty}")[1].strip()
    fd = os.open(tty, os.O_WRONLY | os.O_NOCTTY)
    try:
      os.write(fd, data)
    finally:
      os.close(fd)

  def flag(self, name, win="w1"):
    return self.expand("#{window_%s_flag}" % name, win) == "1"

  def ring(self, win="w1"):
    self.output(win, b"\a")
    self.assertTrue(h.wait_for(lambda: self.flag("bell", win)), "no bell flag")

  def blocks(self, out):
    """[(fg, text)] of an expanded tab, neighbours of one colour joined."""
    runs = []
    fg = None
    for style, text in re.findall(r"#\[([^]]*)\]|([^#]+)", out):
      if style.startswith("fg="):
        fg = style[3:]
      elif text and runs and runs[-1][0] == fg:
        runs[-1][1] += text
      elif text:
        runs.append([fg, text])
    return [tuple(r) for r in runs]

  def test_a_belled_tab_pads_every_block_on_both_sides(self):
    self.set("w1", icon="purple:A yellow:B", note="n")
    self.ring()
    self.assertEqual(self.blocks(self.tab("w1")), [
      (ON, " 1 "), (PURPLE, " A "), (YELLOW, " B "), (MUTE, " w1 "), (FAINT, " n ")])
    self.assertEqual(self.tab("w2"), inactive("2", " w2"))

  def test_a_belled_current_tab_is_padded_the_same_way(self):
    self.set("w1", icon="purple:A yellow:B", note="n")
    self.ring()
    self.assertEqual(self.blocks(self.tab("w1", current=True)), [
      (ON, " 1 "), (PURPLE, " A "), (YELLOW, " B "), (ACCENT, " w1 "), (DIM, " n ")])

  def test_a_belled_tab_with_no_icons_keeps_its_own_padding(self):
    self.ring()
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))
    self.assertEqual(self.tab("w1", current=True), active("1", " w1"))

  def test_a_belled_token_without_a_colour_joins_the_name_block(self):
    self.set("w1", icon="purple:A bare")
    self.ring()
    self.assertEqual(self.blocks(self.tab("w1")), [
      (ON, " 1 "), (PURPLE, " A "), (MUTE, " bare  w1 ")])

  def test_the_plain_tier_is_padded_too(self):
    self.set("w1", icon="purple:N", icon_plain="purple:A yellow::)", note="n")
    self.ring()
    want = [(ON, " 1 "), (PURPLE, " A "), (YELLOW, " :) "), (MUTE, " w1 "), (FAINT, " n ")]
    self.width(62)
    self.assertEqual(self.blocks(self.tab("w1")), want)
    self.width(100)
    h.tmux("set", "-g", "@onebar_icons", "plain")
    self.assertEqual(self.blocks(self.tab("w1")), want)

  def test_a_bell_reverses_the_tab_on_the_screen(self):
    self.assertNotIn(b"\x1b[7m", self.drawn())
    self.ring()
    self.assertEqual(self.row().count("reverse"), 1)
    self.assertEqual(self.drawn().count(b"\x1b[7m"), 1)

  def test_visiting_the_window_clears_the_bell_look(self):
    self.set("w1", icon="purple:A")
    before = self.tab("w1")
    self.ring()
    self.assertNotEqual(self.tab("w1"), before)
    h.tmux("select-window", "-t", "t:w1")
    h.tmux("select-window", "-t", "t:w0")
    self.assertEqual(self.tab("w1"), before)
    self.assertNotIn("reverse", self.row())

  def test_activity_alone_gets_no_marker(self):
    self.set("w1", icon="purple:A")
    before = self.tab("w1")
    h.tmux("set", "-g", "monitor-activity", "on")
    self.output("w1", b"x")
    self.assertTrue(h.wait_for(lambda: self.flag("activity")), "no activity flag")
    self.assertEqual(self.tab("w1"), before)
    self.assertNotIn("reverse", self.row())

  def test_a_belled_tab_in_the_muted_bar_keeps_its_padding_and_has_no_colours(self):
    self.set("w1", icon="purple:A yellow:B", note="n")
    self.ring()
    h.tmux("copy-mode", "-t", self.pane("w0"))
    self.assertEqual(self.tab("w1"), "#[fg=%s] 1  A  B  w1  n " % ON)

  def test_a_rebuild_takes_the_alert_styles_over(self):
    want = {"window-status-bell-style": "reverse", "window-status-activity-style": "default"}
    for name in want:
      h.tmux("set", "-g", name, "bold")
    self.rebuild()
    for name, value in want.items():
      self.assertEqual(self.opt(name), value)


class PercentTest(TabBase):
  """tmux runs status text through strftime; a value read from an option must not be."""

  def setUp(self):
    super().setUp()
    self.set("w0", note="45%")
    self.set("w1", note="30%", text="%H 7%d")

  def test_a_percent_sign_reaches_the_screen(self):
    out = self.drawn()
    for text in (b"45%", b"30%", b"%H 7%d"):
      self.assertIn(text, out)

  def test_a_percent_sign_reaches_the_screen_in_copy_mode(self):
    h.tmux("copy-mode", "-t", self.pane("w0"))
    out = self.drawn()
    # one run of text: the muted tabs have no style changes inside
    self.assertIn(b" 0  w0 45% ", out)
    self.assertIn(b" 1  %H 7%d 30% ", out)


class SafetyTest(TabBase):
  def test_provider_styles_are_stripped_from_every_option(self):
    self.set("w1", icon="red:A #[bg=blue]B", text="x#[fg=red]y", note="#[bold]n")
    out = self.tab("w1")
    for bad in ("bg=blue", "fg=red]y", "[bold]n"):
      self.assertNotIn(bad, out)
    self.assertIn("xy", out)
    self.assertIn("#[nobold]n", out)

  def test_an_unterminated_style_cannot_open(self):
    self.set("w1", text="a #[fg=red", icon="red:#[x")
    out = self.tab("w1")
    self.assertIn("a [fg=red", out)
    self.assertNotIn("#[fg=red", out)
    self.assertNotIn("#[x", out)

  def test_extra_hashes_do_not_hide_a_style(self):
    self.set("w1", text="a ##[fg=red", note="#[x][fg=blue]n")
    out = self.tab("w1")
    self.assertNotIn("#[fg=red", out)
    self.assertNotIn("#[fg=blue", out)

  def test_other_hashes_pass_through(self):
    self.set("w1", text="a#b #(x) #{y}")
    self.assertIn("a#b #(x) #{y}", self.tab("w1"))

  def test_provider_text_is_never_expanded(self):
    self.set("w1", text="#{session_name}")
    self.assertIn("#{session_name}", self.tab("w1"))


class NarrowTest(TabBase):
  def test_a_wide_client_shows_the_nerd_icon(self):
    self.set("w1", icon="red:", icon_plain="red:P")
    out = self.tab("w1")
    self.assertIn("", out)
    self.assertNotIn("P", out.replace("#[fg", ""))

  def test_a_narrow_client_shows_the_plain_icon(self):
    self.set("w1", icon="red:", icon_plain="red:P")
    self.width(62)
    out = self.tab("w1")
    self.assertIn("#[fg=%s]P" % RED, out)
    self.assertNotIn("", out)
    self.width(63)
    self.assertIn("", self.tab("w1"))

  def test_narrow_with_no_plain_icon_shows_none_rather_than_a_nerd_glyph(self):
    self.set("w1", icon="red:")
    self.width(62)
    self.assertEqual(self.tab("w1"), inactive("1", " w1"))

  def test_icons_plain_applies_on_a_wide_client(self):
    self.set("w1", icon="red:", icon_plain="red:P")
    h.tmux("set", "-g", "@onebar_icons", "plain")
    out = self.tab("w1")
    self.assertIn("P", out)
    self.assertNotIn("", out)

  def test_the_switch_width_is_an_option(self):
    self.set("w1", icon="red:", icon_plain="red:P")
    h.tmux("set", "-g", "@onebar_tab_narrow_cols", "120")
    self.assertNotIn("", self.tab("w1"))

  def test_title_and_note_are_the_same_on_both_widths(self):
    self.set("w1", text="T", note="N")
    wide = self.tab("w1")
    self.width(62)
    self.assertEqual(self.tab("w1"), wide)


class BindingTest(TabBase):
  def test_clicking_the_session_block_opens_the_session_picker(self):
    keys = h.tmux("list-keys", "-T", "root")[1]
    self.assertRegex(keys, r"MouseDown1StatusLeft\s+choose-tree -Zs")

  def test_the_window_click_binding_is_left_alone(self):
    keys = h.tmux("list-keys", "-T", "root")[1]
    self.assertIn("MouseDown1Status ", keys.replace("\t", " ") + " ")
    self.assertNotRegex(keys, r"MouseDown1Status\s+.*onebar")

  def test_reloading_keeps_one_binding(self):
    self.run_plugin()
    keys = h.tmux("list-keys", "-T", "root")[1]
    self.assertEqual(keys.count("MouseDown1StatusLeft"), 1)

  def test_the_separator_is_tmuxs_own(self):
    self.assertEqual(self.opt("window-status-separator"), " ")

  def test_a_rebuild_keeps_the_formats_stable(self):
    before = (self.opt("window-status-format"), self.opt("window-status-current-format"))
    self.rebuild()
    self.assertEqual((self.opt("window-status-format"), self.opt("window-status-current-format")),
                     before)


SWD_SRC = os.path.join(h.REAL_HOME, "projects", "swarmdeck", "src")


@unittest.skipUnless(os.path.isdir(SWD_SRC), "swarmdeck checkout not present")
class SwarmdeckTabsTest(TabBase):
  def swd_values(self, state="waiting"):
    code = (
      "import json, sys\n"
      "from swarmdeck import render_tmux\n"
      "r = {'id': 'a', 'state': %r, 'ts': 1000.0, 'state_since': 1000.0, 'cwd': '/x/alpha',\n"
      "     'pane': '%%1', 'window': '@1'}\n"
      "r2 = dict(r, id='b', pane='%%2')\n"
      "print(json.dumps(render_tmux.onebar_tab([r, r2])))\n" % state)
    env = dict(os.environ, PYTHONPATH=SWD_SRC, HOME=self.home)
    p = subprocess.run([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
    self.assertEqual(p.returncode, 0, p.stderr)
    return json.loads(p.stdout)

  def test_the_values_swarmdeck_publishes_render_through_the_formats(self):
    icon, plain, note = self.swd_values("waiting")
    self.set("w1", icon=icon, icon_plain=plain, note=note)
    out = self.tab("w1")
    self.assertEqual(out.count("#[fg=" + YELLOW + "]"), 1, out)
    for tok in icon.split(" "):
      hue, glyph = tok.split(":", 1)
      self.assertNotIn(tok, out)
      self.assertIn(glyph, out)
    if note:
      self.assertIn(note, out)
    self.assertNotIn("bg=blue", out)
    self.width(62)
    narrow = self.tab("w1")
    for tok in plain.split(" "):
      self.assertIn(tok.split(":", 1)[1], narrow)

  def test_every_state_renders_with_no_leftover_colour_names(self):
    for st in ("waiting", "error", "done", "quiet", "running", "spawned", "idle"):
      icon, plain, note = self.swd_values(st)
      self.set("w1", icon=icon, icon_plain=plain, note=note)
      out = self.tab("w1")
      for tok in icon.split(" "):
        self.assertNotIn(tok.split(":", 1)[0] + ":", out, (st, icon))


if __name__ == "__main__":
  unittest.main()
