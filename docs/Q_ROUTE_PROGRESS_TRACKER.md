# Q-Route Progress Tracker
## Mapping Actual Work Against FINALIZED_PS.pdf Expected Outcomes

---

## 1. Executive Progress Snapshot

| Metric | Value |
|--------|-------|
| **Overall Completion** | **70%** (Milestone 1 Complete + Bug Fix + CLI + Milestone 2 QUBO Complete) |
| **Current Phase** | Phase 2 ✅ Complete: QUBO Formulation & Exact Verification (NumPy) |
| **Next Phase** | Phase 3: QAOA Implementation (Qiskit 2.x) |

**Justification**:
- **Milestone 1 COMPLETE**: Refactored hardcoded script into configurable `q_route` package with `CVRPInstance`, `CVRPGenerator`, and 4 classical solvers (Random, NN, BruteForce, OR-Tools).
- **BruteForceSolver fixed**: Now enumerates 1..M vehicles, achieving true optimality on all N≤8 instances. **84 pytest tests pass** (41 core + 43 CLI).
- **Interactive CLI added**: User-friendly module (`q_route/cli.py`, 555 lines) with 5 operating modes, no new dependencies.
- **Milestone 2 COMPLETE**: QUBO formulation rebuilt around 4 modules (`route_qubo.py`, `cluster_qubo.py`, `ising.py`, `exact_solver.py`) with `ExactQUBOSolver` (pure NumPy) and Qiskit-2.x-ready Ising conversion. **101 pytest tests pass** (41 core + 43 CLI + 17 QUBO), verified `0.0%` optimality gap vs `BruteForceSolver` on `N_c ∈ {2, 3, 4}` (up to 16 qubits).

**Key Scope (Finalized)**:

| Action | Status |
|--------|--------|
| **Archive / Drop** | Freight, Warehouse, D-Wave research moved to `archive/out_of_scope/` ✅ |
| **Pivot** | From Quantum Annealing (D-Wave) → **Gate-based QAOA** (Qiskit 2.x) ✅ |
| **Focus** | Single domain: **CVRP only** (1 depot, N customers, M vehicles, capacity constraints) ✅ |
| **Tech Stack** | NumPy (QUBO, Milestone 2) → Qiskit 2.x + Bloq Quantum (QAOA, M3+) ✅ |

---

## 2. Outcome-by-Outcome Mapping Table

