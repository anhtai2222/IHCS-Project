"""Tests for servo conveyor simulation and PID controller."""

import pytest
from Phase_1_PC_Training.simulation.servo_conveyor_sim import ServoConveyorSim
from Phase_1_PC_Training.simulation.pid_controller import PIDController

DEFAULT_PARAMS = {
    "motor_time_constant_s": 0.3, "dt": 0.1,
    "rated_speed_rpm": 3000.0, "rated_current_a": 5.0,
    "no_load_current_a": 0.5, "ambient_temp_c": 25.0,
    "thermal_resistance": 0.5, "thermal_mass": 200.0,
    "voltage_v": 48.0, "gear_ratio": 1.0,
}


class TestServSim:
    def test_reset_returns_obs_dict(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        obs = sim.reset()
        for key in ("setpoint_rpm", "speed_rpm", "tracking_error_rpm",
                     "current_a", "temp_c", "voltage_v"):
            assert key in obs

    def test_reset_speed_is_initial_value(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        obs = sim.reset(initial_speed=500.0)
        assert obs["speed_rpm"] == pytest.approx(500.0)

    def test_step_returns_obs_and_done(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        sim.reset()
        obs, done = sim.step(1500.0)
        assert isinstance(obs, dict)
        assert done is False

    def test_speed_converges_toward_setpoint(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        sim.reset(initial_speed=0.0)
        for _ in range(50):
            obs, _ = sim.step(1500.0)
        assert obs["speed_rpm"] > 100.0, "Speed should increase toward setpoint"

    def test_speed_never_negative(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        sim.reset()
        for _ in range(20):
            obs, _ = sim.step(-100.0)  # negative setpoint
        assert obs["speed_rpm"] >= 0.0

    def test_temp_increases_under_load(self):
        sim = ServoConveyorSim(DEFAULT_PARAMS)
        obs0 = sim.reset(initial_speed=0.0)
        t0 = obs0["temp_c"]
        for _ in range(100):
            obs, _ = sim.step(3000.0)  # max load
        assert obs["temp_c"] >= t0


class TestPID:
    def test_output_in_range(self):
        pid = PIDController(Kp=0.05, Ki=0.01, Kd=0.001, dt=0.1)
        for _ in range(100):
            out = pid.step(1500.0, 1000.0)
            assert 0.0 <= out <= 100.0

    def test_zero_error_output_decays(self):
        pid = PIDController(Kp=0.05, Ki=0.001, Kd=0.001, dt=0.1)
        # Let integrator wind up
        for _ in range(50):
            pid.step(1500.0, 1000.0)
        # Now at setpoint — output should be small
        out = pid.step(1500.0, 1500.0)
        assert out < 10.0

    def test_reset_clears_state(self):
        pid = PIDController.default()
        for _ in range(50):
            pid.step(1500.0, 0.0)
        pid.reset()
        out = pid.step(1500.0, 1500.0)
        assert out < 1.0

    def test_pid_output_max_clamped(self):
        pid = PIDController(Kp=100.0, Ki=0.0, Kd=0.0, dt=0.1)
        out = pid.step(3000.0, 0.0)
        assert out == pytest.approx(100.0)

    def test_no_plc_code(self):
        """Smoke-check that PID has no PLC write methods."""
        pid = PIDController.default()
        for attr in ("write_register", "write_coil", "write_registers"):
            assert not hasattr(pid, attr)
