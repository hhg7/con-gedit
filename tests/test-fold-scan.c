/*Tests of _gedit_fold_scan() in gedit/gedit-fold-scan.c, without a display.

To run, with the patches applied to gedit-48.1:
gcc -I../gedit-48.1/gedit test-fold-scan.c ../gedit-48.1/gedit/gedit-fold-scan.c \
	$(pkg-config --cflags --libs glib-2.0) -o /tmp/tfs && /tmp/tfs

A region is written "first-last:open,close", with lines from 0; close is -1 for
an indented block. In the texts below, comments run from # to the end of the line
and strings are between double quotes, which stands in for the highlighting.
Expected values were worked out by hand from the texts.*/

#include "gedit-fold-scan.h"
#include <string.h>

static void
get_spans (const gchar *text, GArray *comments, GArray *strings)
{
	gint offset = 0;
	GeditFoldSpan span = { -1, -1 };
	gchar kind = 0;

	for (const gchar *p = text; ; p = g_utf8_next_char (p), offset++)
	{
		if (kind == '#' && (*p == '\n' || *p == '\r' || *p == '\0'))
		{
			span.end = offset;
			g_array_append_val (comments, span);
			kind = 0;
		}
		else if (kind == '"' && *p == '"')
		{
			span.end = offset + 1;
			g_array_append_val (strings, span);
			kind = 0;
		}
		else if (kind == 0 && (*p == '#' || *p == '"'))
		{
			kind = *p;
			span.start = offset;
		}

		if (*p == '\0')
			break;
	}
}

static void
check (const gchar *text, GeditFoldScanFlags flags, const gchar *expected)
{
	GArray *comments = g_array_new (FALSE, FALSE, sizeof (GeditFoldSpan));
	GArray *strings = g_array_new (FALSE, FALSE, sizeof (GeditFoldSpan));
	GArray *regions;
	GString *found = g_string_new (NULL);

	get_spans (text, comments, strings);
	regions = _gedit_fold_scan (text, comments, strings, 8, flags);

	for (guint i = 0; i < regions->len; i++)
	{
		GeditFoldRegion *r = &g_array_index (regions, GeditFoldRegion, i);

		g_string_append_printf (found, "%s%d-%d:%d,%d", i ? " " : "",
					r->start_line, r->last_line, r->open_offset, r->close_offset);
	}

	g_assert_cmpstr (found->str, ==, expected);

	g_string_free (found, TRUE);
	g_array_free (regions, TRUE);
	g_array_free (comments, TRUE);
	g_array_free (strings, TRUE);
}

#define B GEDIT_FOLD_SCAN_DEFAULT
#define I GEDIT_FOLD_SCAN_INDENT
#define P (I | GEDIT_FOLD_SCAN_PYTHON)
#define C (I | GEDIT_FOLD_SCAN_HASH_LINES)
#define L (I | GEDIT_FOLD_SCAN_LISP)

static void
test_brackets (void)
{
	check ("", B, "");
	check ("a\nb\n", B, "");
	check ("f {\n\ta\n}\n", B, "0-1:2,7");
	check ("(\na\n)", B, "0-1:0,4");
	check ("[\na\n]", B, "0-1:0,4");
	check ("{\n}\n", B, "");                              // nothing between to hide
	check ("{ a }\n", B, "");
	check ("{\n{\na\n}\n}\n", B, "0-3:0,8 1-2:2,6");      // nested
	check ("f({\na\n})\n", B, "0-1:1,7");                 // the outer of two that end together
	check ("f({\na\n},\nb\n)\n", B, "0-3:1,11");          // the longest of a line
	check ("({\na\n}\n)\n{\nb\n}\n", B, "0-2:0,7 4-5:9,13");
	check ("(\na\n) {\nb\n}\n", B, "0-1:0,4 2-3:6,10");   // a closing line that opens
	check ("é{\na\n}\n", B, "0-1:1,5");                   // offsets are characters
}

