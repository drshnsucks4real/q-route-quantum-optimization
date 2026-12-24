"""
q_route.qubo.cluster_qubo: Capacity-constrained customer clustering QUBO builder

Assigns customers ``1..N`` to vehicles ``0..M-1`` via binary variables::

    y_{i,k} in {0, 1}  = 1 if customer i is assigned to vehicle k

plus binary-encoded slack bits per vehicle to turn the inequality capacity
constraint ``load_k <= Q`` into an exact equality::

    sum_i q_i * y_{i,k} + slack_k == Q

where ``slack_k`` is encoded in binary (auto-scaled by the GCD of all demands
and capacity to minimize slack qubits).

Energy::

    E(y, s) = B * E_assignment + C * E_capacity + w * E_proximity

* E_assignment: each customer assigned to exactly one vehicle
  ``sum_i (sum_k y_{i,k} - 1)^2``
* E_capacity: per vehicle, ``(sum_i scaled_q_i * y_{i,k} + slack_k - scaled_Q)^2``
  with slack_k = sum_b 2^b * s_{k,b}
* E_proximity: customer-to-depot and pairwise same-vehicle distance clustering

The strict decoder verifies exact feasibility (``d_k <= Q`` for every vehicle,
unused vehicles allowed with zero penalty) and rejects overloaded assignments.
"""

from __future__ import annotations

from functools import reduce
from math import gcd
from typing import Dict, List, Optional, Tuple, Union

import numpy as np

from q_route.env import CVRPInstance, CVRPSolution, validate_solution
from q_route.qubo.exact_solver import ExactQUBOSolver

# QUBO variable keys:
#   assignment: ('y', customer_id, vehicle_id)
#   slack:      ('s', vehicle_id, bit_index)
Var = Tuple
QKey = Union[Var, Tuple[Var, Var]]


def _gcd_list(values: List[int]) -> int:
    """GCD of a non-empty list of ints; returns 0 for an empty list."""
    if not values:
        return 0
    return reduce(gcd, values)


