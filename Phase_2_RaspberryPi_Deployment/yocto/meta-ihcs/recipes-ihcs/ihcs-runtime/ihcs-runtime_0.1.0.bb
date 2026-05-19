SUMMARY = "IHCS Phase 2 advisory runtime (Linear MPC + LSTM anomaly)"
DESCRIPTION = "Loads a versioned artifact, runs Linear MPC for setpoint advice \
and LSTM-based anomaly detection, and emits advisory JSON. NEVER writes to a \
PLC. Always requires human approval."
HOMEPAGE = "https://github.com/your-org/ihcs"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"

# Source is the repo root; the recipe copies only what Phase 2 needs.
# The `file://` URI assumes the layer is on the same checkout — adjust to a
# git URI when building from CI.
SRC_URI = "file://${THISDIR}/files/ihcs-advisory.service \
           file://${THISDIR}/files/ihcs-verify-artifact.service \
           file://${THISDIR}/files/cpu-governor-performance.service \
           "

# Use BB_FILESPATH to find the local checkout of Phase 2 code at build time.
# In CI, replace this with a proper git SRC_URI + SRCREV.

S = "${WORKDIR}"

inherit systemd

PHASE2_SRC = "${THISDIR}/../../../../../"          # repo root

RDEPENDS:${PN} = " \
    python3-core \
    python3-numpy \
    python3-pyyaml \
    python3-onnxruntime \
    python3-osqp \
    python3-scipy \
    python3-json \
    python3-datetime \
"

SYSTEMD_PACKAGES = "${PN}"
SYSTEMD_SERVICE:${PN} = "ihcs-verify-artifact.service ihcs-advisory.service cpu-governor-performance.service"
# Per SAFETY_AUDIT_LOG: services are installed but NOT enabled by default.
# The operator must explicitly `systemctl enable --now ihcs-advisory.service`
# after dropping a valid artifact into /var/lib/ihcs/models/.
SYSTEMD_AUTO_ENABLE:${PN} = "disable"

do_install() {
    # Application sources
    install -d ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment
    install -d ${D}/opt/ihcs/shared
    cp -r ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/runtime ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    cp -r ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/safety ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    cp -r ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/hmi ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    cp -r ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/rag ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    cp -r ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/scripts ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    install -m 0644 ${PHASE2_SRC}/Phase_2_RaspberryPi_Deployment/__init__.py ${D}/opt/ihcs/Phase_2_RaspberryPi_Deployment/
    cp -r ${PHASE2_SRC}/shared/* ${D}/opt/ihcs/shared/

    # Persistent state directories
    install -d ${D}/var/lib/ihcs/models
    install -d ${D}/var/log/ihcs

    # Systemd units
    install -d ${D}${systemd_system_unitdir}
    install -m 0644 ${WORKDIR}/ihcs-advisory.service ${D}${systemd_system_unitdir}/ihcs-advisory.service
    install -m 0644 ${WORKDIR}/ihcs-verify-artifact.service ${D}${systemd_system_unitdir}/ihcs-verify-artifact.service
    install -m 0644 ${WORKDIR}/cpu-governor-performance.service ${D}${systemd_system_unitdir}/cpu-governor-performance.service
}

FILES:${PN} += " \
    /opt/ihcs \
    /var/lib/ihcs \
    /var/log/ihcs \
    ${systemd_system_unitdir}/ihcs-advisory.service \
    ${systemd_system_unitdir}/ihcs-verify-artifact.service \
    ${systemd_system_unitdir}/cpu-governor-performance.service \
"

# Tell rpmlint / FILES auto-checking that we ship .py without compiled artefacts;
# Yocto's python3 class will byte-compile if you add `inherit python3-dir`, but
# the runtime works fine with on-the-fly compilation in /tmp.

INSANE_SKIP:${PN} += "ldflags file-rdeps"
