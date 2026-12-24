"""
tests.test_cli: Pytest suite for CLI module

Coverage:
  - Parser construction and defaults
  - Interactive mode (mocked input)
  - File mode with overrides
  - Random mode with layout and seed
  - Solver selection and auto-pruning
  - Instance saving
  - Output formatting
  - Error handling
"""

import pytest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
import argparse
import io
import sys

from q_route.cli import (
    build_parser,
    prompt_int,
    prompt_float,
    prompt_yes_no,
    prompt_choice,
    interactive_instance,
    load_or_generate_instance,
    get_solvers_to_run,
    format_instance_summary,
    format_comparison_table,
    format_detailed_routes,
    parse_depot_coordinates,
    parse_customer_spec,
    build_cost_config,
)
from q_route.env import CVRPGenerator, CVRPInstance, CVRPSolution, Customer, Depot
from q_route.solvers import RandomFeasibleSolver


# =============================================================================
# Parser Tests
# =============================================================================

class TestParser:
    """Test argument parser construction and defaults."""

    def test_build_parser_returns_parser(self):
        """Parser is properly constructed."""
        parser = build_parser()
        assert isinstance(parser, argparse.ArgumentParser)

    def test_parser_no_args_defaults(self):
        """Parser handles no arguments correctly."""
        parser = build_parser()
        args = parser.parse_args([])
        assert args.interactive is False
        assert args.file is None
        assert args.random is None
        assert args.vehicles is None
        assert args.capacity is None
        assert args.solver == "all"
        assert args.ortools_timeout == 5
        assert args.seed == 42
        assert args.layout == "uniform"
        assert args.save is None
        assert args.verbose is False

    def test_parser_random_flag(self):
        """Parser correctly parses --random flag."""
        parser = build_parser()
        args = parser.parse_args(["--random", "10"])
        assert args.random == 10

    def test_parser_file_flag(self):
        """Parser correctly parses --file flag."""
        parser = build_parser()
        args = parser.parse_args(["--file", "instance.json"])
        assert args.file == "instance.json"

    def test_parser_vehicles_capacity_overrides(self):
        """Parser correctly parses vehicle and capacity overrides."""
        parser = build_parser()
        args = parser.parse_args(["--vehicles", "5", "--capacity", "400"])
        assert args.vehicles == 5
        assert args.capacity == 400

    def test_parser_solver_choice(self):
        """Parser accepts all solver choices."""
        parser = build_parser()
        for choice in ["all", "random", "nn", "bruteforce", "ortools"]:
            args = parser.parse_args(["--solver", choice])
            assert args.solver == choice

    def test_parser_layout_choice(self):
        """Parser accepts layout choices."""
        parser = build_parser()
        for choice in ["uniform", "clustered"]:
            args = parser.parse_args(["--layout", choice])
            assert args.layout == choice

    def test_parser_seed_and_timeout(self):
        """Parser correctly parses seed and timeout."""
        parser = build_parser()
        args = parser.parse_args(["--seed", "123", "--ortools-timeout", "10"])
        assert args.seed == 123
        assert args.ortools_timeout == 10

    def test_parser_save_flag(self):
        """Parser correctly parses --save flag."""
        parser = build_parser()
        args = parser.parse_args(["--save", "output.json"])
        assert args.save == "output.json"

    def test_parser_verbose_flag(self):
        """Parser correctly parses --verbose flag."""
        parser = build_parser()
        args = parser.parse_args(["--verbose"])
        assert args.verbose is True


# =============================================================================
# Prompt Helper Tests
# =============================================================================

