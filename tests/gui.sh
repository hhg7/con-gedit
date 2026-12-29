#!/bin/bash
# Runs folding tests, each in a gedit and an X server of its own (30 tests, about 30 s).
# usage: gui.sh [test...]; INST=<prefix of the gedit to test>, OUTDIR=<logs and screenshots>,
#        PLUGINS=<plugins to copy to the user's folder, for a gedit that is not in its prefix>
#
# It needs Xvfb, openbox, xdotool, xclip and imagemagick. They are in the container of gedit.def, built
# on trillian as /mnt/ceph/dcondon/prog/gedit-container/gedit.sif. There, with this directory as
# /dev/shm/gedit-fold/t and both patched source trees in /dev/shm/gedit-fold/src, build.sh [asan] builds
# the gedit to test, and mutate.py <n> 8 runs n mutants. Run the container with
# --bind /dev/shm,/mnt/ceph/dcondon/prog/gedit-container/bwrap:/usr/bin/bwrap
#
# perl-server.t tests the language server for Perl; it needs no gedit.
#
# The members_ tests also need pylsp and clangd. They are not in the container: put them, or scripts that
# run them from unpacked packages, in /dev/shm/gedit-fold/lsp/bin.
R=/dev/shm/gedit-fold
export PATH=$R/lsp/bin:$PATH
INST=${INST:-$R/inst}
T=$(cd "$(dirname "$0")" && pwd)
OUTDIR=${OUTDIR:-$R/out}
export T INST OUTDIR
one() {
	name=$1
	out=$OUTDIR/$name
	rm -rf "$out"; mkdir -p "$out/home/.local/share/gedit" "$out/run"; chmod 700 "$out/run"
	cp -r "$T/plugin" "$out/home/.local/share/gedit/plugins"
	[ -n "$PLUGINS" ] && cp -r $PLUGINS "$out/home/.local/share/gedit/plugins/"
	mkdir -p "$out/home/.config/glib-2.0/settings"
	cat > "$out/home/.config/glib-2.0/settings/keyfile" <<K
[org/gnome/gedit/plugins]
active-plugins=['foldtest', 'docinfo', 'modelines', 'codecomment', 'sort', 'codecompletion']
[org/gnome/gedit/preferences/editor]
ensure-trailing-newline=true
wrap-mode='word'
auto-indent=false
K
	if [ -d "$T/style" ]; then
		cp -r "$T/style/." "$out/home/.local/share/"
		echo "style-scheme-for-light-theme-variant='black_cobalt'
style-scheme-for-dark-theme-variant='black_cobalt'
[org/gnome/gedit/preferences/ui]
theme-variant='dark'" >> "$out/home/.config/glib-2.0/settings/keyfile"
	fi
	export HOME=$out/home XDG_RUNTIME_DIR=$out/run XDG_CONFIG_HOME=$out/home/.config XDG_DATA_HOME=$out/home/.local/share
	export GSETTINGS_BACKEND=keyfile XDG_DATA_DIRS=$INST/share:/usr/local/share:/usr/share LC_ALL=C.UTF-8 NO_AT_BRIDGE=1 GDK_BACKEND=x11
	export FOLDTEST_OUT=$out FOLDTEST_NAME=$name G_SLICE=always-malloc PYTHONDONTWRITEBYTECODE=1
	exec {fd}<> <(:)
	Xvfb -displayfd $fd -screen 0 1400x700x24 -nolisten tcp > "$out/xvfb.log" 2>&1 & x=$!
	read -r -t 20 d <&$fd
	export DISPLAY=:$d
	openbox > /dev/null 2>&1 & o=$!
	L=$INST/lib/x86_64-linux-gnu
	LD_LIBRARY_PATH=${PRE:+$PRE:}$L timeout ${LIMIT:-60} dbus-run-session -- $WRAP $INST/bin/gedit --standalone > "$out/log" 2>&1
	s=$?
	kill $o $x 2> /dev/null
	[ $s = 0 ] && echo "PASS $name" || echo "FAIL $name ($s)"
}
export -f one
tests=${*:-c keys edit copy primary drag search save python perl languages indent bottom wrap scroll tabs batches members_python members_nowhere members_self members_folded members_c members_cpp members_tabs members_crash members_large perl_modules perl_functions perl_hover large}
printf '%s\n' $tests | xargs -P ${JOBS:-16} -I{} bash -c 'one {}'
