"""Validated CVRP data model and solution evaluator."""
from __future__ import annotations
from dataclasses import dataclass, field
import math
from typing import Sequence

@dataclass(frozen=True)
class Customer:
    id: int
    x: float
    y: float
    demand: int

@dataclass(frozen=True)
class Depot:
    x: float = 0.0
    y: float = 0.0

@dataclass
class CVRPInstance:
    name: str
    depot: Depot
    customers: list[Customer]
    num_vehicles: int
    vehicle_capacity: int
    seed: int = 42
    distance_matrix: list[list[float]] = field(default_factory=list, repr=False)

    def __post_init__(self):
        if self.num_vehicles < 1 or self.vehicle_capacity < 0:
            raise ValueError("num_vehicles must be positive and capacity non-negative")
        ids = [c.id for c in self.customers]
        if len(ids) != len(set(ids)) or any(i < 1 for i in ids):
            raise ValueError("Customer IDs must be unique positive integers")
        if any(c.demand < 0 for c in self.customers):
            raise ValueError("Customer demands must be non-negative")
        if not self.distance_matrix:
            pts = [(self.depot.x, self.depot.y)] + [(c.x, c.y) for c in self.customers]
            self.distance_matrix = [[math.dist(a, b) for b in pts] for a in pts]
        if len(self.distance_matrix) != len(self.customers) + 1:
            raise ValueError("distance_matrix must include depot and all customers")

    @property
    def n_customers(self): return len(self.customers)

    @property
    def customer_ids(self): return [c.id for c in self.customers]

    def distance(self, i, j): return self.distance_matrix[i][j]

    def total_demand(self): return sum(c.demand for c in self.customers)

@dataclass
class CVRPSolution:
    solver_name: str
    routes: list[list[int]]
    total_distance: float
    vehicle_loads: list[int]
    is_feasible: bool
    violations: list[str] = field(default_factory=list)
    runtime_ms: float = 0.0
    metadata: dict = field(default_factory=dict)

def validate_solution(instance: CVRPInstance, routes: Sequence[Sequence[int]]):
    violations = []
    if len(routes) != instance.num_vehicles:
        violations.append(f"Expected {instance.num_vehicles} routes, got {len(routes)}")
    flat = [cid for route in routes for cid in route]
    expected, actual = set(instance.customer_ids), set(flat)
    if actual != expected:
        if expected - actual: violations.append(f"Missing customers: {sorted(expected-actual)}")
        if actual - expected: violations.append(f"Unknown customer IDs: {sorted(actual-expected)}")
    if len(flat) != len(actual): violations.append("A customer is visited more than once")
    demands = {c.id: c.demand for c in instance.customers}
    loads = [sum(demands[c] for c in route if c in demands) for route in routes]
    for k, load in enumerate(loads):
        if load > instance.vehicle_capacity:
            violations.append(f"Vehicle {k+1} exceeds capacity ({load} > {instance.vehicle_capacity})")
    distance = 0.0
    if not violations:
        indices = {cid: i+1 for i, cid in enumerate(instance.customer_ids)}
        for route in routes:
            if route:
                seq = [0] + [indices[c] for c in route] + [0]
                distance += sum(instance.distance(a, b) for a, b in zip(seq, seq[1:]))
    return not violations, violations, distance, loads
