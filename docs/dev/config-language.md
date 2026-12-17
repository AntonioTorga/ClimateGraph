# Lenguaje de configuración: inventario y propuesta

Noviembre 2026. Qué tiene que poder
decir una config de ClimateGraph, qué dice hoy y dónde, y si hay una forma más
escueta de **definir** lo necesario para obtener un resultado.

Fuentes: lectura completa de `control_model.py`, readers, dominios, los seis
tipos de gráfico, primitivas y decoraciones, `appkernel.py` y `cli.py`; y las 14
configs de `pruebas/` (borradas en diciembre de 2026), las de `test_data/configs/` (hoy en
`tests/v1/configs/`) y las de `docs/examples/` (hoy en v2; las v1 quedan en `tests/v1/examples/`).

---

## 1. Lo que una config tiene que contestar

Toda corrida contesta cinco preguntas. Hoy las respuestas están repartidas y
repetidas; la propuesta (§4) es que cada una tenga **un** lugar.

1. **¿Dónde y cómo corre?** Salida, verbosidad, workers, formato de figura.
2. **¿Qué datos hay?** Cómo leer cada fuente: archivos, variables nativas,
   unidades nativas, corrección horaria, nivel vertical.
3. **¿Qué significa cada variable?** Unidad de despliegue, cómo se agrega en el
   tiempo (promedio, suma, máximo).
4. **¿Sobre qué?** Sitios, regiones, extensión de una grilla, periodo, temporada.
5. **¿Qué quiero ver?** Qué figura, qué variables, qué fuentes se comparan, una
   figura por qué (estación, variable, periodo).

---

## 2. Inventario

⚠ = no declarado (se lee por clave string, un typo pasa en silencio).

### 2.1 Ejecución

| parámetro | default | nota |
|---|---|---|
| `analysis.output_path` | requerido | relativo al CWD, no a la config |
| `analysis.debug`, `analysis.verbose` | `false` | dos bools para un solo nivel de log; la CLI hace OR, así que no puede apagar lo que la config enciende |
| `analysis.workers` | `None` | `LocalCluster`, 1 hilo por worker; envuelve solo el loop de figuras |
| CLI `run FILE [--debug] [-v]`, `version` | | no hay `--set`, no hay subcomandos `process`/`graph` |
| ⚠ `format`, `dpi`, `figsize`, `transparent`, … | `jpg`, 400, (6, 6) | por figura; el default `jpg` está escrito en 7 lugares |

No se lee ninguna variable de entorno, no hay archivo de log, no hay directorio
de caché (se borró en la Etapa 1).

### 2.2 Lectura (bloque `data`)

| parámetro | nota |
|---|---|
| `topology` | redundante: el reader ya la implica. Los alias `grid`, `point`, … pasan un validador y fallan el siguiente |
| `reader` | grilla: `defaultgrid`, `wrf`, `chimere`. Puntos: `defaultpointsurface`, `dmc`, `sinca`, `single-file`, `station-per-file`, `variable-per-file` |
| `path` | glob o lista; se expande al validar. El periodo **no** poda archivos: se lee todo lo que calza |
| `crs` | un solo valor posible (`platecarree`) |
| `load_mode` | `safe`/`unsafe`; default escrito en 3 lugares |
| `save_to` | NetCDF; validado dos veces |
| `metadata`, `station_key`, `station_name` | sidecar de estaciones; no se valida que `metadata` exista |
| ⚠ `time_offset` | horas, todos los readers |
| ⚠ `dim_reduce` | todo el Dataset por igual; `"*"` se ignora en silencio |
| ⚠ `rename` | segunda forma de renombrar (gana `vars`); en los CSV un typo se descarta en silencio |
| ⚠ `chunks`, `engine` | claves con nombres **nativos** de dimensión (el resto usa canónicos); los CSV y la ruta dask los ignoran |
| ⚠ `time_col`, `var_files` | solo readers CSV |
| sin perilla | `latlon_aliases`, `time_format`, `drop_cols` fijos en la clase |
| fantasma | `vertical_level`: aparece en un comentario del parser, nada lo lee |

### 2.3 Variables

