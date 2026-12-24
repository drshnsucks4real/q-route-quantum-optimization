# QUBO Formulation for Capacitated Vehicle Routing Problem (CVRP)

**Document Version**: 2.0  
**Date**: 2026-12-07  
**Status**: Milestone 2 Complete (rebuilt)  
**Author**: Q-Route Development Team

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Problem Definition](#problem-definition)
3. [The Full Edge-Based CVRP QUBO (why it explodes)](#the-full-edge-based-cvrp-qubo)
4. [RouteQUBOBuilder: Position-Based Single-Vehicle TSP](#routequbobuilder-position-based-single-vehicle-tsp)
5. [CapacityClusterQUBOBuilder: Capacity-Constrained Clustering](#capacityclusterqubobuilder-capacity-constrained-clustering)
6. [QUBO <-> Ising Conversion](#qubo--ising-conversion)
7. [Exact Solver & Validation](#exact-solver--validation)
8. [Test Results](#test-results)

---

## Executive Summary

This document defines Quadratic Unconstrained Binary Optimization (QUBO)
formulations for the Capacitated Vehicle Routing Problem (CVRP) and records the
rebuilt Milestone 2 implementation in `q_route/qubo/`.

Two complementary formulations are provided:

* **RouteQUBOBuilder** — an exact, position-based single-vehicle TSP QUBO using
  `N_c^2` qubits (9 for N_c=3, 16 for N_c=4). Exact ground-state verification
  against `BruteForceSolver` is feasible up to 16 qubits.
* **CapacityClusterQUBOBuilder** — a capacity-constrained customer-clustering
  QUBO using assignment variables `y_{i,k}` plus binary-encoded slack bits per
  vehicle, turning `<= Q` into an exact equality without blowing up to
  `(N+1)*N*M`.

**Key qubit-scaling result**: the classical edge-based CVRP QUBO needs
`(N+1)*N*M` routing variables plus flow/subroutine-elimination auxiliary
variables. Even for tiny instances (N=3, M=2) this exceeds ~24 qubits, which
prevents exact ground-state verification and local QAOA simulation. The rebuilt
position-based RouteQUBOBuilder stays at or below 16 qubits (N_c<=4), the
target ceiling for exact/NumPy verification.

---

## Problem Definition

**Inputs**:

* `N` = number of customers (indexed 1..N; depot is 0)
* `M` = number of vehicles
* `d_ij` = Euclidean distance from location `i` to location `j`
* `Q` = vehicle capacity (uniform across all vehicles)
* `q_i` = demand at customer `i` (`q_0 = 0` for depot)

**Constraints**:

1. Every customer visited exactly once.
2. Total demand per vehicle `<= Q` (unused vehicles allowed with zero load).
3. Each vehicle's route is a single tour starting/ending at the depot
   (no subtours).
4. Flow conservation / depot return (each vehicle that leaves the depot
   returns to it).

---

## The Full Edge-Based CVRP QUBO (why it explodes)

The textbook edge-based formulation uses binary variables

```
x_{ij}^k = 1 if vehicle k travels directly from i to j, else 0
```

for all `i, j in 0..N` and `k in 0..M-1`, excluding self-loops.

### Variable count

Routing variables: `(N+1) * N * M` (directed edges, excluding the N+1 depot/self
loops per vehicle).

| N | M | Routing vars `~(N+1)*N*M` |
|---|---|---------------------------|
| 3 | 2 | 24 |
| 4 | 2 | 40 |
| 5 | 2 | 60 |

Plus subtour-elimination / flow-conservation auxiliary variables (MTZ
`u_i` discretized to `N` binaries per customer, or flow variables per edge),
pushing the count well beyond 24 even for N=3, M=2.

### Energy

```
E = E_distance + lambda1 * E_visit_once + lambda2 * E_capacity + lambda3 * E_subtour
```

* **Distance**: `sum_{k,i,j} d_ij * x_{ij}^k`
* **Visit-once** (each customer entered exactly once):
  `lambda1 * sum_j (sum_{k,i} x_{ij}^k - 1)^2`
  — note the correct linear term is **-lambda1** (not -2*lambda1); expanding
  `(s_j - 1)^2 = sum x + 2 sum_{pairs} x x - 2 sum x + 1` gives linear
  coefficient `(1 - 2) * lambda1 = -lambda1`.
* **Capacity** (inequality `<= Q`, not equality `== Q`):
  must use slack variables: `sum_i q_i * y_{i,k} + slack_k == Q`, with
  `slack_k` binary-encoded. Writing `(d_k - Q)^2` without slack turns `<= Q`
  into `== Q`, wrongly penalizing underloaded/empty trucks. The diagonal term
  is `q_i^2`, not `q[i]`.
* **Subtour / flow**: flow conservation and depot-return constraints must be
  encoded explicitly; a flat `0.1 * lambda3` surcharge on customer-to-customer
  edges does not enforce them.

### Qubit-count analysis

For N=3, M=2 the routing variables alone are 24. Add MTZ visit-order binaries
(up to N per customer = 6 more) and flow variables, and the total exceeds
24–30 qubits. `2^24 ≈ 16.7M` bitstrings is at the very edge of exact NumPy
enumeration, and `2^30 ≈ 1.1B` is intractable — ruling out exact ground-state
verification and local QAOA simulation for anything beyond trivial sizes.

**Target ceiling**: 16–20 qubits for exact verification. That bound is what
motivates the decomposed formulations below (RouteQUBOBuilder at `N_c^2`
qubits, plus clustering), rather than the monolithic edge QUBO.

---

## RouteQUBOBuilder: Position-Based Single-Vehicle TSP

File: `q_route/qubo/route_qubo.py` — class `RouteQUBOBuilder`.

### Encoding

Binary variables `x_{i,p} in {0, 1}` = 1 if customer `i` (subset index
`0..N_c-1`) is placed at position `p` (`0..N_c-1`) in the route.

Route: `0 (depot) -> route[0] -> route[1] -> ... -> route[N_c-1] -> 0 (depot)`.

The depot (node 0) is fixed at the start and end; it is **not** a decision
variable.

**Qubit count**: `N_c^2` — 4 (N_c=2), 9 (N_c=3), 16 (N_c=4). N_c=5 gives 25,
exceeding the 20-qubit exact-solver ceiling.

### Energy

```
E(x) = E_distance(x) + A * E_onehot(x)
```

#### Distance objective (exact transfer)

* Depot -> first customer (position 0):  `d[0, cust_i] * x_{i,0}`
* Consecutive hops (position p -> p+1):
  `d[cust_i, cust_j] * x_{i,p} * x_{j,p+1}`  for `i != j`
* Last customer (position N_c-1) -> depot: `d[cust_i, 0] * x_{i,N_c-1}`

#### One-hot constraints

**(a) Row** — each customer visited exactly once: `sum_p x_{i,p} = 1`

```
A * (sum_p x_{i,p} - 1)^2
= A * [ sum_p x_{i,p} + 2*sum_{p<p'} x_{i,p} x_{i,p'} - 2*sum_p x_{i,p} + 1 ]
= A * [ -sum_p x_{i,p} + 2*sum_{p<p'} x_{i,p} x_{i,p'} + 1 ]
```

* Linear: **-A** per variable `x_{i,p}`
* Quadratic: **+2A** per pair `(x_{i,p}, x_{i,p'})`
* Offset: **+A** per customer

**(b) Column** — each position filled exactly once: `sum_i x_{i,p} = 1`

Same structure: linear **-A**, quadratic **+2A**, offset **+A** per position.

### Penalty calibration

`A` is auto-calibrated to `max_tour_length + 1`, where `max_tour_length` is a
rigorous upper bound on any feasible tour (N_c * max_edge + 2 * max_depot_edge).
Since `A` exceeds any feasible tour length, **no infeasible bitstring can ever
beat a feasible tour**, so the QUBO ground state is guaranteed to be a valid
permutation when `A` is at least this value.

### Strict decoder

`decode(bits)` checks the **entire bitstring**:

1. Every variable present and binary (no stray / missing bits).
2. Every row sums to exactly 1.
3. Every column sums to exactly 1.

If valid, builds `depot -> customers in position order -> depot` and validates
via `q_route.env.validate_solution()` (coverage + capacity). Returns a
`CVRPSolution` or `None`.

---

## CapacityClusterQUBOBuilder: Capacity-Constrained Clustering

File: `q_route/qubo/cluster_qubo.py` — class `CapacityClusterQUBOBuilder`.

### Encoding

Assignment variables `y_{i,k} in {0, 1}` = 1 if customer `i` assigned to
vehicle `k` (`0..M-1`). **N*M qubits.**

To encode the inequality `load_k <= Q` as an exact equality, add binary-encoded
slack bits per vehicle:

```
sum_i q_i * y_{i,k} + slack_k == Q
slack_k = sum_b 2^b * s_{k,b}
```

**Qubit count**: `N*M + M * slack_bits`, where `slack_bits` is the number of
bits needed to represent `0..scaled_Q`.

#### Demand/capacity GCD scaling

To minimize slack qubits, demands and capacity are scaled by their GCD `g`:

```
scaled_Q = Q / g
scaled_q_i = q_i / g
```

This reduces `slack_bits = ceil(log2(scaled_Q + 1))`.

### Energy

```
E(y, s) = B * E_assignment + C * E_capacity + w * E_proximity
```

**Assignment** (each customer to exactly one vehicle):

```
B * sum_i (sum_k y_{i,k} - 1)^2
= B * sum_i [ -sum_k y_{i,k} + 2*sum_{k<k'} y_{i,k} y_{i,k'} + 1 ]
```
* Linear: **-B**, quadratic: **+2B**, offset: **+B** per customer.

**Capacity** (exact inequality via slack):

```
C * sum_k (sum_i scaled_q_i * y_{i,k} + slack_k - scaled_Q)^2
```

Expands to linear terms in `y` and `s`, quadratic `y-y`, `y-s`, and `s-s`
terms, plus offset `C * scaled_Q^2` per vehicle.

**Proximity objective** (customer-to-depot + pairwise same-vehicle distance):

* `w * d[0,i] * y_{i,k}` (linear)
* `w * d[i,j] * y_{i,k} * y_{j,k}` for `i < j` (quadratic)

### Strict decoder

`decode(bits)` checks every variable present/binary/no strays, verifies each
customer assigned to exactly one vehicle, and checks `d_k <= Q` for every
vehicle (unused/empty vehicles allowed with zero load and zero capacity
penalty). Overloaded assignments are rejected. Validates via
`validate_solution()`.

---

## QUBO <-> Ising Conversion

File: `q_route/qubo/ising.py` — `qubo_to_ising`, `evaluate_ising`,
`ising_to_pauli_terms`, `x_to_z`, `z_to_x`.

### Mapping

Using the spin-binary substitution `x_i = (1 - Z_i) / 2`, a QUBO

```
E(x) = sum_i a_i x_i + sum_{i<j} b_ij x_i x_j + offset
```

maps to the Ising Hamiltonian

```
E(Z) = sum_i h_i Z_i + sum_{i<j} J_ij Z_i Z_j + ising_offset
```

with:

```
h_i         = -a_i / 2 - sum_{j in N(i)} b_ij / 4
J_ij        = b_ij / 4
ising_offset = offset + sum_i a_i / 2 + sum_{i<j} b_ij / 4
```

Diagonal quadratics `b_ii x_i^2 = b_ii x_i` are folded into the linear term.

### Output

* `h`: {qubit_index: linear Z coefficient}
* `J`: {(i, j): ZZ coefficient}, i < j
* `ising_offset`: constant shift

`ising_to_pauli_terms(n_qubits, h, J, ising_offset)` returns Qiskit-2.x-ready
`(pauli_string, coeff)` tuples consumable by `SparsePauliOp.from_list` once
Qiskit is added (the module itself imports neither Qiskit nor SciPy).

The conversion is **energy-exact**: `evaluate_ising(h, J, offset, z)` equals
`qubo_energy(Q, offset, x)` (with `z = 1 - 2x`) across all `2^n` bitstrings,
verified to `< 1e-9` max error in tests.

---

## Exact Solver & Validation

File: `q_route/qubo/exact_solver.py` — class `ExactQUBOSolver`.

Vectorized NumPy exact solver enumerating all `2^n` bitstrings in chunks
(`chunk_size` bounds memory). Practical limit `n <= 20` (~1M bitstrings).
Returns the ground-state bitstring, minimum energy, and top-k lowest-energy
states. **Zero SciPy dependency** — pure NumPy.

### Validation approach

Ground-state verification is performed against Milestone 1's
`q_route.solvers.classical.BruteForceSolver` on real `CVRPInstance` problems:

* `RouteQUBOBuilder` ground state matches `BruteForceSolver` optimal distance
  (within `1e-6`) for N_c = 2, 3, 4 (4, 9, 16 qubits) across multiple seeds,
  and every result passes `validate_solution()`.
* Every infeasible bitstring has strictly higher energy than the optimal
  feasible route (the feasible optimum is the unique ground state).
* `CapacityClusterQUBOBuilder` ground state satisfies `d_k <= Q`, gives zero
  capacity penalty to valid underloaded/empty trucks, and strictly penalizes
  overloaded assignments.
* `qubo_to_ising` matches QUBO energy across all `2^n` bitstrings
  (max error < 1e-9).

---

## Test Results

```
$ pytest -v
101 passed
```

Breakdown:

| Suite | Tests | Status |
|-------|-------|--------|
| Milestone 1 (env + classical solvers) | 84 | passed |
| Milestone 2 QUBO | 17 | passed |
| **Total** | **101** | **passed** |

Qubit counts tested in `RouteQUBOBuilder`:
* N_c = 2 → **4 qubits**
* N_c = 3 → **9 qubits**
* N_c = 4 → **16 qubits** (upper ceiling for exact verification)

Verified optimality gap against `BruteForceSolver`: **0.0** (within `1e-6`)
on all 9 single-vehicle instances (3 sizes × 3 seeds). Every infeasible
bitstring strictly above the feasible optimum.

---

## References

* Lucas, A. (2014). "Ising formulations of many NP problems."
* Miller, C. E., Tucker, A. W., & Zemlin, R. A. (1960). MTZ subtour elimination.
* Hadfield, S., et al. (2019). "From the Ising Model to QAOA."
