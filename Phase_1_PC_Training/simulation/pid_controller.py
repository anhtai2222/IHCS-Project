"""Discrete PID controller for servo conveyor setpoint tracking."""


class PIDController:
    """
    Discrete PID controller.

    Output is clamped to [0, max_output_percent].
    Integrator is clamped to prevent wind-up.
    """

    def __init__(self, Kp: float, Ki: float, Kd: float,
                 dt: float = 0.1,
                 max_output: float = 100.0,
                 max_integral: float = 50.0):
        self.Kp = Kp
        self.Ki = Ki
        self.Kd = Kd
        self.dt = dt
        self.max_output = max_output
        self.max_integral = max_integral
        self._integral = 0.0
        self._prev_error = 0.0

    def reset(self) -> None:
        self._integral = 0.0
        self._prev_error = 0.0

    def step(self, setpoint: float, measured: float) -> float:
        """
        Compute PID output for one timestep.

        Returns pid_output_percent ∈ [0, max_output].
        """
        error = setpoint - measured
        self._integral = max(-self.max_integral,
                             min(self.max_integral,
                                 self._integral + error * self.dt))
        derivative = (error - self._prev_error) / self.dt if self.dt > 0 else 0.0
        self._prev_error = error

        output = self.Kp * error + self.Ki * self._integral + self.Kd * derivative
        return max(0.0, min(self.max_output, output))

    @classmethod
    def default(cls) -> "PIDController":
        """A reasonable default PID for smoke testing."""
        return cls(Kp=0.05, Ki=0.01, Kd=0.001, dt=0.1)
