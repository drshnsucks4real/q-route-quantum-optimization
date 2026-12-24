"""
q_route.qubo.route_qubo: Position-based single-vehicle TSP QUBO builder

Builds an *exact* QUBO for the single-vehicle TSP subproblem of CVRP using a
position-based encoding::

    0 (depot) -> x[route[0]] -> x[route[1]] -> ... -> x[route[N_c-1]] -> 0 (depot)

Binary variables::

    x_{i,p} in {0, 1}  = 1 if customer i is placed at position p in the route

where i in 1..N_c (customers) and p in 0..N_c-1 (positions).

Total qubits: N_c^2  (9 for N_c=3, 16 for N_c=4; 25 for N_c=5 exceeds the
20-qubit exact-solver ceiling).

The depot (node 0) is fixed at both the start and the end of the route, so it
is not a decision variable.

Energy::

    E(x) = E_distance(x) + A * E_onehot(x)

where E_onehot enforces (a) each customer appears in exactly one position
(row one-hot) and (b) each position is filled by exactly one customer
(column one-hot), and A is auto-calibrated to exceed any feasible tour length
so no infeasible bitstring can ever beat a feasible tour.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, Union

import numpy as np

from q_route.env import CVRPInstance, CVRPSolution, validate_solution
from q_route.qubo.exact_solver import ExactQUBOSolver

# A QUBO variable is a tuple (customer_index, position).
Var = Tuple[int, int]
QKey = Union[Var, Tuple[Var, Var]]


class RouteQUBOBuilder:
    """
    Builds an exact QUBO for single-vehicle TSP using position-based encoding.

    Variables:
        x[i][p] = 1 if customer i (subset index 0..N_c-1) is at position p
                  (0..N_c-1) in the route.

    Route structure: 0 -> route[0] -> route[1] -> ... -> route[N_c-1] -> 0.

    Args:
        instance: CVRPInstance with distance matrix and demands.
        single_vehicle_customers: List of customer IDs (1-indexed) to route.
            If None, uses all customers from the instance.
    """

    def __init__(
        self,
        instance: CVRPInstance,
        single_vehicle_customers: Optional[List[int]] = None,
    ):
        self.instance = instance
        self.customers = (
            list(single_vehicle_customers)
            if single_vehicle_customers is not None
            else list(range(1, instance.n_customers + 1))
        )
        self.N_c = len(self.customers)
        self.d = instance.distance_matrix  # (N+1) x (N+1), depot is index 0

        # Map customer ID <-> subset index (0..N_c-1)
        self.cust_to_idx = {cust: idx for idx, cust in enumerate(self.customers)}
        self.idx_to_cust = {idx: cust for cust, idx in self.cust_to_idx.items()}

        # Upper bound on any feasible tour length, used to auto-calibrate A.
        self.max_tour_length = self._compute_max_tour_length()

    # ------------------------------------------------------------------ #
    # Variable helpers
    # ------------------------------------------------------------------ #
    def var_name(self, i: int, p: int) -> Var:
        """Variable key (customer subset index i, position p)."""
        assert 0 <= i < self.N_c, f"Customer index {i} out of range [0, {self.N_c - 1}]"
        assert 0 <= p < self.N_c, f"Position {p} out of range [0, {self.N_c - 1}]"
        return (i, p)

    def cust_id(self, i: int) -> int:
        """Customer ID (1-based) for subset index i."""
        return self.customers[i]

    # ------------------------------------------------------------------ #
    # QUBO construction
    # ------------------------------------------------------------------ #
    def _compute_max_tour_length(self) -> float:
        """Rigorous upper bound on any feasible single-vehicle tour length.

        Any tour has N_c customer-to-customer hops plus 2 depot hops, each
        bounded by the global maximum edge / depot edge. This is a safe
        (loose) upper bound, which is all that is needed for penalty
        calibration: A must be *strictly greater* than any feasible tour.
        """
        if self.N_c == 0:
            return 0.0
        max_edge = max(
            self.d[a][b]
            for a in range(len(self.d))
            for b in range(len(self.d))
            if a != b
        )
        max_depot_edge = max(
            max(self.d[0][c] for c in self.customers),
            max(self.d[c][0] for c in self.customers),
        )
        return self.N_c * max_edge + 2 * max_depot_edge

    def _auto_calibrate_A(self) -> float:
        """Smallest penalty weight strictly above any feasible tour length."""
        return self.max_tour_length + 1.0

    def build_qubo(
        self, A: Optional[float] = None
    ) -> Tuple[Dict[QKey, float], float]:
        """
        Build the exact single-vehicle TSP QUBO.

        E(x) = E_distance + A * E_onehot

        Args:
            A: Penalty weight for the one-hot constraints. If None, auto-
               calibrated to max_tour_length + 1 so no infeasible bitstring
               can ever beat a feasible tour.

        Returns:
            (Q, offset) where Q maps linear keys (i, p) and quadratic keys
            ((i, p), (j, q)) to coefficients, and offset is the constant.
        """
        if self.N_c == 0:
            return {}, 0.0

        if A is None:
            A = self._auto_calibrate_A()
        A = float(A)

        Q: Dict[QKey, float] = {}
        offset = 0.0

        def lin(i: int, p: int) -> float:
            return Q.get(self.var_name(i, p), 0.0)

        def set_lin(i: int, p: int, val: float) -> None:
            Q[self.var_name(i, p)] = val

        def add_quad(i1: int, p1: int, i2: int, p2: int, val: float) -> None:
            v1 = self.var_name(i1, p1)
            v2 = self.var_name(i2, p2)
            key = (v1, v2) if v1 <= v2 else (v2, v1)
            Q[key] = Q.get(key, 0.0) + val

        # ===== 1. DISTANCE OBJECTIVE =====
        # Depot (0) -> first customer at position 0
        for i in range(self.N_c):
            cust = self.cust_id(i)
            set_lin(i, 0, lin(i, 0) + self.d[0][cust])

        # Consecutive hops: position p -> position p+1
        for p in range(self.N_c - 1):
            for i in range(self.N_c):
                cust_i = self.cust_id(i)
                for j in range(self.N_c):
                    if i == j:
                        continue
                    cust_j = self.cust_id(j)
                    add_quad(i, p, j, p + 1, self.d[cust_i][cust_j])

        # Last customer (position N_c - 1) -> depot (0)
        for i in range(self.N_c):
            cust = self.cust_id(i)
            set_lin(i, self.N_c - 1, lin(i, self.N_c - 1) + self.d[cust][0])

        # ===== 2. ONE-HOT CONSTRAINTS =====
        # (a) Row: each customer i visited exactly once -> sum_p x_{i,p} = 1
        #     A * (sum_p x - 1)^2 = A * [sum_p x + 2 sum_{p<p'} x x - 2 sum_p x + 1]
        #                         = A * [-sum_p x + 2 sum_{p<p'} x x + 1]
        for i in range(self.N_c):
            for p in range(self.N_c):
                set_lin(i, p, lin(i, p) - A)
            for p1 in range(self.N_c):
                for p2 in range(p1 + 1, self.N_c):
                    add_quad(i, p1, i, p2, 2 * A)
            offset += A

        # (b) Column: each position p filled exactly once -> sum_i x_{i,p} = 1
        for p in range(self.N_c):
            for i in range(self.N_c):
                set_lin(i, p, lin(i, p) - A)
            for i1 in range(self.N_c):
                for i2 in range(i1 + 1, self.N_c):
                    add_quad(i1, p, i2, p, 2 * A)
            offset += A

        return Q, offset

    # ------------------------------------------------------------------ #
    # Decoding
    # ------------------------------------------------------------------ #
    def decode(self, bits: Dict[Var, int]) -> Optional[CVRPSolution]:
        """
        Strictly decode a bitstring into a CVRPSolution.

        Checks:
          1. Every row (customer) sums to exactly 1  (each customer visited once)
          2. Every column (position) sums to exactly 1  (each position filled)
          3. No stray bits beyond the N_c^2 variables

        If the bitstring is a valid permutation, builds the route
        ``depot -> customers in position order -> depot`` and validates it via
        :func:`q_route.env.validate_solution`.

        Args:
            bits: Mapping {(i, p): 0/1} for all N_c^2 variables.

        Returns:
            A feasible CVRPSolution, or None if the bitstring is invalid or
            infeasible.
        """
        if self.N_c == 0:
            return None

        # Gather all declared variables and check for stray / missing bits.
        all_vars = [self.var_name(i, p) for i in range(self.N_c) for p in range(self.N_c)]
        for var in all_vars:
            if var not in bits:
                return None  # Missing variable -> not a complete bitstring
            if bits[var] not in (0, 1):
                return None  # Non-binary value

        # Reject any stray keys not part of this builder's variables.
        declared = set(all_vars)
        for var in bits:
            if var not in declared:
                return None

        # (1) Row one-hot: each customer in exactly one position.
        for i in range(self.N_c):
            row_sum = sum(int(bits[self.var_name(i, p)]) for p in range(self.N_c))
            if row_sum != 1:
                return None

        # (2) Column one-hot: each position filled by exactly one customer.
        for p in range(self.N_c):
            col_sum = sum(int(bits[self.var_name(i, p)]) for i in range(self.N_c))
            if col_sum != 1:
                return None

        # Extract the route in position order.
        route_customers: List[int] = []
        for p in range(self.N_c):
            for i in range(self.N_c):
                if bits[self.var_name(i, p)] == 1:
                    route_customers.append(self.cust_id(i))
                    break

        # Build and validate via the shared environment validator.
        routes = [route_customers]  # routes exclude depot; validator adds it
        is_feasible, violations, total_distance, vehicle_loads = validate_solution(
            self.instance, routes
        )

        if not is_feasible:
            return None

        return CVRPSolution(
            solver_name="RouteQUBOBuilder",
            routes=routes,
            total_distance=total_distance,
            vehicle_loads=vehicle_loads,
            is_feasible=True,
            violations=[],
            metadata={"qubits": self.N_c * self.N_c, "n_customers": self.N_c},
        )

    # ------------------------------------------------------------------ #
    # Convenience: build + exact solve + decode
    # ------------------------------------------------------------------ #
    def solve(
        self, A: Optional[float] = None, top_k: int = 1
    ) -> Tuple[Optional[CVRPSolution], float, List[Tuple[Dict[Var, int], float]]]:
        """
        Build the QUBO, solve it exactly, and decode the ground state.

        Args:
            A: Penalty weight (auto-calibrated if None).
            top_k: Number of lowest-energy states to return.

        Returns:
            (best_solution, min_energy, top_k_states)
                best_solution: decoded CVRPSolution (None if ground state
                    is infeasible / invalid), min_energy, and the raw top-k
                    (bitstring_dict, energy) states.
        """
        Q, offset = self.build_qubo(A=A)
        solver = ExactQUBOSolver()
        all_vars = [self.var_name(i, p) for i in range(self.N_c) for p in range(self.N_c)]
        # Collect atomic variables referenced in Q (linear var or quadratic pair members).
        q_vars = set()
        for key in Q.keys():
            if isinstance(key[0], tuple):  # quadratic ((i,p),(j,q))
                q_vars.add(key[0])
                q_vars.add(key[1])
            else:
                q_vars.add(key)
        var_order = sorted(set(all_vars) | q_vars)
        best_bits, min_energy, top_states = solver.solve_exact(
            Q, offset=offset, var_order=var_order, top_k=top_k
        )
        solution = self.decode(best_bits)
        return solution, min_energy, top_states