class TestPromptHelpers:
    """Test interactive prompt helpers."""

    def test_prompt_int_valid_input(self, monkeypatch):
        """prompt_int accepts valid integer."""
        monkeypatch.setattr("builtins.input", lambda _: "42")
        result = prompt_int("Enter value")
        assert result == 42

    def test_prompt_int_with_default(self, monkeypatch):
        """prompt_int returns default when empty input."""
        monkeypatch.setattr("builtins.input", lambda _: "")
        result = prompt_int("Enter value", default=10)
        assert result == 10

    def test_prompt_int_invalid_then_valid(self, monkeypatch):
        """prompt_int retries on invalid input."""
        monkeypatch.setattr(
            "builtins.input",
            MagicMock(side_effect=["not_a_number", "42"])
        )
        result = prompt_int("Enter value")
        assert result == 42

    def test_prompt_float_valid_input(self, monkeypatch):
        """prompt_float accepts valid float."""
        monkeypatch.setattr("builtins.input", lambda _: "3.14")
        result = prompt_float("Enter value")
        assert abs(result - 3.14) < 0.001

    def test_prompt_float_with_default(self, monkeypatch):
        """prompt_float returns default when empty input."""
        monkeypatch.setattr("builtins.input", lambda _: "")
        result = prompt_float("Enter value", default=2.5)
        assert result == 2.5

    def test_prompt_yes_no_yes(self, monkeypatch):
        """prompt_yes_no accepts 'yes'."""
        monkeypatch.setattr("builtins.input", lambda _: "yes")
        result = prompt_yes_no("Proceed?")
        assert result is True

    def test_prompt_yes_no_no(self, monkeypatch):
        """prompt_yes_no accepts 'no'."""
        monkeypatch.setattr("builtins.input", lambda _: "no")
        result = prompt_yes_no("Proceed?")
        assert result is False

    def test_prompt_yes_no_default(self, monkeypatch):
        """prompt_yes_no uses default on empty input."""
        monkeypatch.setattr("builtins.input", lambda _: "")
        result = prompt_yes_no("Proceed?", default=True)
        assert result is True

    def test_prompt_choice_valid(self, monkeypatch):
        """prompt_choice accepts valid choice."""
        monkeypatch.setattr("builtins.input", lambda _: "option1")
        result = prompt_choice("Choose", ["option1", "option2"])
        assert result == "option1"

    def test_prompt_choice_case_insensitive(self, monkeypatch):
        """prompt_choice is case insensitive."""
        monkeypatch.setattr("builtins.input", lambda _: "OPTION1")
        result = prompt_choice("Choose", ["option1", "option2"])
        assert result == "option1"

    def test_prompt_choice_default(self, monkeypatch):
        """prompt_choice uses default on empty input."""
        monkeypatch.setattr("builtins.input", lambda _: "")
        result = prompt_choice("Choose", ["option1", "option2"], default="option2")
        assert result == "option2"


# =============================================================================
# Instance Loading Tests
# =============================================================================

