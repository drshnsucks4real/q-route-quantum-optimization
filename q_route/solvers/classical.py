"""Deterministic nearest-neighbour CVRP baseline."""
import time
from q_route.env import CVRPInstance, CVRPSolution
from .base import BaseCVRPSolver

class NearestNeighborSolver(BaseCVRPSolver):
    def __init__(self): super().__init__("NearestNeighbor")
    def solve(self, instance: CVRPInstance) -> CVRPSolution:
        start = time.perf_counter()
        remaining = set(instance.customer_ids)
        customer = {c.id: c for c in instance.customers}
        matrix_index = {cid: i+1 for i, cid in enumerate(instance.customer_ids)}
        routes = [[] for _ in range(instance.num_vehicles)]
        for v in range(instance.num_vehicles):
            current, load = 0, 0
            while remaining:
                feasible = [cid for cid in remaining
                            if load + customer[cid].demand <= instance.vehicle_capacity]
                if not feasible: break
                nxt = min(feasible, key=lambda cid: instance.distance(current, matrix_index[cid]))
                routes[v].append(nxt)
                load += customer[nxt].demand
                current = matrix_index[nxt]
                remaining.remove(nxt)
        elapsed = (time.perf_counter()-start)*1000
        return self._create_solution(instance, routes, elapsed,
                                     {"unassigned_customers": sorted(remaining)})
