"""Copy mode may change the colours of the bar, never the place of anything on it."""
import os
import time
import unittest

from tests import tmuxharness as h
from tests.test_render import ACCENT, BG, FG, ON, RenderBase

DEFAULT_RENAME = "#{?pane_in_mode,[tmux],#{pane_current_command}}#{?pane_dead,[dead],}"
OLDER_RENAME = "#{pane_current_command}#{?pane_dead,[dead],}"
RENAME = ("#{P:#{?#{==:#{pane_index},#{pane-base-index}},"
          "#{pane_current_command}#{?pane_dead,[dead],},}}")
# tmux renames an automatic window at most twice a second
SETTLE = 0.8


class CopyModeBase(RenderBase):
  viewer = h.Screen

  def setUp(self):
    super().setUp()
    self.tile("lft", "side=left\nicon=L\ncolor=red\ntext=a  b\n")
    self.tile("rgt", "side=right\nicon=\\xee\\x9d\\xa5\ncolor=green\ntext=two  spaces   here\n")
    # the vi keys most people bind; tmux's own Escape only clears the selection
    h.tmux("set", "-g", "mode-keys", "vi")
    h.tmux("bind", "-T", "copy-mode-vi", "Escape", "send-keys", "-X", "cancel")
    h.tmux("bind", "-T", "copy-mode-vi", "y", "send-keys", "-X", "copy-selection-and-cancel")
    h.tmux("set", "-g", "mouse", "on")
    self.build(100)
    self.assertTrue(h.wait_for(lambda: "w2" in self.bar()[-1]), "the bar was not drawn")

  def bar(self, styled=False):
    return self.client.lines(2 if self.opt("status", "-t=t:") == "2" else 1, styled)

  def opt(self, name, scope="-g"):
    if scope.startswith("-t"):
      return h.tmux("show", "-A", scope, "-v", name)[1].strip()
    return super().opt(name, scope)

  def settled(self, styled=False):
    time.sleep(SETTLE)
    return self.bar(styled)

  def modes(self, win="w0"):
    return h.tmux("display", "-p", "-t", self.pane(win), "#{pane_in_mode}")[1].strip()

  def enter(self, win="w0"):
    h.tmux("copy-mode", "-t", self.pane(win))
    self.assertNotEqual(self.modes(win), "0")

  def leave(self, win="w0"):
    h.tmux("send-keys", "-t", self.pane(win), "-X", "cancel")
    self.assertEqual(self.modes(win), "0")

  def ring(self, win):
    tty = h.tmux("display", "-p", "-t", self.pane(win), "#{pane_tty}")[1].strip()
    fd = os.open(tty, os.O_WRONLY | os.O_NOCTTY)
    os.write(fd, b"\a")
    os.close(fd)
    self.assertTrue(h.wait_for(lambda: self.expand("#{window_bell_flag}", win) == "1"))

  def assertBarStays(self, win="w0"):
    before, before_styled = self.settled(), self.bar(styled=True)
    self.enter(win)
    self.assertEqual(self.settled(), before)
    self.assertNotEqual(self.bar(styled=True), before_styled)
    self.leave(win)
    self.assertEqual(self.settled(), before)
    self.assertEqual(self.bar(styled=True), before_styled)


class ColumnsTest(CopyModeBase):
  def test_a_window_with_a_fixed_name(self):
    self.assertBarStays()

  def test_a_window_named_after_its_command(self):
    h.tmux("new-window", "-t", "t:", "sh")
    self.assertEqual(h.tmux("display", "-p", "-t", "t:", "#{automatic-rename}")[1].strip(), "1")
    before = self.settled()
    h.tmux("copy-mode", "-t", "t:")
    self.assertEqual(self.settled(), before)
    h.tmux("send-keys", "-t", "t:", "-X", "cancel")
    self.assertEqual(self.settled(), before)

  def test_tabs_with_icons_and_notes(self):
    for win in ("w0", "w1"):
      h.tmux("set", "-w", "-t", "t:" + win, "@onebar_tab_icon", "purple:A yellow:B")
      h.tmux("set", "-w", "-t", "t:" + win, "@onebar_tab_note", "30%  +1")
    self.assertBarStays()

  def test_a_belled_tab(self):
    h.tmux("set", "-w", "-t", "t:w1", "@onebar_tab_icon", "purple:A yellow:B")
    h.tmux("set", "-w", "-t", "t:w1", "@onebar_tab_note", "n")
    self.ring("w1")
    self.assertBarStays()

  def test_another_window_left_in_copy_mode(self):
    before, before_styled = self.settled(), self.bar(styled=True)
    self.enter("w1")
    self.assertEqual(self.settled(), before)
    # a window you are not looking at has no say in the colours either
    self.assertEqual(self.bar(styled=True), before_styled)
    self.assertBarStays()

  def test_the_narrow_layout(self):
    self.width(62)
    self.assertTrue(h.wait_for(lambda: self.opt("status", "-t=t:") == "2"))
    self.assertIn("two  spaces", self.settled()[1])
    self.assertBarStays()

  def test_the_top_row(self):
    self.tile("v", "side=top\nicon=T\ncolor=blue\ntext=v  t\n")
    self.tile("w", "side=top-right\nicon=R\ncolor=blue\ntext=r  t\n")
    self.rebuild()
    self.assertIn("v  t", self.settled()[0])
    self.assertBarStays()


