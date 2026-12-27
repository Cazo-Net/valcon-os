# Ready-made virtual machines

`build-vm.sh` turns a Valcon image into two downloads: a zip with a machine for VMware
Workstation, and a zip with one for VirtualBox 7.1.4 or newer. Both hold the same installed system, so
people keep their files and need no installer.

    sudo apt install xorriso squashfs-tools btrfs-progs qemu-utils zip
    sudo ./build-vm.sh                 # uses the image that ../build.sh made

It takes about 8 minutes and needs about 12 GB of free disk, or 24 GB when the image has the
security tools and the assistant. The image must contain the installer, because its last
step, `finish-install`, also finishes these machines. The disk is a file. No physical disk
is touched.

Keep the ISO's `.sha256` beside it. The standard release filename requires that file,
and every ISO with a checksum file is checked before building. Each finished ZIP has its own
`.sha256` and a `.from` record with the source ISO checksum and ZIP checksum. Keep those
records with the build; both should name the same ISO as the release's `built-from.txt`.
Building from an unpacked filesystem is for trials only and the record says so.
If either requested machine fails to convert or pack, the previous downloads are left in place.

## Opening a machine

Unzip the download first, to a drive with enough free space. Then:

- VMware: **File**, **Open**, and choose `Valcon.vmx` in the folder.
- VirtualBox: **Machine**, **Add** (or the **Open** or **Add** button), and choose `Valcon.vbox` in the folder.
  The machine runs from that folder, so keep it. Don't open the zip itself.

Have 20 GB free to begin and 40 GB to use it for longer. With the security tools and the assistant,
the zip is 6 GB, the unpacked folder 7 GB, and encrypting at the first start makes the folder grow to
about 10 GB. The zip can go once it is unpacked. The folder grows with use, up to 64 GB.

