SUMMARY = "Vavoo Stream Live"
MAINTAINER = "Lululla"
SECTION = "base"
PRIORITY = "optional"

# GNU GPL version 2 or later (LICENSE holds the version 2 text).
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://LICENSE;md5=570a9b3749dd0463a1778803b12a6dce"

RDEPENDS:${PN} = "ffmpeg gstplayer exteplayer3 enigma2-plugin-systemplugins-serviceapp python3-requests python3-six"

inherit allarch gitpkgv python3-compileall

# Keep in sync with __version__ in usr/lib/.../vavoo/__init__.py,
# CONTROL/control's Version:, and installer.sh's version=.
PV = "1.94+git${SRCPV}"
PKGV = "1.94+git${GITPKGV}"
VER = "1.94"
PR = "r0"

SRC_URI = "git://github.com/OwnerPlugins/vavoo.git;protocol=https;branch=main"

S = "${WORKDIR}/git"

PLUGIN_DIR = "${libdir}/enigma2/python/Plugins/Extensions/vavoo"

do_configure[noexec] = "1"
do_compile[noexec] = "1"

do_install() {
    install -d ${D}${PLUGIN_DIR}
    cp -a --no-preserve=ownership \
        ${S}/usr/lib/enigma2/python/Plugins/Extensions/vavoo/. \
        ${D}${PLUGIN_DIR}/

    find ${D}${PLUGIN_DIR} -name '*.sh' -exec chmod 0755 {} +
}

FILES:${PN} = "${PLUGIN_DIR}"
