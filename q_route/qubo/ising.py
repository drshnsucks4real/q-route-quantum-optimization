"""QUBO to Ising conversion using x=(1-Z)/2."""
def _is_quad(key): return isinstance(key[0], tuple)

def qubo_to_ising(Q, offset=0.0):
    variables = set()
    for key in Q:
        variables.update(key if _is_quad(key) else (key,))
    order = sorted(variables)
    index = {v:i for i,v in enumerate(order)}
    h = {i:0.0 for i in range(len(order))}
    J = {}
    constant = float(offset)
    for key, raw in Q.items():
        if not _is_quad(key):
            i, c = index[key], float(raw)
            h[i] -= c/2
            constant += c/2
    for key, raw in Q.items():
        if _is_quad(key):
            i, j, c = index[key[0]], index[key[1]], float(raw)
            if i == j:
                h[i] -= c/2
                constant += c/2
            else:
                a,b = sorted((i,j))
                J[(a,b)] = J.get((a,b),0.0)+c/4
                h[a] -= c/4
                h[b] -= c/4
                constant += c/4
    return h,J,constant

def ising_to_pauli_terms(n_qubits,h,J,ising_offset):
    terms=[]
    if abs(ising_offset)>1e-15: terms.append(("I"*n_qubits,float(ising_offset)))
    for i,c in h.items():
        if abs(c)>1e-15:
            p=["I"]*n_qubits; p[i]="Z"; terms.append(("".join(p),float(c)))
    for (i,j),c in J.items():
        if abs(c)>1e-15:
            p=["I"]*n_qubits; p[i]=p[j]="Z"; terms.append(("".join(p),float(c)))
    return terms

def qubo_energy(Q,offset,x):
    e=float(offset)
    for key,c in Q.items():
        e += c*(x.get(key[0],0)*x.get(key[1],0) if _is_quad(key) else x.get(key,0))
    return float(e)
