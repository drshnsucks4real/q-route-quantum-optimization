# Q-Route: Quantum-Assisted Vehicle Routing

Q-Route is a research project for the Capacitated Vehicle Routing Problem (CVRP). It preserves the classical and QUBO foundation and adds an experimental QAOA simulator path for small routing subproblems.

## Implemented

**Classical foundation**
- CVRP instance generation, serialization, distance matrices and strict solution validation.
- Random-feasible, nearest-neighbour, brute-force and OR-Tools solvers.
- CLI, benchmark harness and recorded classical benchmark data.

**QUBO foundation**
- Position-based single-vehicle TSP QUBO.
- Capacity-constrained clustering QUBO.
- Exact NumPy QUBO solver and QUBO-to-Ising utilities.
- Mathematical formulation and Milestone 1–2 reports.

**Quantum milestone**
- QAOA ansatz execution using Qiskit 2.x and Qiskit Aer.
- COBYLA and SPSA optimizers.
- Shot-based objective evaluation, bitstring decoding and feasible-route sample filtering.
- QAOA implementation notes and tests.

## Important modelling boundary

The position-based route QUBO is a **single-vehicle TSP subproblem**. It does not encode the complete multi-vehicle CVRP or vehicle capacity by itself. Capacity-feasible customer subsets must be prepared before solving, and decoded samples are validated before a route is accepted. The standard X mixer is unconstrained, so QAOA may produce invalid bitstrings; the feasible-sample rate is reported instead of hiding these outcomes.

No quantum speedup is claimed. QAOA is currently an experimental simulator implementation for small subproblems. Hybrid clustering, route stitching, quantum hardware and dashboard functionality remain future work.

## Installation

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e ".[dev,classical,quantum]"
```

For a classical-only installation:

```bash
pip install -e ".[dev,classical]"
```

## Run the classical CLI

```bash
python -m q_route --random 10 --seed 42
```

See `python -m q_route --help` for the available CLI options.

## Run QAOA

```python
from q_route.env import Customer, Depot, CVRPInstance
from q_route.qubo.route_qubo import RouteQUBOBuilder
from q_route.quantum.qaoa import QAOAConfig, QAOASolver

# Small one-vehicle example; both customers fit within capacity.
instance = CVRPInstance(
    name="tiny", depot=Depot(),
    customers=[Customer(1, 1, 0, 2), Customer(2, 0, 2, 2)],
    num_vehicles=1, vehicle_capacity=5,
)
builder = RouteQUBOBuilder(instance)
solver = QAOASolver(QAOAConfig(reps=1, shots=1024, maxiter=80,
                              optimizer="COBYLA", seed=42))
result = solver.solve_route(builder, capacity=instance.vehicle_capacity)
print("Best energy:", result.best_energy)
print("Feasible route:", result.metadata["feasible_route"])
print("Feasible sample rate:", result.metadata["feasible_sample_rate"])
```

Or run the ready-made demo from the repository root:

```bash
python examples/run_qaoa.py
```

Options include `--reps`, `--shots`, `--maxiter`, and `--optimizer SPSA`.

## Command-line interface and cost estimation

Run `python -m q_route` for the interactive builder, or use repeated `--customer X,Y,DEMAND` options to configure customer locations and demand directly. The CLI supports depot coordinates, fleet size, per-vehicle capacity, solver selection, and route-cost rates.

Estimated cost is calculated as:

```text
(total distance × cost per distance unit)
+ (active vehicles × fixed cost per vehicle)
```

See [the CLI guide](docs/CLI_GUIDE.md) for interactive and command-line examples, including the QAOA option and cost configuration.

## Tests

```bash
pytest -q
```

A GitHub Actions workflow runs the tests on Python 3.10, 3.11 and 3.12.

## Repository lineage

The Milestone 1–2 classical/CVRP and QUBO foundation is carried forward from [CybraneX](https://github.com/navadiadharmik05-hub/CybraneX). The additional QAOA implementation and integration notes are in this repository. Confirm upstream ownership and reuse permissions before redistributing or relicensing the carried-forward source.
