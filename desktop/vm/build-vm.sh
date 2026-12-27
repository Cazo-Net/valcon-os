#!/bin/sh
# Make ready-made virtual machines for VMware and VirtualBox from a Valcon image.
#
#   sudo ./build-vm.sh [ISO]     default: the image that ../build.sh made
#
# Both machines get the same disk: the system of the image, installed, without an account.
# The first start makes the owner's account and encrypts the disk, see ../setup/README.md.
# Writes valcon-VERSION-vmware.zip and valcon-VERSION-virtualbox.zip to output-desktop/.
#
# For a quick test, ISO may be a folder: the unpacked filesystem.squashfs of an image, with
# changes in it. MACHINES=vmware makes only that machine.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
top=$(dirname "$(dirname "$here")")
out=$top/output-desktop
version=$(cat "$top/VERSION")
iso=$(realpath "${1:-$out/valcon-desktop-$version-amd64.iso}")
work=$out/vm
root=$work/root
size=64G
machines=${MACHINES:-vmware virtualbox}

# Bind each ZIP to its source image before touching the working disk.
source_record() {
	if [ -d "$iso" ]; then
		echo "trial filesystem (no ISO checksum)"
		return
	fi
	[ -f "$iso" ] || { echo "No ISO: $iso" >&2; return 1; }
	name=$(basename "$iso")
	sum=$(sha256sum < "$iso") || return 1
	sum=${sum%% *}
	if [ -f "$iso.sha256" ]; then
		grep -qxF "$sum  $name" "$iso.sha256" ||
			{ echo "The ISO does not match $iso.sha256" >&2; return 1; }
	elif [ "$name" = "valcon-desktop-$version-amd64.iso" ]; then
		echo "Missing $iso.sha256" >&2
		return 1
	fi
	echo "iso $sum $name"
}

[ "$(id -u)" = 0 ] || { echo "build-vm.sh needs root, to mount the new disk" >&2; exit 1; }
for t in xorriso unsquashfs sfdisk mkfs.ext4 mkfs.btrfs qemu-img zip; do
	command -v $t >/dev/null || { echo "Install $t first" >&2; exit 1; }
done
source=$(source_record)

disk='' part='' boot=''
cleanup() {
	for m in $(awk -v r="$root" '$2 == r || index($2, r "/") == 1 {print $2}' /proc/mounts | sort -r); do
		umount "$m" || umount -l "$m"
	done
	rm -f /dev/valcon-root /dev/valcon-boot
	[ -z "$boot" ] || losetup -d "$boot"
	[ -z "$part" ] || losetup -d "$part"
	[ -z "$disk" ] || losetup -d "$disk"
	disk='' part='' boot=''
}
trap cleanup EXIT
trap 'exit 1' INT TERM

cleanup
rm -rf --one-file-system "$work"
mkdir -p "$root" "$work/vmware/Valcon" "$work/virtualbox/Valcon"

if [ -d "$iso" ]; then
	# A finished image build leaves its own package source in the folder it worked in.
	[ ! -e "$iso/packages" ] && [ ! -e "$iso/etc/debian_chroot" ] || {
		echo "$iso is left over from an image build. Use the image itself." >&2; exit 1; }
	files=$(du -sm --apparent-size "$iso" | cut -f1)
	layout=$(cat "$iso/etc/calamares/modules/mount.conf")
else
	xorriso -osirrox on -indev "$iso" -extract /live/filesystem.squashfs "$work/filesystem.squashfs" 2>/dev/null
	files=$(unsquashfs -lln "$work/filesystem.squashfs" | awk '/^-/ {n += $3} END {print int(n / 1048576)}')
	layout=$(unsquashfs -cat "$work/filesystem.squashfs" etc/calamares/modules/mount.conf)
fi
# The installer's own list of Btrfs subvolumes, as "FOLDER NAME", so that undo works here too.
layout=$(echo "$layout" | sed -n 's|.*mountPoint: \([^,]*\), subvolume: /\(@[a-z]*\) .*|\1 \2|p')
[ -n "$layout" ] || { echo "This image's installer has no Btrfs layout: $iso" >&2; exit 1; }
# In MiB: the start files, then the system. The first start encrypts all of the second
# partition and then lets it grow to the end of the disk, so it is only as large as the
# system needs: Btrfs packs the files to a bit over half. An empty space in front of its file
# system is for the header of the encryption.
boot_size=2048 header=16
root_size=$((files * 65 / 100 + 2048))
root_start=$((1 + boot_size))
truncate -s $size "$work/disk.raw"
sfdisk -q --label dos "$work/disk.raw" <<-EOF
	label-id: 0x$(cut -d- -f1 "$here/includes/etc/valcon-disk/partition")
	start=1MiB, size=${boot_size}MiB, type=83, bootable
	start=${root_start}MiB, size=$((header + root_size))MiB, type=83
EOF
disk=$(losetup --find --show "$work/disk.raw")
# The partitions get loop devices of their own, because loop devices don't show them everywhere.
loop() { losetup --find --show --offset $(($1 * 1048576)) --sizelimit $(($2 * 1048576)) "$work/disk.raw"; }
boot=$(loop 1 $boot_size)
part=$(loop $((root_start + header)) $root_size)
# Write the empty tables now. Linux would do it in the machine, which makes its disk file grow.
mkfs.ext4 -q -L valcon-boot -E lazy_itable_init=0,lazy_journal_init=0 "$boot"
mkfs.btrfs -q -L valcon "$part"
# GRUB leaves Linux out of its menu when the system is on something named /dev/loop*.
mknod /dev/valcon-root b $(stat -c '0x%t 0x%T' "$part")
mknod /dev/valcon-boot b $(stat -c '0x%t 0x%T' "$boot")
mount /dev/valcon-root "$root"
echo "$layout" | while read -r _folder name; do btrfs -q subvolume create "$root/$name"; done
umount "$root"
echo "$layout" | while read -r folder name; do
	mkdir -p "$root$folder"
	mount -o "noatime,compress=zstd:1,subvol=/$name" /dev/valcon-root "$root$folder"
