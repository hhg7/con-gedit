#!/bin/bash
# inside the container: build both trees into /dev/shm/gedit-fold/inst
# usage: build.sh [asan]
R=/dev/shm/gedit-fold
I=$R/inst B=$R/build O=
[ "$1" = asan ] && I=$R/inst-asan B=$R/build-asan O="-Db_sanitize=address,undefined -Db_lundef=false"
mkdir -p $B
export LC_ALL=C.UTF-8
L=$I/lib/x86_64-linux-gnu
[ -d $B/lib ] || meson setup $B/lib $R/src/libgedit-gtksourceview-299.5.0 --prefix=$I --libdir=lib/x86_64-linux-gnu -Dgtk_doc=false -Dbuildtype=debugoptimized $O > $B/lib.setup.log 2>&1 || { tail -30 $B/lib.setup.log; exit 1; }
ninja -C $B/lib install > $B/lib.log 2>&1 || { grep -A8 "error\|warning" $B/lib.log | head -60; exit 1; }
export PKG_CONFIG_PATH=$L/pkgconfig LD_LIBRARY_PATH=$L
[ -d $B/gedit ] || meson setup $B/gedit $R/src/gedit-48.1 --prefix=$I --libdir=lib/x86_64-linux-gnu -Dgtk_doc=false -Duser_documentation=false -Dbuildtype=debugoptimized $O > $B/gedit.setup.log 2>&1 || { tail -30 $B/gedit.setup.log; exit 1; }
ninja -C $B/gedit install > $B/gedit.log 2>&1 || { grep -A8 "error\|FAILED" $B/gedit.log | head -80; exit 1; }
grep -A6 "warning" $B/gedit.log | grep -A6 "fold\|gedit-view" | head -40
glib-compile-schemas $I/share/glib-2.0/schemas
echo built
