"""Shared solver contract."""
from abc import ABC, abstractmethod
from q_route.env import CVRPInstance, CVRPSolution, validate_solution

class BaseCVRPSolver(ABC):
    def __init__(self, name="BaseSolver"): self.name = name
    @abstractmethod
    def solve(self, instance: CVRPInstance) -> CVRPSolution: ...
    def _create_solution(self, instance, routes, runtime_ms=0.0, metadata=None):
        feasible, violations, distance, loads = validate_solution(instance, routes)
        return CVRPSolution(self.name, [list(r) for r in routes], distance, loads,
                            feasible, violations, runtime_ms, metadata or {})
