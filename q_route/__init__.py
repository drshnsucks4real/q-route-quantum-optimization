"""
Q-Route: Hybrid Quantum-Classical Optimization Framework for CVRP
Milestone 1: Configurable CVRP Environment + Classical Optimization Engine
"""

from q_route.env import CVRPInstance, CVRPSolution, CVRPGenerator, validate_solution
from q_route.solvers import (
    BaseCVRPSolver,
    RandomFeasibleSolver,
    NearestNeighborSolver,
    BruteForceSolver,
    ORToolsCVRPSolver,
)

__version__ = "1.0.0"
__all__ = [
    "CVRPInstance",
    "CVRPSolution",
    "CVRPGenerator",
    "validate_solution",
    "BaseCVRPSolver",
    "RandomFeasibleSolver",
    "NearestNeighborSolver",
    "BruteForceSolver",
    "ORToolsCVRPSolver",
]