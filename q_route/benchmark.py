"""
q_route.benchmark: Comprehensive benchmarking of classical CVRP solvers

Runs:
  - Baseline (original 5-customer scenario)
  - Random instances: N ∈ {3, 4, 5, 10, 15, 20}
  - 3 seeds per size
  - All 4 classical solvers (Random, NN, BruteForce if N <= 8, ORTools)

Output:
  - results/classical_benchmarks.csv with metrics per solver/instance/seed
  - Runtime, feasibility, distance, optimality gap (vs best), vehicle loads
"""

import csv
import time
from pathlib import Path
from typing import List, Dict, Any
import numpy as np

from q_route.env import CVRPInstance, CVRPGenerator
from q_route.solvers import (
    RandomFeasibleSolver,
    NearestNeighborSolver,
    BruteForceSolver,
    ORToolsCVRPSolver,
)


def run_benchmark(output_dir: str = "results") -> None:
    """
    Run full benchmark suite: baseline + random instances at multiple scales.

    Args:
        output_dir: Directory to save results CSV
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    csv_path = output_path / "classical_benchmarks.csv"

    # Initialize CSV with header
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "instance_name",
                "n_customers",
                "num_vehicles",
                "vehicle_capacity",
                "seed",
                "solver",
                "is_feasible",
                "total_distance",
                "runtime_ms",
                "vehicle_loads",
                "optimality_gap",
            ],
        )
        writer.writeheader()

    # Scenario configurations
    scenarios = [
        ("baseline", None, None, None, 42),  # Original 5-customer
        ("random_uniform", 3, 2, 350, [42, 123, 456]),
        ("random_uniform", 4, 2, 350, [42, 123, 456]),
        ("random_uniform", 5, 2, 350, [42, 123, 456]),
        ("random_uniform", 10, 3, 350, [42, 123, 456]),
        ("random_uniform", 15, 3, 350, [42, 123, 456]),
        ("random_uniform", 20, 4, 350, [42, 123, 456]),
    ]

    all_results = []

    for scenario_type, n_cust, num_veh, cap, seeds_or_seed in scenarios:
        if scenario_type == "baseline":
            seeds = [42]
            instance = CVRPGenerator.from_original_baseline(seed=42)
        else:
            seeds = seeds_or_seed if isinstance(seeds_or_seed, list) else [seeds_or_seed]
            instance = None

        for seed in seeds:
            if scenario_type != "baseline":
                instance = CVRPGenerator.generate_random(
                    n_customers=n_cust,
                    num_vehicles=num_veh,
                    vehicle_capacity=cap,
                    distribution="uniform",
                    seed=seed,
                )

            print(f"Running {instance.name} (seed={seed})...")

            # Run all solvers
            solver_results = run_instance(instance)

            # Compute optimality gap (relative to best feasible solution)
            best_distance = compute_best_distance(solver_results)
            for result in solver_results:
                if result["is_feasible"] and best_distance > 0:
                    result["optimality_gap"] = (
                        (result["total_distance"] - best_distance) / best_distance
                    )
                else:
                    result["optimality_gap"] = None if result["is_feasible"] else None

            all_results.extend(solver_results)

    # Write all results to CSV
    with open(csv_path, "a", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "instance_name",
                "n_customers",
                "num_vehicles",
                "vehicle_capacity",
                "seed",
                "solver",
                "is_feasible",
                "total_distance",
                "runtime_ms",
                "vehicle_loads",
                "optimality_gap",
            ],
        )
        for result in all_results:
            writer.writerow(result)

    print(f"\nBenchmark complete. Results saved to {csv_path}")

    # Print summary statistics
    print_summary(all_results)


def run_instance(instance: CVRPInstance) -> List[Dict[str, Any]]:
    """
    Run all available solvers on a single instance.

    Returns:
        List of result dicts (one per solver)
    """
    solvers = [
        RandomFeasibleSolver(max_attempts=1000, seed=42),
        NearestNeighborSolver(seed=42),
        ORToolsCVRPSolver(time_limit_ms=5000, log_search=False),
    ]

    # Add BruteForce only for small instances
    if instance.n_customers <= 8:
        solvers.append(BruteForceSolver(max_customers=8))

    results = []
    for solver in solvers:
        try:
            solution = solver.solve(instance)
            results.append({
                "instance_name": instance.name,
                "n_customers": instance.n_customers,
                "num_vehicles": instance.num_vehicles,
                "vehicle_capacity": instance.vehicle_capacity,
                "seed": instance.seed,
                "solver": solver.name,
                "is_feasible": solution.is_feasible,
                "total_distance": solution.total_distance,
                "runtime_ms": solution.runtime_ms,
                "vehicle_loads": str(solution.vehicle_loads),
                "optimality_gap": None,
            })
        except Exception as e:
            print(f"  Warning: {solver.name} failed on {instance.name}: {e}")
            results.append({
                "instance_name": instance.name,
                "n_customers": instance.n_customers,
                "num_vehicles": instance.num_vehicles,
                "vehicle_capacity": instance.vehicle_capacity,
                "seed": instance.seed,
                "solver": solver.name,
                "is_feasible": False,
                "total_distance": None,
                "runtime_ms": None,
                "vehicle_loads": None,
                "optimality_gap": None,
            })

    return results


def compute_best_distance(results: List[Dict[str, Any]]) -> float:
    """
    Compute best feasible distance across all solver results.

    Returns:
        Minimum distance if any feasible solution exists, else 0.0
    """
    feasible_distances = [
        r["total_distance"]
        for r in results
        if r["is_feasible"] and r["total_distance"] is not None
    ]
    return min(feasible_distances) if feasible_distances else 0.0


def print_summary(results: List[Dict[str, Any]]) -> None:
    """
    Print a human-readable summary of benchmark results.
    """
    print("\n" + "=" * 80)
    print("BENCHMARK SUMMARY")
    print("=" * 80)

    # Group by solver
    by_solver = {}
    for r in results:
        solver = r["solver"]
        if solver not in by_solver:
            by_solver[solver] = []
        by_solver[solver].append(r)

    for solver, solver_results in sorted(by_solver.items()):
        print(f"\n{solver}:")
        feasible_count = sum(1 for r in solver_results if r["is_feasible"])
        total_count = len(solver_results)
        print(f"  Feasible: {feasible_count}/{total_count}")

        if feasible_count > 0:
            feasible_results = [r for r in solver_results if r["is_feasible"]]
            avg_distance = np.mean([r["total_distance"] for r in feasible_results])
            avg_runtime = np.mean([r["runtime_ms"] for r in feasible_results if r["runtime_ms"]])
            print(f"  Avg Distance: {avg_distance:.2f}")
            print(f"  Avg Runtime: {avg_runtime:.2f} ms")


if __name__ == "__main__":
    run_benchmark()