static void
test_unbalanced (void)
{
	check ("{\na\n", B, "");
	check ("a\n}\nb\n", B, "");
	check ("{\n(\na\n}\n", B, "0-2:0,6");                 // "(" is never closed
	check ("{\na)\nb\n}\n", B, "0-2:0,7");                // a stray ")" stays inside
	check ("[\n(\na\n]\n", B, "0-2:0,6");
}

static void
test_ignored (void)
{
	check ("{ # }\na\n}\n", B, "0-1:0,8");
	check ("# {\na\nb\n# }\n", B, "");
	check ("{\n\"}\"\n}\n", B, "0-1:0,6");
	check ("\"(\"\na\nb\n\")\"\n", B, "");                // two strings do not pair
	check ("\"(\na\nb\n)\"\n", B, "0-2:1,7");             // one string does
	check ("{\n\\}\na\n}\n", B, "0-2:0,7");               // escaped
	check ("{\n\\\\}\na\n", B, "");                       // an escaped backslash; "}" is on the next line
	check ("(\n\\(x)\na\n)\n", B, "");                    // "\(" is not code, so ")" closes early
	check ("(\n\\(x)\na\n)\n", GEDIT_FOLD_SCAN_BACKSLASH_CODE, "0-2:0,9");
}

/*Without highlighting there are no spans at all.*/
static void
test_no_spans (void)
{
	const gchar *text = "def f():\n\ta\n\t# x\n# y\n\tb\n[\n1\n]\n";
	GArray *regions = _gedit_fold_scan (text, NULL, NULL, 8, P);

	g_assert_cmpint (regions->len, ==, 2);
	g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 0).last_line, ==, 4);
	g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 1).last_line, ==, 6);
	g_array_free (regions, TRUE);
}

static void
test_line_ends (void)
{
	check ("{\r\na\r\n}\r\n", B, "0-1:0,6");
	check ("{\ra\r}\r", B, "0-1:0,4");
	check ("{\xe2\x80\xa9" "a\xe2\x80\xa9}", B, "0-1:0,4");
	check ("{\n\n\n}", B, "0-2:0,4");
	check ("(\\\n{\na\n}\n)", B, "0-3:0,9 1-2:3,7");      // a backslash escapes only on its own line
}

static void
test_python_blocks (void)
{
	check ("def f():\n\ta\n\tb\nc\n", B, "");
	check ("def f():\n\ta\n\tb\nc\n", P, "0-2:0,-1");
	check ("if a:\n  b\nelse:\n  c\n", P, "0-1:0,-1 2-3:10,-1");
	check ("def f():\n  if a:\n    b\n  c\n", P, "0-3:0,-1 1-2:11,-1");
	check ("def f():\n  a\n\n\nb\n", P, "0-1:0,-1");      // blank lines after stay
	check ("def f():\n  a\n  # x\n\nb\n", P, "0-2:0,-1"); // a comment at the end goes along
	check ("def f():\n  a\n# x\n  b\n", P, "0-3:0,-1");   // an outdented one ends nothing
	check ("a\n  # x\nb\n", P, "");                       // a comment opens nothing
	check ("def f():\n  # x\n  a\n", P, "0-2:0,-1");
	check ("def f(a,\n  b):\n  c\nd\n", P, "0-2:0,-1");   // a header on two lines
	check ("f(\na,\nb\n)\nc\n", P, "0-2:1,8");
	check ("f(a,\n  b)\nc\n", P, "");
	check ("x = {\n  a:\n    b\n}\n", P, "0-2:4,17");     // lines in braces are no blocks
	check ("def f():\n  \"x\ny\n\"\nb\n", P, "0-3:0,-1"); // a string at column 0
	check ("def f():\n  a = \\\n1\nb\n", P, "0-2:0,-1");  // a continued line
	check ("if a:\n\tb\n        c\nd\n", P, "0-2:0,-1");  // a tab is 8 columns
	check ("if a:\n  if b:\n\tc\nd\n", P, "0-2:0,-1 1-2:8,-1");
}

