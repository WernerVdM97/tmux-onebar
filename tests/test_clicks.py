"""Clickable tiles. Clicks are the mouse bytes a terminal sends, typed into an attached client, so
tmux's own parser and range lookup run."""
import os
import re
import subprocess
import time
import unittest

from tests import tmuxharness as h
from tests.test_docs import markdown_files
from tests.test_render import RenderBase

KEY = "MouseDown1Status"
# tmux's other defaults for the status line; the last is new in 3.7
OTHERS = ("WheelUpStatus", "WheelDownStatus", "MouseDown3Status", "M-MouseDown3Status", "C-MouseDown1Status")


def _ranges():
  out = subprocess.run(["tmux", "-V"], stdout=subprocess.PIPE, universal_newlines=True).stdout if h.HAVE_TMUX else ""
  m = re.search(r"(\d+)\.(\d+)", out)
  return not m or (int(m.group(1)), int(m.group(2))) >= (3, 4)


needs_ranges = unittest.skipUnless(_ranges(), "tmux before 3.4 has no user ranges")


class ClickBase(RenderBase):
  viewer = h.Screen

  def setUp(self):
    super().setUp()
    h.tmux("set", "-g", "mouse", "on")

  def bound(self, key=KEY):
    """What a mouse key runs, empty when it is not bound."""
    m = re.search(r"(?m)^bind-key +(?:-r +)?-T root +%s +(.*)$" % key, h.tmux("list-keys", "-T", "root")[1])
    return m.group(1) if m else ""

  def bind(self, line):
    """A line of tmux.conf."""
    self.assertEqual(h.tmux("source-file", self.write("bind.conf", line + "\n"))[0], 0)

  def drawn(self, text):
    """Where `text` is on the bar, as (column, row) from 1."""
    lines = self.client.lines(30)
    for row in range(len(lines) - 1, -1, -1):
      if text in lines[row]:
        return lines[row].index(text) + 1, row + 1

  def press(self, x, y):
    for end in "Mm":
      self.client.send("\x1b[<0;%d;%d%s" % (x, y, end))
    time.sleep(0.4)  # a second press sooner would be a double click

  def click(self, text):
    at = h.wait_for(lambda: self.drawn(text))
    self.assertTrue(at, "%r is not on the bar: %r" % (text, self.client.lines(2)))
    self.press(*at)

  def button(self, code, text):
    """Another button on `text`: 2 right, 10 meta and right, 16 ctrl and left, 64 and 65 the wheel."""
    at = h.wait_for(lambda: self.drawn(text))
    self.assertTrue(at, "%r is not on the bar: %r" % (text, self.client.lines(2)))
    self.client.send("\x1b[<%d;%d;%dM" % ((code,) + at))
    time.sleep(0.4)

  def menu(self):
    return "Respawn" in "\n".join(self.client.lines(30))

  def windows(self):
    return h.tmux("list-windows", "-t", "t", "-F", "#W#{window_active}")[1].split()

  def hit(self):
    return self.opt("@hit")

  def window(self):
    return h.tmux("display", "-p", "-t", "t:", "#W")[1].strip()

  def assertTabsWork(self):
    for win in ("w2", "w0"):
      self.click(win)
      self.assertTrue(h.wait_for(lambda: self.window() == win), "a click on %s went to %s" % (win, self.window()))

  def notes(self):
    return self.onebar("doctor")[1]