class LeavingTest(CopyModeBase):
  """However copy mode ends, the bar is exactly what it was."""

  def setUp(self):
    super().setUp()
    self.before = self.settled(styled=True)

  def start(self):
    self.client.key("C-b", "[")
    self.assertTrue(h.wait_for(lambda: self.modes() == "1"), "copy mode did not start")
    self.assertTrue(h.wait_for(lambda: self.bar(styled=True) != self.before), "the bar is not muted")

  def assertBack(self):
    self.assertTrue(h.wait_for(lambda: self.modes() == "0"), "still in a mode")
    self.assertTrue(h.wait_for(lambda: self.bar(styled=True) == self.before, timeout=2.0),
                    self.bar(styled=True))
    self.assertEqual(self.settled(styled=True), self.before)

  def test_escape(self):
    self.start()
    self.client.key("Escape")
    self.assertBack()

  def test_q(self):
    self.start()
    self.client.key("q")
    self.assertBack()

  def test_a_yank(self):
    # tmux picks vi or emacs keys from $EDITOR
    h.tmux("set", "-gw", "mode-keys", "vi")
    self.addCleanup(h.tmux, "set", "-gwu", "mode-keys")
    self.start()
    # Apart: keys that arrive together count as a paste (assume-paste-time)
    for key in ("Space", "h", "Enter"):
      self.client.key(key)
      time.sleep(0.1)
    self.assertBack()

  def test_the_mouse_wheel(self):
    h.tmux("send-keys", "-t", self.pane("w0"), "seq 100", "Enter")
    time.sleep(0.3)
    self.client.send("\x1b[<64;5;5M")
    self.assertTrue(h.wait_for(lambda: self.modes() == "1"), "the wheel did not start copy mode")
    self.assertTrue(h.wait_for(lambda: self.bar(styled=True) != self.before), "the bar is not muted")
    self.client.send("\x1b[<65;5;5M" * 3)
    self.assertBack()

  def test_switching_to_another_window(self):
    h.tmux("select-window", "-t", "t:w1")
    there = self.settled(styled=True)
    h.tmux("select-window", "-t", "t:w0")
    self.start()
    h.tmux("select-window", "-t", "t:w1")
    self.assertEqual(self.settled(styled=True), there)

  def test_switching_to_another_pane(self):
    h.tmux("split-window", "-t", "t:w0")
    h.tmux("select-pane", "-t", "t:w0.0")
    self.start()
    h.tmux("select-pane", "-t", "t:w0.1")
    self.assertEqual(self.settled(styled=True), self.before)

  def test_copy_mode_over_view_mode_needs_both_left(self):
    h.tmux("run-shell", "-t", self.pane("w0"), "echo hello")
    self.assertTrue(h.wait_for(lambda: self.modes() == "1"))
    self.client.key("C-b", "[")
    self.assertTrue(h.wait_for(lambda: self.modes() == "2"))
    self.client.key("Escape")
    self.assertTrue(h.wait_for(lambda: self.modes() == "1"))
    self.assertNotEqual(self.settled(styled=True), self.before)
    self.client.key("Escape")
    self.assertBack()


class ScopeTest(CopyModeBase):
  def test_the_whole_bar_follows_the_window_on_screen(self):
    self.enter("w0")
    for win in ("w0", "w1", "w2"):
      self.assertEqual(self.expand("#{E:window-status-format}", win),
                       "#[fg=%s] %s  %s " % (ON, win[1], win))
      self.assertEqual(self.expand("#{E:status-style}", win), "bg=%s,fg=%s" % (ACCENT, ON))

  def test_a_picker_or_a_clock_does_not_mute(self):
    before = self.settled(styled=True)
    for cmd in ("choose-tree", "clock-mode"):
      h.tmux(cmd, "-t", self.pane("w0"))
      self.assertEqual(self.modes(), "1", cmd)
      self.assertEqual(self.settled(styled=True), before, cmd)
      self.assertEqual(self.expand("#{E:status-style}"), "bg=%s,fg=%s" % (BG, FG))
      h.tmux("send-keys", "-t", self.pane("w0"), "q")
      self.assertTrue(h.wait_for(lambda: self.modes() == "0"), cmd)


class RenameTest(RenderBase):
  def test_tmuxs_default_is_replaced(self):
    self.assertEqual(self.opt("automatic-rename-format"), DEFAULT_RENAME)
    self.build()
    self.assertEqual(self.opt("automatic-rename-format"), RENAME)
    self.rebuild()
    self.assertEqual(self.opt("automatic-rename-format"), RENAME)

  def test_an_older_onebars_value_is_replaced(self):
    h.tmux("set", "-g", "automatic-rename-format", OLDER_RENAME)
    self.build()
    self.assertEqual(self.opt("automatic-rename-format"), RENAME)

  def test_the_name_follows_the_first_pane_not_the_focused_one(self):
    self.build()
    for base in ("0", "1"):
      h.tmux("set", "-g", "pane-base-index", base)
      # both panes print: tmux only looks at a name again when the focused pane does
      win = h.tmux("new-window", "-P", "-F", "#{window_id}", "-t", "t:",
                   "exec perl -e '$|=1; while (1) {print qq(x\\n); select undef, undef, undef, 0.3}'")[1].strip()
      name = lambda: h.tmux("display", "-p", "-t", win, "#W")[1].strip()
      self.assertTrue(h.wait_for(lambda: name() == "perl"), name())
      h.tmux("split-window", "-t", win, "while sleep 0.3; do echo x; done")
      self.assertNotEqual(h.tmux("display", "-p", "-t", win, "#{pane_current_command}")[1].strip(), "perl")
      time.sleep(1.2)  # tmux renames at most twice a second
      self.assertEqual(name(), "perl")

  def test_a_value_the_user_set_is_kept(self):
    for value in ("#{pane_current_path}", "x" + DEFAULT_RENAME):
      h.tmux("set", "-g", "automatic-rename-format", value)
      self.build()
      self.assertEqual(self.opt("automatic-rename-format"), value)


if __name__ == "__main__":
  unittest.main()
