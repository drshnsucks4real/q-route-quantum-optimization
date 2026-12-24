"""
q_route.solvers.classical: Classical CVRP Solvers

Implementations:
  - RandomFeasibleSolver: Random partitioning + load-aware assignment
  - NearestNeighborSolver: Greedy nearest-feasible-customer heuristic
  - BruteForceSolver: Exhaustive enumeration (N <= 8 customers)
  - ORToolsCVRPSolver: Google OR-Tools constraint programming
"""

import time
import random
import itertools
from typing import List, Optional
from q_route.env import CVRPInstance, CVRPSolution
from q_route.solvers.base import BaseCVRPSolver

try:
    from ortools.linear_solver import pywraplp
    from ortools.constraint_solver import routing_enums_pb2, pywrapcp
    HAS_ORTOOLS = True
except ImportError:
    HAS_ORTOOLS = False


class RandomFeasibleSolver(BaseCVRPSolver):
    """
    Random Feasible Solver: Generate feasible routes via random partitioning.

    Algorithm:
    1. Randomly partition customers into vehicle buckets
    2. For each bucket, check if total demand <= capacity
    3. If not, try reassigning customers to other vehicles
    4. Repeat up to max_attempts to find a feasible solution
    """

    def __init__(self, max_attempts: int = 1000, seed: Optional[int] = None):
        """
        Args:
            max_attempts: Maximum random attempts before giving up
            seed: Random seed for reproducibility
        """
        super().__init__(name="RandomFeasible")
        self.max_attempts = max_attempts
        self.seed = seed

    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        """
        Solve via random feasible partitioning.

        Returns:
            CVRPSolution (may not be optimal, but guaranteed feasible if found)
        """
        start_time = time.time()
        rng = random.Random(self.seed)

        for attempt in range(self.max_attempts):
            routes = self._random_partition(instance, rng)
            if routes is not None:
                runtime_ms = (time.time() - start_time) * 1000
                return self._create_solution(
                    instance,
                    routes,
                    runtime_ms=runtime_ms,
                    metadata={"attempts": attempt + 1},
                )

        # If we exhaust attempts, return an infeasible solution with partial routes
        runtime_ms = (time.time() - start_time) * 1000
        empty_routes = [[] for _ in range(instance.num_vehicles)]
        return self._create_solution(
            instance,
            empty_routes,
            runtime_ms=runtime_ms,
            metadata={"attempts": self.max_attempts, "status": "infeasible_max_attempts"},
        )

    def _random_partition(self, instance: CVRPInstance, rng: random.Random):
        """
        Attempt to randomly partition customers into feasible vehicle routes.

        Returns:
            List of routes if feasible, None otherwise
        """
        customers = list(range(1, instance.n_customers + 1))
        rng.shuffle(customers)

        routes = [[] for _ in range(instance.num_vehicles)]
        vehicle_loads = [0] * instance.num_vehicles

        for cid in customers:
            demand = instance.customers[cid - 1].demand
            # Find a vehicle with available capacity
            candidates = [
                v for v in range(instance.num_vehicles)
                if vehicle_loads[v] + demand <= instance.vehicle_capacity
            ]

            if not candidates:
                return None  # No feasible assignment for this customer

            v = rng.choice(candidates)
            routes[v].append(cid)
            vehicle_loads[v] += demand

        return routes


