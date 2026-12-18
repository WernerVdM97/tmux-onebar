import os
import subprocess
import tempfile
import unittest

from tests import tmuxharness as h

ROOT = h.ROOT
BASH = "/bin/bash"

DRIVER = r'''
. "%(root)s/lib/tile.sh"
%(pre)s
tile_parse "%(file)s"
rc=$?
echo "$rc"
echo "$TL_ERROR"
echo "$TL_UNKNOWN"
echo "$TL_STATES"
echo "$TL_NAME"
printf '%%s\n' "$TL_REC"
'''


class Parsed:
  def __init__(self, out):
    lines = out.split("\n")
    self.rc = int(lines[0])
    self.error, self.unknown, self.states, self.name = lines[1:5]
    self.rec = {}
    for ln in lines[6:]:
      if "=" in ln:
        k, v = ln.split("=", 1)
        self.rec[k] = v

  def __getitem__(self, key):
    return self.rec[key]

  def get(self, key, default=None):
    return self.rec.get(key, default)


def run(file, pre="", env=None):
  e = {k: v for k, v in (env or os.environ).items() if k != "ONEBAR_PALETTE"}
  p = subprocess.run([BASH, "-c", DRIVER % dict(root=ROOT, pre=pre, file=file)], env=e,
                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     universal_newlines=True, timeout=30)
  assert p.returncode == 0, p.stderr
  return Parsed(p.stdout)


class TileBase(unittest.TestCase):
  def setUp(self):
    self.dir = tempfile.mkdtemp(prefix="obtile")
    self.addCleanup(lambda: __import__("shutil").rmtree(self.dir, True))

  def parse(self, text, name="demo", pre="", env=None):
    path = os.path.join(self.dir, name + ".tile")
    with open(path, "w", newline="") as f:
      f.write(text)
    return run(path, pre, env)

  def ok(self, text, **kw):
    t = self.parse(text, **kw)
    self.assertEqual((t.rc, t.error), (0, ""))
    return t

  def bad(self, text, fragment, **kw):
    t = self.parse(text, **kw)
    self.assertEqual(t.rc, 1)
    self.assertIn(fragment, t.error)
    return t


class KeysTest(TileBase):
  def test_the_smallest_tile_gets_defaults(self):
    t = self.ok("tile=1\n")
    self.assertEqual((t["side"], t["rank"], t["color"]), ("right", "0", "accent"))
    self.assertEqual(t.name, "demo")

  def test_every_key(self):
    t = self.ok("""tile=1
rank=40
side=left
icon=\\xee\\x9d\\xa5
color=blue
text=#(~/bin/x) #{E:@some_option} #{?#{==:a,b},c,d}
plain=net
when=#{==:#{@mode},work}
requires=vpnstat
min_cols=80
state=#{@demo_state}
job=demo tick
every=10
""")
    self.assertEqual(t["rank"], "40")
    self.assertEqual(t["side"], "left")
    self.assertEqual(t["icon"].encode(), b"\xee\x9d\xa5")
    self.assertEqual(t["color"], "blue")
    self.assertEqual(t["text"], "#(~/bin/x) #{E:@some_option} #{?#{==:a,b},c,d}")
    self.assertEqual(t["plain"], "net")
    self.assertEqual(t["when"], "#{==:#{@mode},work}")
    self.assertEqual(t["requires"], "vpnstat")
    self.assertEqual(t["min_cols"], "80")
    self.assertEqual(t["state"], "#{@demo_state}")
    self.assertEqual((t["job"], t["every"]), ("demo tick", "10"))

  def test_each_side_is_accepted(self):
    for side in ("left", "right", "top"):
      self.assertEqual(self.ok("tile=1\nside=%s\n" % side)["side"], side)

  def test_a_negative_rank_is_an_integer(self):
    self.assertEqual(self.ok("tile=1\nrank=-5\n")["rank"], "-5")

  def test_every_hue_and_role_is_a_valid_colour(self):
    names = ("red coral orange amber yellow lime green teal cyan sky blue indigo purple magenta "
             "pink rose bg_sunk bg surface_1 surface_2 surface_3 border fg fg_dim fg_mute "
             "fg_faint on_accent accent ok warn error info muted").split()
    for n in names:
      self.assertEqual(self.ok("tile=1\ncolor=%s\n" % n)["color"], n)

  def test_state_overrides(self):
    t = self.ok("tile=1\nicon.up=\\x41\ncolor.up=green\ntext.up=up\ncolor.off=fg_mute\n"
                "icon.down=\\x42\n")
    self.assertEqual(t.states, "up off down")
    self.assertEqual((t["icon.up"], t["color.up"], t["text.up"]), ("A", "green", "up"))
    self.assertEqual((t["color.off"], t["icon.down"]), ("fg_mute", "B"))

  def test_plain_is_decoded_too(self):
    self.assertEqual(self.ok("tile=1\nplain=\\x4e\\x45\\x54\n")["plain"], "NET")