class CapacityClusterQUBOBuilder:
    """
    Builds a QUBO that clusters customers into capacity-feasible vehicle groups.

    Args:
        instance: CVRPInstance with demands, distance matrix, capacity.
        num_vehicles: Number of vehicles M. Defaults to instance.num_vehicles.
        assignment_weight: Penalty weight B for the one-assignment constraint.
            Auto-calibrated if None.
        capacity_weight: Penalty weight C for the capacity constraint.
            Auto-calibrated if None.
        proximity_weight: Weight w for the distance-proximity objective.
    """

    def __init__(
        self,
        instance: CVRPInstance,
        num_vehicles: Optional[int] = None,
        assignment_weight: Optional[float] = None,
        capacity_weight: Optional[float] = None,
        proximity_weight: float = 1.0,
    ):
        self.instance = instance
        self.N = instance.n_customers
        self.M = num_vehicles if num_vehicles is not None else instance.num_vehicles
        self.Q = int(instance.vehicle_capacity)
        self.d = instance.distance_matrix  # (N+1) x (N+1), depot is index 0
        self.customer_ids = list(range(1, self.N + 1))
        self.vehicle_ids = list(range(self.M))

        # Demands (1-based customer id -> demand)
        self.q = {cust.id: int(cust.demand) for cust in instance.customers}

        # Auto-scale demands & capacity by their GCD to minimize slack qubits.
        all_values = [self.Q] + [self.q[c] for c in self.customer_ids]
        g = _gcd_list(all_values)
        self.gcd = g if g > 0 else 1
        self.scaled_Q = self.Q // self.gcd
        self.scaled_q = {c: self.q[c] // self.gcd for c in self.customer_ids}

        # Slack bits per vehicle: encode slack_k in [0, scaled_Q] in binary.
        self.num_slack_bits = self._slack_bit_count(self.scaled_Q)

        # Penalty weights (auto-calibrated if not provided).
        self.B = (
            float(assignment_weight)
            if assignment_weight is not None
            else self._auto_calibrate_B()
        )
        self.C = (
            float(capacity_weight)
            if capacity_weight is not None
            else self._auto_calibrate_C()
        )
        self.w = float(proximity_weight)

    # ------------------------------------------------------------------ #
    # Calibration helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _slack_bit_count(scaled_Q: int) -> int:
        """Number of binary slack bits needed to represent values in [0, scaled_Q]."""
        if scaled_Q <= 0:
            return 0
        bits = 0
        while (1 << bits) <= scaled_Q:
            bits += 1
        return bits

    def _max_proximity_range(self) -> float:
        """Upper bound on the proximity objective magnitude (for weight calibration)."""
        max_depot = max((self.d[0][c] for c in self.customer_ids), default=0.0)
        max_pair = max(
            (self.d[a][b] for a in self.customer_ids for b in self.customer_ids if a < b),
            default=0.0,
        )
        return self.N * max_depot + (self.N * (self.N - 1) // 2) * max_pair

    def _auto_calibrate_B(self) -> float:
        return 10.0 * (self.N * max(self.scaled_q.values(), default=0) + self.scaled_Q + 1.0)

    def _auto_calibrate_C(self) -> float:
        return 10.0 * (self.N * max(self.scaled_q.values(), default=0) + self.scaled_Q + 1.0)

    # ------------------------------------------------------------------ #
    # Variable keys
    # ------------------------------------------------------------------ #
    def y_var(self, customer_id: int, vehicle_id: int) -> Var:
        return ("y", int(customer_id), int(vehicle_id))

    def s_var(self, vehicle_id: int, bit: int) -> Var:
        return ("s", int(vehicle_id), int(bit))

    # ------------------------------------------------------------------ #
    # QUBO construction
    # ------------------------------------------------------------------ #
    def build_qubo(self) -> Tuple[Dict[QKey, float], float]:
        """
        Build the clustering QUBO.

        Returns:
            (Q, offset) with linear keys ('y', i, k) / ('s', k, b) and
            quadratic keys pairing two such var-tuples.
        """
        Q: Dict[QKey, float] = {}
        offset = 0.0

        B = self.B
        C = self.C
        w = self.w

        def add_lin(var: Var, val: float) -> None:
            Q[var] = Q.get(var, 0.0) + val

        def add_quad(v1: Var, v2: Var, val: float) -> None:
            key = (v1, v2) if v1 <= v2 else (v2, v1)
            Q[key] = Q.get(key, 0.0) + val

        # ===== 1. ASSIGNMENT PENALTY =====
        # B * sum_i (sum_k y_{i,k} - 1)^2
        #   = B * sum_i [ -sum_k y_{i,k} + 2*sum_{k<k'} y_{i,k} y_{i,k'} + 1 ]
        for i in self.customer_ids:
            for k in self.vehicle_ids:
                add_lin(self.y_var(i, k), -B)
            for k1 in range(self.M):
                for k2 in range(k1 + 1, self.M):
                    add_quad(
                        self.y_var(i, k1),
                        self.y_var(i, k2),
                        2 * B,
                    )
            offset += B

        # ===== 2. CAPACITY PENALTY (exact inequality via slack) =====
        # C * sum_k (sum_i scaled_q_i * y_{i,k} + slack_k - scaled_Q)^2
        # slack_k = sum_b 2^b * s_{k,b}
        for k in self.vehicle_ids:
            # L_k = sum_i scaled_q_i * y_{i,k}
            # S_k = sum_b 2^b * s_{k,b}
            # (L + S - scaled_Q)^2 expansion:
            #   L^2 + S^2 + scaled_Q^2 + 2LS - 2*scaled_Q*L - 2*scaled_Q*S

            # L^2: linear scaled_q_i^2 * y_{i,k} + 2*scaled_q_i*scaled_q_j * y_i y_j (i<j)
            for i in self.customer_ids:
                qi = self.scaled_q[i]
                add_lin(self.y_var(i, k), C * (qi * qi))
            for a in range(len(self.customer_ids)):
                ia = self.customer_ids[a]
                qa = self.scaled_q[ia]
                for b in range(a + 1, len(self.customer_ids)):
                    ib = self.customer_ids[b]
                    qb = self.scaled_q[ib]
                    add_quad(
                        self.y_var(ia, k),
                        self.y_var(ib, k),
                        C * 2 * qa * qb,
                    )

            # S^2: linear 2^{2b} * s_{k,b} + 2*2^{b+b'} * s_b s_b' (b<b')
            for bit in range(self.num_slack_bits):
                w_b = 1 << bit  # 2^b
                add_lin(self.s_var(k, bit), C * (w_b * w_b))
            for b1 in range(self.num_slack_bits):
                w1 = 1 << b1
                for b2 in range(b1 + 1, self.num_slack_bits):
                    w2 = 1 << b2
                    add_quad(
                        self.s_var(k, b1),
                        self.s_var(k, b2),
                        C * 2 * w1 * w2,
                    )

            # 2 * L * S: 2 * scaled_q_i * 2^b * y_{i,k} * s_{k,b}
            for i in self.customer_ids:
                qi = self.scaled_q[i]
                for bit in range(self.num_slack_bits):
                    w_b = 1 << bit
                    add_quad(
                        self.y_var(i, k),
                        self.s_var(k, bit),
                        C * 2 * qi * w_b,
                    )

            # -2 * scaled_Q * L: -2 * scaled_Q * scaled_q_i * y_{i,k}
            for i in self.customer_ids:
                qi = self.scaled_q[i]
                add_lin(self.y_var(i, k), -2 * C * self.scaled_Q * qi)

            # -2 * scaled_Q * S: -2 * scaled_Q * 2^b * s_{k,b}
            for bit in range(self.num_slack_bits):
                w_b = 1 << bit
                add_lin(self.s_var(k, bit), -2 * C * self.scaled_Q * w_b)

            # + scaled_Q^2 offset per vehicle
            offset += C * (self.scaled_Q * self.scaled_Q)

        # ===== 3. PROXIMITY OBJECTIVE =====
        # Customer-to-depot (linear in y) + pairwise same-vehicle distance (quadratic).
        for i in self.customer_ids:
            for k in self.vehicle_ids:
                add_lin(self.y_var(i, k), w * self.d[0][i])
        for a in range(len(self.customer_ids)):
            ia = self.customer_ids[a]
            for b in range(a + 1, len(self.customer_ids)):
                ib = self.customer_ids[b]
                dij = self.d[ia][ib]
                for k in self.vehicle_ids:
                    add_quad(
                        self.y_var(ia, k),
                        self.y_var(ib, k),
                        w * dij,
                    )

        return Q, offset

    # ------------------------------------------------------------------ #
    # Decoding
    # ------------------------------------------------------------------ #
    def decode(self, bits: Dict[Var, int]) -> Optional[CVRPSolution]:
        """
        Strictly decode a bitstring into a feasible CVRPSolution.

        Checks:
          1. Every customer assigned to exactly one vehicle.
          2. Every vehicle load ``d_k <= Q`` (unused vehicles allowed, zero
             load -> zero penalty).
          3. No stray / missing bits.

        Overloaded assignments (any vehicle with load > Q) are rejected.
        Valid underloaded/empty trucks incur zero capacity penalty.

        Args:
            bits: Mapping var -> 0/1 for all y and s variables.

        Returns:
            A feasible CVRPSolution (routes grouped by vehicle), or None if
            invalid or infeasible.
        """
        declared: List[Var] = []
        for i in self.customer_ids:
            for k in self.vehicle_ids:
                declared.append(self.y_var(i, k))
        for k in self.vehicle_ids:
            for bit in range(self.num_slack_bits):
                declared.append(self.s_var(k, bit))
        declared_set = set(declared)

        # No missing or stray bits; all values binary.
        for var in declared:
            if var not in bits or bits[var] not in (0, 1):
                return None
        for var in bits:
            if var not in declared_set or bits[var] not in (0, 1):
                return None

        # Assignment: each customer -> exactly one vehicle.
        assignment: Dict[int, List[int]] = {k: [] for k in self.vehicle_ids}
        for i in self.customer_ids:
            chosen = [
                k for k in self.vehicle_ids if int(bits[self.y_var(i, k)]) == 1
            ]
            if len(chosen) != 1:
                return None  # customer unassigned or double-assigned
            assignment[chosen[0]].append(i)

        # Capacity: d_k <= Q for every vehicle; unused vehicles allowed.
        routes: List[List[int]] = []
        for k in self.vehicle_ids:
            route = sorted(assignment[k])
            load = sum(self.q[c] for c in route)
            if load > self.Q:
                return None  # overloaded -> infeasible
            routes.append(route)

        # Validate via the shared environment validator (covers coverage +
        # capacity) and compute distance / loads.
        is_feasible, violations, total_distance, vehicle_loads = validate_solution(
            self.instance, routes
        )
        if not is_feasible:
            return None

        return CVRPSolution(
            solver_name="CapacityClusterQUBOBuilder",
            routes=routes,
            total_distance=total_distance,
            vehicle_loads=vehicle_loads,
            is_feasible=True,
            violations=[],
            metadata={
                "qubits": len(declared),
                "n_customers": self.N,
                "num_vehicles": self.M,
                "capacity": self.Q,
                "gcd": self.gcd,
                "slack_bits_per_vehicle": self.num_slack_bits,
            },
        )

    # ------------------------------------------------------------------ #
    # Convenience: build + exact solve + decode
    # ------------------------------------------------------------------ #
    def solve(self, top_k: int = 1):
        """
        Build the QUBO, solve it exactly, and decode the ground state.

        Returns:
            (best_solution, min_energy, top_k_states)
        """
        Q, offset = self.build_qubo()
        solver = ExactQUBOSolver()
        all_vars = [
            self.y_var(i, k) for i in self.customer_ids for k in self.vehicle_ids
        ] + [self.s_var(k, bit) for k in self.vehicle_ids for bit in range(self.num_slack_bits)]
        best_bits, min_energy, top_states = solver.solve_exact(
            Q, offset=offset, var_order=sorted(set(all_vars)), top_k=top_k
        )
        solution = self.decode(best_bits)
        return solution, min_energy, top_states
