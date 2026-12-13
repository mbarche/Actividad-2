import json, math, random, time
from pathlib import Path

def load_instance(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    required = {"hub", "destinations", "stations", "no_fly_zones", "battery_capacity"}
    missing = required - data.keys()
    if missing:
        raise ValueError(f"Faltan campos en la instancia: {sorted(missing)}")
    return data

def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])

def orient(a, b, c):
    return (b["x"]-a["x"])*(c["y"]-a["y"]) - (b["y"]-a["y"])*(c["x"]-a["x"])

def on_segment(a, b, p, eps=1e-9):
    return (min(a["x"],b["x"])-eps <= p["x"] <= max(a["x"],b["x"])+eps and
            min(a["y"],b["y"])-eps <= p["y"] <= max(a["y"],b["y"])+eps and
            abs(orient(a,b,p)) <= eps)

def segments_intersect(a, b, c, d):
    o1, o2, o3, o4 = orient(a,b,c), orient(a,b,d), orient(c,d,a), orient(c,d,b)
    if ((o1 > 0 and o2 < 0) or (o1 < 0 and o2 > 0)) and ((o3 > 0 and o4 < 0) or (o3 < 0 and o4 > 0)):
        return True
    return ((abs(o1) < 1e-9 and on_segment(a,b,c)) or
            (abs(o2) < 1e-9 and on_segment(a,b,d)) or
            (abs(o3) < 1e-9 and on_segment(c,d,a)) or
            (abs(o4) < 1e-9 and on_segment(c,d,b)))

def point_inside(p, poly):
    inside = False
    for i, a in enumerate(poly):
        b = poly[(i+1) % len(poly)]
        if on_segment(a,b,p):
            return False  # recorrer el borde se considera permitido
        if ((a["y"] > p["y"]) != (b["y"] > p["y"])):
            xhit = (b["x"]-a["x"])*(p["y"]-a["y"])/(b["y"]-a["y"]) + a["x"]
            if p["x"] < xhit:
                inside = not inside
    return inside

def visible(a, b, polygons):
    mid = {"x": (a["x"]+b["x"])/2, "y": (a["y"]+b["y"])/2}
    for poly in polygons:
        if point_inside(mid, poly):
            return False
        for i, c in enumerate(poly):
            d = poly[(i+1) % len(poly)]
            # Se permiten contactos en vértices, pero no cruces del interior.
            if segments_intersect(a,b,c,d):
                if not (on_segment(a,b,c) or on_segment(a,b,d)):
                    return False
    return True

def build_visibility(data):
    important = [data["hub"]] + data["destinations"] + data["stations"]
    aux = []
    for pi, poly in enumerate(data["no_fly_zones"]):
        for vi, p in enumerate(poly):
            aux.append({"id": f"obs{pi}_v{vi}", "x": p["x"], "y": p["y"], "type": "aux"})
    nodes = important + aux
    n = len(nodes)
    graph = [[] for _ in nodes]
    for i in range(n):
        for j in range(i+1, n):
            if visible(nodes[i], nodes[j], data["no_fly_zones"]):
                w = dist(nodes[i], nodes[j])
                graph[i].append((j,w)); graph[j].append((i,w))
    return important, nodes, graph

def shortest_path(i, j, nodes, graph):
    import heapq
    ds = [float("inf")]*len(nodes); prev = [None]*len(nodes)
    ds[i] = 0; q = [(0,i)]
    while q:
        d,u = heapq.heappop(q)
        if d != ds[u]: continue
        if u == j: break
        for v,w in graph[u]:
            nd = d+w
            if nd < ds[v]:
                ds[v]=nd; prev[v]=u; heapq.heappush(q,(nd,v))
    if math.isinf(ds[j]): return None
    path=[]; cur=j
    while cur is not None:
        path.append(cur); cur=prev[cur]
    return ds[j], list(reversed(path))

def prepare(data):
    important, nodes, graph = build_visibility(data)
    m=len(important)
    matrix=[[None]*m for _ in range(m)]
    for i in range(m):
        for j in range(m):
            if i != j:
                leg=shortest_path(i,j,nodes,graph)
                if leg is not None:
                    matrix[i][j]=(leg[0],leg[1],path_metrics(leg[1],nodes,data)[1])
    return important, matrix


