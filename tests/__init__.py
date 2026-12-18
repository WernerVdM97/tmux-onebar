import atexit, os, shutil, tempfile
for _k in ("TMUX", "TMUX_PANE", "ONEBAR_SOCKET", "ONEBAR_PALETTE"):
  os.environ.pop(_k, None)
# Nothing in the suite may touch the real home: HOME and every XDG folder point at a
# temporary root for the whole run (test_isolation pins it).
ROOT = tempfile.mkdtemp(prefix="obtest-root")
atexit.register(shutil.rmtree, ROOT, True)
os.environ["HOME"] = os.path.join(ROOT, "home")
os.makedirs(os.environ["HOME"])
for _k, _d in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
               ("XDG_DATA_HOME", ".local/share"), ("XDG_CACHE_HOME", ".cache")):
  os.environ[_k] = os.path.join(os.environ["HOME"], _d)

# Hang guard: a test that blocks fails after HARD_LIMIT seconds instead of hanging the run.
import signal, unittest
HARD_LIMIT = 60
if hasattr(signal, "SIGALRM") and not getattr(unittest.TestCase, "_onebar_guarded", False):
  _run = unittest.TestCase.run

  def _guarded_run(self, result=None):
    try:
      limit = int(os.environ.get("ONEBAR_TEST_LIMIT") or HARD_LIMIT)
    except ValueError:
      limit = HARD_LIMIT

    def _hung(*_):
      raise AssertionError("test exceeded %d s and was stopped (hung?)" % limit)
    old = signal.signal(signal.SIGALRM, _hung)
    signal.alarm(limit)
    try:
      return _run(self, result)
    finally:
      signal.alarm(0)
      signal.signal(signal.SIGALRM, old)

  unittest.TestCase.run = _guarded_run
  unittest.TestCase._onebar_guarded = True