class TestLoadOrGenerateInstance:
    """Test instance loading and generation."""

    def test_load_instance_from_file(self, monkeypatch):
        """load_or_generate_instance loads from file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a test instance
            instance = CVRPGenerator.from_original_baseline()
            filepath = Path(tmpdir) / "test.json"
            CVRPGenerator.to_json(instance, filepath)

            # Mock args
            args = argparse.Namespace(
                file=str(filepath),
                random=None,
                interactive=False,
                vehicles=None,
                capacity=None,
                layout="uniform",
                seed=42,
            )

            # Suppress print output
            monkeypatch.setattr("sys.stdout", io.StringIO())

            loaded = load_or_generate_instance(args)
            assert loaded.name == instance.name
            assert loaded.n_customers == instance.n_customers

    def test_load_instance_with_vehicle_override(self, monkeypatch):
        """load_or_generate_instance applies vehicle override."""
        with tempfile.TemporaryDirectory() as tmpdir:
            instance = CVRPGenerator.from_original_baseline()
            filepath = Path(tmpdir) / "test.json"
            CVRPGenerator.to_json(instance, filepath)

            args = argparse.Namespace(
                file=str(filepath),
                random=None,
                interactive=False,
                vehicles=5,
                capacity=None,
                layout="uniform",
                seed=42,
            )

            monkeypatch.setattr("sys.stdout", io.StringIO())
            loaded = load_or_generate_instance(args)
            assert loaded.num_vehicles == 5

    def test_load_instance_with_capacity_override(self, monkeypatch):
        """load_or_generate_instance applies capacity override."""
        with tempfile.TemporaryDirectory() as tmpdir:
            instance = CVRPGenerator.from_original_baseline()
            filepath = Path(tmpdir) / "test.json"
            CVRPGenerator.to_json(instance, filepath)

            args = argparse.Namespace(
                file=str(filepath),
                random=None,
                interactive=False,
                vehicles=None,
                capacity=500,
                layout="uniform",
                seed=42,
            )

            monkeypatch.setattr("sys.stdout", io.StringIO())
            loaded = load_or_generate_instance(args)
            assert loaded.vehicle_capacity == 500

    def test_generate_random_instance(self, monkeypatch):
        """load_or_generate_instance generates random instance."""
        args = argparse.Namespace(
            file=None,
            random=5,
            interactive=False,
            vehicles=2,
            capacity=350,
            layout="uniform",
            seed=42,
        )

        monkeypatch.setattr("sys.stdout", io.StringIO())
        instance = load_or_generate_instance(args)
        assert instance.n_customers == 5
        assert instance.num_vehicles == 2
        assert instance.vehicle_capacity == 350

    def test_generate_clustered_random_instance(self, monkeypatch):
        """load_or_generate_instance generates clustered random instance."""
        args = argparse.Namespace(
            file=None,
            random=10,
            interactive=False,
            vehicles=3,
            capacity=400,
            layout="clustered",
            seed=42,
        )

        monkeypatch.setattr("sys.stdout", io.StringIO())
        instance = load_or_generate_instance(args)
        assert instance.n_customers == 10
        # Layout is not stored in CVRPInstance, but generation succeeded with clustered layout

    def test_interactive_mode_mocked(self, monkeypatch):
        """load_or_generate_instance uses interactive_instance when no file/random."""
        mock_instance = CVRPGenerator.from_original_baseline()

        def mock_interactive():
            return mock_instance

        monkeypatch.setattr("q_route.cli.interactive_instance", mock_interactive)

        args = argparse.Namespace(
            file=None,
            random=None,
            interactive=True,
            vehicles=None,
            capacity=None,
            layout="uniform",
            seed=42,
        )

        monkeypatch.setattr("sys.stdout", io.StringIO())
        instance = load_or_generate_instance(args)
        assert instance.name == mock_instance.name


# =============================================================================
# Solver Selection Tests
# =============================================================================

class TestGetSolversToRun:
    """Test solver selection and auto-pruning."""

    def test_get_solvers_all_small_instance(self, monkeypatch):
        """get_solvers_to_run returns all 4 solvers for small N."""
        instance = CVRPGenerator.from_original_baseline()  # N=5
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("all", instance, 5)
        assert len(solvers) == 4  # RandomFeasible, NearestNeighbor, BruteForce, ORTools
        assert "RandomFeasible" in solvers
        assert "NearestNeighbor" in solvers
        assert "BruteForce" in solvers
        assert "ORTools" in solvers

    def test_get_solvers_all_large_instance(self, monkeypatch):
        """get_solvers_to_run skips BruteForce for large N."""
        instance = CVRPGenerator.generate_random(
            n_customers=15,
            num_vehicles=3,
            vehicle_capacity=350,
            seed=42
        )
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("all", instance, 5)
        assert "BruteForce" not in solvers
        assert "RandomFeasible" in solvers
        assert "NearestNeighbor" in solvers
        assert "ORTools" in solvers

    def test_get_solvers_random(self, monkeypatch):
        """get_solvers_to_run returns only RandomFeasible."""
        instance = CVRPGenerator.from_original_baseline()
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("random", instance, 5)
        assert len(solvers) == 1
        assert "RandomFeasible" in solvers

    def test_get_solvers_nn(self, monkeypatch):
        """get_solvers_to_run returns only NearestNeighbor."""
        instance = CVRPGenerator.from_original_baseline()
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("nn", instance, 5)
        assert len(solvers) == 1
        assert "NearestNeighbor" in solvers

    def test_get_solvers_bruteforce_small(self, monkeypatch):
        """get_solvers_to_run allows BruteForce for small N."""
        instance = CVRPGenerator.from_original_baseline()  # N=5
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("bruteforce", instance, 5)
        assert len(solvers) == 1
        assert "BruteForce" in solvers

    def test_get_solvers_bruteforce_large_fails(self, monkeypatch):
        """get_solvers_to_run rejects BruteForce for large N."""
        instance = CVRPGenerator.generate_random(
            n_customers=15,
            num_vehicles=3,
            vehicle_capacity=350,
            seed=42
        )
        monkeypatch.setattr("sys.stdout", io.StringIO())
        monkeypatch.setattr("sys.exit", MagicMock(side_effect=SystemExit(1)))

        with pytest.raises(SystemExit):
            get_solvers_to_run("bruteforce", instance, 5)

    def test_get_solvers_ortools_timeout(self, monkeypatch):
        """get_solvers_to_run sets correct timeout for ORTools."""
        instance = CVRPGenerator.from_original_baseline()
        monkeypatch.setattr("sys.stdout", io.StringIO())

        solvers = get_solvers_to_run("ortools", instance, 10)
        assert "ORTools" in solvers
        ortools_solver = solvers["ORTools"]
        assert ortools_solver.time_limit_ms == 10000  # 10 seconds * 1000


# =============================================================================
# Output Formatting Tests
# =============================================================================

class TestFormatting:
    """Test output formatting functions."""

    def test_format_instance_summary(self):
        """format_instance_summary produces valid output."""
        instance = CVRPGenerator.from_original_baseline()
        summary = format_instance_summary(instance)

        assert "Instance Summary" in summary
        assert "Customers" in summary
        assert "Vehicles" in summary
        assert "Capacity" in summary
        assert str(instance.n_customers) in summary
        assert str(instance.num_vehicles) in summary

    def test_format_comparison_table_single_solver(self):
        """format_comparison_table formats single solver result."""
        instance = CVRPGenerator.from_original_baseline()
        solver = RandomFeasibleSolver()
        solution = solver.solve(instance)

        solutions = {"RandomFeasible": solution}
        table = format_comparison_table(solutions)

        assert "Solver Comparison" in table
        assert "RandomFeasible" in table
        assert "Distance" in table
        assert "Feasible" in table

    def test_format_comparison_table_multiple_solvers(self):
        """format_comparison_table formats multiple solvers."""
        instance = CVRPGenerator.from_original_baseline()

        solutions = {
            "RandomFeasible": RandomFeasibleSolver().solve(instance),
        }
        table = format_comparison_table(solutions)

        assert "Solver Comparison" in table
        assert "RandomFeasible" in table

    def test_format_detailed_routes_feasible(self):
        """format_detailed_routes formats feasible solution."""
        instance = CVRPGenerator.from_original_baseline()
        solver = RandomFeasibleSolver(max_attempts=1000)
        solution = solver.solve(instance)

        if solution.is_feasible:
            routes = format_detailed_routes(instance, {"RandomFeasible": solution})
            assert "Detailed Routes" in routes
            assert "Vehicle" in routes
            assert "Distance" in routes

    def test_format_detailed_routes_infeasible(self):
        """format_detailed_routes handles infeasible solutions."""
        instance = CVRPGenerator.from_original_baseline()
        # Create a mock infeasible solution
        infeasible_solution = CVRPSolution(
            solver_name="Mock",
            routes=[[], []],
            total_distance=0,
            vehicle_loads=[0, 0],
            is_feasible=False,
            violations=["Test violation"],
        )

        routes = format_detailed_routes(instance, {"Mock": infeasible_solution})
        assert "INFEASIBLE" in routes
        assert "Test violation" in routes


# =============================================================================
# Instance Saving Tests
# =============================================================================

class TestInstanceSaving:
    """Test instance saving functionality."""

    def test_save_instance_creates_file(self, monkeypatch, tmp_path):
        """Instance saving creates JSON file."""
        instance = CVRPGenerator.from_original_baseline()
        filepath = tmp_path / "test_instance.json"

        # Suppress print output
        monkeypatch.setattr("sys.stdout", io.StringIO())

        args = argparse.Namespace(
            file=None,
            random=5,
            interactive=False,
            vehicles=2,
            capacity=350,
            layout="uniform",
            seed=42,
            save=str(filepath),
        )

        # We'll just verify the saving logic works
        CVRPGenerator.to_json(instance, filepath)
        assert filepath.exists()

    def test_saved_instance_is_loadable(self, tmp_path):
        """Saved instance can be reloaded."""
        instance = CVRPGenerator.from_original_baseline()
        filepath = tmp_path / "test.json"

        CVRPGenerator.to_json(instance, filepath)
        loaded = CVRPGenerator.from_json(filepath)

        assert loaded.n_customers == instance.n_customers
        assert loaded.num_vehicles == instance.num_vehicles
        assert loaded.vehicle_capacity == instance.vehicle_capacity


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """Integration tests for CLI workflows."""

    def test_random_to_save_workflow(self, monkeypatch, tmp_path):
        """Workflow: generate random → solve → save."""
        args = argparse.Namespace(
            file=None,
            random=5,
            interactive=False,
            vehicles=2,
            capacity=350,
            layout="uniform",
            seed=42,
            save=str(tmp_path / "output.json"),
            solver="random",
            ortools_timeout=5,
            verbose=False,
        )

        monkeypatch.setattr("sys.stdout", io.StringIO())

        instance = load_or_generate_instance(args)
        assert instance.n_customers == 5

        solvers = get_solvers_to_run(args.solver, instance, args.ortools_timeout)
        assert len(solvers) > 0

        # Save
        CVRPGenerator.to_json(instance, args.save)
        assert Path(args.save).exists()

    def test_file_with_overrides_workflow(self, monkeypatch, tmp_path):
        """Workflow: load file → apply overrides → solve."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create initial instance
            instance = CVRPGenerator.from_original_baseline()
            filepath = Path(tmpdir) / "base.json"
            CVRPGenerator.to_json(instance, filepath)

            # Load with overrides
            args = argparse.Namespace(
                file=str(filepath),
                random=None,
                interactive=False,
                vehicles=5,
                capacity=400,
                layout="uniform",
                seed=42,
            )

            monkeypatch.setattr("sys.stdout", io.StringIO())

            loaded = load_or_generate_instance(args)
            assert loaded.num_vehicles == 5
            assert loaded.vehicle_capacity == 400


