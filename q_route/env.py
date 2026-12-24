"""
q_route.env: Configurable CVRP Environment (Outcome 1)
=======================================================
- CVRPInstance: Problem definition dataclass
- CVRPSolution: Solution representation
- CVRPGenerator: Scenario generation (baseline, random, JSON)
- validate_solution: Feasibility verification
"""

from __future__ import annotations
import json
import math
import random
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Tuple, Optional


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class Customer:
    """Represents a customer location with demand."""
    id: int          # 1-based customer ID
    x: float         # X coordinate
    y: float         # Y coordinate
    demand: int      # Demand quantity

    def to_dict(self) -> dict:
        return {"id": self.id, "x": self.x, "y": self.y, "demand": self.demand}

    @classmethod
    def from_dict(cls, data: dict) -> Customer:
        return cls(id=data["id"], x=data["x"], y=data["y"], demand=data["demand"])


@dataclass
class Depot:
    """Represents the depot location."""
    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict:
        return {"x": self.x, "y": self.y}

    @classmethod
    def from_dict(cls, data: dict) -> Depot:
        return cls(x=data.get("x", 0.0), y=data.get("y", 0.0))


@dataclass
class CVRPInstance:
    """
    Complete CVRP problem instance.

    Single-depot, N customers, M vehicles with homogeneous capacity.
    All customers must be visited exactly once; total demand per vehicle
    cannot exceed vehicle capacity.
    """
    name: str
    depot: Depot
    customers: List[Customer]
    num_vehicles: int
    vehicle_capacity: int
    seed: int = 42
    distance_matrix: List[List[float]] = field(default_factory=list, repr=False)

    # Cached computed values
    _n_customers: int = field(init=False, repr=False)
    _customer_ids: List[int] = field(init=False, repr=False)

    def __post_init__(self):
        self._n_customers = len(self.customers)
        self._customer_ids = [c.id for c in self.customers]

        # Compute distance matrix if not provided
        if not self.distance_matrix:
            self.distance_matrix = self._build_distance_matrix()

    def _build_distance_matrix(self) -> List[List[float]]:
        """Build Euclidean distance matrix (depot + customers)."""
        n = self._n_customers + 1  # +1 for depot
        dm = [[0.0] * n for _ in range(n)]

        # Depot is index 0, customers are indices 1..n-1
        locations = [self.depot] + self.customers

        for i in range(n):
            for j in range(n):
                if i != j:
                    dm[i][j] = math.sqrt(
                        (locations[i].x - locations[j].x) ** 2 +
                        (locations[i].y - locations[j].y) ** 2
                    )
        return dm

    def distance(self, i: int, j: int) -> float:
        """Get distance from location i to location j (0=depot, 1+=customers)."""
        return self.distance_matrix[i][j]

    @property
    def n_customers(self) -> int:
        return self._n_customers

    @property
    def customer_ids(self) -> List[int]:
        return self._customer_ids

    def total_demand(self) -> int:
        """Total demand across all customers."""
        return sum(c.demand for c in self.customers)

    def to_dict(self) -> dict:
        """Serialize to dictionary for JSON."""
        return {
            "name": self.name,
            "depot": self.depot.to_dict(),
            "customers": [c.to_dict() for c in self.customers],
            "num_vehicles": self.num_vehicles,
            "vehicle_capacity": self.vehicle_capacity,
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CVRPInstance:
        """Deserialize from dictionary."""
        depot = Depot.from_dict(data.get("depot", {}))
        customers = [Customer.from_dict(c) for c in data.get("customers", [])]
        return cls(
            name=data.get("name", "instance"),
            depot=depot,
            customers=customers,
            num_vehicles=data.get("num_vehicles", 2),
            vehicle_capacity=data.get("vehicle_capacity", 350),
            seed=data.get("seed", 42),
        )


@dataclass
class CVRPSolution:
    """
    Solution to a CVRP instance.

    Routes are lists of customer IDs (1-based) per vehicle, excluding depot.
    Example: [[1, 3, 5], [2, 4]] means V1 visits C1->C3->C5, V2 visits C2->C4.
    """
    solver_name: str
    routes: List[List[int]]          # List of routes per vehicle (customer IDs)
    total_distance: float
    vehicle_loads: List[int]          # Total demand per vehicle
    is_feasible: bool
    violations: List[str] = field(default_factory=list)
    runtime_ms: float = 0.0
    metadata: dict = field(default_factory=dict)

    def route_distance(self, instance: CVRPInstance, vehicle_idx: int) -> float:
        """Compute round-trip distance for a specific vehicle route."""
        route = self.routes[vehicle_idx] if vehicle_idx < len(self.routes) else []
        if not route:
            return 0.0

        # Depot -> first customer
        dist = instance.distance(0, route[0])

        # Between customers
        for i in range(len(route) - 1):
            dist += instance.distance(route[i], route[i + 1])

        # Last customer -> depot
        dist += instance.distance(route[-1], 0)

        return dist

    def to_dict(self) -> dict:
        return {
            "solver_name": self.solver_name,
            "routes": self.routes,
            "total_distance": self.total_distance,
            "vehicle_loads": self.vehicle_loads,
            "is_feasible": self.is_feasible,
            "violations": self.violations,
            "runtime_ms": self.runtime_ms,
            "metadata": self.metadata,
        }


# =============================================================================
# Solution Validation
# =============================================================================

def validate_solution(
    instance: CVRPInstance,
    routes: List[List[int]]
) -> Tuple[bool, List[str], float, List[int]]:
    """
    Strictly validate a CVRP solution.

    Returns:
        is_feasible: Whether all constraints are satisfied
        violations: List of violation descriptions
        total_distance: Total round-trip distance (depot -> stops -> depot)
        vehicle_loads: Total demand per vehicle

    Constraints checked:
    1. Every customer visited exactly once
    2. No vehicle exceeds capacity
    3. No invalid customer IDs
    """
    violations = []
    n_customers = instance.n_customers
    customer_ids_set = set(instance.customer_ids)

    # Collect all visited customers
    all_visited = []
    for route in routes:
        all_visited.extend(route)

    # Check for invalid customer IDs
    for c in all_visited:
        if c not in customer_ids_set:
            violations.append(f"Invalid customer ID: {c}")

    # Check: every customer visited exactly once
    if set(all_visited) != customer_ids_set:
        missing = customer_ids_set - set(all_visited)
        extra = set(all_visited) - customer_ids_set
        if missing:
            violations.append(f"Missing customers: {sorted(missing)}")
        if extra:
            violations.append(f"Duplicate/extra customers: {sorted(extra)}")

    # Check: no invalid IDs (if we already found invalid, skip capacity check)
    if not violations:
        # Compute vehicle loads and check capacity
        vehicle_loads = []
        for v_idx, route in enumerate(routes):
            load = sum(instance.customers[c - 1].demand for c in route)
            vehicle_loads.append(load)

            if load > instance.vehicle_capacity:
                violations.append(
                    f"Vehicle {v_idx + 1} exceeds capacity "
                    f"({load} > {instance.vehicle_capacity})"
                )
    else:
        # Can't reliably compute loads if IDs are invalid
        vehicle_loads = [0] * len(routes)

    # Compute total distance (only if routes are valid)
    total_distance = 0.0
    if not violations:
        for v_idx, route in enumerate(routes):
            if route:
                # Depot -> first customer
                total_distance += instance.distance(0, route[0])
                # Between customers
                for i in range(len(route) - 1):
                    total_distance += instance.distance(route[i], route[i + 1])
                # Last customer -> depot
                total_distance += instance.distance(route[-1], 0)
            else:
                # Empty route still has depot->depot = 0
                pass

    is_feasible = len(violations) == 0

    return is_feasible, violations, total_distance, vehicle_loads


# =============================================================================
# Instance Generator
# =============================================================================

class CVRPGenerator:
    """
    Generator for CVRP problem instances.

    Supports:
    - Original baseline (heuristic-trap test case from CODES script)
    - Random uniform or clustered instances
    - JSON save/load for reproducibility
    """

    # Original baseline customer coordinates (heuristic-trap test case)
    BASELINE_CUSTOMERS = [
        {"id": 1, "x": 2, "y": 4, "demand": 100},
        {"id": 2, "x": 5, "y": 2, "demand": 150},
        {"id": 3, "x": 7, "y": 8, "demand": 120},
        {"id": 4, "x": 8, "y": 3, "demand": 180},
        {"id": 5, "x": 1, "y": 8, "demand":  90},
    ]

    BASELINE_NUM_VEHICLES = 2
    BASELINE_CAPACITY = 350

    @classmethod
    def from_original_baseline(cls, seed: int = 42) -> CVRPInstance:
        """
        Reproduce the exact 5-customer, 2-vehicle heuristic-trap scenario
        from CODES/vehicle_route_optimization_simulation.py.

        This instance is designed to trap naive heuristics:
        - C4 (demand 180) is far from depot but close to C2
        - C5 (demand 90) is far but isolated
        - Capacity 350 forces careful allocation
        """
        customers = [Customer(**c) for c in cls.BASELINE_CUSTOMERS]

        return CVRPInstance(
            name="original_baseline",
            depot=Depot(x=0.0, y=0.0),
            customers=customers,
            num_vehicles=cls.BASELINE_NUM_VEHICLES,
            vehicle_capacity=cls.BASELINE_CAPACITY,
            seed=seed,
        )

    @classmethod
    def generate_random(
        cls,
        n_customers: int,
        num_vehicles: int,
        vehicle_capacity: int,
        distribution: str = "uniform",
        seed: int = 42,
        x_range: Tuple[float, float] = (0.0, 10.0),
        y_range: Tuple[float, float] = (0.0, 10.0),
        demand_range: Tuple[int, int] = (50, 200),
    ) -> CVRPInstance:
        """
        Generate a random CVRP instance.

        Args:
            n_customers: Number of customers
            num_vehicles: Number of available vehicles
            vehicle_capacity: Capacity per vehicle
            distribution: "uniform" or "clustered" spatial distribution
            seed: Random seed for reproducibility
            x_range, y_range: Coordinate bounds
            demand_range: Customer demand bounds

        Returns:
            CVRPInstance with guaranteed feasible total demand
        """
        rng = random.Random(seed)

        # Ensure total demand is feasible for the fleet
        max_feasible_demand = num_vehicles * vehicle_capacity

        if distribution == "uniform":
            customers = cls._generate_uniform(rng, n_customers, x_range, y_range, demand_range)
        elif distribution == "clustered":
            customers = cls._generate_clustered(rng, n_customers, x_range, y_range, demand_range)
        else:
            raise ValueError(f"Unknown distribution: {distribution}. Use 'uniform' or 'clustered'")

        # Adjust demands if necessary to ensure feasibility
        total_demand = sum(c.demand for c in customers)
        if total_demand > max_feasible_demand:
            # Scale down demands proportionally
            scale = max_feasible_demand / total_demand * 0.95  # 95% to leave margin
            for c in customers:
                c.demand = max(1, int(c.demand * scale))

        return CVRPInstance(
            name=f"random_n{n_customers}_k{num_vehicles}_c{vehicle_capacity}",
            depot=Depot(x=0.0, y=0.0),
            customers=customers,
            num_vehicles=num_vehicles,
            vehicle_capacity=vehicle_capacity,
            seed=seed,
        )

    @classmethod
    def _generate_uniform(
        cls,
        rng: random.Random,
        n_customers: int,
        x_range: Tuple[float, float],
        y_range: Tuple[float, float],
        demand_range: Tuple[int, int],
    ) -> List[Customer]:
        """Generate uniformly distributed customers."""
        customers = []
        for i in range(1, n_customers + 1):
            customers.append(Customer(
                id=i,
                x=rng.uniform(*x_range),
                y=rng.uniform(*y_range),
                demand=rng.randint(*demand_range),
            ))
        return customers

    @classmethod
    def _generate_clustered(
        cls,
        rng: random.Random,
        n_customers: int,
        x_range: Tuple[float, float],
        y_range: Tuple[float, float],
        demand_range: Tuple[int, int],
    ) -> List[Customer]:
        """Generate clustered customers (around random cluster centers)."""
        n_clusters = max(2, n_customers // 5)

        # Generate cluster centers
        cluster_centers = [
            (rng.uniform(*x_range), rng.uniform(*y_range))
            for _ in range(n_clusters)
        ]

        customers = []
        for i in range(1, n_customers + 1):
            # Assign to random cluster with some spread
            cx, cy = rng.choice(cluster_centers)
            spread = 2.0  # Cluster spread
            x = max(x_range[0], min(x_range[1], cx + rng.gauss(0, spread)))
            y = max(y_range[0], min(y_range[1], cy + rng.gauss(0, spread)))

            customers.append(Customer(
                id=i,
                x=x,
                y=y,
                demand=rng.randint(*demand_range),
            ))
        return customers

    @classmethod
    def to_json(cls, instance: CVRPInstance, path: str | Path) -> None:
        """Save instance to JSON file."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, 'w') as f:
            json.dump(instance.to_dict(), f, indent=2)

    @classmethod
    def from_json(cls, path: str | Path) -> CVRPInstance:
        """Load instance from JSON file."""
        path = Path(path)

        with open(path, 'r') as f:
            data = json.load(f)

        return CVRPInstance.from_dict(data)