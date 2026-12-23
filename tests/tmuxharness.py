"""A private tmux server for the integration tests.

Every tmux call goes through `tmux()` or `Client`, which always pass `-L <private socket>` and
a private TMUX_TMPDIR, and drop TMUX and TMUX_PANE from the environment. So nothing here can
reach the default server, even through a bug: the default socket would be a fresh one inside
the private folder. The module snapshots the real default socket at import and
`default_server_untouched()` compares it afterwards.
"""
import atexit
import fcntl
import os
import pty
import re
import shutil
import signal
import struct
import sys
import subprocess
import tempfile
import termios
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "onebar.tmux")
ONEBAR = os.path.join(ROOT, "bin", "onebar")


def _sibling(name, marker):
  """Another repo's checkout next to this one, or None: a plain clone, or `base/` or `main/` in a
  folder of worktrees."""
  for rel in (("..", name), ("..", "..", name, "base"), ("..", "..", name, "main")):
    path = os.path.normpath(os.path.join(ROOT, *rel))
    if os.path.exists(os.path.join(path, marker)):
      return path


SWARMDECK = _sibling("swarmdeck", "swarmdeck.tmux")
needs_swarmdeck = unittest.skipUnless(SWARMDECK, "no swarmdeck checkout next to this one")
HAVE_TMUX = shutil.which("tmux") is not None
# tmux prints non-ASCII as \uXXXX escapes unless the locale is UTF-8
UTF8_LOCALE = "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"
TMUX_34 = HAVE_TMUX and subprocess.run(["tmux", "-V"], stdout=subprocess.PIPE).stdout.strip() == b"tmux 3.4"
SOCK = "onebar-test-%d" % os.getpid()

_real_default = os.path.join(os.environ.get("TMUX_TMPDIR") or "/tmp", "tmux-%d" % os.getuid(),
                             "default")


def _stat(path):
  try:
    st = os.stat(path)
  except OSError:
    return None
  return (st.st_ino, st.st_mtime_ns)


_default_before = _stat(_real_default)
_tmpdir = {}


def tmpdir():
  """TMUX_TMPDIR for this run: short, because a socket path is limited to about 100 bytes."""
  if "dir" not in _tmpdir:
    _tmpdir["dir"] = tempfile.mkdtemp(prefix="obt", dir="/tmp" if os.path.isdir("/tmp") else None)
  return _tmpdir["dir"]


def default_server_untouched():
  return _stat(_real_default) == _default_before


def cleanup():
  if "dir" in _tmpdir:
    shutil.rmtree(_tmpdir.pop("dir"), True)


atexit.register(cleanup)


def clean_env(env=None):
  out = {k: v for k, v in (env or os.environ).items() if k not in ("TMUX", "TMUX_PANE")}
  out["TMUX_TMPDIR"] = tmpdir()
  out["LC_ALL"] = UTF8_LOCALE
  return out


def tmux(*args, **kw):
  env = clean_env(kw.pop("env", None))
  p = subprocess.run(["tmux", "-L", SOCK] + list(args), stdin=subprocess.DEVNULL, env=env,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                     timeout=30, **kw)
  return p.returncode, p.stdout, p.stderr


class Client:
  """An attached tmux client on a pty, so #{client_width} exists."""

  def __init__(self, env, cols, rows=30, target="t"):
    self.master, slave = pty.openpty()
    self._size(self.master, cols, rows)
    self.proc = subprocess.Popen(["tmux", "-L", SOCK, "attach", "-t", target], stdin=slave,
                                 stdout=slave, stderr=slave, env=clean_env(env),
                                 start_new_session=True)
    os.close(slave)
    self.stop = False
    self.buf = bytearray()
    self.thread = threading.Thread(target=self._drain, daemon=True)
    self.thread.start()

  @staticmethod
  def _size(fd, cols, rows):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

  def _drain(self):
    while not self.stop:
      try:
        data = os.read(self.master, 65536)
        if not data:
          return
        self.buf += data
      except OSError:
        return

  def resize(self, cols, rows=30):
    self._size(self.master, cols, rows)
    self.proc.send_signal(signal.SIGWINCH)

  def send(self, data):
    os.write(self.master, data)

  def close(self):
    self.stop = True
    self.proc.kill()
    self.proc.wait(timeout=10)
    try:
      os.close(self.master)
    except OSError:
      pass