def edge_risk(a, b, data):
    """Calcula un riesgo reproducible e independiente de la distancia."""
    import hashlib

    key = f'{data.get("risk_seed", 17)}|{a.get("id", "aux")}|{b.get("id", "aux")}'
    digest = hashlib.sha256(key.encode("utf-8")).digest()

    return round(
        0.15 + int.from_bytes(digest[:4], "big") / 0xFFFFFFFF * 0.85,
        4
    )


def path_metrics(path_indices, nodes, data):
    """Calcula distancia y riesgo de todos los segmentos de un camino."""
    distance = 0.0
    risk = 0.0

    for u, v in zip(path_indices, path_indices[1:]):
        a = nodes[u]
        b = nodes[v]

        distance += dist(a, b)
        risk += edge_risk(a, b, data)

    return distance, risk


def evaluate(order, data, prepared=None):
    """Evalúa una ruta y comprueba las restricciones de batería."""
    important, matrix = prepared or prepare(data)

    n = len(data["destinations"])
    station_start = 1 + n

    if sorted(order) != list(range(n)):
        return None
    sequence = [0] + [1 + i for i in order] + [0]

    full = [0]
    total_dist = 0.0
    total_risk = 0.0
    stops = 0

    battery_used = 0.0
    capacity = float(data["battery_capacity"])
    rate = float(data.get("consumption_per_distance", 1.0))


    def metrics(i, j):
        leg = matrix[i][j]

        if leg is None:
            return None

        return leg[0], leg[2]

    for target in sequence[1:]:

        leg = matrix[full[-1]][target]

        if leg is None:
            return None

        leg_consumption = leg[0] * rate

        # Comprobar si podemos llegar directamente al siguiente punto.
        reserve = min((matrix[target][si][0]*rate for si in range(station_start,len(important)) if matrix[target][si] is not None), default=float('inf')) if target != 0 and data['stations'] else 0
        if battery_used + leg_consumption + reserve > capacity + 1e-9:

            candidates = []

            # Buscar una estación de recarga alcanzable.
            for si in range(len(data["stations"])):

                station_idx = station_start + si

                to_station = matrix[full[-1]][station_idx]
                onward = matrix[station_idx][target]

                if to_station is None or onward is None:
                    continue

                first_use = to_station[0] * rate
                second_use = onward[0] * rate

                # Llegar a la estación con la batería restante
                # y salir de ella con batería completa.
                if (
                    battery_used + first_use <= capacity + 1e-9
                    and second_use + reserve <= capacity + 1e-9
                ):
                    candidates.append((
                        to_station[0] + onward[0],
                        station_idx
                    ))

            if not candidates:
                return None

            _, station_idx = min(candidates)

            m1 = metrics(full[-1], station_idx)
            m2 = metrics(station_idx, target)

            if m1 is None or m2 is None:
                return None

            total_dist += m1[0] + m2[0]
            total_risk += m1[1] + m2[1]

            full.extend([station_idx, target])
            stops += 1

            # La batería se considera llena al salir de la estación.
            battery_used = matrix[station_idx][target][0] * rate

        else:

            m = metrics(full[-1], target)

            if m is None:
                return None

            total_dist += m[0]
            total_risk += m[1]

            full.append(target)
            battery_used += leg_consumption

    return {
        "objectives": (
            round(total_dist, 4),
            round(total_risk, 4),
            stops
        ),
        "route": [important[i]["id"] for i in full],
        "distance": total_dist,
        "risk": total_risk,
        "recharges": stops
    }

def dominates(a,b):
    return all(x<=y for x,y in zip(a,b)) and any(x<y for x,y in zip(a,b))

def pareto_solutions(solutions):
    unique={}
    for s in solutions:
        unique[tuple(s["objectives"])]=s
    vals=list(unique.values())
    return [s for s in vals if not any(dominates(t["objectives"],s["objectives"]) for t in vals if t is not s)]

def nearest_order(data, prepared):
    n=len(data["destinations"]); current=0; remaining=set(range(n)); order=[]
    while remaining:
        choices=[]
        for k in remaining:
            leg=prepared[1][current][1+k]
            if leg: choices.append((leg[0],k))
        if not choices: return list(range(n))
        _,k=min(choices); order.append(k); remaining.remove(k); current=1+k
    return order