class SyntaxTest(TileBase):
  def test_comments_blank_lines_and_indentation(self):
    t = self.ok("# top\n\n   # indented\n  tile=1\n\trank=3\n")
    self.assertEqual(t["rank"], "3")

  def test_crlf_files(self):
    t = self.ok("tile=1\r\nrank=7\r\ntext=hello\r\n")
    self.assertEqual((t["rank"], t["text"]), ("7", "hello"))

  def test_whitespace_around_key_and_value_is_trimmed(self):
    t = self.ok("tile = 1\nrank =   9   \n")
    self.assertEqual(t["rank"], "9")

  def test_a_value_may_hold_equals_signs_and_hashes(self):
    t = self.ok("tile=1\ntext=a=b #[fg=red] #(x=y)\n")
    self.assertEqual(t["text"], "a=b #[fg=red] #(x=y)")

  def test_unknown_keys_are_ignored_and_listed(self):
    t = self.ok("tile=1\nbogus=1\nicon.x.y=1\nplain.up=x\nrank=2\n")
    self.assertEqual(t.unknown.split(), ["bogus", "plain.up"])
    self.assertNotIn("bogus", t.rec)
    self.assertEqual(t["rank"], "2")

  def test_uppercase_keys_and_junk_lines_are_ignored(self):
    t = self.ok("tile=1\nRANK=5\njust some words\n=novalue\nrank=2\n")
    self.assertEqual(t["rank"], "2")

  def test_the_last_duplicate_wins(self):
    self.assertEqual(self.ok("tile=1\nrank=1\nrank=2\n")["rank"], "2")

  def test_a_tile_is_never_executed(self):
    marker = os.path.join(self.dir, "ran")
    t = self.ok("tile=1\ntext=$(touch %s)\nwhen=`touch %s`\n" % (marker, marker))
    self.assertFalse(os.path.exists(marker))
    self.assertEqual(t["text"], "$(touch %s)" % marker)

  def test_no_trailing_newline(self):
    self.assertEqual(self.ok("tile=1\nrank=4")["rank"], "4")

  def test_hex_escapes_decode_and_bad_ones_stay_literal(self):
    t = self.ok("tile=1\nicon=\\x41\\x4A-\\xZZ-\\x4-\\x\n")
    self.assertEqual(t["icon"], "AJ-\\xZZ-\\x4-\\x")

  def test_other_backslashes_are_untouched(self):
    self.assertEqual(self.ok("tile=1\ntext=a\\nb\\\\c\n")["text"], "a\\nb\\\\c")


class ErrorTest(TileBase):
  def test_a_missing_contract_version(self):
    self.bad("rank=1\n", "tile: missing")

  def test_an_unsupported_contract_version(self):
    self.bad("tile=2\n", "unsupported contract version '2'")

  def test_bad_names(self):
    for name in ("Demo", "my_tile", "a.b", "with space"):
      self.bad("tile=1\n", "does not match [a-z0-9-]+", name=name)

  def test_good_names(self):
    for name in ("a", "my-tile", "t42", "0"):
      self.assertEqual(self.ok("tile=1\n", name=name).name, name)

  def test_a_bad_side(self):
    self.bad("tile=1\nside=middle\n", "side: 'middle'")

  def test_a_bad_rank(self):
    for v in ("high", "1.5", "", "10x"):
      t = self.parse("tile=1\nrank=%s\n" % v)
      self.assertEqual(t.rc, 1, v)
      self.assertIn("rank: '%s'" % v, t.error)

  def test_a_bad_colour(self):
    self.bad("tile=1\ncolor=mauve\n", "color: unknown colour 'mauve'")
    self.bad("tile=1\ncolor=#ff0000\n", "unknown colour '#ff0000'")

  def test_a_bad_state_colour(self):
    self.bad("tile=1\ncolor=red\ncolor.up=nope\n", "color.up: unknown colour 'nope'")

  def test_a_bad_min_cols_and_every(self):
    self.bad("tile=1\nmin_cols=0\n", "min_cols: '0'")
    self.bad("tile=1\nmin_cols=wide\n", "min_cols: 'wide'")
    self.bad("tile=1\njob=x\nevery=0\n", "every: '0'")

  def test_a_job_needs_every(self):
    self.bad("tile=1\njob=x\n", "job: needs every")
    self.ok("tile=1\nevery=5\n")

  def test_errors_accumulate(self):
    t = self.bad("tile=2\nside=x\nrank=y\ncolor=zzz\n", "unsupported")
    for frag in ("side: 'x'", "rank: 'y'", "unknown colour 'zzz'"):
      self.assertIn(frag, t.error)

  def test_a_missing_file(self):
    t = run(os.path.join(self.dir, "absent.tile"))
    self.assertEqual(t.rc, 1)
    self.assertIn("cannot read", t.error)

  def test_the_palette_decides_what_a_colour_is(self):
    # a name the palette file knows only as input (mauve) is still not a colour name
    pal = os.path.join(self.dir, "p.env")
    with open(pal, "w") as f:
      f.write("mauve=#010203\npurple=#040506\n")
    self.ok("tile=1\ncolor=purple\n", pre="pal_load '%s'" % pal)
    self.bad("tile=1\ncolor=mauve\n", "unknown colour", pre="pal_load '%s'" % pal)


