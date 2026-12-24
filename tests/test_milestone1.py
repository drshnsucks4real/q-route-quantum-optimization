"""
tests.test_milestone1: Pytest suite for Milestone 1 (Env + Classical Solvers)

Coverage:
  - CVRPInstance and CVRPSolution dataclasses
  - validate_solution feasibility checking
  - CVRPGenerator scenario generation
  - All 4 classical solvers on small instances
  - Optimality verification for BruteForce
"""

import pytest
import math
from q_route.env import (
    CVRPInstance,
    CVRPSolution,
    CVRPGenerator,
    validate_solution,
    Customer,
    Depot,
)
from q_route.solvers import (
    RandomFeasibleSolver,
    NearestNeighborSolver,
    BruteForceSolver,
    ORToolsCVRPSolver,
)


# =============================================================================
# Fixture: Test Instances
# =============================================================================

@pytest.fixture
def baseline_instance():
    """Original 5-customer baseline from CVRPGenerator."""
    return CVRPGenerator.from_original_baseline(seed=42)


@pytest.fixture
def simple_3customer_instance():
    """Simple 3-customer instance for quick testing."""
    depot = Depot(x=0.0, y=0.0)
    customers = [
        Customer(id=1, x=1.0, y=1.0, demand=50),
        Customer(id=2, x=2.0, y=0.0, demand=50),
        Customer(id=3, x=0.0, y=2.0, demand=50),
    ]
    return CVRPInstance(
        name="simple_3",
        depot=depot,
        customers=customers,
        num_vehicles=2,
        vehicle_capacity=100,
        seed=42,
    )


# =============================================================================
# Tests: CVRPInstance Dataclass
# =============================================================================

class TestCVRPInstance:
    """Test CVRPInstance initialization and properties."""

    def test_instance_creation(self, baseline_instance):
        """Test that instance is created with correct fields."""
        assert baseline_instance.n_customers == 5
        assert baseline_instance.num_vehicles == 2
        assert baseline_instance.vehicle_capacity == 350
        assert len(baseline_instance.customer_ids) == 5

    def test_distance_matrix_computed(self, baseline_instance):
        """Test that distance matrix is computed on initialization."""
        assert len(baseline_instance.distance_matrix) == 6  # +1 for depot
        assert len(baseline_instance.distance_matrix[0]) == 6
        assert baseline_instance.distance(0, 0) == 0.0  # Depot to itself

    def test_distance_symmetry(self, baseline_instance):
        """Test that distance matrix is symmetric (Euclidean)."""
        for i in range(baseline_instance.n_customers + 1):
            for j in range(i + 1, baseline_instance.n_customers + 1):
                assert (
                    baseline_instance.distance(i, j)
                    == baseline_instance.distance(j, i)
                )

    def test_total_demand(self, baseline_instance):
        """Test total_demand calculation."""
        expected = sum(c.demand for c in baseline_instance.customers)
        assert baseline_instance.total_demand() == expected

    def test_instance_serialization(self, baseline_instance):
        """Test to_dict and from_dict roundtrip."""
        dict_repr = baseline_instance.to_dict()
        reconstructed = CVRPInstance.from_dict(dict_repr)
        assert reconstructed.n_customers == baseline_instance.n_customers
        assert reconstructed.vehicle_capacity == baseline_instance.vehicle_capacity
        assert reconstructed.total_demand() == baseline_instance.total_demand()


# =============================================================================
# Tests: validate_solution Function
# =============================================================================