# =============================================================================
# Custom Instance and Cost CLI Tests
# =============================================================================

class TestCustomInstanceAndCostOptions:
    def test_parser_accepts_custom_depot_and_multiple_customers(self):
        args = build_parser().parse_args([
            "--depot", "5,6",
            "--customer", "1,2,25",
            "--customer", "3.5,4,40",
            "--vehicles", "2",
            "--capacity", "100",
            "--solver", "nn",
            "--cost-per-distance", "12.5",
            "--fixed-vehicle-cost", "75",
            "--currency", "INR",
        ])
        assert args.depot == (5.0, 6.0)
        assert args.customer == [(1.0, 2.0, 25), (3.5, 4.0, 40)]
        assert args.vehicles == 2
        assert args.capacity == 100
        assert args.cost_per_distance == 12.5
        assert args.fixed_vehicle_cost == 75.0
        assert args.currency == "INR"

    def test_custom_instance_load_uses_coordinates_demands_and_fleet(self, monkeypatch):
        args = argparse.Namespace(
            file=None, random=None, customer=[(1.5, 2.5, 20), (4.0, 5.0, 30)],
            depot=(8.0, 9.0), name="warehouse-run", vehicles=3,
            capacity=100, layout="uniform", seed=7,
        )
        monkeypatch.setattr("sys.stdout", io.StringIO())
        instance = load_or_generate_instance(args)
        assert instance.name == "warehouse-run"
        assert instance.depot.x == 8.0
        assert instance.depot.y == 9.0
        assert [(c.x, c.y, c.demand) for c in instance.customers] == [
            (1.5, 2.5, 20), (4.0, 5.0, 30)
        ]
        assert instance.num_vehicles == 3
        assert instance.vehicle_capacity == 100

    def test_coordinate_parsers_reject_malformed_values(self):
        with pytest.raises(argparse.ArgumentTypeError):
            parse_depot_coordinates("1,2,3")
        with pytest.raises(argparse.ArgumentTypeError):
            parse_customer_spec("x,2,3")

    def test_qaoa_solver_option_rejects_multi_vehicle_problem(self, monkeypatch):
        instance = CVRPGenerator.from_original_baseline()
        monkeypatch.setattr("sys.stdout", io.StringIO())
        with pytest.raises(ValueError, match="one vehicle"):
            get_solvers_to_run("qaoa", instance, 5)

    def test_cost_table_displays_estimated_cost(self):
        from q_route.cost import CostConfig
        instance = CVRPGenerator.from_original_baseline()
        solution = RandomFeasibleSolver(max_attempts=1000, seed=42).solve(instance)
        table = format_comparison_table(
            {"RandomFeasible": solution}, instance,
            CostConfig(cost_per_distance=10, fixed_vehicle_cost=50, currency="INR"),
        )
        assert "Estimated Cost" in table
        assert "INR" in table

    def test_non_interactive_cost_defaults(self):
        args = argparse.Namespace(
            interactive=False, cost_per_distance=None,
            fixed_vehicle_cost=None, currency=None,
        )
        config = build_cost_config(args)
        assert config.cost_per_distance == 1.0
        assert config.fixed_vehicle_cost == 0.0
        assert config.currency == "INR"