| dónde | qué |
|---|---|
| `data.<fuente>.vars.<v>.name` | nombre nativo |
| `data.<fuente>.vars.<v>.unit` | unidad nativa |
| `data.<fuente>.vars.<v>.operation` | aritmética `+ - * / ** %` sobre variables base; sin funciones (`exp` se escribe `2.718…**x`); el prefijo implícito `x` impide un menos unario |
| `plots.<p>.vars: {v: unidad}` | unidad de despliegue, **por figura** |
| `subplots[].unit` | ídem, por capa |

Cada variable se nombra una vez por fuente y otra vez por figura.

### 2.4 Selección

- **Dominios**: `attr` (`field_name`, `field_value`, `one_for_each`), `polygon`
  (`vertex`), `all`, `points` (`path` | `points`, `name_col`/`lat_col`/`lon_col`,
  `one_for_each`, y `select_name`, interno pero seteable), `shapefile` (`path`,
  `field_value`).
- **En la base de todo dominio**: `resample_to`, `radius_of_influence` (50 km),
  `engine`, `engine_kwargs`. Eso es comparación, no selección (§2.6).
- **Tiempo**: `time` en cada figura (string o lista, la lista abre figuras), y
  `time` otra vez en subplots y decoraciones. En la práctica el periodo también
  está escrito en los globs de `path`.
- ⚠ Una clave desconocida en un dominio se descarta en silencio
  (`BaseDomainConfig` no tiene `model_config`).

### 2.5 Agregación y reducción

| parámetro | dónde | nota |
|---|---|---|
| `timestep` | TS, Scatter, TimeCycle, Custom | **siempre promedio**: `time_resampling` tiene el parámetro pero ningún gráfico lo pasa |
| `dim_reduce` | datos, figura, subplot, decoración | 4 lugares, mismo vocabulario: `mean`/`min`/`max`, `{method: isel\|sel, value}`, `"*"` para el resto |
| métodos | `ReductionMethodEnum` | solo `mean`, `min`, `max`. **No hay `sum`**: la precipitación mensual no se puede calcular |
| `time_buckets` (TimeCycle), `angular.cycle` (Custom) | | mismo concepto, dos nombres |
| `dimension` | Scatter | dimensión que se conserva y se parea |

### 2.6 Comparación

- Vive dentro del dominio: `resample_to` + `radius_of_influence` + `engine`
  (`pyresample`) + `engine_kwargs` (`method: nearest|gaussian`, `sigmas`,
  `neighbours`).
- Scatter parea con `xr.align(join="inner")` sobre `dimension`.
- Las fuentes se nombran con tres palabras distintas: `data`,
  `base`/`superposed`, `dataset`.

### 2.7 Figura

- **Seis tipos**: `timeseries`, `scatter`, `spatial-overlay`, `spatial-map`,
  `timecycle`, `custom`.
- **Comunes** (en `BasePlotConfig`): `filename`, `domains`, `vars`,
  `dim_reduce`, `grid`, `xticks`, `yticks`.
- **Copiados por tipo**: `time` (los seis), `timestep` (cuatro), y ocho perillas
  de mapa (`levels`, `crs`, `coastlines`, `borders`, `cmap`, `bbox`, `padding`,
  `drop_nans`) idénticas en `spatial-overlay` y `spatial-map`.
- **Custom**: `projection`, `angular`, `subplots` con 10 primitivas (`series`,
  `band`, `contourf`, `contour`, `raster`, `gradient`, `arrows`, `rose`,
  `points`), `decorations` (`hline`, `vline`).
- ⚠ `title`, `xlabel`, `ylabel`, `format`, y todo `FIGURE_KWARGS` /
  `SAVEFIG_KWARGS` van por `plot_kwargs` sin declarar. `xlabel` lo ignoran tres
  tipos; ningún tipo deja poner la etiqueta de la colorbar.
- **Mismo nombre, otro significado**: `linewidth` (marco de la figura, línea de
  grilla, línea de datos), `levels` (contornos, clases de la rosa), `direction`
  (sentido polar, variable de viento), `markersize` (es el área `s=`).

### 2.8 Salida

- Ruta: `output_path/<figura>/<filename>.<format>`.
- Tokens: `{time}`, `{domain}`, `{domain_key}`, `{var}`. Un eje que abre figuras
  y que la plantilla no nombra se agrega al nombre de archivo.
- Título por defecto, por tipo: **no menciona el dominio**, así que las N figuras
  de un fan-out tienen el mismo título.

---

## 3. Diagnóstico

### 3.1 Un concepto, varios lugares

