# ClimateGraph v2: el flujo de los datos

Documento interno para quien vaya a tocar el código de v2. Explica qué objetos
existen, qué hace cada clase y por dónde pasa un dato desde el YAML hasta la
figura. Las ideas y su porqué están en `conceptos-v2.md`, y la sintaxis de la
config en `config-language.md`. Este documento cuenta cómo se conectan las
piezas en el código tal como están al cerrar la Etapa 7.

---

## 1. El recorrido en una página

```text
  v2.yaml
     │  config/load.py ─ load_config()
     ▼
  ConfigFile ─────────── lo que el usuario escribió, validado. No lee datos.
     │  products/build.py ─ build()
     ▼
  Plan ───────────────── un Graph de pasos y una FigureRecipe por figura.
     │                   Solo lee las planillas de estaciones.
     │  products/runner.py ─ execute(plan, cache)
     ▼
  results ────────────── {llave del paso: Form | dict | DataArray}
     │                   Lee las fuentes, o carga lo guardado en la caché.
     │  products/runner.py ─ assemble(plan, results)
     ▼
  list[FigureData] ───── cada figura con sus capas listas para dibujar.
     │                   Abre las estaciones de per: site.
     │  plot/render.py ─ render(figure, cfg)
     ▼
  <output>/<gráfico>/<archivo>.jpg
```

`AppKernel.run` (`appkernel.py`) encadena los cinco pasos. Además
configura el log y levanta los workers de dask. La CLI (`cli.py`) solo elige
hasta dónde llegar:

| verbo | load | build | execute | assemble + render |
|---|---|---|---|---|
| `check` | sí | con `--plan` | no | no |
| `process` | sí | sí | sí, y guarda | no |
| `run` | sí | sí | sí, usa y guarda la caché | sí |
| `graph` | sí | sí | solo desde la caché | sí |

Cada paso recibe un objeto y entrega otro, y ninguno mira hacia atrás:

- el render no conoce las fuentes;
- `execute` no conoce el YAML, solo el grafo;
- `build` no lee datos.

Esa separación es lo que hace posible la caché y el verbo `graph`
(sección 7).

---

## 2. Los paquetes y quién usa a quién

```text
 paquete        qué hace                      usa a
 ────────────── ───────────────────────────── ──────────────────────────────
 cli.py         verbos                        appkernel
 appkernel.py   encadena, log, workers        config, products, plot.render
 plot/          dibuja                        products.runner (FigureData)
 products/      planner, ejecución, caché     config, data, selection, ops,
                                              plot.primitive (roles)
 ops/           operadores forma → forma      data, selection
 selection/     where                         data
 data/          fuentes, formas, catálogo     reader, config
 reader/        un formato → xr.Dataset       utils
 config/        esquema v2, load, migrate     registros de reader y plot
```

Reglas de dependencia:

- `config/` no lee datos. Consulta los registros de readers, primitivas y
  decoraciones solo para validar nombres y opciones. La excepción es
  `config/check.py`, que lee las planillas de estaciones para el verbo
  `check`.
- `data/`, `selection/` y `ops/` no saben de gráficos ni de figuras. Trabajan
  con formas.
- `products/` es el único paquete que conoce a la vez la config y los
  operadores.
- `plot/render.py` recibe `FigureData` y no importa nada de `data/` ni de
  `ops/`.

`plot/plot.py` y `plot/plots.py` eran el motor de v1; la Etapa 8 los borró. Las
primitivas (`plot/primitive.py`, `primitives.py`), las decoraciones y
`plot/axes.py` quedaron.

---

## 3. Las estructuras que viajan

### 3.1 La config: `ConfigFile` (`config/model.py`)

Son modelos pydantic con `extra="forbid"` en todos los bloques. Guardan lo que
el usuario escribió, ya validado, y nunca objetos del motor: un `when` sigue
siendo texto y un `where` sigue siendo un dict.

```text
ConfigFile
├── environment  EnvironmentConfig        output, log, workers, cache, figure
├── variables    {nombre: VariableEntry}  el catálogo
├── sources      {nombre: SourceConfig}   reader, path, vars, sites, read, reduce
├── where        {nombre: WhereConfig}    sites, polygon, shapefile, clip_to
└── plots        {nombre: PlotModel}      TimeSeriesPlot, ScatterPlot, …,
                                          CustomPlot
```