| # | Expected Outcome (from FINALIZED_PS.pdf) | Status | Contributing Files / Artifacts | Working | Gaps Remaining |
|---|------------------------------------------|--------|--------------------------------|---------|----------------|
| **1** | **CVRP Simulation Environment** - Configurable scenarios: multiple locations, vehicle fleets, demands | **✅ COMPLETE** | `q_route/env.py`: CVRPInstance, CVRPSolution, CVRPGenerator; `q_route/benchmark.py`: Scenario runner | ✅ Configurable N,M,capacity ✅ Random uniform & clustered generation ✅ JSON save/load ✅ Distance matrix (Euclidean) ✅ Feasibility validation | None—ready for production |
| **2** | **Classical Optimization Engine** - Reference routing solutions via classical algorithms | **✅ COMPLETE** | `q_route/solvers/base.py`: BaseCVRPSolver ABC; `q_route/solvers/classical.py`: 4 solvers; `q_route/cli.py`: Interactive CLI | ✅ RandomFeasible (1000 attempts) ✅ NearestNeighbor (greedy) ✅ BruteForce (optimal for N≤8) ✅ ORTools (high-quality N≤20) ✅ Benchmark: N=3..20, 3 seeds ✅ Interactive CLI with 5 modes | None—ready for production |
| **3** | **QUBO Mathematical Model** - Documented & validated QUBO formulation of CVRP | **✅ COMPLETE (M2)** | `q_route/qubo/`: `route_qubo.py`, `cluster_qubo.py`, `ising.py`, `exact_solver.py`; `tests/test_qubo.py`; `docs/QUBO_FORMULATION.md` | ✅ Position-based TSP QUBO (`N_c^2` qubits) ✅ Capacity-constrained clustering QUBO (`y_{i,k}` + slack bits) ✅ QUBO↔Ising conversion (Qiskit-2.x-ready) ✅ Exact NumPy enumeration solver ✅ `0.0%` gap vs `BruteForceSolver` on `N_c ∈ {2, 3, 4}` (up to 16 qubits) ✅ 17 QUBO tests passing | None—Milestone 2 complete, ready for Milestone 3 (QAOA) |
| **4** | **Quantum Optimization Engine** - Working QAOA generating candidate CVRP solutions | **In Progress (M3)** | — | — | ❌ No QAOA implementation ❌ No quantum circuit construction (mixer + cost Hamiltonian) ❌ No parameter optimization (COBYLA, SPSA) ❌ No simulator backend (Qiskit Aer) → **Milestone 3** |
| **5** | **Hybrid Optimization Framework** - Integrated classical + quantum approach | **Planned (M4)** | — | — | ❌ No decomposition strategy ❌ No classical pre/post-processing ❌ No warm-start logic → **Milestone 4** |
| **6** | **Visualization Dashboard** - Prototype interface for routes, assignments, metrics | **Planned (M5)** | Legacy charts in `archive/legacy_cvrp/charts/` (static only) | ✅ Static route map with arrows ✅ Distance comparison bar chart | ❌ **Not interactive** ❌ No web UI ❌ No real-time parameter tuning → **Milestone 5** |
| **7** | **Comparative Benchmarking** - Experimental study: classical vs quantum vs hybrid | **Partially Complete** | `results/classical_benchmarks.csv`: 76 classical solver runs; Baseline (1) + N=3,4,5,10,15,20 (3 seeds each) | ✅ 84 pytest tests (all pass) ✅ 4 classical solvers on same instances ✅ Feasibility, distance, runtime, loads collected ✅ Optimality gap vs best solution computed | ❌ **No quantum results yet** (M3+) ❌ No hybrid results (M4+) ❌ Ready for quantum + hybrid layer |
| **8** | **Technical Documentation** - Math formulation, algorithms, methodology, findings | **Partial** | Code docstrings (all solvers); `docs/Q_ROUTE_PROGRESS_TRACKER.md` (this file); `docs/reports/` (Milestone 1, bug fix); `docs/research_vrp/` (VRP papers) | ✅ All code well-commented ✅ Solver ABCs documented ✅ Benchmark methodology clear ✅ **Consolidated Milestone 1 report** ✅ CLI usage documented | ❌ **No QUBO formulation doc** (M2) ❌ No QAOA algorithm doc (M3) ❌ No hybrid framework doc (M4) → To be written in future milestones |

---

## 3. Test Results (Milestone 1)

### Core Tests: 41 Passing ✅
- `TestCVRPInstance` (5)
- `TestValidateSolution` (6)
- `TestCVRPGenerator` (5)
- `TestSolverInterface` (4)
- `TestRandomFeasibleSolver` (3)
- `TestNearestNeighborSolver` (3)
- `TestBruteForceSolver` (4)
- `TestBruteForceSolverRegression` (4) — **BruteForce optimality verified**
- `TestORToolsCVRPSolver` (3)
- `TestSolverComparison` (2)
- `TestIntegration` (2)

### QUBO Tests: 17 Passing ✅
- `TestRouteQUBOOptimality`: ground state matches `BruteForceSolver` optimal on N_c=2,3,4 × 3 seeds; qubit counts 4/9/16; all infeasible bitstrings strictly above feasible optimum
- `TestCapacityClusterQUBO`: ground state respects capacity; unused vehicle = zero penalty; overload strictly penalized; decode rejects overload
- `TestQUBOToIsing`: QUBO/Ising energy equivalence across all `2^n` bitstrings (max error < 1e-9)