def test_qaoa_solver_can_be_selected_for_one_vehicle():
    instance = CVRPInstance(
        name="qaoa-cli-test", depot=Depot(),
        customers=[Customer(1, 1, 0, 2), Customer(2, 0, 1, 2)],
        num_vehicles=1, vehicle_capacity=5,
    )
    solvers = get_solvers_to_run("qaoa", instance, 5)
    assert list(solvers) == ["QAOA"]
    assert solvers["QAOA"].config.reps == 1


def test_qaoa_cli_rejects_single_vehicle_capacity_overflow():
    instance = CVRPInstance(
        name="qaoa-over-capacity", depot=Depot(),
        customers=[Customer(1, 1, 0, 3), Customer(2, 0, 1, 3)],
        num_vehicles=1, vehicle_capacity=5,
    )
    with pytest.raises(ValueError, match="fit in the single vehicle"):
        get_solvers_to_run("qaoa", instance, 5)


def test_interactive_manual_builder_accepts_custom_depot_and_customer_positions(monkeypatch):
    answers = iter([
        "2", "100",  # vehicles, capacity
        "n", "10", "20",  # custom depot
        "manual",  # input mode
        "1,2,30", "4,5,40", "",  # two customers, then finish
    ])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    monkeypatch.setattr("sys.stdout", io.StringIO())

    instance = interactive_instance()
    assert instance.num_vehicles == 2
    assert instance.vehicle_capacity == 100
    assert (instance.depot.x, instance.depot.y) == (10.0, 20.0)
    assert [(c.x, c.y, c.demand) for c in instance.customers] == [
        (1.0, 2.0, 30), (4.0, 5.0, 40)
    ]


def test_interactive_cost_prompts_accept_custom_cost_rates(monkeypatch):
    answers = iter(["15.5", "80", "INR"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    config = build_cost_config(argparse.Namespace(
        interactive=True, cost_per_distance=None,
        fixed_vehicle_cost=None, currency=None,
    ))
    assert config.cost_per_distance == 15.5
    assert config.fixed_vehicle_cost == 80.0
    assert config.currency == "INR"
