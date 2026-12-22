"""tmux's command prompt, its other prompts and display-message, drawn as part of the bar."""
import re
import unittest

from tests import tmuxharness as h
from tests.test_render import FG, ON, S1, YELLOW, RenderBase

PURPLE, INFO, S2, DIM = "#cba6f7", "#74c7ec", "#45475a", "#a6adc8"
CMD, INPUT, SEARCH, ASK, MSG = "\U000f07b7", "\U000f060e", "\U000f0349", "\U000f02d7", "\U000f02fc"
STYLES = ("message-style", "message-command-style")
OPTS = STYLES + ("message-format",)


def runs(line):
  """[(text, fg, bg)] of a captured line, neighbours of one look joined (blanks have no fg)."""
  out, fg, bg = [], None, None
  for sgr, text in re.findall(r"\x1b\[([\d;:]*)m|([^\x1b]+)", line):
    if text:
      if out and out[-1][2] == bg and (out[-1][1] == fg or not text.strip() or not out[-1][0].strip()):
        before, old, _ = out.pop()
        out.append((before + text, fg if text.strip() else old, bg))
      else:
        out.append((text, fg, bg))
      continue
    p = re.split("[;:]", sgr)
    while p:
      code = p.pop(0)
      if code in ("38", "48") and p[0] == "2":
        value = "#%02x%02x%02x" % tuple(int(n) for n in p[1:4])
        fg, bg = (value, bg) if code == "38" else (fg, value)
        p = p[4:]
      elif code in ("", "0"):
        fg = bg = None
      elif code == "39":
        fg = None
      elif code == "49":
        bg = None
  return out


class PromptBase(RenderBase):
  viewer = h.Screen
  needs_format = False

  def setUp(self):
    super().setUp()
    self.has_format = h.tmux("show", "-gv", "message-format")[0] == 0
    if self.needs_format and not self.has_format:
      self.skipTest("this tmux has no message-format")
    self.tile("rgt", "side=right\nicon=I\nplain=rgt\ncolor=green\ntext=right\n")
    h.tmux("set", "-g", "mode-keys", "vi")
    h.tmux("set", "-g", "status-keys", "emacs")
    h.tmux("set", "-ga", "terminal-overrides", ",*:Tc")

  def draw(self, cols=100):
    self.build(cols)
    self.assertTrue(h.wait_for(lambda: "w2" in self.row()), "the bar was not drawn")

  def row(self, n=1, styled=False):
    """The n-th line from the bottom, captured alone: colours carry over from the line above."""
    y = str(30 - n)
    args = ["capture-pane", "-p", "-N", "-S", y, "-E", y, "-t", "o"] + (["-e"] if styled else [])
    return self.client._tmux(*args).split("\n")[0]

  def prompt(self, *names, **kw):
    """Press the prefix and a key, then `shows`."""
    self.client.key("C-b", *names)
    return self.shows(**kw)

  def shows(self, want, n=1):
    """The runs of the drawn row, once it holds `want`."""
    self.assertTrue(h.wait_for(lambda: want in self.row(n)), "%r not in %r" % (want, self.row(n)))
    return runs(self.row(n, styled=True))

  def message(self, text):
    self.assertEqual(h.tmux("display-message", "-d", "0", text)[0], 0)

  def full(self, *parts, cols=100):
    """The parts with the last one padded to the whole row."""
    text, fg, bg = parts[-1]
    used = sum(len(p[0]) for p in parts)
    return list(parts[:-1]) + [(text + " " * (cols - used), fg, bg)]


class RowTest(PromptBase):
  """True on every tmux: the row is the prompt's alone."""

  def setUp(self):
    super().setUp()
    self.draw()

  def assertRow(self):
    self.assertEqual({r[2] for r in runs(self.row(styled=True))} - {PURPLE}, {S1})
    self.assertEqual(len(self.row()), 100)
    for text in ("w0", "w1", "w2", "right"):
      self.assertNotIn(text, self.row())

  def test_an_empty_prompt_covers_the_bar_and_gives_it_back(self):
    before = self.row(styled=True)
    self.prompt(":", want="cmd" if self.has_format else ":")
    self.assertTrue(h.wait_for(lambda: "w1" not in self.row()))
    self.assertRow()
    self.client.key("C-c")
    self.assertTrue(h.wait_for(lambda: self.row(styled=True) == before))

  def test_typed_text_follows_the_label(self):
    self.prompt(":", want="cmd" if self.has_format else ":")
    self.client.send("new-window")
    self.shows("cmd  new-window" if self.has_format else ":new-window")
    self.assertRow()


