"""
q_route.qubo.exact_solver: Exact QUBO solver via vectorized NumPy enumeration

Evaluates all ``2^n`` bitstrings exactly to find the ground state. Pure NumPy
(no SciPy). Bitstrings are processed in chunks so ``n <= 20`` runs cleanly
within RAM.

QUBO dict convention:
  * linear  key:  var tuple ``(i,)`` -> coefficient
  * quadratic key:  ``((i),(j))`` -> coefficient for ``x_i * x_j``

The solver returns the ground-state bitstring dict, the minimum energy, and
the top-k lowest-energy states.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, Union

import numpy as np

Var = Tuple
QKey = Union[Var, Tuple[Var, Var]]


class ExactQUBOSolver:
    """
    Exact QUBO solver via exhaustive bitstring enumeration.

    For n variables, evaluates all 2^n bitstrings and returns:
      - ground-state bitstring dict
      - minimum energy
      - top-k lowest-energy states (bitstring, energy)

    Practical limit: n <= 20 (1,048,576 bitstrings). Chunked evaluation keeps
    memory bounded by ``chunk_size``.
    """

    def __init__(self, verbose: bool = False, chunk_size: int = 10000):
        """
        Args:
            verbose: Print progress info
            chunk_size: Number of bitstrings per chunk (memory bound)
        """
        self.verbose = verbose
        self.chunk_size = max(1, int(chunk_size))

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _collect_vars(Q: Dict[QKey, float]) -> List[Var]:
        """Collect the sorted set of variables referenced in Q."""
        all_vars = set()
        for key in Q.keys():
            if isinstance(key[0], tuple):  # quadratic ((i),(j))
                all_vars.add(key[0])
                all_vars.add(key[1])
            else:  # linear (i,)
                all_vars.add(key)
        return sorted(all_vars)

    @staticmethod
    def _index_qubo(
        Q: Dict[QKey, float], var_to_idx: Dict[Var, int]
    ) -> Tuple[List[Tuple[int, float]], List[Tuple[int, int, float]]]:
        """Convert Q to index-based linear and quadratic coefficient lists."""
        linear: List[Tuple[int, float]] = []
        quadratic: List[Tuple[int, int, float]] = []
        for key, coeff in Q.items():
            if isinstance(key[0], tuple):  # quadratic
                i = var_to_idx[key[0]]
                j = var_to_idx[key[1]]
                a, b = (i, j) if i <= j else (j, i)
                quadratic.append((a, b, float(coeff)))
            else:  # linear
                i = var_to_idx[key]
                linear.append((i, float(coeff)))
        return linear, quadratic

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def solve_exact(
        self,
        Q: Dict[QKey, float],
        offset: float = 0.0,
        var_order: Optional[List[Var]] = None,
        top_k: int = 1,
    ) -> Tuple[Dict[Var, int], float, List[Tuple[Dict[Var, int], float]]]:
        """
        Solve QUBO exactly via complete enumeration.

        Args:
            Q: QUBO dict {var or (var, var): coefficient}
            offset: Constant energy offset
            var_order: Ordered list of variables (for consistent indexing).
                If None, inferred from Q keys.
            top_k: Number of lowest-energy states to return (>= 1).

        Returns:
            (best_bitstring_dict, min_energy, top_k_states)
                best_bitstring_dict maps variable to 0/1 value
                min_energy is the minimum QUBO energy found
                top_k_states is a list of (bitstring_dict, energy) sorted by
                energy ascending (may contain fewer than top_k entries if
                2^n < top_k)
        """
        top_k = max(1, int(top_k))

        if var_order is None:
            var_order = self._collect_vars(Q)

        n_vars = len(var_order)
        var_to_idx = {var: idx for idx, var in enumerate(var_order)}

        total_bitstrings = 1 << n_vars  # 2 ** n_vars

        if self.verbose:
            print(
                f"[ExactQUBOSolver] {n_vars} variables, evaluating "
                f"2^{n_vars} = {total_bitstrings:,} bitstrings"
            )

        linear, quadratic = self._index_qubo(Q, var_to_idx)
        offset = float(offset)

        linear_idx = np.array([i for i, _ in linear], dtype=np.int64) if linear else np.empty(0, dtype=np.int64)
        linear_coeff = np.array([c for _, c in linear], dtype=np.float64) if linear else np.empty(0, dtype=np.float64)
        quad_i = np.array([a for a, _, _ in quadratic], dtype=np.int64) if quadratic else np.empty(0, dtype=np.int64)
        quad_j = np.array([b for _, b, _ in quadratic], dtype=np.int64) if quadratic else np.empty(0, dtype=np.int64)
        quad_coeff = np.array([c for _, _, c in quadratic], dtype=np.float64) if quadratic else np.empty(0, dtype=np.float64)

        best_energy = float("inf")
        best_bits: Optional[np.ndarray] = None

        # Min-heap of top-k: store (-energy, bits) so the largest (worst) of
        # the top-k is at the root; we keep it simple with a small sorted list
        # since top_k is tiny relative to 2^n.
        top_states: List[Tuple[float, np.ndarray]] = []

        for chunk_start in range(0, total_bitstrings, self.chunk_size):
            chunk_end = min(chunk_start + self.chunk_size, total_bitstrings)
            chunk_indices = np.arange(chunk_start, chunk_end, dtype=np.uint64)

            # Build bitstring array: rows = bitstrings, cols = variables
            bitstrings = np.array(
                [[(int(idx) >> bit) & 1 for bit in range(n_vars)] for idx in chunk_indices],
                dtype=np.float64,
            )

            energies = np.full(len(bitstrings), offset, dtype=np.float64)
            if linear_idx.size:
                energies += bitstrings[:, linear_idx] @ linear_coeff
            if quad_i.size:
                # (n_chunk, n_quad_terms) -> sum over terms -> (n_chunk,)
                quad_terms = quad_coeff * (bitstrings[:, quad_i] * bitstrings[:, quad_j])
                energies += quad_terms.sum(axis=1)

            # Chunk minimum
            chunk_min_idx = int(np.argmin(energies))
            chunk_min_energy = float(energies[chunk_min_idx])
            if chunk_min_energy < best_energy:
                best_energy = chunk_min_energy
                best_bits = bitstrings[chunk_min_idx].copy()

            # Merge into top-k
            order = np.argsort(energies, kind="stable")
            for idx in order:
                e = float(energies[idx])
                if len(top_states) < top_k:
                    top_states.append((e, bitstrings[idx].copy()))
                    top_states.sort(key=lambda t: t[0])
                elif e < top_states[-1][0]:
                    top_states[-1] = (e, bitstrings[idx].copy())
                    top_states.sort(key=lambda t: t[0])
                else:
                    break  # energies sorted ascending; rest are >= current worst

            if self.verbose and (
                chunk_end % (10 * self.chunk_size) == 0 or chunk_end == total_bitstrings
            ):
                print(f"  Processed {chunk_end:,}/{total_bitstrings:,} bitstrings")

        if best_bits is None:
            # Degenerate: n_vars == 0 (empty QUBO). Single empty assignment.
            best_bits = np.zeros(0, dtype=np.float64)
            best_energy = offset
            top_states = [(offset, best_bits.copy())]

        best_dict = {var_order[i]: int(best_bits[i]) for i in range(n_vars)}
        top_k_states = [
            ({var_order[i]: int(bits[i]) for i in range(n_vars)}, energy)
            for energy, bits in top_states
        ]

        return best_dict, best_energy, top_k_states

    def evaluate_qubo(
        self, Q: Dict[QKey, float], x: Dict[Var, int], offset: float = 0.0
    ) -> float:
        """Evaluate QUBO energy for a binary assignment ``x`` in {0, 1}."""
        energy = float(offset)
        for key, coeff in Q.items():
            if isinstance(key[0], tuple):  # quadratic
                i, j = key[0], key[1]
                energy += float(coeff) * x.get(i, 0) * x.get(j, 0)
            else:  # linear
                energy += float(coeff) * x.get(key, 0)
        return energy
