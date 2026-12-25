#!/bin/bash
set -euo pipefail
test "$container" = bwrap
test "$HOME" = /root
test "$0" = /tmp/inside.sh
if [ "$2" = status ]; then
    gnome-shell --version
    gjs --version
    python3 -c 'import gi,cairo
gi.require_version("Gtk","4.0")
gi.require_version("Adw","1")
gi.require_version("Soup","3.0")
from gi.repository import Adw,Gtk,Soup
print(Gtk.get_major_version(),Gtk.get_minor_version(),Adw.get_major_version(),Adw.get_minor_version())'
    exit 0
fi
if [ "$2" = indexes ];then
    if [ "$1" = fedora45 ];then
        rpmkeys -Kv /var/cache/libdnf5/fedora-*/packages/gdm-*.rpm
        rpm2archive --help |head -24
    fi
elif [ "$1" = fedora45 ];then
    if [ "$2" = probe ];then
        rpm -q gdm libproxy dbus-common gtk4 glib2 systemd || true
        rpm -qpl /var/cache/libdnf5/fedora-*/packages/gdm-*.rpm | grep typelib || true
        rpm --help |grep -E 'sysusers|replace|nocaps'
        rpm -Va --nofiledigest --nosize --nomtime --nomode --nouser --nogroup --noscripts --nocaps | grep '^missing.*usr/lib64/.*\.\(typelib\|so\)'|head -20||true
        dnf --version |sed -n '1,4p'
        dnf install --help|grep -E 'downlo|cache|resolve'
        ls -l /usr/bin/{rpm*,dnf5}
        exit
    fi
    packages=(gnome-shell gjs python3 python3-gobject python3-cairo dbus-daemon
        dconf gtk4 libadwaita libsoup3 gdk-pixbuf2 librsvg2 glib2
        gstreamer1-plugins-base gstreamer1-plugins-good gstreamer1-plugins-bad-free
        gstreamer1 mesa-dri-drivers at-spi2-core google-noto-sans-cjk-fonts
        gvfs ptyxis glib-networking)
    if [ "$2" = fetch ];then
        dnf -y --repo=fedora --setopt=fedora.metalink= \
            --setopt=fedora.baseurl=https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Everything/x86_64/os/ \
            --setopt=fedora.countme=False --setopt=install_weak_deps=False --setopt=keepcache=True \
            --setopt=max_parallel_downloads=6 install --downloadonly "${packages[@]}"
    else
        # A one-ID user namespace cannot own service files or assign PTP
        # capabilities. Only authenticated runtime files are needed here.
        rpmkeys --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary
        fingerprint='4f50a6114cd5c6976a7f1179655a4b02f577861e'
        cd /var/cache/libdnf5/fedora-*/packages
        rpmkeys -Kv ./*.rpm >/tmp/rpm.auth
        count=$(grep -c "key fingerprint: $fingerprint: OK$" /tmp/rpm.auth)
        files=(./*.rpm)
        test "$count" -eq "${#files[@]}"
        test "$count" -eq "$(grep -c 'Payload SHA256 digest: OK' /tmp/rpm.auth)"
        echo "$count verified Fedora packages"
        for dir in /usr/bin /usr/lib64 /usr/lib /usr/libexec /usr/sbin /etc /var; do
            if [ -d "$dir" ]; then chmod u+w "$dir"; fi
        done
        for file in ./*.rpm;do
            rpm2archive -n - <"$file" |
                tar --no-same-owner --no-same-permissions --no-xattrs --skip-old-files \
                --exclude='./var/*' --exclude='./run/*' --exclude='./boot/*' -C / -xf -
        done
    fi
elif [ "$1" = arch ];then
    if [ "$2" = probe ];then
        pacman --version
        pacman -Q archlinux-keyring
        ls -ld /etc/pacman.d/gnupg || :
        exit
    fi
    if [ ! -e /etc/pacman.d/gnupg/trustdb.gpg ];then
        pacman-key --init
        pacman-key --populate archlinux
    fi
    packages=(gnome-shell gjs python python-gobject python-cairo dbus
        dconf gtk4 libadwaita libsoup3 gdk-pixbuf2 librsvg glib2
        gst-plugins-base gst-plugins-good gstreamer
        mesa at-spi2-core noto-fonts-cjk gvfs ptyxis glib-networking
        evolution-data-server gnome-clocks)
    # Arch lists Evolution as optional for GNOME Shell, but its calendar
    # helper needs libecal. Add it to an already prepared test root without
    # replacing the signed package list used to build the original root.
    plan=/root/plan
    if [ "${3:-}" = calendar ];then
        plan=/root/plan-calendar
        packages=(evolution-data-server)
    elif [ "${3:-}" = clocks ];then
        plan=/root/plan-clocks
        packages=(gnome-clocks)
    fi
    if [ "$2" = fetch ];then
        echo 'Server = https://geo.mirror.pkgbuild.com/$repo/os/$arch' > /etc/pacman.d/mirrorlist
        # A single-ID namespace cannot chown downloads to the alpm user.
        # Obtain checksummed archives separately. The unmodified pacman
        # signature policy is enforced by the offline transaction below.
        mkdir -p /var/lib/pacman/sync
        cd /var/lib/pacman/sync
        for name in core extra;do
            if [ ! -s "$name.db" ];then
                curl --proto '=https' --proto-redir '=https' --retry 2 --max-time 85 -fsSL \
                    "https://geo.mirror.pkgbuild.com/$name/os/x86_64/$name.db" -o "$name.db.part"
                mv -T "$name.db.part" "$name.db"
            fi
        done
        pacman -Sp --needed --noconfirm --print-format '%r|%f|%h|%g' "${packages[@]}" > "$plan"
        wc -l "$plan"
        cd /var/cache/pacman/pkg
        stage_archive() {
            set -euo pipefail
            IFS='|' read -r repo file hash signature <<< "$1"
            [[ "$repo" = core || "$repo" = extra ]]
            [[ "$file" =~ ^[A-Za-z0-9][A-Za-z0-9+._:@-]*\.pkg\.tar\.(zst|xz)$ ]]
            [[ "$hash" =~ ^[0-9a-f]{64}$ ]]
            test -n "$signature"
            if [ ! -s "$file" ] || ! echo "$hash  $file"|sha256sum -c --status -;then
                curl --proto '=https' --proto-redir '=https' --retry 2 --max-time 175 -fsSL \
                    "https://geo.mirror.pkgbuild.com/$repo/os/x86_64/$file" -o "$file.part"
                echo "$hash  $file.part"|sha256sum -c --status -
                mv -T "$file.part" "$file"
            fi
            printf '%s' "$signature"|base64 --decode > "$file.sig"
            echo "checked $file"
        }
        export -f stage_archive
        xargs -d '\n' -P 5 -n 1 /usr/bin/bash -ec 'stage_archive "$1"' worker < "$plan"
    else
        cd /var/cache/pacman/pkg
        sed -E '/^DownloadUser[ ]*=/d; s/^LocalFileSigLevel.*/LocalFileSigLevel = Required/' /etc/pacman.conf >/tmp/verified.conf
        files=()
        while IFS='|' read -r repo file hash signature; do
            test -s "$file.sig"
            echo "$hash  $file"|sha256sum -c --status -
            files+=("./$file")
        done <"$plan"
        if (( ${#files[@]} ));then
            pacman -U --config /tmp/verified.conf --needed --noconfirm "${files[@]}"
        fi
    fi
fi
if [ "$2" = unpack ] || [ "$2" = indexes ];then
    test -s /etc/machine-id || dbus-uuidgen > /etc/machine-id
    # A bootstrap image has no timezone. Give the private calendar
    # service an explicit local zone matching that guest's UTC clock.
    if [ "$1" = arch ] && [ ! -e /etc/localtime ] && [ ! -L /etc/localtime ];then
        test -s /usr/share/zoneinfo/Etc/UTC
        ln -s ../usr/share/zoneinfo/Etc/UTC /etc/localtime
    fi
    glib-compile-schemas /usr/share/glib-2.0/schemas
    for loader in /usr/{bin,lib,lib64}/*/gdk-pixbuf-query-loaders /usr/bin/gdk-pixbuf-query-loaders*; do
        if [ -x "$loader" ] && [ "$1" = fedora45 ]; then "$loader" --update-cache; fi
    done
    for mod in /usr/lib{,64}/gio/modules; do
        if [ -d "$mod" ];then
            if command -v gio-querymodules > /dev/null; then gio-querymodules "$mod"
            else gio-querymodules-64 "$mod";fi
        fi
    done
    update-mime-database /usr/share/mime
    fc-cache -s
    gnome-shell --version
fi