`load_config(path)` pasa por tres pasos:

1. `load_raw` lee el YAML o JSON. Resuelve `extends` de forma recursiva con
   `deep_merge`, detecta los ciclos y deja las rutas absolutas, relativas al
   archivo que las escribe.
2. `apply_plot_defaults` mezcla `plots.defaults` bajo cada gráfico.
3. `ConfigFile.model_validate` valida cada bloque y lo que cruza bloques: que
   los nombres existan, que las formas sean compatibles y que las variables
   estén en el catálogo.

Si algo falla, todos los errores salen juntos en un `ConfigError`, cada uno
con su ruta (`plots.mensual.where: …`).

### 3.2 Lo que existe: `Source`, `StationTable`, `Catalog`

- **`Source(name, SourceConfig)`** (`data/source.py`) es una entrada de
  `sources:` con comportamiento. Sabe:
  - su forma (`kind`: `grid`, `points` u `obs`, según el reader);
  - su planilla (`stations`, que se lee una sola vez);
  - qué archivos abrir (`files(when, sites)`);
  - qué archivos podría abrir sin leer cabeceras (`candidates`, para la
    caché);
  - cómo leer: `ingest(vars, when, sites) → Form`.
- **`StationTable`** (`data/stations.py`) es la planilla de una red:
  - `keys`, como llaman a cada estación los archivos;
  - `ids`, como la llaman los títulos y nombres de archivo;
  - lat, lon y el resto de columnas, para filtrar
    (`filter({"region": 13})`, `match`, `suggest`).
- **`Catalog`** (`data/variables.py`) es el bloque `variables:`. Da
  `unit(var)` y `aggregate(var)`. `to_unit(da, unit)` convierte con pint a
  partir del atributo `units`.

### 3.3 El dato leído: las formas (`data/forms.py`)

```text
Form(ds: xr.Dataset, name)        interfaz común:
│                                 .variables .unit(var) .history
│                                 .time_extent .geometry .to_obs()
├── Grid     (time, [z], y, x)    lat/lon 2-D                   WRF, CHIMERE
├── Points   (time, site)         lat, lon y network por sitio  DMC, SINCA
├── Obs      (obs)                time, lat, lon por fila;      estación móvil
│                                 time_bnds opcional
└── Reduced  ()                   sin lugares: lo que queda al colapsarlos
```

Una forma es un `xr.Dataset` que se verificó que tiene esa forma. Todo lo
demás vive dentro del dataset:

- la unidad, en `attrs["units"]` de cada variable;
- la historia, en `attrs["history"]`;
- el conteo de una agregación, en la coordenada `{var}_count`.

Por eso una forma sobrevive a NetCDF sin perder nada, y la caché la guarda y
la carga tal cual. En todo el código, `kind` es el texto `"grid"`, `"points"`,
`"obs"` o `"reduced"`.

### 3.4 Lo que pide una figura: el slot y `LayerNeed`

- El **slot** (un dict, `products/slots.py`) es una combinación de los ejes
  que se conocen sin leer: `{"var", "when", "where"}`. `static_slots(cfg,
  plot)` da todas las de un gráfico, y `active_axes` dice cuáles separan sus
  figuras. `site` y `network` se agregan al ensamblar, porque las estaciones
  solo se conocen después de leer.
- Un **`LayerNeed`** (`products/needs.py`) describe una capa:
  - qué primitiva la dibuja (`kind`);
  - de dónde sale cada rol (`roles`):
    - `{"value": ("WRF", "Temperatura")}`;
    - `{"x": …, "y": …}` en un scatter;
  - sus ejes (`x`, `y`) y sus reducciones (`reduce`, `reduce_rest`);
  - un periodo propio (`when`), la unidad y la etiqueta.

`needs_of(cfg, plot, var)` traduce cada tipo con nombre a capas:

