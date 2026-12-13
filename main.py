
import argparse
import csv
import json
import math
import statistics
import time
import tracemalloc
from pathlib import Path
from itertools import combinations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from common.core import load_instance, prepare, pareto_solutions
from exact_bb.solver import solve as solve_exact
from geo_heuristic.solver import solve as solve_geo
from metaheuristic.solver import solve as solve_meta


ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "results" / "metrics"
FIGURES = ROOT / "results" / "figures"

ALGORITHMS = {
    "exact_bb": "Branch-and-Bound",
    "geo_heuristic": "Heurística geométrica",
    "metaheuristic": "Simulated Annealing"
}


def mean(values):
    """Calcula la media de una colección de valores."""
    return statistics.mean(values) if values else 0.0


def deviation(values):
    """Calcula la desviación estándar muestral."""
    return statistics.stdev(values) if len(values) > 1 else 0.0


def objective_points(solutions):
    """Extrae los vectores objetivo sin duplicados."""
    return sorted({
        tuple(float(v) for v in s["objectives"])
        for s in solutions
    })


def normalize(points, lower, upper):
    """Normaliza los objetivos mediante límites comunes."""
    return [
        tuple(
            (p[i] - lower[i]) / (upper[i] - lower[i])
            if upper[i] > lower[i] else 0.0
            for i in range(3)
        )
        for p in points
    ]


def hypervolume(points, reference):
    """Calcula el hipervolumen dominado en tres dimensiones.

    Se supone que los tres objetivos se minimizan.
    Utiliza una descomposición exacta por cortes.
    """
    points = [
        p for p in set(points)
        if all(p[i] < reference[i] for i in range(3))
    ]

    if not points:
        return 0.0

    xs = sorted({p[0] for p in points} | {reference[0]})
    volume = 0.0

    for x1, x2 in zip(xs, xs[1:]):
        active = [p for p in points if p[0] <= x1]

        if not active:
            continue

        ys = sorted({p[1] for p in active} | {reference[1]})
        area = 0.0

        for y1, y2 in zip(ys, ys[1:]):
            zs = [p[2] for p in active if p[1] <= y1]

            if zs:
                area += (y2 - y1) * (reference[2] - min(zs))

        volume += (x2 - x1) * area

    return volume


def diversity(points):
    """Calcula la distancia euclídea media entre soluciones."""
    points = sorted(set(points))

    if len(points) < 2:
        return 0.0

    return mean([
        math.dist(a, b)
        for a, b in combinations(points, 2)
    ])


def write_csv(path, rows):
    """Exporta una colección de registros a CSV."""
    if not rows:
        return

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(rows[0].keys())
        )
        writer.writeheader()
        writer.writerows(rows)