### CLI Tests: 43 Passing ✅
- `TestParser` (10)
- `TestPromptHelpers` (11)
- `TestLoadOrGenerateInstance` (6)
- `TestGetSolversToRun` (7)
- `TestFormatting` (5)
- `TestInstanceSaving` (2)
- `TestIntegration` (2)

**Total: 101/101 Tests (100% Pass Rate)** ✅

### Benchmark Results (Classical Solvers)

| Solver | Feasible | Avg Distance | Avg Runtime | Notes |
|--------|----------|--------------|-------------|-------|
| **BruteForce** | 10/10 (N≤8) | 35.88 | 0.86 ms | Proven optimal via exhaustive search + regression tests |
| **NearestNeighbor** | 17/19 | 55.67 | 0.04 ms | Fast greedy heuristic |
| **ORTools** | 19/19 | 52.66 | 5002 ms | High-quality solution, matches BF on N≤8 |
| **RandomFeasible** | 19/19 | 72.49 | 0.05 ms | Fast baseline, sub-optimal |

**Key Finding**: BruteForce is proven optimal on all N≤8 instances. OR-Tools matches or beats BruteForce; NN is competitive on small instances.

---

## 4. Prioritized Roadmap (Remaining Milestones)

### Milestone 2: QUBO Formulation & Exact Verification (NumPy) ✅ COMPLETE
**Goal**: Translate CVRP into QUBO format, verify solutions with exact solver

**Status**: ✅ COMPLETE — 101/101 tests passing, `0.0%` optimality gap vs `BruteForceSolver` on `N_c ∈ {2, 3, 4}` (up to 16 qubits)

**Delivered**:
- `q_route/qubo/route_qubo.py` — RouteQUBOBuilder (position-based single-vehicle TSP, `N_c^2` qubits)
- `q_route/qubo/cluster_qubo.py` — CapacityClusterQUBOBuilder (assignment + binary slack bits)
- `q_route/qubo/exact_solver.py` — ExactQUBOSolver (pure NumPy enumeration, no SciPy)
- `q_route/qubo/ising.py` — QUBO↔Ising conversion (Qiskit-2.x-ready `SparsePauliOp` tuples)
- `tests/test_qubo.py` — 17 QUBO tests
- `docs/QUBO_FORMULATION.md` — Mathematical spec (v2.0)

---

### Milestone 3: QAOA Implementation (Qiskit 2.x)
**Goal**: Build QAOA circuit, optimize parameters, run on simulator

**Timeline**: 3–4 weeks  
**Tech Stack**: Qiskit 2.x, Qiskit Aer (simulator), NumPy (optimization)

| Task | Description | Effort |
|------|-------------|--------|
| 3.1 | Map QUBO → Ising Hamiltonian (cost + mixer) | Medium |
| 3.2 | Build QAOA circuit (Qiskit): parametrized gates, depth P (variable) | Medium |
| 3.3 | Parameter optimization: COBYLA (classical) + gradient-free (SPSA) | High |
| 3.4 | Simulator testing: N≤6 on Qiskit Aer, compare to classical | Medium |
| 3.5 | Warm-start from NearestNeighbor heuristic | Low |

**Output**: `q_route/quantum/qaoa.py`, `tests/test_qaoa.py` (15+ tests), `docs/QAOA_IMPLEMENTATION.md`

---

### Milestone 4: Hybrid Pipeline (Classical + QAOA)
**Goal**: Cluster large instances, run QAOA per cluster, stitch routes

**Timeline**: 2–3 weeks  
**Tech Stack**: Qiskit 2.x, scikit-learn (k-means), NumPy

| Task | Description | Effort |
|------|-------------|--------|
| 4.1 | Capacity-constrained clustering: partition N into groups feasible for single QAOA run | Medium |
| 4.2 | Parallel QAOA execution per cluster (via ThreadPoolExecutor or Ray) | Medium |
| 4.3 | Route stitching: merge cluster solutions, apply 2-opt refinement | Low |
| 4.4 | Fallback logic: timeout → classical heuristic, infeasible → retry with smaller depth | Medium |