```text
timeseries, timecycle   una series por fuente comparada, x = time
scatter                 una capa con los roles x e y
spatial-map             contourf (grilla) o points (estaciones)
spatial-overlay         las dos, una sobre otra
custom                  sus layers y decorations, tal cual
```

### 3.5 El plan: `Graph`, `Node`, `FigureRecipe`, `Plan` (`products/`)

```text
Plan
├── cfg      ConfigFile
├── sources  {nombre: Source}
├── catalog  Catalog
├── reads    {fuente: {vars, when, sites}}  la unión que lee cada fuente
├── graph    Graph
│              nodes: {llave: Node}         en un orden en que pueden correr
│                Node(key, op, params, inputs, label, kind)
└── figures  [FigureRecipe]
               plot, slot, needs: [LayerNeed], axes, per_site
               leaves:  {(fuente, periodo): llave}   lo que lee cada capa
               reduced: {(capa, rol): llave}         capas de grilla reducidas
```

- **`Node`** es un paso:
  - `op`: el operador (`ingest`, `select`, `units`, `compare`, `pick`,
    `aggregate` o `reduce`);
  - `params`: todo lo que determina el resultado;
  - `inputs`: las llaves de los pasos que consume;
  - `kind`: la forma del resultado, o `layer` para un arreglo listo para
    dibujar.
- **La llave** es `sha1(op, params, llaves de las entradas)`, en 12
  caracteres hexadecimales. `Graph.add` la calcula antes de ejecutar nada.
  Dos pasos iguales tienen la misma llave y son uno solo, y así se comparte el
  trabajo entre gráficos. `label` y `kind` no entran en la llave.
- **`FigureRecipe`** es una figura antes de abrir sus estaciones. No tiene
  datos, solo llaves: `leaves` y `reduced` dicen de qué resultado sale cada
  capa.

### 3.6 Los resultados: `results`, `FigureData`, `LayerData`

- **`execute`** devuelve `{llave: resultado}`, solo para los pasos que las
  figuras leen. Un resultado puede ser:
  - una `Form`;
  - un `dict[str, Form]` (el de `compare`, una forma por fuente);
  - un `xr.DataArray` (el de `reduce`).
- **`FigureData`** (`products/runner.py`) tiene:
  - `plot` y `type`;
  - `slot`, ya con `site` y `network` si hay `per: site`;
  - `axes`, los ejes que separan las figuras del gráfico, para títulos y
    nombres;
  - `layers`.
- **`LayerData`** guarda `need` (su `LayerNeed`) y `data: {rol: DataArray}`.
  Cada arreglo ya está reducido a los ejes que dibuja y en su unidad.
  `empty` dice si no hay nada que dibujar.

### 3.7 La caché: `Cache` (`products/cache.py`)

`Cache(root, plan)` es una carpeta con un NetCDF por cada paso guardado. No
viaja entre los pasos: `execute` la consulta (sección 7).

---

## 4. Qué hace cada clase, y qué no

| pieza | hace | no hace |
|---|---|---|
| modelos de `config/` | validar y guardar lo escrito | leer datos ni crear objetos del motor |
| `load_config` | `extends`, `defaults`, rutas, errores con ruta | validar contra los datos |
| `Source` | elegir archivos, leer, nombrar estaciones, poner la unidad nativa | seleccionar por `where`, convertir unidades |
| `Reader` (`reader/`) | abrir un formato y devolver un Dataset (ciclo de hooks) | saber de formas, gráficos o periodos pedidos |
| `StationTable` | resolver nombres y códigos, filtrar por columnas | leer series |
| `Catalog`, `to_unit` | unidad de despliegue, método de agregación, conversión | decidir cuándo convertir |
| `Form` y subclases | garantizar la forma; dar geometría, unidad e historia | operar |
| `Selection` | quedarse con menos estaciones o filas; enmascarar celdas | cambiar el soporte |
| `ops.select` | recortar el periodo y aplicar la `Selection` | elegir qué periodo pide cada gráfico |
| `Comparison` | unidades comunes, elegir el soporte, `sample_at` o `regrid`, `mask_like` | agregar en el tiempo |
| `sample_at`, `regrid`, `mask_like`, `aggregate_time`, `reduce`, `bin_rows` | una transformación forma → forma, anotada en la historia | leer la config |
| `ResampleEngine` (`utils/resample_engine.py`) | vecinos (kd-tree memoizado por par de geometrías), pesos, extraer y promediar valores entre lugares | manejar tiempo o formas |
| `needs_of`, `static_slots`, `active_axes` | traducir un gráfico a capas y combinaciones | crear pasos |
| `Graph` | llaves, deduplicar, orden, ancestros (`upstream`) | ejecutar |
| `build` | de la config al `Plan`: unión de lecturas, cadenas, reducciones | leer datos (salvo planillas) |
| `execute` | podar con la caché, correr en orden, guardar, soltar lo intermedio | saber de figuras |
| `assemble` | abrir estaciones, armar capas, saltar figuras vacías | dibujar |
| `Cache` | nombrar, validar, explicar qué cambió, guardar, cargar | decidir qué pasos se necesitan |
| `render`, `Primitive`, `Decorator` | dibujar capas, título, nombre de archivo | leer, convertir, remuestrear |
| `AppKernel.run` | log, workers, encadenar los pasos, reportar tiempos | procesar |