def run_one(path, repetitions=5):
    """Ejecuta los tres algoritmos sobre una instancia."""
    data = load_instance(path)

    preparation_start = time.perf_counter()
    prepared = prepare(data)
    preparation_time = time.perf_counter() - preparation_start

    name = Path(path).stem
    n = len(data["destinations"])

    rows = []
    replica_fronts = {}
    all_fronts = {}
    summary = []

    algorithms = {
        "exact_bb": lambda seed: solve_exact(data, prepared),
        "geo_heuristic": lambda seed: solve_geo(data, prepared),
        "metaheuristic": lambda seed: solve_meta(
            data, prepared, seed=seed
        )
    }

    for alg, fn in algorithms.items():
        sols = []

        for rep in range(repetitions):
            seed = rep + 101

            print(
                f"  {alg}: réplica {rep + 1}/{repetitions}",
                flush=True
            )

            # Primera ejecución: medición temporal.
            start = time.perf_counter()
            result = fn(seed)
            elapsed = time.perf_counter() - start

            solutions = result["solutions"]
            sols.extend(solutions)

            replica_fronts[(alg, rep + 1)] = solutions

            # Segunda ejecución: medición independiente de memoria.
            tracemalloc.start()

            try:
                memory_result = fn(seed)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            del memory_result

            rows.append({
                "instance": name,
                "destinations": n,
                "algorithm": alg,
                "replica": rep + 1,
                "seed": seed,
                "preparation_seconds": round(preparation_time, 6),
                "time_seconds": round(elapsed, 6),
                "peak_memory_mb": round(peak / 1024**2, 6),
                "pareto_solutions": len(objective_points(solutions)),
                "feasible": int(bool(solutions)),
                "distance_min": min(
                    (s["objectives"][0] for s in solutions),
                    default=""
                ),
                "risk_min": min(
                    (s["objectives"][1] for s in solutions),
                    default=""
                ),
                "recharges_min": min(
                    (s["recharges"] for s in solutions),
                    default=""
                ),
                "nodes": result.get("nodes", ""),
                "complete": result.get("complete", "")
            })

        all_fronts[alg] = pareto_solutions(sols)

    # Límites comunes para todos los algoritmos y réplicas.
    pool = objective_points([
        s
        for solutions in replica_fronts.values()
        for s in solutions
    ])

    lower = [
        min((p[i] for p in pool), default=0.0)
        for i in range(3)
    ]

    upper = [
        max((p[i] for p in pool), default=1.0)
        for i in range(3)
    ]

    reference = (1.1, 1.1, 1.1)

    # Métricas de calidad por réplica.
    for row in rows:
        key = (row["algorithm"], row["replica"])
        points = objective_points(replica_fronts[key])
        normalized = normalize(points, lower, upper)

        row["hypervolume"] = round(
            hypervolume(normalized, reference), 8
        )

        row["diversity"] = round(
            diversity(normalized), 8
        )

    # Agregación de las réplicas.
    for alg in algorithms:
        group = [r for r in rows if r["algorithm"] == alg]

        times = [r["time_seconds"] for r in group]
        memories = [r["peak_memory_mb"] for r in group]
        volumes = [r["hypervolume"] for r in group]
        diversities = [r["diversity"] for r in group]

        hv_mean = mean(volumes)
        hv_std = deviation(volumes)

        aggregated_points = normalize(
            objective_points(all_fronts[alg]),
            lower,
            upper
        )

        summary.append({
            "instance": name,
            "destinations": n,
            "algorithm": alg,
            "repetitions": repetitions,
            "time_mean": mean(times),
            "time_std": deviation(times),
            "memory_mean_mb": mean(memories),
            "memory_max_mb": max(memories),
            "pareto_mean": mean([
                r["pareto_solutions"] for r in group
            ]),
            "pareto_total": len(aggregated_points),
            "hypervolume_mean": hv_mean,
            "hypervolume_std": hv_std,
            "hypervolume_cv_percent": (
                100 * hv_std / hv_mean if hv_mean > 0 else ""
            ),
            "hypervolume_front": hypervolume(
                aggregated_points, reference
            ),
            "diversity_mean": mean(diversities),
            "diversity_std": deviation(diversities),
            "feasibility_percent": 100 * mean([
                r["feasible"] for r in group
            ]),
            "complete_percent": (
                100 * mean([
                    int(r["complete"]) for r in group
                ])
                if alg == "exact_bb" else ""
            )
        })

    metadata = {
        "destinations": n,
        "preparation_seconds": preparation_time,
        "normalization_min": lower,
        "normalization_max": upper,
        "hypervolume_reference": reference
    }

    return rows, summary, all_fronts, metadata


def plot_metric(summary, metric, ylabel, filename,
                logarithmic=False, error_metric=None):
    """Genera una gráfica comparativa entre algoritmos."""
    fig, ax = plt.subplots(figsize=(8, 5))

    for alg, label in ALGORITHMS.items():
        group = sorted(
            [r for r in summary if r["algorithm"] == alg],
            key=lambda r: r["destinations"]
        )

        group = [
            r for r in group
            if isinstance(r[metric], (int, float))
        ]

        if logarithmic:
            group = [r for r in group if r[metric] > 0]

        if not group:
            continue

        x = [r["destinations"] for r in group]
        y = [r[metric] for r in group]

        if error_metric:
            errors = [r[error_metric] for r in group]

            if logarithmic:
                lower_errors = [
                    min(e, v * 0.99)
                    for e, v in zip(errors, y)
                ]
                errors = [lower_errors, errors]

            ax.errorbar(
                x, y, yerr=errors,
                marker="o", capsize=4, label=label
            )
        else:
            ax.plot(x, y, marker="o", label=label)

    if logarithmic:
        ax.set_yscale("log")

    ax.set_xlabel("Número de destinos")
    ax.set_ylabel(ylabel)
    ax.set_xticks(sorted({
        r["destinations"] for r in summary
    }))

    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES / filename, dpi=200)
    plt.close(fig)