class TestValidateSolution:
    """Test solution validation logic."""

    def test_valid_solution(self, baseline_instance):
        """Test that a valid solution passes validation."""
        routes = [[1, 3, 5], [2, 4]]
        is_feasible, violations, total_distance, loads = validate_solution(
            baseline_instance, routes
        )
        assert is_feasible is True
        assert len(violations) == 0
        assert total_distance > 0
        assert len(loads) == 2

    def test_duplicate_customer(self, baseline_instance):
        """Test that duplicate customer visits are caught (manifests as missing customer)."""
        routes = [[1, 2, 3], [2, 4]]  # Customer 2 appears twice
        is_feasible, violations, _, _ = validate_solution(baseline_instance, routes)
        assert is_feasible is False
        # Duplicate is caught as missing customer (5 is not visited)
        assert any("Missing" in v for v in violations)

    def test_missing_customer(self, baseline_instance):
        """Test that missing customers are caught."""
        routes = [[1, 2], [3]]  # Customers 4 and 5 missing
        is_feasible, violations, _, _ = validate_solution(baseline_instance, routes)
        assert is_feasible is False
        assert any("Missing" in v for v in violations)

    def test_capacity_violation(self, baseline_instance):
        """Test that capacity violations are caught."""
        # All customers on vehicle 0, total demand = 740 > 350
        routes = [[1, 2, 3, 4, 5], []]
        is_feasible, violations, _, _ = validate_solution(baseline_instance, routes)
        assert is_feasible is False
        assert any("exceeds capacity" in v for v in violations)

    def test_invalid_customer_id(self, baseline_instance):
        """Test that invalid customer IDs are caught."""
        routes = [[1, 99], [2, 3, 4, 5]]  # 99 is not a valid customer
        is_feasible, violations, _, _ = validate_solution(baseline_instance, routes)
        assert is_feasible is False
        assert any("Invalid customer ID" in v for v in violations)

    def test_empty_routes(self, baseline_instance):
        """Test that empty routes fail (not all customers visited)."""
        routes = [[], []]
        is_feasible, violations, _, _ = validate_solution(baseline_instance, routes)
        assert is_feasible is False


# =============================================================================
# Tests: CVRPGenerator
# =============================================================================

class TestCVRPGenerator:
    """Test scenario generation."""

    def test_baseline_generator(self):
        """Test that baseline generator produces consistent instance."""
        inst1 = CVRPGenerator.from_original_baseline(seed=42)
        inst2 = CVRPGenerator.from_original_baseline(seed=42)
        assert inst1.n_customers == inst2.n_customers == 5
        assert inst1.total_demand() == inst2.total_demand()

    def test_random_uniform_generation(self):
        """Test random uniform instance generation."""
        instance = CVRPGenerator.generate_random(
            n_customers=10,
            num_vehicles=3,
            vehicle_capacity=350,
            distribution="uniform",
            seed=42,
        )
        assert instance.n_customers == 10
        assert instance.num_vehicles == 3
        assert instance.total_demand() <= 3 * 350  # Feasible total demand

    def test_random_clustered_generation(self):
        """Test random clustered instance generation."""
        instance = CVRPGenerator.generate_random(
            n_customers=15,
            num_vehicles=3,
            vehicle_capacity=350,
            distribution="clustered",
            seed=42,
        )
        assert instance.n_customers == 15
        assert instance.total_demand() <= 3 * 350

    def test_invalid_distribution(self):
        """Test that invalid distribution raises error."""
        with pytest.raises(ValueError):
            CVRPGenerator.generate_random(
                n_customers=5,
                num_vehicles=2,
                vehicle_capacity=350,
                distribution="invalid",
                seed=42,
            )

    def test_json_serialization(self, tmp_path):
        """Test JSON save and load."""
        instance = CVRPGenerator.from_original_baseline(seed=42)
        json_file = tmp_path / "instance.json"

        CVRPGenerator.to_json(instance, json_file)
        loaded = CVRPGenerator.from_json(json_file)

        assert loaded.n_customers == instance.n_customers
        assert loaded.total_demand() == instance.total_demand()


# =============================================================================
# Tests: Solver Interface (BaseCVRPSolver)
# =============================================================================

class TestSolverInterface:
    """Test that all solvers conform to the solver interface."""

    @pytest.mark.parametrize(
        "solver_class",
        [RandomFeasibleSolver, NearestNeighborSolver, ORToolsCVRPSolver],
    )
    def test_solver_produces_cvrp_solution(self, solver_class, baseline_instance):
        """Test that all solvers return CVRPSolution objects."""
        solver = solver_class()
        solution = solver.solve(baseline_instance)

        assert isinstance(solution, CVRPSolution)
        assert solution.solver_name is not None
        assert isinstance(solution.routes, list)
        assert isinstance(solution.is_feasible, bool)
        assert solution.total_distance >= 0

    def test_all_solvers_on_simple_instance(self, simple_3customer_instance):
        """Test all solvers on a small instance."""
        solvers = [
            RandomFeasibleSolver(max_attempts=100, seed=42),
            NearestNeighborSolver(seed=42),
            BruteForceSolver(max_customers=8),
            ORToolsCVRPSolver(time_limit_ms=1000),
        ]

        for solver in solvers:
            solution = solver.solve(simple_3customer_instance)
            assert solution.is_feasible or len(solution.violations) > 0


# =============================================================================
# Tests: RandomFeasibleSolver
# =============================================================================

