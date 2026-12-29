#!/bin/bash
# Build and install gedit with code folding: a chevron beside the line numbers
# collapses the lines between brackets, and View > Collapse (Ctrl+{), Expand
# (Ctrl+}), Collapse All (Ctrl+Alt+[) and Expand All (Ctrl+Alt+]) do so from the
# keyboard. Lines indented under another collapse as well, in every language but
# not in plain text and diffs.
#
# It also has a plugin, Code Completion, that lists the members of an object
# while you type, in Python (with pylsp), C and C++ (clangd) and Java (jdtls,
# which is not in Ubuntu; see INSTALL.md). In Perl it lists modules, what they
# export and their methods, and shows their documentation, also under the pointer.
# install.sh turns the plugin on.
#
# Sources: gedit 48.1-9build1 and libgedit-gtksourceview 299.5.0-4, the versions
# Ubuntu 26.04 ships, fetched from
# http://archive.ubuntu.com/ubuntu/pool/universe/ and checked against the
# SHA-256 sums in the .dsc files. The local changes are
# gedit-48.1/debian/patches/0001-code-folding.patch, which adds the folding,
# 0002-code-completion.patch in the same folder, which adds the plugin, and,
# in libgedit-gtksourceview-299.5.0/debian/patches,
# 0001-search-invisible-text.patch, which makes Find and Replace look into
# collapsed lines, 0002-gutter-skip-hidden-lines.patch, which keeps scrolling
# past large collapsed blocks quick, and 0003-classes-for-folding.patch, which
# tells brackets in comments and strings from those in code,
# 0004-taller-completion-list.patch, and 0005-details-on-screen.patch, which
# keeps long documentation from going past the bottom of the screen.
#
# The packages are held afterwards so that apt does not replace them. If Ubuntu
# ships a newer gedit, unhold them, then move the patches onto the new sources.
#
# tests/gui.sh tests the result, and tests/perl-server.t the part that reads
# Perl modules; their headers say how.
set -euo pipefail
cd "$(dirname "$0")"

# A clone has only debian/ of each source tree.
unpack() { # <tree> <tarball>
	[ -f "$1/meson.build" ] || tar xf "$2" --strip-components=1 -C "$1"
}
unpack gedit-48.1 gedit_48.1.orig.tar.xz
unpack libgedit-gtksourceview-299.5.0 libgedit-gtksourceview_299.5.0.orig.tar.bz2

sudo apt-get build-dep --no-install-recommends ./libgedit-gtksourceview-299.5.0 ./gedit-48.1

# Build with the system perl and python, not those of perlbrew or conda.
for tree in libgedit-gtksourceview-299.5.0 gedit-48.1; do
	(cd "$tree" && env -u PERL5LIB -u PERL_LOCAL_LIB_ROOT -u PERL_MB_OPT -u PERL_MM_OPT \
		PATH=/usr/sbin:/usr/bin:/sbin:/bin dpkg-buildpackage -b -us -uc)
done

# Leave only the packages just built for install.sh, which takes all that are here.
arch=$(dpkg --print-architecture)
gedit=$(dpkg-parsechangelog -l gedit-48.1/debian/changelog -S Version)
library=$(dpkg-parsechangelog -l libgedit-gtksourceview-299.5.0/debian/changelog -S Version)
for deb in *.deb; do
	case $deb in
		"gedit_${gedit}_$arch.deb" | "gedit-common_${gedit}_all.deb") ;;
		"libgedit-gtksourceview-300-3_${library}_$arch.deb" | "libgedit-gtksourceview-300-common_${library}_all.deb") ;;
		*) rm "$deb" ;;
	esac
done
./install.sh
