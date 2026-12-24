"""Position-encoded single-route TSP QUBO."""
class RouteQUBOBuilder:
    def __init__(self, instance, single_vehicle_customers=None):
        self.instance=instance
        self.customers=list(single_vehicle_customers if single_vehicle_customers is not None
                            else instance.customer_ids)
        if len(set(self.customers)) != len(self.customers): raise ValueError("Duplicate customer IDs")
        if not set(self.customers) <= set(instance.customer_ids): raise ValueError("Unknown customer ID")
        self.N_c=len(self.customers)
    def _idx(self,cid): return self.instance.customer_ids.index(cid)+1
    def var_name(self,i,p):
        if not (0<=i<self.N_c and 0<=p<self.N_c): raise IndexError("Variable index out of range")
        return (i,p)
    def build_qubo(self,A=None):
        n=self.N_c
        if n==0: return {},0.0
        d=self.instance.distance
        max_edge=max(max(row) for row in self.instance.distance_matrix)
        penalty=float(A if A is not None else n*max_edge+1)
        if penalty<=0: raise ValueError("Penalty must be positive")
        Q={}
        def add(k,v): Q[k]=Q.get(k,0.0)+float(v)
        for i in range(n):
            for p in range(n): add(((i,p),),-2*penalty)
            for p in range(n):
                for q in range(p+1,n): add(((i,p),(i,q)),2*penalty)
        for p in range(n):
            for i in range(n):
                for j in range(i+1,n): add(((i,p),(j,p)),2*penalty)
        for i,cid in enumerate(self.customers):
            add(((i,0),),d(0,self._idx(cid)))
            add(((i,n-1),),d(self._idx(cid),0))
        for p in range(n-1):
            for i,ci in enumerate(self.customers):
                for j,cj in enumerate(self.customers):
                    if i!=j: add(((i,p),(j,p+1)),d(self._idx(ci),self._idx(cj)))
        return Q, penalty*n
    def decode(self,bits):
        route=[]
        for p in range(self.N_c):
            chosen=[i for i in range(self.N_c) if bits.get((i,p),0)==1]
            if len(chosen)!=1: return None
            route.append(self.customers[chosen[0]])
        return route if len(set(route))==self.N_c else None