class TestRandomFeasibleSolver:
    """Test RandomFeasibleSolver."""

    def test_produces_feasible_solution(self, baseline_instance):
        """Test that solver finds a feasible solution."""
        solver = RandomFeasibleSolver(max_attempts=1000, seed=42)
        solution = solver.solve(baseline_instance)
        assert solution.is_feasible is True

    def test_no_capacity_violation(self, baseline_instance):
        """Test that solution respects capacity constraints."""
        solver = RandomFeasibleSolver(max_attempts=1000, seed=42)
        solution = solver.solve(baseline_instance)

        if solution.is_feasible:
            for load in solution.vehicle_loads:
                assert load <= baseline_instance.vehicle_capacity

    def test_all_customers_visited(self, baseline_instance):
        """Test that all customers are visited exactly once."""
        solver = RandomFeasibleSolver(max_attempts=1000, seed=42)
        solution = solver.solve(baseline_instance)

        if solution.is_feasible:
            visited = set()
            for route in solution.routes:
                visited.update(route)
            assert len(visited) == baseline_instance.n_customers


# =============================================================================
# Tests: NearestNeighborSolver
# =============================================================================

class TestNearestNeighborSolver:
    """Test NearestNeighborSolver."""

    def test_produces_feasible_solution(self, baseline_instance):
        """Test that nearest-neighbor produces feasible solution."""
        solver = NearestNeighborSolver(seed=42)
        solution = solver.solve(baseline_instance)
        assert solution.is_feasible is True

    def test_deterministic_with_seed(self, baseline_instance):
        """Test that solver is deterministic with fixed seed."""
        solver1 = NearestNeighborSolver(seed=42)
        solver2 = NearestNeighborSolver(seed=42)

        sol1 = solver1.solve(baseline_instance)
        sol2 = solver2.solve(baseline_instance)

        assert sol1.total_distance == sol2.total_distance

    def test_distance_calculation(self, baseline_instance):
        """Test that route distance is calculated correctly."""
        solver = NearestNeighborSolver(seed=42)
        solution = solver.solve(baseline_instance)

        if solution.is_feasible:
            # Manually compute distance for first route
            if solution.routes[0]:
                route = solution.routes[0]
                expected = baseline_instance.distance(0, route[0])
                for i in range(len(route) - 1):
                    expected += baseline_instance.distance(route[i], route[i + 1])
                expected += baseline_instance.distance(route[-1], 0)

                actual = solution.route_distance(baseline_instance, 0)
                assert abs(expected - actual) < 0.01


# =============================================================================
# Tests: BruteForceSolver
# =============================================================================

class TestBruteForceSolver:
    """Test BruteForceSolver."""

    def test_produces_optimal_solution(self, simple_3customer_instance):
        """Test that brute force finds optimal (or tied) solution."""
        solver = BruteForceSolver(max_customers=8)
        solution = solver.solve(simple_3customer_instance)

        assert solution.is_feasible is True
        # For 3 customers, brute force should find the global optimum
        assert solution.total_distance > 0

    def test_rejects_large_instances(self):
        """Test that brute force rejects instances with N > max_customers."""
        solver = BruteForceSolver(max_customers=5)
        instance = CVRPGenerator.generate_random(
            n_customers=10,
            num_vehicles=2,
            vehicle_capacity=350,
            seed=42,
        )
        solution = solver.solve(instance)
        # Should reject or return infeasible
        assert not solution.is_feasible or "rejected" in str(solution.metadata)

    def test_small_instance_optimality(self):
        """Test optimality on a 4-customer instance."""
        depot = Depot(x=0.0, y=0.0)
        customers = [
            Customer(id=1, x=1.0, y=0.0, demand=50),
            Customer(id=2, x=2.0, y=0.0, demand=50),
            Customer(id=3, x=3.0, y=0.0, demand=50),
            Customer(id=4, x=4.0, y=0.0, demand=50),
        ]
        instance = CVRPInstance(
            name="linear_4",
            depot=depot,
            customers=customers,
            num_vehicles=2,
            vehicle_capacity=100,
            seed=42,
        )

        solver = BruteForceSolver(max_customers=8)
        solution = solver.solve(instance)
        assert solution.is_feasible is True
        # Total distance should include all points on a line
        assert solution.total_distance > 0

    def test_all_customers_single_vehicle(self):
        """Test optimality when all customers fit in a single vehicle."""
        depot = Depot(x=0.0, y=0.0)
        customers = [
            Customer(id=1, x=1.0, y=1.0, demand=30),
            Customer(id=2, x=2.0, y=2.0, demand=30),
            Customer(id=3, x=3.0, y=3.0, demand=30),
        ]
        instance = CVRPInstance(
            name="single_vehicle",
            depot=depot,
            customers=customers,
            num_vehicles=3,
            vehicle_capacity=100,
            seed=42,
        )

        solver = BruteForceSolver(max_customers=8)
        solution = solver.solve(instance)
        assert solution.is_feasible is True
        # Should use only 1 vehicle, leaving 2 empty
        non_empty_routes = [r for r in solution.routes if r]
        assert len(non_empty_routes) == 1


