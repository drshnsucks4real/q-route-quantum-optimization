"""
q_route.solvers.base: Abstract base class for CVRP solvers

Defines the interface that all solvers must implement.
"""

from abc import ABC, abstractmethod
import time
from typing import Optional
from q_route.env import CVRPInstance, CVRPSolution, validate_solution


class BaseCVRPSolver(ABC):
    """
    Abstract base class for all CVRP solvers.

    Subclasses must implement the `solve()` method.
    """

    def __init__(self, name: str = "BaseSolver"):
        """
        Args:
            name: Human-readable solver name (used in CVRPSolution.solver_name)
        """
        self.name = name

    @abstractmethod
    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        """
        Solve a CVRP instance.

        Args:
            instance: CVRPInstance object

        Returns:
            CVRPSolution with feasible routes and metrics
        """
        pass

    def _create_solution(
        self,
        instance: CVRPInstance,
        routes,
        runtime_ms: float = 0.0,
        metadata: Optional[dict] = None,
    ) -> CVRPSolution:
        """
        Helper to construct and validate a CVRPSolution.

        Args:
            instance: The problem instance
            routes: List of routes (each route is a list of customer IDs)
            runtime_ms: Solver runtime in milliseconds
            metadata: Optional metadata dict

        Returns:
            Validated CVRPSolution
        """
        is_feasible, violations, total_distance, vehicle_loads = validate_solution(
            instance, routes
        )

        return CVRPSolution(
            solver_name=self.name,
            routes=routes,
            total_distance=total_distance,
            vehicle_loads=vehicle_loads,
            is_feasible=is_feasible,
            violations=violations,
            runtime_ms=runtime_ms,
            metadata=metadata or {},
        )
