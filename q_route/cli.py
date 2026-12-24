"""Simple CLI for the classical baseline."""
import argparse, random
from q_route.env import Customer,Depot,CVRPInstance
from q_route.solvers import NearestNeighborSolver

def main():
    p=argparse.ArgumentParser(description="Q-Route CVRP baseline")
    p.add_argument("--random",type=int,default=5,metavar="N")
    p.add_argument("--vehicles",type=int,default=2)
    p.add_argument("--capacity",type=int,default=350)
    p.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    rng=random.Random(a.seed)
    customers=[Customer(i+1,rng.uniform(0,10),rng.uniform(0,10),rng.randint(1,max(1,min(100,a.capacity))))
               for i in range(a.random)]
    inst=CVRPInstance("cli",Depot(),customers,a.vehicles,a.capacity,a.seed)
    sol=NearestNeighborSolver().solve(inst)
    print(f"Feasible: {sol.is_feasible}\nDistance: {sol.total_distance:.3f}\nRoutes: {sol.routes}")
    if sol.violations: print("Violations:", "; ".join(sol.violations))

if __name__=="__main__": main()