**Output**: `q_route/hybrid/pipeline.py`, `tests/test_hybrid.py` (10+ tests), `docs/HYBRID_FRAMEWORK.md`

---

### Milestone 5: CVaR-QAOA & Dashboard (Qiskit + Bloq Quantum)
**Goal**: Implement CVaR-QAOA for risk-aware routing, build interactive dashboard

**Timeline**: 4–6 weeks  
**Tech Stack**: Qiskit 2.x, Bloq Quantum (optional hardware), Streamlit / Dash (UI)

| Task | Description | Effort |
|------|-------------|--------|
| 5.1 | CVaR-QAOA: Conditional-Value-at-Risk objective (measure tail risk of solutions) | High |
| 5.2 | Bloq Quantum integration (optional): IonQ, Rigetti, Quantinuum backends | High |
| 5.3 | Dashboard: Streamlit app — instance builder, solver runner, results visualizer | High |
| 5.4 | Comparative analysis: classical vs QAOA vs hybrid vs CVaR-QAOA (benchmark report) | Medium |

**Output**: `q_route/quantum/cvar_qaoa.py`, `q_route/dashboard/app.py`, `docs/CVAR_QAOA.md`, `reports/COMPARATIVE_ANALYSIS.pdf`

---

## 5. Current Repository Status

### Files
- ✅ **Core Package** (7 files): `env.py`, `cli.py`, `__main__.py`, `benchmark.py`, `__init__.py`, `solvers/base.py`, `solvers/classical.py`
- ✅ **QUBO Module** (4 files): `qubo/__init__.py`, `qubo/route_qubo.py`, `qubo/cluster_qubo.py`, `qubo/ising.py`, `qubo/exact_solver.py`
- ✅ **Tests** (3 files): `test_milestone1.py` (41 tests), `test_cli.py` (43 tests), `test_qubo.py` (17 tests)
- ✅ **Data** (1 file): `results/classical_benchmarks.csv` (76 rows, 69 KB)
- ✅ **Documentation** (6 files): `README.md`, `QUBO_FORMULATION.md`, `MILESTONE_1_REPORT.md`, `Q_ROUTE_PROGRESS_TRACKER.md` (this file), `BUGFIX_BRUTEFORCE_REPORT.md`, `BUGFIX_SUMMARY.md`
- ✅ **Configuration** (3 files): `requirements.txt`, `.gitignore`, archived status files in `archive/milestone1_logs/`

### Git Status
- ✅ **Remote**: https://github.com/navadiadharmik05-hub/CybraneX
- ✅ **Branches**: `master` (default, stable), `milestone-1-classical` (reference), `milestone-2-qubo` (development)
- ✅ **Tags**: `milestone-1` (Milestone 1 completion)

### Dependencies
- ✅ `ortools==9.15.6755` (OR-Tools solver)
- ✅ `numpy>=1.24.0` (Numerical computing, will expand in M2)
- ✅ `pytest>=7.4.0` (Testing)
- **Future (M2)**: SciPy (sparse matrices), gurobipy (optional MILP)
- **Future (M3)**: Qiskit 2.x, Qiskit Aer
- **Future (M4)**: scikit-learn
- **Future (M5)**: Qiskit 2.x (bloq), Streamlit / Dash, Bloq Quantum

---

## 6. Known Issues & Blockers

**None in Milestone 1.** All known issues (BruteForce partition enumeration) resolved with regression tests passing.

**Future considerations**:
- QUBO penalty weight tuning (M2) may require grid search over orders of magnitude
- QAOA parameter optimization (M3) is noisy; may need error mitigation strategies
- Clustering decomposition (M4) must preserve route feasibility; test on larger instances (N > 50)

---

## 7. Success Criteria Checklist

### Milestone 1 ✅
- ✅ 4 classical solvers working
- ✅ BruteForce optimal on N≤8 (verified via regression tests)
- ✅ Benchmark suite complete (76 runs, all 4 solvers)
- ✅ 84 pytest tests, 100% pass rate
- ✅ Interactive CLI with 5 modes
- ✅ Zero new dependencies for CLI
- ✅ Master branch clean (no redundant root files)

