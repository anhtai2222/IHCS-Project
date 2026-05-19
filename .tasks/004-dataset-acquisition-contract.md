# 004-dataset-acquisition-contract.md — Dataset Acquisition Contract

## Goal
Define canonical signals, acquisition methods, PLC tag mapping, system parameters, and derived signal formulas.
Create YAML config stubs for `system_parameters.yaml`, `plc_tag_mapping.yaml`, `signal_registry.yaml`.

## Status
PENDING

## Instructions
1. Read `shared/contracts/dataset_acquisition_contract.md`.
2. Create `Phase_1_PC_Training/configs/system_parameters.yaml` with all required parameters (use `[TBD]` for unknowns).
3. Create `Phase_1_PC_Training/configs/plc_tag_mapping.yaml` with all canonical signals (use `[TBD]` for PLC tag names).
4. Create `Phase_1_PC_Training/configs/signal_registry.yaml` with all canonical signal definitions.
5. Verify torque estimation priority is documented.
6. Update `docs/workflow/DECISION_LOG.md` if any new decisions made.
7. Update `docs/workflow/OPEN_QUESTIONS.md` with any new TBDs.

## Output Files
```
Phase_1_PC_Training/configs/system_parameters.yaml
Phase_1_PC_Training/configs/plc_tag_mapping.yaml
Phase_1_PC_Training/configs/signal_registry.yaml
```

## Acceptance Criteria
- [ ] `setpoint_rpm` source defined.
- [ ] `speed_rpm` source defined.
- [ ] `current_a` source defined.
- [ ] `temp_c` source defined.
- [ ] `voltage_v` source defined.
- [ ] Torque estimation strategy defined.
- [ ] `Kt` configurable in `system_parameters.yaml`.
- [ ] `no_load_current_a` configurable.
- [ ] All `[TBD]` values recorded in `OPEN_QUESTIONS.md`.
- [ ] No runtime code implemented.