| concepto | dónde se escribe hoy |
|---|---|
| periodo | glob de `path` + `time` de cada figura + `time` de cada subplot |
| variable | una vez por fuente + una vez por figura |
| reducción | datos, figura, subplot, decoración |
| fuente referenciada | `data`, `base`/`superposed`, `dataset` |
| comparación | dentro del dominio (`resample_to`) |
| estaciones | en los `path` (`330020.csv`) y en `field_value` |
| estilo de salida | `format`/`dpi` en cada figura |
| `engine` | backend de xarray en `data`, backend de resample en dominios |

### 3.2 Lo que se acepta en silencio

Claves desconocidas en: el nivel raíz (`plot:` en vez de `plots:` da una corrida
sin figuras), dominios, `grid:`, `angular:`, el nivel figura (va a
`plot_kwargs` y nadie lo lee) y el bloque `data` (va al reader y nadie lo lee).
Solo en subplots y decoraciones un typo llega a matplotlib y revienta.

### 3.3 Lo que hoy no se puede decir

- Sumar en el tiempo (precipitación), o tomar el máximo mensual.
- Reducir distinto cada variable (O3 en superficie, NO2 en columna).
- Recortar a la extensión de una grilla.
- Una figura por estación sin escribir la lista de estaciones dos veces.
- Que el periodo elija qué archivos se leen.

### 3.4 Repetición en las configs reales

- **Esqueleto de figura copiado**: `type`, `domains`, `time`, `timestep`,
  `grid`, `figsize` en cada figura de las 13 configs vigentes. `mensual` y
  `anual` difieren solo en `timestep`, `title` y `figsize`.
- **Periodo dos veces y con dos sintaxis**: `*_20180[1-8]*_fdcyt.nc` y
  `time: "1/1/2018 - 31/8/2018"`. En `cg-decada` no coinciden: el glob toma
  enero–junio de cada año y `time` es continuo.
- **Rutas que difieren solo en el año**: 5 líneas en WRF, 10 en CHIMERE.
- **Estaciones dos veces**: en los `path` de DMC y en `field_value`; el bloque
  DMC + el dominio `estacion` es idéntico en 13 de 14 configs.
- **Variable tres veces**: DMC `Temperatura: {name: temperatura, unit: degC}`,
  WRF `Temperatura: {name: T2, unit: kelvin}`, figura `Temperatura: degC`.
- **Fuentes que difieren solo en la ruta**: `CHIMERE-24hrs/48hrs/72hrs/96hrs`.
- **Dominios a mano que difieren solo en el valor**: 11 en `Cm-Chile`.
- **Archivos clonados** para cambiar `output_path`, rutas o periodo:
  `yaml-new` tiene 5 clones; `cg-valid-2018` es `cg-chimere-optimo` con 3 cambios.
- Para defenderse ya usan anclas YAML, `<<:` y claves ocultas `.defaults`, que
  funcionan solo porque el nivel raíz ignora lo desconocido.

### 3.5 Estado de las configs

- **13 de las 14 configs de `pruebas/` usan**
  `reduction_method` (27 veces), que la Etapa 1 rechazaba. Ya no se rechaza: se
  ignora, y como siempre era `mean` el resultado no cambia.
- `yaml-fixed.yaml` no tiene `topology` en DMC. `Cm-Chile.yaml` está en un esquema
  viejo (sin bloque `data`).

---

## 4. Propuesta

### 4.1 Principios

1. **Cada dato, una vez.** Estaciones, unidad de despliegue y defaults tienen un
   solo lugar.
2. **Arriba lo compartido, abajo lo pedido.** El nivel raíz dice qué hay y qué
   significa (`sources`, `variables`, `where`). Cada consumidor (`plots` hoy,
   `statistics` después) dice qué pide, con sus propios `defaults`.
3. **Las fuentes describen, los gráficos piden, el planner lee la unión.** No
   hay `period` en la raíz: mezclaba qué archivos existen (propiedad de la
   fuente) con qué tiempo quiero ver (una selección). El periodo va en el
   gráfico, como hoy, con el nombre `when:`. `path` sigue siendo glob o lista, y
   `{year}`/`{month}` son atajos opcionales que toman los años (meses) de los
   `when` pedidos, o actúan como `*` si no hay. Sin plantilla, el motor lee el
   tiempo de la cabecera de cada archivo. Lo mismo con las estaciones: la fuente
   dice cuáles existen (`sites`), el gráfico pide cuáles (`where`).