@needs_ranges
class ClickTest(ClickBase):
  def test_a_click_runs_the_tiles_command_and_tabs_still_switch(self):
    self.tile("one", "rank=1\ntext=first\nclick=set -g @hit one\n")
    self.tile("two", "rank=2\ntext=second\nclick=set -g @hit two\n")
    self.tile("not", "rank=3\ntext=third\n")
    self.build(100)
    self.click("second")
    self.assertEqual(self.hit(), "two")
    self.click("first")
    self.assertEqual(self.hit(), "one")
    h.tmux("set", "-g", "@hit", "")
    self.click("third")
    self.press(60, 30)  # empty bar
    self.assertEqual(self.hit(), "")
    self.assertTabsWork()

  def test_the_command_sees_the_client_and_its_formats(self):
    self.tile("one", "text=first\nclick=set -gF @hit '#{client_name} #{client_width} #{window_name}'\n")
    self.build(97)
    self.click("first")
    self.assertEqual(self.hit(), "%s 97 w0" % self.cname)

  def test_several_commands_quotes_and_a_shell(self):
    self.tile("one", "text=first\nclick=set -g @a \"it's; {ok}, #{x}\" ; run-shell 'echo \"$HOME\" > \"$HOME/ran\"' ; set -g @hit done;\n")
    self.build()
    self.click("first")
    self.assertTrue(h.wait_for(lambda: self.hit() == "done"))
    self.assertEqual(self.opt("@a"), "it's; {ok}, #{x}")
    with open(os.path.join(self.home, "ran")) as f:
      self.assertEqual(f.read().strip(), self.home)

  def test_a_popup_opens_on_the_client_that_clicked(self):
    self.tile("one", "text=first\nclick=run -C \"display-popup -E -w '#{e|/:#{client_width},2}' -h 6 "
                     "'echo POP#{client_width}MARK; sleep 20'\"\n")
    self.build(100)
    other = h.Client(self.env, 90)
    self.addCleanup(other.close)
    self.assertTrue(h.wait_for(lambda: len(h.tmux("list-clients")[1].splitlines()) == 2))
    self.click("first")
    self.assertTrue(h.wait_for(lambda: "POP100MARK" in "\n".join(self.client.lines(30))), self.client.lines(30))
    self.assertNotIn(b"MARK", bytes(other.buf))

  def test_every_place_a_tile_is_drawn(self):
    h.tmux("set", "-g", "status-position", "top")
    for side in ("left", "right", "top", "top-right"):
      self.tile(side, "side=%s\nplain=%s\ntext=<%s>\nclick=set -gF @hit '#{client_width} %s'\n" % (side, side[-3:] * 2, side, side))
    self.build(100)
    for side in ("left", "right", "top", "top-right"):
      self.click("<%s>" % side)
      self.assertEqual(self.hit(), "100 " + side)
    self.assertTabsWork()
    self.width(62)  # the right group on a row of its own, in plain form
    self.assertTrue(h.wait_for(lambda: self.drawn("ghtght")))
    self.click("ghtght")
    self.assertIn(self.hit(), ("62 right", "62 top-right"))
    self.click("<left>")
    self.assertEqual(self.hit(), "62 left")
    self.assertTabsWork()

  def test_a_tile_does_not_take_the_clicks_beside_it(self):
    self.tile("lft", "side=left\nrank=9\ntext=lll\nclick=set -g @hit lft\n")
    self.tile("lnx", "side=left\nrank=1\ntext=next\n")
    self.tile("rgt", "rank=1\ntext=rrr\nclick=set -g @hit rgt\n")
    self.tile("rnx", "rank=9\ntext=edge\n")
    self.build(100)
    for key in ("StatusLeft", "StatusRight"):
      self.bind("bind -T root MouseDown1%s set -g @hit %s" % (key, key))
    for text, want in (("next", "StatusLeft"), ("edge", "StatusRight"), ("lll", "lft"), ("rrr", "rgt")):
      self.click(text)
      self.assertEqual(self.hit(), want, text)

  def test_a_click_works_while_copy_mode_mutes_the_bar(self):
    self.tile("one", "text=#[fg=red]#[reverse]fi#[noreverse]rst\nclick=set -g @hit one\n")
    self.tile("low", "rank=1\nside=top\ntext=#[nobold]upper\nclick=set -g @hit low\n")
    self.build()
    h.tmux("copy-mode", "-t", self.pane("w0"))
    self.assertNotIn("reverse", self.expand("#{E:status-right}", "w0"))
    for text, want in (("first", "one"), ("upper", "low")):
      self.click(text)
      self.assertEqual(self.hit(), want)
    self.press(60, 29)  # beside the tile on the top row
    self.assertEqual(self.hit(), "low")
    self.assertTabsWork()

  def test_a_tile_called_like_one_of_tmuxs_ranges(self):
    self.tile("window", "text=mine\nclick=set -g @hit window\n")
    self.build()
    self.assertTabsWork()
    self.assertEqual(self.opt("@hit"), "")
    self.click("mine")
    self.assertEqual(self.hit(), "window")

  def test_an_override_changes_the_click(self):
    self.tile("one", "text=first\nclick=set -g @hit file\n")
    h.tmux("set", "-g", "@onebar_one_click", "set -g @hit option")
    self.build()
    self.click("first")
    self.assertEqual(self.hit(), "option")

  def test_a_hidden_tile_takes_no_clicks(self):
    self.tile("one", "text=first\nclick=set -g @hit one\nstate=#{@st}\n")
    h.tmux("set", "-g", "@st", "x")
    self.build()
    at = h.wait_for(lambda: self.drawn("first"))
    for hide, show in (("@st", "x"), ("@onebar_one", "on")):
      h.tmux("set", "-g", hide, "" if hide == "@st" else "off")
      self.assertTrue(h.wait_for(lambda: not self.drawn("first")))
      self.press(*at)
      self.assertEqual(self.hit(), "")
      h.tmux("set", "-g", hide, show)
      self.assertTrue(h.wait_for(lambda: self.drawn("first")))
    self.click("first")
    self.assertEqual(self.hit(), "one")

  def test_the_wheel_and_other_buttons_leave_the_windows_alone(self):
    self.tile("one", "rank=1\ntext=first\nclick=set -g @hit '1,}'\n")
    self.tile("two", "rank=2\ntext=plain\n")
    self.build()
    self.click("w1")
    before = self.windows()
    for code in (64, 65, 2, 10, 16):
      for text in ("first", "plain"):
        self.button(code, text)
        self.assertEqual((self.windows(), self.menu(), self.hit()), (before, False, ""), (code, text))
    self.button(64, "w2")  # on a tab they still work
    self.assertEqual(self.window(), "w0")
    self.button(65, "w2")
    self.assertEqual(self.window(), "w1")
    self.button(2, "w2")
    self.assertTrue(h.wait_for(self.menu))
    self.assertIn("2:w2", "\n".join(self.client.lines(30)))
    self.client.key("Escape")
    self.assertTrue(h.wait_for(lambda: not self.menu()))
    self.click("first")
    self.assertEqual(self.hit(), "1,}")

  def config(self, *after):
    """A fresh server whose tmux.conf has these lines after onebar's."""
    self.kill_server()
    self.client = None
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    conf = self.write("tmux.conf", "\n".join(("set -g mouse on", "run-shell '%s'" % h.PLUGIN) + after) + "\n")
    self.start_server(conf)
    h.tmux("new-window", "-d", "-n", "w2", "-t", "t:")
    self.assertTrue(h.wait_for(lambda: self.opt("@onebar_right")))
    self.attach(100)
    return conf

  def test_a_server_that_loads_the_plugin_from_its_config(self):
    self.config()
    self.assertIn("onebar", self.bound())
    self.click("first")
    self.assertEqual(self.hit(), "one")
    self.assertTabsWork()

  OWN = ("bind -T root MouseDown1Status set -g @hit tab", "bind -T root MouseDown1StatusRight set -g @hit right")

  def assertOwn(self):
    """The user's two bindings run as if onebar had no clicks."""
    self.assertTrue(h.wait_for(lambda: "range" not in self.opt("@onebar_right"), 10), self.opt("@onebar_right"))
    self.click("first")
    self.assertEqual(self.hit(), "right")
    self.click("w2")
    self.assertEqual(self.hit(), "tab")
    self.assertNotIn("onebar", "".join(self.bound(k) for k in OTHERS))

  def test_a_binding_after_onebars_line_in_the_config(self):
    self.config(*self.OWN)
    self.assertOwn()

  def test_a_binding_added_after_onebars_line_and_loaded_again(self):
    conf = self.config()
    self.click("first")
    self.assertEqual(self.hit(), "one")
    with open(conf, "a") as f:
      f.write("\n".join(self.OWN) + "\n")
    h.tmux("source-file", conf, env=self.env)
    self.assertOwn()


