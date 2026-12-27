#!/bin/bash
# Build the attack surface tools in tools.list as Debian packages.
#
#   build-packages.sh OUTPUT_DIR [TOOL...]
#
# Run it as root on a clean Debian 13 system: a container, or the chroot that
# ../build.sh makes. It installs compilers there, so don't run it on your own machine.
#
# OUTPUT_DIR gets one package for each tool, under the tool's own name, a valcon-tools package that
# depends on all of them, and in sources/ the source code of the programs compiled here.
# packaging.list has the names and the numbers after the versions. An empty package with the old name
# valcon-TOOL comes with each, for the systems that have the tool under that name.
# Some of their libraries have licences that require it from whoever gives out an image.
# With TOOL arguments, only those packages are built.
#
# SNAPSHOT, such as 20261224T000000Z, takes Debian's compilers and libraries as they were at that time. Start
# from a container that is not newer. The same commit then gives the same packages, see ../README.md.
# OUTPUT_DIR/snapshot names it. With another SNAPSHOT than the packages already there, build all tools.
#
# VERSION_SUFFIX is added to the version of valcon-tools, as in ../../packaging/build-packages.sh.
#
# CHECK_FLAWS=1 also looks for published security flaws in the Go programs and writes a
# report for each one to OUTPUT_DIR/flaws/. FLAWS_DB replaces the address of Go's database.
#
# Downloads and compiler output are kept in $CACHE (default /var/cache/valcon-tools).
#
# Every download is checked against the pin in tools.list. Go also checks each module
# and its dependencies against the public checksum database.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 1 ] || { sed -n '2,25s/^# \?//p' "$0"; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
shift
only=" $* "
cache=${CACHE:-/var/cache/valcon-tools}
# Always the same folder: its name ends up in compiled programs, and every build should give the same ones.
work=/tmp/valcon-tools-build
mkdir "$work" || { echo "Another build uses $work, or one was stopped there" >&2; exit 1; }
trap 'chmod -R u+w "$work"; rm -rf "$work"' EXIT

. /etc/os-release
[ "$(id -u)" = 0 ] && [ "${VERSION_CODENAME:-}" = trixie ] ||
	{ echo "Run this as root on Debian 13 (trixie)" >&2; exit 1; }

export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8
export SOURCE_DATE_EPOCH=1798000000            # fixed file times, for repeatable packages
export GOTOOLCHAIN=go1.27.5 GOFLAGS="-trimpath -buildvcs=false" CGO_ENABLED=1
export GOPATH=$cache/go GOCACHE=$cache/go-build
mkdir -p "$cache"

# Compiler for BloodHound's web interface; Debian 13's own is too old for it.
node_url=https://nodejs.org/dist/v22.24.0/node-v22.24.0-linux-x64.tar.xz
node_pin=d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2
# The makers of ChromeDriver publish the licences of its parts only beside it. ZAP contains the program alone.
# This has to be the version in ZAP's add-on "webdriverlinux".
chromedriver_url=https://storage.googleapis.com/chrome-for-testing-public/159.0.8154.112/linux64/chromedriver-linux64.zip
chromedriver_pin=98c73c3882ea75f7783d6e746ce5e9d03e81132a28c40394e68a52859acd9fa2
govulncheck=golang.org/x/vuln/cmd/govulncheck@v1.11.0

wanted() { [ "$only" = "  " ] || [[ $only == *" $1 "* ]]; }
say() { echo "=== $*"; }
die() { echo "build-packages.sh: $*" >&2; exit 1; }