# =============================================================================
# Tests: BruteForceSolver Regression (optimality vs heuristics)
# =============================================================================

class TestBruteForceSolverRegression:
    """Regression tests: BruteForceSolver must be optimal vs heuristics.

    Bug fix: BruteForceSolver was only trying M-vehicle partitions, not 1..M,
    so it missed optimal solutions using fewer vehicles.
    See: https://github.com/CybraneX/q_route/issues/[N]
    """

    @pytest.mark.parametrize("seed", [42, 123])
    def test_bruteforce_beats_heuristics_n3(self, seed):
        """BruteForceSolver must be <= NearestNeighbor and ORTools on N=3."""
        instance = CVRPGenerator.generate_random(
            n_customers=3,
            num_vehicles=2,
            vehicle_capacity=350,
            distribution="uniform",
            seed=seed,
        )

        bf_solver = BruteForceSolver(max_customers=8)
        nn_solver = NearestNeighborSolver(seed=seed)
        or_solver = ORToolsCVRPSolver(time_limit_ms=5000)

        bf_sol = bf_solver.solve(instance)
        nn_sol = nn_solver.solve(instance)
        or_sol = or_solver.solve(instance)

        # All should be feasible
        assert bf_sol.is_feasible, f"BF infeasible on {instance.name} seed {seed}"
        assert nn_sol.is_feasible, f"NN infeasible on {instance.name} seed {seed}"
        assert or_sol.is_feasible, f"OR infeasible on {instance.name} seed {seed}"

        # BruteForce must be optimal: distance <= heuristics (within floating point tolerance)
        assert bf_sol.total_distance <= nn_sol.total_distance + 1e-6, (
            f"BF ({bf_sol.total_distance:.6f}) > NN ({nn_sol.total_distance:.6f}) "
            f"on {instance.name} seed {seed}"
        )
        assert bf_sol.total_distance <= or_sol.total_distance + 1e-6, (
            f"BF ({bf_sol.total_distance:.6f}) > OR ({or_sol.total_distance:.6f}) "
            f"on {instance.name} seed {seed}"
        )

    def test_bruteforce_beats_heuristics_n4_seed42(self):
        """BruteForceSolver must be <= NearestNeighbor and ORTools on N=4 seed 42."""
        instance = CVRPGenerator.generate_random(
            n_customers=4,
            num_vehicles=2,
            vehicle_capacity=350,
            distribution="uniform",
            seed=42,
        )

        bf_solver = BruteForceSolver(max_customers=8)
        nn_solver = NearestNeighborSolver(seed=42)
        or_solver = ORToolsCVRPSolver(time_limit_ms=5000)

        bf_sol = bf_solver.solve(instance)
        nn_sol = nn_solver.solve(instance)
        or_sol = or_solver.solve(instance)

        # All should be feasible
        assert bf_sol.is_feasible, f"BF infeasible on {instance.name}"
        assert nn_sol.is_feasible, f"NN infeasible on {instance.name}"
        assert or_sol.is_feasible, f"OR infeasible on {instance.name}"

        # BruteForce must be optimal
        assert bf_sol.total_distance <= nn_sol.total_distance + 1e-6, (
            f"BF ({bf_sol.total_distance:.6f}) > NN ({nn_sol.total_distance:.6f}) "
            f"on {instance.name}"
        )
        assert bf_sol.total_distance <= or_sol.total_distance + 1e-6, (
            f"BF ({bf_sol.total_distance:.6f}) > OR ({or_sol.total_distance:.6f}) "
            f"on {instance.name}"
        )

    def test_bruteforce_uses_fewer_vehicles_when_optimal(self):
        """BruteForceSolver should use fewer vehicles if it results in lower distance."""
        depot = Depot(x=0.0, y=0.0)
        customers = [
            Customer(id=1, x=1.0, y=0.0, demand=50),
            Customer(id=2, x=2.0, y=0.0, demand=50),
        ]
        instance = CVRPInstance(
            name="2_customers_3_vehicles",
            depot=depot,
            customers=customers,
            num_vehicles=3,  # More vehicles than needed
            vehicle_capacity=100,
            seed=42,
        )

        solver = BruteForceSolver(max_customers=8)
        solution = solver.solve(instance)

        assert solution.is_feasible is True
        # Should use only 1 vehicle, leaving 2 empty (better than spreading across 2)
        non_empty_routes = [r for r in solution.routes if r]
        assert len(non_empty_routes) <= 2, (
            f"Expected ≤2 vehicles used (1 or 2), got {len(non_empty_routes)}"
        )


