"""Runs one folding test inside gedit; see gui.sh.

A test is a generator: it yields the milliseconds to let gedit run before it goes
on. Keys and clicks are real X events from xdotool."""

import os
import subprocess
import sys
import traceback

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GtkSource", "300")
from gi.repository import Gdk, Gedit, Gio, GLib, GObject, Gtk, GtkSource

OUT = os.environ["FOLDTEST_OUT"]
NAME = os.environ["FOLDTEST_NAME"]

# Time to let one input reach gedit and be drawn. A guess; nothing failed at 150 ms.
STEP = 250

TEXT_C = """int f(void)
{
	int a = 1;
	if (a) {
		a = 2;
		a = 3;
	}
	return a; /* { */
}

int g(int a,
      int b)
{
	return "{"[0];
}
"""

TEXT_PY = '''"""Doc
string (
x
y
)
"""
import sys

# why
del sys.path[0]

import os
from pathlib import Path

X = 1

def f(a):
	if a:
		return [
			1,
			2,
		]
	return None
'''

TEXT_PL = """use strict;
my @a = qw(
	one
	two
);
# {
my %h = (
	x => "}",
	y => { z => 1 },
);
foreach my $x (sort keys %h) {
	print "$x {\\n" if $x =~ m/^\\(/;
	print $#{ $h{$x} };
}
"""