class NearestNeighborSolver(BaseCVRPSolver):
    """
    Nearest Neighbor Heuristic: Greedy construction of routes.

    Algorithm (per vehicle):
    1. Start at depot (location 0)
    2. While unvisited customers exist:
       a. Find nearest unvisited customer that fits in vehicle capacity
       b. Add to route and update load
       c. If no feasible customer, start a new route
    """

    def __init__(self, seed: Optional[int] = None):
        """
        Args:
            seed: Random seed (for tie-breaking in greedy selection)
        """
        super().__init__(name="NearestNeighbor")
        self.seed = seed

    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        """
        Solve via nearest-neighbor greedy heuristic.

        Returns:
            CVRPSolution (feasible if one exists, greedy-optimal otherwise)
        """
        start_time = time.time()
        rng = random.Random(self.seed)

        routes = [[] for _ in range(instance.num_vehicles)]
        vehicle_loads = [0] * instance.num_vehicles
        unvisited = set(range(1, instance.n_customers + 1))

        for vehicle_idx in range(instance.num_vehicles):
            if not unvisited:
                break

            current_location = 0  # Depot
            current_load = 0

            while unvisited:
                # Find unvisited customers within vehicle capacity
                feasible = [
                    cid for cid in unvisited
                    if current_load + instance.customers[cid - 1].demand
                    <= instance.vehicle_capacity
                ]

                if not feasible:
                    break  # Vehicle is full; move to next vehicle

                # Find nearest feasible customer
                nearest = min(
                    feasible,
                    key=lambda cid: instance.distance(current_location, cid)
                )

                routes[vehicle_idx].append(nearest)
                demand = instance.customers[nearest - 1].demand
                current_load += demand
                vehicle_loads[vehicle_idx] = current_load
                unvisited.remove(nearest)
                current_location = nearest

        runtime_ms = (time.time() - start_time) * 1000
        return self._create_solution(
            instance,
            routes,
            runtime_ms=runtime_ms,
        )


class BruteForceSolver(BaseCVRPSolver):
    """
    Brute Force Solver: Exhaustive enumeration (optimal for small N).

    Limitation: Only works for N <= 8 customers (computational explosion beyond).

    Algorithm:
    1. Enumerate all partitions of customers into M vehicle groups
    2. For each partition, enumerate all permutations per vehicle
    3. Keep the feasible solution with minimum total distance
    """

    def __init__(self, max_customers: int = 8):
        """
        Args:
            max_customers: Reject instances with more customers
        """
        super().__init__(name="BruteForce")
        self.max_customers = max_customers

    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        """
        Solve via exhaustive search (optimal for N <= max_customers).

        Enumerates all valid CVRP solutions:
        - All partitions of customers into 1..num_vehicles vehicles (allowing empty/unused)
        - All permutations within each route
        - Feasibility check on capacity and coverage constraints

        Returns:
            CVRPSolution with guaranteed optimal distance if feasible solution exists
        """
        start_time = time.time()

        if instance.n_customers > self.max_customers:
            runtime_ms = (time.time() - start_time) * 1000
            return self._create_solution(
                instance,
                [[] for _ in range(instance.num_vehicles)],
                runtime_ms=runtime_ms,
                metadata={"status": f"rejected_N_exceeds_{self.max_customers}"},
            )

        best_distance = float("inf")
        best_routes = None

        customers = list(range(1, instance.n_customers + 1))

        # Try all partition sizes from 1 to num_vehicles (allowing unused vehicles)
        for num_active_vehicles in range(1, instance.num_vehicles + 1):
            partitions = self._generate_partitions(customers, num_active_vehicles)

            for partition in partitions:
                # Pad partition with empty routes to match num_vehicles
                padded_partition = partition + [[] for _ in range(instance.num_vehicles - num_active_vehicles)]

                # For each partition, enumerate all orderings per vehicle
                permutations_per_vehicle = [
                    list(itertools.permutations(group)) if group else [()]
                    for group in padded_partition
                ]

                for perm_combo in itertools.product(*permutations_per_vehicle):
                    routes = [list(r) for r in perm_combo]

                    # Validate feasibility
                    is_feasible, violations, total_dist, loads = self._validate(instance, routes)
                    if is_feasible and total_dist < best_distance:
                        best_distance = total_dist
                        best_routes = routes

        if best_routes is None:
            best_routes = [[] for _ in range(instance.num_vehicles)]

        runtime_ms = (time.time() - start_time) * 1000
        return self._create_solution(
            instance,
            best_routes,
            runtime_ms=runtime_ms,
            metadata={"status": "optimal" if best_distance != float("inf") else "infeasible"},
        )

    @staticmethod
    def _generate_partitions(items, num_groups):
        """
        Generate all ways to partition items into exactly num_groups non-empty groups.
        Uses recursive enumeration.

        For example, _generate_partitions([1,2,3], 2) yields:
        - [[1, 2], [3]]
        - [[1, 3], [2]]
        - [[2, 3], [1]]
        - [[1], [2, 3]]
        """
        if not items:
            if num_groups == 0:
                yield []
            return

        if num_groups == 1:
            yield [items]
            return

        if num_groups > len(items):
            return  # Impossible to partition into more groups than items

        # Recursive: take first item, either start new group or add to existing
        first = items[0]
        rest = items[1:]

        # Case 1: first item starts its own group
        for smaller_partition in BruteForceSolver._generate_partitions(rest, num_groups - 1):
            yield [[first]] + smaller_partition

        # Case 2: first item joins an existing group
        for smaller_partition in BruteForceSolver._generate_partitions(rest, num_groups):
            for i in range(len(smaller_partition)):
                yield smaller_partition[:i] + [[first] + smaller_partition[i]] + smaller_partition[i + 1:]

    @staticmethod
    def _validate(instance, routes):
        """Wrapper around validate_solution."""
        from q_route.env import validate_solution
        return validate_solution(instance, routes)


