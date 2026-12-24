import pytest
from q_route.env import Customer, Depot, CVRPInstance, validate_solution
from q_route.solvers import NearestNeighborSolver
from q_route.qubo.ising import qubo_to_ising, qubo_energy, ising_to_pauli_terms
from q_route.qubo.route_qubo import RouteQUBOBuilder
from q_route.quantum.qaoa import QAOAConfig, QAOASolver


def sample():
    return CVRPInstance("tiny", Depot(), [
        Customer(1, 1, 0, 2), Customer(2, 0, 2, 2)
    ], 1, 5)


def test_valid_solution():
    ok, violations, distance, loads = validate_solution(sample(), [[1, 2]])
    assert ok and not violations and loads == [4] and distance > 0


def test_capacity_check():
    inst = sample()
    inst.vehicle_capacity = 3
    ok, violations, _, _ = validate_solution(inst, [[1, 2]])
    assert not ok and any("capacity" in v for v in violations)


def test_nearest_neighbor():
    solution = NearestNeighborSolver().solve(sample())
    assert solution.is_feasible
    assert sorted(solution.routes[0]) == [1, 2]


def test_ising_mapping_matches_qubo():
    Q = {("a",): 2.0, ("b",): -1.0, (("a",), ("b",)): 4.0}
    h, J, constant = qubo_to_ising(Q)
    for a in (0, 1):
        for b in (0, 1):
            z = {0: 1 - 2*a, 1: 1 - 2*b}
            energy = constant + sum(v*z[i] for i, v in h.items())
            energy += sum(v*z[i]*z[j] for (i, j), v in J.items())
            assert energy == pytest.approx(
                qubo_energy(Q, 0.0, {("a",): a, ("b",): b})
            )


def test_route_qubo_uses_converter_key_convention_and_offset():
    builder = RouteQUBOBuilder(sample())
    Q, offset = builder.build_qubo()
    h, J, ising_offset = qubo_to_ising(Q, offset)
    assert len(h) == 4
    assert isinstance(ising_offset, float)
    assert (0, 0) in Q
    assert any(isinstance(key[0], tuple) for key in Q)


def test_diagonal_qubo_term_is_reduced_to_linear_term():
    Q = {("x",): 1.5, (("x",), ("x",)): 2.0}
    h, J, constant = qubo_to_ising(Q)
    for x in (0, 1):
        z = 1 - 2*x
        ising_energy = constant + h[0]*z
        assert ising_energy == pytest.approx(qubo_energy(Q, 0.0, {("x",): x}))


def test_pauli_labels_follow_qiskit_rightmost_qubit_zero_convention():
    terms = ising_to_pauli_terms(3, {0: 1.0, 1: 2.0}, {(0, 1): 3.0}, 0.0)
    assert ("IIZ", 1.0) in terms
    assert ("IZI", 2.0) in terms
    assert ("IZZ", 3.0) in terms


def test_qaoa_config_validation():
    with pytest.raises(ValueError):
        QAOAConfig(reps=0)
    with pytest.raises(ValueError):
        QAOAConfig(optimizer="invalid")


def test_qaoa_imports_are_lazy():
    assert QAOASolver().config.reps == 1


def test_route_decoder_rejects_non_permutation():
    builder = RouteQUBOBuilder(sample())
    assert builder.decode({(0, 0): 1, (1, 0): 1}) is None
