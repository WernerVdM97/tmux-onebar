"""run.py, copied into a temporary folder with tiny test suites of its own. Never on the real suite, and
never with the real slot folder.

What a test here starts is killed when it ends.
"""
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

try:
  import fcntl
except ImportError:
  fcntl = None

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.py")
LIFE = 30  # outlives a run; what a run should have stopped is gone long before
spec = importlib.util.spec_from_file_location("runner_under_test", RUN)
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

HEAD = "import atexit, json, os, signal, subprocess, sys, time, unittest\n"
FINE = HEAD + """class A(unittest.TestCase):
  def test_fine(self):
    pass
"""
# notes where it runs and under what names, one line per test
WHERE = HEAD + """class A(unittest.TestCase):
  def test_where(self):
    with open(%r, "a") as f:
      f.write(json.dumps([__name__, self.id(), os.getcwd(), sys.path]) + "\\n")
"""
# its process and its name, one line per test
NOTES = HEAD + """class A(unittest.TestCase):
  def note(self):
    with open(%r, "a") as f:
      f.write("%%d %%s\\n" %% (os.getpid(), self.id()))
  test_one = test_two = lambda self: self.note()
class B(A):
  test_two = None
"""
# marks that it runs, waits for the files named, then logs when it began and ended
TIMED = HEAD + """class A(unittest.TestCase):
  def test_timed(self):
    start = time.clock_gettime(time.CLOCK_MONOTONIC)
    open(__file__ + ".up", "w").close()
    for name in %r:
      while not os.path.exists(os.path.join(os.path.dirname(__file__), name + ".up")):
        time.sleep(0.02)
    time.sleep(0.3)
    with open(%r, "a") as f:
      f.write("%%f %%f\\n" %% (start, time.clock_gettime(time.CLOCK_MONOTONIC)))
"""
# marks that its runner got as far as running it, or as listing it
UP = 'open(__file__ + ".up", "w").close()\n'
# starts a process in its group, says where it is, and waits to be stopped
STAYS = HEAD + """OUT = %r
def note(word):
  with open(OUT + "." + word, "w") as f:
    f.write("x")
class A(unittest.TestCase):
  @classmethod
  def tearDownClass(cls):
    note("class")
  def test_1_stays(self):
    self.addCleanup(note, "cleanup")
    p = subprocess.Popen(["/bin/sleep", "%d"])
    with open(OUT + ".new", "w") as f:
      json.dump([os.getpid(), p.pid, os.environ["TMPDIR"]], f)
    os.rename(OUT + ".new", OUT)
    time.sleep(%d)
  def test_2_later(self):
    note("later")
"""
DEAF = HEAD + """class A(unittest.TestCase):
  def test_deaf(self):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    with open(%r, "w") as f:
      f.write(str(os.getpid()))
    time.sleep(%d)
"""
# from inside a test: is the slot held, is its descriptor here, is TEST_SLOTS; then leaves an orphan behind
HELD = HEAD + """import fcntl
SLOT, OUT = %r, %r
def held():
  fd = os.open(SLOT, os.O_RDWR)
  try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
  except BlockingIOError:
    return True
  finally:
    os.close(fd)
  return False
def inherited():
  found = []
  for fd in range(3, 256):
    try:
      found.append(os.fstat(fd).st_ino)
    except OSError:
      pass
  return os.stat(SLOT).st_ino in found
def at_the_end():
  time.sleep(0.3)
  with open(OUT + ".end", "w") as f:
    json.dump(held(), f)
atexit.register(at_the_end)
class A(unittest.TestCase):
  def test_looks(self):
    seen = [held(), inherited(), "TEST_SLOTS" in os.environ]
    p = subprocess.Popen(["/bin/sleep", "%d"], start_new_session=True, close_fds=False, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(OUT, "w") as f:
      json.dump(seen + [p.pid], f)
"""
# a dozen tests in a row, which start to end once the first file given exists; each adds a line to the second
LONG = HEAD + """class A(unittest.TestCase):
  def note(self):
    while not os.path.exists(%r):
      time.sleep(0.02)
    time.sleep(0.2)
    with open(%r, "a") as f:
      f.write("long\\n")
"""


