import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from tests import tmuxharness as h

ROOT = h.ROOT
INSTALL = os.path.join(ROOT, "install.sh")
SKIP = {".git", "__pycache__", ".claude"}


def pack(dest, version=None):
  """A release tarball of the working tree, one top folder like GitHub's archives."""
  with tarfile.open(dest, "w:gz") as tar:
    for dirpath, dirs, files in os.walk(ROOT):
      dirs[:] = [d for d in dirs if d not in SKIP]
      for name in files:
        path = os.path.join(dirpath, name)
        rel = os.path.relpath(path, ROOT)
        if version is not None and rel == "VERSION":
          info = tarfile.TarInfo("tmux-onebar-x/VERSION")
          data = (version + "\n").encode()
          info.size = len(data)
          info.mode = 0o644
          import io
          tar.addfile(info, io.BytesIO(data))
        else:
          tar.add(path, "tmux-onebar-x/" + rel, recursive=False)


class InstallBase(unittest.TestCase):
  def setUp(self):
    self.home = tempfile.mkdtemp(prefix="obinst-home")
    self.addCleanup(shutil.rmtree, self.home, True)
    self.tar = os.path.join(self.home, "..", "obinst-%d.tar.gz" % os.getpid())
    self.tar = os.path.abspath(self.tar)
    pack(self.tar)
    self.addCleanup(lambda: os.path.exists(self.tar) and os.unlink(self.tar))
    self.data = os.path.join(self.home, ".local", "share", "tmux-onebar")
    self.bin = os.path.join(self.home, ".local", "bin")
    with open(os.path.join(ROOT, "VERSION")) as f:
      self.version = f.read().strip()

  def run_install(self, *args, **extra):
    env = {"PATH": "/usr/bin:/bin", "HOME": self.home, "TMPDIR": self.home,
           "ONEBAR_TARBALL": self.tar}
    env.update(extra)
    for k, v in list(env.items()):
      if v is None:
        del env[k]
    p = subprocess.run(["/bin/bash", INSTALL] + list(args), env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       timeout=60)
    return p

  def files(self):
    out = []
    for dirpath, dirs, files in os.walk(self.home):
      for name in files + [d for d in dirs if os.path.islink(os.path.join(dirpath, d))]:
        out.append(os.path.relpath(os.path.join(dirpath, name), self.home))
    return sorted(out)


class InstallTest(InstallBase):
  def test_install_writes_the_version_the_current_link_and_the_command(self):
    p = self.run_install()
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertTrue(os.access(os.path.join(self.data, self.version, "bin", "onebar"), os.X_OK))
    self.assertEqual(os.readlink(os.path.join(self.data, "current")), self.version)
    self.assertEqual(os.readlink(os.path.join(self.bin, "onebar")),
                     os.path.join(self.data, "current", "bin", "onebar"))
    out = subprocess.run([os.path.join(self.bin, "onebar"), "--version"], stdout=subprocess.PIPE,
                         universal_newlines=True, timeout=30).stdout
    self.assertEqual(out, "onebar %s\n" % self.version)

  def test_it_prints_every_path_it_wrote_and_the_run_shell_line(self):
    p = self.run_install()
    for path in (os.path.join(self.data, self.version), os.path.join(self.data, "current"),
                 os.path.join(self.bin, "onebar")):
      self.assertIn(path, p.stdout)
    self.assertIn("run-shell %s/current/onebar.tmux" % self.data, p.stdout)
    self.assertIn("set -g @plugin 'WernerVdM97/tmux-onebar'", p.stdout)
    self.assertIn("onebar doctor", p.stdout)
    self.assertIn("mouse", p.stdout)

  def test_a_second_run_changes_nothing(self):
    self.run_install()
    first = self.files()
    p = self.run_install()
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertEqual(self.files(), first)

  def test_no_sudo_and_nothing_outside_local(self):
    self.run_install()
    tops = sorted(n for n in os.listdir(self.home))
    self.assertEqual(tops, [".local"])

  def test_the_path_warning_only_when_the_bin_dir_is_missing_from_path(self):
    self.assertIn("is not on your PATH", self.run_install().stderr)
    p = self.run_install(PATH="%s:/usr/bin:/bin" % self.bin)
    self.assertNotIn("is not on your PATH", p.stderr)

  def test_no_tmux_is_a_warning_not_an_error(self):
    empty = os.path.join(self.home, "empty")
    os.mkdir(empty)
    for tool in ("tar", "mkdir", "rm", "mv", "ln", "dirname", "basename", "head", "tr", "sed",
                 "mktemp", "cat", "readlink", "rmdir", "uname", "grep", "env", "gzip", "gunzip"):
      src = shutil.which(tool, path="/usr/bin:/bin")
      if src:
        os.symlink(src, os.path.join(empty, tool))
    p = self.run_install(PATH=empty)
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertIn("tmux not found", p.stderr)

  def test_an_old_tmux_gets_a_warning_and_the_install_still_works(self):
    stubs = os.path.join(self.home, "stub")
    os.mkdir(stubs)
    with open(os.path.join(stubs, "tmux"), "w") as f:
      f.write('#!/bin/sh\necho "tmux 3.1c"\n')
    os.chmod(os.path.join(stubs, "tmux"), 0o755)
    p = self.run_install(PATH=stubs + ":/usr/bin:/bin")
    self.assertEqual(p.returncode, 0)
    self.assertIn("tmux 3.1 is older than 3.2", p.stderr)

  def test_a_missing_tar_file_or_a_wrong_archive_is_refused(self):
    p = self.run_install(ONEBAR_TARBALL="/nonexistent.tar.gz")
    self.assertEqual(p.returncode, 1)
    self.assertIn("is not a file", p.stderr)
    junk = os.path.join(self.home, "junk.tar.gz")
    with tarfile.open(junk, "w:gz") as t:
      f = os.path.join(self.home, "x.txt")
      with open(f, "w") as fh:
        fh.write("x")
      t.add(f, "top/x.txt")
    p = self.run_install(ONEBAR_TARBALL=junk)
    self.assertEqual(p.returncode, 1)
    self.assertIn("does not look like a tmux-onebar release", p.stderr)
    self.assertFalse(os.path.exists(self.data))

  def test_a_foreign_command_in_the_bin_dir_is_never_overwritten(self):
    os.makedirs(self.bin)
    foreign = os.path.join(self.bin, "onebar")
    with open(foreign, "w") as f:
      f.write("mine\n")
    p = self.run_install()
    self.assertEqual(p.returncode, 1)
    self.assertIn("is not a link", p.stderr)
    with open(foreign) as f:
      self.assertEqual(f.read(), "mine\n")

  def test_options(self):
    p = self.run_install("--help")
    self.assertEqual(p.returncode, 0)
    self.assertIn("--uninstall", p.stdout)
    p = self.run_install("--bogus")
    self.assertEqual(p.returncode, 1)
    self.assertIn("unknown option", p.stderr)
    self.assertEqual(self.files(), [])