@needs_ranges
class BindingTest(ClickBase):
  TILE = "text=first\nclick=set -g @hit one\n"

  def setUp(self):
    super().setUp()
    self.default = self.bound()
    self.assertRegex(self.default, r"^(select-window|switch-client) -t =$")

  def test_loading_twice_binds_once(self):
    self.tile("one", self.TILE)
    self.build()
    once = self.bound()
    self.assertIn("onebar", once)
    self.assertTrue(once.count(self.default) == 1, once)
    self.run_plugin()
    self.rebuild()
    self.assertEqual(self.bound(), once)

  def test_without_a_clickable_tile_the_key_is_left_alone(self):
    self.tile("one", "text=first\n")
    self.tile("two", "text=second\nclick=\n")
    self.build()
    self.assertEqual(self.bound(), self.default)
    self.assertNotIn("range", self.opt("@onebar_right"))
    self.assertNotIn("_click", h.tmux("show", "-g")[1])

  def test_a_removed_tile_hands_the_key_back(self):
    self.tile("one", self.TILE)
    self.build()
    os.unlink(os.path.join(self.tiles_dir, "one.tile"))
    self.rebuild()
    self.assertEqual(self.bound(), self.default)
    self.assertNotIn("onebar_clicked", h.tmux("show", "-g")[1])
    self.assertNotIn("onebar__c", h.tmux("show", "-g")[1])
    self.assertTabsWork()

  def test_the_off_switch(self):
    self.tile("one", self.TILE)
    self.build()
    h.tmux("set", "-g", "@onebar_click", "off")
    self.rebuild()
    self.assertEqual(self.bound(), self.default)
    self.assertNotIn("range", self.opt("@onebar_right"))
    self.click("first")
    self.assertEqual(self.hit(), "")
    self.assertTabsWork()
    self.assertRegex(self.notes(), r"(?m)^clicks +off \(@onebar_click\)$")
    h.tmux("set", "-gu", "@onebar_click")
    self.rebuild()
    self.click("first")
    self.assertEqual(self.hit(), "one")

  def test_a_custom_binding_is_left_alone(self):
    self.tile("one", self.TILE)
    for line in ("bind -T root MouseDown1Status set -g @hit mine",
                 "bind -r -T root MouseDown1Status { set -g @hit mine ; set -g @more 1 }",
                 "unbind -T root MouseDown1Status"):
      self.bind(line)
      before = self.bound()
      self.build()
      self.rebuild()
      self.assertEqual(self.bound(), before)
      self.assertNotIn("range", self.opt("@onebar_right"))
      h.tmux("set", "-g", "@hit", "")
      self.click("w2")
      self.assertEqual(self.hit(), "mine" if before else "")

  def test_the_other_keys_are_taken_once_and_handed_back(self):
    before = {k: self.bound(k) for k in OTHERS}
    self.assertTrue(all(before[k] for k in OTHERS[:4]), before)
    self.tile("one", self.TILE)
    self.build()
    taken = {k: self.bound(k) for k in OTHERS}
    for k in OTHERS:
      self.assertEqual(taken[k].count("onebar"), 1 if before[k] else 0, k)
      self.assertIn(before[k], taken[k])
    self.rebuild()
    self.assertEqual({k: self.bound(k) for k in OTHERS}, taken)
    h.tmux("set", "-g", "@onebar_click", "off")
    self.rebuild()
    self.assertEqual({k: self.bound(k) for k in OTHERS}, before)

  def test_the_other_keys_of_a_user_are_left_alone(self):
    self.tile("one", self.TILE)
    for key, cmd in (("WheelUpStatus", "previous-window -a"), ("WheelDownStatus", "next-window \\; set -g @hit x"),
                     ("MouseDown3Status", "display-menu -T mine Kill X { kill-window }"), ("M-MouseDown3Status", "")):
      self.bind("bind -T root %s %s" % (key, cmd) if cmd else "unbind -T root " + key)
    before = {k: self.bound(k) for k in OTHERS[:4]}
    self.build()
    self.rebuild()
    self.assertEqual({k: self.bound(k) for k in OTHERS[:4]}, before)
    self.click("first")
    self.assertEqual(self.hit(), "one")

  def test_the_doctors_line_adds_the_tiles_to_a_custom_binding(self):
    self.tile("one", self.TILE)
    for line, want in (("bind -T root MouseDown1Status set -g @hit mine", "mine"),
                       ("bind -T root MouseDown1Status { set -g @more \"a; 'b' $\" ; set -g @hit mine }", "mine"),
                       ("unbind -T root MouseDown1Status", "")):
      self.bind(line)
      self.build()
      out = self.notes()
      self.assertRegex(out, r"(?m)^clicks +off, MouseDown1Status has a binding of your own\. To click one too")
      advice = re.search(r"(?m)^  (bind .*)$", out).group(1)
      self.bind(advice)
      wired = self.bound()
      self.rebuild()
      self.assertEqual(self.bound(), wired)
      self.assertRegex(self.notes(), r"(?m)^clicks +one$")
      h.tmux("set", "-g", "@hit", "")
      self.click("w2")
      self.assertEqual(self.hit(), want)
      self.click("first")
      self.assertEqual(self.hit(), "one")

  def test_a_binding_made_after_onebars_wins(self):
    self.tile("one", self.TILE)
    self.build()
    self.bind("bind -T root MouseDown1Status set -g @hit mine")
    self.rebuild()
    self.click("first")
    self.assertEqual(self.hit(), "")
    self.click("w2")
    self.assertEqual(self.hit(), "mine")

  def test_the_session_block_still_opens_the_picker(self):
    self.tile("one", self.TILE)
    self.build()
    self.assertEqual(self.bound("MouseDown1StatusLeft"), "choose-tree -Zs")


