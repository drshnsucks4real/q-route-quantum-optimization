"""
q_route.solvers: Classical CVRP Solvers

Solver hierarchy:
  - BaseCVRPSolver (ABC)
    - RandomFeasibleSolver
    - NearestNeighborSolver
    - BruteForceSolver (max N=8)
    - ORToolsCVRPSolver
"""

from q_route.solvers.base import BaseCVRPSolver
from q_route.solvers.classical import (
    RandomFeasibleSolver,
    NearestNeighborSolver,
    BruteForceSolver,
    ORToolsCVRPSolver,
)
from q_route.solvers.quantum import QAOACVRPSolver

__all__ = [
    "BaseCVRPSolver",
    "RandomFeasibleSolver",
    "NearestNeighborSolver",
    "BruteForceSolver",
    "ORToolsCVRPSolver",
    "QAOACVRPSolver",
]