class UpgradeTest(InstallBase):
  def test_an_upgrade_replaces_the_old_version_and_moves_current(self):
    self.run_install()
    pack(self.tar, version="0.9.9")
    p = self.run_install()
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertEqual(os.readlink(os.path.join(self.data, "current")), "0.9.9")
    self.assertFalse(os.path.exists(os.path.join(self.data, self.version)))
    out = subprocess.run([os.path.join(self.bin, "onebar"), "--version"], stdout=subprocess.PIPE,
                         universal_newlines=True, timeout=30).stdout
    self.assertEqual(out, "onebar 0.9.9\n")


@unittest.skipUnless(shutil.which("curl", path="/usr/bin:/bin"), "curl not installed")
class RefTest(InstallBase):
  def test_a_ref_downloads_that_archive_and_names_the_folder_after_it(self):
    base = os.path.join(self.home, "www", "archive")
    os.makedirs(base)
    shutil.copy(self.tar, os.path.join(base, "v9.9.9.tar.gz"))
    p = self.run_install("--ref", "v9.9.9", ONEBAR_TARBALL=None, ONEBAR_URL_BASE="file://" + base)
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertEqual(os.readlink(os.path.join(self.data, "current")), "v9.9.9")
    self.assertIn("downloading WernerVdM97/tmux-onebar v9.9.9", p.stdout)

  def test_the_latest_tag_is_used_without_a_ref(self):
    api = os.path.join(self.home, "api")
    os.makedirs(os.path.join(api, "releases"))
    with open(os.path.join(api, "releases", "latest"), "w") as f:
      f.write('{"tag_name": "v1.2.3"}')
    base = os.path.join(self.home, "www", "archive")
    os.makedirs(base)
    shutil.copy(self.tar, os.path.join(base, "v1.2.3.tar.gz"))
    p = self.run_install(ONEBAR_TARBALL=None, ONEBAR_URL_BASE="file://" + base,
                         ONEBAR_API_BASE="file://" + api)
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertEqual(os.readlink(os.path.join(self.data, "current")), "v1.2.3")

  def test_no_release_and_no_ref_is_an_error(self):
    p = self.run_install(ONEBAR_TARBALL=None, ONEBAR_API_BASE="file://" + self.home + "/none")
    self.assertEqual(p.returncode, 1)
    self.assertIn("no release found", p.stderr)


class UninstallTest(InstallBase):
  def test_uninstall_leaves_no_file_or_link_behind(self):
    self.run_install()
    p = self.run_install("--uninstall")
    self.assertEqual(p.returncode, 0, p.stderr)
    self.assertEqual(self.files(), [])
    self.assertFalse(os.path.exists(self.data))
    self.assertFalse(os.path.exists(self.bin))

  def test_uninstall_without_an_install_says_so(self):
    p = self.run_install("--uninstall")
    self.assertEqual(p.returncode, 0)
    self.assertIn("nothing to remove", p.stdout)

  def test_uninstall_keeps_user_tiles_a_used_bin_dir_and_foreign_links(self):
    os.makedirs(self.bin)
    other = os.path.join(self.bin, "other")
    with open(other, "w") as f:
      f.write("x")
    tiles = os.path.join(self.home, ".config", "onebar", "tiles")
    os.makedirs(tiles)
    with open(os.path.join(tiles, "mine.tile"), "w") as f:
      f.write("tile=1\n")
    self.run_install()
    self.run_install("--uninstall")
    self.assertTrue(os.path.exists(other))
    self.assertTrue(os.path.exists(os.path.join(tiles, "mine.tile")))
    self.assertFalse(os.path.lexists(os.path.join(self.bin, "onebar")))

  def test_uninstall_leaves_a_foreign_onebar_link_alone(self):
    os.makedirs(self.bin)
    os.symlink("/somewhere/else/onebar", os.path.join(self.bin, "onebar"))
    self.run_install("--uninstall")
    self.assertTrue(os.path.islink(os.path.join(self.bin, "onebar")))

  def test_an_upgrade_then_an_uninstall_leaves_nothing(self):
    self.run_install()
    pack(self.tar, version="0.9.9")
    self.run_install()
    self.run_install("--uninstall")
    self.assertEqual(self.files(), [])


if __name__ == "__main__":
  unittest.main()