def plot_pareto(fronts):
    """Representa los frentes de Pareto en tres dimensiones."""
    for instance, algorithms in fronts.items():
        fig = plt.figure(figsize=(8, 6))
        ax = fig.add_subplot(111, projection="3d")

        for alg, solutions in algorithms.items():
            points = objective_points(solutions)

            if not points:
                continue

            ax.scatter(
                [p[0] for p in points],
                [p[1] for p in points],
                [p[2] for p in points],
                label=ALGORITHMS[alg],
                s=30,
                alpha=0.8
            )

        ax.set_xlabel("Distancia")
        ax.set_ylabel("Riesgo")
        ax.set_zlabel("Recargas")
        ax.set_title(f"Frentes de Pareto: {instance}")

        if ax.get_legend_handles_labels()[0]:
            ax.legend()

        fig.tight_layout()
        fig.savefig(
            FIGURES / f"pareto_{instance}.png",
            dpi=200
        )
        plt.close(fig)


def generate_figures(summary, fronts):
    """Genera todas las gráficas del estudio experimental."""
    plot_metric(
        summary, "time_mean",
        "Tiempo medio (s, escala logarítmica)",
        "time_log.png",
        logarithmic=True,
        error_metric="time_std"
    )

    plot_metric(
        summary, "memory_mean_mb",
        "Memoria pico media (MiB)",
        "memory.png"
    )

    plot_metric(
        summary, "hypervolume_mean",
        "Hipervolumen medio normalizado",
        "hypervolume.png",
        error_metric="hypervolume_std"
    )

    plot_metric(
        summary, "diversity_mean",
        "Diversidad media normalizada",
        "diversity.png",
        error_metric="diversity_std"
    )

    plot_metric(
        summary, "hypervolume_cv_percent",
        "Coeficiente de variación del hipervolumen (%)",
        "robustness.png"
    )

    plot_metric(
        summary, "feasibility_percent",
        "Réplicas con soluciones factibles (%)",
        "feasibility.png"
    )

    plot_pareto(fronts)


def main():
    parser = argparse.ArgumentParser(
        description="Experimentos de distribución de drones"
    )

    selection = parser.add_mutually_exclusive_group()

    selection.add_argument(
        "--instance",
        help="Ejecuta una instancia JSON concreta"
    )

    selection.add_argument(
        "--all",
        action="store_true",
        help="Ejecuta las cuatro instancias"
    )

    parser.add_argument(
        "--repetitions",
        type=int,
        default=5
    )

    args = parser.parse_args()

    if args.repetitions < 1:
        parser.error("El número de réplicas debe ser positivo.")

    paths = (
        [Path(args.instance)]
        if args.instance
        else sorted((ROOT / "instances").glob("*.json"))
    )

    if not args.all and not args.instance:
        paths = paths[:1]

    if not paths or any(not p.is_file() for p in paths):
        parser.error("No se han encontrado las instancias.")

    METRICS.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)

    rows = []
    summary = []
    fronts = {}
    metadata = {}

    start = time.perf_counter()

    for path in paths:
        print(f"\nInstancia: {path.name}", flush=True)

        r, s, f, m = run_one(path, args.repetitions)

        rows.extend(r)
        summary.extend(s)
        fronts[path.stem] = f
        metadata[path.stem] = m

    write_csv(METRICS / "results.csv", rows)
    write_csv(METRICS / "summary.csv", summary)

    with (METRICS / "pareto_fronts.json").open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(
            fronts, f, indent=2, ensure_ascii=False
        )

    with (METRICS / "experiment_metadata.json").open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(
            metadata, f, indent=2, ensure_ascii=False
        )

    # Elimina únicamente gráficas generadas anteriormente.
    generated_names = [
        "time_log.png", "memory.png", "hypervolume.png",
        "diversity.png", "robustness.png", "feasibility.png"
    ]

    for name in generated_names:
        (FIGURES / name).unlink(missing_ok=True)

    for path in FIGURES.glob("pareto_*.png"):
        path.unlink()

    generate_figures(summary, fronts)

    print("\nExperimento completado.")
    print(f"Réplicas realizadas: {len(rows)}")
    print(f"Tiempo total: {time.perf_counter() - start:.2f} s")
    print(f"Métricas: {METRICS}")
    print(f"Gráficas: {FIGURES}")


if __name__ == "__main__":
    main()