---

## 5. Paso a paso

### 5.1 `build`: de la config al grafo

Trabaja en dos pasadas: primero junta lo que piden todos los gráficos, después
agrega los pasos.

```text
 cada gráfico ─static_slots─▶ slots ─needs_of─▶ capas
                                │
          _groups: agrupa por (gráfico, when, where)
                                │
          _reads: por fuente, la unión de vars, when y sites
                                ▼
                  un ingest por fuente
                                │
          _pipeline, por (gráfico, when, where) y fuente usada:
                                ▼
  ingest ─▶ select ─▶ [units] ─┬─▶ compare ─▶ pick ─▶ [aggregate] ─▶ hoja
                               │
                               └─(sin compare, o support: own)─▶ [aggregate] ─▶ hoja
                                │
          _reductions, por cada capa que lee de una grilla:
                                ▼
                    hoja ─▶ reduce ─▶ arreglo listo para dibujar
```

Lo que lleva cada paso:

- **`_reads`** junta lo que piden todos los usos de una fuente, para leerla
  una sola vez:
  - las variables, en unión;
  - los periodos, en una lista, o `None` si algún uso no pone `when`;
  - las estaciones que nombran los `where` con `sites`, o `None` si algún uso
    las quiere todas o filtra por polígono.
- **`ingest`** guarda la fuente, la lectura (`vars`, `when`, `sites`) y la
  definición completa de la fuente (`SourceConfig.model_dump`). Así, cambiar
  el `path` o la variable nativa cambia la llave.
- **`select`** guarda el periodo, el `where`, las variables de este uso y el
  `clip`. Con `clip_to`, el `ingest` de la otra fuente entra como segunda
  entrada.
- **`units`** solo existe si alguna variable tiene unidad de despliegue: la
  del gráfico o, si no, la del catálogo (`_unit`).
- **`compare`**:
  - sus entradas son las fuentes preparadas, más la de `onto` si no se
    dibuja;
  - sus parámetros son `compare`, `match` (con todos sus valores por
    defecto), `units`, `aggregates` y `names`;
  - su `kind` es `obs` si hay filas, si no `points`, y si no `grid`;
  - con `support: own` no hay `compare`: cada fuente sigue sola.
- **`pick`** saca una fuente del dict que devuelve `compare`. Es una vista y
  no se guarda.
- **`aggregate`** solo existe si el gráfico tiene `timestep`, con el método de
  cada variable sacado del catálogo.
- **`reduce`** se crea por cada rol de una capa cuya hoja es una grilla:
  - aplica el `reduce` de la capa;
  - colapsa las dimensiones fuera de los ejes;
  - convierte a la unidad de la capa;
  - su resultado es un `DataArray` chico, de kind `layer`.

  Las capas de estaciones no tienen paso `reduce`: se reducen al ensamblar,
  porque antes hay que elegir la estación.

### 5.2 `execute`: correr el grafo

