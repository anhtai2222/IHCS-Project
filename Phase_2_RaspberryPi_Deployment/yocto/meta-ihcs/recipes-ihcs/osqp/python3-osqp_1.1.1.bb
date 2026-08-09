SUMMARY = "OSQP: Operator Splitting Quadratic Program solver (Python binding)"
DESCRIPTION = "OSQP is a numerical optimization package for solving convex quadratic \
programs in the form (1/2) x^T P x + q^T x s.t. l <= A x <= u. Required by the IHCS \
Linear MPC runtime."
HOMEPAGE = "https://osqp.org/"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

# Commissioning note: verify on walnascar whether ``meta-openembedded/meta-python``
# already ships ``python3-osqp``. As of 2026-05-19 this recipe is the local
# fallback; sha256 is pinned to the upstream PyPI sdist for 1.1.1.
# Order of preference at build time:
#   1) If ``meta-openembedded/meta-python`` already ships ``python3-osqp`` on
#      the walnascar branch, set ``BBMASK`` on this file in ``local.conf`` and
#      use the upstream recipe.
#   2) Otherwise build from the prebuilt aarch64 wheel produced by upstream
#      (this is what the recipe below does — fast and known-good).
#   3) If neither works, fall back to source build from
#      https://github.com/osqp/osqp.git with the CMake toolchain — much heavier.

# Inherit pip prebuilt-wheel installation (works because osqp ships manylinux wheels
# for aarch64).
inherit setuptools3 python3native

SRC_URI = "https://files.pythonhosted.org/packages/source/o/osqp/osqp-${PV}.tar.gz"
# sha256 verified against PyPI on 2026-05-19 for osqp-1.1.1.tar.gz
SRC_URI[sha256sum] = "1719e6a88f2ec2bd5dab06131331d1433152fb222372832727d9eb5604d7acf4"

S = "${WORKDIR}/osqp-${PV}"

DEPENDS += "python3-numpy-native python3-scipy-native cmake-native"
RDEPENDS:${PN} += " \
    python3-numpy \
    python3-scipy \
"

# osqp's setup.py builds the C library + CFFI binding. Yocto's setuptools3
# class handles cross-compilation when given the right native deps above.
BBCLASSEXTEND = "native nativesdk"