4. **Seleccionar no es comparar.** Un dominio solo selecciona. Cómo se cruzan
   dos fuentes va en `compare` y `match`, y el soporte se infiere: se muestrea lo
   denso en lo esparcido.
5. **Todo lo desconocido es error.** Lo que va directo a matplotlib va bajo
   `style:`; cada reader declara sus opciones bajo `read:`.
6. **El fan-out se declara.** `per: [site, var]` dice qué abre figuras; el número
   de figuras se lee en la config.
7. **Un título nunca se repite.** La regla que hoy agrega al nombre de archivo
   los ejes no nombrados se aplica también al título.

### 4.2 Forma

```yaml
extends: base.yaml          # opcional: hereda y pisa (reemplaza los clones)

environment:                # dónde y cómo corre
  output: ./figuras         # relativo al archivo de config
  log: info                 # quiet | info | verbose | debug
  workers: 8
  cache: ./guardado         # opcional: por defecto <output>/cache; false la apaga
  figure: {format: png, dpi: 200}

variables:                  # qué significa cada variable
  Temperatura: degC
  Precip: {unit: mm, aggregate: sum}

sources:                    # qué datos hay
  <nombre>:
    reader: ...             # la forma (Grid, Points, Obs) sale del reader
    path: ...{year}...      # glob o lista; {year}, {month} y {site} opcionales
    vars: {canónica: "nativa [unidad]"}       # o {name, unit, operation, reduce}
    reduce: {z: {isel: 0}}                     # toda la fuente; por variable dentro de vars
    sites: {table, key, id}                    # fuentes de estaciones
    read: {time_offset: -3}                    # opciones que declara el reader

where:                      # sobre qué lugar (solo selección); claves juntas = intersección
  tres: {sites: [330020, Pudahuel, Cerrillos]}   # por key o por id
  RM: {sites: {region: 13}}
  RM_en_grilla: {sites: {region: 13}, clip_to: CHIMERE}

plots:                      # qué quiero ver
  defaults: {...}           # se mezcla en cada figura; se valida como figura parcial
  <nombre>:
    type: timeseries        # o custom con layers: [...]
    compare: [DMC, WRF]
    per: [site, var]
    where: RM
    when: 2015-01-01 .. 2019-12-31          # una lista abre una figura por periodo
    timestep: month
    match: {radius: 10 km}
    style: {figsize: [12, 4]}
```

Detalles que hacen la diferencia:

- **Unidad compacta**: `temperatura [degC]`, y `= (U10**2 + V10**2)**0.5 [m/s]`
  para una variable compuesta. La forma dict sigue valiendo.
- **`vars` omitido en una figura** = las variables del catálogo que tienen todas
  las fuentes comparadas. Las auxiliares (`Q2`, `U10`) no están en el catálogo y
  no se grafican.
- **`aggregate` es propiedad de la variable**: la precipitación se suma en
  cualquier figura que la agregue, sin repetirlo.
- **`per: site` sin `where`** abre una figura por cada estación de la tabla, sin
  listarlas.
- **Puntos arbitrarios** son una fuente sin valores: `sources: {puntos: {points:
  puntos.csv}}`, y `compare: [puntos, WRF]` muestrea el modelo ahí.
- **Una estación móvil** es una fuente `Obs` (`time, lat, lon, valor` por fila), y
  `compare: [movil, WRF]` muestrea la grilla en cada fila.
- **`sites.id`** elige la columna que nombra al sitio, así que ese nombre sale en
  título y archivo.
- **Defaults por consumidor**: `plots.defaults` se valida contra el esquema de
  gráfico, cosa que un `defaults` en la raíz no podría (no sabe a quién alimenta).
  Un futuro `statistics` trae los suyos.

### 4.3 Antes y después: `pruebas/yaml-new.yaml` (borrada; su v2 vive en `pruebas/wrf-dmc/`)

77 líneas útiles hoy, 54 propuestas. En un archivo solo la ganancia es moderada,
porque el mapeo de variables es irreducible. La grande está en otro lado: cada
dato está en un lugar, y los 5 clones de esta familia pasan a ser `extends` +
3 o 4 líneas cada uno: 6 archivos, ~460 líneas → ~75.

