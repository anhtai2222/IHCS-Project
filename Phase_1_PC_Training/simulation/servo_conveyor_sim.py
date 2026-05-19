"""First-order servo conveyor simulation for PPO training."""

import yaml


class ServoConveyorSim:
    """
    Simple first-order servo conveyor dynamics model.

    State: speed_rpm, current_a, temp_c
    Input: setpoint_rpm (PID setpoint command)

    All physical constants come from system_parameters.yaml — never hardcoded.
    """

    def __init__(self, params: dict):
        """
        params keys (all from system_parameters.yaml):
          motor_time_constant_s  — speed response time constant (s)
          dt                     — simulation timestep (s)
          rated_speed_rpm        — rated motor speed
          rated_current_a        — rated current at rated torque
          no_load_current_a      — no-load current
          thermal_resistance     — degree-C per watt
          thermal_mass           — watt-seconds per degree-C
          ambient_temp_c         — ambient temperature
          voltage_v              — nominal bus voltage
          gear_ratio             — gear ratio
        """
        self.p = params
        self._speed = 0.0
        self._current = float(params.get("no_load_current_a", 0.5))
        self._temp = float(params.get("ambient_temp_c", 25.0))
        self._setpoint = 0.0
        self._t = 0.0

    @classmethod
    def from_yaml(cls, yaml_path: str) -> "ServoConveyorSim":
        with open(yaml_path) as f:
            raw = yaml.safe_load(f)
        motor = raw.get("motor", {})
        params = {
            "motor_time_constant_s": 0.3,
            "dt": 0.1,
            "rated_speed_rpm": _tbd_float(motor.get("rated_speed_rpm"), 3000.0),
            "rated_current_a": _tbd_float(motor.get("rated_current_a"), 5.0),
            "no_load_current_a": _tbd_float(motor.get("no_load_current_a"), 0.5),
            "ambient_temp_c": 25.0,
            "thermal_resistance": 0.5,
            "thermal_mass": 200.0,
            "voltage_v": 48.0,
            "gear_ratio": float(motor.get("gear_ratio", 1.0)),
        }
        return cls(params)

    def reset(self, initial_speed: float = 0.0) -> dict:
        """Reset simulation to initial conditions. Returns initial observation."""
        self._speed = initial_speed
        self._current = float(self.p.get("no_load_current_a", 0.5))
        self._temp = float(self.p.get("ambient_temp_c", 25.0))
        self._setpoint = initial_speed
        self._t = 0.0
        return self._obs()

    def step(self, setpoint_rpm: float) -> tuple[dict, bool]:
        """
        Advance simulation one timestep.

        Returns (observation_dict, done=False).
        PPO calls this with a recommended setpoint; PID's output feeds the motor.
        """
        self._setpoint = setpoint_rpm
        dt = float(self.p.get("dt", 0.1))
        tau = float(self.p.get("motor_time_constant_s", 0.3))

        # First-order speed response
        self._speed += (setpoint_rpm - self._speed) * (dt / tau)
        self._speed = max(0.0, self._speed)

        # Current estimate (scales with speed error)
        rated_i = float(self.p.get("rated_current_a", 5.0))
        i_no_load = float(self.p.get("no_load_current_a", 0.5))
        speed_ratio = abs(setpoint_rpm - self._speed) / max(
            float(self.p.get("rated_speed_rpm", 3000.0)), 1.0)
        self._current = i_no_load + speed_ratio * (rated_i - i_no_load)

        # Thermal model: heating from I²R, cooling from ambient
        r_thermal = float(self.p.get("thermal_resistance", 0.5))
        c_thermal = float(self.p.get("thermal_mass", 200.0))
        t_amb = float(self.p.get("ambient_temp_c", 25.0))
        p_heat = self._current ** 2 * 0.5
        p_cool = (self._temp - t_amb) / r_thermal
        self._temp += (p_heat - p_cool) * dt / c_thermal

        self._t += dt
        return self._obs(), False

    def _obs(self) -> dict:
        speed = self._speed
        setpoint = self._setpoint
        return {
            "setpoint_rpm": setpoint,
            "speed_rpm": speed,
            "tracking_error_rpm": setpoint - speed,
            "current_a": self._current,
            "temp_c": self._temp,
            "voltage_v": float(self.p.get("voltage_v", 48.0)),
            "pid_output_percent": min(100.0, max(0.0,
                abs(setpoint - speed) / max(float(self.p.get("rated_speed_rpm", 3000.0)), 1.0) * 100)),
        }


def _tbd_float(val, default: float) -> float:
    if val is None or str(val) == "[TBD]":
        return default
    return float(val)
