"""
q_route.qubo: Exact QUBO formulations for CVRP subproblems

This module provides exact QUBO formulations for CVRP subproblems with proper
mathematical derivations and qubit-scaling analysis. All implementations are
mathematically verified against classical solvers.

Key components:
1. RouteQUBOBuilder: Single-vehicle TSP (position-based, N_c^2 qubits)
   - N_c=2: 4 qubits  |  N_c=3: 9 qubits  |  N_c=4: 16 qubits  |  N_c=5: 25 qubits
2. CapacityClusterQUBOBuilder: Capacity-constrained customer clustering
   (assignment y_{i,k} + binary-encoded slack bits per vehicle)
3. ExactQUBOSolver: Exact ground-state finder via vectorized NumPy
4. qubo_to_ising / evaluate_ising / ising_to_pauli_terms: QUBO <-> Ising mapping

Zero scipy dependencies - pure NumPy + q_route.env / q_route.solvers.
"""

from q_route.qubo.cluster_qubo import CapacityClusterQUBOBuilder
from q_route.qubo.exact_solver import ExactQUBOSolver
from q_route.qubo.ising import (
    evaluate_ising,
    ising_to_pauli_terms,
    qubo_to_ising,
    x_to_z,
    z_to_x,
)
from q_route.qubo.route_qubo import RouteQUBOBuilder

__all__ = [
    "CapacityClusterQUBOBuilder",
    "ExactQUBOSolver",
    "evaluate_ising",
    "ising_to_pauli_terms",
    "qubo_to_ising",
    "x_to_z",
    "z_to_x",
    "RouteQUBOBuilder",
]
