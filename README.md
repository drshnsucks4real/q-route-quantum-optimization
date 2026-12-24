# Q-Route: Quantum-Assisted Vehicle Routing

Research implementation of the Capacitated Vehicle Routing Problem (CVRP), with a classical baseline and QAOA for small QUBO subproblems.

## Status
- CVRP model, strict feasibility validation and nearest-neighbour baseline.
- Position-encoded single-route TSP QUBO and QUBO-to-Ising conversion.
- Optional Qiskit 2.x + Qiskit Aer QAOA simulator path.
- Multi-vehicle clustering, route stitching, hardware execution and dashboard are future work.

**Scope warning:** the route QUBO is a single-vehicle TSP subproblem. It does not encode the full multi-vehicle CVRP or capacity constraints. Use capacity-feasible subsets and validate every decoded route.

## Install
Python 3.10+:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev,quantum]"
```
Classical-only install: `pip install -e .`

## Run
```bash
q-route --random 5 --vehicles 2 --capacity 350
pytest -q
```

## QAOA example
```python
from q_route.env import Customer, Depot, CVRPInstance
from q_route.qubo.route_qubo import RouteQUBOBuilder
from q_route.quantum.qaoa import QAOAConfig, QAOASolver

instance = CVRPInstance("tiny", Depot(), [
    Customer(1, 1, 0, 2), Customer(2, 0, 2, 2)
], num_vehicles=1, vehicle_capacity=5)
builder = RouteQUBOBuilder(instance)
result = QAOASolver(QAOAConfig(reps=1, shots=1024, maxiter=80)).solve_route(
    builder, capacity=instance.vehicle_capacity
)
print(result.best_energy, result.metadata["feasible_route"])
```

For N customers, position encoding uses N² variables/qubits. No quantum speedup is claimed; simulation is intended for small experiments.

## Mathematical mapping
For E(x)=sum(a_i x_i)+sum(b_ij x_i x_j)+c, use x_i=(1-Z_i)/2. This yields h_i=-a_i/2-sum_j(b_ij)/4, J_ij=b_ij/4, and constant c+sum(a_i)/2+sum(b_ij)/4.