class OverrideTest(h.ServerBase, TileBase):
  load = False

  def setUp(self):
    h.ServerBase.setUp(self)
    TileBase.setUp(self)

  def opts(self, **kw):
    for k, v in kw.items():
      h.tmux("set", "-g", "@onebar_" + k, v)

  def parse_o(self, text, name="swd"):
    return self.parse(text, name=name, pre="ob_option_names", env=h.clean_env(self.env))

  def test_an_option_beats_the_file(self):
    self.opts(swd_color="red", swd_rank="90")
    t = self.parse_o("tile=1\ncolor=blue\nrank=10\n")
    self.assertEqual((t.rc, t["color"], t["rank"]), (0, "red", "90"))

  def test_a_dotted_key_uses_an_underscore(self):
    self.opts(swd_color_waiting="pink", swd_icon_waiting="\\x41", swd_text_waiting="hi")
    t = self.parse_o("tile=1\ncolor.waiting=yellow\n")
    self.assertEqual((t["color.waiting"], t["icon.waiting"], t["text.waiting"]),
                     ("pink", "A", "hi"))
    self.assertEqual(t.states, "waiting")

  def test_an_override_can_add_a_state_the_file_lacks(self):
    self.opts(swd_color_error="red")
    self.assertEqual(self.parse_o("tile=1\n")["color.error"], "red")

  def test_keys_with_an_underscore_of_their_own(self):
    self.opts(swd_min_cols="100")
    self.assertEqual(self.parse_o("tile=1\nmin_cols=50\n")["min_cols"], "100")

  def test_an_option_can_set_a_key_the_file_lacks(self):
    self.opts(swd_side="top", swd_when="#{@x}")
    t = self.parse_o("tile=1\n")
    self.assertEqual((t["side"], t["when"]), ("top", "#{@x}"))

  def test_a_bad_override_skips_the_tile_and_names_the_option(self):
    self.opts(swd_color="mauve")
    t = self.parse_o("tile=1\ncolor=blue\n")
    self.assertEqual(t.rc, 1)
    self.assertIn("color: unknown colour 'mauve' (from @onebar_swd_color)", t.error)

  def test_a_bad_state_override_is_reported_too(self):
    self.opts(swd_color_up="nope")
    t = self.parse_o("tile=1\n")
    self.assertEqual(t.rc, 1)
    self.assertIn("(from @onebar_swd_color_up)", t.error)

  def test_an_empty_option_is_no_override(self):
    self.opts(swd_color="")
    self.assertEqual(self.parse_o("tile=1\ncolor=blue\n")["color"], "blue")

  def test_another_tiles_options_do_not_apply(self):
    self.opts(swd_color="red", **{"swd-x_color": "green", "swd2_color": "pink"})
    self.assertEqual(self.parse_o("tile=1\ncolor=blue\n")["color"], "red")
    self.assertEqual(self.parse_o("tile=1\ncolor=blue\n", name="swd-x")["color"], "green")
    self.assertEqual(self.parse_o("tile=1\ncolor=blue\n", name="swd2")["color"], "pink")

  def test_the_contract_version_cannot_be_overridden(self):
    self.opts(swd_tile="2")
    self.assertEqual(self.parse_o("tile=1\n").rc, 0)

  def test_the_toggle_and_unrelated_options_are_not_keys(self):
    self.opts(swd="off", swd_foo="x", swd_at="1", narrow_cols="50", wrap="shed")
    t = self.parse_o("tile=1\n")
    self.assertEqual((t.rc, "foo" in t.rec, "swd" in t.rec), (0, False, False))

  def test_overrides_are_read_only_when_listed(self):
    self.opts(swd_color="red")
    # without ob_option_names the parser never asks tmux
    t = self.parse("tile=1\ncolor=blue\n", name="swd", env=h.clean_env(self.env))
    self.assertEqual(t["color"], "blue")


if __name__ == "__main__":
  unittest.main()