```text
 _targets(plan)          lo que las figuras leen: los reduce y las hojas
      │                  que no son grilla
      ▼
 _needed(plan, targets, cache)
      │   recorre hacia atrás desde cada target; un paso válido en la caché
      │   queda para cargar, y lo que tiene antes ya no se necesita
      ▼
 needed, cached ─▶ cache.report()  (por qué no vale lo que no vale)
      │
 por cada nodo, en el orden del grafo, si está en needed:
      ├── está en cached ─▶ cache.load(key)
      └── si no ─────────▶ _run(op) ─▶ _load_small ─▶ cache.save(key),
                                                      si se guarda
          cuando nadie más necesita una entrada, se suelta (contadores)
      ▼
 {llave: resultado}, solo de los targets
```

- **`_run`** despacha según `op`:
  - `ingest` → `Source.ingest`;
  - `select` → `ops.select`, con una `Selection`;
  - `units` → `to_unit`;
  - `compare` → `Comparison(...).apply`;
  - `pick` → `resultado[fuente]`;
  - `aggregate` → `aggregate_time`;
  - `reduce` → `_reduced`.
- **`_load_small`** carga en memoria (`.load()`) un resultado de estaciones,
  filas o capa apenas existe. Así los pasos siguientes no vuelven a leer las
  fuentes por la cadena perezosa de dask. Las grillas siguen perezosas: se
  leen de verdad recién cuando `sample_at` o `reduce` toman sus valores.
- **`only_cache=True`** (el verbo `graph`): si queda algún `ingest` en
  `needed`, lanza `CacheMiss` con los nombres de lo que falta.
- **`force=True`**: `_needed` se llama sin caché, así que todo corre y todo
  se reescribe.

### 5.3 `assemble`: de los resultados a las figuras

```text
 por cada FigureRecipe:
   per_site ─ sí ─▶ _sites: cada (red, estación) de las hojas de estaciones;
      │              una FigureData por estación
      no ─▶ una FigureData
   por cada LayerNeed:
      rol con reduce ─────▶ results[reduce]                (ya está listo)
      rol de estaciones ──▶ results[hoja].ds[var].sel(site=…) ─▶ _reduced
      varias fuentes ─────▶ xr.align(join="inner")         (scatter)
   todas las capas vacías ─▶ la figura se salta, con un INFO que la nombra
```

- Si una fuente no tiene la estación, esa capa no entra (`_layer` devuelve
  `None`).
- `_reduced(da, need)` hace tres cosas en orden:
  1. aplica el `reduce` de la capa;
  2. colapsa el resto de las dimensiones fuera de `x` e `y`, si
     `reduce_rest`;
  3. convierte a la unidad de la capa.

### 5.4 `render`: dibujar

```text
 render(FigureData, cfg)
   ├── spatial-map, spatial-overlay ─▶ _draw_map      cartopy, escala común
   ├── scatter                      ─▶ _draw_scatter  con su línea 1:1
   ├── timecycle                    ─▶ _draw_cycle    por hora, día o mes
   └── timeseries, custom           ─▶ _draw_layers
          por capa:       Primitive(kind).render(ax, data, x=…, y=…, label=…)
          por decoración: Decorator.draw(ax, data)
   título y nombre de archivo, con la misma regla (los ejes que no nombra
   se agregan con " — ")
   la marca NOT_COSAMPLED, si match.support es own
   ─▶ <output>/<gráfico>/<archivo>.<format>
```

`style:` es lo único que pasa directo a matplotlib (`figsize`, `dpi`,
`linewidth`, …).

---

## 6. Un ejemplo de punta a punta

La config de `pruebas/v2/6-planner/wrf-dmc-2meses.v2.yaml` (borrada; `pruebas/wrf-dmc/wrf-dmc.v2.yaml`
es la misma familia):

- dos gráficos, `mensual` y `anual`, de tipo `timeseries`;
- `compare: [DMC, WRF]`, `where: prueba` (3 estaciones),
  `per: [site, var]`;
- cinco variables, de enero a febrero de 2018.

**El grafo** que arma `build` tiene 13 nodos. Los números son el comienzo de
cada llave, y `[c]` marca lo que se guarda en la caché:

