#!/bin/bash
# Install the packages in this folder, with the programs that code completion
# asks about Python (pylsp) and C and C++ (clangd), and turn the plugin on.
# Run it as yourself, not with sudo: the last step changes your own settings.
set -euo pipefail
cd "$(dirname "$0")"

if [ "$EUID" = 0 ]; then
	echo "Run this without sudo; it asks for the password itself." >&2
	exit 1
fi

sudo apt install --allow-change-held-packages ./*.deb python3-pylsp clangd
sudo apt-mark hold gedit gedit-common libgedit-gtksourceview-300-3 libgedit-gtksourceview-300-common

plugins=$(gsettings get org.gnome.gedit.plugins active-plugins)
case $plugins in
	*"'codecompletion'"*) ;;
	*"']") gsettings set org.gnome.gedit.plugins active-plugins "${plugins%]}, 'codecompletion']" ;;
	*) gsettings set org.gnome.gedit.plugins active-plugins "['codecompletion']" ;; # the list was empty
esac