@needs_ranges
class CheckTest(ClickBase):
  """A click that cannot work is dropped and named; the tile and every other click stay."""

  def test_a_broken_command(self):
    for bad, why in (("dispaly-popup", "unknown command: dispaly-popup"), ("display-popup -Q", "unknown flag -Q"),
                     ("set -g @hit bad } {", "syntax error"), ("set -g @hit bad } { set -g @hit worse", "syntax error")):
      self.tile("bad", "rank=1\ntext=broken\nclick=%s\n" % bad)
      self.tile("one", "rank=2\ntext=first\nclick=set -g @hit one\n")
      self.build()
      self.assertRegex(self.notes(), r"(?m)^  note +bad \(user\): click ignored: .*%s" % re.escape(why))
      h.tmux("set", "-g", "@hit", "")
      self.click("broken")
      self.assertEqual(self.hit(), "", bad)
      self.click("first")
      self.assertEqual(self.hit(), "one", bad)
      self.assertTabsWork()

  def test_an_override_of_more_than_one_line(self):
    self.tile("one", "text=first\nclick=set -g @hit file\n")
    self.build()
    for locale in (h.UTF8_LOCALE, "C", ""):
      for value in ("set -g @hit one\nset -g @more 1", "\nset -g @hit one"):
        h.tmux("set", "-g", "@onebar_one_click", value)
        out = ""
        for cmd in ("rebuild", "doctor"):
          out = subprocess.run([h.ONEBAR, cmd], env=dict(h.clean_env(self.env), LC_ALL=locale), stdout=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, timeout=30).stdout.decode("utf-8", "replace")
        self.assertIn("one (user): click ignored: @onebar_one_click has more than one line, "
                      "put the commands on one with ; between them", out)
        self.click("first")
        self.assertEqual(self.hit(), "", value)
    h.tmux("set", "-g", "@onebar_one_click", "set -g @hit one ; set -g @more 1")
    self.rebuild()
    self.click("first")
    self.assertEqual((self.hit(), self.opt("@more")), ("one", "1"))

  def test_every_click_in_the_docs_parses(self):
    found = 0
    for path in markdown_files():
      with open(path) as f:
        text = f.read()
      for cmd in re.findall(r"(?m)^click=(.*)$", text) + re.findall(r"`click=([^`]*[^.`<>])`", text):
        found += 1
        self.tile("doc-%d" % found, "text=t%d\nclick=%s\n" % (found, cmd))
    self.assertGreaterEqual(found, 2)
    self.build()
    self.assertNotIn("click ignored", self.notes())
    for n in range(1, found + 1):
      self.assertIn("range=user|_doc-%d]" % n, self.opt("@onebar_right"))

  def test_a_name_longer_than_a_range_can_hold(self):
    self.tile("fourteen-bytes", "rank=1\ntext=fits\nclick=set -g @hit fits\n")
    self.tile("fifteen-bytes-x", "rank=2\ntext=long\nclick=set -g @hit long\n")
    self.build()
    self.click("long")
    self.assertEqual(self.hit(), "")
    self.click("fits")
    self.assertEqual(self.hit(), "fits")
    self.assertIn("fifteen-bytes-x (user): click ignored: the name of a clickable tile has at most 14", self.notes())

  def test_the_check_leaves_nothing_behind(self):
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    self.build()
    self.assertNotIn("onebar-check", h.tmux("list-keys")[1])
    self.assertEqual(self.hit(), "")

  def test_doctor_says_when_the_key_is_not_bound_yet(self):
    self.build()
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    self.assertRegex(self.notes(), r"clicks +one\n  MouseDown1Status is still tmux's own: run onebar rebuild\n")
    self.rebuild()
    self.assertRegex(self.notes(), r"clicks +one\nforeign")

  def test_doctor_without_a_server(self):
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    self.kill_server()
    self.assertRegex(self.notes(), r"(?m)^clicks +no tmux server to check them on: one$")

  def test_doctor_without_clickable_tiles_does_not_mention_the_mouse(self):
    self.tile("one", "text=first\n")
    self.build()
    h.tmux("set", "-g", "mouse", "off")
    self.assertNotIn("mouse", self.notes())