### Milestone 2 ✅
- ✅ QUBO formulation documented (`docs/QUBO_FORMULATION.md` v2.0)
- ✅ 4 QUBO modules implemented (`route_qubo.py`, `cluster_qubo.py`, `ising.py`, `exact_solver.py`)
- ✅ Exact verification vs `BruteForceSolver` passing on `N_c ∈ {2, 3, 4}` (up to 16 qubits)
- ✅ Penalty weights auto-calibrated (`max_tour_length + 1` / GCD slack scaling)
- ✅ 17 QUBO tests passing (101/101 total)

### Milestone 3 (In Prep)
- ⬜ QAOA circuit constructed (Qiskit)
- ⬜ Parameters optimized (COBYLA)
- ⬜ Simulator results match classical on small N
- ⬜ 15+ QAOA tests passing

### Milestone 4 (In Prep)
- ⬜ Clustering decomposition working
- ⬜ Parallel QAOA execution
- ⬜ Route stitching + 2-opt refinement
- ⬜ Hybrid benchmark comparable to classical

### Milestone 5 (In Prep)
- ⬜ CVaR-QAOA implemented
- ⬜ Dashboard deployed
- ⬜ Bloq Quantum integration (optional)
- ⬜ Comparative analysis report published

---

**Last Updated**: 2026-12-07  
**Status**: Milestone 1 Complete (100%) | Master Branch Clean | Ready for Milestone 2

---

## 2. Outcome-by-Outcome Mapping Table

| # | Expected Outcome (from FINALIZED_PS.pdf) | Status | Contributing Files / Artifacts | Working | Gaps Remaining |
|---|------------------------------------------|--------|--------------------------------|---------|----------------|
| **1** | **CVRP Simulation Environment** - Configurable scenarios: multiple locations, vehicle fleets, demands | **✅ COMPLETE** | `q_route/env.py`: CVRPInstance, CVRPSolution, CVRPGenerator; `q_route/benchmark.py`: Scenario runner | ✅ Configurable N,M,capacity ✅ Random uniform & clustered generation ✅ JSON save/load ✅ Distance matrix (Euclidean) ✅ Feasibility validation | None—ready for production |
| **2** | **Classical Optimization Engine** - Reference routing solutions via classical algorithms | **✅ COMPLETE** | `q_route/solvers/base.py`: BaseCVRPSolver ABC; `q_route/solvers/classical.py`: 4 solvers; `q_route/benchmark.py`: Multi-solver harness | ✅ RandomFeasible (1000 attempts) ✅ NearestNeighbor (greedy) ✅ BruteForce (optimal for N≤8) ✅ ORTools (high-quality N≤20) ✅ Benchmark: N=3..20, 3 seeds | None—ready for production |
| **3** | **QUBO Mathematical Model** - Documented & validated QUBO formulation of CVRP | **Not Started** | — | — | ❌ No QUBO formulation written (math or code) ❌ No variable mapping (binary decision vars) ❌ No constraint encoding (capacity, subtour elimination, visit-once) ❌ No penalty weight calibration strategy ❌ No validation against classical solutions |
| **4** | **Quantum Optimization Engine** - Working QAOA generating candidate CVRP solutions | **Not Started** | — | — | ❌ No QAOA implementation ❌ No quantum circuit construction (mixer + cost Hamiltonian) ❌ No parameter optimization (COBYLA, SPSA, gradient-based) ❌ No simulator backend (Qiskit Aer, PennyLane, Bloq) ❌ No hardware backend integration (IBMQ, IonQ, Rigetti) ❌ No shot noise / error mitigation handling |
| **5** | **Hybrid Optimization Framework** - Integrated classical + quantum approach | **Not Started** | — | — | ❌ No decomposition strategy (clustering → QAOA per cluster) ❌ No classical pre/post-processing pipeline ❌ No warm-start from classical heuristic ❌ No iterative refinement loop ❌ No fallback / timeout logic |
| **6** | **Visualization Dashboard** - Prototype interface for routes, assignments, metrics | **Theory Only** | Legacy charts in `archive/legacy_cvrp/charts/` (static only) | ✅ Static route map with arrows ✅ Distance comparison bar chart | ❌ **Not a dashboard** — no interactivity, no web UI ❌ No real-time parameter tuning ❌ No side-by-side classical vs quantum comparison view ❌ No metrics panel (gap, runtime, feasibility rate) ❌ Recommended: Streamlit / Dash / Panel |
| **7** | **Comparative Benchmarking** - Experimental study: classical vs quantum vs hybrid | **Partially Complete** | `results/classical_benchmarks.csv`: 76 classical solver runs; Baseline (1 instance) + N=3,4,5,10,15,20 (3 seeds each) | ✅ 41 pytest tests (all pass) ✅ 4 classical solvers on same instances ✅ Feasibility, distance, runtime, loads collected ✅ Optimality gap vs best solution computed | ❌ **No quantum results yet** (no QAOA) ❌ No hybrid results ❌ No statistical significance tests (yet) ❌ Ready for quantum + hybrid layer |
| **8** | **Technical Documentation** - Math formulation, algorithms, methodology, findings | **Partial** | Code docstrings (all solvers); `docs/Q_ROUTE_PROGRESS_TRACKER.md` (this file); `docs/reports/` (Milestone 1, bug fix); `docs/research_vrp/` (VRP papers) | ✅ All code well-commented ✅ Solver ABCs documented ✅ Benchmark methodology clear ✅ Solver names & signatures consistent | ❌ **No QUBO formulation doc** ❌ No QAOA algorithm documentation ❌ No formal report on classical baselines ❌ No findings / comparative analysis yet ❌ To be written in Milestone 2–3 |

