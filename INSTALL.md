./install.sh

# Optional, for Java: Eclipse JDT Language Server, which Ubuntu does not have. It runs on the openjdk-21 or -25 of Ubuntu.
mkdir -p ~/.local/share/jdtls ~/.local/bin
curl https://download.eclipse.org/jdtls/milestones/1.64.0/jdt-language-server-1.64.0-202612071418.tar.gz | tar xz -C ~/.local/share/jdtls
ln -s ~/.local/share/jdtls/bin/jdtls ~/.local/bin/jdtls
