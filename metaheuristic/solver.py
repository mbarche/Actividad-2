import math, random, time
from common.core import evaluate, pareto_solutions, nearest_order

def solve(data, prepared, seed=0, iterations=4000):
    start=time.perf_counter(); rng=random.Random(seed)
    n=len(data["destinations"]); current=nearest_order(data,prepared)
    cur=evaluate(current,data,prepared)
    if cur is None:
        current=list(range(n)); cur=evaluate(current,data,prepared)
    archive=[]; best=cur
    if cur: archive.append(cur)
    for it in range(iterations):
        temp=max(0.01, 20*(1-it/iterations))
        candidate=current[:]
        if n>1:
            a,b=sorted(rng.sample(range(n),2)); candidate[a:b+1]=reversed(candidate[a:b+1])
        sol=evaluate(candidate,data,prepared)
        if sol is None and cur is None:
            current=candidate
        if sol:
            archive.append(sol)
            # Escalar distancia + riesgo + penalización de recargas para la aceptación.
            if cur is None:
                current=candidate; cur=sol
                continue
            old=cur["distance"] + 8*cur["risk"] + 12*cur["recharges"]
            new=sol["distance"] + 8*sol["risk"] + 12*sol["recharges"]
            if new < old or rng.random() < math.exp(min(0,(old-new)/temp)):
                current=candidate; cur=sol
    return {"solutions":pareto_solutions(archive), "elapsed":time.perf_counter()-start}