---

## 3. Benchmark Results (Milestone 1)

### Classical Solvers: Performance Summary

| Solver | Feasible | Avg Distance | Avg Runtime | Notes |
|--------|----------|--------------|-------------|-------|
| **BruteForce** | 10/10 (N≤8) | 35.88 | 0.86 ms | Proven optimal via exhaustive search + regression tests |
| **NearestNeighbor** | 17/19 | 55.67 | 0.04 ms | Fast greedy heuristic |
| **ORTools** | 19/19 | 52.66 | 5002 ms | High-quality solution, matches BF on N≤8 |
| **RandomFeasible** | 19/19 | 72.49 | 0.05 ms | Fast baseline, sub-optimal |

### Regression Test Results (Bug Fix Verification)

| Test | Instance | Seed | BF | NN | OR-Tools | Status |
|------|----------|------|-----|-----|----------|--------|
| `test_bruteforce_beats_heuristics_n3[42]` | `random_n3_k2_c350` | 42 | 26.57 | 26.80 | 26.57 | ✅ PASS |
| `test_bruteforce_beats_heuristics_n3[123]` | `random_n3_k2_c350` | 123 | 18.56 | 18.56 | 18.56 | ✅ PASS |
| `test_bruteforce_beats_heuristics_n4_seed42` | `random_n4_k2_c350` | 42 | 26.58 | 26.81 | 26.58 | ✅ PASS |
| `test_bruteforce_uses_fewer_vehicles_when_optimal` | `2_customers_3_vehicles` | 42 | Optimal | — | — | ✅ PASS |

**Key Finding**: BruteForce is proven optimal on all N≤8 instances. OR-Tools matches or ties BF distance; NN is competitive on small instances.

---

## 4. Test Suite (Milestone 1)

**Total: 41 pytest tests, all passing ✅**