```text
 read DMC ──▶ select DMC ──▶ units DMC ──┐
  5df002       4bc067 [c]     3f2962 [c] │
                                         ├──▶ compare DMC, WRF
 read WRF ──▶ select WRF ──▶ units WRF ──┘       0ccc0b [c]
  5cb3c8       2ca684         89dd89                  │
                                         ┌────────────┴────────────┐
                                         ▼                         ▼
                                     pick DMC                  pick WRF
                                      b844c6                    6f7ed2
                                     │      │                  │      │
                                     ▼      ▼                  ▼      ▼
                                    mes    año                mes    año
                                  7f4a93  4b28be            acbb55  1f613d
                                    [c]     [c]               [c]     [c]
```

- Hay **una sola comparación** para los dos gráficos y las cinco variables.
  v1 remuestreaba en cada una de las 30 figuras.
- Hay **10 `FigureRecipe`** (2 gráficos × 5 variables). Las 5 de `mensual`
  leen las mismas hojas, `7f4a93` y `acbb55`, porque cada agregación lleva
  las cinco variables.
- Al ensamblar, cada receta se abre en 3 estaciones: **30 figuras**.
- **No se guardan**:
  - los `read`, porque son la fuente;
  - `select WRF` y `units WRF`, porque son grillas con tiempo;
  - los `pick`, porque son vistas.

**Cómo cambia el dato de Temperatura** a lo largo del camino:

| paso | DMC | WRF |
|---|---|---|
| `ingest` | `Points (time, site: 3)` cada 10 min, en degC | `Grid (time, y, x)` horaria, perezosa, en K |
| `select` | el periodo; las 3 estaciones ya vienen de la lectura | el periodo; un `where` de estaciones no toca una grilla |
| `units` | degC, sin cambio | degC, todavía perezosa |
| `compare` | es el soporte: no cambia | `sample_at` → `Points (time, site: 3)`, en NaN donde DMC no tiene dato |
| `aggregate` (mes) | `Points (time: 2, site: 3)` y `Temperatura_count` | igual |
| `assemble` | `DataArray (time: 2)` de una estación | igual |

**La segunda corrida.** Los targets son las cuatro agregaciones. Las cuatro
valen, así que `_needed` se detiene en ellas: se cargan cuatro archivos y no
se abre ninguna fuente.

**Con otro `match.radius`.** Cambian las llaves de `compare` y de lo que
sigue, porque la llave de un paso incluye las de sus entradas. Las
agregaciones no valen, y tampoco `compare`. `units DMC` sigue valiendo y
detiene el recorrido por ese lado; por el otro, `units WRF` no se guarda, así
que el recorrido llega hasta `read WRF`. Solo se relee WRF, y el log dice
`match.radius: 10 km → 20 km`.

---

## 7. La caché dentro de `execute`

```text
 para cada paso que se necesita:
   ¿se guarda? (no es ingest ni pick, y su resultado no es una grilla)
     no ─▶ se sigue hacia atrás
     sí ─▶ ¿existe <root>/<nombre>.nc?
             no ─▶ ¿hay uno con el mismo nombre y otra llave?
                     sí ─▶ se anota qué parámetro cambió
                   se sigue hacia atrás
             sí ─▶ ¿mismo formato, misma llave, mismos archivos de fuente?
                     sí ─▶ se carga, y no se sigue hacia atrás
                     no ─▶ se anota el motivo; se sigue hacia atrás
```

- **Nombre**: `<op>_<fuentes>_<where>_<when>[…]_<llave4>.nc`. Por ejemplo,
  `cmp_DMC+WRF_prueba_201801-201802_0ccc.nc`.
  - `SHORT_OPS` abrevia el paso (`sel`, `uni`, `cmp`, `agg`, `red`).
  - `compact_when` abrevia el periodo (`2015-2019`, `201801-201808`,
    `20210608`).
  - Los cuatro caracteres de la llave separan lo que el nombre no dice
    (radio, método, variables).
- **Manifiesto**: va como atributo JSON (`climategraph_manifest`) en cada
  archivo y guarda:
  - el formato y la versión de ClimateGraph;
  - la llave;
  - la cadena (`op` y `params` de cada paso anterior);
  - por fuente, los archivos que podría abrir, con tamaño y `mtime`. Salen de
    `Source.candidates`: un glob y un `stat`, sin abrir ningún archivo.