class ORToolsCVRPSolver(BaseCVRPSolver):
    """
    OR-Tools CVRP Solver: Google's constraint programming engine.

    Uses OR-Tools' routing library with:
    - Euclidean distance metric
    - Vehicle capacity constraints
    - First-solution strategy: PATH_CHEAPEST_ARC
    - Local search metaheuristic: GUIDED_LOCAL_SEARCH

    Requires: ortools package (pip install ortools)
    """

    def __init__(
        self,
        time_limit_ms: int = 5000,
        log_search: bool = False,
    ):
        """
        Args:
            time_limit_ms: Time limit for solver (default 5 seconds)
            log_search: Enable OR-Tools search logging
        """
        super().__init__(name="ORTools")

        if not HAS_ORTOOLS:
            raise ImportError(
                "ortools not found. Install with: pip install ortools"
            )

        self.time_limit_ms = time_limit_ms
        self.log_search = log_search

    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        """
        Solve using OR-Tools routing library.

        Returns:
            CVRPSolution (usually high-quality feasible solution)
        """
        start_time = time.time()

        # Create the routing index manager
        manager = pywrapcp.RoutingIndexManager(
            instance.n_customers + 1,  # num_locations (depot + customers)
            instance.num_vehicles,      # num_vehicles
            0,                          # depot index
        )

        # Create the routing model
        routing = pywrapcp.RoutingModel(manager)

        # Define distance callback
        def distance_callback(from_index, to_index):
            from_node = manager.IndexToNode(from_index)
            to_node = manager.IndexToNode(to_index)
            return int(instance.distance(from_node, to_node) * 100)  # Scale to avoid float issues

        transit_callback_index = routing.RegisterTransitCallback(distance_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

        # Add capacity dimension (demand constraint)
        def demand_callback(from_index):
            node = manager.IndexToNode(from_index)
            if node == 0:  # Depot
                return 0
            return instance.customers[node - 1].demand

        demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
        routing.AddDimension(
            demand_callback_index,
            0,  # slack
            instance.vehicle_capacity,  # max capacity
            True,  # start cumul to zero
            "Capacity",
        )

        # Set search parameters
        search_parameters = pywrapcp.DefaultRoutingSearchParameters()
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
        search_parameters.local_search_metaheuristic = (
            routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        search_parameters.time_limit.seconds = self.time_limit_ms // 1000
        search_parameters.time_limit.nanos = (self.time_limit_ms % 1000) * 1000000

        if not self.log_search:
            search_parameters.log_search = False

        # Solve
        solution = routing.SolveWithParameters(search_parameters)

        runtime_ms = (time.time() - start_time) * 1000

        if solution:
            routes = self._extract_routes(manager, routing, solution, instance)
            return self._create_solution(
                instance,
                routes,
                runtime_ms=runtime_ms,
                metadata={"status": "solved", "objective": solution.ObjectiveValue() / 100},
            )
        else:
            # No solution found
            return self._create_solution(
                instance,
                [[] for _ in range(instance.num_vehicles)],
                runtime_ms=runtime_ms,
                metadata={"status": "no_solution_found"},
            )

    @staticmethod
    def _extract_routes(manager, routing, solution, instance):
        """Extract routes from OR-Tools solution."""
        routes = []
        for vehicle_id in range(instance.num_vehicles):
            route = []
            index = routing.Start(vehicle_id)
            while not routing.IsEnd(index):
                node = manager.IndexToNode(index)
                if node != 0:  # Skip depot
                    route.append(node)
                index = solution.Value(routing.NextVar(index))
            routes.append(route)
        return routes