@needs_ranges
class MouseTest(ClickBase):
  """The mouse is the user's: doctor prints the line that turns it on and changes nothing."""

  def server(self, *files):
    """A server that loaded these files (path under home, text) and has a clickable tile."""
    self.kill_server()
    paths = [self.write(rel, text) for rel, text in files]
    args = [a for p in paths for a in ("-f", p)] or ["-f", "/dev/null"]
    for _ in range(4):
      rc, _, err = h.tmux(*args, "new-session", "-d", "-s", "t", "cat", env=self.env)
      if rc == 0 or "server exited unexpectedly" not in err:
        break
      time.sleep(0.2)
    self.assertEqual(rc, 0, err)
    h.tmux("set", "-g", "mouse", "off")  # tmux 3.8 starts with it on
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    self.run_plugin()
    return paths

  def advice(self):
    rc, out, err = self.onebar("doctor")
    self.assertEqual((rc, err), (0, ""))
    m = re.search(r"(?m)^clicks +one\n  the mouse is off, so tmux sees no clicks\. (.*)\n  (.*)\nforeign", out)
    self.assertTrue(m, out)
    return m.groups()

  def paste(self, line):
    """Run the line in a shell of the user's, whose tmux is the private server."""
    real = os.path.realpath(os.path.join(self.home, "bin", "tmux"))
    os.unlink(os.path.join(self.home, "bin", "tmux"))
    self.stub("tmux", 'exec "%s" -L %s "$@"' % (real, h.SOCK))
    p = subprocess.run(["/bin/sh", "-c", line], env=h.clean_env(self.env), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    self.assertEqual((p.returncode, p.stdout), (0, b""))
    self.assertEqual(self.opt("mouse"), "on")
    self.assertNotIn("mouse is off", self.notes())

  def read(self, path):
    with open(path) as f:
      return f.read()

  def test_the_line_goes_to_the_file_tmux_loaded_last(self):
    first, last = self.server(("one.conf", "set -g @a 1\n"), ("dot files/it's $HOME.conf", "set -g @b 1\n"))
    why, line = self.advice()
    self.assertEqual(why, "To turn it on, now and for good:")
    self.assertRegex(line, r"^echo 'set -g mouse on' >> ~/dot.* && tmux set -g mouse on$")
    self.assertEqual((self.opt("mouse"), self.read(last)), ("off", "set -g @b 1\n"))  # only printed
    self.paste(line)
    self.assertEqual((self.read(first), self.read(last)), ("set -g @a 1\n", "set -g @b 1\nset -g mouse on\n"))

  def test_a_file_whose_last_line_is_not_ended(self):
    conf, = self.server(("tmux.conf", "set -g @a 1"))
    self.paste(self.advice()[1])
    self.assertEqual(self.read(conf), "set -g @a 1\nset -g mouse on\n")

  def test_an_accented_path_in_the_c_locale(self):
    self.server(("caf\u00e9.conf", ""))
    self.env["LC_ALL"] = "C"
    self.assertNotIn(".tmux.conf", self.advice()[1])

  def test_a_server_without_a_config_file(self):
    self.server()
    line = self.advice()[1]
    self.assertEqual(line, "echo 'set -g mouse on' >> ~/.tmux.conf && tmux set -g mouse on")
    self.paste(line)
    self.assertEqual(self.read(os.path.join(self.home, ".tmux.conf")), "set -g mouse on\n")

  @unittest.skipIf(os.getuid() == 0, "root can write everything")
  def test_a_file_that_cannot_be_written_is_passed_over(self):
    mine, system = self.server(("mine.conf", ""), ("system.conf", ""))
    os.chmod(system, 0o444)
    self.assertIn(">> ~/mine.conf &&", self.advice()[1])

  def test_a_config_that_turns_it_off(self):
    for text in ("set -g mouse on\n  set -g  mouse off # why\n", "\nset-option -gq mouse 'off'\n", "#\nset -g mouse no"):
      conf, = self.server(("my tmux.conf", text))
      why, line = self.advice()
      self.assertEqual(why, "~/my\\ tmux.conf turns it off in line 2. Change that line to on, then run:")
      self.assertEqual(line, "tmux set -g mouse on")
      self.assertEqual(self.read(conf), text)

  def test_a_config_that_turns_it_on(self):
    self.server(("tmux.conf", "set -g mouse off\nset -g mouse on # not mouse off\n# set -g mouse off\nbind m set -g mouse off\n"))
    why, line = self.advice()
    self.assertEqual(why, "~/tmux.conf turns it on in line 2, so only this server needs it:")
    self.assertEqual(line, "tmux set -g mouse on")
    self.paste(line)


class NoRangesTest(ClickBase):
  """tmux before 3.4: the bar is drawn as if no tile had a click."""

  def setUp(self):
    super().setUp()
    if _ranges():
      real = os.path.realpath(os.path.join(self.home, "bin", "tmux"))
      os.unlink(os.path.join(self.home, "bin", "tmux"))
      self.stub("tmux", 'case "$*" in *"display -p #{version}") echo 3.3a ;; *) exec "%s" "$@" ;; esac' % real)

  def test_an_old_tmux_keeps_its_binding_and_gets_no_ranges(self):
    self.tile("one", "text=first\nclick=set -g @hit one\n")
    before = self.bound()
    self.build()
    self.assertEqual(self.bound(), before)
    self.assertNotIn("range", self.opt("@onebar_right"))
    self.assertTabsWork()
    rc, out, _ = self.onebar("doctor")
    self.assertEqual(rc, 0)
    self.assertRegex(out, r"(?m)^clicks +need tmux 3\.4 or newer \(the server is 3\.\d\w?\): one$")


if __name__ == "__main__":
  unittest.main()