class Screen:
  """An attached client inside a second private server, so the drawn bar can be read as cells.

  Same interface as Client. The second server has its own private socket and no status line.
  """
  SOCK = SOCK + "-screen"

  def __init__(self, env, cols, rows=30, target="t"):
    self.env = clean_env(env)
    self._tmux("-f", "/dev/null", "new-session", "-d", "-s", "o", "-x", str(cols), "-y", str(rows),
               "exec env -u TMUX -u TMUX_PANE tmux -L %s attach -t %s" % (SOCK, target))
    self._tmux("set", "-g", "status", "off")
    self._tmux("set", "-ga", "terminal-overrides", ",*:Tc")
    self.resize(cols, rows)

  def _tmux(self, *args):
    p = subprocess.run(["tmux", "-L", self.SOCK] + list(args), stdin=subprocess.DEVNULL,
                       env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=30)
    if p.returncode != 0:
      raise AssertionError("screen: %s" % p.stderr)
    return p.stdout

  def resize(self, cols, rows=30):
    self._tmux("resize-window", "-t", "o", "-x", str(cols), "-y", str(rows))

  def key(self, *names):
    self._tmux("send-keys", "-t", "o", *names)

  def send(self, text):
    self._tmux("send-keys", "-t", "o", "-l", text)

  def lines(self, n=1, styled=False):
    """The last n lines on the screen, trailing spaces kept."""
    args = ["capture-pane", "-p", "-N", "-t", "o"] + (["-e"] if styled else [])
    return self._tmux(*args).split("\n")[:-1][-n:]

  def close(self):
    subprocess.run(["tmux", "-L", self.SOCK, "kill-server"], stdin=subprocess.DEVNULL,
                   env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)


def wait_for(fn, timeout=5.0, step=0.05):
  end = time.time() + timeout
  while time.time() < end:
    v = fn()
    if v:
      return v
    time.sleep(step)
  return fn()


