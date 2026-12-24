"""Transparent, configurable routing cost estimates.

Estimated cost = travelled distance * cost_per_distance
                + active vehicles * fixed_vehicle_cost.

The distance unit is the same unit used by the CVRP coordinate system. For
example, if coordinates are kilometres, cost_per_distance is currency/km.
This is a configurable estimate, not a fuel or accounting ledger.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from q_route.env import CVRPInstance, CVRPSolution


@dataclass(frozen=True)
class CostConfig:
    cost_per_distance: float = 1.0
    fixed_vehicle_cost: float = 0.0
    currency: str = "INR"

    def __post_init__(self):
        for name, value in (
            ("cost_per_distance", self.cost_per_distance),
            ("fixed_vehicle_cost", self.fixed_vehicle_cost),
        ):
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite, non-negative number")
        if not self.currency or not self.currency.strip():
            raise ValueError("currency must not be empty")
        object.__setattr__(self, "currency", self.currency.strip())


def calculate_solution_cost(
    instance: CVRPInstance,
    solution: CVRPSolution,
    config: CostConfig | None = None,
) -> dict:
    """Return total and per-vehicle distance/fixed/combined cost breakdown."""
    config = config or CostConfig()
    customer_index = {
        customer.id: index + 1
        for index, customer in enumerate(instance.customers)
    }
    vehicles = []
    total_distance_cost = 0.0
    total_fixed_cost = 0.0

    for vehicle_number, route in enumerate(solution.routes, start=1):
        route_distance = 0.0
        if route:
            indices = [0] + [customer_index[cid] for cid in route] + [0]
            route_distance = sum(
                instance.distance(a, b)
                for a, b in zip(indices, indices[1:])
            )
        distance_cost = route_distance * config.cost_per_distance
        fixed_cost = config.fixed_vehicle_cost if route else 0.0
        total_cost = distance_cost + fixed_cost
        total_distance_cost += distance_cost
        total_fixed_cost += fixed_cost
        vehicles.append({
            "vehicle": vehicle_number,
            "route": list(route),
            "distance": route_distance,
            "load": (
                solution.vehicle_loads[vehicle_number - 1]
                if vehicle_number - 1 < len(solution.vehicle_loads) else 0
            ),
            "distance_cost": distance_cost,
            "fixed_cost": fixed_cost,
            "total_cost": total_cost,
            "active": bool(route),
        })

    return {
        "currency": config.currency,
        "cost_per_distance": config.cost_per_distance,
        "fixed_vehicle_cost": config.fixed_vehicle_cost,
        "distance_cost": total_distance_cost,
        "fixed_cost": total_fixed_cost,
        "total_cost": total_distance_cost + total_fixed_cost,
        "active_vehicles": sum(1 for item in vehicles if item["active"]),
        "vehicles": vehicles,
    }


def format_money(amount: float, currency: str = "INR") -> str:
    """Format a numeric amount with its currency code."""
    return f"{currency} {amount:,.2f}"
