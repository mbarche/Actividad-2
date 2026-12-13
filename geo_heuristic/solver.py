
import time
from common.core import evaluate, pareto_solutions


def solve(data, prepared):
    """Construye y mejora rutas mediante una heurística geométrica."""
    start = time.perf_counter()
    n = len(data["destinations"])
    matrix = prepared[1]

    orders = set()
    sols = []

    # Construcción greedy desde todos los destinos iniciales.
    for first in range(n):
        remaining = set(range(n)) - {first}
        order = [first]
        current = first + 1

        while remaining:
            candidates = []

            for k in remaining:
                leg = matrix[current][k + 1]

                if leg:
                    candidates.append((leg[0], k))

            if not candidates:
                break

            _, k = min(candidates)
            order.append(k)
            remaining.remove(k)
            current = k + 1

        if len(order) == n:
            orders.add(tuple(order))
            orders.add(tuple(reversed(order)))

    # Evaluación de las rutas y exploración del vecindario 2-opt.
    evaluated = set()

    def check(order):
        """Evalúa una ruta si no se ha procesado anteriormente."""
        key = tuple(order)

        if key in evaluated:
            return

        evaluated.add(key)
        solution = evaluate(list(order), data, prepared)

        if solution is not None:
            sols.append(solution)

    for order in sorted(orders):
        check(order)

        # Explora alternativas mediante inversión de segmentos.
        for i in range(n - 1):
            for j in range(i + 1, n):
                candidate = (
                    order[:i]
                    + order[i:j + 1][::-1]
                    + order[j + 1:]
                )

                check(candidate)

    return {
        "solutions": pareto_solutions(sols),
        "elapsed": time.perf_counter() - start
    }