class Test:
	def __init__(self, window):
		self.window = window
		self.failed = False
		self.typing = None

	@property
	def view(self):
		return self.window.get_active_view()

	@property
	def doc(self):
		return self.window.get_active_document()

	def check(self, what, got, expected):
		ok = got == expected
		self.failed |= not ok
		print(("ok   " if ok else "FAIL ") + what + ("" if ok else f"\n  got      {got!r}\n  expected {expected!r}"), flush=True)

	def text(self, hidden=True):
		return self.doc.get_text(*self.doc.get_bounds(), hidden)

	def shown(self):
		"""The numbers of the lines that show, from 1, as the gutter does."""
		lines = []
		for n in range(self.doc.get_line_count()):
			i = self.doc.get_iter_at_line(n)
			if self.view.get_line_yrange(i)[1] > 0:
				lines.append(n + 1)
		return lines

	def hidden(self):
		shown = set(self.shown())
		return [n + 1 for n in range(self.doc.get_line_count()) if n + 1 not in shown]

	def cursor(self):
		i = self.doc.get_iter_at_mark(self.doc.get_insert())
		return i.get_line() + 1, i.get_line_offset()

	def go(self, line, column=0):
		self.doc.place_cursor(self.doc.get_iter_at_line_offset(line - 1, column))

	def select(self, first, last):
		"""Whole lines, first to last."""
		self.doc.select_range(self.doc.get_iter_at_line(first - 1), self.doc.get_iter_at_line(last))

	def xdotool(self, *args):
		"""One at a time, or the keys of two would mix. It does not wait for gedit, so gedit can wait for it."""
		if self.typing:
			self.typing.wait()
		self.typing = subprocess.Popen(["xdotool", *args])

	def key(self, *keys):
		self.xdotool("key", "--clearmodifiers", *keys)

	def act(self, name):
		self.window.lookup_action(name).activate(None)

	def set(self, text, language):
		manager = GtkSource.LanguageManager.get_default()
		self.doc.set_language(manager.get_language(language) if language else None)
		self.doc.set_text(text)
		self.go(1)
		self.view.grab_focus()

	def screen_xy(self, window_type, x, y):
		win = self.view.get_window(window_type)
		_, ox, oy = win.get_origin()
		return int(ox + x), int(oy + y)

	def line_y(self, line):
		y, h = self.view.get_line_yrange(self.doc.get_iter_at_line(line - 1))
		return self.view.buffer_to_window_coords(Gtk.TextWindowType.TEXT, 0, y + h // 2)[1]

	def click_xy(self, x, y, button="1", *mods):
		subprocess.Popen(["xdotool", "mousemove", str(x), str(y), "click", button])

	def click_chevron(self, line):
		"""The chevron column is the last 16 pixels of the gutter."""
		width = self.view.get_border_window_size(Gtk.TextWindowType.LEFT)
		self.click_xy(*self.screen_xy(Gtk.TextWindowType.LEFT, width - 8, self.line_y(line)))

	def end_xy(self, line):
		i = self.doc.get_iter_at_line(line - 1)
		if not i.ends_line():
			i.forward_to_line_end()
		r = self.view.get_iter_location(i)
		x, y = self.view.buffer_to_window_coords(Gtk.TextWindowType.TEXT, r.x, r.y + r.height // 2)
		return self.screen_xy(Gtk.TextWindowType.TEXT, x, y)

	def is_drawn(self, x, y):
		"""Whether something is drawn within 6 pixels of a point on the screen."""
		root = Gdk.get_default_root_window()
		pixels = Gdk.pixbuf_get_from_window(root, x - 6, y - 6, 13, 13)
		row, n = pixels.get_rowstride(), pixels.get_n_channels()
		data = pixels.get_pixels()
		return len({data[j * row + i * n:j * row + i * n + 3] for j in range(13) for i in range(13)}) > 1

	def chevron_xy(self, line):
		width = self.view.get_border_window_size(Gtk.TextWindowType.LEFT)
		return self.screen_xy(Gtk.TextWindowType.LEFT, width - 8, self.line_y(line))

	def shot(self, name):
		subprocess.run(["import", "-window", "root", f"{OUT}/{name}.png"])

	def clipboard(self, which):
		"""Read by another process, as another program would."""
		out = f"{OUT}/clip.txt"
		return subprocess.Popen(f"timeout 3 xclip -o -selection {which} > {out}", shell=True), out

	# -- tests ---------------------------------------------------------------

	def test_c(self):
		self.set(TEXT_C, "c"); yield STEP
		self.click_chevron(2); yield STEP
		self.check("a click collapses f", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.shot("c-folded")
		x, y = self.end_xy(2)
		self.check("chevrons and ellipsis", [self.is_drawn(*self.chevron_xy(n)) for n in (1, 2, 9, 13)] + [self.is_drawn(x + 7, y), self.is_drawn(x + 60, y)],
			[False, True, False, True, True, False])
		self.check("the text is whole", self.text(), TEXT_C)
		self.check("not modified by folding", self.doc.can_undo() and self.text() != TEXT_C, False)
		self.click_chevron(2); yield STEP
		self.check("a second click expands it", self.hidden(), [])
		self.click_chevron(4); yield STEP
		self.check("inner block", self.hidden(), [5, 6])
		self.click_chevron(2); yield STEP
		self.click_chevron(2); yield STEP
		self.check("the inner block stays collapsed", self.hidden(), [5, 6])
		x, y = self.end_xy(4)
		self.click_xy(x + 5, y); yield STEP
		self.check("a click on the ellipsis expands", self.hidden(), [])
		self.click_chevron(1); yield STEP
		self.check("no chevron on line 1", self.hidden(), [])
		self.check("the click on line 1 did not break the text", self.text(), TEXT_C)

	def test_keys(self):
		self.set(TEXT_C, "c"); yield STEP
		self.go(5, 3); yield STEP
		self.key("ctrl+shift+bracketleft"); yield STEP
		self.check("collapse at cursor", self.hidden(), [5, 6])
		self.check("cursor left the block", self.cursor(), (4, 9))
		self.key("ctrl+shift+bracketleft"); yield STEP
		self.check("again collapses the outer block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.check("cursor on its header", self.cursor(), (2, 1))
		self.go(9, 1); self.key("ctrl+shift+bracketright"); yield STEP
		self.check("expand from the closing line", self.hidden(), [5, 6])
		self.key("ctrl+shift+bracketleft"); yield STEP
		self.check("collapse from the closing line", (self.hidden(), self.cursor()), ([3, 4, 5, 6, 7, 8], (9, 1)))
		self.key("ctrl+shift+bracketright"); yield STEP
		self.check("expand at cursor", self.hidden(), [5, 6])
		self.key("ctrl+alt+bracketright"); yield STEP
		self.check("expand all", self.hidden(), [])
		self.key("ctrl+alt+bracketleft"); yield STEP
		self.check("collapse all", self.hidden(), [3, 4, 5, 6, 7, 8, 14])
		self.act("unfold-all"); self.go(5, 1); self.act("fold-all"); yield STEP
		self.check("the cursor leaves nested blocks", self.cursor(), (2, 1))
		self.act("fold-all"); self.click_chevron(13); yield STEP
		self.check("collapsing all twice does not double a block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.click_chevron(13); yield STEP
		self.go(2, 1)
		self.key("Down"); yield STEP
		self.check("Down passes the block", self.cursor()[0], 9)
		self.key("Up"); yield STEP
		self.check("Up passes it", self.cursor()[0], 2)
		self.key("End", "Right"); yield STEP
		self.check("Right passes it", self.cursor(), (9, 0))
		self.key("Left"); yield STEP
		self.check("Left passes it", self.cursor(), (2, 1))
		self.key("ctrl+Right"); yield STEP
		self.check("a word right keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8, 14])
		self.key("ctrl+End"); yield STEP
		self.key("ctrl+Home"); yield STEP
		self.key("Page_Down"); yield STEP
		self.key("Page_Up"); yield STEP
		self.check("moving around keeps it", self.hidden(), [3, 4, 5, 6, 7, 8, 14])

	def test_edit(self):
		self.set(TEXT_C, "c"); yield STEP
		self.click_chevron(2); yield STEP
		self.go(1, 0); self.key("Return", "x"); yield STEP
		self.check("the block moves down with its line", self.hidden(), [4, 5, 6, 7, 8, 9])
		self.key("ctrl+z", "ctrl+z"); yield STEP
		self.check("undo", (self.text(), self.hidden()), (TEXT_C, [3, 4, 5, 6, 7, 8]))
		self.go(1, 11); self.key("quotedbl"); yield STEP * 2
		self.check("an open string above keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.key("BackSpace"); yield STEP * 2
		self.check("and closing it too", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.go(2, 1); self.key("Return"); yield STEP
		self.check("Enter after the bracket expands", self.hidden(), [])
		self.check("Enter kept the text", self.text(), TEXT_C.replace("{\n", "{\n\n", 1))
		self.key("BackSpace"); yield STEP
		self.click_chevron(2); yield STEP
		self.go(9, 0); self.key("Return"); yield STEP
		self.check("Enter before the closing bracket expands", self.hidden(), [])
		self.key("BackSpace"); yield STEP
		self.check("back to the text", self.text(), TEXT_C)
		self.click_chevron(2); yield STEP
		self.go(9, 0); self.key("BackSpace"); yield STEP
		self.check("BackSpace shows the line it joins", self.hidden(), [3, 4, 5, 6, 7])
		self.key("ctrl+z"); yield STEP
		self.click_chevron(2); yield STEP
		self.act("unfold-all"); self.act("fold-all"); self.go(14); yield STEP
		self.check("ready", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.go(2, 1); self.key("Delete"); yield STEP
		self.check("Delete shows the line it joins", self.hidden(), [3, 4, 5, 6, 7])
		self.key("ctrl+z"); yield STEP
		self.check("undo again", self.text(), TEXT_C)
		self.click_chevron(2); yield STEP
		self.act("unfold-all"); self.click_chevron(2); yield STEP
		self.go(2, 1); self.key("ctrl+d"); yield STEP
		self.check("deleting the header line shows the block", self.hidden(), [])
		self.key("ctrl+z"); yield STEP
		self.click_chevron(2); yield STEP
		self.go(2, 0); self.key("a"); yield STEP
		self.check("typing before the bracket keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.key("BackSpace", "Delete"); yield STEP
		self.check("deleting the bracket shows the block", self.hidden(), [])
		self.key("ctrl+z"); yield STEP
		self.act("unfold-all"); self.click_chevron(2); yield STEP
		self.check("ready again", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.go(9, 0); self.key("Delete"); yield STEP
		self.check("deleting the closing bracket too", self.hidden(), [])

	def test_copy(self):
		self.set(TEXT_C, "c"); yield STEP
		lines = TEXT_C.splitlines(True)
		block = "".join(lines[1:9])
		self.click_chevron(2); yield STEP
		self.select(2, 9); yield STEP
		p, out = self.clipboard("primary"); yield STEP * 2
		self.check("middle-click text is whole", open(out).read(), block)
		self.check("selecting keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.key("ctrl+c"); yield STEP
		p, out = self.clipboard("clipboard"); yield STEP * 2
		self.check("copied text is whole", open(out).read(), block)
		self.check("copying keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.go(16); self.key("ctrl+v"); yield STEP
		self.check("pasted text is whole", self.text(), TEXT_C + block)
		self.check("pasted text shows", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.key("ctrl+z"); yield STEP
		self.select(2, 9); self.key("ctrl+x"); yield STEP
		self.check("cut", self.text(), "".join(lines[:1] + lines[9:]))
		p, out = self.clipboard("clipboard"); yield STEP * 2
		self.check("cut text is whole", open(out).read(), block)
		self.key("ctrl+v"); yield STEP
		self.check("cut and pasted back", (self.text(), self.hidden()), (TEXT_C, []))
		self.click_chevron(2); yield STEP
		self.key("ctrl+a"); yield STEP
		self.act("copy"); yield STEP
		p, out = self.clipboard("clipboard"); yield STEP * 2
		self.check("select all, Edit > Copy", open(out).read(), TEXT_C)
		p, out = self.clipboard("primary"); yield STEP * 2
		self.check("select all, middle click", open(out).read(), TEXT_C)
		self.go(1); yield STEP
		self.select(2, 9); yield STEP
		self.act("cut"); yield STEP
		p, out = self.clipboard("clipboard"); yield STEP * 2
		self.check("Edit > Cut", (open(out).read(), self.text()), (block, "".join(lines[:1] + lines[9:])))

	def test_primary(self):
		"""A middle click in the same tab, in another tab, and losing the selection."""
		self.set(TEXT_C, "c"); yield STEP
		block = "".join(TEXT_C.splitlines(True)[1:9])
		self.click_chevron(2); yield STEP
		self.select(2, 9); yield STEP
		x, y = self.end_xy(16)
		self.click_xy(x + 3, y, "2"); yield STEP * 2
		self.check("middle click in the same tab", self.text(), TEXT_C + block)
		self.check("what it pasted shows", self.hidden(), [3, 4, 5, 6, 7, 8])
		first = self.window.get_active_tab()
		self.select(2, 9); yield STEP
		self.act("new-tab"); yield STEP * 2
		x, y = self.end_xy(1)
		self.click_xy(x + 3, y, "2"); yield STEP * 2
		self.check("middle click in another tab", self.text(), block)
		self.window.set_active_tab(first); yield STEP
		self.check("the selection is still there", self.doc.get_has_selection(), True)
		subprocess.Popen("echo other | xclip -i -selection primary", shell=True); yield STEP * 2
		self.check("another program takes the selection", self.doc.get_has_selection(), False)

	def test_drag(self):
		self.set(TEXT_C, "c"); yield STEP
		lines = TEXT_C.splitlines(True)
		block = "".join(lines[1:9])
		self.click_chevron(2); yield STEP
		self.select(2, 9); yield STEP
		x, y = self.screen_xy(Gtk.TextWindowType.TEXT, 3, self.line_y(2))
		x2, y2 = self.end_xy(16)
		subprocess.Popen(["xdotool", "mousemove", str(x), str(y), "mousedown", "1", "sleep", "0.1",
			"mousemove_relative", "20", "0", "sleep", "0.1", "mousemove_relative", "20", "10", "sleep", "0.1",
			"mousemove", str(x2 + 2), str(y2), "sleep", "0.2", "mousemove", str(x2 + 1), str(y2), "sleep", "0.2", "mouseup", "1"])
		yield 1500
		self.check("dragging moves the whole block", self.text(), "".join(lines[:1] + lines[9:]) + block)
		self.check("nothing is left hidden", self.hidden(), [])
		self.act("fold-all"); yield STEP
		self.check("and it collapses again", self.hidden(), [6, 9, 10, 11, 12, 13, 14])

	def test_search(self):
		self.set(TEXT_C, "c"); yield STEP
		self.click_chevron(13); yield STEP
		self.click_chevron(2); yield STEP
		settings = GtkSource.SearchSettings()
		self.go(1); yield STEP
		self.key("ctrl+f"); yield STEP * 2
		subprocess.Popen(["xdotool", "type", "a = 3"]); yield STEP * 3
		self.key("Return"); yield STEP
		self.check("a search finds collapsed text and shows it", (self.hidden(), self.cursor()[0]), ([14], 6))
		self.key("Escape"); yield STEP
		self.click_chevron(2); yield STEP
		self.check("collapsed again", self.hidden(), [3, 4, 5, 6, 7, 8, 14])
		tepl = self.view
		self.go(5, 0); yield STEP
		self.check("going to a hidden line shows it", self.hidden(), [14])
		self.act("unfold-all"); yield STEP
		self.click_chevron(2); yield STEP
		self.go(1); yield STEP
		for regex in False, True:
			settings = GtkSource.SearchSettings(search_text="a = [0-9]" if regex else "a = ", regex_enabled=regex)
			context = GtkSource.SearchContext.new(self.doc, settings); yield STEP * 2
			self.check(f"occurrences, regex {regex}", context.get_occurrences_count(), 3)
			n = context.replace_all("b = 7" if regex else "bb = ", -1); yield STEP
			self.check(f"replaced, regex {regex}", (n if isinstance(n, int) else n[0], self.text()),
				(3, TEXT_C.replace("a = 1", "b = 7").replace("a = 2", "b = 7").replace("a = 3", "b = 7") if regex else TEXT_C.replace("a = ", "bb = ")))
			self.check(f"replacing keeps the block, regex {regex}", self.hidden(), [3, 4, 5, 6, 7, 8])
			self.doc.undo(); yield STEP
			del context
			self.check("undone", self.text(), TEXT_C)
			self.go(1); yield STEP
			self.act("unfold-all"); self.click_chevron(2); yield STEP

	def test_save(self):
		path = f"{OUT}/saved.c"
		with open(path, "w") as f:
			f.write(TEXT_C)
		Gedit.commands_load_location(self.window, Gio.File.new_for_path(path), None, 0, 0); yield STEP * 4
		self.view.grab_focus()
		self.click_chevron(2); yield STEP
		self.check("collapsed", self.hidden(), [3, 4, 5, 6, 7, 8])
		self.check("collapsing does not modify the file", self.doc.get_modified(), False)
		self.go(1, 0); self.key("x", "ctrl+s"); yield STEP * 4
		self.check("saved text is whole", open(path).read(), "x" + TEXT_C)
		self.check("saving keeps the block", self.hidden(), [3, 4, 5, 6, 7, 8])
		with open(path, "w") as f:
			f.write("{\n1\n2\n}\n")
		self.act("revert"); yield STEP * 2
		for w in Gtk.Window.list_toplevels():
			if isinstance(w, Gtk.Dialog) and w.get_visible():
				w.response(Gtk.ResponseType.OK)
		yield STEP * 4
		self.check("a reload shows everything", (self.text(), self.hidden()), ("{\n1\n2\n}", []))
		self.act("close"); yield STEP * 2

	def test_python(self):
		self.set(TEXT_PY, "python3"); yield STEP * 2
		self.check("no chevron at the imports", [self.is_drawn(*self.chevron_xy(n)) for n in (7, 12, 13, 17)], [False, False, False, True])
		self.click_chevron(7); yield STEP
		self.check("a click there collapses nothing", self.hidden(), [])
		self.click_chevron(17); yield STEP
		self.check("a function", self.hidden(), [18, 19, 20, 21, 22, 23])
		self.shot("python-function")
		self.act("unfold-all"); yield STEP
		self.click_chevron(19); yield STEP
		self.check("a list", self.hidden(), [20, 21])
		self.act("unfold-all"); yield STEP
		self.click_chevron(17); yield STEP
		self.key("ctrl+End"); yield STEP
		self.go(24, 0); self.key("BackSpace"); yield STEP
		self.check("BackSpace after a function shows it", (self.hidden(), self.cursor()), ([], (23, 12)))
		self.key("ctrl+z"); yield STEP
		self.click_chevron(17); yield STEP
		self.key("ctrl+End"); yield STEP
		self.check("the end of the text", (self.cursor(), 23 in self.hidden()), ((24, 0), True))

	def test_perl(self):
		self.set(TEXT_PL, "perl"); yield STEP * 2
		self.act("fold-all"); yield STEP
		self.check("Perl", self.hidden(), [3, 4, 8, 9, 12, 13])
		self.shot("perl")

	def test_batches(self):
		"""The highlighting works in batches of a few ms. One that ends inside a string must not split it."""
		self.set("my @a = qw(\n" + "\tone two three\n" * 20000 + ");\n", "perl"); yield STEP * 8
		self.click_chevron(1); yield STEP
		self.check("a long list", self.text(False), "my @a = qw(\n);\n")

	def test_languages(self):
		for language, text, hidden in (
			("r", "f <- function(x) {\n\ty <- sapply(x, \\(i) {\n\t\ti\n\t})\n\ty # }\n}\n", [2, 3, 4, 5]),
			("json", '{\n\t"a": [\n\t\t1,\n\t\t"]"\n\t]\n}\n', [2, 3, 4, 5]),
			("latex", "\\foo{\n\\{ a\n% }\n}\n", [2, 3]),
			("latex", "\\foo{\n\\{ a\n% {\nb\n}\nc\n}\n", [2, 3, 4]),
			("perl", "=pod\n\n{\n\n=cut\n\nmy $x = <<E;\n(\n\nE\nf(\n\n);\ns{\n\ta\n}{b}x;\nif (/\\(/) {\n\t/[(]/;\n}\n", [12, 15, 18]),
			("sh", "f() {\n\techo \"}\"\n\techo # }\n}\n", [2, 3]),
			(None, "x (\ny\n)\n", [2]),
			("sh", "case $x in\n\ta)\n\t\tfoo\n\t\t;;\nesac\nif a; then\n\tb\nfi\ncat <<E\nx {\n  y\nE\n  z\n", [2, 3, 4, 7, 10, 11, 12, 13]),
			("html", "<div>\n  <p>\n    x\n  </p>\n</div>\n<!-- a\n  b -->\n", [2, 3, 4]),
			("yaml", "# a\na:\n  b: 1\n  c:\n    - d\ne: 2\n", [3, 4, 5]),
			("makefile", "all: a\n\tb\n\tc\n\nd = e \\\n  f \\\n  g\n", [2, 3]),
			("latex", "\\begin{a}\n  b\n  c\n\\end{a}\n", [2, 3]),
			("c", "void f(int a,\n       int b)\n{\n\tif (a)\n\t\tb;\n#ifdef X\n\tc;\n#endif\n}\n#ifdef Y\n  d;\n#endif\n", [4, 5, 6, 7, 8]),
			("scheme", "(define (f x)\n  (if x\n    1\n    2))\n(f 1)\n", [2, 3, 4]),
			("diff", "--- a\n+++ b\n@@ -1 +1 @@\n a\n+b\n c\n", []),
			(None, "a\n  b\n  c\n", []),
			("def", "", []),
		):
			self.set(text, language); yield STEP * 2
			self.act("fold-all"); yield STEP
			self.check(str(language), self.hidden(), hidden)

	def test_indent(self):
		"""An indented block in a language other than Python, and tabs of other widths."""
		self.set("if a; then\n\tb\n\tc\nfi\nd\n", "sh"); yield STEP * 2
		self.check("chevrons", [self.is_drawn(*self.chevron_xy(n)) for n in range(1, 6)], [True, False, False, False, False])
		self.click_chevron(1); yield STEP
		self.check("collapsed", self.hidden(), [2, 3])
		self.shot("indent")
		self.click_chevron(1); yield STEP
		self.check("expanded", self.hidden(), [])
		self.view.set_tab_width(3)
		self.set("a\n   b\n\tc\nd\n", "sh"); yield STEP * 2
		self.go(2); self.act("fold"); yield STEP
		self.check("a tab of 3 columns is as wide as 3 spaces", self.hidden(), [2, 3])
		self.act("unfold-all"); yield STEP
		self.view.set_tab_width(4); yield STEP * 2
		self.go(2); self.act("fold"); yield STEP
		self.check("a tab of 4 is wider", self.hidden(), [3])

	def test_survey(self):
		"""Not a check: prints what collapses in each file of $FOLDTEST_FILES, if set."""
		for path in filter(None, os.environ.get("FOLDTEST_FILES", "").split(":")):
			text = open(path, encoding="utf-8", errors="replace").read()
			language = GtkSource.LanguageManager.get_default().guess_language(path, None)
			self.set(text, language and language.get_id()); yield STEP * 4
			self.act("fold-all"); yield STEP
			hidden = set(self.hidden())
			print(f"== {os.path.basename(path)} {language and language.get_id()}")
			for n, line in enumerate(text.split("\n"), 1):
				if n not in hidden:
					print(f"{n:4}{'>' if n + 1 in hidden else ' '} {line[:100]}")

	# -- code completion ------------------------------------------------------

	def write(self, text):
		self.xdotool("type", "--delay", "30", "--clearmodifiers", text)

	def windows(self):
		"""The list of proposals and the details, None where they do not show."""
		found = [None, None]
		for window in Gtk.Window.list_toplevels():
			if isinstance(window, GtkSource.CompletionInfo) and window.get_visible():
				found[0 if self.find(window, Gtk.TreeView) else 1] = window
		return found

	def find(self, widget, kind):
		if isinstance(widget, kind):
			return widget
		if isinstance(widget, Gtk.Container):
			for child in widget.get_children():
				if found := self.find(child, kind):
					return found
		return None

	def listed(self):
		window = self.windows()[0]
		if window is None:
			return []
		model = self.find(window, Gtk.TreeView).get_model()
		return [row[4].get_label() for row in model or [] if row[4]] # 4 = the column with the proposal

	def details(self):
		window = self.windows()[1]
		if window is None:
			return None
		buffer = self.find(window, GtkSource.View).get_buffer()
		label = self.find(window, Gtk.Label)
		return buffer.get_text(*buffer.get_bounds(), True), label.get_text()

	def wait_for_list(self):
		"""Up to 15 s, which is far more than a server took on a busy machine (2 s)."""
		for i in range(150):
			yield 100
			if self.listed():
				break
		yield 400 # for the details

	def line(self, n):
		start = self.doc.get_iter_at_line(n - 1)
		end = start.copy()
		if not end.ends_line():
			end.forward_to_line_end()
		return self.doc.get_text(start, end, True)

	def test_members_python(self):
		self.set('chat = """a"""\n\n# chat\nclass A:\n\tdef one(self, é):\n\t\t"""Doc of one."""\n\t\tself.two = 1\n\n', "python3"); yield STEP * 2
		self.go(2); self.write("chat."); yield from self.wait_for_list()
		names = self.listed()
		self.check("the methods of a string", names[:4] + [len(names) > 60], ["capitalize", "casefold", "center", "count", True])
		self.check("the details", self.details(), ("def capitalize() -> str", "Return a capitalized version of the string.\n\nMore specifically, make the first character have upper case and the rest lower\ncase."))
		self.shot("members-python")
		self.write("is"); yield STEP * 2
		self.check("letters narrow it", self.listed()[:3], ["isalnum", "isalpha", "isascii"])
		self.key("BackSpace"); yield STEP * 2
		self.check("a deleted letter widens it", self.listed()[:2], ["index", "isalnum"])
		self.key("Down"); yield STEP * 2
		self.check("the details follow", (self.details() or [""])[0], "def isalnum() -> bool")
		self.key("Return"); yield STEP * 2
		self.check("Enter inserts", (self.line(2), self.listed()), ("chat.isalnum", []))
		self.write("("); yield STEP
		self.check("a bracket opens nothing", self.listed(), [])
		self.key("ctrl+z", "ctrl+z"); yield STEP * 2
		self.check("undo", self.line(2), "chat.i")
		self.doc.set_text("x = 'a'\n\n"); self.go(2); yield STEP
		self.write("x.format"); yield STEP * 6
		self.check("a complete word closes the list", self.listed(), [])
		self.key("Return"); yield STEP
		self.check("so that Enter ends the line", self.text(), "x = 'a'\nx.format\n\n")
		self.write("x.up"); yield from self.wait_for_list()
		self.key("Escape"); yield STEP
		self.check("Escape closes the list", self.listed(), [])

	def test_members_nowhere(self):
		"""Places where a dot is not an operator."""
		self.set("x = 1\n# a comment\ny = 'a string'\n\n", "python3"); yield STEP * 2
		for line, column, text in (2, 11, " x."), (3, 13, " x."), (4, 0, "1."), (4, 2, " x.."):
			self.go(line, column); self.write(text); yield STEP * 6
			self.check(f"line {line} {text!r}", self.listed(), [])
			self.key("Escape"); yield STEP
		self.set("x\n", None); yield STEP
		self.go(1, 1); self.write("."); yield STEP * 4
		self.check("plain text", self.listed(), [])
		self.set("#include <a>\n", "c"); yield STEP * 2
		self.go(1, 11); self.write(".h"); yield STEP * 6
		self.check("an #include", self.listed(), [])

	def test_members_self(self):
		"""A class of the document, after an edit, with a letter that is not ASCII before it; and Ctrl+Space."""
		self.set("class A:\n\tdef one(self, é):\n\t\t\"\"\"Doc of one.\"\"\"\n\t\tself.two = 1\n\t\t'é😀'; \n", "python3"); yield STEP * 2
		self.go(5, 8); self.write("self.t"); yield from self.wait_for_list()
		self.check("self.t", self.listed(), ["two"])
		self.key("Tab"); yield STEP
		self.check("Tab inserts", self.line(5), "\t\t'é😀'; self.two")
		self.key("Return"); self.write("\t\tself.o"); yield from self.wait_for_list()
		self.check("self.o", (self.listed(), self.details()), (["one"], ("def one(é)", "Doc of one.")))
		self.key("Escape", "Return"); self.write("isinst"); yield STEP * 3
		self.check("a plain word opens nothing", self.listed(), [])
		self.key("ctrl+space"); yield from self.wait_for_list()
		self.check("Ctrl+Space does", self.listed(), ["isinstance"])

	def test_members_folded(self):
		"""The server must see collapsed lines too."""
		self.set("class A:\n\tdef one(self):\n\t\tpass\n\tdef two(self):\n\t\tpass\n\n", "python3"); yield STEP * 2
		self.go(1); self.act("fold"); yield STEP
		self.check("collapsed", self.hidden(), [2, 3, 4, 5])
		self.go(6); self.write("A."); yield from self.wait_for_list()
		self.check("the members", [n for n in self.listed() if n in ("one", "two")], ["one", "two"])

	def test_members_c(self):
		self.set("#include <stdio.h>\nstruct s { int alpha; char *beta; };\nint main(void)\n{\n\tstruct s a, *p = &a;\n\n\treturn 0;\n}\n", "c"); yield STEP * 2
		self.go(6); self.write("\ta."); yield from self.wait_for_list()
		self.check("a struct", (self.listed(), self.details()), (["alpha", "beta"], ("int alpha", "")))
		self.shot("members-c")
		self.key("Return"); self.write(" = 1; p->"); yield from self.wait_for_list()
		self.check("a pointer", self.listed(), ["alpha", "beta"])
		self.key("Down", "Return"); yield STEP
		self.check("inserted", self.line(6), "\ta.alpha = 1; p->beta")
		self.write("; p."); yield from self.wait_for_list()
		self.check("a pointer with a dot", self.listed(), ["alpha", "beta"])
		self.write("b"); yield STEP * 2
		self.key("Return"); yield STEP
		self.check("the dot becomes an arrow", self.line(6), "\ta.alpha = 1; p->beta; p->beta")

	def test_members_cpp(self):
		self.set("#include <string>\n#include <vector>\nclass A {\npublic:\n\tint size_x;\n\t/** Doc of f. */\n\tint f(int a) const;\n\tint f(double b);\n};\n"
			"int main()\n{\n\tstd::vector<std::string> v; A a;\n\n}\n", "cpp"); yield STEP * 2
		self.go(13); self.write("\tv."); yield from self.wait_for_list()
		names = self.listed()
		self.check("a vector", [n for n in ("push_back", "size", "begin") if n not in names], [])
		self.write("siz"); yield STEP * 2
		self.check("its size", (self.listed(), (self.details() or [""])[0]), (["size"], "size_type size() const"))
		self.shot("members-cpp")
		self.key("Return"); self.write("(); a."); yield from self.wait_for_list()
		self.check("a class of the document", [n for n in self.listed() if n in ("f", "size_x")], ["size_x", "f"])
		self.key("Escape"); self.write("; std::strin"); yield from self.wait_for_list()
		self.check("a namespace", "string" in self.listed(), True)

	def test_members_tabs(self):
		"""One server for two documents. It ends with the last of them, and with the plugin."""
		def running():
			out = subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "pylsp"], capture_output=True, text=True).stdout
			return len(out.split())
		self.set("x = 'a'\n", "python3"); yield STEP * 2
		self.doc.set_modified(False); yield STEP
		self.go(2); self.write("x."); yield from self.wait_for_list()
		self.check("one server", (running(), len(self.listed()) > 60), (1, True))
		self.act("new-tab"); yield STEP * 2
		self.check("the list closes with its tab", self.windows(), [None, None])
		self.set("y = 1\n", "python3"); yield STEP
		self.go(2); self.write("y."); yield from self.wait_for_list()
		self.check("the second document", (running(), "bit_length" in self.listed()), (1, True))
		self.key("Escape"); yield STEP
		self.doc.set_modified(False); self.act("close"); yield STEP * 2
		self.check("still one server", running(), 1)
		self.doc.set_language(None); self.doc.set_modified(False)
		self.act("close"); yield STEP * 2
		self.check("no document, no server", running(), 0)

	def test_members_crash(self):
		"""A server that dies must not take the editor along."""
		self.set("x = 'a'\n", "python3"); yield STEP * 2
		self.go(2); self.write("x."); yield from self.wait_for_list()
		self.key("Escape"); yield STEP
		subprocess.run(["pkill", "-P", str(os.getpid()), "-f", "pylsp"]); yield STEP
		self.key("BackSpace"); self.write(".u"); yield STEP * 4
		self.check("no list", self.listed(), [])
		self.check("the text is as typed", self.text(), "x = 'a'\nx.u")

	def test_members_large(self):
		"""How long typing after a dot stalls the editor in a file of 40,000 lines."""
		self.set("".join(f"def f{i}(a):\n\tx = 'a'\n\treturn a\n\n" for i in range(10000)) + "x = 'a'\n", "python3"); yield 3000
		self.go(40002); self.view.scroll_to_cursor(); yield STEP * 2
		worst, last = 0, GLib.get_monotonic_time()
		def tick():
			nonlocal worst, last
			now = GLib.get_monotonic_time()
			worst, last = max(worst, now - last), now
			return True
		GLib.timeout_add(5, tick)
		self.write("x."); t = GLib.get_monotonic_time(); yield from self.wait_for_list()
		print(f"40000 lines: the list came after {(GLib.get_monotonic_time() - t) / 1e6 - .4:.1f} s, longest stall {worst / 1000:.0f} ms")
		self.check("a list", len(self.listed()) > 60, True)

	# -- Perl ------------------------------------------------------------------

	def set_perl(self, text):
		"""With the modules of perl/lib, which are read and not run."""
		self.set(f"use lib '{os.environ['T']}/perl/lib';\n{text}", "perl")

	def point(self, line, column, dx=3, dy=0):
		"""Moves the pointer to a character."""
		r = self.view.get_iter_location(self.doc.get_iter_at_line_offset(line - 1, column))
		x, y = self.view.buffer_to_window_coords(Gtk.TextWindowType.TEXT, r.x + dx, r.y + r.height // 2 + dy)
		self.xdotool("mousemove", *map(str, self.screen_xy(Gtk.TextWindowType.TEXT, x, y)))

	def wait_for_details(self):
		for i in range(100):
			yield 100
			if self.windows()[1]:
				break
		yield 200

	def test_perl_modules(self):
		self.set_perl("\n\n"); yield STEP * 2
		self.go(2); self.write("use Zo"); yield from self.wait_for_list()
		self.check("modules", self.listed(), ["Zoo::Night", "Zoo::Tools"])
		self.key("Down"); yield STEP * 2
		signature, text = self.details() or ("", "")
		self.check("the documentation", (signature, text[:33]), ("package Zoo::Tools 1.02;", "NAME\n  Zoo::Tools - Tools for a z"))
		self.shot("perl-modules")
		self.key("Return"); yield STEP * 2
		self.check("Enter inserts", (self.line(2), self.listed()), ("use Zoo::Tools", []))
		self.key("BackSpace", "BackSpace", "BackSpace", "BackSpace", "BackSpace"); self.write("Too"); yield from self.wait_for_list()
		self.check("the second part of a name", self.listed(), ["Tools"])
		self.key("Tab"); self.write(";"); self.key("Return"); yield STEP * 2
		self.check("Tab inserts", self.text().split("\n")[1:3], ["use Zoo::Tools;", ""])
		self.write("use strict"); yield STEP * 4
		self.check("a complete name closes the list", self.listed(), [])
		self.write(";"); self.key("Return"); self.write("use 5.0"); yield STEP * 4
		self.check("a version", self.listed(), [])

	def test_perl_functions(self):
		self.set_perl("use Zoo::Tools ':all';\n# note\nmy $x = 'a string';\n\n"); yield STEP * 2
		self.go(5); self.write("fe"); yield STEP * 6
		self.check("two letters", self.listed(), [])
		self.write("e"); yield from self.wait_for_list()
		self.check("three letters", (self.listed(), (self.details() or [""])[0]), (["feed_lions"], "Zoo::Tools::feed_lions"))
		self.check("a table", "    kg      Meat & bones\n" in self.details()[1], True)
		self.shot("perl-functions")
		self.key("Return"); self.write("(cou"); yield from self.wait_for_list()
		self.check("in brackets", (self.line(5), self.listed()), ("feed_lions(cou", ["count_cages"]))
		self.key("Escape"); self.write("nt); $x->"); yield STEP * 6
		self.check("an unknown object", self.listed(), [])
		for line, column, text in (3, 6, " fee"), (4, 17, " fee"), (5, 0, "$fee"), (5, 0, "sub fee"), (5, 0, "$x->{fee"), (5, 0, "$h{fee"):
			self.go(line, column); self.write(text); yield STEP * 5
			self.check(f"line {line} {text!r}", self.listed(), [])
			self.key("Escape"); yield STEP
		self.doc.set_text(f"use lib '{os.environ['T']}/perl/lib';\nuse Zoo::Night;\n\n"); yield STEP
		self.go(3); self.write("Zoo::Night->"); yield from self.wait_for_list()
		self.check("methods", self.listed(), ["close_gate", "lock_up", "new", "open_gate"])
		self.key("Escape"); self.write("new; fee"); self.key("ctrl+space"); yield STEP * 6
		self.check("only what is imported", self.listed(), [])
		self.set_perl("use Zoo::Tools ':all';\n" + "\n" * 50); yield STEP * 2
		self.go(50); self.view.scroll_to_cursor(); self.write("fee"); yield from self.wait_for_list()
		window = self.windows()[1]
		self.check("the details end on the screen", window and window.get_position()[1] + window.get_size()[1] <= 700, True)
		self.shot("perl-bottom")

	def test_perl_hover(self):
		self.set_perl("use Zoo::Tools ':all';\n\tfeed_lions(1); 'feed_lions'; # feed_lions\n\nnew(1);\n" + "\n" * 40 + "feed_lions(1);\n"); yield STEP * 2
		self.doc.set_modified(False)
		self.point(3, 5); yield from self.wait_for_details()
		self.check("a function", (self.details() or [""])[0], "Zoo::Tools::feed_lions")
		self.shot("perl-hover")
		window = self.windows()[1]
		word = self.view.get_iter_location(self.doc.get_iter_at_line_offset(2, 1))
		x, y = self.screen_xy(Gtk.TextWindowType.TEXT, *self.view.buffer_to_window_coords(Gtk.TextWindowType.TEXT, word.x, word.y + word.height))
		self.check("it is under the word", window.get_position(), (x, y))
		yield STEP * 2
		self.check("it stays when a program takes a screenshot", self.windows()[1], window)
		self.point(3, 7); yield STEP * 3
		self.check("it stays while the pointer is on the word", self.windows()[1], window)
		self.point(3, 5, dy=60); yield STEP * 4
		self.check("it stays while the pointer is in it", self.windows()[1], window)
		self.key("Shift_L"); yield STEP
		self.check("it stays when only Shift is pressed", self.windows()[1], window)
		self.point(20, 0, dx=600); yield STEP * 4
		self.check("it closes when the pointer leaves", self.windows(), [None, None])
		self.point(2, 6); yield from self.wait_for_details()
		self.check("a module", (self.details() or [""])[0], "package Zoo::Tools 1.02;")
		self.check("under the start of its name", self.windows()[1].get_position()[0], self.screen_xy(Gtk.TextWindowType.TEXT, self.view.buffer_to_window_coords(Gtk.TextWindowType.TEXT, self.view.get_iter_location(self.doc.get_iter_at_line_offset(1, 4)).x, 0)[0], 0)[0])
		self.go(4); self.write("a"); yield STEP
		self.check("it closes at a key", self.windows(), [None, None])
		for line, column in (3, 20), (3, 34), (5, 1), (4, 0):
			self.point(line, column); yield STEP * 5
			self.check(f"nothing at line {line}, column {column}", self.windows(), [None, None])
		self.go(46); self.view.scroll_to_cursor(); yield STEP * 2
		self.point(46, 4); yield from self.wait_for_details()
		window = self.windows()[1]
		self.check("at the bottom of the screen", window is not None, True)
		if window:
			(x, y), (w, h) = window.get_position(), window.get_size()
			line = self.screen_xy(Gtk.TextWindowType.TEXT, 0, self.line_y(46))[1]
			self.check("it fits, and leaves the word free", (y >= 0, y + h <= 700, line < y or line > y + h), (True, True, True))
			self.shot("perl-hover-bottom")
		self.point(46, 2); self.xdotool("click", "5"); yield STEP * 2
		self.check("it closes when the text scrolls", self.windows(), [None, None])
		self.go(4); self.view.scroll_to_cursor(); yield STEP
		self.write("fee"); yield from self.wait_for_list()
		self.point(2, 6); yield STEP * 5
		self.check("nothing over a list", (self.details() or [""])[0], "Zoo::Tools::feed_lions")
		self.key("Escape"); self.point(3, 5); yield from self.wait_for_details()
		self.doc.set_modified(False); self.act("new-tab"); yield STEP * 2
		self.check("it closes with its tab", self.windows(), [None, None])

	def test_wrap(self):
		"""A header that takes several rows: the chevron is on the first, the ellipsis on the last."""
		self.set("f(" + "word " * 60 + "{\n\ta\n}\nx);\n", "c"); yield STEP
		y, h = self.view.get_line_yrange(self.doc.get_start_iter())
		row = self.view.get_iter_location(self.doc.get_start_iter()).height
		self.check("the header wraps", h > 2 * row, True)
		self.click_chevron(1); yield STEP
		self.check("collapsed", self.hidden(), [2, 3])
		self.shot("wrap")
		x, y = self.end_xy(1)
		self.click_xy(x - 20, y); yield STEP
		self.check("a click left of the ellipsis moves the cursor", (self.hidden(), self.cursor()[0]), ([2, 3], 1))
		self.click_xy(x + 6, y); yield STEP
		self.check("a click on the ellipsis expands", self.hidden(), [])

	def test_scroll(self):
		"""Copying, typing and reloading the layout must not move the view."""
		self.set("".join(f"void f{i}(void)\n{{\n\ta;\n\tb;\n}}\n" for i in range(300)), "c"); yield STEP * 2
		self.act("fold-all"); yield STEP
		self.go(1 + 5 * 200); self.view.scroll_to_cursor(); yield STEP * 2
		top = self.view.get_visible_rect().y
		self.check("scrolled", top > 1000, True)
		self.select(1 + 5 * 200, 5 + 5 * 200); yield STEP
		self.key("ctrl+c"); yield STEP * 2
		self.check("copying", self.view.get_visible_rect().y, top)
		self.go(1 + 5 * 200, 3); self.key("x", "BackSpace"); yield STEP * 2
		self.check("typing", self.view.get_visible_rect().y, top)
		y = self.line_y(2 + 5 * 200)
		self.click_chevron(2 + 5 * 200); yield STEP
		self.check("expanding leaves the line where it is", self.line_y(2 + 5 * 200), y)
		self.click_chevron(2 + 5 * 200); yield STEP
		self.check("collapsing too", self.line_y(2 + 5 * 200), y)
		self.check("still whole", self.text(False).count("a;"), 0)

	def test_tabs(self):
		"""Closing tabs and windows with collapsed text, and an empty file."""
		self.set(TEXT_C, "c"); yield STEP
		self.act("fold-all"); yield STEP
		self.act("new-tab"); yield STEP
		for name in "fold", "unfold", "fold-all", "unfold-all":
			self.act(name); yield 50
		self.check("an empty tab", (self.text(), self.hidden()), ("", []))
		self.act("close"); yield STEP
		self.check("the first tab is as it was", self.hidden(), [3, 4, 5, 6, 7, 8, 14])
		self.doc.set_text(""); yield STEP
		self.check("emptied", self.hidden(), [])
		self.doc.set_text(TEXT_C) # leaves a scan pending when the tab closes
		self.doc.set_modified(False)
		self.act("close"); yield STEP
		for name in "fold", "unfold", "fold-all", "unfold-all":
			self.act(name); yield 50
		self.check("no tab", self.view, None)

	def test_bottom(self):
		"""Collapsed text that ends the file, with and without a last newline."""
		for end in "", "\n":
			self.set("def f():\n\ta\n\tb" + end, "python3"); yield STEP * 2
			self.click_chevron(1); yield STEP
			# GTK always shows a last line that has no newline; it is blank here.
			self.check(f"end {end!r}", (self.hidden(), self.text(False)),
				([2, 3], "def f():\n") if end else ([2], "def f():\n"))
			self.key("ctrl+Home"); self.key("Down", "Down"); yield STEP
			self.key("ctrl+End"); yield STEP
			print("cursor", self.cursor(), self.hidden())
			self.check("text", self.text(), "def f():\n\ta\n\tb" + end)

	def test_large(self):
		n = 20000
		text = "".join(f"void f{i}(void)\n{{\n\tif (x) {{\n\t\ty(\"{{\");\n\t}}\n}}\n" for i in range(n))
		t = GLib.get_monotonic_time()
		self.set(text, "c"); yield 5000
		worst = 0
		last = GLib.get_monotonic_time()
		def tick():
			nonlocal worst, last
			now = GLib.get_monotonic_time()
			worst = max(worst, now - last)
			last = now
			return True
		tid = GLib.timeout_add(5, tick)
		self.go(3, 0)
		for i in range(5):
			self.key("a", "b", "BackSpace", "BackSpace"); yield STEP
		print(f"{n * 6} lines: longest stall while typing {worst / 1000:.0f} ms")
		worst = 0; last = GLib.get_monotonic_time()
		self.act("fold-all"); yield 1000
		print(f"fold all: longest stall {worst / 1000:.0f} ms")
		self.shot("large")
		worst = 0; last = GLib.get_monotonic_time()
		self.key("Page_Down"); yield STEP
		self.key("a"); yield STEP
		print(f"typing with all collapsed: longest stall {worst / 1000:.0f} ms")
		worst = 0; last = GLib.get_monotonic_time()
		self.act("unfold-all"); yield 1000
		print(f"unfold all: longest stall {worst / 1000:.0f} ms")
		self.check("nothing hidden", self.text(False) == self.text(), True)
		GLib.source_remove(tid)


class FoldTest(GObject.Object, Gedit.WindowActivatable):
	__gtype_name__ = "FoldTest"
	window = GObject.Property(type=Gedit.Window)

	def do_activate(self):
		if not getattr(Gio.Application.get_default(), "fold_test", None):
			Gio.Application.get_default().fold_test = self
			GLib.timeout_add(1000, self.start)

	def do_deactivate(self):
		pass

	def do_update_state(self):
		pass

	def start(self):
		self.test = Test(self.window)
		self.steps = getattr(self.test, "test_" + NAME)()
		self.step()
		return False

	def step(self):
		try:
			GLib.timeout_add(next(self.steps), self.step)
			return False
		except StopIteration:
			pass
		except BaseException:
			traceback.print_exc(file=sys.stdout)
			self.test.failed = True
		print("FAILED" if self.test.failed else "PASSED", flush=True)
		os._exit(1 if self.test.failed else 0)
