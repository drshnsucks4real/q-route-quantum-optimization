"""Position-encoded single-route TSP QUBO builder.

Variables are x[i,p] = 1 when selected customer i occupies route position p.
The encoding has N² binary variables for N customers. This is a single-route
TSP subproblem, not a complete multi-vehicle CVRP formulation.
"""
class RouteQUBOBuilder:
    def __init__(self, instance, single_vehicle_customers=None):
        self.instance = instance
        self.customers = list(single_vehicle_customers if single_vehicle_customers is not None
                              else instance.customer_ids)
        if len(set(self.customers)) != len(self.customers):
            raise ValueError("Duplicate customer IDs")
        if not set(self.customers) <= set(instance.customer_ids):
            raise ValueError("Unknown customer ID")
        self.N_c = len(self.customers)

    def _idx(self, customer_id):
        return self.instance.customer_ids.index(customer_id) + 1

    def var_name(self, i, p):
        if not (0 <= i < self.N_c and 0 <= p < self.N_c):
            raise IndexError("Variable index out of range")
        return (i, p)

    def build_qubo(self, A=None):
        n = self.N_c
        if n == 0:
            return {}, 0.0
        max_edge = max(max(row) for row in self.instance.distance_matrix)
        penalty = float(A if A is not None else n * max_edge + 1.0)
        if penalty <= 0:
            raise ValueError("Penalty must be positive")

        Q = {}
        def add(key, value):
            Q[key] = Q.get(key, 0.0) + float(value)

        # Both row and column one-hot constraints contribute -A*x to every
        # variable, hence the combined linear coefficient is -2A.
        for i in range(n):
            for p in range(n):
                add((i, p), -2.0 * penalty)
            for p in range(n):
                for q in range(p + 1, n):
                    add(((i, p), (i, q)), 2.0 * penalty)

        for p in range(n):
            for i in range(n):
                for j in range(i + 1, n):
                    add(((i, p), (j, p)), 2.0 * penalty)

        # Depot-to-first and last-to-depot travel costs.
        for i, customer_id in enumerate(self.customers):
            add((i, 0), self.instance.distance(0, self._idx(customer_id)))
            add((i, n - 1), self.instance.distance(self._idx(customer_id), 0))

        # Travel costs between adjacent route positions.
        for p in range(n - 1):
            for i, customer_i in enumerate(self.customers):
                for j, customer_j in enumerate(self.customers):
                    if i != j:
                        add(((i, p), (j, p + 1)),
                            self.instance.distance(self._idx(customer_i),
                                                   self._idx(customer_j)))

        # There are N row constraints and N column constraints, each with
        # constant +A after expanding A*(sum(x)-1)^2.
        return Q, 2.0 * penalty * n

    def decode(self, bits):
        route = []
        for position in range(self.N_c):
            chosen = [i for i in range(self.N_c)
                      if bits.get((i, position), 0) == 1]
            if len(chosen) != 1:
                return None
            route.append(self.customers[chosen[0]])
        return route if len(set(route)) == self.N_c else None
