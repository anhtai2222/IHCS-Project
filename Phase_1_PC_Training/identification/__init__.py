"""System identification for the IHCS plant.

Produces ``plant_model_ss.npz`` consumed by Linear MPC at runtime. See
``shared/contracts/mpc_contract.md`` for the state-space definition and
``.tasks/017-mpc-controller.md`` M1 for acceptance criteria.
"""