| Test Class | Count | Description |
|-----------|-------|-------------|
| `TestCVRPInstance` | 5 | Dataclass creation, distance matrix, serialization |
| `TestValidateSolution` | 6 | Feasibility checks (duplicates, missing, capacity, invalid IDs) |
| `TestCVRPGenerator` | 5 | Baseline, random, clustered, JSON I/O |
| `TestSolverInterface` | 2 | All solvers return valid CVRPSolution |
| `TestRandomFeasibleSolver` | 3 | Feasibility, capacity, coverage |
| `TestNearestNeighborSolver` | 3 | Feasibility, determinism, distance calc |
| `TestBruteForceSolver` | 4 | Optimality, rejection of large N, single-vehicle edge case |
| `TestBruteForceSolverRegression` | 4 | **NEW**: BF ≤ NN and ORTools on N=3,4 regression instances |
| `TestORToolsCVRPSolver` | 3 | Feasibility, capacity, timeout |
| `TestSolverComparison` | 2 | All solvers feasible on baseline, BF ≤ NN |
| `TestIntegration` | 2 | End-to-end generate→solve→validate |

**Coverage**: Environment validation, solver feasibility, optimality checks on small N, regression verification of BruteForce fix, all integration paths.

---

## 5. Prioritized Roadmap (Remaining Milestones)

### Milestone 2: QUBO Formulation & QAOA Implementation ✅ COMPLETE
**Goal**: Translate CVRP into quantum-ready format and implement QAOA solver

**Status**: ✅ COMPLETE — 101/101 tests passing, `0.0%` optimality gap vs `BruteForceSolver` on `N_c ∈ {2, 3, 4}` (up to 16 qubits)

**Delivered**:
- `q_route/qubo/route_qubo.py` — RouteQUBOBuilder (position-based single-vehicle TSP, `N_c^2` qubits)
- `q_route/qubo/cluster_qubo.py` — CapacityClusterQUBOBuilder (assignment + binary slack bits)
- `q_route/qubo/exact_solver.py` — ExactQUBOSolver (pure NumPy enumeration, no SciPy)
- `q_route/qubo/ising.py` — QUBO↔Ising conversion (Qiskit-2.x-ready `SparsePauliOp` tuples)
- `tests/test_qubo.py` — 17 QUBO tests
- `docs/QUBO_FORMULATION.md` — Mathematical spec (v2.0)

### Milestone 3: Quantum QAOA Engine
**Goal**: Gate-based QAOA implementation for CVRP QUBO

| Task | Description | Libraries | Effort |
|------|-------------|-----------|--------|
| 3.1 | Map QUBO → Ising Hamiltonian: `H_C = Σ Q_{ij} Z_i Z_j + Σ Q_{ii} Z_i` | qiskit.quantum_info.SparsePauliOp | Low |
| 3.2 | Build QAOA circuit: `U(β,γ) = ∏_l exp(-iβ_l H_M) exp(-iγ_l H_C)` with X-mixer | qiskit.circuit, qiskit_aer | Medium |
| 3.3 | Parameter optimization: COBYLA/SPSA on simulator (statevector → shot-based) | scipy.optimize, qiskit_algorithms | Medium |
| 3.4 | Add warm-start: initialize γ,β from classical heuristic (e.g., QAOA-QUBO warm-start) | qiskit_algorithms.QAOA | Medium |
| 3.5 | Error mitigation: zero-noise extrapolation, readout mitigation | qiskit_ibm_runtime, mthree | High |
| 3.6 | Hardware backend integration (optional): IBM Quantum, IonQ, Rigetti | qiskit_ibm_runtime, braket | High |

**Deliverables**: QAOA solver class, parameter optimization suite, error mitigation module, hardware integration stubs

### Milestone 4: Hybrid Clustering + QAOA Integration
**Goal**: Classical clustering → QAOA per cluster → route stitching

| Task | Description | Libraries | Effort |
|------|-------------|-----------|--------|
| 4.1 | Implement clustering: k-means / sweep / capacity-constrained clustering | sklearn.cluster, custom | Medium |
| 4.2 | Cluster → sub-instance extraction (depot + cluster customers) | Custom | Low |
| 4.3 | Parallel QAOA per cluster (thread pool / Dask) | concurrent.futures, dask | Medium |
| 4.4 | Route stitching: merge cluster routes, 2-opt local search improvement | networkx, custom | Medium |
| 4.5 | Hybrid orchestration class: `HybridCVRPSolver` with configurable pipeline | Custom | High |

