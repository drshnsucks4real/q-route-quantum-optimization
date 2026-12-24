"""Optional QAOA optimizer for QUBO models using Qiskit 2.x and Aer.

The transverse-field X mixer is unconstrained, so samples can violate route
permutation constraints. Route solving therefore ranks only decoded,
capacity-feasible samples when selecting a route.
"""
from dataclasses import dataclass, field
import math
import time
import numpy as np

from q_route.qubo.ising import qubo_to_ising, qubo_energy


@dataclass
class QAOAConfig:
    reps: int = 1
    shots: int = 1024
    maxiter: int = 100
    seed: int = 42
    optimizer: str = "COBYLA"
    initial_point: list[float] | None = None

    def __post_init__(self):
        if min(self.reps, self.shots, self.maxiter) < 1:
            raise ValueError("reps, shots and maxiter must be positive")
        self.optimizer = self.optimizer.upper()
        if self.optimizer not in {"COBYLA", "SPSA"}:
            raise ValueError("optimizer must be COBYLA or SPSA")


@dataclass
class QAOAResult:
    best_bits: dict = field(default_factory=dict)
    best_energy: float = math.inf
    counts: dict = field(default_factory=dict)
    parameters: list[float] = field(default_factory=list)
    valid_samples: int = 0
    total_samples: int = 0
    runtime_ms: float = 0.0
    metadata: dict = field(default_factory=dict)


