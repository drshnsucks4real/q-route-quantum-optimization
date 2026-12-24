# Q-Route CLI Guide

The Q-Route command line lets you build or load a CVRP instance, choose a solver, and estimate operating cost.

## Start the interactive builder

From the repository root:

```powershell
python -m q_route
```

The interactive flow asks for:
1. Number of vehicles and capacity per vehicle.
2. Depot coordinates.
3. Manual customer entry or random customer generation.
4. Solver selection.
5. Cost per distance unit, fixed cost per active vehicle, and currency.

For manual entry, enter one customer per line as:

```text
x, y, demand
```

For example, 12.5,8,40 means a customer at X=12.5, Y=8 with demand 40. Press Enter on an empty customer line when finished.

## Configure everything with command-line arguments

You can define each customer with a repeated --customer option. Customer IDs are assigned in the order entered.

```powershell
python -m q_route --name morning-delivery --depot 0,0 --customer 2,4,100 --customer 5,2,150 --customer 7,8,120 --vehicles 2 --capacity 350 --solver ortools --cost-per-distance 12 --fixed-vehicle-cost 50 --currency INR --verbose
```

The above example represents a depot at (0,0), three customers, two vehicles, and capacity 350 per vehicle.

### Random customer locations

```powershell
python -m q_route --random 10 --layout clustered --vehicles 3 --capacity 300 --seed 42 --solver all
```

You can also move the random instance's depot with --depot X,Y.

### Load a saved instance

```powershell
python -m q_route --file instance.json --vehicles 3 --capacity 400 --solver ortools
```

The --vehicles and --capacity flags override the values stored in the JSON file.

## Solver choices

| Solver | Use |
|---|---|
| all | Run available classical baselines; brute force is skipped above 8 customers |
| random | Random feasible assignment |
| nn | Nearest-neighbour heuristic |
| bruteforce | Exact classical search for small instances (up to 8 customers) |
| ortools | Google OR-Tools CVRP solver |
| qaoa | Qiskit QAOA on the local Aer simulator |

The QAOA adapter currently supports **one vehicle only**, and all customers in that run must fit within that vehicle's capacity. It solves a position-encoded single-route TSP QUBO; it is not yet a complete multi-vehicle quantum CVRP solver. Install the quantum dependencies before selecting it:

```powershell
pip install -e ".[quantum]"
```

Example QAOA command:

```powershell
python -m q_route --depot 0,0 --customer 1,0,2 --customer 0,2,2 --vehicles 1 --capacity 5 --solver qaoa --qaoa-reps 1 --qaoa-shots 512 --qaoa-maxiter 40 --qaoa-optimizer COBYLA
```

## Cost calculation

For every feasible solution, Q-Route reports estimated route cost using:

```text
Estimated total cost =
    (total travelled distance × cost per distance unit)
    + (number of active vehicles × fixed cost per vehicle)
```

A vehicle is active when its route has at least one customer. Empty vehicles incur no fixed charge.

Example:
- Total travelled distance: 42 distance units
- Cost per distance unit: INR 12
- Active vehicles: 2
- Fixed cost per active vehicle: INR 50

Estimated cost = (42 × 12) + (2 × 50) = **INR 604**.

Configure the cost inputs with:
- --cost-per-distance RATE
- --fixed-vehicle-cost AMOUNT
- --currency CODE

The distance unit follows the coordinate unit. When coordinates represent kilometres, the rate is a cost per kilometre. This is a configurable estimate, not a detailed fuel, toll, driver-wage, or accounting model.

## Useful options

```powershell
python -m q_route --help
```

Use --save output.json to save the configured instance and --verbose to display each vehicle's route and cost breakdown.
