"""
tests/test_qubo: Comprehensive verification of the rebuilt Milestone 2 QUBO module.

Covers (per spec):
  1. RouteQUBOBuilder exact ground state matches BruteForceSolver optimal
     distance (within 1e-6) on random single-vehicle instances for N_c = 2, 3, 4
     (up to 16 qubits), and each result passes validate_solution().
  2. Every infeasible bitstring has strictly higher energy than the optimal
     feasible route (ground state is the unique feasible optimum).
  3. CapacityClusterQUBOBuilder exact ground state satisfies d_k <= Q, gives
     zero capacity penalty to valid underloaded/empty trucks, and strictly
     penalizes overloaded assignments.
  4. qubo_to_ising matches QUBO energy across all 2^n bitstrings on small
     instances (max error < 1e-9).

Zero new dependencies: pure NumPy + q_route.env / q_route.solvers.classical.
"""

import numpy as np
import pytest

from q_route.env import (
    CVRPInstance,
    CVRPGenerator,
    Customer,
    Depot,
    validate_solution,
)
from q_route.qubo import (
    CapacityClusterQUBOBuilder,
    ExactQUBOSolver,
    RouteQUBOBuilder,
    evaluate_ising,
    qubo_to_ising,
    x_to_z,
)
from q_route.qubo.ising import qubo_energy
from q_route.solvers import BruteForceSolver

# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _single_vehicle_instance(n_customers: int, seed: int, capacity: int = 350):
    """Random single-vehicle (num_vehicles=1) CVRP instance."""
    return CVRPGenerator.generate_random(
        n_customers=n_customers,
        num_vehicles=1,
        vehicle_capacity=capacity,
        distribution="uniform",
        seed=seed,
    )


def _bruteforce_optimal_distance(instance) -> float:
    """Optimal single-vehicle TSP distance via BruteForceSolver (num_vehicles=1)."""
    sol = BruteForceSolver(max_customers=8).solve(instance)
    assert sol.is_feasible, f"BruteForce infeasible on {instance.name}"
    return float(sol.total_distance)


# --------------------------------------------------------------------------- #
# Test 1: RouteQUBOBuilder ground state == BruteForce optimal
# --------------------------------------------------------------------------- #
class TestRouteQUBOOptimality:
    """RouteQUBOBuilder exact ground state vs BruteForceSolver."""

    @pytest.mark.parametrize("n_customers", [2, 3, 4])
    @pytest.mark.parametrize("seed", [42, 123, 2024])
    def test_ground_state_matches_bruteforce(self, n_customers, seed):
        instance = _single_vehicle_instance(n_customers, seed)
        builder = RouteQUBOBuilder(instance)
        solution, min_energy, _ = builder.solve()

        assert solution is not None, (
            f"RouteQUBOBuilder returned None for N_c={n_customers} seed={seed}"
        )
        assert solution.is_feasible
        assert solution.total_distance > 0

        optimal = _bruteforce_optimal_distance(instance)
        assert abs(solution.total_distance - optimal) <= 1e-6, (
            f"N_c={n_customers} seed={seed}: QUBO {solution.total_distance:.6f} "
            f"!= BruteForce optimal {optimal:.6f}"
        )

        # validate_solution already passed inside decode; re-assert explicitly.
        ok, violations, _, _ = validate_solution(instance, solution.routes)
        assert ok, f"Solution failed validate_solution: {violations}"

    def test_reported_qubit_counts(self):
        """Exact qubit counts tested: N_c=2->4, N_c=3->9, N_c=4->16."""
        expected = {2: 4, 3: 9, 4: 16}
        for n_customers, n_qubits in expected.items():
            instance = _single_vehicle_instance(n_customers, 42)
            builder = RouteQUBOBuilder(instance)
            assert builder.N_c * builder.N_c == n_qubits, (
                f"N_c={n_customers} should use {n_qubits} qubits, "
                f"got {builder.N_c * builder.N_c}"
            )

    def test_all_infeasible_strictly_higher_energy(self):
        """Every infeasible bitstring has energy strictly above the feasible optimum."""
        for n_customers in [2, 3]:
            instance = _single_vehicle_instance(n_customers, 7)
            builder = RouteQUBOBuilder(instance)
            Q, offset = builder.build_qubo()

            n_vars = builder.N_c * builder.N_c
            all_vars = sorted(
                {builder.var_name(i, p) for i in range(builder.N_c) for p in range(builder.N_c)}
            )

            solver = ExactQUBOSolver()
            best_bits, min_energy, top_states = solver.solve_exact(
                Q, offset=offset, var_order=all_vars, top_k=2 ** n_vars
            )

            feasible_energies = []
            infeasible_energies = []
            for bits_dict, energy in top_states:
                sol = builder.decode(bits_dict)
                if sol is None:
                    infeasible_energies.append(energy)
                else:
                    feasible_energies.append(energy)

            assert feasible_energies, "No feasible bitstring found"
            best_feasible = min(feasible_energies)
            assert abs(best_feasible - min_energy) <= 1e-9, (
                "Ground state should be the best feasible energy"
            )
            for e in infeasible_energies:
                assert e > best_feasible + 1e-9, (
                    f"Infeasible bitstring energy {e} not strictly above "
                    f"feasible optimum {best_feasible}"
                )


