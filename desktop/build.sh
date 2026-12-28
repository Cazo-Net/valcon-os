#!/bin/sh
# Build the Valcon OS desktop preview ISO with Debian's live-build.
#
# live-build runs in a Debian 13 chroot under output-desktop/, so the result does not
# depend on the host's distribution. Nothing outside output-desktop/ is written.
#
#   sudo ./build.sh              build with KDE Plasma
#   sudo DESKTOP=name ./build.sh build with desktops/name/ instead
#
# TOOLS=1    add the attack surface tools, see tools/README.md
# AI=1       add the Hakyon assistant in ai/ (2.5 GB model, downloaded once)
# RECON=1    add Nazron in recon/, the dashboard for scanning a client's systems, and Client mode
# MIRROR     Debian mirror (default http://deb.debian.org/debian)
# SECURITY   Debian security mirror (default http://deb.debian.org/debian-security)
# SNAPSHOT   take Debian's packages as they were at this time, such as 20261224T000000Z, from Debian's
#            archive of the past. With it, the same commit gives the same image, see README.md
# PICTURES   a file to use as Debian's list of pictures of apps, instead of today's
# APT_PROXY  optional HTTP proxy for package downloads, used only during the build
set -eu

here=$(cd "$(dirname "$0")" && pwd)
top=$(dirname "$here")
out=$top/output-desktop
builder=$out/builder
work=$builder/work
version=$(cat "$top/VERSION")
desktop=${DESKTOP:-kde}
mirror=${MIRROR:-http://deb.debian.org/debian}
security=${SECURITY:-http://deb.debian.org/debian-security}
proxy=${APT_PROXY:-}
snapshot=${SNAPSHOT:-}
if [ -n "$snapshot" ]; then
	mirror=http://snapshot.debian.org/archive/debian/$snapshot
	security=http://snapshot.debian.org/archive/debian-security/$snapshot
fi
# Where the finished system gets Debian's packages. finish-apt.sh puts these in place of a snapshot.
final=https://deb.debian.org/debian
final_security=https://deb.debian.org/debian-security
[ -z "$snapshot" ] || { final=$mirror; final_security=$security; }
# The time that everything made by this build carries: that of the commit, not of the day of the build.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$top" log -1 --format=%ct)}"
suite=trixie

[ "$(id -u)" = 0 ] || { echo "build.sh needs root, to create the build chroot" >&2; exit 1; }
[ -d "$here/desktops/$desktop" ] || { echo "No such desktop: $desktop" >&2; exit 1; }
for t in debootstrap curl; do
	command -v $t >/dev/null || { echo "Install $t first" >&2; exit 1; }
done
keyring=/usr/share/keyrings/debian-archive-keyring.gpg
[ -f "$keyring" ] || { echo "Install debian-archive-keyring first" >&2; exit 1; }

cleanup() {
	# live-build unmounts its own chroot, except when it is interrupted.
	for m in $(awk -v b="$builder/" 'index($2, b) == 1 {print $2}' /proc/mounts | sort -r); do
		umount "$m" || umount -l "$m"
	done
}
trap cleanup EXIT
trap 'exit 1' INT TERM

cleanup
mkdir -p "$out"
# The compilers have to be from the same time as well.
if [ "$(cat "$builder/.ready" 2>/dev/null || echo none)" != "$snapshot" ]; then
	cleanup
	rm -rf --one-file-system "$builder"
	http_proxy=$proxy debootstrap --variant=minbase --keyring="$keyring" \
		"$suite" "$builder" "$mirror" "$(ls /usr/share/debootstrap/scripts/$suite 2>/dev/null || echo /usr/share/debootstrap/scripts/sid)"
	echo "$snapshot" > "$builder/.ready"
fi
# So do the packages that were compiled with them. The attack surface tools have a build of their own.
if [ "$(cat "$out/snapshot" 2>/dev/null)" != "$snapshot" ]; then
	for dir in "$out"/*/; do
		case $dir in "$builder/" | "$out/tools/") ;; *) rm -f "$dir"*.deb "$dir"built-from ;; esac
	done
	echo "$snapshot" > "$out/snapshot"
fi
rm -f "$builder/etc/apt/apt.conf.d/99proxy"
[ -z "$proxy" ] || echo "Acquire::http::Proxy \"$proxy\";" > "$builder/etc/apt/apt.conf.d/99proxy"
# What the build itself needs. A desktop and our own apps can add more, such as a compiler.
tools="live-build ca-certificates librsvg2-bin python3 fonts-inter grub-common qt6-l10n-tools"
for list in "$here/desktops/$desktop/build-packages.list" "$here/apps/build-packages.list"; do
	[ ! -f "$list" ] || tools="$tools $(grep -v '^#' "$list" | tr '\n' ' ')"
done
if ! chroot "$builder" dpkg -s $tools >/dev/null 2>&1; then
	chroot "$builder" apt-get update
	DEBIAN_FRONTEND=noninteractive chroot "$builder" apt-get install -y --no-install-recommends \
		$tools
fi

mount -t proc proc "$builder/proc"
mount -t sysfs sysfs "$builder/sys"
mount --bind /dev "$builder/dev"
mount -t devpts devpts "$builder/dev/pts"

in_builder() { chroot "$builder" env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C sh -c "cd /work && $1"; }

mkdir -p "$work"
[ ! -f "$work/config/common" ] || in_builder "lb clean"
rm -rf "$work/config" "$work/art" "$work/part" "$work/setup"
cp -r "$here/art" "$work/art"

in_builder "lb config \
	--distribution $suite \
	--architectures amd64 \
	--archive-areas 'main non-free-firmware' \
	--mirror-bootstrap '$mirror' --mirror-chroot '$mirror' \
	--mirror-chroot-security '$security' \
	--mirror-binary '$final' --mirror-binary-security '$final_security' \
	${proxy:+--apt-http-proxy '$proxy'} \
	--apt-recommends false \
	--backports true \
	--firmware-chroot false --firmware-binary false \
	--binary-images iso-hybrid \
	--bootloaders 'grub-pc grub-efi' \
	--debian-installer none \
	--memtest none \
	--chroot-squashfs-compression-type zstd --chroot-squashfs-compression-level 19 \
	--image-name valcon-desktop \
	--iso-application 'Valcon OS' --iso-publisher 'CAZO NET' --iso-volume VALCON_OS \
	--bootappend-live 'boot=live components quiet splash fbcon=map:9 username=valcon user-fullname=Valcon hostname=valcon'"

# Assemble the configuration: shared parts, the installer, undo for updates, the USB stick's storage, the chosen
# desktop, then the parts on top of it.
c=$work/config
mkdir -p "$c/archives"
cp "$here"/common/archives/* "$c/archives/"
# Debian's lists say how long they are valid. Those of the past no longer are. finish-apt.sh takes this out again.
[ -z "$snapshot" ] || echo 'Acquire::Check-Valid-Until "false";' > "$c/archives/snapshot.conf"
cp "$here/bootloader/kernels.hook.binary" "$c/hooks/normal/0100-valcon-kernels.hook.binary"
for part in "$here/common" "$here/installer" "$here/undo" "$here/storage" "$here/desktops/$desktop" "$here/inspector" "$here/sandbox" "$here/privacy" "$here/settings" "$here/apps" "$here/graphics" "$here/gaming" "$here/security" "$here/setup"; do
	cp "$part/packages.list" "$c/package-lists/$(basename "$part").list.chroot"
	mkdir -p "$c/includes.chroot"
	[ ! -d "$part/includes" ] || cp -r "$part/includes/." "$c/includes.chroot/"
	for h in "$part"/hooks/*.hook.chroot; do
		[ -f "$h" ] || continue
		sed "s/@VERSION@/$version/g" "$h" > "$c/hooks/normal/$(basename "$h")"
		chmod +x "$c/hooks/normal/$(basename "$h")"
	done
done
[ -z "$snapshot" ] || sed -i "s,^URIs: https://deb.debian.org/debian$,URIs: $mirror," "$c/includes.chroot/etc/apt/sources.list.d/valcon-firmware.sources"
# What has to be compiled of our own apps: the traffic counter of Task Monitor, Darjon
# and Kalmon. Their tests are for the finished system, so they stay out of the image.
rm -rf "$work/traffic" "$work/native"
cp -r "$here/apps/traffic" "$here/apps/native" "$work/"
cp "$here/desktops/kde/frame/shape.h" "$work/native/shared/"	# the outline of cards, the same as the desktop's
in_builder "make -s -C traffic clean install DESTDIR=/work/config/includes.chroot"
# While the installer makes Windows smaller, this keeps its files whole in a power cut.
cp "$here/installer/ntfs-order.c" "$work/"
in_builder "gcc -O2 -Wall -Wextra -shared -fPIC -Wl,-z,relro,-z,now ntfs-order.c -o config/includes.chroot/usr/share/valcon/installer-bin/ntfs-order.so"
in_builder "cmake -G Ninja -S native -B native/build -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DTESTS=ON >/dev/null
	cmake --build native/build && DESTDIR=/work/config/includes.chroot cmake --install native/build --strip"
cp "$work/native/build/tests/files-test" "$work/native/build/tests/editor-test" "$builder"/usr/lib/*/libQt6Test.so.6 "$out/"	# the image has no use for that library
# The network scanner keeps to the scope rules and client folders of Hakyon, also where the assistant is not installed.
mkdir -p "$c/includes.chroot/usr/lib/valcon-ai"
cp -r "$here/ai/includes/usr/lib/valcon-ai/valcon_ai" "$c/includes.chroot/usr/lib/valcon-ai/"
find "$c/includes.chroot" -name __pycache__ -prune -exec rm -r {} +

# Where Debian's pictures of apps are today, for Matjon. The signed list in the release still
# has their old addresses. Only addresses are taken from this one, and without it those pictures are missing.
mkdir -p "$c/includes.chroot/usr/share/valcon-store"
if [ -n "${PICTURES:-}" ]; then
	cp "$PICTURES" "$c/includes.chroot/usr/share/valcon-store/pictures.yml.xz"
else
	curl -fsSL --retry 3 -o "$c/includes.chroot/usr/share/valcon-store/pictures.yml.xz" \
		"https://appstream.debian.org/data/$suite/main/Components-amd64.yml.xz" ||
		{ rm -f "$c/includes.chroot/usr/share/valcon-store/pictures.yml.xz"; echo "Matjon: Debian's pictures are not available now" >&2; }
fi
# Debian changes this list about once a month and keeps no old ones, so whoever builds the image again needs this copy.
rm -f "$out/pictures.yml.xz"
cp "$c/includes.chroot/usr/share/valcon-store/pictures.yml.xz" "$out/" 2>/dev/null || true

# ClamAV with fixes that Debian 13 does not have yet, see inspector/clamav/build.sh. The
# packages are kept in output-desktop/clamav/ for the next build.
clamav=$(sed -n 's/^version=//p' "$here/inspector/clamav/build.sh")
if [ ! -f "$out/clamav/clamav_${clamav}_amd64.deb" ]; then
	rm -rf "$out/clamav" "$work/clamav"
	cp -r "$here/inspector/clamav" "$work/clamav"
	in_builder "sh clamav/build.sh /work/clamav/debs"
	mv "$work/clamav/debs" "$out/clamav"
	rm -rf "$work/clamav"
fi
mkdir -p "$c/packages.chroot"
cp "$out"/clamav/*.deb "$c/packages.chroot/"

# Parts of KDE that Valcon builds with fixes: the library for the shapes of the bars, the one that
# records the screen, what every program loads at its start, and the phone link. See the build.sh of each. They are kept in output-desktop/, and built again when a fix changes.
for part in "$here/desktops/$desktop/ksvg" "$here/desktops/$desktop/kpipewire" "$here/desktops/$desktop/app-start" "$here/settings/kdeconnect"; do
	[ -d "$part" ] || continue
	name=$(basename "$part")
	if ! (cd "$part" && sha256sum *) | cmp -s - "$out/$name/built-from"; then
		rm -rf "$out/$name" "$work/$name"
		cp -r "$part" "$work/$name"
		in_builder "sh $name/build.sh /work/$name/debs"
		mv "$work/$name/debs" "$out/$name"
		(cd "$part" && sha256sum *) > "$out/$name/built-from"
		rm -rf "$work/$name"
	fi
	cp "$out/$name"/*.deb "$c/packages.chroot/"
done

# KDE's programs with a window in Valcon's look, see desktops/kde/apps/README.md. Kept and built again like the parts above.
for part in "$here/desktops/$desktop"/apps/*/; do
	[ -d "$part" ] || continue
	name=$(basename "$part")
	rm -rf "$work/kde-apps"
	mkdir "$work/kde-apps"
	cp -r "$part" "$here/desktops/$desktop/apps/build.sh" "$here/apps/native/shared/look.h" "$here/apps/native/shared/look.cpp" \
		"$here/desktops/kde/frame/shape.h" "$work/kde-apps/"
	(cd "$work/kde-apps" && find . -type f | LC_ALL=C sort | xargs sha256sum) > "$work/kde-apps.sum"
	if ! cmp -s "$work/kde-apps.sum" "$out/$name/built-from"; then
		rm -rf "$out/$name"
		in_builder "sh kde-apps/build.sh $name /work/kde-apps/debs"
		mv "$work/kde-apps/debs" "$out/$name"
		mv "$work/kde-apps.sum" "$out/$name/built-from"
	fi
	rm -rf "$work/kde-apps" "$work/kde-apps.sum"
	cp "$out/$name"/*.deb "$c/packages.chroot/"
done

# Valcon's update source and its public key, and the "valcon" command. Built whenever the
# public key is in the repository (it may be public). The source ships switched off and turns
# itself on once CAZO's server is open; see packaging/build-packages.sh.
keyring="$top/packaging/valcon-archive-keyring.pgp"
have_keyring=0
if [ -f "$keyring" ]; then
	have_keyring=1
	rm -rf "$work/own-packages"
	sh "$top/packaging/build-packages.sh" "$keyring" "$work/own-packages"
	mkdir -p "$c/packages.chroot"
	cp "$work"/own-packages/*.deb "$c/packages.chroot/"
	echo "valcon-archive-keyring" > "$c/package-lists/valcon-keyring.list.chroot"
	echo "valcon-cli" >> "$c/package-lists/valcon-keyring.list.chroot"
fi

# The attack surface tools: our own packages, built in a chroot of their own because
# they need compilers, and a hook.
if [ "${TOOLS:-0}" = 1 ]; then
	[ -d "$out/tools" ] || { echo "Build the tools first, see tools/README.md" >&2; exit 1; }
	# tools/build-packages.sh writes down which time of Debian its packages are from. An unpinned image takes
	# packages from before that was written down; a pinned one does not, because nothing says what they are.
	tools_snapshot=$(cat "$out/tools/snapshot" 2>/dev/null || true)
	[ "$tools_snapshot" = "$snapshot" ] || {
		echo "The tools in $out/tools are from SNAPSHOT=${tools_snapshot:-(none)}, this image from SNAPSHOT=${snapshot:-(none)}." >&2
		echo "Build the tools again with the same SNAPSHOT, see tools/README.md" >&2; exit 1; }
	# Packages from before the tools got their makers' names have only the old names, which are left out below.
	grep '^[^#]' "$here/tools/packaging.list" | cut -d'|' -f2 | while read -r package; do
		ls "$out/tools/${package}_"*.deb > /dev/null 2>&1 || {
			echo "The tools in $out/tools have no package $package: they are from before the tools were renamed." >&2
			echo "Build the tools again, see tools/README.md" >&2; exit 1; }
	done || exit 1
	mkdir -p "$c/packages.chroot"
	cp "$out"/tools/*.deb "$c/packages.chroot/"
	# Not the empty packages with the tools' old names. Those are for the systems that have a tool under such a name.
	grep '^[^#]' "$here/tools/packaging.list" | cut -d'|' -f4 | while read -r old; do rm -f "$c/packages.chroot/${old}_"*.deb; done
	cp "$here/tools/packages.list" "$c/package-lists/tools.list.chroot"
	cp "$here/tools/0600-tools.hook.chroot" "$c/hooks/normal/"
	chmod +x "$c/hooks/normal/0600-tools.hook.chroot"
fi

# The Hakyon assistant: its files, our own build of the model server, and the model.
# The server and the model are kept in output-desktop/ai/ for the next build.
if [ "${AI:-0}" = 1 ]; then
	cp "$here/ai/packages.list" "$c/package-lists/ai.list.chroot"
	cp -r "$here/ai/includes/." "$c/includes.chroot/"
	find "$c/includes.chroot/usr/lib/valcon-ai" -name __pycache__ -prune -exec rm -r {} +
	mkdir -p "$out/ai" "$c/packages.chroot" "$c/includes.chroot/usr/share/valcon-ai/models" \
		"$c/includes.chroot/usr/share/icons/hicolor/scalable/apps"
	cp "$here/art/logo.svg" "$c/includes.chroot/usr/share/icons/hicolor/scalable/apps/valcon-ai.svg"  # an icon theme can replace it
	# Built again when ai/runtime/ changes, like the parts of KDE above. The model stays.
	if ! (cd "$here/ai/runtime" && sha256sum *) | cmp -s - "$out/ai/built-from"; then
		rm -rf "$work/ai-runtime"
		rm -f "$out"/ai/*.deb "$out/ai/built-from"
		cp -r "$here/ai/runtime" "$work/ai-runtime"
		in_builder "sh ai-runtime/build.sh /work/ai-runtime/debs"
		cp "$work"/ai-runtime/debs/*.deb "$out/ai/"
		(cd "$here/ai/runtime" && sha256sum *) > "$out/ai/built-from"
		rm -rf "$work/ai-runtime"
	fi
	cp "$out"/ai/*.deb "$c/packages.chroot/"
	model() { sed -n "/^\[standard\]/,/^\[/s/^$1 = \"\(.*\)\"/\1/p" "$here/ai/includes/usr/share/valcon-ai/models.toml"; }
	file=$(model file)
	# The kept model is checked each time, which takes seconds: nothing else in the build looks inside it.
	model_ok() { echo "$(model sha256)  $1" | sha256sum -c --status 2>/dev/null; }
	if ! model_ok "$out/ai/$file"; then
		[ ! -e "$out/ai/$file" ] || echo "$out/ai/$file does not match models.toml, downloading it again" >&2
		rm -f "$out/ai/$file"
		curl -fL --retry 3 -C - -o "$out/ai/$file.part" "$(model url)"
		echo "$(model sha256)  $out/ai/$file.part" | sha256sum -c || { rm "$out/ai/$file.part"; exit 1; }
		mv "$out/ai/$file.part" "$out/ai/$file"
	fi
	ln "$out/ai/$file" "$c/includes.chroot/usr/share/valcon-ai/models/" 2>/dev/null ||
		cp "$out/ai/$file" "$c/includes.chroot/usr/share/valcon-ai/models/"
fi

# Nazron, with the scope rules and records that it shares with the assistant.
if [ "${RECON:-0}" = 1 ]; then
	cp "$here/recon/packages.list" "$c/package-lists/recon.list.chroot"
	cp -r "$here/recon/includes/." "$c/includes.chroot/"
	mkdir -p "$c/includes.chroot/usr/lib/valcon-ai" "$c/includes.chroot/usr/share/icons/hicolor/scalable/apps"
	cp -r "$here/ai/includes/usr/lib/valcon-ai/valcon_ai" "$c/includes.chroot/usr/lib/valcon-ai/"
	find "$c/includes.chroot/usr/lib/valcon-ai" "$c/includes.chroot/usr/lib/valcon-recon" -name __pycache__ -prune -exec rm -r {} +
	# The "valcon" command comes from the valcon-cli package when the keyring is in the repository;
	# only without it does Recon bring its own copy, so it is never installed twice.
	[ "$have_keyring" = 1 ] || sh "$top/cli/install.sh" "$c/includes.chroot"
	# What shows older programs in Client mode. It is kept in output-desktop/x11/, and built again when it changes.
	if ! (cd "$here/recon/x11" && sha256sum *) | cmp -s - "$out/x11/built-from"; then
		rm -rf "$out/x11" "$work/x11"
		cp -r "$here/recon/x11" "$work/x11"
		"$work/x11/fetch.py" "$work/x11/fetched"
		in_builder "sh x11/build.sh x11/fetched /work/x11/debs"
		mv "$work/x11/debs" "$out/x11"
		(cd "$here/recon/x11" && sha256sum *) > "$out/x11/built-from"
		rm -rf "$work/x11"
	fi
	mkdir -p "$c/packages.chroot"
	cp "$out"/x11/*.deb "$c/packages.chroot/"
	for a in recon client; do
		cp "$here/art/$a.svg" "$c/includes.chroot/usr/share/icons/hicolor/scalable/apps/valcon-$a.svg"
	done
fi

# Render the artwork.
i=$c/includes.chroot/usr/share
mkdir -p "$i/icons/hicolor/scalable/apps"
cp "$here/art/logo.svg" "$i/icons/hicolor/scalable/apps/valcon.svg"
cp "$here/art/customize.svg" "$i/icons/hicolor/scalable/apps/valcon-customize.svg"
cp "$here/art/security.svg" "$i/icons/hicolor/scalable/apps/valcon-security.svg"
cp "$here/art/install.svg" "$i/icons/hicolor/scalable/apps/valcon-install.svg"
cp "$here/art/storage.svg" "$i/icons/hicolor/scalable/apps/valcon-storage.svg"
branding=$c/includes.chroot/etc/calamares/branding/valcon
sed -i "s/@VERSION@/$version/g" "$branding/branding.desc"
in_builder "rsvg-convert -w 256 art/logo.svg -o ${branding#"$work/"}/logo.png && \
	rsvg-convert -w 200 art/logo.svg -o ${branding#"$work/"}/welcome.png"
mkdir -p "$branding/lang"
cp "$here/installer/lang/calamares-valcon_en.ts" "$work/"
in_builder "/usr/lib/qt6/bin/lrelease calamares-valcon_en.ts -qm ${branding#"$work/"}/lang/calamares-valcon_en.qm"

# The picture behind the first-start setup: the desktop's wallpaper, drawn once more.
mkdir -p "$work/setup"
cp -r "$here/setup/background.py" "$here/desktops/kde/themes" "$here/desktops/kde/wallpapers" "$work/setup/"
in_builder "python3 setup/background.py setup > config/includes.chroot/usr/share/valcon/setup.jpg"

# Let the desktop generate its own files, such as themes and the boot screen. It must also
# write config/live-theme/, the pictures of the start menu.
cp -r "$here/desktops/$desktop" "$work/part"
mkdir -p "$work/part/downloads" "$out/downloads"
if [ -f "$here/desktops/$desktop/downloads.txt" ]; then
	while read -r sum name url; do
		case $sum in ''|\#*) continue ;; esac
		f=$out/downloads/$name
		echo "$sum  $f" | sha256sum -c --status 2>/dev/null || curl -fsSL --retry 3 -o "$f" "$url"
		echo "$sum  $f" | sha256sum -c --quiet
		cp "$f" "$work/part/downloads/"
	done < "$here/desktops/$desktop/downloads.txt"
fi
in_builder "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH part/prepare.sh config/includes.chroot"

# Start menu: live-build's own GRUB files with our theme and menu in place of its own.
mkdir -p "$c/bootloaders"
cp -r "$builder/usr/share/live/build/bootloaders/grub-pc" "$c/bootloaders/"
rm -r "$c/bootloaders/grub-pc/live-theme"
mv "$c/live-theme" "$c/bootloaders/grub-pc/"
cp "$c/bootloaders/grub-pc/live-theme/screen.png" "$c/bootloaders/grub-pc/splash.png"  # or live-build adds its own
cp "$here/bootloader/"*.cfg "$c/bootloaders/grub-pc/"
sed -i "s/@VERSION@/$version/g" "$c/bootloaders/grub-pc/grub.cfg"

# Valcon's update source turns itself on at the first "apt update" that reaches CAZO's server. Not while the image
# is built, or the image would depend on that. finish-apt.sh takes this out again.
mkdir -p "$c/includes.chroot/var/lib/valcon"
touch "$c/includes.chroot/var/lib/valcon/updates-auto-enabled"

# Names what goes into this image, see storage/hooks/. The model has its checksum in models.toml.
(cd "$c" && find includes.chroot hooks package-lists packages.chroot bootloaders \( -type f ! -name '*.gguf' -o -type l \) | LC_ALL=C sort |
	tar -c --no-recursion --mtime=@0 --owner=0 --group=0 --numeric-owner -T - | sha256sum | cut -c1-64) > "$work/image-id"
mv "$work/image-id" "$c/includes.chroot/usr/share/valcon/image-id"
# The packed image only gives files that are newer than the commit its time. One that was kept from an earlier build,
# such as the model, can be older and would bring a time of its own.
find "$c/includes.chroot" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +

# zstd unpacks several times faster than live-build's default, xz. The larger blocks make up
# for the size.
# These are the steps of "lb build", with one of our own before the system is packed.
cp "$here/finish-apt.sh" "$work/"
image=$work/valcon-desktop-amd64.hybrid.iso
ready=$work/valcon-desktop-amd64.ready
rm -f "$image" "$ready"
# The pipeline reports tee's status. Only a successful builder may stage its image,
# since a later step can fail after lb binary has already written the ISO.
{
	in_builder "export SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH MKSQUASHFS_OPTIONS='-b 256K'
		lb bootstrap && lb chroot && sh finish-apt.sh chroot '$snapshot' && lb installer && lb binary && lb source" &&
		mv "$image" "$ready"
} 2>&1 | tee "$out/build.log"

iso=$out/valcon-desktop-$version-amd64.iso
[ -f "$ready" ] && [ -s "$ready" ] || { echo "Build failed, see $out/build.log" >&2; exit 1; }
# The storage of a USB stick starts at 8 GiB. A larger image would overwrite it.
[ "$(stat -c %s "$ready")" -lt 8589934592 ] || { echo "The image must be smaller than 8 GiB, see storage/README.md" >&2; exit 1; }
mv "$ready" "$iso"
cp "$work"/chroot.packages.live "$out/packages.txt" 2>/dev/null || true
(cd "$out" && sha256sum "$(basename "$iso")" > "$(basename "$iso").sha256")
# What somebody needs to know to build the same image again, see README.md.
{
	echo "commit $(git -C "$top" rev-parse HEAD)$(git -C "$top" diff --quiet HEAD -- || echo ' with changes')"
	echo "DESKTOP=$desktop TOOLS=${TOOLS:-0} AI=${AI:-0} RECON=${RECON:-0} SNAPSHOT=$snapshot"
	(cd "$out" && sha256sum "$(basename "$iso")" $(ls pictures.yml.xz */*.deb 2>/dev/null))
} > "$out/built-from.txt"
ls -lh "$iso"
