"""Run a small QAOA routing experiment on the local Qiskit Aer simulator.

From the repository root:
    python examples/run_qaoa.py
"""
from __future__ import annotations

import argparse

from q_route.env import Customer, Depot, CVRPInstance
from q_route.quantum.qaoa import QAOAConfig, QAOASolver
from q_route.solvers.classical import NearestNeighborSolver
from q_route.qubo.route_qubo import RouteQUBOBuilder


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Q-Route QAOA demo")
    parser.add_argument("--reps", type=int, default=1, help="QAOA depth")
    parser.add_argument("--shots", type=int, default=512, help="Measurement shots")
    parser.add_argument("--maxiter", type=int, default=40, help="Optimizer iterations")
    parser.add_argument("--optimizer", choices=["COBYLA", "SPSA"], default="COBYLA")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    # Small, single-vehicle CVRP/TSP instance to keep simulator runtime low.
    instance = CVRPInstance(
        name="qaoa_demo",
        depot=Depot(0.0, 0.0),
        customers=[
            Customer(1, 1.0, 0.0, 2),
            Customer(2, 0.0, 2.0, 2),
            Customer(3, 3.0, 2.0, 2),
        ],
        num_vehicles=1,
        vehicle_capacity=8,
        seed=args.seed,
    )

    classical = NearestNeighborSolver().solve(instance)
    print("=== Classical nearest-neighbour baseline ===")
    print(f"Feasible: {classical.is_feasible}")
    print(f"Route: {classical.routes}")
    print(f"Distance: {classical.total_distance:.3f}")
    print()

    builder = RouteQUBOBuilder(instance)
    config = QAOAConfig(
        reps=args.reps,
        shots=args.shots,
        maxiter=args.maxiter,
        optimizer=args.optimizer,
        seed=args.seed,
    )
    result = QAOASolver(config).solve_route(
        builder, capacity=instance.vehicle_capacity
    )

    print("=== QAOA / Qiskit Aer ===")
    print(f"Qubits: {result.metadata.get('num_qubits', instance.n_customers ** 2)}")
    print(f"Optimizer: {args.optimizer}")
    print(f"Runtime: {result.runtime_ms:.1f} ms")
    print(f"Best QUBO energy: {result.best_energy:.6f}")
    print(f"Feasible sample rate: {result.metadata['feasible_sample_rate']:.1%}")
    print(f"Feasible route: {result.metadata['feasible_route']}")
    print()
    if result.metadata["feasible_route"] is None:
        print("No feasible route was measured in this run.")
        print("Try increasing --shots or --maxiter.")
    else:
        print("A feasible measured route was found.")
        print("Compare route quality with the classical baseline; this demo")
        print("does not establish quantum advantage or optimality.")


if __name__ == "__main__":
    main()
