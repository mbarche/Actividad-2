# Actividad 2 — Distribución de drones

Comparación de Branch-and-Bound, heurística geométrica y recocido simulado para planificar circuitos de reparto con restricciones de autonomía y zonas de exclusión aérea. Se minimizan distancia, riesgo y número de recargas.

## Instalación y ejecución

Requisitos: Python 3.10 o superior y Matplotlib. Desde la raíz del proyecto:

```bash
python -m pip install -r requirements.txt
python main.py --all
```

El segundo comando ejecuta las cuatro instancias con cinco réplicas por algoritmo y genera automáticamente las métricas y gráficas. En Bash también puede utilizarse `bash run.sh`. Para una prueba rápida: `python main.py --instance instances/instance_25.json --repetitions 1`. Las ejecuciones sobrescriben los resultados CSV y JSON y regeneran las gráficas; una prueba parcial sustituye los resultados completos.

## Estructura

- `common/core.py`: geometría, grafo de visibilidad, Dijkstra, evaluación y dominancia.
- `exact_bb/solver.py`: búsqueda en profundidad con cotas inferiores y límites de búsqueda.
- `geo_heuristic/solver.py`: vecino más próximo desde todos los destinos, inversión de rutas y vecindario 2-opt determinista.
- `metaheuristic/solver.py`: recocido simulado con 4000 iteraciones, movimientos 2-opt y archivo de candidatos factibles.
- `instances/`: cuatro instancias JSON de 10, 15, 20 y 25 destinos, con tres polígonos cada una.
- `main.py`: protocolo experimental y visualización.
- `results/metrics/`: observaciones individuales, resumen, frentes agregados y parámetros de normalización.
- `results/figures/`: diez gráficas generadas automáticamente.

## Modelo y datos

Cada JSON contiene `hub`, `destinations`, `stations`, `no_fly_zones`, `battery_capacity`, `consumption_per_distance` y `risk_seed`. Los nodos tienen identificador y coordenadas; los polígonos son listas de vértices. La capacidad es 85 y el consumo por unidad de distancia es 1. Los caminos se calculan sobre un grafo de visibilidad con vértices auxiliares en los obstáculos. Se permite recorrer sus bordes, no atravesar sus interiores. La distancia es euclídea por segmento; el riesgo sintético dirigido se obtiene mediante SHA-256 de los identificadores y la semilla. Se precalcula un camino de distancia mínima por par de nodos importantes. Las recargas completas se insertan mediante una política preventiva determinista.

## Algoritmos y protocolo

Branch-and-Bound ordena las ramas mediante una cota de distancia que suma el coste parcial y costes mínimos de salida pendientes. La poda por dominancia utiliza cero como cota de riesgo y recargas. Límites: 3 segundos y 250000 nodos. La heurística geométrica explora rutas greedy y sus vecinos 2-opt sin aleatoriedad. El recocido simulado usa la función de aceptación distancia + 8 × riesgo + 12 × recargas, temperatura lineal decreciente desde 20 con mínimo 0,01 y semillas 101–105. Los frentes se filtran por dominancia en los tres objetivos, no por la función escalar.

Cada réplica ejecuta el algoritmo dos veces: una para tiempo sin instrumentación y otra para memoria pico con `tracemalloc`. El preprocesamiento común se cronometra aparte y queda excluido de ambas mediciones. La memoria se expresa en MiB. Se calculan media y desviación estándar muestral, hipervolumen tridimensional exacto con referencia normalizada (1.1, 1.1, 1.1), diversidad como distancia euclídea media entre vectores normalizados distintos y robustez mediante coeficiente de variación del hipervolumen y tasa de factibilidad. Los límites de normalización son comunes a los algoritmos y réplicas de cada instancia; no permiten comparar directamente hipervolúmenes entre tamaños.

## Resultados incluidos

Se conservan los resultados finales obtenidos en Windows: 60 observaciones, cinco por combinación, 100 % de factibilidad observada y 222,48 segundos de ejecución total. `summary.csv` contiene 12 filas agregadas; `pareto_fronts.json` contiene 85 soluciones en los frentes agregados por algoritmo e instancia. La heurística geométrica es la más rápida en los cuatro tamaños; el recocido simulado obtiene el mayor hipervolumen agregado en los cuatro. Los tiempos pueden variar según el equipo.

## Limitaciones

Branch-and-Bound no completó ninguna de sus 20 búsquedas; no certifica optimalidad. La cota de riesgo y recargas es débil. La búsqueda enumera órdenes de entrega, no todas las decisiones de recarga ni todos los caminos físicos posibles. El evaluador puede rechazar órdenes factibles, no contempla cadenas de estaciones y fija los caminos por distancia mínima, restringiendo el espacio multiobjetivo. El riesgo es sintético, no una estimación operacional. La geometría admite contactos con los bordes. `tracemalloc` mide asignaciones Python, no la memoria total del proceso; las dos invocaciones de una réplica limitada por tiempo pueden explorar cantidades distintas de nodos. Cinco réplicas proporcionan evidencia descriptiva, no una garantía estadística general.
