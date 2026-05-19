# 010-simulation-pid-env.md — Servo Conveyor Simulation and PID Environment

## Goal
Build a servo conveyor simulation and PID controller for PPO training.

## Status
PENDING

## Prerequisites
- Task 007 completed (signal definitions and system parameters defined).

## Instructions
1. Implement `Phase_1_PC_Training/simulation/servo_conveyor_sim.py`:
   - Simulates servo conveyor dynamics (speed response to setpoint).
   - Configurable: inertia, friction, load torque, motor time constant.
   - Parameters come from `system_parameters.yaml`.
   - Methods: `reset()`, `step(setpoint_rpm)` → (state_dict, done).
   - No PLC code.
2. Implement `Phase_1_PC_Training/simulation/pid_controller.py`:
   - Simple PID controller with configurable Kp/Ki/Kd.
   - Output: pid_output_percent (clamped to 0-100%).
   - Methods: `reset()`, `step(setpoint, measured)` → pid_output_percent.
3. Implement baseline evaluation: run PID on simulation, record metrics.
4. Write tests: simulation reset/step, PID output validity.

## Output Files
```
Phase_1_PC_Training/simulation/servo_conveyor_sim.py
Phase_1_PC_Training/simulation/pid_controller.py
Phase_1_PC_Training/simulation/__init__.py
Phase_1_PC_Training/tests/test_simulation.py
```

## Acceptance Criteria
- [ ] Simulation `reset()` and `step()` work without errors.
- [ ] PID baseline produces valid pid_output_percent in [0, 100].
- [ ] No PLC code anywhere in simulation.
- [ ] Simulation parameters configurable via `system_parameters.yaml`.
- [ ] Tests pass.
