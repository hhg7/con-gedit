# con-gedit

gedit 48.1 for Ubuntu 26.04, with code folding and code completion.

- **Folding.** A chevron beside the line numbers collapses the lines between
  brackets, and lines that are indented under another. Plain text and diffs
  collapse at brackets only.
- **Completion.** Typing `text.` in Python, `p->` in C or `std::` in C++ lists
  the members, with their signatures and documentation. The Code Completion
  plugin asks a language server: `pylsp` for Python, `clangd` for C and C++, and
  `jdtls` for Java.
- **Perl documentation.** `use St` lists the installed modules, `LWP::UserAgent->`
  and `$object->` list methods, and the third letter of a function that the
  program imports lists the functions. The documentation shows beside the list,
  and under a module or function that the pointer rests on. The plugin reads the
  files of the modules of the `perl` in `$PATH`; it never runs them.

| View menu | Shortcut |
|---|---|
| Collapse | Ctrl+Shift+[ |
| Expand | Ctrl+Shift+] |
| Collapse All | Ctrl+Alt+[ |
| Expand All | Ctrl+Alt+] |

Ctrl+Space opens the completion list anywhere.

## Installing

`./build.sh` unpacks the sources, builds the packages, and runs `./install.sh`,
which installs them, holds them so that apt does not replace them, and turns the
plugin on. Both ask for your password. `INSTALL.md` has the extra steps for Java.

## Contents

| Path | Contents |
|---|---|
| `gedit-48.1/debian/patches/0001-code-folding.patch` | folding |
| `gedit-48.1/debian/patches/0002-code-completion.patch` | the Code Completion plugin |
| `libgedit-gtksourceview-299.5.0/debian/patches/` | five changes to gedit's text library that these need |
| `*.orig.tar.*`, `*.dsc`, `*.debian.tar.xz` | the sources as Ubuntu ships them |
| `tests/` | unit and interface tests; the headers of `gui.sh` and `perl-server.t` say how to run them |

## License

The changes are under the licenses of what they change: the GNU GPL for gedit
and the GNU LGPL for libgedit-gtksourceview. See `debian/copyright` in each
folder.