```yaml
environment:
  output: /home/cr2/nhuneeus/PROYECTOS/FONDECYT_1231717/SIMULACIONES/ANALYSIS/FIGURAS/WRF_vs_DMC_d02
  log: debug
  workers: 8

variables:
  Temperatura: degC
  HumRel: percent
  VelViento: m/s
  Presion: hPa
  Radiacion: W/m**2

sources:
  DMC:
    reader: station-per-file
    path: /home/cr2/nhuneeus/DATA/OBSDATA/DMC/DATOS_ESTACIONES/{site}.csv
    sites:
      table: /home/cr2/nhuneeus/DATA/OBSDATA/DMC/DATOS_ESTACIONES/stations.csv
      key: station
      id: nombre
    vars:
      Temperatura: temperatura [degC]
      HumRel: humedadRelativa [percent]
      VelViento: fuerzaDelVientoPromedio10Minutos [knot]
      Presion: presionEstacion [hPa]
      Radiacion: radiacionGlobalInst [W/m**2]

  WRF:
    reader: wrf
    path: /home/cr2/nhuneeus/MODELS/WRF/WRF4.3.3/SIMULDIR/FDCYT_HISTORIC_27KM9KM3KM_{year}/wrfout_d02_{year}-*
    vars:
      Temperatura: T2 [K]
      Presion: PSFC [Pa]
      Radiacion: SWDOWN [W/m**2]
      Q2: Q2
      U10: U10
      V10: V10
      VelViento: = (U10**2 + V10**2)**0.5 [m/s]
      HumRel: = 100 * (Q2*Presion/(0.622+Q2)) / (611.2 * 2.718281828459045**(17.67*(Temperatura-273.15)/(Temperatura-29.65))) [percent]

where:
  prueba: {sites: [330020, 330030, 330019]}

plots:
  defaults:
    type: timeseries
    compare: [DMC, WRF]
    where: prueba
    per: [site, var]
    when: 2015-01-01 .. 2019-12-31
    match: {radius: 10 km}
    grid: true
    style: {figsize: [12, 4]}
  mensual:
    timestep: month
    title: DMC vs WRF — promedios mensuales
  anual:
    timestep: year
    title: DMC vs WRF — promedios anuales
    style: {figsize: [10, 4]}
```

Lo que desaparece: el bloque `domains` entero (`resample_to`, `one_for_each`,
la lista de estaciones repetida), las 5 rutas por año, el ancla `&vars`, la
unidad de despliegue repetida, `topology`, y la línea `reduction_method`.

Un clon para validar 2018 queda así:

```yaml
extends: yaml-new.yaml
environment: {output: /home/atorga/figuras/wrf-dmc-2018}
plots:
  defaults: {when: 2018-01-01 .. 2018-08-31}
```

### 4.4 Las abstracciones nuevas y dónde viven en el código

Regla: **el nombre cambia donde cambia el concepto**. Lo demás queda donde está
(`reader/`, `plot/`, `appkernel.py`, `cli.py`). Se mantienen `plots:` y `type:`
de hoy, para que el bloque y la clase se sigan llamando igual.

**`where` → `selection/Selection`, que reemplaza a `domain/Domain`.**
Hoy un dominio hace tres cosas: selecciona (`attr`, `polygon`, `shapefile`),
reproyecta (`resample_to`) y abre figuras (`one_for_each`). Una `Selection` hace
solo la primera: recibe una forma y devuelve la misma forma con menos sitios,
filas o celdas válidas, sin cambiar nunca el soporte. Cada clave de una entrada
es una restricción (`sites`, `polygon`, `shapefile`, `clip_to`), y una entrada
con varias claves es su intersección. Desaparecen el tipo `all` (no poner
`where` es todo) y el tipo `points` (los puntos pasan a ser una fuente).

**`compare` → `ops/compare.py: Comparison`.**
Dice qué fuentes van juntas en un gráfico. Hoy eso está partido en dos lugares:
el gráfico lista `data: [DMC, WRF]` y el dominio dice, escondido,
`resample_to: DMC`. Una `Comparison` recibe las formas, elige el soporte común,
lleva las demás a él con `sample_at` o `regrid`, y aplica `mask_like` para el
co-muestreo. El planner la ve como nodos del DAG. Cómo elige el soporte:

