"""
q_route.cli: User-friendly interactive CLI module for CVRP
===========================================================

Supports:
  - Interactive mode (default): prompts for instance configuration
  - File mode (--file PATH): load instance from JSON
  - Quick random mode (--random N): generate and solve random instance
  - Multiple solver selection with automatic pruning for large N
  - Instance summary and solution comparison tables
  - JSON save/load with on-the-fly overrides
"""

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Optional, List, Tuple
import time

from q_route.env import CVRPGenerator, CVRPInstance, validate_solution, Customer, Depot
from q_route.cost import CostConfig, calculate_solution_cost, format_money
from q_route.solvers import (
    RandomFeasibleSolver,
    NearestNeighborSolver,
    BruteForceSolver,
    ORToolsCVRPSolver,
    QAOACVRPSolver,
)


# =============================================================================
# Parser Construction
# =============================================================================

def parse_depot_coordinates(value: str) -> Tuple[float, float]:
    """Parse a depot coordinate string in X,Y format."""
    try:
        parts = [part.strip() for part in value.split(",")]
        if len(parts) != 2:
            raise ValueError
        x, y = float(parts[0]), float(parts[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError
        return x, y
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Expected depot coordinates in X,Y format, for example 0,0"
        ) from exc


def parse_customer_spec(value: str) -> Tuple[float, float, int]:
    """Parse one customer in X,Y,DEMAND format."""
    try:
        parts = [part.strip() for part in value.split(",")]
        if len(parts) != 3:
            raise ValueError
        x, y = float(parts[0]), float(parts[1])
        demand = int(parts[2])
        if not (math.isfinite(x) and math.isfinite(y)) or demand < 0:
            raise ValueError
        return x, y, demand
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            "Expected customer as X,Y,DEMAND, for example 12.5,8,40"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser with all CLI options."""
    parser = argparse.ArgumentParser(
        prog="q_route",
        description="Q-Route: Interactive CVRP solver with classical heuristics",
        epilog="Examples:\n"
               "  python -m q_route  # Interactive builder (manual customers by default)\n"
               "  python -m q_route --random 10 --vehicles 3 --capacity 250\n"
               "  python -m q_route --depot 0,0 --customer 2,4,100 --customer 5,2,150 --vehicles 2 --capacity 350\n"
               "  python -m q_route --random 5 --solver ortools --cost-per-distance 12 --fixed-vehicle-cost 50\n"
               "  python -m q_route --customer 1,0,2 --customer 0,2,2 --vehicles 1 --capacity 5 --solver qaoa",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Mode selection
    mode_group = parser.add_argument_group("Mode Selection")
    mode_group.add_argument(
        "--interactive",
        action="store_true",
        help="Force interactive mode (default if no other flags)",
    )
    mode_group.add_argument(
        "--file",
        type=str,
        metavar="PATH",
        help="Load instance from JSON file",
    )
    mode_group.add_argument(
        "--random",
        type=int,
        metavar="N",
        help="Generate random instance with N customers",
    )

    # Instance configuration
    instance_group = parser.add_argument_group("Instance Configuration")
    instance_group.add_argument(
        "--vehicles",
        type=int,
        metavar="M",
        default=None,
        help="Override number of vehicles",
    )
    instance_group.add_argument(
        "--capacity",
        type=int,
        metavar="C",
        default=None,
        help="Override vehicle capacity",
    )
    instance_group.add_argument(
        "--layout",
        choices=["uniform", "clustered"],
        default="uniform",
        help="Spatial distribution for --random (default: uniform)",
    )
    instance_group.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducibility (default: 42)",
    )
    instance_group.add_argument(
        "--name",
        type=str,
        default="custom_instance",
        help="Name for a manually configured instance",
    )
    instance_group.add_argument(
        "--depot",
        type=parse_depot_coordinates,
        metavar="X,Y",
        default=None,
        help="Depot coordinates, e.g. --depot 0,0",
    )
    instance_group.add_argument(
        "--customer",
        type=parse_customer_spec,
        action="append",
        default=None,
        metavar="X,Y,DEMAND",
        help="Add a customer; repeat for each customer, e.g. --customer 2,4,100",
    )

    # Solver selection
    solver_group = parser.add_argument_group("Solver Selection")
    solver_group.add_argument(
        "--solver",
        choices=["all", "random", "nn", "bruteforce", "ortools", "qaoa"],
        default="all",
        help="Solver(s) to run (default: all)",
    )
    solver_group.add_argument(
        "--ortools-timeout",
        type=int,
        metavar="SECONDS",
        default=5,
        help="Timeout for OR-Tools solver in seconds (default: 5)",
    )

    solver_group.add_argument(
        "--qaoa-reps",
        type=int,
        default=1,
        help="QAOA circuit depth when --solver qaoa (default: 1)",
    )
    solver_group.add_argument(
        "--qaoa-shots",
        type=int,
        default=1024,
        help="QAOA measurement shots (default: 1024)",
    )
    solver_group.add_argument(
        "--qaoa-maxiter",
        type=int,
        default=100,
        help="QAOA optimizer iterations (default: 100)",
    )
    solver_group.add_argument(
        "--qaoa-optimizer",
        choices=["COBYLA", "SPSA"],
        default="COBYLA",
        help="QAOA classical optimizer (default: COBYLA)",
    )

    # Cost model
    cost_group = parser.add_argument_group("Cost Calculation")
    cost_group.add_argument(
        "--cost-per-distance",
        type=float,
        default=None,
        metavar="RATE",
        help="Cost per distance unit travelled (e.g. INR per km)",
    )
    cost_group.add_argument(
        "--fixed-vehicle-cost",
        type=float,
        default=None,
        metavar="AMOUNT",
        help="Fixed cost for each vehicle that is actually used",
    )
    cost_group.add_argument(
        "--currency",
        type=str,
        default=None,
        help="Currency label for estimated costs (default: INR)",
    )

    # Output options
    output_group = parser.add_argument_group("Output & Storage")
    output_group.add_argument(
        "--save",
        type=str,
        metavar="PATH",
        help="Save instance to JSON file",
    )
    output_group.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Print detailed route information",
    )

    return parser


# =============================================================================
# Interactive Helpers
# =============================================================================

def prompt_int(
    prompt_text: str,
    default: Optional[int] = None,
    min_value: Optional[int] = None,
) -> int:
    """Prompt user for an integer with optional default."""
    while True:
        try:
            if default is not None:
                display = f"{prompt_text} [{default}]: "
            else:
                display = f"{prompt_text}: "
            user_input = input(display).strip()

            if not user_input and default is not None:
                value = default
            else:
                value = int(user_input)
            if min_value is not None and value < min_value:
                print(f"  ❌ Value must be at least {min_value}.")
                continue
            return value
        except ValueError:
            print("  ❌ Invalid input. Please enter a valid integer.")


def prompt_float(
    prompt_text: str,
    default: Optional[float] = None,
    min_value: Optional[float] = None,
) -> float:
    """Prompt user for a float with optional default."""
    while True:
        try:
            if default is not None:
                display = f"{prompt_text} [{default}]: "
            else:
                display = f"{prompt_text}: "
            user_input = input(display).strip()

            if not user_input and default is not None:
                value = float(default)
            else:
                value = float(user_input)
            if not math.isfinite(value):
                print("  ❌ Please enter a finite number.")
                continue
            if min_value is not None and value < min_value:
                print(f"  ❌ Value must be at least {min_value}.")
                continue
            return value
        except ValueError:
            print("  ❌ Invalid input. Please enter a valid number.")


def prompt_yes_no(prompt_text: str, default: bool = False) -> bool:
    """Prompt user for a yes/no question."""
    default_str = "Y/n" if default else "y/N"
    while True:
        user_input = input(f"{prompt_text} [{default_str}]: ").strip().lower()

        if not user_input:
            return default

        if user_input in ("y", "yes"):
            return True
        elif user_input in ("n", "no"):
            return False
        else:
            print("  ❌ Please enter 'y' or 'n'.")


def prompt_choice(prompt_text: str, choices: List[str], default: Optional[str] = None) -> str:
    """Prompt user to choose from a list of options."""
    choices_str = ", ".join(choices)
    while True:
        default_str = f" [{default}]" if default else ""
        user_input = input(f"{prompt_text} ({choices_str}){default_str}: ").strip().lower()

        if not user_input and default:
            return default

        if user_input in choices:
            return user_input
        else:
            print(f"  ❌ Please choose one of: {choices_str}")


def interactive_instance() -> CVRPInstance:
    """
    Interactively prompt user to build a CVRP instance.

    Returns:
        Configured CVRPInstance
    """
    print("\n" + "=" * 70)
    print("Q-ROUTE: Interactive CVRP Instance Builder")
    print("=" * 70)

    # Basic parameters
    print("\n📋 Basic Parameters:")
    num_vehicles = prompt_int("  Number of vehicles", default=2, min_value=1)
    vehicle_capacity = prompt_int("  Capacity per vehicle", default=350, min_value=1)

    # Depot coordinates
    print("\n📍 Depot Coordinates (default: 0, 0):")
    use_default_depot = prompt_yes_no("  Use default depot at (0, 0)?", default=True)
    if use_default_depot:
        depot_x, depot_y = 0.0, 0.0
    else:
        depot_x = prompt_float("    Depot X coordinate", default=0.0)
        depot_y = prompt_float("    Depot Y coordinate", default=0.0)

    depot = Depot(x=depot_x, y=depot_y)

    # Customer input method
    print("\n👥 Customer Input Method:")
    method = prompt_choice("  Input method", ["manual", "random"], default="manual")

    customers = []

    if method == "manual":
        print("\n  Enter customers (format: 'x, y, demand'). Press Enter with empty line to finish.")
        customer_id = 1
        while True:
            user_input = input(f"    Customer {customer_id}: ").strip()
            if not user_input:
                break

            try:
                parts = [p.strip() for p in user_input.split(",")]
                if len(parts) != 3:
                    raise ValueError("Expected 3 values: x, y, demand")

                x, y, demand = float(parts[0]), float(parts[1]), int(parts[2])
                if not (math.isfinite(x) and math.isfinite(y)) or demand < 0:
                    raise ValueError("Coordinates must be finite and demand cannot be negative")

                if demand > vehicle_capacity:
                    print(f"  ⚠️  Customer {customer_id} demand ({demand}) exceeds capacity ({vehicle_capacity}).")
                customers.append(Customer(id=customer_id, x=x, y=y, demand=demand))
                customer_id += 1
            except (ValueError, IndexError) as e:
                print(f"  ❌ Invalid format: {e}. Try again (format: x, y, demand)")

    else:  # random
        n_customers = prompt_int("  Number of customers", default=10, min_value=1)
        layout = prompt_choice("  Distribution", ["uniform", "clustered"], default="uniform")
        seed = prompt_int("  Random seed", default=42)

        instance = CVRPGenerator.generate_random(
            n_customers=n_customers,
            num_vehicles=num_vehicles,
            vehicle_capacity=vehicle_capacity,
            distribution=layout,
            seed=seed,
        )
        customers = instance.customers

    if not customers:
        print("  ❌ No customers entered. Exiting.")
        sys.exit(1)

    # Create instance
    instance = CVRPInstance(
        name="interactive_instance",
        depot=depot,
        customers=customers,
        num_vehicles=num_vehicles,
        vehicle_capacity=vehicle_capacity,
        seed=42,
    )

    # Validate constraints
    print("\n✅ Instance Summary:")
    print(f"  Customers: {len(customers)}")
    print(f"  Vehicles: {num_vehicles}")
    print(f"  Capacity per vehicle: {vehicle_capacity}")
    print(f"  Total fleet capacity: {num_vehicles * vehicle_capacity}")
    print(f"  Total demand: {instance.total_demand()}")

    # Check for immediate constraint violations
    total_demand = instance.total_demand()
    total_capacity = num_vehicles * vehicle_capacity
    if total_demand > total_capacity:
        print(f"  ⚠️  INFEASIBLE: Total demand ({total_demand}) exceeds fleet capacity ({total_capacity})")

    # Check for single-customer overages
    for customer in customers:
        if customer.demand > vehicle_capacity:
            print(f"  ⚠️  Customer {customer.id} demand ({customer.demand}) exceeds vehicle capacity ({vehicle_capacity})")

    return instance


# =============================================================================
# Instance Management
# =============================================================================

def load_or_generate_instance(args: argparse.Namespace) -> CVRPInstance:
    """Load or generate instance based on CLI arguments."""
    if args.file:
        print(f"\n📂 Loading instance from: {args.file}")
        instance = CVRPGenerator.from_json(args.file)
        print(f"  ✅ Loaded: {instance.name} ({instance.n_customers} customers, {instance.num_vehicles} vehicles)")

        # Apply overrides
        if args.vehicles is not None or args.capacity is not None:
            old_vehicles = instance.num_vehicles
            old_capacity = instance.vehicle_capacity
            if args.vehicles is not None:
                if args.vehicles < 1:
                    raise ValueError("--vehicles must be at least 1")
                instance.num_vehicles = args.vehicles
            if args.capacity is not None:
                if args.capacity < 1:
                    raise ValueError("--capacity must be at least 1")
                instance.vehicle_capacity = args.capacity
            print(f"  🔄 Overrides applied: vehicles {old_vehicles}→{instance.num_vehicles}, "
                  f"capacity {old_capacity}→{instance.vehicle_capacity}")

        if getattr(args, "depot", None) is not None:
            depot_x, depot_y = args.depot
            instance = CVRPInstance(
                name=instance.name,
                depot=Depot(x=depot_x, y=depot_y),
                customers=instance.customers,
                num_vehicles=instance.num_vehicles,
                vehicle_capacity=instance.vehicle_capacity,
                seed=instance.seed,
            )
        return instance

    elif getattr(args, "customer", None):
        vehicles = args.vehicles if args.vehicles is not None else 2
        capacity = args.capacity if args.capacity is not None else 350
        if vehicles < 1 or capacity < 1:
            raise ValueError("--vehicles and --capacity must be positive")
        depot_x, depot_y = getattr(args, "depot", None) or (0.0, 0.0)
        customers = [
            Customer(id=index, x=x, y=y, demand=demand)
            for index, (x, y, demand) in enumerate(args.customer, start=1)
        ]
        instance = CVRPInstance(
            name=getattr(args, "name", None) or "custom_instance",
            depot=Depot(x=depot_x, y=depot_y),
            customers=customers,
            num_vehicles=vehicles,
            vehicle_capacity=capacity,
            seed=args.seed,
        )
        print(f"\n🧭 Custom instance created: {instance.n_customers} customers")
        return instance

    elif args.random is not None:
        if args.random < 1:
            raise ValueError("--random must be at least 1")
        print(f"\n🎲 Generating random instance: {args.random} customers")
        vehicles = args.vehicles if args.vehicles is not None else 2
        capacity = args.capacity if args.capacity is not None else 350
        if vehicles < 1 or capacity < 1:
            raise ValueError("--vehicles and --capacity must be positive")
        instance = CVRPGenerator.generate_random(
            n_customers=args.random,
            num_vehicles=vehicles,
            vehicle_capacity=capacity,
            distribution=args.layout,
            seed=args.seed,
        )
        depot_x, depot_y = getattr(args, "depot", None) or (0.0, 0.0)
        instance = CVRPInstance(
            name=getattr(args, "name", None) or instance.name,
            depot=Depot(x=depot_x, y=depot_y),
            customers=instance.customers,
            num_vehicles=vehicles,
            vehicle_capacity=capacity,
            seed=args.seed,
        )
        print(f"  ✅ Generated: {instance.name}")
        return instance

    else:
        # Interactive mode
        return interactive_instance()


# =============================================================================
# Solver Management
# =============================================================================

def get_solvers_to_run(
    solver_choice: str,
    instance: CVRPInstance,
    ortools_timeout: int,
    qaoa_config=None,
) -> dict:
    """
    Determine which solvers to run based on user choice and instance size.

    Returns:
        Dict mapping solver name to solver instance
    """
    solvers = {}

    if solver_choice == "all":
        solvers["RandomFeasible"] = RandomFeasibleSolver()
        solvers["NearestNeighbor"] = NearestNeighborSolver()

        # Warn if BruteForce would be skipped
        if instance.n_customers > 8:
            print(f"\n⚠️  BruteForce solver skipped: {instance.n_customers} customers > 8-customer limit")
        else:
            solvers["BruteForce"] = BruteForceSolver()

        try:
            solvers["ORTools"] = ORToolsCVRPSolver(time_limit_ms=ortools_timeout * 1000)
        except ImportError:
            print("⚠️  ORTools not available (ortools package not installed)")

    elif solver_choice == "random":
        solvers["RandomFeasible"] = RandomFeasibleSolver()
    elif solver_choice == "nn":
        solvers["NearestNeighbor"] = NearestNeighborSolver()
    elif solver_choice == "bruteforce":
        if instance.n_customers > 8:
            print(f"❌ BruteForce: instance has {instance.n_customers} customers (limit: 8)")
            print("   Use --solver all to auto-skip large instances, or choose another solver.")
            sys.exit(1)
        solvers["BruteForce"] = BruteForceSolver()
    elif solver_choice == "ortools":
        try:
            solvers["ORTools"] = ORToolsCVRPSolver(time_limit_ms=ortools_timeout * 1000)
        except ImportError:
            print("❌ ORTools not available. Install with: pip install '.[classical]'")
            sys.exit(1)
    elif solver_choice == "qaoa":
        if instance.num_vehicles != 1:
            raise ValueError(
                "QAOA currently supports one vehicle only. Set --vehicles 1 "
                "or select a classical solver for multi-vehicle CVRP."
            )
        if instance.total_demand() > instance.vehicle_capacity:
            raise ValueError(
                "QAOA requires all selected customers to fit in the single "
                "vehicle. Reduce customer demand or increase --capacity."
            )
        from q_route.quantum.qaoa import QAOAConfig
        qaoa_config = qaoa_config or QAOAConfig()
        solvers["QAOA"] = QAOACVRPSolver(config=qaoa_config)

    return solvers


# =============================================================================
# Output Formatting
# =============================================================================

def format_instance_summary(instance: CVRPInstance) -> str:
    """Format instance summary for display."""
    total_demand = instance.total_demand()
    total_capacity = instance.num_vehicles * instance.vehicle_capacity
    gap_pct = ((total_capacity - total_demand) / total_capacity * 100) if total_capacity > 0 else 0

    customer_lines = [
        f"  C{customer.id}: ({customer.x:.2f}, {customer.y:.2f}), demand={customer.demand}"
        for customer in instance.customers
    ]
    return (
        f"\n📊 Instance Summary:\n"
        f"  Name:              {instance.name}\n"
        f"  Customers (N):     {instance.n_customers}\n"
        f"  Vehicles (M):      {instance.num_vehicles}\n"
        f"  Capacity/Vehicle:  {instance.vehicle_capacity}\n"
        f"  Depot:             ({instance.depot.x:.2f}, {instance.depot.y:.2f})\n"
        f"  Total Demand:      {total_demand}\n"
        f"  Total Capacity:    {total_capacity}\n"
        f"  Excess Capacity:   {total_capacity - total_demand} ({gap_pct:.1f}%)\n"
        f"  Customers:\n" + "\n".join(customer_lines)
    )


def format_comparison_table(
    solutions: dict,
    instance: Optional[CVRPInstance] = None,
    cost_config: Optional[CostConfig] = None,
) -> str:
    """Format solver comparison with optional estimated route cost."""
    lines = ["\n📈 Solver Comparison:"]
    lines.append(
        "┌────────────────────┬──────────┬──────────┬────────────────┬──────────┬─────────┐"
    )
    lines.append(
        "│ Solver             │ Feasible │ Distance │ Estimated Cost │ Time(ms) │ Gap(%)  │"
    )
    lines.append(
        "├────────────────────┼──────────┼──────────┼────────────────┼──────────┼─────────┤"
    )

    best_distance = min(
        (solution.total_distance for solution in solutions.values()
         if solution.is_feasible),
        default=float("inf"),
    )

    for name, solution in solutions.items():
        feasible_str = "✓" if solution.is_feasible else "✗"
        distance_str = f"{solution.total_distance:.2f}" if solution.is_feasible else "—"
        if solution.is_feasible and best_distance < float("inf"):
            gap_pct = (
                (solution.total_distance - best_distance) / best_distance * 100
                if best_distance else 0.0
            )
        else:
            gap_pct = float("nan")
        gap_str = f"{gap_pct:.1f}%" if solution.is_feasible else "—"

        if solution.is_feasible and instance is not None and cost_config is not None:
            cost = calculate_solution_cost(instance, solution, cost_config)
            cost_str = format_money(cost["total_cost"], cost["currency"])
        else:
            cost_str = "—"
        lines.append(
            f"│ {name:18} │ {feasible_str:8} │ {distance_str:8} │ "
            f"{cost_str:14} │ {solution.runtime_ms:8.2f} │ {gap_str:7} │"
        )

    lines.append(
        "└────────────────────┴──────────┴──────────┴────────────────┴──────────┴─────────┘"
    )
    return "\n".join(lines)


def format_detailed_routes(
    instance: CVRPInstance,
    solution_dict: dict,
    verbose: bool = False,
    cost_config: Optional[CostConfig] = None,
) -> str:
    """Format detailed routes, including per-vehicle estimated costs."""
    lines = ["\n🚗 Detailed Routes:"]

    for name, solution in solution_dict.items():
        if not solution.is_feasible:
            lines.append(f"\n  {name}: INFEASIBLE")
            if solution.violations:
                for v in solution.violations:
                    lines.append(f"    - {v}")
            continue

        lines.append(f"\n  {name}:")
        lines.append(f"    Total Distance: {solution.total_distance:.2f}")
        lines.append(f"    Runtime: {solution.runtime_ms:.2f} ms")
        breakdown = (
            calculate_solution_cost(instance, solution, cost_config)
            if cost_config is not None else None
        )

        for v_idx, (route, load) in enumerate(zip(solution.routes, solution.vehicle_loads)):
            if route:
                route_str = " → ".join(map(str, [0] + route + [0]))
                lines.append(
                    f"    Vehicle {v_idx + 1}: {route_str} "
                    f"(load: {load}/{instance.vehicle_capacity})"
                )
            else:
                lines.append(f"    Vehicle {v_idx + 1}: (empty)")
            if breakdown is not None and v_idx < len(breakdown["vehicles"]):
                vehicle_cost = breakdown["vehicles"][v_idx]
                lines.append(
                    f"      Distance: {vehicle_cost['distance']:.2f} | "
                    f"Distance cost: {format_money(vehicle_cost['distance_cost'], breakdown['currency'])} | "
                    f"Fixed cost: {format_money(vehicle_cost['fixed_cost'], breakdown['currency'])} | "
                    f"Total: {format_money(vehicle_cost['total_cost'], breakdown['currency'])}"
                )

        if breakdown is not None:
            lines.append(
                f"    Estimated total cost: "
                f"{format_money(breakdown['total_cost'], breakdown['currency'])} "
                f"({breakdown['active_vehicles']} active vehicles)"
            )

    return "\n".join(lines)


# =============================================================================
# Cost Configuration
# =============================================================================

def build_cost_config(args: argparse.Namespace) -> CostConfig:
    """Create the estimate model from flags or interactive prompts."""
    interactive = bool(getattr(args, "interactive", False))
    rate = getattr(args, "cost_per_distance", None)
    fixed = getattr(args, "fixed_vehicle_cost", None)
    currency = getattr(args, "currency", None)

    if rate is None:
        rate = (
            prompt_float("  Cost per distance unit (e.g. INR/km)", 1.0, min_value=0.0)
            if interactive else 1.0
        )
    if fixed is None:
        fixed = (
            prompt_float("  Fixed cost per used vehicle", 0.0, min_value=0.0)
            if interactive else 0.0
        )
    if currency is None:
        if interactive:
            currency = input("  Currency code [INR]: ").strip() or "INR"
        else:
            currency = "INR"

    return CostConfig(
        cost_per_distance=float(rate),
        fixed_vehicle_cost=float(fixed),
        currency=currency.strip(),
    )


# =============================================================================
# Main Runner
# =============================================================================

def run_cli(args: argparse.Namespace) -> None:
    """Main CLI runner."""
    # Load or generate instance
    instance = load_or_generate_instance(args)

    # Optionally save instance
    if args.save:
        print(f"\n💾 Saving instance to: {args.save}")
        CVRPGenerator.to_json(instance, args.save)
        print("  ✅ Saved")

    # Print instance summary
    print(format_instance_summary(instance))

    solver_choice = args.solver
    if getattr(args, "interactive", False):
        solver_choice = prompt_choice(
            "  Select solver",
            ["all", "random", "nn", "bruteforce", "ortools", "qaoa"],
            default=solver_choice,
        )

    cost_config = build_cost_config(args)
    print(
        "\n💰 Cost model: distance × "
        f"{format_money(cost_config.cost_per_distance, cost_config.currency)} "
        "+ fixed charge × active vehicles "
        f"({format_money(cost_config.fixed_vehicle_cost, cost_config.currency)} each)"
    )

    from q_route.quantum.qaoa import QAOAConfig
    qaoa_config = QAOAConfig(
        reps=getattr(args, "qaoa_reps", 1),
        shots=getattr(args, "qaoa_shots", 1024),
        maxiter=getattr(args, "qaoa_maxiter", 100),
        optimizer=getattr(args, "qaoa_optimizer", "COBYLA"),
        seed=getattr(args, "seed", 42),
    )

    # Get solvers and run
    print(f"\n🔧 Solver Configuration: {solver_choice}")
    solvers = get_solvers_to_run(
        solver_choice, instance, args.ortools_timeout, qaoa_config=qaoa_config
    )

    if not solvers:
        print("❌ No solvers selected or available.")
        sys.exit(1)

    print(f"  Running {len(solvers)} solver(s)...\n")

    solutions = {}
    for solver_name, solver in solvers.items():
        try:
            print(f"  ⏳ {solver_name}...", end=" ", flush=True)
            solution = solver.solve(instance)
            solutions[solver_name] = solution
            status = "✓" if solution.is_feasible else "✗"
            print(f"{status} ({solution.runtime_ms:.2f} ms)")
        except Exception as e:
            print(f"❌ {str(e)}")

    # Print results
    print(format_comparison_table(solutions, instance, cost_config))

    if args.verbose:
        print(format_detailed_routes(
            instance, solutions, verbose=True, cost_config=cost_config
        ))

    # Summary
    feasible_count = sum(1 for s in solutions.values() if s.is_feasible)
    print(f"\n✅ Results: {feasible_count}/{len(solutions)} solvers found feasible solutions")


# =============================================================================
# CLI Entry Point
# =============================================================================

def main() -> None:
    """Main entry point for CLI."""
    parser = build_parser()
    args = parser.parse_args()

    # No instance mode means interactive setup. An explicit customer list is
    # already a complete non-interactive instance definition.
    if len(sys.argv) == 1 or (
        args.file is None
        and args.random is None
        and not args.customer
        and not args.interactive
    ):
        args.interactive = True

    if args.file and (args.random is not None or args.customer):
        parser.error("--file cannot be combined with --random or --customer")
    if args.random is not None and args.customer:
        parser.error("--random cannot be combined with --customer")

    try:
        run_cli(args)
    except KeyboardInterrupt:
        print("\n\n👋 Interrupted by user.")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error: {str(e)}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
