# QAOA Implementation

This milestone adds QAOA for the existing position-encoded, single-route TSP QUBO. For N route customers the encoding uses N² binary variables/qubits.

## Execution
1. Build QUBO distance and one-hot penalty terms.
2. Convert QUBO to Ising using x=(1-Z)/2.
3. Construct Qiskit's QAOAAnsatz.
4. Use Qiskit Aer with sampled objective evaluations and SciPy COBYLA or SPSA.
5. Rank measured bitstrings by original QUBO energy and decode the best route.

The standard X mixer is unconstrained and can leave the one-hot feasible subspace. A best-energy bitstring can therefore fail route decoding. Capacity is not encoded in this single-route TSP QUBO; check it before/after the solve. Multi-vehicle clustering and route stitching remain future work.

Qiskit Pauli labels put qubit zero at the rightmost character. Measurement keys are reversed to recover the deterministic sorted QUBO variable order.

No quantum speedup is claimed. Hardware backends, error mitigation and constrained mixers are not included.