class Case(unittest.TestCase):
  def setUp(self):
    self.dir = os.path.realpath(tempfile.mkdtemp(prefix="runtest"))
    self.addCleanup(shutil.rmtree, self.dir, True)
    self.slots = os.path.join(self.dir, "slots")

  def path(self, *parts):
    return os.path.join(self.dir, *parts)

  def write(self, path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
      f.write(text)

  def read(self, path):
    with open(path) as f:
      return f.read()

  def build(self, files, project="proj", folder="tests", grace=None):
    """A package of these files beside a copy of run.py; the path of that copy."""
    tests = self.path(project, folder)
    for name, text in dict({"__init__.py": ""}, **files).items():
      self.write(os.path.join(tests, name), text)
    source = self.read(RUN)
    if grace is not None:
      source = re.sub(r"(?m)^GRACE = \d+", "GRACE = %d" % grace, source)
    self.write(os.path.join(tests, "run.py"), source)
    return os.path.join(tests, "run.py")

  def environment(self, **settings):
    env = {k: v for k, v in os.environ.items() if k not in ("TEST_JOBS", "TEST_SLOTS", "TEST_SLOTS_DIR")}
    env["TEST_SLOTS_DIR"] = self.slots
    env.update((k, str(v)) for k, v in settings.items())
    return env

  def start(self, command, cwd=None, **settings):
    p = subprocess.Popen([sys.executable] + command, cwd=cwd or self.dir, env=self.environment(**settings),
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         # a shell's background job ignores Ctrl-C, and so would this
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    self.addCleanup(p.stdout.close)
    self.addCleanup(p.wait)
    self.addCleanup(p.kill)
    return p

  def finish(self, p, timeout=LIFE):
    """(exit status, output) of a started run."""
    out = p.communicate(timeout=timeout)[0]
    return p.returncode, out.decode("utf-8", "replace")

  def run_it(self, runner, *args, **settings):
    return self.finish(self.start([runner] + list(args), **settings))

  def wait_for(self, path):
    end = time.monotonic() + LIFE
    while not os.path.exists(path):
      self.assertLess(time.monotonic(), end, "never appeared: " + path)
      time.sleep(0.02)

  def doomed(self, pid):
    """Kill this at the end, if the run did not."""
    def end():
      try:
        os.kill(pid, signal.SIGKILL)
      except (ProcessLookupError, PermissionError):
        pass
    self.addCleanup(end)
    return pid

  def assert_gone(self, pid):
    end = time.monotonic() + 10  # its new parent still has to reap it
    while True:
      try:
        os.kill(pid, 0)
      except ProcessLookupError:
        return
      self.assertLess(time.monotonic(), end, "process %d is still there" % pid)
      time.sleep(0.02)

  def most_at_once(self, log):
    spans = [line.split() for line in self.read(log).splitlines()]
    at_once, most = 0, 0
    for _, step in sorted([(float(a), 1) for a, _ in spans] + [(float(b), -1) for _, b in spans]):
      at_once += step
      most = max(most, at_once)
    return most


class FindingTest(Case):
  def test_it_finds_what_discover_finds_and_runs_it_the_same_way(self):
    log = self.path("log")
    where = WHERE % log
    os.makedirs(self.path("proj", ".git"))
    self.write(self.path("proj", "src", "pkg", "__init__.py"), "")
    runner = self.build({"test_a.py": where, "sub/__init__.py": "", "sub/test_b.py": where, "loose/test_c.py": where,
                         "helper.py": where, "test-d.py": where}, folder="src/pkg/tests")
    seen = []
    for command in (["-m", "unittest", "discover", "-s", "src/pkg/tests", "-t", "src"], [runner]):
      code, out = self.finish(self.start(command, cwd=self.path("proj") if command[0] == "-m" else self.dir))
      self.assertEqual(code, 0, out)
      seen.append(sorted(self.read(log).splitlines()))
      os.remove(log)
    self.assertEqual(seen[1], seen[0])
    self.assertEqual([json.loads(line)[0] for line in seen[1]], ["pkg.tests.sub.test_b", "pkg.tests.test_a"])

  def test_without_a_git_folder_it_runs_from_above_the_package(self):
    log = self.path("log")
    code, out = self.run_it(self.build({"test_a.py": WHERE % log}))
    self.assertEqual(code, 0, out)
    self.assertEqual(json.loads(self.read(log))[2], self.path("proj"))

  def test_one_process_per_file_and_the_largest_first(self):
    log = self.path("log")
    files = {"test_%s.py" % n: NOTES % log + "#" * size for n, size in (("a", 10), ("b", 2000), ("c", 500))}
    code, out = self.run_it(self.build(files), "-j", "1")
    self.assertEqual(code, 0, out)
    self.assertEqual(re.findall(r"(?m)^tests\.test_(\w)", out), ["b", "c", "a"])
    pids = {}
    for line in self.read(log).splitlines():
      pid, test = line.split()
      pids.setdefault(test.split(".")[1], set()).add(pid)
    self.assertEqual([len(p) for p in pids.values()], [1, 1, 1])
    self.assertEqual(len(set.union(*pids.values())), 3)

  def test_as_many_files_at_once_as_jobs_and_no_more(self):
    log = self.path("log")
    pad = "#" * 3000
    runner = self.build({"test_a.py": TIMED % (["test_b.py"], log) + pad, "test_b.py": TIMED % (["test_a.py"], log) + pad,
                         "test_c.py": TIMED % ([], log)})
    code, out = self.run_it(runner, "-j", "2")
    self.assertEqual(code, 0, out)
    self.assertEqual(self.most_at_once(log), 2)

  def test_a_name_picks_files_classes_and_tests(self):
    log = self.path("log")
    runner = self.build({"test_alpha.py": NOTES % log, "test_beta.py": NOTES % log})

    def ran(*names):
      code, out = self.run_it(runner, *names)
      self.assertEqual(code, 0, out)
      found = sorted(line.split()[1][len("tests.test_"):] for line in self.read(log).splitlines())
      os.remove(log)
      return found
    beta = ["beta.A.test_one", "beta.A.test_two", "beta.B.test_one"]
    self.assertEqual(ran("test_beta"), beta)
    self.assertEqual(ran("beta.py"), beta)
    self.assertEqual(ran("alpha.B"), ["alpha.B.test_one"])
    self.assertEqual(ran("test_two"), ["alpha.A.test_two", "beta.A.test_two"])
    self.assertEqual(ran("test_beta", "alpha.A.test_two"), ["alpha.A.test_two"] + beta)

  def test_a_name_that_matches_nothing_is_an_error(self):
    log = self.path("log")
    code, out = self.run_it(self.build({"test_a.py": NOTES % log}), "test_one", "nothing_here")
    self.assertEqual(code, 2, out)
    self.assertIn("no test matches: nothing_here\n", out)
    self.assertFalse(os.path.exists(log), "ran anyway")

  def test_no_test_files_is_an_error(self):
    code, out = self.run_it(self.build({}))
    self.assertEqual(code, 2, out)
    self.assertIn("no tests found", out)

  def test_a_name_does_not_hide_a_file_that_cannot_be_imported(self):
    runner = self.build({"test_a.py": FINE, "test_b.py": "import no_such_module\n"})
    for name in ("test_a", "test_fine", "not_anywhere"):
      code, out = self.run_it(runner, name)
      self.assertEqual(code, 1, out)
      self.assertIn("No module named 'no_such_module'", out)


class ReportTest(Case):
  def test_a_line_per_file_the_output_of_a_failed_one_and_the_totals(self):
    bad = HEAD + """class A(unittest.TestCase):
  def test_bad(self):
    print("said by the test \\x1b[31m")
    self.fail("broken on purpose")
  @unittest.skip("not today")
  def test_skipped(self):
    pass
"""
    runner = self.build({"test_bad.py": bad, "test_good.py": HEAD + """class A(unittest.TestCase):
  def test_good(self):
    print("said by the good one")
"""})
    code, out = self.run_it(runner)
    self.assertEqual(code, 1, out)
    self.assertRegex(out, r"(?m)^tests\.test_bad +2 tests +\d+\.\d s  FAILED$")
    self.assertRegex(out, r"(?m)^tests\.test_good +1 tests +\d+\.\d s  ok$")
    for text in ("said by the test \\x1b[31m", "broken on purpose", "Traceback"):
      self.assertIn(text, out)
    self.assertNotIn("\x1b", out)
    self.assertNotIn("said by the good one", out)
    self.assertRegex(out.splitlines()[-1],
                     r"^FAILED  2 of 2 files, 3 tests, 1 failures, 1 skipped, \d+\.\d s with \d+ jobs$")
    code, out = self.run_it(runner, "-v", "good")
    self.assertEqual(code, 0, out)
    self.assertIn("said by the good one", out)
    self.assertRegex(out.splitlines()[-1], r"^OK  1 of 1 files, 1 tests, 0 failures, 0 skipped, ")

  def test_what_does_not_run_or_does_not_end_well_is_a_failure(self):
    cases = {
      "import": ("import no_such_module\n", "No module named"),
      "crash": (FINE.replace("pass", "os._exit(0)"), "crashed, exit status 0"),
      "killed": (FINE.replace("pass", "os.kill(os.getpid(), signal.SIGKILL)"), "killed by signal 9"),
      "late": (FINE + "atexit.register(os._exit, 3)\n", "exit status 3 after the tests had finished"),
      "none": (FINE + "unittest.TestSuite.run = lambda self, result, debug=False: result\n", "ran none of its 1 tests"),
      "exits": ("raise SystemExit(0)\n", "SystemExit"),
    }
    runner = self.build({"test_%s.py" % name: text for name, (text, _) in cases.items()})
    code, out = self.run_it(runner)
    self.assertEqual(code, 1, out)
    for name, (_, why) in cases.items():
      with self.subTest(name):
        self.assertRegex(out, r"(?m)^tests\.test_%s .* FAILED$" % name)
        self.assertIn(why, out)

  def test_a_file_without_tests_and_a_skipped_one_pass(self):
    runner = self.build({"test_empty.py": "", "test_base.py": "class Base:\n  def test_it(self):\n    pass\n",
                         "test_skips.py": HEAD + """def setUpModule():
  raise unittest.SkipTest("not here")
""" + FINE, "test_gone.py": HEAD + 'raise unittest.SkipTest("nor here")\n'})
    code, out = self.run_it(runner)
    self.assertEqual(code, 0, out)
    self.assertIn("4 of 4 files", out)
    self.assertIn("2 skipped", out)

  def test_a_package_that_cannot_be_imported_fails_once(self):
    runner = self.build({"test_a.py": FINE, "test_b.py": FINE, "sub/__init__.py": "import no_such_module\n",
                         "sub/test_c.py": FINE})
    for args in ((), ("test_a",)):
      code, out = self.run_it(runner, *args)
      self.assertEqual(code, 1, out)
      self.assertIn("No module named 'no_such_module'", out)
      self.assertIn("1 failures", out)
      self.assertRegex(out, r"(?m)^\(packages\) .* FAILED$")

  def test_a_suite_whose_own_package_fails_does_not_pass(self):
    for project, text, why in (("one", "import no_such_module\n", "No module named 'no_such_module'"),
                               ("two", "import os\nos._exit(7)\n", "cannot list the tests: crashed, exit status 7")):
      code, out = self.run_it(self.build({"__init__.py": text, "test_a.py": FINE}, project))
      self.assertEqual(code, 1, out)
      self.assertIn(why, out)


  def test_a_package_that_fails_only_beside_its_files_fails_them(self):
    mark = self.path("mark")
    init = "import os\nif os.path.exists(%r):\n  raise ImportError('only the first time')\nopen(%r, 'w').close()\n"
    runner = self.build({"__init__.py": init % (mark, mark), "test_a.py": FINE, "test_b.py": FINE})
    code, out = self.run_it(runner)
    self.assertEqual(code, 1, out)
    self.assertIn("only the first time", out)
    self.assertIn("2 of 2 files, 2 tests, 2 failures", out)

  def test_a_file_with_tests_of_which_none_were_loaded_fails(self):
    mark = self.path("mark")
    init = """import os, unittest
if os.path.exists(%r):
  def load_tests(*_):
    return unittest.TestSuite()
open(%r, "w").close()
""" % (mark, mark)
    code, out = self.run_it(self.build({"__init__.py": init, "test_a.py": FINE}))
    self.assertEqual(code, 1, out)
    self.assertIn("loaded none of its tests", out)

  def test_a_path_is_a_name(self):
    log = self.path("log")
    runner = self.build({"test_alpha.py": NOTES % log, "test_beta.py": NOTES % log})
    for name, cwd in (("tests/test_beta.py", "proj"), ("./test_beta.py", "proj/tests"),
                      (self.path("proj", "tests", "test_beta.py"), ""), ("tests/test_beta.py", "")):
      with self.subTest(name):
        code, out = self.finish(self.start([runner, name], cwd=self.path(cwd)))
        self.assertEqual(code, 0, out)
        self.assertIn("1 of 1 files, 3 tests", out)

  def test_verbose_output_has_no_raw_escapes_either(self):
    code, out = self.run_it(self.build({"test_a.py": FINE.replace("pass", 'print("\\x1b[31m")')}), "-v")
    self.assertEqual(code, 0, out)
    self.assertIn("\\x1b[31m", out)
    self.assertNotIn("\x1b", out)


class StoppingTest(Case):
  def test_a_test_that_swallows_being_stopped_does_not_pass_its_file(self):
    text = FINE + """  def test_a(self):
    try:
      os.kill(os.getpid(), signal.SIGTERM)
      time.sleep(1)
    except Exception:
      pass
  def test_z(self):
    self.fail("never seen")
"""
    code, out = self.run_it(self.build({"test_a.py": text}))
    self.assertEqual(code, 1, out)
    self.assertIn("stopped before its end", out)

  def test_a_file_over_its_time_is_stopped_with_its_group(self):
    out_file, deaf = self.path("stays"), self.path("deaf")
    runner = self.build({"test_stays.py": STAYS % (out_file, LIFE, LIFE), "test_deaf.py": DEAF % (deaf, LIFE),
                         "test_fine.py": FINE}, grace=1)
    code, out = self.run_it(runner, "-t", "3", "-j", "3")
    pid, grandchild, _ = json.loads(self.read(out_file))
    self.doomed(grandchild)
    self.assertEqual(code, 1, out)
    self.assertEqual(out.count("timed out after 3 s"), 2, out)
    self.assertTrue(os.path.exists(out_file + ".cleanup"), "had no time to clean up")
    for gone in (pid, grandchild, int(self.read(deaf))):
      self.assert_gone(gone)

  def test_what_a_passed_file_left_in_its_group_is_killed(self):
    pidfile = self.path("pid")
    left = FINE.replace("pass", 'open(%r, "w").write(str(subprocess.Popen(["/bin/sleep", "%d"]).pid))' % (pidfile, LIFE))
    code, out = self.run_it(self.build({"test_a.py": left}))
    self.assertEqual(code, 0, out)
    self.assert_gone(self.doomed(int(self.read(pidfile))))

  def test_ctrl_c_and_sigterm_stop_the_children_and_leave_nothing(self):
    for sig in (signal.SIGINT, signal.SIGTERM):
      with self.subTest(sig):
        out_file = self.path("stays%d" % sig)
        runner = self.build({"test_a.py": STAYS % (out_file, LIFE, LIFE) + "#" * 3000,
                             "test_b.py": STAYS % (out_file + ".b", LIFE, LIFE)}, str(int(sig)))
        p = self.start([runner, "-j", "1"])
        self.wait_for(out_file)
        pid, grandchild, tmpdir = json.loads(self.read(out_file))
        self.doomed(grandchild)
        p.send_signal(sig)
        code, out = self.finish(p)
        self.assertEqual(code, 128 + sig, out)
        self.assertRegex(out, r"INTERRUPTED  0 of 2 files")
        for word in ("cleanup", "class"):
          self.assertTrue(os.path.exists("%s.%s" % (out_file, word)), "no " + word)
        self.assertFalse(os.path.exists(out_file + ".later"), "went on to the next test")
        self.assertFalse(os.path.exists(out_file + ".b"), "started the next file")
        self.assert_gone(pid)
        self.assert_gone(grandchild)
        self.assertFalse(os.path.exists(os.path.dirname(os.path.dirname(tmpdir))), "left " + tmpdir)


class SettingsTest(Case):
  def jobs(self, *args, **settings):
    code, out = self.run_it(self.build({"test_a.py": FINE}), *args, **settings)
    self.assertEqual(code, 0, out)
    return int(re.search(r"with (\d+) jobs", out).group(1))

  def test_the_option_beats_the_variable_which_beats_the_default(self):
    self.assertEqual(self.jobs(), min(6, os.cpu_count() or 1))
    self.assertEqual(self.jobs(TEST_JOBS=9), 9)
    self.assertEqual(self.jobs("-j", "8", TEST_JOBS=9), 8)

  def test_a_value_that_is_no_number_names_its_variable(self):
    runner = self.build({"test_a.py": FINE})
    for name, value in (("TEST_JOBS", "many"), ("TEST_JOBS", "0"), ("TEST_SLOTS", "six"), ("TEST_SLOTS", "-1"),
                        ("TEST_SLOTS", "AUTO"), ("TEST_JOBS", "auto")):
      with self.subTest(name + value):
        code, out = self.run_it(runner, **{name: value})
        self.assertEqual(code, 2, out)
        self.assertIn("%s must be a number" % name, out)
    code, out = self.run_it(runner, "-j", "0")
    self.assertEqual(code, 2, out)

  def test_auto_slots_are_one_per_core_and_at_most_six(self):
    for cores, slots in ((3, 3), (64, 6), (None, 1)):
      with mock.patch.dict(os.environ, {"TEST_SLOTS": "auto"}), mock.patch("os.cpu_count", return_value=cores):
        self.assertEqual(run.parse(["-j", "99"]).slots, slots)
        self.assertEqual(run.parse(["-j", "99"]).jobs, slots)
    code, out = self.run_it(self.build({"test_a.py": FINE}), TEST_SLOTS="auto")
    self.assertEqual(code, 0, out)
    self.assertIn("turn", os.listdir(self.slots))

  def test_a_tmp_that_cannot_be_written_is_not_used(self):
    mine, seen = self.path("mine"), self.path("seen")
    os.mkdir(mine)
    runner = self.build({"test_a.py": FINE.replace("pass", 'open(%r, "w").write(os.environ["TMPDIR"])' % seen)})
    code = ("import os, runpy, sys; real = os.access; os.access = lambda p, *a, **k: p != '/tmp' and real(p, *a, **k); "
            "sys.argv = [%r]; runpy.run_path(%r, run_name='__main__')")
    status, out = self.finish(self.start(["-c", code % (runner, runner)], TMPDIR=mine))
    self.assertEqual(status, 0, out)
    self.assertTrue(self.read(seen).startswith(mine + os.sep), self.read(seen))

  def test_without_user_ids_the_run_goes_on_without_slots(self):
    runner = self.build({"test_a.py": FINE})
    code = ("import os, runpy, sys; del os.getuid; sys.modules['fcntl'] = None; sys.argv = [%r]; "
            "runpy.run_path(%r, run_name='__main__')")
    status, out = self.finish(self.start(["-c", code % (runner, runner)], TEST_SLOTS=2))
    self.assertEqual(status, 0, out)
    self.assertIn("NOTE", out)
    self.assertIn("does not share its slots", out)
    self.assertFalse(os.path.exists(self.slots))

  def test_without_slots_nothing_is_made_and_fcntl_is_not_needed(self):
    runner = self.build({"test_a.py": FINE})
    code = "import runpy, sys; sys.modules['fcntl'] = None; sys.argv = [%r]; runpy.run_path(%r, run_name='__main__')"
    for settings in ({}, {"TEST_SLOTS": 0}):
      status, out = self.finish(self.start(["-c", code % (runner, runner)], **settings))
      self.assertEqual(status, 0, out)
      self.assertNotIn("NOTE", out)
      self.assertFalse(os.path.exists(self.slots))


@unittest.skipUnless(fcntl, "no flock here")
class SlotsTest(Case):
  def lock(self, name):
    """A descriptor that holds this slot of the runs here, or their "turn"; None when it is taken."""
    os.makedirs(self.slots, 0o700, exist_ok=True)
    fd = os.open(os.path.join(self.slots, str(name)), os.O_RDWR | os.O_CREAT, 0o600)
    try:
      fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
      os.close(fd)
      return None
    return fd

  def waiting(self, runner, *args, slots=1):
    """A started run that has got as far as its slots."""
    p = self.start([runner] + list(args), TEST_SLOTS=slots)
    self.wait_for(os.path.join(os.path.dirname(runner), "test_a.py.up"))
    return p

  def listed(self):
    """A suite whose test_a.py marks that it was listed, which a name makes the runner do before any slot."""
    return self.build({"test_a.py": UP + FINE})

  def test_the_folder_and_its_files_are_private(self):
    code, out = self.run_it(self.build({"test_a.py": FINE}), TEST_SLOTS=2)
    self.assertEqual(code, 0, out)
    self.assertEqual(os.stat(self.slots).st_mode & 0o777, 0o700)
    self.assertEqual(sorted(os.listdir(self.slots)), ["0", "turn"])
    for name in os.listdir(self.slots):
      self.assertEqual(os.stat(os.path.join(self.slots, name)).st_mode & 0o777, 0o600, name)

  def test_the_slots_are_in_tmp_unless_told_otherwise(self):
    with mock.patch.dict(os.environ):
      os.environ.pop("TEST_SLOTS_DIR", None)
      self.assertEqual(run.slot_folder(), "/tmp/test-slots-%d" % os.getuid())
      os.environ["TEST_SLOTS_DIR"] = self.slots
      self.assertEqual(run.slot_folder(), self.slots)

  def test_only_a_folder_of_ones_own_holds_slots(self):
    folder = self.path("new")
    self.assertEqual(run.private_folder(folder), folder)
    self.assertEqual(os.stat(folder).st_mode & 0o777, 0o700)
    with mock.patch("os.getuid", return_value=os.getuid() + 1):
      self.assertIsNone(run.private_folder(folder))

  def test_the_mode_of_a_folder_that_was_there_is_never_changed(self):
    runner = self.build({"test_a.py": FINE})
    for mode, used in ((0o755, True), (0o775, False), (0o707, False)):
      with self.subTest(oct(mode)):
        self.slots = self.path("slots%o" % mode)
        os.mkdir(self.slots)
        os.chmod(self.slots, mode)
        code, out = self.run_it(runner, TEST_SLOTS=1)
        self.assertEqual(code, 0, out)
        self.assertEqual(os.stat(self.slots).st_mode & 0o777, mode)
        self.assertEqual(sorted(os.listdir(self.slots)), ["0", "turn"] if used else [])
        self.assertEqual("does not share its slots" in out, not used, out)

  def test_a_symlink_for_a_folder_is_not_used_and_the_run_works(self):
    elsewhere = self.path("elsewhere")
    os.mkdir(elsewhere)
    os.symlink(elsewhere, self.slots)
    code, out = self.run_it(self.build({"test_a.py": FINE}), TEST_SLOTS=1)
    self.assertEqual(code, 0, out)
    self.assertIn("does not share its slots", out)
    self.assertEqual(os.listdir(elsewhere), [])

  def test_a_symlink_for_a_slot_is_not_followed(self):
    os.makedirs(self.slots, 0o700)
    os.symlink(self.path("elsewhere"), os.path.join(self.slots, "0"))
    code, out = self.run_it(self.build({"test_a.py": FINE}), TEST_SLOTS=1)
    self.assertEqual(code, 0, out)
    self.assertIn("NOTE ran without slots", out)
    self.assertFalse(os.path.exists(self.path("elsewhere")))

  def test_a_lock_keeps_its_file_from_looking_old(self):
    path = self.path("0")
    open(path, "w").close()
    os.utime(path, (1000, 1000))
    run.unlock(run.lock(path))
    self.assertGreater(os.stat(path).st_mtime, 1000)

  def test_a_lock_that_fails_is_not_kept(self):
    path = self.path("0")
    with mock.patch("os.utime", side_effect=PermissionError), self.assertRaises(PermissionError):
      run.lock(path)
    fd = run.lock(path)
    self.assertIsNotNone(fd)
    run.unlock(fd)

  def test_an_unlock_frees_the_slot_although_a_copy_of_it_is_open(self):
    fd = run.lock(self.path("0"))
    self.addCleanup(os.close, os.dup(fd))  # as a child being started has one until it execs
    run.unlock(fd)
    fd = run.lock(self.path("0"))
    self.assertIsNotNone(fd)
    run.unlock(fd)

  def test_the_runner_holds_the_slot_and_the_test_process_has_no_part_in_it(self):
    out_file = self.path("seen")
    code, out = self.run_it(self.build({"test_a.py": HELD % (os.path.join(self.slots, "0"), out_file, LIFE)}),
                            TEST_SLOTS=1)
    self.assertEqual(code, 0, out)
    held, inherited, in_environment, orphan = json.loads(self.read(out_file))
    self.doomed(orphan)
    self.assertTrue(held, "the slot was free while the test ran")
    self.assertTrue(json.loads(self.read(out_file + ".end")), "given back before the process was gone")
    self.assertFalse(inherited, "the test process has the descriptor")
    self.assertFalse(in_environment, "the test process has TEST_SLOTS")
    os.kill(orphan, 0)
    fd = self.lock(0)
    self.assertIsNotNone(fd, "the orphan holds the slot")
    os.close(fd)

  def test_more_jobs_than_slots_are_capped_and_not_another_run(self):
    log = self.path("log")
    runner = self.build({"test_%s.py" % n: TIMED % ([], log) for n in "abcd"})
    code, out = self.run_it(runner, "-j", "9", TEST_SLOTS=1)
    self.assertEqual(code, 0, out)
    self.assertIn("with 1 jobs", out)
    self.assertNotIn("waiting", out)
    self.assertEqual(self.most_at_once(log), 1)

  def test_two_runs_at_once_stay_within_the_slots(self):
    log = self.path("log")
    files = {"test_%s.py" % n: TIMED % ([], log) for n in "bc"}
    runners = [self.build(dict(files, **{"test_a.py": UP + TIMED % ([], log)}), project) for project in ("one", "two")]
    held = [self.lock(0), self.lock(1)]  # until both are there, so that they really compete
    runs = [self.waiting(r, "test_timed", slots=2) for r in runners]
    for fd in held:
      os.close(fd)
    for p in runs:
      code, out = self.finish(p)
      self.assertEqual(code, 0, out)
    self.assertEqual(len(self.read(log).splitlines()), 6)
    self.assertLessEqual(self.most_at_once(log), 2)

  def test_a_short_run_does_not_wait_for_the_end_of_a_long_one(self):
    log = self.path("log")
    short = self.build({"test_a.py": UP + FINE.replace("pass", 'open(%r, "a").write("short\\n")' % log)}, "short")
    up = os.path.join(os.path.dirname(short), "test_a.py.up")
    long = LONG % (up, log) + "  test_1 = note\n"
    runs = [self.start([self.build({"test_%02d.py" % i: long for i in range(12)}, "long")], TEST_SLOTS=1)]
    self.wait_for(os.path.join(self.slots, "0"))  # the long run has the only slot, or is about to
    runs.append(self.start([short, "test_fine"], TEST_SLOTS=1))
    for p in runs:
      code, out = self.finish(p)
      self.assertEqual(code, 0, out)
    order = self.read(log).split()
    self.assertEqual(len(order), 13)
    self.assertLess(order.index("short"), 6, order)

  def test_a_free_slot_is_left_to_the_job_whose_turn_it_is(self):
    turn = self.lock("turn")
    p = self.waiting(self.listed(), "test_fine")
    time.sleep(1.5)
    self.assertIsNone(p.poll(), "took a slot out of turn")
    os.close(turn)
    code, out = self.finish(p)
    self.assertEqual(code, 0, out)

  def test_waiting_is_said_once_and_is_not_part_of_the_time_of_a_file(self):
    held = [self.lock(i) for i in range(3)]
    runner = self.build({"test_a.py": UP + FINE, "test_b.py": FINE, "test_c.py": FINE})
    p = self.waiting(runner, "test_fine", "-t", "3", "-j", "3", slots=3)
    time.sleep(3.5)
    for fd in held:
      os.close(fd)
    code, out = self.finish(p)
    self.assertEqual(code, 0, out)
    self.assertEqual(out.count("(waiting for another run)"), 1, out)
    self.assertIn("waited for another run", out.splitlines()[-1])

  def test_ctrl_c_and_sigterm_end_the_wait_for_a_slot(self):
    self.addCleanup(os.close, self.lock(0))
    for sig in (signal.SIGINT, signal.SIGTERM):
      with self.subTest(sig):
        runner = self.build({"test_a.py": UP + FINE}, str(int(sig)))
        p = self.waiting(runner, "test_fine")
        time.sleep(0.5)  # into the wait; a signal before that must end the run too
        p.send_signal(sig)
        code, out = self.finish(p, 10)
        self.assertEqual(code, 128 + sig, out)
        self.assertIn("INTERRUPTED", out)

  def test_a_killed_run_gives_its_slot_back(self):
    out_file = self.path("stays")
    first = self.start([self.build({"test_a.py": STAYS % (out_file, LIFE, LIFE)}, "one")], TEST_SLOTS=1)
    self.wait_for(out_file)
    pid, grandchild, tmpdir = json.loads(self.read(out_file))
    self.doomed(pid)
    self.doomed(grandchild)
    self.addCleanup(shutil.rmtree, os.path.dirname(os.path.dirname(tmpdir)), True)
    first.kill()
    first.wait()
    code, out = self.finish(self.start([self.build({"test_a.py": FINE}, "two")], TEST_SLOTS=1), 15)
    self.assertEqual(code, 0, out)
    os.kill(pid, 0)  # its test is still there, so it was not its end that freed the slot

  def test_a_run_whose_folder_is_deleted_goes_on_without(self):
    runner = self.build({"test_a.py": FINE.replace("pass", "import shutil; shutil.rmtree(%r)" % self.slots) + "#" * 99,
                         "test_b.py": FINE})
    code, out = self.run_it(runner, TEST_SLOTS=1)
    self.assertEqual(code, 0, out)
    self.assertIn("2 of 2 files", out)
    self.assertIn("NOTE ran without slots", out)

  def take_slot(self, each_second, say=lambda *_, **__: None):
    """run.take_slot by a clock that only its sleeps move, a second each; (seconds, why it gave up)."""
    clock = [0]

    def sleep(_):
      clock[0] += 1
      self.assertLess(clock[0], 5000, "never gave up")
      each_second(clock[0])
    fake = types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
    with mock.patch.multiple(run, alone=[], waited=threading.Lock(), time=fake), \
         mock.patch.object(run, "print", say, create=True):
      self.assertIsNone(run.take_slot(self.slots, 1))
      seconds = clock[0]
      self.assertIsNone(run.take_slot(self.slots, 1))
      self.assertEqual(clock[0], seconds, "the next file waited again")
      return seconds, run.alone[0]

  def test_the_runner_renews_the_slot_it_holds(self):
    end, slot = self.path("end"), os.path.join(self.slots, "0")
    runner = self.build({"test_a.py": FINE.replace("pass", "\n    while not os.path.exists(%r):\n      time.sleep(0.01)" % end)})
    os.mkdir(self.slots, 0o700)
    clock, renewed = [0], []

    def sleep(_):
      clock[0] += 1
      if os.stat(slot).st_mtime > 1000:
        renewed.append(clock[0])
      os.utime(slot, (1000, 1000))
      if clock[0] >= 45:
        open(end, "w").close()
      time.sleep(0.01)
      self.assertLess(clock[0], 3000, "never ended")
    fake = types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)
    with mock.patch.multiple(run, SELF=runner, time=fake):
      why = run.spawn(self.path("work"), 10**6, ["--run", os.path.join(os.path.dirname(runner), "test_a.py")],
                      (self.slots, 1))[0]
    self.assertEqual(why, "")
    gaps = [b - a for a, b in zip(renewed, renewed[1:])]  # the first is the taking
    self.assertGreaterEqual(len(gaps), 4, renewed)
    self.assertTrue(all(9 <= gap <= 11 for gap in gaps), renewed)

  def test_a_slot_that_never_comes_free_is_given_up_after_120_s(self):
    """A suspended run keeps its slots. And whoever says that it waits lets others have the turn meanwhile."""
    self.addCleanup(os.close, self.lock(0))
    turns = []

    def say(*_, **__):
      turns.append(self.lock("turn"))
      if turns[-1] is not None:
        os.close(turns[-1])
    seconds, why = self.take_slot(lambda now: None, say)
    self.assertTrue(120 <= seconds < 130, seconds)
    self.assertIn("no sign of life", why)
    self.assertEqual(len(turns), 1)
    self.assertIsNotNone(turns[0], "held the turn while it printed")

  def test_a_job_watches_what_it_waits_for(self):
    """The turn, or a slot once it has the turn: it gives up 120 s after the holder's last sign of life."""
    others = ("3", "log")  # a slot this run has no use for, and a file that has nothing to do with it
    for held, renewed, goes_on in ((("turn", 0), "turn", True), (("turn", 0), "0", False), ((0,), "0", True),
                                   ((0,), others, False)):
      with self.subTest(held=held, renewed=renewed):
        fds = [self.lock(name) for name in held]
        for name in others:
          open(os.path.join(self.slots, name), "w").close()

        def renews(now):
          if now <= 1000 and not now % 10:
            for name in (renewed,) if isinstance(renewed, str) else renewed:
              os.utime(os.path.join(self.slots, name), (now, now))
        seconds = self.take_slot(renews)[0]
        for fd in fds:
          os.close(fd)
        self.assertTrue(1120 <= seconds < 1140 if goes_on else 120 <= seconds < 140, seconds)

  def test_the_turn_is_renewed_too_while_a_job_waits_with_it(self):
    self.addCleanup(os.close, self.lock(0))
    turn, renewed = os.path.join(self.slots, "turn"), []

    def look(now):
      if os.stat(turn).st_mtime > 1000:
        renewed.append(now)
      os.utime(turn, (1000, 1000))
    self.take_slot(look)
    gaps = [b - a for a, b in zip(renewed[2:], renewed[3:])]  # before: taken, twice
    self.assertGreaterEqual(len(gaps), 8, renewed)
    self.assertTrue(all(9 <= gap <= 11 for gap in gaps), renewed)

  def test_a_renewal_that_fails_ends_nothing(self):
    fd = self.lock(0)
    self.addCleanup(os.close, fd)
    with mock.patch("os.utime", side_effect=PermissionError):
      run.renew(fd)


if __name__ == "__main__":
  unittest.main()