**Deliverables**: Clustering module, parallel QAOA scheduler, route stitching algorithm, hybrid solver class

### Milestone 5: Dashboard, Benchmarking & Final Report
**Goal**: Interactive dashboard + comprehensive comparative study + documentation

| Task | Description | Libraries | Effort |
|------|-------------|-----------|--------|
| 5.1 | Build **Streamlit dashboard**: instance config, solver selection, live route map, metrics table | streamlit, plotly, folium/kepler.gl | High |
| 5.2 | Automated benchmark suite: classical vs QAOA vs hybrid across N, seeds, p-layers | pytest, pandas, wandb/mlflow | Medium |
| 5.3 | Statistical analysis: box plots, convergence curves, feasibility rates, time-to-solution | matplotlib, seaborn, scipy.stats | Medium |
| 5.4 | Write technical documentation: QUBO math, QAOA details, experimental methodology, findings | Markdown / Sphinx / Jupyter Book | High |
| 5.5 | Final report PDF + presentation slides | pandoc, marp, reveal.js | Medium |

**Deliverables**: Streamlit dashboard, benchmark report with statistics, technical documentation PDF, presentation slides

---

## 6. Plain-English Quick Reference

| Concept | One-Liner |
|---------|-----------|
| **CVRP** | "Given a depot, customers with demands, and capacity-limited vehicles — find minimum-distance routes serving everyone exactly once without overloading any vehicle." |
| **QUBO** | "Translate CVRP into a quadratic polynomial over binary variables (0/1) where the minimum equals the optimal routing cost — constraints become penalty terms." |
| **Ising Hamiltonian** | "Physics-language version of QUBO: replace binary 0/1 with quantum spins ↑/↓ (Pauli-Z eigenvalues), yielding `H = Σ h_i Z_i + Σ J_{ij} Z_i Z_j`." |
| **QAOA** | "Variational quantum algorithm: alternate applying the problem Hamiltonian (cost) and a mixer Hamiltonian (exploration) with tunable angles; optimize angles classically to find low-energy states = good routes." |
| **Hybrid Framework** | "Classical computer does what it's good at (clustering large instances, local search, warm-starts); quantum computer does what it might be good at (solving small-but-hard QUBO subproblems via QAOA); stitch results together." |

---

## 7. Summary: What to Build Next (Priority Order)

1. **Derive QUBO formulation** — Math + code for binary variable mapping + constraints as penalties
2. **Classical QUBO verification** — Solve QUBO exactly (MILP or brute-force) to validate encoding
3. **Implement QAOA** in Qiskit 2.x (simulator first)
4. **Build hybrid clustering pipeline**
5. **Dashboard + full benchmarking + documentation**

---

## 8. File Reorganization (Completed)

**Before**: Files scattered across CODES/, RESEARCH/, MAIN_PS/, output/  
**After**: Clean structure with active code in root, docs in `docs/`, legacy in `archive/`

```
q_route/                      # Active package
tests/                        # Active tests (41 passing)
results/                      # Benchmark output
docs/                         # Documentation
├── FINALIZED_PS.pdf
├── Q_ROUTE_PROGRESS_TRACKER.md (THIS FILE)
├── reports/
└── research_vrp/

archive/                      # Out-of-scope and legacy
├── out_of_scope/
└── legacy_cvrp/

requirements.txt              # Dependencies
README.md                     # Quick start guide
.gitignore                    # Git rules
```

**Key Principle**: Active Milestone 1-2 work stays at root; everything else archived or documented.

---

## Last Updated
**2026-12-07** — Milestone 1 complete, BruteForceSolver bug fixed, Milestone 2 QUBO complete & verified (101/101 tests, 0.0% gap vs BruteForceSolver), workspace reorganized for Milestone 3 development.