class BlockTest(PromptBase):
  needs_format = True

  def test_the_command_prompt(self):
    self.draw()
    block = (" %s cmd " % CMD, ON, PURPLE)
    self.assertEqual(self.prompt(":", want="cmd"), self.full(block, (" ", FG, S1)))
    self.client.send("split-window -h")
    self.assertEqual(self.shows("window -h"), self.full(block, (" split-window -h", FG, S1)))

  def test_a_prompt_tmux_labels_itself(self):
    self.draw()
    self.assertEqual(self.prompt(",", want="w0"), self.full(
      (" %s rename-window " % INPUT, ON, PURPLE), (" w0", FG, S1)))

  def test_a_prompt_with_its_own_label(self):
    self.draw()
    for label, want in (("Join into window:", "Join into window"), ("Name (old: x):", "Name (old: x)"),
                        ("key", "key")):
      h.tmux("bind", "J", "command-prompt", "-p", label, "display-message '%%'")
      self.assertEqual(self.prompt("J", want=want), self.full(
        (" %s %s " % (INPUT, want), ON, PURPLE), (" ", FG, S1)))
      self.client.key("C-c")
      self.shows("w1")

  def test_a_confirmation_is_in_warn(self):
    self.draw()
    self.assertEqual(self.prompt("&", want="y/n"), self.full(
      (" %s confirm " % ASK, ON, YELLOW), (" kill-window w0? (y/n) ", FG, S1)))
    self.client.key("n")
    self.shows("w0")
    h.tmux("bind", "K", "confirm-before", "-c", "k", "kill-window")
    self.assertEqual(self.prompt("K", want="k/n"), self.full(
      (" %s confirm " % ASK, ON, YELLOW), (" Confirm 'kill-window'? (k/n) ", FG, S1)))

  def test_the_kill_prompt_of_a_picker(self):
    self.draw()
    self.client.key("C-b", "w")
    self.assertTrue(h.wait_for(lambda: h.tmux("display", "-p", "-t", self.pane("w0"),
                                              "#{pane_in_mode}")[1].strip() == "1"))
    self.client.key("x")
    self.assertTrue(h.wait_for(lambda: any("confirm" in line and "Kill " in line
                                           for line in self.client.lines(30))))

  def test_a_search_in_copy_mode(self):
    self.draw()
    self.client.key("C-b", "[")
    self.assertTrue(h.wait_for(lambda: ON in str(runs(self.row(styled=True))[0])))
    self.client.key("/")
    # tmux 3.8 draws this prompt in the pane, right above the bar
    self.assertTrue(h.wait_for(lambda: "search" in self.row(1) + self.row(2)))
    n = 1 if "search" in self.row(1) else 2
    self.client.send("needle")
    self.assertEqual(self.shows("needle", n=n), self.full(
      (" %s search down " % SEARCH, ON, PURPLE), (" needle", FG, S1)))

  def test_a_message(self):
    self.draw()
    self.message("Already in: that window")
    self.assertEqual(self.shows("Already"), self.full(
      (" %s " % MSG, ON, INFO), (" Already in: that window", FG, S1)))

  def test_a_message_keeps_its_own_colours_and_text(self):
    self.draw()
    h.tmux("set", "-g", "@text", "30% %H, a} (b) c#d")
    self.message("#{@text} #[fg=%s]red#[default] end" % PURPLE)
    self.assertEqual(self.shows("end"), self.full(
      (" %s " % MSG, ON, INFO), (" 30% %H, a} (b) c#d ", FG, S1), ("red", PURPLE, S1), (" end", FG, S1)))

  def test_vi_command_mode_hollows_the_block(self):
    h.tmux("set", "-g", "status-keys", "vi")
    self.draw()
    self.prompt(":", want="cmd")
    self.client.send("kill-pane")
    self.shows("kill-pane")
    self.client.key("Escape")
    self.assertTrue(h.wait_for(lambda: runs(self.row(styled=True)) == self.full(
      (" %s cmd " % CMD, PURPLE, S2), (" kill-pane", DIM, S1))), runs(self.row(styled=True)))

  def assertPlain(self, cols=100):
    self.assertEqual(self.prompt(":", want="cmd")[0], (" cmd ", ON, PURPLE))
    self.client.key("C-c")
    self.assertEqual(self.prompt(",", want="rename")[0], (" rename-window ", ON, PURPLE))
    self.client.key("C-c")
    self.assertEqual(self.prompt("&", want="y/n")[0], (" confirm ", ON, YELLOW))
    self.client.key("n")
    self.message("hello")
    self.assertEqual(self.shows("hello"), self.full(
      (" msg ", ON, INFO), (" hello", FG, S1), cols=cols))

  def test_the_plain_tier(self):
    h.tmux("set", "-g", "@onebar_icons", "plain")
    self.draw()
    self.assertPlain()

  def test_a_narrow_client_is_plain_and_keeps_its_second_row(self):
    self.draw(62)
    self.assertTrue(h.wait_for(lambda: "rgt" in self.row(1)))
    second = self.row(1, styled=True)
    self.assertEqual(self.prompt(":", want="cmd", n=2)[0], (" cmd ", ON, PURPLE))
    self.assertEqual(self.row(1, styled=True), second)
    self.client.key("C-c")
    self.shows("w1", n=2)

  def test_a_top_row_leaves_the_tabs_in_place(self):
    self.tile("top", "side=top\nicon=T\ncolor=blue\ntext=top\n")
    self.draw()
    self.assertTrue(h.wait_for(lambda: "top" in self.row(2)))
    tabs = self.row(1, styled=True)
    self.prompt(":", want="cmd", n=2)
    self.assertNotIn("top", self.row(2))
    self.assertEqual(self.row(1, styled=True), tabs)