# OUTPUT_DIR/snapshot says which time of Debian every package in OUTPUT_DIR is from. ../build.sh only takes
# them into an image of the same time.
if [ "$(cat "$out/snapshot" 2>/dev/null || true)" != "${SNAPSHOT:-}" ] && compgen -G "$out/*.deb" >/dev/null; then
	[ "$only" = "  " ] ||
		die "the packages in $out are from SNAPSHOT=$(cat "$out/snapshot" 2>/dev/null || echo unknown), not ${SNAPSHOT:-(none)}: build all of them again"
	rm -f "$out"/*.deb
fi
echo "${SNAPSHOT:-}" > "$out/snapshot"

# tool NAME: read its line of tools.list into $source $version $pin $licence $origin $purpose
tool() {
	local line
	line=$(awk -F'|' -v n="$1" '!/^#/ && $2 == n' "$here/tools.list")
	[ -n "$line" ] || die "$1 is not in tools.list"
	IFS='|' read -r _ _ source version pin licence origin purpose <<<"$line"
}

# package and build_meta, which write the packages
. "$here/package.sh"

# licences FROM TO: copy every licence and notice file in FROM to TO, keeping the paths
licences() {
	(cd "$1" && find . -type f -size -300k \( -iname 'licen[sc]e*' -o -iname 'copying*' \
		-o -iname 'notice*' -o -iname 'copyright*' \) ! -name '*.go' -print0 |
		cpio --quiet -0pdm "$2")
}

# checkout NAME PATH...: fetch the pinned commit of a git tool into $cache/NAME-VERSION
checkout() {
	local name=$1 dir
	shift
	tool "$name"
	dir=$cache/$name-$version
	if [ ! -f "$dir/.complete" ] || [ "$(cat "$dir/.complete")" != "$*" ]; then
		rm -rf "$dir"
		git clone -q --depth 1 --filter=blob:none --no-checkout --branch "$version" \
			-c advice.detachedHead=false "$origin" "$dir"
		[ "$(git -C "$dir" rev-parse HEAD)" = "$pin" ] || die "$name $version is not commit $pin"
		[ $# = 0 ] || git -C "$dir" sparse-checkout set --no-cone "$@"
		git -C "$dir" checkout -q "$pin"
		echo "$*" > "$dir/.complete"
	fi
	src=$dir
}

# download URL SHA256: fetch a file into $cache, check it and set $archive to its path
download() {
	archive=$cache/$(basename "$1")
	[ -f "$archive" ] || { curl -fsSL -o "$archive.part" "$1" && mv "$archive.part" "$archive"; }
	echo "$2  $archive" | sha256sum -c --quiet || { rm -f "$archive"; die "$1 does not match its pin"; }
}

# go_licences BINARY DIR TO: copy the licences of every module compiled into BINARY to TO
go_licences() {
	local m v d
	go version -m "$1" | awk '$1 == "dep" || $1 == "=>" {print $2, $3}' |
	while read -r m v; do
		d=$(cd "$2" && go mod download -json "$m@$v" 2>/dev/null | jq -r '.Dir // empty')
		[ -n "$d" ] || continue
		mkdir -p "$3/$m"
		licences "$d" "$3/$m"
	done
	cp "$(go env GOROOT)/LICENSE" "$3/LICENSE.go"
	find "$3" -type d -empty -delete
}

# fix_flaws PACKAGE: raise the libraries of this folder's Go program to go-updates.list
fix_flaws() {
	local module version have raise=()
	go list -mod=mod -m all > "$work/modules"
	while read -r module version; do
		have=$(awk -v m="$module" '$1 == m {print $2}' "$work/modules")
		[ -n "$have" ] || continue
		[ "$(printf '%s\n' "$have" "$version" | sort -V | tail -1)" = "$have" ] || raise+=("$module@$version")
	done < <(sed 's/#.*//; /^$/d' "$here/go-updates.list")
	# Newer versions of x/crypto leave this out. A GitHub library in some tools imports it.
	! go list -mod=mod -deps "$1" | grep -x golang.org/x/crypto/openpgp >/dev/null ||
		raise+=("golang.org/x/crypto/openpgp@v0.1.0-deprecated")
	[ ${#raise[@]} != 0 ] || return 0
	say "raising ${raise[*]}"
	go get "${raise[@]}"
	go list -mod=mod -deps "$1" > /dev/null    # adds the missing checksums to go.sum
}

# check_flaws NAME PACKAGE: report the published flaws in a Go program
check_flaws() {
	[ "${CHECK_FLAWS:-0}" = 1 ] || return 0
	mkdir -p "$out/flaws"
	# The check needs the symbols, which the packaged program does not have.
	go build -mod=readonly -o "$work/check" "$2"
	GOBIN=$work go install "$govulncheck"
	"$work/govulncheck" ${FLAWS_DB:+-db "$FLAWS_DB"} -mode=binary "$work/check" > "$out/flaws/$1.txt" ||
		[ $? = 3 ]    # it found some
	say "$1: $(grep -c '^Vulnerability #' "$out/flaws/$1.txt" || true) known flaws"
}

# save_source NAME VERSION DIR: keep the source in DIR, with all its Go libraries
save_source() {
	mkdir -p "$out/sources"
	rm -f "$out/sources/$1-"[0-9]*.tar.xz
	# A raised library can leave checksums of the tests' own libraries missing.
	(cd "$3" && { go mod vendor || { go list -mod=mod -deps -test ./... >/dev/null && go mod vendor; }; })
	# The makers of dnsx and jsluice left a compiled program among their source.
	rm -f "$3/dnsx" "$3/vendor/github.com/projectdiscovery/jsluice/secrets"
	tar -C "$(dirname "$3")" --sort=name --owner=0 --group=0 --mtime="@$SOURCE_DATE_EPOCH" \
		--exclude=.git --exclude=node_modules --exclude=.yarn/install-state.gz --exclude=.complete \
		-cf - "$(basename "$3")" | xz -T0 > "$out/sources/$1-$2.tar.xz"
}

# save_git_source FILE ADDRESS COMMIT: keep the source of a program that we include as its
# maker's binary
save_git_source() {
	git init -q "$work/git-$1"
	git -C "$work/git-$1" fetch -q --depth 1 "$2" "$3"
	mkdir -p "$out/sources"
	git -C "$work/git-$1" archive --prefix="$1/" "$3" | xz -T0 > "$out/sources/$1.tar.xz"
}

# own_dns SCRIPT NAME ROOT: make SCRIPT the command NAME, and keep the program in /usr/lib/valcon
own_dns() {
	mkdir -p "$3/usr/lib/valcon"
	mv "$3/usr/bin/$2" "$3/usr/lib/valcon/$2"
	sed -e "s/@COMMAND@/$2/" -e "/^@OWN_DNS@\$/{r $here/own-dns.sh" -e 'd}' "$here/$1" > "$3/usr/bin/$2"
	chmod 755 "$3/usr/bin/$2"
}

build_go() {
	local name=$1 module sub dir root docs deps=libc6 flags=
	tool "$name"
	packaging "$name"
	# "origin" is the module path plus the directory of the command inside it.
	module=${origin%%/cmd/*}
	sub=.${origin#"$module"}
	dir=$work/src-$name root=$work/root-$name
	docs=$root/usr/share/doc/$pkg
	homepage=https://$(cut -d/ -f1-3 <<<"$module")

	# Otherwise it doesn't know its version.
	[ "$name" != gitleaks ] || flags="-X $module/version.Version=${version#v}"

	go mod download -json "$module@$version" > "$work/$name.json"
	[ "$(jq -r .Sum "$work/$name.json")" = "$pin" ] || die "$name $version does not match its pin"
	cp -r "$(jq -r .Dir "$work/$name.json")" "$dir"
	chmod -R u+w "$dir"
	mkdir -p "$root/usr/bin" "$docs/licences"
	(
		cd "$dir"
		fix "$name"
		fix_flaws "$sub"
		go build -mod=readonly -ldflags="-s -w $flags" -o "$root/usr/bin/$name" "$sub"
		check_flaws "$name" "$sub"
	)

	# Licences of the tool and of every module compiled into it.
	licences "$dir" "$docs/licences"
	go_licences "$root/usr/bin/$name" "$dir" "$docs/licences"

	version=${version#v}
	case $name in
		naabu) deps="$deps, libpcap0.8t64" ;;
		gitleaks) deps="$deps, git" ;;
		gowitness)
			version=3.2.2    # the release that the pinned commit is tagged with
			deps="$deps, chromium" ;;
		nuclei)
			# Use the packaged templates unless the user chose a folder, and don't
			# contact the update server at every start.
			deps="$deps, nuclei-templates"
			own_dns nuclei.sh nuclei "$root" ;;
	esac
	case $name in naabu|dnsx|httpx|katana) own_dns own-dns-tool.sh "$name" "$root" ;; esac
	package "$name" "$version" "$deps" "$root"
	save_source "$name" "$version" "$dir"
	chmod -R u+w "$dir"
	rm -rf "$dir" "$root"
}

# fix NAME: repairs in the source in this folder. A new version may bring its own; then this
# stops the build, and the repair can go.
fix() {
	local file
	case $1 in
	nuclei)
		# For targets without http://, it first looks for a website with a client that ignores -r
		# and asks public DNS servers. Its own setting for them would lose short names, which
		# need the "search" line of resolv.conf.
		file=internal/runner/inputs.go
		sed -i -e 's|^\thttpxOptions := httpx\.DefaultOptions$|\tif len(r.options.InternalResolversList) > 0 {\n\t\tfastdialer.DefaultOptions.BaseResolvers = r.options.InternalResolversList\n\t}\n&|' \
			-e 's|^\t"github.com/projectdiscovery/hmap/store/hybrid"$|\t"github.com/projectdiscovery/fastdialer/fastdialer"\n&|' $file
		grep -q 'fastdialer.DefaultOptions.BaseResolvers = ' $file || die "$1: the DNS repair does not fit"
		# Only root needs the browser without its sandbox.
		file=pkg/protocols/headless/engine/engine.go
		sed -i '/^func MustDisableSandbox() bool {$/,/^}$/s/return osutils\.IsLinux()$/return osutils.IsLinux() \&\& os.Geteuid() == 0/' $file
		grep -q 'os.Geteuid() == 0' $file || die "$1: the browser repair does not fit" ;;
	gowitness)
		# The same, in both of its ways to start the browser.
		sed -i 's/chromedp\.Flag("no-sandbox", true)/chromedp.Flag("no-sandbox", os.Geteuid() == 0)/' pkg/runner/drivers/chromedp.go
		sed -i 's/Set("no-sandbox")\./NoSandbox(os.Geteuid() == 0)./' pkg/runner/drivers/go-rod.go
		[ "$(cat pkg/runner/drivers/*.go | grep -c 'andbox.*os.Geteuid() == 0')" = 2 ] || die "$1: the browser repair does not fit" ;;
	esac
}

build_nuclei_templates() {
	local root=$work/root-templates
	checkout nuclei-templates
	homepage=$origin
	mkdir -p "$root/usr/share/nuclei-templates"
	tar -C "$src" --exclude=./.git --exclude=./.github --exclude=./.complete -c . |
		tar -x -C "$root/usr/share/nuclei-templates"
	package nuclei-templates "${version#v}" "" "$root"
	rm -rf "$root"
}

build_seclists() {
	local root=$work/root-seclists
	checkout seclists /LICENSE /Discovery/DNS/ /Discovery/Web-Content/ \
		"/Passwords/Common-Credentials/xato-net-10-million-passwords-100000*.txt"
	homepage=$origin
	mkdir -p "$root/usr/share/seclists"
	cp -r "$src/LICENSE" "$src/Discovery" "$src/Passwords" "$root/usr/share/seclists/"
	# The largest lists would add hundreds of megabytes and take days to run.
	find "$root" -type f -size +10M -printf 'left out: %P (%s bytes)\n' -delete
	package seclists "$version" "" "$root"
	rm -rf "$root"
}

build_sqlmap() {
	local root=$work/root-sqlmap dir=/usr/share/sqlmap
	checkout sqlmap
	homepage=https://sqlmap.org
	mkdir -p "$root$dir" "$root/usr/bin" "$root/usr/share/doc/sqlmap" "$root/DEBIAN"
	cp -r "$src"/{data,extra,lib,plugins,tamper,thirdparty,sqlmap.py,sqlmapapi.py,sqlmapapi.yaml,sqlmap.conf} "$root$dir/"
	cp "$src/LICENSE" "$src/doc/AUTHORS" "$src/doc/THIRD-PARTY.md" "$root/usr/share/doc/sqlmap/"
	# Debian has no command "python".
	grep -rlZ '^#!/usr/bin/env python$' "$root$dir" | xargs -0 sed -i '1s,.*,#!/usr/bin/python3,'
	ln -s "$dir/sqlmap.py" "$root/usr/bin/sqlmap"
	# Compiled once, or it would start slowly each time.
	printf '#!/bin/sh\nset -e\npy3compile -p sqlmap %s\n' "$dir" > "$root/DEBIAN/postinst"
	printf '#!/bin/sh\nset -e\npy3clean -p sqlmap %s\n' "$dir" > "$root/DEBIAN/prerm"
	chmod 755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
	package sqlmap "$version" "python3, python3-magic" "$root"
	# The source of the compiled database functions that it includes.
	save_git_source sqlmap-udfhack https://github.com/sqlmapproject/udfhack \
		90b4f771681cc1fbc6cc8bc4189327ba9e5324c9
	rm -rf "$root"
}

build_zaproxy() {
	local root=$work/root-zaproxy docs=$work/root-zaproxy/usr/share/doc/zaproxy sum url
	tool zaproxy
	homepage=https://www.zaproxy.org
	download "$origin" "$pin"
	mkdir -p "$root/opt/zaproxy" "$root/usr/bin"
	tar -xzf "$archive" -C "$root/opt/zaproxy" --strip-components=1
	while read -r sum url; do
		download "$url" "$sum"
		rm "$root/opt/zaproxy/plugin/$(basename "$url" | sed -E 's/-(release|beta|alpha)-.*//')"-*.zap
		cp "$archive" "$root/opt/zaproxy/plugin/"
	done < <(sed 's/#.*//; /^$/d' "$here/zap-addons.list")
	download "$chromedriver_url" "$chromedriver_pin"
	cmp <(unzip -p "$archive" chromedriver-linux64/chromedriver) \
		<(unzip -p "$root"/opt/zaproxy/plugin/webdriverlinux-*.zap webdriver/linux/64/chromedriver) ||
		die "zaproxy: chromedriver_url is not the ChromeDriver in ZAP"
	mkdir -p "$docs/chromedriver"
	unzip -qj "$archive" '*/LICENSE.chromedriver' '*/THIRD_PARTY_NOTICES.chromedriver' -d "$docs/chromedriver"
	cat > "$docs/README" <<-'END'
		ZAP is under the Apache License 2.0. Its licence and those of its libraries are in
		/opt/zaproxy/license and inside its add-ons in /opt/zaproxy/plugin.
		ChromeDriver, in the add-on webdriverlinux: see the folder chromedriver.
		geckodriver, in the same add-on: Mozilla Public License 2.0, https://mozilla.org/MPL/2.0/.
		The source code of the parts whose licence requires it comes with the source code of
		each release of Valcon OS.
	END
	# -notel: don't send usage data to the makers of ZAP.
	printf '#!/bin/sh\nexec /opt/zaproxy/zap.sh -notel "$@"\n' > "$root/usr/bin/zaproxy"
	chmod 755 "$root/usr/bin/zaproxy"
	package zaproxy "$version" default-jre "$root"
	rm -rf "$root"
}

# without_sniffer APP: take the network sniffer for Windows out of Metasploit in the folder APP. It contains
# microOLAP's Packet Sniffer SDK, which is not free, and whose licence its maker gave to one person.
# Metasploit compares its files with a list at each start and warns when one is missing, so they leave the list too.
without_sniffer() {
	local payloads
	payloads=$(echo "$1"/vendor/bundle/ruby/*/gems/metasploit-payloads-*)
	rm "$payloads"/data/meterpreter/ext_server_sniffer.x{64,86}.dll
	sed -i '/ext_server_sniffer\.x\(64\|86\)\.dll:/d' "$payloads/manifest"
	openssl dgst -sha3-256 -r "$payloads/manifest" | cut -d' ' -f1 | tr -d '\n' > "$payloads/manifest.uuid"
}

# Left out: "byakugan", a helper for a debugger on Windows. It contains Microsoft's Detours 2.1, which came without
# a licence to pass it on.
build_msfconsole() {
	local root=$work/root-msfconsole app sums command
	checkout msfconsole
	homepage=https://www.metasploit.com
	app=$root/opt/metasploit-framework
	mkdir -p "$app" "$root/usr/bin"
	tar -C "$src" --exclude=./.git --exclude=./.github --exclude=./.complete \
		--exclude=./spec --exclude=./test --exclude=./docs --exclude=./documentation \
		--exclude=./external/source/byakugan -c . | tar -x -C "$app"
	(
		cd "$app"
		git apply "$here/metasploit-gems.patch"
		export BUNDLE_APP_CONFIG=$app/.bundle BUNDLE_USER_HOME=$cache/bundle
		bundle config set --local without 'development test coverage'
		bundle config set --local deployment true
		bundle config set --local path vendor/bundle
		bundle config set --local clean true
		bundle package --no-install --quiet
		sums=$(cd vendor/cache && sha256sum -- *.gem | sha256sum | cut -d' ' -f1)
		[ "$sums" = "$(cat "$here/metasploit-gems.sha256")" ] ||
			die "the Ruby libraries of Metasploit do not match metasploit-gems.sha256 (got $sums)"
		bundle install --local --quiet --jobs "$(nproc)"
	)
	# Rails takes the folder with this file as Metasploit's own. Without it, that is the folder
	# where the user starts it: Metasploit then runs Ruby code from a "lib" folder there, such
	# as one in a downloaded archive, and crashes in "/".
	touch "$app/config.ru"
	without_sniffer "$app"
	# Leave out compiler output and downloaded archives, which are not used at run time.
	rm -rf "$app/vendor/cache" "$app"/vendor/bundle/ruby/*/cache
	find "$app/vendor/bundle" \( -name '*.o' -o -name gem_make.out -o -name mkmf.log \) -delete
	for command in msfconsole msfvenom msfdb msfrpcd; do
		sed "s/@COMMAND@/$command/" "$here/metasploit.sh" > "$root/usr/bin/$command"
		chmod 755 "$root/usr/bin/$command"
	done
	package msfconsole "$version" "ruby, ruby-bundler, libpcap0.8t64, libpq5, libsqlite3-0, libyaml-0-2, zlib1g" "$root"
	# The package has the source of its other GPL and LGPL programs in external/source.
	save_git_source metasploit-framework-sharphound-1.1.0 https://github.com/SpecterOps/SharpHound \
		22e5985802c510ad9dc0864d2dd8b476d14248d1
	save_git_source metasploit-framework-sharphoundcommon-2.1.0 https://github.com/SpecterOps/SharpHoundCommon \
		a13a94c4c2c2d6df3fbf55b6dd456dd50851bc08
	save_git_source metasploit-framework-udfhack https://github.com/sqlmapproject/udfhack \
		90b4f771681cc1fbc6cc8bc4189327ba9e5324c9
	rm -rf "$root"
}

build_bloodhound() {
	local root=$work/root-bloodhound dir=$work/src-bloodhound pkg v lib
	tool sharphound
	download "$origin" "$pin"
	lib=$root/usr/lib/bloodhound
	mkdir -p "$lib/collectors/sharphound" "$root/usr/bin" "$root/usr/lib/systemd/system" "$root/usr/lib/sysusers.d"
	cp "$archive" "$lib/collectors/sharphound/sharphound-v$version.zip"
	(cd "$lib/collectors/sharphound" && sha256sum "sharphound-v$version.zip" > "sharphound-v$version.zip.sha256")
	download "$node_url" "$node_pin"
	mkdir -p "$work/node"
	tar -xJf "$archive" -C "$work/node" --strip-components=1

	# The repository includes its JavaScript libraries, so the pinned commit covers them.
	checkout bloodhound
	homepage=https://bloodhound.specterops.io
	cp -r "$src" "$dir"
	(
		cd "$dir"
		export PATH=$work/node/bin:$PATH YARN_ENABLE_NETWORK=0 YARN_ENABLE_TELEMETRY=0 HOME=$work
		yarn="node $(echo .yarn/releases/yarn-*.cjs)"
		$yarn install --immutable
		$yarn build
		mkdir -p cmd/api/src/api/static/assets
		cp -r cmd/ui/dist/. cmd/api/src/api/static/assets/
		pkg=github.com/specterops/bloodhound/cmd/api/src
		IFS=. read -r -a v <<<"${version#v}"
		fix_flaws ./cmd/api/src/cmd/bhapi
		CGO_ENABLED=0 go build -mod=readonly -o "$lib/bhapi" -ldflags "-s -w \
			-X $pkg/version.majorVersion=${v[0]} -X $pkg/version.minorVersion=${v[1]} \
			-X $pkg/version.patchVersion=${v[2]}" "./cmd/api/src/cmd/bhapi"
		check_flaws bloodhound ./cmd/api/src/cmd/bhapi
		mkdir -p "$root/usr/share/doc/bloodhound/licences"
		cp LICENSE "$root/usr/share/doc/bloodhound/licences/"
		node "$here/bloodhound/licences.js" "$root/usr/share/doc/bloodhound/licences/web-page"
		echo "SharpHound and SharpHoundCommon are under the GNU GPL 3, in /usr/share/common-licenses/GPL-3. Their source code comes with the source code of each release of Valcon OS." \
			> "$root/usr/share/doc/bloodhound/licences/SharpHound.txt"
		go_licences "$lib/bhapi" "$dir" "$root/usr/share/doc/bloodhound/licences"
	)
	install -m 755 "$here/bloodhound/bloodhound.sh" "$root/usr/bin/bloodhound"
	install -m 755 "$here/bloodhound/setup.sh" "$lib/setup"
	install -m 644 "$here/bloodhound/config.json" "$lib/config.json"
	install -m 644 "$here/bloodhound/bloodhound.service" "$root/usr/lib/systemd/system/"
	echo 'u bloodhound - "BloodHound" /var/lib/bloodhound' > "$root/usr/lib/sysusers.d/bloodhound.conf"
	mkdir -p "$root/DEBIAN"
	printf '#!/bin/sh\nset -e\nsystemd-sysusers bloodhound.conf\n' > "$root/DEBIAN/postinst"
	chmod 755 "$root/DEBIAN/postinst"
	package bloodhound "${version#v}" "postgresql, openssl, systemd, curl, xdg-utils" "$root"
	save_source bloodhound "${version#v}" "$dir"
	save_git_source bloodhound-sharphound-2.18.0 https://github.com/SpecterOps/SharpHound \
		d82326c2a0ac068a87718c7ad7f214a4f0969c53
	save_git_source bloodhound-sharphoundcommon-4.9.2 https://github.com/SpecterOps/SharpHoundCommon \
		96f54e8d39f1c69c0f56011f169811089a04d7fc
	rm -rf "$root" "$dir"
}

say "installing compilers"
if [ -n "${SNAPSHOT:-}" ]; then
	rm -f /etc/apt/sources.list.d/*
	for source in "debian/$SNAPSHOT trixie" "debian/$SNAPSHOT trixie-updates" "debian-security/$SNAPSHOT trixie-security"; do
		echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/$source main"
	done > /etc/apt/sources.list
fi
apt-get update -qq
apt-get install -y -qq --no-install-recommends golang-go gcc g++ make git ca-certificates curl jq \
	cpio xz-utils unzip openssl libpcap-dev ruby ruby-dev ruby-bundler libpq-dev libsqlite3-dev libyaml-dev \
	zlib1g-dev libssl-dev libffi-dev pkgconf >/dev/null
check_debian

# The large downloads don't need the compiler, so they run beside the Go builds.
jobs=()
for name in zaproxy seclists sqlmap nuclei_templates msfconsole bloodhound; do
	wanted "${name/_/-}" || continue
	"build_$name" > "$work/$name.log" 2>&1 &
	jobs+=("$!:$name")
done
while IFS='|' read -r stage name source _; do
	[ "$source" = go ] && wanted "$name" || continue
	say "compiling $name"
	build_go "$name" </dev/null
done < <(grep -v '^#' "$here/tools.list")
failed=
for job in "${jobs[@]}"; do
	wait "${job%%:*}" || failed="$failed ${job#*:}"
	cat "$work/${job#*:}.log"
done
[ -z "$failed" ] || die "failed:$failed"
wanted tools && build_meta
ls -lh "$out"
