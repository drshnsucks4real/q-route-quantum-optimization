"""
q_route.qubo.ising: QUBO <-> Ising Hamiltonian conversion

Exact mapping between QUBO and Ising formulations using the standard
spin-binary substitution::

    x_i = (1 - Z_i) / 2

Given a QUBO ``E(x) = sum_i a_i x_i + sum_{i<j} b_ij x_i x_j + offset``,
the equivalent Ising energy is::

    E(Z) = sum_i h_i Z_i + sum_{i<j} J_ij Z_i Z_j + ising_offset

with::

    h_i         = -a_i / 2 - sum_{j in N(i)} b_ij / 4
    J_ij        = b_ij / 4
    ising_offset = offset + sum_i a_i / 2 + sum_{i<j} b_ij / 4

QUBO dict convention:
  * linear  key:  (var,)  -> a_i   (a plain tuple whose first element is not a tuple)
  * quadratic key:  ((i),(j)) -> b_ij  (a tuple of two var-tuples)

This module is pure Python/NumPy and imports neither Qiskit nor SciPy, so the
output Pauli term tuples ``(pauli_string, coeff)`` are Qiskit-2.x-ready
(``SparsePauliOp.from_list``) once Qiskit is added.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, Union

import numpy as np

# A QUBO variable is a hashable tuple. A linear key is a var-tuple; a quadratic
# key is a pair of var-tuples.
Var = Tuple
LinearKey = Var
QuadraticKey = Tuple[Var, Var]
QKey = Union[LinearKey, QuadraticKey]


def _is_quadratic(key: QKey) -> bool:
    """True if ``key`` is a quadratic term ``((i),(j))`` rather than linear ``(i,)``."""
    return isinstance(key[0], tuple)


def qubo_to_ising(
    Q: Dict[QKey, float], offset: float = 0.0
) -> Tuple[Dict[int, float], Dict[Tuple[int, int], float], float]:
    """
    Convert an upper-triangular QUBO to an Ising Hamiltonian.

    Variables are arbitrary hashable tuples (e.g. ``(i, p)``); each distinct
    variable is assigned a dense qubit index ``0..n-1`` internally.

    The spin-binary substitution is ``x_i = (1 - Z_i) / 2``::

        E(x) = sum_i a_i x_i + sum_{i<j} b_ij x_i x_j + offset

    becomes::

        E(Z) = sum_i h_i Z_i + sum_{i<j} J_ij Z_i Z_j + ising_offset

    with::

        h_i         = -a_i / 2 - sum_{j in N(i)} b_ij / 4
        J_ij        = b_ij / 4
        ising_offset = offset + sum_i a_i / 2 + sum_{i<j} b_ij / 4

    QUBO dict convention:
      * linear  key:  a var-tuple ``(i,)`` -> a_i
      * quadratic key:  ``((i,), (j,))`` -> b_ij for ``x_i * x_j``

    Args:
        Q: QUBO coefficients.
        offset: Constant QUBO offset.

    Returns:
        (h, J, ising_offset) where:
            h:          {qubit_index: linear Z coefficient}
            J:          {(i, j): ZZ coefficient} with i < j
            ising_offset: constant energy shift
    """
    # Collect every atomic variable (a full var-tuple) referenced in Q.
    all_vars: List[Var] = []
    for key in Q:
        if _is_quadratic(key):
            all_vars.append(key[0])
            all_vars.append(key[1])
        else:
            all_vars.append(key)

    # Dense qubit index per variable (sorted for determinism).
    var_to_idx = {var: idx for idx, var in enumerate(sorted(set(all_vars)))}

    h: Dict[int, float] = {q: 0.0 for q in var_to_idx.values()}
    J: Dict[Tuple[int, int], float] = {}
    ising_offset = float(offset)

    # Linear QUBO terms: a_i x_i = a_i/2 - (a_i/2) Z_i
    for key, coeff in Q.items():
        if not _is_quadratic(key):
            i = var_to_idx[key]
            h[i] = h.get(i, 0.0) - 0.5 * coeff
            ising_offset += 0.5 * coeff

    # Quadratic QUBO terms:
    #   b_ij x_i x_j = b_ij/4 (1 - Z_i - Z_j + Z_i Z_j)
    for key, coeff in Q.items():
        if _is_quadratic(key):
            vi, vj = key[0], key[1]
            i = var_to_idx[vi]
            j = var_to_idx[vj]
            if i == j:
                # x_i^2 = x_i: fold diagonal quadratic into linear term
                # x_i^2 = x_i for binary variables, so use the linear
                # substitution coefficient (-1/2, +1/2), not the
                # off-diagonal product coefficient (-1/4, +1/4).
                h[i] = h.get(i, 0.0) - 0.5 * coeff
                ising_offset += 0.5 * coeff
                continue
            a, b = (i, j) if i < j else (j, i)
            J[(a, b)] = J.get((a, b), 0.0) + 0.25 * coeff
            h[a] = h.get(a, 0.0) - 0.25 * coeff
            h[b] = h.get(b, 0.0) - 0.25 * coeff
            ising_offset += 0.25 * coeff

    return h, J, ising_offset


def evaluate_ising(
    h: Dict[int, float],
    J: Dict[Tuple[int, int], float],
    ising_offset: float,
    z: Dict[int, int],
) -> float:
    """
    Evaluate Ising energy for a spin assignment ``z`` in {+1, -1}.

    Args:
        h: {qubit: linear Z coefficient}
        J: {(i, j): ZZ coefficient}
        ising_offset: constant offset
        z: {qubit: +1/-1} spin assignment

    Returns:
        Ising energy value.
    """
    energy = float(ising_offset)
    for i, coeff in h.items():
        energy += coeff * z.get(i, +1)
    for (i, j), coeff in J.items():
        energy += coeff * z.get(i, +1) * z.get(j, +1)
    return energy


def qubo_energy(Q: Dict[QKey, float], offset: float, x: Dict[Var, int]) -> float:
    """Evaluate QUBO energy for a binary assignment ``x`` in {0, 1}."""
    energy = float(offset)
    for key, coeff in Q.items():
        if _is_quadratic(key):
            vi, vj = key[0], key[1]
            energy += coeff * x.get(vi, 0) * x.get(vj, 0)
        else:
            energy += coeff * x.get(key, 0)
    return energy


def x_to_z(x: Dict[Var, int], var_to_idx: Optional[Dict[Var, int]] = None) -> Dict[int, int]:
    """Map binary assignment x in {0,1} to spins z in {+1,-1} via z = 1 - 2x.

    Args:
        x: {var_tuple: 0/1} binary assignment.
        var_to_idx: Optional explicit mapping from var-tuple to dense qubit
            index. If omitted, indices are assigned by sorted order of the
            variable keys (consistent with :func:`qubo_to_ising` when ``x``
            covers every variable in Q).

    Returns:
        {qubit_index: +1/-1} spin assignment.
    """
    if var_to_idx is None:
        var_to_idx = {var: idx for idx, var in enumerate(sorted(set(x)))}
    return {var_to_idx[var]: (1 - 2 * v) for var, v in x.items()}


def z_to_x(z: Dict[int, int]) -> Dict[int, int]:
    """Map spins z in {+1,-1} to binary x in {0,1} via x = (1 - z)/2."""
    return {i: (1 - v) // 2 for i, v in z.items()}


def ising_to_pauli_terms(
    n_qubits: int,
    h: Dict[int, float],
    J: Dict[Tuple[int, int], float],
    ising_offset: float,
) -> List[Tuple[str, float]]:
    """
    Convert Ising coefficients to Qiskit-2.x-style Pauli term tuples.

    Qiskit label convention: qubit 0 is the rightmost character. The identity
    term is ``'I' * n_qubits`` carrying the constant offset. These tuples are directly consumable by
    ``SparsePauliOp.from_list(pauli_terms)`` once Qiskit is available.

    Args:
        n_qubits: number of qubits
        h: {qubit: linear Z coefficient}
        J: {(i, j): ZZ coefficient}
        ising_offset: constant offset

    Returns:
        List of ``(pauli_string, coeff)`` tuples.
    """
    identity = "I" * n_qubits
    terms: List[Tuple[str, float]] = []

    if abs(ising_offset) > 1e-15:
        terms.append((identity, float(ising_offset)))

    for i, coeff in h.items():
        if abs(coeff) <= 1e-15:
            continue
        pauli = ["I"] * n_qubits
        pauli[n_qubits - 1 - i] = "Z"
        terms.append(("".join(pauli), float(coeff)))

    for (i, j), coeff in J.items():
        if abs(coeff) <= 1e-15:
            continue
        pauli = ["I"] * n_qubits
        pauli[n_qubits - 1 - i] = "Z"
        pauli[n_qubits - 1 - j] = "Z"
        terms.append(("".join(pauli), float(coeff)))

    return terms