- **Formas distintas**: manda la más esparcida (Grid → Points → Obs). El modelo
  se muestrea en las estaciones; la estación se promedia ±Δt alrededor de cada
  fila de un Obs.
- **Dos grillas**: manda la más gruesa, y la fina se lleva a ella. De fino a
  grueso se promedia; de grueso a fino se inventaría detalle. Con la misma
  resolución manda la primera de `compare`.
- **Grilla y varias redes**: el soporte es la unión de sus estaciones, cada una
  con su red; la grilla se muestrea en todas y cada red tiene valores solo en las
  suyas. Un `where` sobre estaciones filtra cada red con su propia planilla, y
  `per: site` abre una figura por (red, estación).
- **Solo redes**: la unión, sin parear.
- `match.onto: <fuente>` fuerza el soporte: parea las demás a esa fuente por
  distancia. Puede nombrar una fuente que no se dibuja: `compare: [CHIMERE]` con
  `onto: DMC` muestrea CHIMERE en las estaciones de DMC.

**`match` → los parámetros de esa `Comparison`.**
Radio (hoy `radius_of_influence`), método (`nearest` o `gaussian`, y promedio por
área para grilla fina → gruesa), tolerancia temporal Δt (para Obs), `onto`, y
`cosample: false` para desactivar el co-muestreo. El radio por defecto sale del
tamaño de celda de la grilla, así que casi nunca hay que escribirlo.
`support: own` es la comparación no co-muestreada: no hay soporte común, cada
fuente se promedia sobre sus propios lugares (lo que v1 hacía sin dominio), la
figura lo dice abajo a la izquierda, y no admite `onto`.

**`per` → `products/slots.py`.**
Una figura por cada valor de cada eje: `site`, `var`, `where`, `when`. Hoy el
fan-out está en cuatro lugares con cuatro reglas: la lista de `vars`, la lista de
`time`, la lista de `domains`, y el `one_for_each` del dominio, que es una
decisión del gráfico viviendo en el dominio. `slots(plot)` enumera una sola vez
el producto de los ejes, y de ahí salen los productos del planner y los tokens de
nombre y título. Reemplaza los cinco loops copiados de `plot()`,
`resolve_domains`, el `_expand_domains` del parser y el `expand` de `custom`.
Vive en `products/` porque un futuro `statistics` abre igual.

**`sources` → `data/source.py: Source`.**
La mitad descriptiva de `Data`: reader, rutas con `{year}`/`{site}`, variables y
sitios. `Source.ingest(vars, when, sites)` lee y devuelve una forma. Los readers
se quedan en `reader/` y declaran sus opciones.

**Formas → `data/`: `Grid`, `Points`, `Obs`.** La otra mitad de `Data`, sin
lectura lazy: lo que hoy son `RegularGrid` y `PointSurface`, más `Obs`.

**`variables` → `data/variables.py`.** El catálogo (unidad de despliegue,
`aggregate`), con `change_unit` y `apply_operation`.

**Sin bloque propio**: `config/` (el esquema v2; reemplaza `control_model.py` y
`parser.py`), `ops/` (los operadores) y `products/` (planner, DAG y caché).

### 4.5 Fuera de esta propuesta

- Unificar los cinco tipos con nombre en `layers`: la dirección ya decidida es
  que `custom` sea el único motor; los tipos con nombre quedan como presets hasta entonces.
- Selección temporal por temporada u hora del día: cabe en `when`, después del
  operador `select`.
- `--set clave=valor` en la CLI: `extends` cubre los clones y deja cada corrida
  definida por un archivo, que es lo que el manifiesto de caché necesita.

---

### 4.6 Detalles que fijó la implementación del esquema

- **`when`** acepta el formato de hoy (`1/1/2015 - 31/12/2019`, día primero,
  `-` o `to`; `2018` es todo 2018) e ISO con `..` (`2015-01-01 .. 2019-12-31`).
  Las fechas ISO se leen año primero: con `dayfirst`, `2015-01-12` sería el 1 de
  diciembre.
- **`per`** funciona como hoy (cada eje con más de un valor abre figuras) y
  agrega ejes, sobre todo `site`.
- **Fuentes de un gráfico**: `compare` donde se lleva a un soporte común
  (timeseries, scatter, timecycle, y custom si se pide); `source:` en
  `spatial-map`, `sources: [grilla, estaciones]` en `spatial-overlay`, y
  `source:` en cada capa y decoración de `custom`, que además usa `layers:` en
  vez de `subplots:` y `reduce:` en vez de `dim_reduce:`.