# --------------------------------------------------------------------------- #
# Test 2: CapacityClusterQUBOBuilder capacity feasibility
# --------------------------------------------------------------------------- #
class TestCapacityClusterQUBO:
    """CapacityClusterQUBOBuilder: exact capacity feasibility + penalties."""

    # ------------------------------------------------------------------ #
    # Fixtures: hand-crafted, provably-feasible instances
    # ------------------------------------------------------------------ #
    @staticmethod
    def _feasible_instance():
        """3 customers, demand 30 each, capacity 100, 2 vehicles.

        Feasible: e.g. vehicle 0 takes {1,3} (load 60), vehicle 1 takes {2}
        (load 30). Total demand 90 <= 2*100.
        """
        depot = Depot(x=0.0, y=0.0)
        customers = [
            Customer(id=1, x=1.0, y=1.0, demand=30),
            Customer(id=2, x=2.0, y=0.0, demand=30),
            Customer(id=3, x=0.0, y=2.0, demand=30),
        ]
        return CVRPInstance(
            name="cluster_feasible",
            depot=depot,
            customers=customers,
            num_vehicles=2,
            vehicle_capacity=100,
            seed=42,
        )

    @staticmethod
    def _overloadable_instance():
        """3 customers, demand 60 each, capacity 100, 2 vehicles.

        Putting all 3 on one vehicle = load 180 > 100 (overload). Used only
        for overload-penalty checks, not ground-state feasibility.
        """
        depot = Depot(x=0.0, y=0.0)
        customers = [
            Customer(id=1, x=1.0, y=1.0, demand=60),
            Customer(id=2, x=2.0, y=0.0, demand=60),
            Customer(id=3, x=0.0, y=2.0, demand=60),
        ]
        return CVRPInstance(
            name="cluster_overloadable",
            depot=depot,
            customers=customers,
            num_vehicles=2,
            vehicle_capacity=100,
            seed=42,
        )

    @staticmethod
    def _capacity_penalty(builder, bits) -> float:
        """Compute the capacity-penalty contribution of a bitstring."""
        penalty = 0.0
        for k in builder.vehicle_ids:
            load_scaled = sum(
                builder.scaled_q[i]
                for i in builder.customer_ids
                if bits[builder.y_var(i, k)] == 1
            )
            slack = sum(
                (1 << b) * bits[builder.s_var(k, b)]
                for b in range(builder.num_slack_bits)
            )
            penalty += builder.C * (load_scaled + slack - builder.scaled_Q) ** 2
        return penalty

    # ------------------------------------------------------------------ #
    # Tests
    # ------------------------------------------------------------------ #
    def test_ground_state_respects_capacity(self):
        """Exact ground state satisfies d_k <= Q for every vehicle."""
        instance = self._feasible_instance()
        builder = CapacityClusterQUBOBuilder(instance)
        solution, min_energy, _ = builder.solve(top_k=1)

        assert solution is not None, (
            f"Cluster QUBO ground state must be feasible on {instance.name}"
        )
        assert solution.is_feasible
        for load in solution.vehicle_loads:
            assert load <= instance.vehicle_capacity, (
                f"Vehicle load {load} exceeds capacity {instance.vehicle_capacity}"
            )

    def test_unused_vehicle_zero_penalty(self):
        """A feasible underloaded assignment (empty other vehicle) has zero capacity penalty."""
        instance = self._feasible_instance()
        builder = CapacityClusterQUBOBuilder(instance)
        Q, offset = builder.build_qubo()

        # All customers on vehicle 0 (load 90 <= 100), vehicle 1 empty (load 0).
        # Slack per vehicle = Q - load, encoded in binary slack bits.
        bits = {}
        for i in builder.customer_ids:
            for k in builder.vehicle_ids:
                bits[builder.y_var(i, k)] = 1 if k == 0 else 0
        for k in builder.vehicle_ids:
            load = sum(builder.q[i] for i in builder.customer_ids if bits[builder.y_var(i, k)] == 1)
            slack_needed = instance.vehicle_capacity - load  # == scaled_Q - load_scaled
            for b in range(builder.num_slack_bits):
                bits[builder.s_var(k, b)] = (slack_needed // builder.gcd >> b) & 1

        penalty = self._capacity_penalty(builder, bits)
        assert penalty == 0.0, (
            f"Feasible underloaded/empty assignment should have zero capacity "
            f"penalty, got {penalty}"
        )

    def test_overloaded_assignment_strictly_penalized(self):
        """An overloaded vehicle assignment has strictly positive capacity penalty."""
        instance = self._overloadable_instance()
        builder = CapacityClusterQUBOBuilder(instance)
        Q, offset = builder.build_qubo()

        # All customers on vehicle 0 (load 180 > 100 -> overload), none on vehicle 1.
        bits = {}
        for i in builder.customer_ids:
            for k in builder.vehicle_ids:
                bits[builder.y_var(i, k)] = 1 if k == 0 else 0
        # Slack = 0 (minimum slack) -> maximum positive capacity penalty.
        for k in builder.vehicle_ids:
            for b in range(builder.num_slack_bits):
                bits[builder.s_var(k, b)] = 0

        penalty = self._capacity_penalty(builder, bits)
        assert penalty > 0, (
            "Overloaded assignment must incur a strictly positive capacity penalty"
        )

    def test_decode_rejects_overload(self):
        """decode() returns None for an overloaded assignment."""
        instance = self._overloadable_instance()
        builder = CapacityClusterQUBOBuilder(instance)

        bits = {}
        for i in builder.customer_ids:
            for k in builder.vehicle_ids:
                bits[builder.y_var(i, k)] = 1 if k == 0 else 0
        for k in builder.vehicle_ids:
            for b in range(builder.num_slack_bits):
                bits[builder.s_var(k, b)] = 0

        assert builder.decode(bits) is None, "Overloaded assignment must be rejected by decode"


# --------------------------------------------------------------------------- #
# Test 3: QUBO <-> Ising energy equivalence
# --------------------------------------------------------------------------- #
class TestQUBOToIsing:
    """qubo_to_ising must preserve energy exactly across all bitstrings."""

    def _tiny_qubo(self):
        """A small synthetic QUBO with linear, quadratic, and offset terms."""
        Q = {
            (0,): 1.5,
            (1,): -2.0,
            (2,): 0.5,
            ((0,), (1,)): 3.0,
            ((1,), (2,)): -1.0,
            ((0,), (2,)): 0.75,
        }
        offset = 4.0
        return Q, offset

    def test_energy_matches_across_all_bitstrings(self):
        Q, offset = self._tiny_qubo()
        h, J, ising_offset = qubo_to_ising(Q, offset)

        # Dense qubit index per variable (must match qubo_to_ising's sorted order).
        all_vars = sorted({v for k in Q for v in (k if isinstance(k[0], tuple) else (k,))})
        var_to_idx = {v: i for i, v in enumerate(all_vars)}

        max_error = 0.0
        n_vars = len(all_vars)
        for idx in range(1 << n_vars):
            x = {all_vars[i]: (idx >> i) & 1 for i in range(n_vars)}
            z = x_to_z(x, var_to_idx)
            e_qubo = qubo_energy(Q, offset, x)
            e_ising = evaluate_ising(h, J, ising_offset, z)
            max_error = max(max_error, abs(e_qubo - e_ising))

        assert max_error < 1e-9, f"QUBO/Ising energy mismatch: max error {max_error:.3e}"

    def test_route_qubo_ising_matches(self):
        """Ising conversion matches QUBO energy on a real RouteQUBO instance (N_c=2)."""
        instance = _single_vehicle_instance(2, 42)
        builder = RouteQUBOBuilder(instance)
        Q, offset = builder.build_qubo()
        h, J, ising_offset = qubo_to_ising(Q, offset)

        # Map (i,p) var-tuples to dense qubit indices 0..N_c^2-1 (sorted order).
        all_vars = sorted({v for k in Q for v in (k if isinstance(k[0], tuple) else (k,))})
        var_to_idx = {v: i for i, v in enumerate(all_vars)}

        max_error = 0.0
        n_vars = len(all_vars)
        for idx in range(1 << n_vars):
            bits = {all_vars[i]: (idx >> i) & 1 for i in range(n_vars)}
            z = x_to_z(bits, var_to_idx)
            e_qubo = qubo_energy(Q, offset, bits)
            e_ising = evaluate_ising(h, J, ising_offset, z)
            max_error = max(max_error, abs(e_qubo - e_ising))

        assert max_error < 1e-9, f"RouteQUBO Ising mismatch: max error {max_error:.3e}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