@unittest.skipUnless(HAVE_TMUX, "tmux not installed")
class ServerBase(unittest.TestCase):
  """A throwaway server with a stubbed $HOME.

  `load` says whether onebar.tmux is run into the server (a test can start from a bare one).
  `~/bin` holds python3, tmux and whatever `stub()` writes, and is the whole PATH apart from
  /usr/bin and /bin, so no command the developer has installed can run. Stub every site-specific
  helper command here, never run the real one.
  """

  load = True
  # False points the bundled tile source at an empty folder, so a test sees only its own tiles
  bundled = False
  # Screen instead of Client when a test reads the drawn cells
  viewer = Client

  def setUp(self):
    self.home = tempfile.mkdtemp(prefix="obtest-home")
    self.addCleanup(shutil.rmtree, self.home, True)
    self.addCleanup(self.kill_server)
    os.mkdir(os.path.join(self.home, "bin"))
    self.env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
    for name, target in (("python3", sys.executable), ("tmux", shutil.which("tmux"))):
      os.symlink(target, os.path.join(self.home, "bin", name))
    self.env.update(HOME=self.home, XDG_CONFIG_HOME=os.path.join(self.home, ".config"),
                    XDG_DATA_HOME=os.path.join(self.home, ".local", "share"),
                    XDG_STATE_HOME=os.path.join(self.home, ".local", "state"),
                    XDG_CACHE_HOME=os.path.join(self.home, ".cache"),
                    TERM="xterm-256color",
                    PATH=os.path.join(self.home, "bin") + os.pathsep + "/usr/bin:/bin",
                    ONEBAR_SOCKET=SOCK)
    self.env.pop("ONEBAR_PALETTE", None)
    if self.bundled:
      self.env.pop("ONEBAR_BUNDLED_TILES", None)
    else:
      self.env["ONEBAR_BUNDLED_TILES"] = os.path.join(self.home, "no-bundled-tiles")
    # a private copy of the registry, so a test can add entries without touching the repo
    self.registry = os.path.join(self.home, "registry")
    shutil.copytree(os.path.join(ROOT, "registry"), self.registry)
    self.env["ONEBAR_REGISTRY_DIR"] = self.registry
    self.client = None
    self.start_server()
    for n in ("w1", "w2"):
      self.assertEqual(tmux("new-window", "-d", "-n", n, "-t", "t:")[0], 0)
    if self.load:
      self.run_plugin()

  def start_server(self, conf="/dev/null"):
    def start():
      return subprocess.run(["tmux", "-L", SOCK, "-f", conf, "new-session", "-d", "-s", "t",
                             "-x", "120", "-y", "30", "-n", "w0"], env=clean_env(self.env),
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
    # a server recreated on the socket the previous test just killed can lose a race
    # ("server exited unexpectedly"); retry that one message, every other failure is real
    p = start()
    for _ in range(3):
      if p.returncode == 0 or "server exited unexpectedly" not in p.stderr:
        break
      time.sleep(0.2)
      p = start()
    self.assertEqual(p.returncode, 0, p.stderr)

  def run_plugin(self):
    """What `run-shell onebar.tmux` in a tmux.conf does, on the private server."""
    rc, out, err = tmux("run-shell", PLUGIN)
    self.assertEqual((rc, out, err), (0, "", ""))

  def kill_server(self):
    if self.client:
      self.client.close()
    subprocess.run(["tmux", "-L", SOCK, "kill-server"], stdin=subprocess.DEVNULL,
                   env=clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=30)

  def stub(self, name, body):
    path = os.path.join(self.home, "bin", name)
    with open(path, "w") as f:
      f.write("#!/bin/sh\n%s\n" % body)
    os.chmod(path, 0o755)

  def write(self, rel, text, mode=None):
    """A file under the temporary home, parents created."""
    path = os.path.join(self.home, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
      f.write(text)
    if mode:
      os.chmod(path, mode)
    return path

  def onebar(self, *args):
    """bin/onebar against the private server, with the stubbed environment."""
    p = subprocess.run([ONEBAR] + list(args), stdin=subprocess.DEVNULL,
                       env=clean_env(self.env), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
    return p.returncode, p.stdout, p.stderr

  def attach(self, cols=100, rows=30):
    self.client = self.viewer(self.env, cols, rows)
    self.cname = wait_for(lambda: tmux("list-clients", "-F", "#{client_name}")[1].split()[:1])[0]
    return self.client

  def width(self, cols):
    self.client.resize(cols)
    def current():
      for line in tmux("list-clients", "-F", "#{client_name} #{client_width}")[1].splitlines():
        name, _, w = line.rpartition(" ")
        if name == self.cname:
          return w
    ok = wait_for(lambda: current() == str(cols))
    self.assertTrue(ok, "client did not resize to %d" % cols)

  def opt(self, name, scope="-g"):
    out = tmux("show", scope, "-v", name)[1].rstrip("\n")
    # tmux 3.4 prints $name as \$name
    return re.sub(r"\\(\$[A-Za-z_{])", r"\1", out) if TMUX_34 else out

  def pane(self, win):
    return tmux("list-panes", "-t", "t:" + win, "-F", "#{pane_id}")[1].split()[0]

  def expand(self, fmt, win="w1"):
    rc, out, err = tmux("display", "-p", "-c", self.cname, "-t", self.pane(win), fmt)
    if rc != 0 and "usage" in err:
      # tmux 3.2 refuses -c together with -t; the pane's session then picks its own client
      rc, out, err = tmux("display", "-p", "-t", self.pane(win), fmt)
    self.assertEqual(rc, 0, err)
    return out.rstrip("\n")

  def hooks(self, scope):
    return tmux("show-hooks", scope)[1]

  def all_hooks(self):
    return self.hooks("-g") + self.hooks("-gw")
