import os
import pwd
import subprocess
import unittest

import tests as suite
from tests import tmuxharness as h

REAL_HOME = pwd.getpwuid(os.getuid()).pw_dir
WATCHED = (".config/onebar", ".local/share/onebar", ".local/state/onebar", ".local/bin/onebar")


def snapshot():
  """lstat mtime of each watched path in the real home, and of everything under it."""
  out = {}
  for rel in WATCHED:
    path = os.path.join(REAL_HOME, rel)
    seen = {}
    if os.path.lexists(path):
      seen[path] = os.lstat(path).st_mtime_ns
      for d, dirs, files in os.walk(path):
        for n in dirs + files:
          p = os.path.join(d, n)
          seen[p] = os.lstat(p).st_mtime_ns
    out[rel] = seen
  return out


class IsolationTest(unittest.TestCase):
  def test_home_and_xdg_are_inside_the_temporary_root(self):
    self.assertNotEqual(os.path.realpath(os.environ["HOME"]), os.path.realpath(REAL_HOME))
    self.assertEqual(os.path.expanduser("~"), os.environ["HOME"])
    self.assertTrue(os.environ["HOME"].startswith(suite.ROOT))
    for key in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
      self.assertTrue(os.environ[key].startswith(os.environ["HOME"]), key)

  def test_no_tmux_variables_leak_in(self):
    for key in ("TMUX", "TMUX_PANE", "ONEBAR_SOCKET", "ONEBAR_PALETTE"):
      self.assertNotIn(key, os.environ)

  def test_the_command_leaves_the_real_home_alone(self):
    before = snapshot()
    for args in (["--version"], ["--help"]):
      subprocess.run([h.ONEBAR] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     timeout=30)
    self.assertEqual(snapshot(), before)

  def test_the_harness_uses_a_private_socket(self):
    self.assertTrue(h.SOCK.startswith("onebar-test-"))
    self.assertTrue(h.clean_env()["TMUX_TMPDIR"].startswith("/tmp/obt"))
    self.assertNotIn("TMUX", h.clean_env({"TMUX": "x,1,0"}))


class DefaultServerTest(unittest.TestCase):
  """The default tmux socket must be exactly as it was when the suite started."""

  def test_the_default_server_was_never_touched(self):
    self.assertTrue(h.default_server_untouched())


if __name__ == "__main__":
  unittest.main()
