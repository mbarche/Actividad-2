
import math
import time

from common.core import evaluate, pareto_solutions, nearest_order


def solve(data, prepared, time_limit=3.0, node_limit=250000):
    """Branch-and-Bound multiobjetivo con cotas inferiores.

    Explora permutaciones de destinos mediante búsqueda en profundidad.
    Aplica poda por dominancia sobre cotas inferiores conservadoras.
    """
    start = time.perf_counter()

    n = len(data["destinations"])
    matrix = prepared[1]

    visited = 0
    pruned = 0
    interrupted = False
    feasible = []

    # Matriz de distancias mínimas entre hub y destinos.
    distances = [
        [
            matrix[i][j][0]
            if matrix[i][j] is not None
            else math.inf
            for j in range(n + 1)
        ]
        for i in range(n + 1)
    ]

    def register(solution):
        """Actualiza el frente de soluciones no dominadas."""
        if solution is not None:
            feasible[:] = pareto_solutions(
                feasible + [solution]
            )

    def lower_bound(current, remaining, partial):
        """Calcula una cota inferior del coste de completar la ruta."""
        if not remaining:
            return partial + distances[current][0]

        pending = [k + 1 for k in remaining]

        # Coste mínimo para alcanzar un destino pendiente.
        bound = partial + min(
            distances[current][j] for j in pending
        )

        # Cada destino pendiente necesita una arista de salida,
        # hacia otro destino pendiente o hacia el hub.
        for i in pending:
            bound += min(
                distances[i][j]
                for j in pending + [0]
                if i != j
            )

        return bound

    def dominated_bound(distance_bound):
        """Comprueba si una solución domina la cota inferior."""
        bound = (distance_bound, 0.0, 0)

        for solution in feasible:
            objectives = solution["objectives"]

            if (
                all(a <= b for a, b in zip(objectives, bound))
                and any(a < b for a, b in zip(objectives, bound))
            ):
                return True

        return False

    def limit_reached():
        """Comprueba los límites de exploración."""
        return (
            visited >= node_limit
            or time.perf_counter() - start >= time_limit
        )

    def dfs(prefix, remaining, current, partial):
        """Explora recursivamente el árbol de permutaciones."""
        nonlocal visited, pruned, interrupted

        if limit_reached():
            interrupted = True
            return

        visited += 1

        bound = lower_bound(current, remaining, partial)

        if math.isinf(bound) or dominated_bound(bound):
            pruned += 1
            return

        if not remaining:
            register(evaluate(prefix, data, prepared))
            return

        # Explora primero las extensiones más prometedoras.
        candidates = []

        for k in remaining:
            cost = distances[current][k + 1]

            if math.isfinite(cost):
                estimate = lower_bound(
                    k + 1,
                    remaining - {k},
                    partial + cost
                )

                candidates.append((estimate, cost, k))

        for _, cost, k in sorted(candidates):
            if limit_reached():
                interrupted = True
                return

            dfs(
                prefix + [k],
                remaining - {k},
                k + 1,
                partial + cost
            )

    # Soluciones iniciales mediante vecino más próximo.
    seed_order = nearest_order(data, prepared)

    if len(seed_order) == n:
        register(evaluate(seed_order, data, prepared))

        register(
            evaluate(
                list(reversed(seed_order)),
                data,
                prepared
            )
        )

    # Exploración del árbol de búsqueda.
    dfs([], set(range(n)), 0, 0.0)

    return {
        "solutions": pareto_solutions(feasible),
        "nodes": visited,
        "pruned": pruned,
        "elapsed": time.perf_counter() - start,
        "complete": not interrupted
    }