class OwnershipTest(PromptBase):
  viewer = h.Client

  def setUp(self):
    super().setUp()
    self.opts = OPTS if self.has_format else STYLES
    self.defaults = self.values()

  def values(self):
    return [self.opt(o) for o in self.opts]

  def leftovers(self):
    return [l for l in h.tmux("show", "-g")[1].splitlines() if l.startswith("@onebar__last_")]

  def test_tmuxs_defaults_are_replaced(self):
    self.build()
    for value, default in zip(self.values(), self.defaults):
      self.assertNotEqual(value, default)
    text = FG if self.has_format else PURPLE
    self.assertEqual(self.opt("message-style"), "fg=%s,bg=%s,fill=%s" % (text, S1, S1))
    self.assertEqual(self.opt("message-command-style"), "fg=%s,bg=%s,fill=%s" % (DIM, S1, S1))

  def test_a_second_rebuild_changes_nothing(self):
    self.build()
    first = self.values()
    self.rebuild()
    self.assertEqual(self.values(), first)

  def test_one_value_of_the_user_keeps_all_of_them(self):
    for opt in self.opts:
      for name in self.opts:
        h.tmux("set", "-gu", name)
      h.tmux("set", "-g", opt, "fg=red")
      want = ["fg=red" if name == opt else d for name, d in zip(self.opts, self.defaults)]
      self.build()
      self.assertEqual(self.values(), want, opt)
      self.assertEqual(self.leftovers(), [])

  def test_a_value_set_after_onebar_wins_at_the_next_rebuild(self):
    self.build()
    h.tmux("set", "-g", "message-style", "bg=blue")
    self.rebuild()
    self.assertEqual(self.values(), ["bg=blue"] + self.defaults[1:])
    h.tmux("set", "-gu", "message-style")
    self.rebuild()
    self.assertIn(S1, self.opt("message-style"))
    self.assertIn(S1, self.opt("message-command-style"))

  def test_off_gives_tmuxs_own_prompt_back(self):
    self.build()
    h.tmux("set", "-g", "@onebar_prompt_bar", "off")
    self.rebuild()
    self.assertEqual(self.values(), self.defaults)
    self.assertEqual(self.leftovers(), [])
    h.tmux("set", "-g", "@onebar_prompt_bar", "on")
    self.rebuild()
    self.assertIn(S1, self.opt("message-style"))

  def test_a_theme_change_follows_at_the_rebuild(self):
    self.build()
    h.tmux("set", "-g", "@onebar_palette",
           self.write("p.env", "surface_1=#010101\nfg=#020202\npurple=#030303\nfg_dim=#040404\n"))
    self.rebuild()
    text = "#020202" if self.has_format else "#030303"
    self.assertEqual(self.opt("message-style"), "fg=%s,bg=#010101,fill=#010101" % text)
    self.assertEqual(self.opt("message-command-style"), "fg=#040404,bg=#010101,fill=#010101")
    if self.has_format:
      self.assertIn("#[bg=#030303]", self.opt("message-format"))
      self.assertNotIn(PURPLE, self.opt("message-format"))


if __name__ == "__main__":
  unittest.main()
