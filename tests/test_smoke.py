import os
import subprocess
import unittest

from tests import tmuxharness as h

ROOT = h.ROOT


class VersionTest(unittest.TestCase):
  def test_version_comes_from_the_version_file(self):
    with open(os.path.join(ROOT, "VERSION")) as f:
      version = f.read().strip()
    p = subprocess.run([h.ONEBAR, "--version"], stdout=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    self.assertEqual((p.returncode, p.stdout), (0, "onebar %s\n" % version))

  def test_version_resolves_through_a_symlink(self):
    link = os.path.join(os.environ["HOME"], "onebar-link")
    os.symlink(h.ONEBAR, link)
    self.addCleanup(os.unlink, link)
    p = subprocess.run([link, "--version"], stdout=subprocess.PIPE, universal_newlines=True,
                       timeout=30)
    self.assertEqual(p.returncode, 0)
    self.assertTrue(p.stdout.startswith("onebar "))

  def test_unknown_command_fails(self):
    p = subprocess.run([h.ONEBAR, "nope"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    self.assertEqual(p.returncode, 2)
    self.assertIn("unknown command", p.stderr)


class LoadTest(h.ServerBase):
  def test_loading_the_plugin_sets_the_version_option(self):
    with open(os.path.join(ROOT, "VERSION")) as f:
      version = f.read().strip()
    self.assertEqual(self.opt("@onebar_version"), version)

  def test_loading_twice_is_harmless(self):
    self.run_plugin()
    self.run_plugin()
    self.assertNotEqual(self.opt("@onebar_version"), "")

  def test_rebuild_runs_from_the_command(self):
    self.assertEqual(self.onebar("rebuild")[0], 0)


if __name__ == "__main__":
  unittest.main()


class OldTmuxTest(h.ServerBase):
  """Below the minimum version onebar.tmux says so once and changes nothing."""

  load = False

  def fake_version(self, text):
    real = os.path.realpath(os.path.join(self.home, "bin", "tmux"))
    os.unlink(os.path.join(self.home, "bin", "tmux"))
    self.stub("tmux", 'if [ "$1" = -V ]; then echo "%s"; else exec "%s" "$@"; fi' % (text, real))

  def test_an_old_tmux_gets_one_message_and_no_changes(self):
    self.fake_version("tmux 3.1c")
    before = h.tmux("show", "-g")[1]
    rc, out, err = h.tmux("run-shell", h.PLUGIN)
    self.assertEqual(rc, 0, err)
    # with no client some tmux versions (3.3) put run-shell output in a view-mode pane instead
    if out:
      self.assertEqual(out.count("\n"), 1, out)
      self.assertIn("needs tmux 3.2 or newer (this is 3.1)", out)
    else:
      self.assertEqual(h.tmux("display", "-p", "#{pane_mode}")[1].strip(), "view-mode")
    self.assertEqual(h.tmux("show", "-g")[1], before)
    self.assertNotIn("MouseDown1StatusLeft", h.tmux("list-keys", "-T", "root")[1])
    self.assertEqual(h.tmux("show-hooks", "-g")[1].count("onebar"), 0)

  def test_the_minimum_itself_loads(self):
    self.fake_version("tmux 3.2a")
    rc, out, err = h.tmux("run-shell", h.PLUGIN)
    self.assertEqual((rc, out, err), (0, "", ""))
    self.assertNotEqual(self.opt("@onebar_version"), "")

  def test_a_version_that_does_not_parse_loads(self):
    self.fake_version("tmux master")
    rc, out, err = h.tmux("run-shell", h.PLUGIN)
    self.assertEqual((rc, out, err), (0, "", ""))
    self.assertNotEqual(self.opt("@onebar_version"), "")
