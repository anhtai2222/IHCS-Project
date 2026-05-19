"""
Gymnasium environment for IHCS PPO setpoint advisor.

Action: recommended_delta_setpoint_rpm (bounded continuous).
Observation: [setpoint_rpm, speed_rpm, tracking_error_rpm, current_a,
              temp_c, voltage_v, load_torque_est_nm, pid_output_percent]

PPO MUST NOT output PWM, motor voltage, torque command, or PLC write.
"""

import numpy as np
import yaml

try:
    import gymnasium as gym
    from gymnasium import spaces
    _GYM_AVAILABLE = True
except ImportError:
    _GYM_AVAILABLE = False

from Phase_1_PC_Training.simulation.servo_conveyor_sim import ServoConveyorSim
from Phase_1_PC_Training.simulation.pid_controller import PIDController


_OBS_FEATURES = [
    "setpoint_rpm", "speed_rpm", "tracking_error_rpm",
    "current_a", "temp_c", "voltage_v",
    "load_torque_est_nm", "pid_output_percent",
]


def _tbd_float(val, default: float) -> float:
    if val is None or str(val) == "[TBD]":
        return default
    return float(val)


if _GYM_AVAILABLE:
    class IHCSEnv(gym.Env):
        """
        IHCS PPO environment.

        Action space: Box([min_delta], [max_delta]) — delta setpoint in RPM.
        Observation space: Box of 8 features, normalised to ~[-3, 3].
        """
        metadata = {"render_modes": []}

        def __init__(self, ppo_cfg: dict, sys_params: dict | None = None):
            super().__init__()
            action_cfg = ppo_cfg.get("action", {})
            min_delta = _tbd_float(action_cfg.get("min_delta"), -200.0)
            max_delta = _tbd_float(action_cfg.get("max_delta"), 200.0)
            self.abs_min_sp = _tbd_float(action_cfg.get("absolute_min_setpoint"), 0.0)
            self.abs_max_sp = _tbd_float(action_cfg.get("absolute_max_setpoint"), 3000.0)

            self.action_space = spaces.Box(
                low=np.array([min_delta], dtype=np.float32),
                high=np.array([max_delta], dtype=np.float32),
            )
            self.observation_space = spaces.Box(
                low=-10.0, high=10.0,
                shape=(len(_OBS_FEATURES),),
                dtype=np.float32,
            )

            reward_cfg = ppo_cfg.get("reward", {})
            self._w_track = float(reward_cfg.get("tracking_error_weight", -1.0))
            self._w_curr = float(reward_cfg.get("current_penalty_weight", -0.3))
            self._w_temp = float(reward_cfg.get("temperature_penalty_weight", -0.5))
            self._w_sp_change = float(reward_cfg.get("setpoint_change_penalty_weight", -0.2))
            self._unsafe_penalty = float(reward_cfg.get("unsafe_state_penalty", -100.0))

            safety_cfg = ppo_cfg.get("safety", {})
            self._max_current = _tbd_float(safety_cfg.get("max_motor_current_a"), 10.0)
            self._max_temp = _tbd_float(safety_cfg.get("max_motor_temp_c"), 80.0)

            sim_params = sys_params or {
                "motor_time_constant_s": 0.3, "dt": 0.1,
                "rated_speed_rpm": 3000.0, "rated_current_a": 5.0,
                "no_load_current_a": 0.5, "ambient_temp_c": 25.0,
                "thermal_resistance": 0.5, "thermal_mass": 200.0,
                "voltage_v": 48.0, "gear_ratio": 1.0,
            }
            self._sim = ServoConveyorSim(sim_params)
            self._pid = PIDController.default()
            self._current_setpoint = 1500.0
            self._step_count = 0
            self._max_steps = 500
            self._target_speed = 1500.0

        def reset(self, *, seed=None, options=None):
            super().reset(seed=seed)
            if seed is not None:
                self._target_speed = float(self.np_random.integers(500, 2500))
            obs_dict = self._sim.reset(initial_speed=0.0)
            self._pid.reset()
            self._current_setpoint = self._target_speed
            self._step_count = 0
            return self._dict_to_obs(obs_dict), {}

        def step(self, action: np.ndarray):
            delta = float(np.clip(action[0],
                                  self.action_space.low[0],
                                  self.action_space.high[0]))
            self._current_setpoint = float(np.clip(
                self._current_setpoint + delta,
                self.abs_min_sp, self.abs_max_sp,
            ))

            # PID executes the setpoint; sim tracks the speed
            pid_out = self._pid.step(self._current_setpoint, self._sim._speed)
            # Map PID output → effective setpoint for simulation step
            eff_sp = self._current_setpoint * (pid_out / 100.0 + 0.5)
            obs_dict, _ = self._sim.step(eff_sp)

            reward = self._compute_reward(obs_dict, delta)
            self._step_count += 1
            done = self._step_count >= self._max_steps
            obs_dict["pid_output_percent"] = pid_out
            obs_dict["load_torque_est_nm"] = max(0.0, (obs_dict["current_a"] - 0.5) * 0.1)

            return self._dict_to_obs(obs_dict), reward, done, False, {}

        def _compute_reward(self, obs: dict, delta: float) -> float:
            tracking_err = abs(obs["tracking_error_rpm"])
            current = obs["current_a"]
            temp = obs["temp_c"]
            unsafe = (current > self._max_current or temp > self._max_temp)
            if unsafe:
                return self._unsafe_penalty
            r = (self._w_track * tracking_err / 100.0
                 + self._w_curr * max(0.0, current - 2.0)
                 + self._w_temp * max(0.0, temp - 50.0)
                 + self._w_sp_change * abs(delta) / 100.0)
            return float(r)

        def _dict_to_obs(self, d: dict) -> np.ndarray:
            obs = np.array([
                d.get("setpoint_rpm", 0.0) / 3000.0,
                d.get("speed_rpm", 0.0) / 3000.0,
                d.get("tracking_error_rpm", 0.0) / 300.0,
                d.get("current_a", 0.0) / 10.0,
                d.get("temp_c", 25.0) / 80.0,
                d.get("voltage_v", 48.0) / 60.0,
                d.get("load_torque_est_nm", 0.0),
                d.get("pid_output_percent", 0.0) / 100.0,
            ], dtype=np.float32)
            return obs

else:
    class IHCSEnv:  # type: ignore[no-redef]
        """Stub when gymnasium is not installed."""
        def __init__(self, *a, **kw):
            raise ImportError("gymnasium is required for IHCSEnv. Install it with: pip install gymnasium")


def make_env(ppo_config_path: str) -> "IHCSEnv":
    """Create IHCSEnv from PPO config YAML."""
    with open(ppo_config_path) as f:
        cfg = yaml.safe_load(f)
    return IHCSEnv(cfg)
