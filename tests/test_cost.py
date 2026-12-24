import pytest

from q_route.cost import CostConfig, calculate_solution_cost
from q_route.env import Customer, Depot, CVRPInstance, CVRPSolution


def test_cost_breakdown_uses_distance_rate_and_active_vehicle_fee():
    instance = CVRPInstance(
        name="cost-example",
        depot=Depot(0, 0),
        customers=[
            Customer(1, 3, 4, 10),
            Customer(2, 0, 2, 20),
        ],
        num_vehicles=3,
        vehicle_capacity=30,
    )
    solution = CVRPSolution(
        solver_name="test",
        routes=[[1], [2], []],
        total_distance=14.0,
        vehicle_loads=[10, 20, 0],
        is_feasible=True,
    )
    breakdown = calculate_solution_cost(
        instance, solution,
        CostConfig(cost_per_distance=2.5, fixed_vehicle_cost=100, currency="INR"),
    )

    assert breakdown["distance_cost"] == pytest.approx(35.0)
    assert breakdown["fixed_cost"] == pytest.approx(200.0)
    assert breakdown["total_cost"] == pytest.approx(235.0)
    assert breakdown["active_vehicles"] == 2
    assert [row["total_cost"] for row in breakdown["vehicles"]] == pytest.approx(
        [125.0, 110.0, 0.0]
    )


@pytest.mark.parametrize("rate,fixed", [(-1, 0), (0, -1), (float("nan"), 0), (0, float("inf"))])
def test_cost_config_rejects_invalid_rates(rate, fixed):
    with pytest.raises(ValueError):
        CostConfig(cost_per_distance=rate, fixed_vehicle_cost=fixed)


def test_cost_config_rejects_blank_currency():
    with pytest.raises(ValueError):
        CostConfig(currency="  ")


def test_empty_vehicle_has_no_fixed_cost():
    instance = CVRPInstance(
        name="empty-route",
        depot=Depot(),
        customers=[Customer(1, 3, 4, 1)],
        num_vehicles=2,
        vehicle_capacity=5,
    )
    solution = CVRPSolution("test", [[1], []], 10.0, [1, 0], True)
    breakdown = calculate_solution_cost(
        instance, solution, CostConfig(1.0, 25.0, "USD")
    )
    assert breakdown["fixed_cost"] == 25.0
    assert breakdown["vehicles"][1]["total_cost"] == 0.0