- **Explicar**: `Cache.report()` escribe cada motivo una sola vez, con los
  pasos que afecta. Por ejemplo: `match.radius: null → 20 km` o
  `DMC: 1 file(s) changed (e.g. 330020.csv)`.
- **Escribir**:
  - se escribe en un archivo temporal y después se renombra con
    `os.replace`, así nunca queda un archivo a medias;
  - las variables van comprimidas con zlib, nivel 1;
  - el resultado de `compare` va como un grupo NetCDF por fuente;
  - los atributos que NetCDF no admite van como JSON con el prefijo
    `climategraph_json_`.

---

## 8. Dónde se enchufa algo nuevo

**Un formato nuevo.** Es una subclase de `Reader` en
`reader/reader/<topología>/` y necesita:

- `topology`: `regulargrid`, `pointsurface` u `obs`;
- `Options`: lo que acepta `read:`;
- los hooks que necesite: `_open_one`, `_to_xarray`, `_preprocess` y
  `_postprocess`;
- `file_time_spans`, si los archivos dicen su periodo por nombre o cabecera.

La subclase se registra sola: `config/` la valida por nombre y `Source` la usa
sin cambios. Tiene que devolver las coordenadas que pide su forma:
`latitude` y `longitude` siempre, `site` en estaciones y `time` por fila en un
`Obs`.

**Un operador nuevo.** Hay que tocar cuatro lugares:

1. una función en `ops/` de forma a forma, que anota la historia (`_record`);
2. un `graph.add("<op>", params, inputs, kind=…)` en `build._pipeline`;
3. una rama en `runner._run`;
4. una abreviatura en `cache.SHORT_OPS`.

Los `params` tienen que determinar el resultado por completo, porque son la
llave: si algo que cambia el resultado no está en `params`, la caché
devolverá un resultado viejo.

**Una primitiva nueva.** Es una subclase de `Primitive` en
`plot/primitives.py`, con:

- su `config`, una subclase de `SubplotConfig`;
- `required_vars`, si pide varios roles;
- `reduces_to_axes`;
- `render(ax, data, *, x, y, label)`, que devuelve el artista.

Queda disponible en `custom` y en `migrate`.

**Un tipo de gráfico con nombre.** Necesita su modelo en `config/plots.py` y
sus capas en `needs_of`. Su propio `_draw_*` en `render` hace falta solo si
`_draw_layers` no basta.

**TROPOMI y comparar filas con filas.** `Comparison.support_of` lanza hoy
`NotImplementedError` con dos `Obs`. El operador `column` iría como un paso
antes de `compare`.

---

## 9. Reglas que el código da por hechas

1. Una `Grid` nunca se despliega en filas: `Grid.to_obs` lanza un error.
2. La llave de un paso se calcula antes de correrlo, solo desde la config.
3. Los operadores no modifican su entrada: devuelven una forma nueva y anotan
   la historia.
4. Los modelos de config guardan lo que el usuario escribió.
5. Lo que llega a `render` ya está reducido y en su unidad: el render no
   procesa.
6. Solo `Source.ingest` lee datos, y solo `execute` llama a `ingest`.
7. Lo chico se carga en memoria apenas existe; las grillas siguen perezosas.

---

## 10. De v1 a v2

| v1 | v2 |
|---|---|
| `Data`, con lectura escondida en `Data.obj` | `Source.ingest`, explícito, devuelve una `Form` |
| `RegularGrid`, `PointSurface` | `Grid`, `Points`, `Obs` |
| `Domain`: selecciona, remuestrea y abre figuras | `Selection`, `Comparison` y `products/slots.py` |
| los loops de cada `_plot_one` | `build`, `execute` y `assemble`, una vez |
| procesar dentro de `plot/plots.py` | `render`, que solo dibuja |
| sin caché | `Cache`, un archivo por paso |
| `utils/control_model.py`, `utils/parser.py` | `config/` |

La Etapa 8 borra la columna de la izquierda.