/*Lines that are not indented under anything do not collapse. Imports did until
48.1-9build1+local2.*/
static void
test_python_flat (void)
{
	check ("import a\nimport b\nc\n", P, "");
	check ("import sys\n\n# x\ndel sys.path[0]\n\nimport a\nfrom b import c\n\nd\n", P, "");
	check ("import a\nimport b\nif c:\n  import d\n", P, "2-3:18,-1");
	check ("import z\nfrom a import (\nb,\n)\nd\n", P, "1-2:23,28"); // the bracket still does
	check ("def f():\n  import a\n  import b\n", P, "0-2:0,-1");
}

/*Indented blocks in languages other than Python.*/
static void
test_indented (void)
{
	check ("if a\n  b\nfi\n", I, "0-1:0,-1");
	check ("a:\n  b:\n    c\n  d\ne\n", I, "0-3:0,-1 1-2:5,-1");
	check ("f() {\n\ta\n\tb\n}\n", I, "0-2:4,12");       // the bracket, whose last line shows
	check ("f\n{\n\ta\n}\n", I, "1-2:2,7");
	check ("if (a)\n  {\n    b;\n  }\nc\n", I, "0-3:0,-1 1-2:9,20"); // GNU braces
	check ("f {\n  a\n  }\nb\n", I, "0-1:2,10");          // an indented closing line shows
	check ("f {\n  a\n  }\n  b\n", I, "0-3:0,-1");        // unless the block goes on
	check ("f {\n  a\n\n  }\nb\n", I, "0-2:2,11");
	check ("a {\n\tb\n} else {\n\tc\n}\n", I, "0-1:2,7 2-3:14,19");
	check ("a \"x\n  y\n  z\"\nb\n", I, "");             // a string is no block
	check ("a \\\n  b \\\n  c\nd\n", I, "");            // nor are continued lines
	check ("a\n  \"x\"\nb\n", I, "0-1:0,-1");           // a string of its own line is
	check ("f(a,\n  b);\nc\n", I, "");                   // wrapped arguments
	check ("f(a,\n  b)\n{\n\tc\n}\n", I, "2-3:10,15");
	check ("if (a &&\n    b)\n\tc;\nd\n", I, "0-2:0,-1");
	check ("f(\n  a\n) {\n  b\n}\n", I, "0-1:1,7 2-3:9,15");
	check ("(\n  a,\n  {\n    b\n  },\n  {\n    c\n  },\n  d\n);\n", I, "0-8:0,41 2-3:9,19 5-6:24,34");
	check ("f(a, {\n  b\n},\nc);\n", I, "0-2:1,15");
	check ("[0,1)\na\n  b\nc\n", I, "1-2:6,-1");         // "[" is never closed
	check ("if a\n  f(\nb\n  c\n", I, "0-1:0,-1 2-3:10,-1");
	check ("a\n  )\nb\n", I, "0-1:0,-1");
	check ("a\n  b\n\"x\"\n  c\n", I, "0-1:0,-1 2-3:6,-1"); // a string from the start of a line
	check ("a\n\"\n  x\"\nb\n", I, "");
	check ("({\na\n  b\n})\n", I, "0-2:0,10 1-2:3,-1"); // the innermost bracket counts
	check ("f\n  (\n  a\n  )\nb\n", I, "0-3:0,-1 1-2:4,12");
}

static void
test_hash_lines (void)
{
	const gchar *text = "if (a)\n\tb;\n#if X\n\tc;\n#endif\nd;\n";

	/* "#" starts a comment in the texts of check(), so there are no spans here. */
	GArray *regions = _gedit_fold_scan (text, NULL, NULL, 8, C);

	g_assert_cmpint (regions->len, ==, 1);
	g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 0).last_line, ==, 3);
	g_array_free (regions, TRUE);

	regions = _gedit_fold_scan (text, NULL, NULL, 8, I);
	g_assert_cmpint (regions->len, ==, 2);
	g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 0).last_line, ==, 1);
	g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 1).start_line, ==, 2);
	g_array_free (regions, TRUE);

	regions = _gedit_fold_scan ("a;\n#if X\n  b;\n#endif\n  c;\nd;\n", NULL, NULL, 8, C);
	g_assert_cmpint (regions->len, ==, 0);
	g_array_free (regions, TRUE);

	regions = _gedit_fold_scan ("a;\n  #if X\nb;\n", NULL, NULL, 8, C);
	g_assert_cmpint (regions->len, ==, 0);
	g_array_free (regions, TRUE);
}

