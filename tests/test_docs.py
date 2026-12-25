import os
import re
import unittest

from tests import tmuxharness as h

ROOT = h.ROOT
LINK = re.compile(r"\]\(([^)#\s]+)(#[^)]*)?\)")


def markdown_files():
  out = [os.path.join(ROOT, "README.md")]
  docs = os.path.join(ROOT, "docs")
  out += [os.path.join(docs, n) for n in sorted(os.listdir(docs)) if n.endswith(".md")]
  return out


class DocsTest(unittest.TestCase):
  def test_every_relative_link_resolves(self):
    for path in markdown_files():
      with open(path) as f:
        text = f.read()
      for target, _ in LINK.findall(text):
        if "://" in target or target.startswith("mailto:"):
          continue
        full = os.path.normpath(os.path.join(os.path.dirname(path), target))
        self.assertTrue(os.path.exists(full), "%s links to missing %s" % (path, target))

  def test_the_readme_links_the_four_docs_and_the_licence(self):
    with open(os.path.join(ROOT, "README.md")) as f:
      text = f.read()
    for t in ("docs/install.md", "docs/tiles.md", "docs/options.md", "docs/integrations.md", "LICENSE"):
      self.assertIn("](%s)" % t, text)

  def test_no_tabs_em_dashes_or_placeholder_files(self):
    for path in markdown_files():
      with open(path) as f:
        text = f.read()
      self.assertNotIn("\t", text, path)
      self.assertNotIn("—", text, path)
    for d in ("tiles", "docs"):
      self.assertFalse(os.path.exists(os.path.join(ROOT, d, ".gitkeep")), d)

  def test_every_key_the_parser_knows_is_documented(self):
    with open(os.path.join(ROOT, "docs", "tiles.md")) as f:
      text = f.read()
    for key in "tile rank side icon color text plain bare when requires min_cols state job every click".split():
      self.assertRegex(text, r"(?m)^\| .*`%s`" % key, key)

  def test_every_option_the_code_reads_is_documented(self):
    docs = ""
    for p in markdown_files():
      with open(p) as f:
        docs += f.read()
    for opt in ("@onebar_wrap", "@onebar_narrow_cols", "@onebar_icons", "@onebar_copy_mute",
                "@onebar_click", "@onebar_clicked",
                "@onebar_prompt_bar", "@onebar_palette", "@onebar_tab_icon", "@onebar_tab_icon_plain", "@onebar_tab_text",
                "@onebar_tab_note", "@onebar_tab_narrow_cols", "@onebar_vitals", "@onebar_clock_side",
                "@onebar_version", "ONEBAR_PALETTE"):
      self.assertIn(opt, docs, opt)


if __name__ == "__main__":
  unittest.main()
