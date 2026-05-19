SUMMARY = "IHCS Phase 2 advisory runtime image for Raspberry Pi 4 (walnascar)"
DESCRIPTION = "Console image with Python 3, ONNX Runtime, osqp, the IHCS Phase 2 \
runtime (Linear MPC + LSTM anomaly), and a PREEMPT_RT-enabled kernel. The image \
contains NO model artifact — drop it at runtime into /var/lib/ihcs/models/."
LICENSE = "MIT"

inherit core-image

IMAGE_FEATURES += " \
    ssh-server-openssh \
    package-management \
"

# Networking + time sync (advisory timestamps must be accurate)
IMAGE_INSTALL:append = " \
    packagegroup-core-boot \
    kernel-modules \
    chrony \
    systemd \
    openssh-sftp-server \
    \
    python3 \
    python3-numpy \
    python3-pyyaml \
    python3-onnxruntime \
    python3-osqp \
    python3-scipy \
    \
    ihcs-runtime \
"

# Read-only rootfs is DESIRED for production but currently DEFERRED — see
# OPEN_QUESTIONS items 31+. The ihcs-runtime recipe writes to /var/lib/ihcs
# and /var/log/ihcs which are persistent; making the rest of rootfs read-only
# needs verification of every system-service path. Tracking in TODO.md.
# IMAGE_FEATURES += "read-only-rootfs"

# Image size budget — see DECISION_LOG for rationale.
IMAGE_OVERHEAD_FACTOR ?= "1.3"
IMAGE_FSTYPES = "wic.bz2 tar.bz2"

# Locale: keep small (no extra languages).
IMAGE_LINGUAS = "en-us"

# Hostname
hostname:pn-base-files = "ihcs-rpi"
