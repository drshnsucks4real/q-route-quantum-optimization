"""Adapter exposing the current single-route QAOA engine as a CVRP solver."""
from __future__ import annotations

import time

from q_route.env import CVRPInstance, CVRPSolution
from q_route.solvers.base import BaseCVRPSolver
from q_route.quantum.qaoa import QAOAConfig, QAOASolver
from q_route.qubo.route_qubo import RouteQUBOBuilder


class QAOACVRPSolver(BaseCVRPSolver):
    """QAOA solver for a single-vehicle, capacity-feasible CVRP instance.

    The current route QUBO models one vehicle only. This adapter refuses
    multi-vehicle instances rather than pretending to solve full CVRP.
    """

    def __init__(self, config: QAOAConfig | None = None):
        super().__init__(name="QAOA")
        self.config = config or QAOAConfig()

    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        if instance.num_vehicles != 1:
            raise ValueError(
                "The current QAOA route model supports exactly one vehicle. "
                "Choose a classical solver for multi-vehicle CVRP."
            )
        if any(customer.demand > instance.vehicle_capacity
               for customer in instance.customers):
            raise ValueError(
                "At least one customer demand exceeds the vehicle capacity."
            )
        if instance.total_demand() > instance.vehicle_capacity:
            raise ValueError(
                "Total customer demand exceeds the single vehicle's capacity."
            )

        start = time.perf_counter()
        result = QAOASolver(self.config).solve_route(
            RouteQUBOBuilder(instance),
            capacity=instance.vehicle_capacity,
        )
        route = result.metadata.get("feasible_route")
        routes = [route if route is not None else []]
        runtime_ms = (time.perf_counter() - start) * 1000
        metadata = {
            "best_qubo_energy": result.best_energy,
            "feasible_sample_rate": result.metadata.get("feasible_sample_rate", 0.0),
            "feasible_sample_count": result.valid_samples,
            "total_samples": result.total_samples,
            "optimizer": self.config.optimizer,
            "reps": self.config.reps,
            "shots": self.config.shots,
            "qaoa_metadata": result.metadata,
        }
        return self._create_solution(
            instance, routes, runtime_ms=runtime_ms, metadata=metadata
        )