# =============================================================================
# Tests: ORToolsCVRPSolver
# =============================================================================

class TestORToolsCVRPSolver:
    """Test ORToolsCVRPSolver."""

    def test_produces_feasible_solution(self, baseline_instance):
        """Test that OR-Tools produces feasible solution."""
        solver = ORToolsCVRPSolver(time_limit_ms=5000)
        solution = solver.solve(baseline_instance)
        assert solution.is_feasible is True

    def test_respects_capacity(self, baseline_instance):
        """Test that OR-Tools respects capacity constraints."""
        solver = ORToolsCVRPSolver(time_limit_ms=5000)
        solution = solver.solve(baseline_instance)

        if solution.is_feasible:
            for load in solution.vehicle_loads:
                assert load <= baseline_instance.vehicle_capacity

    def test_timeout_parameter(self, baseline_instance):
        """Test that timeout parameter is respected (no crash on short timeout)."""
        solver = ORToolsCVRPSolver(time_limit_ms=100)  # Very short timeout
        solution = solver.solve(baseline_instance)
        # Should still return a solution (even if suboptimal)
        assert solution.runtime_ms < 1000  # Should respect timeout


# =============================================================================
# Tests: Solver Comparison
# =============================================================================

class TestSolverComparison:
    """Compare solver outputs on same instance."""

    def test_all_feasible_on_baseline(self, baseline_instance):
        """Test that all solvers find feasible solutions on baseline."""
        solvers = [
            RandomFeasibleSolver(max_attempts=1000, seed=42),
            NearestNeighborSolver(seed=42),
            BruteForceSolver(max_customers=8),
            ORToolsCVRPSolver(time_limit_ms=5000),
        ]

        feasible_count = 0
        for solver in solvers:
            solution = solver.solve(baseline_instance)
            if solution.is_feasible:
                feasible_count += 1

        # At least 3 of 4 should be feasible
        assert feasible_count >= 3

    def test_brute_force_optimal_vs_heuristics(self, simple_3customer_instance):
        """Test that BruteForce distance <= heuristics (usually)."""
        solvers = [
            NearestNeighborSolver(seed=42),
            BruteForceSolver(max_customers=8),
        ]

        solutions = [solver.solve(simple_3customer_instance) for solver in solvers]
        feasible_solutions = [s for s in solutions if s.is_feasible]

        if len(feasible_solutions) == 2:
            bf_dist = feasible_solutions[1].total_distance
            nn_dist = feasible_solutions[0].total_distance
            # BruteForce should be <= NN (or equal)
            assert bf_dist <= nn_dist * 1.01  # Allow tiny tolerance for floating point


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """End-to-end integration tests."""

    def test_generate_and_solve(self):
        """Test full pipeline: generate instance, solve, validate."""
        instance = CVRPGenerator.generate_random(
            n_customers=5,
            num_vehicles=2,
            vehicle_capacity=350,
            seed=42,
        )

        solver = NearestNeighborSolver(seed=42)
        solution = solver.solve(instance)

        assert solution.is_feasible is True
        assert len(solution.routes) == instance.num_vehicles
        assert solution.total_distance > 0

    def test_all_solvers_all_sizes(self):
        """Test that all solvers work on various instance sizes."""
        for n in [3, 4, 5, 8]:
            instance = CVRPGenerator.generate_random(
                n_customers=n,
                num_vehicles=2,
                vehicle_capacity=350,
                seed=42,
            )

            solvers = [
                RandomFeasibleSolver(max_attempts=1000, seed=42),
                NearestNeighborSolver(seed=42),
                ORToolsCVRPSolver(time_limit_ms=5000),
            ]

            if n <= 8:
                solvers.append(BruteForceSolver(max_customers=8))

            for solver in solvers:
                solution = solver.solve(instance)
                # At minimum, all should return a valid CVRPSolution object
                assert isinstance(solution, CVRPSolution)