static void
test_lisp (void)
{
	check ("(define (f x)\n  (if a\n    b\n    c))\n(g)\n", L, "0-3:0,-1 1-3:16,-1");
	check ("(define (f x)\n  (if a\n    b\n    c))\n(g)\n", I, "0-2:0,34 1-2:16,33");
}

static void
test_tab_width (void)
{
	const gchar *text = "a\n   b\n\tc\nd\n";
	const guint regions_of[] = { 1, 1, 2 }; // with tabs of 2, 3 and 4 columns, c is left of, at and right of b

	for (gint i = 0; i < 3; i++)
	{
		GArray *regions = _gedit_fold_scan (text, NULL, NULL, i + 2, I);

		g_assert_cmpint (regions->len, ==, regions_of[i]);
		g_assert_cmpint (g_array_index (regions, GeditFoldRegion, 0).last_line, ==, 2);
		g_array_free (regions, TRUE);
	}
}

/*The bound is a guess with room to spare: each text took up to 0.09 s when
this was written, with -fsanitize=address,undefined.*/
static void
check_speed (GString *text, GeditFoldScanFlags flags)
{
	GTimer *timer = g_timer_new ();
	GArray *regions = _gedit_fold_scan (text->str, NULL, NULL, 8, flags);

	g_test_message ("%u bytes, %f s", (guint) text->len, g_timer_elapsed (timer, NULL));
	g_assert_cmpfloat (g_timer_elapsed (timer, NULL), <, 1.0);
	g_array_free (regions, TRUE);
	g_timer_destroy (timer);
	g_string_free (text, TRUE);
}

/*Texts of 1 MB that could take long: one line with very many brackets, blocks in
blocks as deep as 1 MB allows, and very many short lines.*/
static void
test_speed (void)
{
	GString *brackets = g_string_new (NULL);
	GString *deep = g_string_new (NULL);
	GString *lines = g_string_new (NULL);

	for (gint i = 0; i < 100000; i++)
		g_string_append (brackets, "{\"a\":[1]},");

	for (gint i = 0; i < 1400; i++)
		g_string_append_printf (deep, "%*sa\n", i, "");

	for (gint i = 0; i < 200000; i++)
		g_string_append (lines, "a\n b\n");

	check_speed (brackets, B);
	check_speed (deep, I);
	check_speed (lines, I);
}

int
main (int argc, char **argv)
{
	g_test_init (&argc, &argv, NULL);
	g_test_set_nonfatal_assertions ();
	g_test_add_func ("/fold-scan/brackets", test_brackets);
	g_test_add_func ("/fold-scan/unbalanced", test_unbalanced);
	g_test_add_func ("/fold-scan/ignored", test_ignored);
	g_test_add_func ("/fold-scan/line-ends", test_line_ends);
	g_test_add_func ("/fold-scan/no-spans", test_no_spans);
	g_test_add_func ("/fold-scan/python-blocks", test_python_blocks);
	g_test_add_func ("/fold-scan/python-flat", test_python_flat);
	g_test_add_func ("/fold-scan/indented", test_indented);
	g_test_add_func ("/fold-scan/hash-lines", test_hash_lines);
	g_test_add_func ("/fold-scan/lisp", test_lisp);
	g_test_add_func ("/fold-scan/tab-width", test_tab_width);
	g_test_add_func ("/fold-scan/speed", test_speed);
	return g_test_run ();
}