class QAOASolver:
    """QAOA solver for the project's upper-triangular QUBO dictionary format."""

    def __init__(self, config: QAOAConfig | None = None):
        self.config = config or QAOAConfig()

    @staticmethod
    def _imports():
        try:
            from qiskit.circuit.library import QAOAAnsatz
            from qiskit.quantum_info import SparsePauliOp
            from qiskit.transpiler import generate_preset_pass_manager
            from qiskit_aer import AerSimulator
            from scipy.optimize import minimize
        except ImportError as exc:
            raise ImportError(
                'Install quantum extras with: pip install -e ".[quantum]"'
            ) from exc
        return QAOAAnsatz, SparsePauliOp, generate_preset_pass_manager, AerSimulator, minimize

    def _operator(self, Q, offset):
        _, SparsePauliOp, _, _, _ = self._imports()
        h, J, constant = qubo_to_ising(Q, offset)
        n = len(h)
        if n == 0:
            raise ValueError("Cannot run QAOA on a QUBO with no variables")
        terms = []
        if abs(constant) > 1e-15:
            terms.append(("I" * n, constant))
        for i, coefficient in h.items():
            if abs(coefficient) > 1e-15:
                label = ["I"] * n
                label[n - 1 - i] = "Z"
                terms.append(("".join(label), coefficient))
        for (i, j), coefficient in J.items():
            if abs(coefficient) > 1e-15:
                label = ["I"] * n
                label[n - 1 - i] = "Z"
                label[n - 1 - j] = "Z"
                terms.append(("".join(label), coefficient))
        if not terms:
            terms = [("I" * n, 0.0)]
        return SparsePauliOp.from_list(terms).simplify(), n

    @staticmethod
    def _bits(bitstring, n):
        compact = bitstring.replace(" ", "")
        if len(compact) != n or set(compact) - {"0", "1"}:
            raise ValueError(f"Unexpected measurement bitstring: {bitstring!r}")
        return [int(bit) for bit in compact[::-1]]

    def _optimize_spsa(self, objective, initial_point):
        rng = np.random.default_rng(self.config.seed)
        theta = np.asarray(initial_point, dtype=float)
        best_theta = theta.copy()
        best_value = objective(theta)
        a, c, alpha, gamma = 0.12, 0.10, 0.602, 0.101
        for iteration in range(self.config.maxiter):
            k = iteration + 1
            ak, ck = a / (k ** alpha), c / (k ** gamma)
            delta = rng.choice((-1.0, 1.0), size=theta.size)
            plus = objective(theta + ck * delta)
            minus = objective(theta - ck * delta)
            gradient = ((plus - minus) / (2.0 * ck)) / delta
            theta = theta - ak * gradient
            value = objective(theta)
            if value < best_value:
                best_value, best_theta = value, theta.copy()
        return best_theta, best_value

    def solve_qubo(self, Q, offset=0.0):
        QAOAAnsatz, _, make_pm, AerSimulator, minimize = self._imports()
        start = time.perf_counter()
        operator, n_qubits = self._operator(Q, offset)
        variables = sorted({
            variable for key in Q
            for variable in (key if isinstance(key[0], tuple) else (key,))
        })
        if len(variables) != n_qubits:
            raise ValueError("QUBO variable indexing mismatch")

        backend = AerSimulator(method="matrix_product_state",
                               seed_simulator=self.config.seed)
        ansatz = QAOAAnsatz(operator, reps=self.config.reps)
        ansatz.measure_all()
        pass_manager = make_pm(backend=backend, optimization_level=1,
                               seed_transpiler=self.config.seed)
        circuit = pass_manager.run(ansatz)
        initial = self.config.initial_point or [0.1] * (2 * self.config.reps)
        if len(initial) != 2 * self.config.reps:
            raise ValueError("initial_point must contain exactly 2 * reps values")

        def objective(parameters):
            bound = circuit.assign_parameters(parameters, inplace=False)
            counts = backend.run(bound, shots=self.config.shots).result().get_counts()
            total = sum(counts.values())
            energy_sum = 0.0
            for bitstring, count in counts.items():
                bits = self._bits(bitstring, n_qubits)
                assignment = {var: bits[i] for i, var in enumerate(variables)}
                energy_sum += count * qubo_energy(Q, offset, assignment)
            return energy_sum / total

        if self.config.optimizer == "COBYLA":
            opt = minimize(objective, initial, method="COBYLA",
                           options={"maxiter": self.config.maxiter})
            parameters = np.asarray(opt.x, dtype=float)
            optimizer_success, optimizer_message = bool(opt.success), str(opt.message)
            objective_value = float(opt.fun)
        else:
            parameters, objective_value = self._optimize_spsa(objective, initial)
            optimizer_success, optimizer_message = True, "SPSA iterations completed"

        final_circuit = circuit.assign_parameters(parameters, inplace=False)
        counts = backend.run(final_circuit, shots=self.config.shots).result().get_counts()
        best_bits, best_energy = {}, math.inf
        for bitstring in counts:
            bits = self._bits(bitstring, n_qubits)
            assignment = {var: bits[i] for i, var in enumerate(variables)}
            energy = qubo_energy(Q, offset, assignment)
            if energy < best_energy:
                best_bits, best_energy = assignment, energy

        return QAOAResult(
            best_bits=best_bits, best_energy=best_energy, counts=dict(counts),
            parameters=[float(v) for v in parameters], total_samples=sum(counts.values()),
            runtime_ms=(time.perf_counter() - start) * 1000,
            metadata={"optimizer": self.config.optimizer,
                      "optimizer_success": optimizer_success,
                      "optimizer_message": optimizer_message,
                      "optimized_expected_energy": objective_value,
                      "num_qubits": n_qubits, "reps": self.config.reps,
                      "shots": self.config.shots, "feasibility_evaluated": False},
        )

    @staticmethod
    def _decode_route_assignment(builder, assignment):
        """Decode a one-hot permutation for the selected builder subset."""
        n = builder.N_c
        for customer_index in range(n):
            if sum(assignment.get((customer_index, position), 0)
                   for position in range(n)) != 1:
                return None
        route = []
        for position in range(n):
            chosen = [i for i in range(n)
                      if assignment.get((i, position), 0) == 1]
            if len(chosen) != 1:
                return None
            route.append(builder.customers[chosen[0]])
        return route if len(set(route)) == n else None

    def solve_route(self, builder, capacity=None):
        """Solve a single-route QUBO and filter samples by subset capacity."""
        Q, offset = builder.build_qubo()
        result = self.solve_qubo(Q, offset)
        variables = sorted({
            variable for key in Q
            for variable in (key if isinstance(key[0], tuple) else (key,))
        })
        demand = {customer.id: customer.demand
                  for customer in builder.instance.customers}
        max_capacity = (
            builder.instance.vehicle_capacity if capacity is None else capacity
        )
        best_route, best_assignment, best_energy = None, None, math.inf
        valid_samples = 0

        for bitstring, count in result.counts.items():
            bits = self._bits(bitstring, len(variables))
            assignment = {var: bits[i] for i, var in enumerate(variables)}
            route = self._decode_route_assignment(builder, assignment)
            if route is None:
                continue
            if sum(demand[cid] for cid in route) > max_capacity:
                continue
            valid_samples += int(count)
            energy = qubo_energy(Q, offset, assignment)
            if energy < best_energy:
                best_route, best_assignment, best_energy = route, assignment, energy

        result.valid_samples = valid_samples
        result.metadata.update({
            "feasibility_evaluated": True,
            "feasible_sample_count": valid_samples,
            "feasible_sample_rate": valid_samples / result.total_samples
                if result.total_samples else 0.0,
            "feasible_route": best_route,
            "route_customer_ids": list(builder.customers),
            "capacity_limit": max_capacity,
        })
        if best_route is not None:
            result.best_bits, result.best_energy = best_assignment, best_energy
        return result