done
mkdir "$root/boot"
mount /dev/valcon-boot "$root/boot"
if [ -d "$iso" ]; then
	cp -a "$iso/." "$root/"
else
	unsquashfs -quiet -no-progress -force -dest "$root" "$work/filesystem.squashfs"
	rm "$work/filesystem.squashfs"
fi
[ -x "$root/usr/share/valcon/finish-install" ] || { echo "This image has no installer: $iso" >&2; exit 1; }
[ -x "$root/usr/lib/valcon-setup/enable" ] || { echo "This image has no setup: $iso" >&2; exit 1; }
cp -r "$here/includes/." "$root/"
cp "$here/setup-disk.sh" "$root/tmp/"

mount -t proc proc "$root/proc"
mount -t sysfs sysfs "$root/sys"
mount --bind /dev "$root/dev"
mount -t devpts devpts "$root/dev/pts"
mount -t tmpfs tmpfs "$root/run"
# GRUB names the disk by its UUID only if this link exists. udev makes it, where there is one.
uuid=$(blkid -s UUID -o value "$part") boot_uuid=$(blkid -s UUID -o value "$boot")
mkdir -p /dev/disk/by-uuid
[ -e "/dev/disk/by-uuid/$uuid" ] || ln -s "$part" "/dev/disk/by-uuid/$uuid"
[ -e "/dev/disk/by-uuid/$boot_uuid" ] || ln -s "$boot" "/dev/disk/by-uuid/$boot_uuid"
{
	echo "$layout" | sed "s|\(.*\) \(.*\)|UUID=$uuid \1 btrfs defaults,noatime,compress=zstd:1,subvol=/\2 0 0|"
	echo "UUID=$boot_uuid /boot ext4 defaults,noatime 0 2"
} > "$root/etc/fstab"
chroot "$root" env -i /tmp/setup-disk.sh "$disk" > "$out/build-vm.log" 2>&1 &&
	grep -q "root=UUID=$uuid" "$root/boot/grub/grub.cfg" ||
	{ tail -n 20 "$out/build-vm.log" >&2; echo "Setting up the disk failed, see $out/build-vm.log" >&2; exit 1; }
rm -f "/dev/disk/by-uuid/$uuid" "/dev/disk/by-uuid/$boot_uuid" "$root/tmp/setup-disk.sh"
fstrim "$root"
fstrim "$root/boot"
cleanup

# Both programs open a folder with a settings file and a disk. VirtualBox doesn't get an .ova file:
# its import copies the whole disk, and its progress bar stands still for minutes at the end.
disk_vmware() {
	qemu-img convert -O vmdk -o subformat=monolithicSparse,adapter_type=lsilogic "$work/disk.raw" "$work/vmware/Valcon/Valcon.vmdk"
}
disk_virtualbox() {
	qemu-img convert -O vdi "$work/disk.raw" "$work/virtualbox/Valcon/Valcon.vdi"
}
pack_vmware() {
	sed "s/@VERSION@/$version/g" "$here/Valcon.vmx" > "$work/vmware/Valcon/Valcon.vmx"
	pack vmware
}
pack_virtualbox() {
	# VirtualBox opens the disk only if the settings name the UUID inside it. The first three
	# groups of digits are stored back to front.
	disk_uuid=$(od -An -tx1 -j 392 -N 16 "$work/virtualbox/Valcon/Valcon.vdi" | tr -d ' \n' |
		sed -E 's/(..)(..)(..)(..)(..)(..)(..)(..)(.*)/\4\3\2\1-\6\5-\8\7-\9/; s/.{12}$/-&/')
	sed -e "s/@VERSION@/$version/g" -e "s/@NOW@/$(date -u +%Y-%m-%dT%H:%M:%SZ)/g" -e "s/@DISK_UUID@/$disk_uuid/g" \
		-e "s/@MACHINE_UUID@/$(cat /proc/sys/kernel/random/uuid)/g" "$here/Valcon.vbox" > "$work/virtualbox/Valcon/Valcon.vbox"
	pack virtualbox
}

pack() {
	cd "$work/$1"
	name=valcon-$version-$1.zip
	chmod 644 Valcon/*  # Windows would keep them read-only
	zip -qr "$work/archives/$name" Valcon
	cd "$work/archives"
	sha256sum "$name" > "$name.sha256"
	printf '%s\n' "$source" > "$name.from"
	cat "$name.sha256" >> "$name.from"
}

# Do one step for all machines at the same time.
each() {
	pids=''
	for m in $machines; do "$1_$m" & pids="$pids $!"; done
	failed=0
	for p in $pids; do wait "$p" || failed=1; done
	return "$failed"
}

each disk
# If the source file was replaced while building, do not label the output with
# the earlier checksum. The unpacked-filesystem trial has no such guarantee.
[ "$(source_record)" = "$source" ] || { echo "The source image changed during the build" >&2; exit 1; }
rm "$work/disk.raw"   # it takes as much space as the finished files together
mkdir "$work/archives"
each pack
# A failed pack must leave both previous downloads and their records as they were.
for m in $machines; do
	name=valcon-$version-$m.zip
	for suffix in '' .sha256 .from; do
		mv "$work/archives/$name$suffix" "$out/$name$suffix"
	done
	ls -lh "$out/$name"
done
rm -rf "$work"