- **Mensajes**: cada error dice dónde está (`plots.mensual.timestep`) y, si la
  clave es un nombre de v1, cuál la reemplaza (`time` → `when`). Una clave de
  matplotlib escrita al nivel del gráfico apunta a `style:`.
- **Unidades**: se validan al cargar con el mismo registro que convierte, que
  ahora define `ppb` y `ppm` (las configs los usan y pint no los trae).
- **YAML**: la forma corta `T2 [K]` funciona en estilo bloque; dentro de un
  mapping en línea (`{T: "T2 [K]"}`) hay que entrecomillarla, porque ahí `[`
  abre una lista. Las claves de nivel raíz que empiezan con `.` se ignoran, para
  guardar anclas.
- **Qué archivos se abren** (Etapa 3, `data/source.py`): `{year}`/`{month}`
  toman los años (meses) de los `when`, corridos por `read.time_offset` a la
  hora de los archivos; `{site}` sin estaciones pedidas toma todas las de la
  planilla, no `*` (que también calzaría con la planilla si está junto a los
  datos). Con una lista o un glob, WRF y CHIMERE dicen el intervalo de cada
  archivo por su nombre (1953 archivos en ~20 ms); los demás readers de grilla
  lo leen de la cabecera, y los CSV se leen enteros.
- **`ClimateGraph check`** separa dos niveles: el esquema no lee nada (valida en
  una máquina sin los datos) y `check` además mira el disco: que haya archivos,
  que existan las columnas de las planillas, que cada estación pedida exista, y
  cuenta las figuras.
- **`ClimateGraph migrate`** escribe `match.radius` explícito donde v1 usaba su
  default de 50 km (en v2 el default sale del tamaño de celda), escribe
  `match: {support: own}` con aviso donde v1 comparaba sin dominio, reescribe las
  rutas relativas para que apunten a lo mismo desde el archivo nuevo, descarta
  con aviso lo que v1 ignoraba, sube a `plots.defaults` y a
  `environment.figure` lo que todos los gráficos comparten, y falla listando lo
  que v2 no puede decir (el shapefile de v1, un mapa sobre la geometría de otra
  fuente).
- **La caché** (`environment.cache`) guarda cada paso chico (lo de estaciones o
  filas, y las capas de grilla ya reducidas), nunca una grilla con tiempo. Por
  defecto va en `<output>/cache`; una ruta la cambia, relativa al archivo como
  `output`, y `cache: false` la apaga. Tres verbos la usan: `run` calcula lo que
  falta y dibuja, `process` solo calcula y guarda, `graph` solo dibuja desde la
  caché y nunca lee una fuente. `--force` recalcula todo.

---

## 5. Dónde calza en el plan

Reemplaza las etapas 1.5 a 4 del plan anterior. El esquema, `ClimateGraph
check` y `ClimateGraph migrate` existen desde la Etapa 2 (`ClimateGraph/config/`);
el motor que los ejecuta llega en las etapas 3 a 6, junto al viejo, que sigue
corriendo las configs v1 hasta el corte.

---

## Apéndice: bugs encontrados de paso

- **TimeCycle desplaza las etiquetas en uno** para buckets que empiezan en 1
  (mes, día, trimestre): dibuja en los valores del bucket y pone los ticks en
  `0..N-1`. `hour` no se ve afectado.
- **`shapefile` compara `field_value` con el número de región**:
  `regionmask.from_geopandas` sin `numbers` numera por índice, así que el
  `field_value: "Metropolitana"` de USAGE.md nunca calza.
- **`docs/examples/configs/band.yaml`** usa `{reduce: mean}` dentro de
  `dim_reduce`; la clave no existe y cae al promedio por casualidad.
- **`docs/examples/configs/spatial-overlay.yaml`** pone `markersize: 110`, que
  `spatial-overlay` no tiene; se ignora.
- **Los alias de topología** (`grid`, `point`, …) pasan `val_data_topology` y
  fallan `check_type_and_subtype_are_consistent`.
- USAGE.md no documenta `load_mode`, `time_offset`, `dim_reduce` de datos,
  `chunks`, `engine`, `rename`, `time_col`, `var_files` ni el dominio `points`.
