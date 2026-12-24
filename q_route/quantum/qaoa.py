"""Optional QAOA solver backed by Qiskit 2.x and Qiskit Aer.

The default X mixer is unconstrained. Samples may violate route one-hot
constraints; only decoded permutations are accepted. Capacity must be checked
separately because this is a single-route TSP encoding.
"""
from dataclasses import dataclass, field
import math
import time
from q_route.qubo.ising import qubo_to_ising, qubo_energy

@dataclass
class QAOAConfig:
    reps: int=1
    shots: int=1024
    maxiter: int=100
    seed: int=42
    optimizer: str="COBYLA"
    initial_point: list[float] | None=None
    def __post_init__(self):
        if min(self.reps,self.shots,self.maxiter)<1: raise ValueError("reps, shots and maxiter must be positive")
        if self.optimizer.upper() not in {"COBYLA","SPSA"}: raise ValueError("optimizer must be COBYLA or SPSA")

@dataclass
class QAOAResult:
    best_bits: dict=field(default_factory=dict)
    best_energy: float=math.inf
    counts: dict=field(default_factory=dict)
    parameters: list[float]=field(default_factory=list)
    valid_samples: int=0
    total_samples: int=0
    runtime_ms: float=0.0
    metadata: dict=field(default_factory=dict)

class QAOASolver:
    def __init__(self, config=None): self.config=config or QAOAConfig()

    @staticmethod
    def _imports():
        try:
            from qiskit.circuit.library import QAOAAnsatz
            from qiskit.quantum_info import SparsePauliOp
            from qiskit.transpiler import generate_preset_pass_manager
            from qiskit_aer import AerSimulator
            from scipy.optimize import minimize
        except ImportError as exc:
            raise ImportError('Install quantum extras with: pip install -e ".[quantum]"') from exc
        return QAOAAnsatz,SparsePauliOp,generate_preset_pass_manager,AerSimulator,minimize

    def _operator(self,Q,offset):
        _,SparsePauliOp,_,_,_=self._imports()
        h,J,c=qubo_to_ising(Q,offset)
        n=len(h)
        if n==0: raise ValueError("QUBO has no variables")
        terms=[]
        if abs(c)>1e-15: terms.append(("I"*n,c))
        # Qiskit labels store qubit zero at the right-hand end.
        for i,v in h.items():
            if abs(v)>1e-15:
                p=["I"]*n; p[n-1-i]="Z"; terms.append(("".join(p),v))
        for (i,j),v in J.items():
            if abs(v)>1e-15:
                p=["I"]*n; p[n-1-i]=p[n-1-j]="Z"; terms.append(("".join(p),v))
        if not terms: terms=[("I"*n,0.0)]
        return SparsePauliOp.from_list(terms).simplify(),n

    @staticmethod
    def _bits(bitstring,n):
        s=bitstring.replace(" ","")
        if len(s)!=n or set(s)-{"0","1"}: raise ValueError(f"Invalid counts key: {bitstring}")
        return [int(x) for x in s[::-1]]

    def solve_qubo(self,Q,offset=0.0):
        QAOAAnsatz,_,make_pm,AerSimulator,minimize=self._imports()
        start=time.perf_counter()
        op,n=self._operator(Q,offset)
        backend=AerSimulator(method="matrix_product_state",seed_simulator=self.config.seed)
        circuit=QAOAAnsatz(op,reps=self.config.reps)
        circuit.measure_all()
        pm=make_pm(backend=backend,optimization_level=1,seed_transpiler=self.config.seed)
        circuit=pm.run(circuit)
        variables=sorted({v for k in Q for v in (k if isinstance(k[0],tuple) else (k,))})
        if len(variables)!=n: raise ValueError("QUBO variable indexing mismatch")
        x0=self.config.initial_point or [0.1]*(2*self.config.reps)
        if len(x0)!=2*self.config.reps: raise ValueError("initial_point length must be 2*reps")

        def objective(theta):
            counts=backend.run(circuit.assign_parameters(theta),shots=self.config.shots).result().get_counts()
            total=sum(counts.values()); mean=0.0
            for string,count in counts.items():
                bits=self._bits(string,n)
                assignment={v:bits[i] for i,v in enumerate(variables)}
                mean += count*qubo_energy(Q,offset,assignment)
            return mean/total

        opt=minimize(objective,x0,method=self.config.optimizer.upper(),
                     options={"maxiter":self.config.maxiter})
        counts=backend.run(circuit.assign_parameters(opt.x),shots=self.config.shots).result().get_counts()
        best_bits,best_energy={},math.inf
        valid=0
        for string,count in counts.items():
            bits=self._bits(string,n)
            assignment={v:bits[i] for i,v in enumerate(variables)}
            energy=qubo_energy(Q,offset,assignment)
            if energy<best_energy: best_bits,best_energy=assignment,energy
        return QAOAResult(best_bits,best_energy,dict(counts),list(map(float,opt.x)),
                          valid,sum(counts.values()),(time.perf_counter()-start)*1000,
                          {"optimizer":self.config.optimizer.upper(),"optimizer_success":bool(opt.success),
                           "optimizer_message":str(opt.message),"num_qubits":n,
                           "reps":self.config.reps,"shots":self.config.shots})

    def solve_route(self,builder,capacity=None):
        Q,offset=builder.build_qubo()
        result=self.solve_qubo(Q,offset)
        route=builder.decode(result.best_bits)
        if route is not None and capacity is not None:
            demand={c.id:c.demand for c in builder.instance.customers}
            if sum(demand[c] for c in route)>capacity: route=None
        result.metadata["decoded_route"]=route
        result.metadata["feasible_route"]=route
        return result
