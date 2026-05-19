# DEPLOYMENT.md — IHCS Deployment Guide
# DEPLOYMENT.md — IHCS Deployment Guide

---

## Phase 1 — Laptop/PC

### Requirements
- Python 3.10+
- PyTorch (for LSTM/PPO training)
- Stable-Baselines3 or equivalent (for PPO)
- ONNX / onnxruntime (for export and validation)
- SQLite3 (built into Python)
- See `docker/requirements/phase1.txt` and `docker/requirements/rl.txt`

### Setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r docker/requirements/phase1.txt
pip install -r docker/requirements/rl.txt
```

### Run (see RUNBOOK.md for full commands)
```bash
python -m Phase_1_PC_Training.db.create_historian --db ...
python -m Phase_1_PC_Training.preprocessing.ingest_raw_plc_csv --input ... --db ... --run-id ...
python -m Phase_1_PC_Training.training.train_lstm_dynamics --config ...
python -m Phase_1_PC_Training.export.package_for_raspi --config ...
```

---

## Phase 2 — Raspberry Pi

### Requirements
- Raspberry Pi 4 or 5 (ARM64 recommended)
- Python 3.10+
- onnxruntime (ARM build)
- See `docker/requirements/phase2.txt`

### Deployment Steps
1. Transfer artifact package to Raspberry Pi:
   ```bash
   scp Phase_1_PC_Training/artifacts/releases/ihcs_raspi_policy_0.1.0.tar.gz pi@raspberrypi:~/ihcs/
   ```
2. Extract:
   ```bash
   tar xzf ihcs_raspi_policy_0.1.0.tar.gz -C Phase_2_RaspberryPi_Deployment/models/
   ```
3. Verify artifact:
   ```bash
   python -m Phase_2_RaspberryPi_Deployment.scripts.verify_artifact \
     Phase_2_RaspberryPi_Deployment/models/ihcs_raspi_policy_0.1.0
   ```
4. Run advisory smoke test:
   ```bash
   python -m Phase_2_RaspberryPi_Deployment.scripts.run_advisory_smoke \
     Phase_2_RaspberryPi_Deployment/models/ihcs_raspi_policy_0.1.0
   ```

### Safety Check Before Running
```bash
python -m Phase_2_RaspberryPi_Deployment.scripts.verify_no_plc_writes
```

---

## Docker (Dev/Smoke-Test Only)
```bash
docker compose -f docker/compose.yaml build phase1
docker compose -f docker/compose.yaml run --rm phase1 python -m pytest Phase_1_PC_Training/tests
```
Docker is NOT for production deployment or real PLC communication.

---

## Out of Scope for v1
- Automated CI/CD deployment to Raspberry Pi.
- Real PLC communication from Docker.
- Any form of production control automation.
