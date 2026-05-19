# 013-raspi-artifact-export.md — Raspberry Pi Artifact Export

## Goal
Package trained models and metadata into a portable artifact for Phase 2 deployment.

## Status
PENDING

## Prerequisites
- Task 009 completed (LSTM models trained and exported as ONNX).
- Task 011 completed (PPO policy exported as ONNX).
- Task 008 completed (preprocessing metadata available).

## Instructions
1. Read `shared/contracts/artifact_contract.md` — artifact structure and manifest schema.
2. Implement `Phase_1_PC_Training/export/package_for_raspi.py`:
   - Create artifact directory `ihcs_raspi_policy_X.X.X/`.
   - Copy ONNX models, thresholds, metrics, preprocessing metadata.
   - Generate `manifest.json` (see contract for required fields).
   - Verify `safety_mode=advisory_only` and `plc_write_allowed=false` in manifest.
   - Compute SHA256 checksums for all files → `checksums.sha256`.
   - Generate `model_card.md`.
   - Create tar.gz release package.
3. Verify artifact does NOT include: raw CSV, full SQLite DB, training windows, training scripts.
4. Record in `ARTIFACT_RELEASE_LOG.md`.

## Output Files
```
Phase_1_PC_Training/export/package_for_raspi.py
Phase_1_PC_Training/export/__init__.py
Phase_1_PC_Training/configs/export_raspi.yaml
Phase_1_PC_Training/tests/test_artifact_export.py
Phase_1_PC_Training/artifacts/  (gitignored)
```

## Acceptance Criteria
- [ ] Artifact directory generated with correct structure.
- [ ] `manifest.json` valid with all required fields.
- [ ] `safety_mode=advisory_only` in manifest.
- [ ] `plc_write_allowed=false` in manifest.
- [ ] `checksums.sha256` generated and valid.
- [ ] tar.gz created.
- [ ] Artifact does NOT contain training data or scripts.
- [ ] Tests pass.
- [ ] Result recorded in ARTIFACT_RELEASE_LOG.
