# Updates between images

An image brings most of Valcon's own files without a Debian package. So an update for systems that are already
installed comes as packages, built from the same repository.

| Package | Brings |
| --- | --- |
| `valcon-system` | What changed in Valcon since the image that people installed |
| `valcon-archive-keyring` | The update server's address and public key. An update of it needs `valcon-system`, which is how systems that never had that package get it |
| `valcon-cli` | The `valcon` command |
| `valcon-tools` | The menu and helpers of the testing tools; the tools have packages of their own, under their own names |

The list of updates in Settings and `valcon update` show what a package is, not its name: "Katana" for
`katana`, "Valcon's apps and settings" for `valcon-system`. A new package of Valcon's own needs a line in
`package_titles.py` of Settings; the tools are in [`../desktop/tools/names.list`](../desktop/tools/names.list).

## Build an update

An update is the difference between two images: the one that people installed and one of today. The same commit gives the
same image ([`../desktop/README.md`](../desktop/README.md)), so whatever differs is a change of Valcon, no matter if it is a file
of an app, a drawn picture, a compiled program, a setting in `/etc` or a file of Debian's that a build hook changed.

**With each release**, write down what its image has, and commit that. Without it, no update can be made for that release.

    sudo ./save-image-list.sh ../output-desktop/valcon-desktop-0.2.0-amd64.iso

It writes `images/0.2.0.list`, and `images/0.2.0.from` with the checksum of the image, its commit and how it was built. It
stops if the image is damaged, lacks a part, looks for updates elsewhere or could not be built again. Take the image that is
published, not another build of it. With a folder as second argument, it does the same for a trial image and leaves
`images/` alone. Keep the image's `pictures.yml.xz` with the release as well.

**For an update**, build an image from today's commit with the same `SNAPSHOT` and `PICTURES` as the release, all its parts
and tools included. Its file `VERSION` stays as it was. Then, on Debian 13:

    mount -o ro,loop filesystem.squashfs /mnt
    ./image-update.py diff /mnt                      # what will be in it: + new or changed, - gone, ! anything else
    mkdir OUT                                        # and copy into it the packages of Valcon that are newer than in the
                                                     # release, from the .deb files in output-desktop/*/
    IMAGE=/mnt VERSION_SUFFIX=+1 ./build-packages.sh valcon-archive-keyring.pgp OUT
    ./image-update.py list /mnt > images/0.2.0+1.list

Count the suffix up with each update, and commit the last file once the update is published. Each update holds everything since
the release, so a computer can skip some. `images/` keeps the list of the release and of all updates since: what one of them
brought has to stay in the next ones, or `dpkg` would delete it.

`build-packages.sh` stops, and says why, if a package of Valcon is missing in `OUT` or at a change that it can't carry:

- an account or a group that no file in `/usr/lib/sysusers.d` makes
- a program of Debian's whose special rights changed (setuid, capabilities), or a changed `dpkg-statoverride`
- a file of Debian's that is no longer replaced by one of ours
- a file with more than 200 MB, such as the assistant's model: give it a package of its own

Such a change needs a step in `valcon-system.postinst`, with the line that the message asks for above it. A step runs again with
each later update, so it has to leave alone what it has done before. A newer version of a Debian package is not in the update:
it comes from Debian.

What happens on the computer:

| Files | |
| --- | --- |
| In `/usr`, with `valcon` in their path | They are in the package, and `dpkg` replaces or deletes them |
| All others | [`place-files`](place-files) puts them in place, but only where the contents are some that Valcon or Debian gave the file before. What the owner changed or deleted stays that way |

Then it renews the early start (`update-initramfs`) if something changed that is in it, such as the boot screen, and the boot menu
(`update-grub`) in the same way. Settings in the home folders of people stay as they are; `/etc/skel` only counts for new ones.

When the patches of KDE's programs change (`desktop/desktops/kde/app-start` and `apps`), count up the number after `~valcon` in
their `build.sh`, or no installed system gets the change. After going back, `valcon-undo` refuses exactly the versions that were
undone. Such a system gets the next `valcon-system` all the same.

Systems from before 0.2.0 look for updates in another folder of the server (`/apt` instead of `/apt/2`), because these updates do not
fit them. They were only for tests, and move to 0.2.0 with a new installation.

## Test it

    tests/test_updates_auto.sh                          # the source turns itself on only for a server with our key
    sudo tests/test_image_list.sh                       # only the image of a release gets into images/
    tests/test_image_update.py                          # an update brings what differs, and leaves the owner's changes alone
    ../desktop/tools/tests/test_packages.sh             # as root: older systems get the tools under their own names
    ../desktop/tests/update_test.py Valcon.vmdk OUT LIST     # a ready-made machine of the release, in QEMU
    ../desktop/tests/update_test.py Valcon.vmdk OUT LIST --before EARLIER    # the same, from the update before

`LIST` is the list of the update's image. The third one installs the update from a server on this computer, restarts, compares
each file with the new image, and goes back to before it. Without KVM it takes about an hour. Debian's servers stay out of it, so
put the Debian packages that `valcon-system` depends on into `OUT` first.

## Look for known holes

Before each release, compare the image with the lists of known holes from osv.dev:

    mount -o ro,loop filesystem.squashfs /mnt    # from the image's "live" folder
    ./known-holes.py /mnt HOLES                  # keeps the lists in HOLES; a new folder gets new ones

It names each Debian package and each library inside our own tools that has a hole with a repair. A new build brings
Debian's repairs by itself. For a tool, raise its version in `tools.list`, or the library in `go-updates.list` or
`zap-addons.list`, see [`../desktop/tools/README.md`](../desktop/tools/README.md). It compares versions only, so a hole
can be in a part that Valcon doesn't use. `CHECK_FLAWS=1`, described there, says more about Go programs.

## Check the release files together

After making the ISO, both VM archives and the saved image list, run:

    ./check-release.py ../output-desktop images

The checker compares their SHA-256 records, the build's commit and settings, and the pictures archive.
It needs the VM archives' `.zip.from` records. Once the image and VM test reports are available, also run:

    ./check-release.py ../output-desktop images --image-report /path/image-report.json --vmware-report /path/vmware/results.json --virtualbox-report /path/virtualbox/results.json

Omitted reports are marked NOT CHECKED. This checks that the supplied evidence matches the same files;
it does not replace the actual image, native VM, hardware, update and source checks or authorize signing and publication.

## Publish it

Only when CAZO says so. The steps to sign and upload are in the update server's own repository. Three updates of
0.1.0-alpha are out, under `/apt`. Nothing for 0.2.0 or later may go there: it goes to `/apt/2`. Two rules:

- Publish an update and a new image from the same commit. An image built from a newer commit has to come with a higher
  `VERSION`, or the update would put older files in the place of newer ones.
- Installed systems offer Valcon's updates in Settings, Security, Updates. By themselves they install
  only Debian's security updates.