VirtualBox gets no `.ova` file, because its import copies the whole disk and then shows a
progress bar that stands still for minutes while the disk is written. When the drive is full, that is
where it fails (`VERR_DISK_FULL`). [Kali's machine for VirtualBox](https://www.kali.org/docs/virtualization/import-premade-virtualbox/)
is a folder too. Every copy of one download has the same machine and disk ID, so
VirtualBox takes only one of them into its list. For a second machine, clone the first one there.

## First start

The disk is the same for everyone, so it holds no account and no secret. At the first start,
[the setup](../setup/README.md) asks for the language, the keyboard, the time zone, a name and
a password. It makes the owner's account and gives Valcon the whole disk. If the owner turns
encryption on, which is off at first, it encrypts the disk with that password before. The machine
then asks for the password at every start. [Without encryption](../setup/README.md#encryption-of-a-ready-made-machine)
the disk opens by itself.

Encrypting writes the second partition once, which takes minutes and makes the disk's file
grow to that partition's size. That is why the partition starts small. `includes/` holds what
opens the disk until then. Every copy makes its own machine ID and random seed.

## The machines

| Setting | Value | Why |
| --- | --- | --- |
| Memory, processors | 4 GB, 4 | Fits a computer with 8 GB. The assistant's larger model needs 8 GB in the machine |
| 3D graphics | Off | The desktop then draws in a lighter way by itself, see below |
| Disk | Up to 64 GB | It grows with use |
| Start | BIOS, a 2 GiB `/boot` and a partition for everything else | Works in every version of both programs |
| File system | Btrfs with the installer's subvolumes, compressed | [Undo for updates](../undo/README.md) works, and the unpacked machine is about 30% smaller |
| Kernel | `tsc=nowatchdog` | Without it, 8 of 1,000 starts of Linux 7.3.4 stood still in their first second in slow test machines, and none with it. The live image and the installer do the same in a virtual machine. A real computer keeps the check, because it finds bad clocks |
| Network | NAT | The machine is not reachable from the network |
| USB | USB 3 | Webcams and fast USB disks fit through. With the older USB 1.1 a webcam shows no usable picture |

`Valcon.vmx` holds the settings for VMware and `Valcon.vbox` those for VirtualBox.
`open-vm-tools` in the image fits the screen to VMware's window. Debian 13 has no such
package for VirtualBox, so there the screen size is set in Settings, under Screen.

The VMware machine uses hardware version 18, so it opens in
[Workstation 16 or newer](https://knowledge.broadcom.com/external/article/315655/virtual-machine-hardware-versions.html).

3D graphics is off there, because typing and the mouse lag with it on some computers
([report with Workstation 17.6](https://community.broadcom.com/vmware-cloud-foundation/discussion/vmware-workstation-1764-input-lag-with-3d-acceleration-on-linux-guest-which-vmx-keys-actually-take-effect)).
`valcon-graphics.sh` notices at every login whether there is 3D graphics, and chooses how
the desktop draws. So the owner can try it: turn on **Accelerate 3D graphics** under
**Display** in the machine's settings. It brings transparency and animations.

In VirtualBox, 3D graphics stays off. With older versions Plasma's screen then stays black
([KDE bug 481937](https://bugs.kde.org/show_bug.cgi?id=481937));
[7.1.4](https://docs.oracle.com/en/virtualization/virtualbox/7.1/relnotes/ChangeLog.html) fixed
that. With 3D on, 7.2 has [open bugs](https://github.com/VirtualBox/virtualbox/issues/873) and
still draws with the processor.

## A webcam in the machine

The webcam belongs to Windows until it is handed over. Close the programs there that use it, then:

- VMware: **VM**, **Removable Devices**, the camera, **Connect**.
- VirtualBox: **Devices**, **USB**, the camera. For the microphone, turn on **Devices**, **Audio**,
  **Audio Input**. It is off at first, so that the machine can't listen without being asked to.

## An external SSD

`build-ssd.sh` makes a disk for an external SSD from the same image. It is not among the downloads of 0.2.0
([decisions](../../docs/decisions.md)). It starts
on a real computer with UEFI and leaves that computer's own system alone, so people can try Valcon
and its games on their own graphics card without touching Windows.

    sudo apt install xorriso squashfs-tools btrfs-progs fdisk dosfstools mtools xz-utils
    sudo ./build-ssd.sh

balenaEtcher or Rufus writes `valcon-<version>-ssd.img.xz` to the SSD and erases what was on it.
Then restart the computer, open its boot menu (F12 on Gigabyte boards) and choose the SSD. Secure
Boot can stay on. The first start is the same as in the virtual machines, so the owner can encrypt
the SSD. What is different:

- The disk has a partition for the boot loader, one for the start files and one for everything
  else, with the installer's Btrfs subvolumes. All firmware stays in, because the computer can
  have any hardware.
- The computer's own disks are read-only, and the file manager doesn't offer them. Other disks and
  sticks on USB work as usual. This prevents accidents. An administrator can still lift it.
- Nothing is added to the list of systems that the computer keeps. An update of the boot loader
  doesn't do that either.
- The computer's clock keeps showing local time, as Windows expects.
- While it is plugged in, the computer doesn't go to sleep by itself, because some computers cut
  the power of their USB ports in sleep.

One thing does stay on the computer: with Secure Boot on, NVIDIA's driver needs a key that the owner
approves at the next start, and the computer stores that key. `sudo mokutil --delete
/var/lib/dkms/mok.pub` takes it out again.

## Test

    ../tests/vm_test.py vmware --work /tmp/vmware
    ../tests/vm_test.py virtualbox --work /tmp/virtualbox
    ../tests/vm_test.py vmware --power-cut --work /tmp/power-cut    # off while it encrypts
    ../tests/vm_test.py vmware --no-encrypt --work /tmp/plain

Each test unpacks the finished download and starts its disk in QEMU, with the kinds of
disk and network devices that the machine uses. It goes through the setup, logs in,
checks the system, restarts and looks for a file it left. Results go to
`../tests/results/vm-<machine>/`.

    ../tests/ssd_test.py --work /tmp/ssd

This one starts the external SSD on USB, in a computer with Secure Boot and a stand-in for Windows
on its own disk. At the end that disk must be the same as before, byte for byte.

QEMU can't show that VMware and VirtualBox accept the settings, and it can't test their
graphics: Linux's `vmwgfx` driver refuses QEMU's copy of that card. If `VBoxManage` is
installed, the test opens the machine with it, but doesn't start it. Starting the machines in VMware and
VirtualBox themselves has to be done by hand before a release.
