#!/usr/bin/env bash
# build-setup.sh — clone walnascar layers, prepare a build directory.
#
# Idempotent: re-running with the same env keeps existing checkouts.
#
# Usage:
#   YOCTO_ROOT=~/yocto-walnascar IHCS_REPO_ROOT=~/ihcs bash build-setup.sh
#   cd build && bitbake ihcs-image
#
# Prerequisites on the build host:
#   - 100 GB free disk
#   - 16 GB RAM (32 GB recommended for parallel)
#   - Ubuntu 22.04 / 24.04 with the Yocto build deps installed:
#       sudo apt install gawk wget git diffstat unzip texinfo gcc build-essential \
#                        chrpath socat cpio python3 python3-pip python3-pexpect \
#                        xz-utils debianutils iputils-ping python3-git python3-jinja2 \
#                        libegl1-mesa libsdl1.2-dev pylint xterm python3-subunit \
#                        mesa-common-dev zstd liblz4-tool file locales libacl1
set -euo pipefail

: "${YOCTO_ROOT:=$HOME/yocto-walnascar}"
: "${IHCS_REPO_ROOT:=$(cd "$(dirname "$0")/../../.." && pwd)}"
: "${BUILD_DIR:=$YOCTO_ROOT/build}"

# Pinned to ``walnascar`` (Yocto 5.2). Update SHA pins after first successful build
# and record them in DECISION_LOG.md per the .tasks/017 acceptance criteria.
declare -A LAYERS=(
    [poky]="https://git.yoctoproject.org/poky"
    [meta-openembedded]="https://git.openembedded.org/meta-openembedded"
    [meta-raspberrypi]="https://git.yoctoproject.org/meta-raspberrypi"
    [meta-security]="https://git.yoctoproject.org/meta-security"
)

mkdir -p "$YOCTO_ROOT"
cd "$YOCTO_ROOT"

for layer in "${!LAYERS[@]}"; do
    if [ -d "$layer/.git" ]; then
        echo "[skip] $layer already cloned"
        (cd "$layer" && git fetch --quiet origin walnascar && git checkout --quiet walnascar)
    else
        echo "[clone] $layer ($branch)"
        git clone --branch walnascar --single-branch "${LAYERS[$layer]}" "$layer"
    fi
done

echo
echo "Layer SHAs (record in DECISION_LOG.md):"
for layer in "${!LAYERS[@]}"; do
    (cd "$layer" && printf "  %-22s %s\n" "$layer" "$(git rev-parse HEAD)")
done
echo

# Source poky's oe-init-build-env once to materialise the build directory.
# This requires bash; oe-init is incompatible with sh.
mkdir -p "$BUILD_DIR"
. "$YOCTO_ROOT/poky/oe-init-build-env" "$BUILD_DIR" > /dev/null

LOCAL_CONF="$BUILD_DIR/conf/local.conf"
BBLAYERS_CONF="$BUILD_DIR/conf/bblayers.conf"

# Overlay our sample files (preserve operator-edited values if files exist).
if [ ! -s "$LOCAL_CONF" ] || grep -q "# IHCS placeholder" "$LOCAL_CONF" 2>/dev/null; then
    cp "$IHCS_REPO_ROOT/Phase_2_RaspberryPi_Deployment/yocto/conf/local.conf.sample" "$LOCAL_CONF"
fi
if [ ! -s "$BBLAYERS_CONF" ] || grep -q "# IHCS placeholder" "$BBLAYERS_CONF" 2>/dev/null; then
    sed \
        -e "s|\${@os.path.expanduser('~/yocto-walnascar')}|$YOCTO_ROOT|g" \
        -e "s|\${@os.path.expanduser('~/ihcs')}|$IHCS_REPO_ROOT|g" \
        "$IHCS_REPO_ROOT/Phase_2_RaspberryPi_Deployment/yocto/conf/bblayers.conf.sample" \
        > "$BBLAYERS_CONF"
fi

cat <<EOF

Next steps:
  cd "$BUILD_DIR"
  source "$YOCTO_ROOT/poky/oe-init-build-env" "$BUILD_DIR"
  bitbake ihcs-image

Output:
  $BUILD_DIR/tmp/deploy/images/raspberrypi4-64/ihcs-image-raspberrypi4-64.wic.bz2

Flash to SD card (replace /dev/sdX with your device — verify with lsblk first!):
  bzcat ihcs-image-raspberrypi4-64.wic.bz2 | sudo dd of=/dev/sdX bs=4M status=progress conv=fsync
EOF
