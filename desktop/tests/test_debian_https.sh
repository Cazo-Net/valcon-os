#!/bin/sh
# Test final image sources without a network or a real chroot.
set -eu
desktop=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/bin"
printf '%s\n' '#!/bin/sh' 'test "$*" = ". apt-cache gencaches"' > "$tmp/bin/chroot"
chmod +x "$tmp/bin/chroot"
export PATH="$tmp/bin:$PATH" SOURCE_DATE_EPOCH=1700000000
for snapshot in '' 20261224T000000Z; do
    root="$tmp/root-$snapshot"
    mkdir -p "$root/var/lib/valcon" "$root/var/lib/dpkg" "$root/var/lib/apt/lists" "$root/etc/apt/apt.conf.d"
    touch "$root/var/lib/valcon/updates-auto-enabled"
    mkdir -p "$root/usr/lib/valcon" "$root/etc/apt/sources.list.d"
    cp "$desktop/common/includes/usr/lib/valcon/https-debian" "$root/usr/lib/valcon/"
    cp "$desktop/common/includes/etc/apt/sources.list.d/valcon-firmware.sources" "$root/etc/apt/sources.list.d/"
    apt="$root/etc/apt"
    firmware="$apt/sources.list.d/valcon-firmware.sources"
    mirror=http://deb.debian.org
    if [ -n "$snapshot" ]; then
        mirror=http://snapshot.debian.org/archive
        touch "$apt/apt.conf.d/snapshot.conf" "$root/var/lib/apt/lists/snapshot.debian.org_archive_debian_${snapshot}_dists_trixie_InRelease"
        sed -i "s,^URIs: https://deb.debian.org/debian$,URIs: $mirror/debian/$snapshot," "$firmware"
    fi
    cat > "$apt/sources.list" <<END
deb $mirror/debian${snapshot:+/$snapshot} trixie main
deb [arch=amd64] $mirror/debian-security${snapshot:+/$snapshot}/ trixie-security main
END
    sh "$desktop/finish-apt.sh" "$root" "$snapshot"
    grep -qxF 'deb https://deb.debian.org/debian trixie main' "$apt/sources.list"
    grep -Exq 'deb \[arch=amd64\] https://deb\.debian\.org/debian-security/? trixie-security main' "$apt/sources.list"
    grep -qxF 'URIs: https://deb.debian.org/debian' "$firmware"
    grep -qxF 'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' "$firmware"
    [ -z "$snapshot" ] || test -f "$root/var/lib/apt/lists/deb.debian.org_debian_dists_trixie_InRelease"
done

# Simulate an upgrade with a mix of standard and custom sources.
cat > "$apt/sources.list" <<'END'
deb-src http://deb.debian.org/debian trixie main
# deb http://deb.debian.org/debian trixie main
deb http://deb.debian.org/debian-custom trixie main
deb http://mirror.example/debian trixie main
END
sed -i 's/https:/http:/' "$firmware"
sh "$root/usr/lib/valcon/https-debian" "$apt"
grep -qxF 'deb-src https://deb.debian.org/debian trixie main' "$apt/sources.list"
test "$(grep -c http: "$apt/sources.list")" = 3
grep -qxF 'URIs: https://deb.debian.org/debian' "$firmware"
cp -r "$apt" "$tmp/before"
sh "$root/usr/lib/valcon/https-debian" "$apt"
diff -ru "$tmp/before" "$apt"
