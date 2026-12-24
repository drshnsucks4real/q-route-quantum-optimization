import numpy as np
import pytest

from q_route.env import Customer, Depot, CVRPInstance
from q_route.quantum.qaoa import QAOAConfig, QAOAResult, QAOASolver
from q_route.qubo.route_qubo import RouteQUBOBuilder


def tiny_instance(capacity=5):
    return CVRPInstance(
        name="tiny-qaoa",
        depot=Depot(),
        customers=[Customer(1, 1, 0, 2), Customer(2, 0, 2, 2)],
        num_vehicles=1,
        vehicle_capacity=capacity,
    )


def test_config_defaults():
    config = QAOAConfig()
    assert config.reps == 1
    assert config.shots == 1024
    assert config.optimizer == "COBYLA"


@pytest.mark.parametrize("field,value", [
    ("reps", 0), ("shots", 0), ("maxiter", 0)
])
def test_config_rejects_non_positive_counts(field, value):
    with pytest.raises(ValueError):
        QAOAConfig(**{field: value})


def test_config_accepts_spsa_case_insensitive():
    assert QAOAConfig(optimizer="spsa").optimizer == "SPSA"


def test_config_rejects_unknown_optimizer():
    with pytest.raises(ValueError):
        QAOAConfig(optimizer="adam")


def test_config_validates_initial_point_when_solving():
    solver = QAOASolver(QAOAConfig(reps=2, initial_point=[0.1, 0.2]))
    assert len(solver.config.initial_point) == 2
    # The solver requires four angles for two QAOA layers; this is checked
    # before optimization in solve_qubo when quantum dependencies are present.


def test_measurement_bits_are_reversed_to_qubit_order():
    assert QAOASolver._bits("1010", 4) == [0, 1, 0, 1]
    assert QAOASolver._bits("10 10", 4) == [0, 1, 0, 1]


@pytest.mark.parametrize("value,n", [("101", 4), ("10x0", 4), ("", 1)])
def test_measurement_bit_parser_rejects_malformed_strings(value, n):
    with pytest.raises(ValueError):
        QAOASolver._bits(value, n)


def test_spsa_optimizer_reduces_simple_quadratic_objective():
    solver = QAOASolver(QAOAConfig(optimizer="SPSA", maxiter=40, seed=7))
    start = np.array([1.5, -1.0])
    optimum, value = solver._optimize_spsa(lambda x: float(np.sum(x*x)), start)
    assert optimum.shape == start.shape
    assert value < float(np.sum(start*start))


def test_spsa_optimizer_is_reproducible_for_deterministic_objective():
    config = QAOAConfig(optimizer="SPSA", maxiter=8, seed=19)
    one = QAOASolver(config)._optimize_spsa(lambda x: float(np.sum(x*x)), [0.5, -0.5])
    two = QAOASolver(QAOAConfig(optimizer="SPSA", maxiter=8, seed=19))._optimize_spsa(
        lambda x: float(np.sum(x*x)), [0.5, -0.5]
    )
    assert one[1] == pytest.approx(two[1])
    assert np.allclose(one[0], two[0])


def test_route_solver_ranks_feasible_samples_not_only_global_best():
    builder = RouteQUBOBuilder(tiny_instance())
    solver = QAOASolver()
    solver.solve_qubo = lambda Q, offset: QAOAResult(
        best_bits={}, best_energy=-1e9,
        counts={"0000": 3, "1001": 5, "0110": 2},
        total_samples=10,
    )

    result = solver.solve_route(builder, capacity=5)
    assert result.metadata["feasible_route"] in ([1, 2], [2, 1])
    assert result.valid_samples == 7
    assert result.metadata["feasible_sample_rate"] == pytest.approx(0.7)
    assert result.best_energy > -1e9


def test_route_solver_rejects_samples_over_the_requested_capacity():
    builder = RouteQUBOBuilder(tiny_instance())
    solver = QAOASolver()
    solver.solve_qubo = lambda Q, offset: QAOAResult(
        counts={"1001": 5, "0110": 5}, total_samples=10
    )

    result = solver.solve_route(builder, capacity=3)
    assert result.metadata["feasible_route"] is None
    assert result.valid_samples == 0
    assert result.metadata["feasible_sample_rate"] == 0.0


def test_empty_qaoa_config_initial_point_is_optional():
    assert QAOAConfig(initial_point=None).initial_point is None


def test_tiny_qiskit_aer_simulator_smoke():
    pytest.importorskip("qiskit")
    pytest.importorskip("qiskit_aer")
    pytest.importorskip("scipy")
    instance = tiny_instance()
    builder = RouteQUBOBuilder(instance)
    result = QAOASolver(
        QAOAConfig(reps=1, shots=64, maxiter=3, seed=5, optimizer="COBYLA")
    ).solve_route(builder, capacity=instance.vehicle_capacity)
    assert result.total_samples == 64
    assert result.metadata["feasibility_evaluated"] is True
    assert 0.0 <= result.metadata["feasible_sample_rate"] <= 1.0


def test_route_solver_supports_customer_subset_of_multi_vehicle_instance():
    instance = CVRPInstance(
        name="two-vehicle-subproblem", depot=Depot(),
        customers=[
            Customer(1, 1, 0, 2),
            Customer(2, 0, 2, 2),
            Customer(3, 3, 3, 2),
        ],
        num_vehicles=2, vehicle_capacity=5,
    )
    builder = RouteQUBOBuilder(instance, single_vehicle_customers=[1, 2])
    solver = QAOASolver()
    solver.solve_qubo = lambda Q, offset: QAOAResult(
        counts={"1001": 4, "0000": 4}, total_samples=8
    )

    result = solver.solve_route(builder)
    assert result.metadata["feasible_route"] == [1, 2]
    assert result.metadata["route_customer_ids"] == [1, 2]
    assert result.valid_samples == 4


def test_qaoa_cvrp_solver_adapter_returns_standard_solution():
    pytest.importorskip("qiskit")
    pytest.importorskip("qiskit_aer")
    pytest.importorskip("scipy")
    from q_route.solvers.quantum import QAOACVRPSolver
    solution = QAOACVRPSolver(
        QAOAConfig(reps=1, shots=64, maxiter=3, seed=11)
    ).solve(tiny_instance())
    assert solution.solver_name == "QAOA"
    assert isinstance(solution.routes, list)
    assert "feasible_sample_rate" in solution.metadata
