# ClimateGraph v2 por dentro

Documento interno, para entender cómo funciona la arquitectura nueva y por qué
está hecha así. La sintaxis de la config está en `config-language.md`, y el
recorrido por el código, clase por clase, en `flujo-v2.md`; aquí están las
ideas. Cada sección dice qué existe hoy y qué llega después.

---

## 1. Tres formas de dato

Todo dato, una vez leído, tiene una de tres formas (`data/forms.py`):

- **`Grid`**: un campo sobre celdas, `(time, [z], y, x)`, con latitud y
  longitud 2-D. WRF, CHIMERE.
- **`Points`**: lugares fijos, `(time, site)`. Cada estación tiene su latitud,
  su longitud y su red (`network`, la fuente de la que viene). DMC, SINCA, o
  puntos arbitrarios sin valores.
- **`Obs`**: filas, `(obs)`. Cada fila trae su propia hora y su propio lugar.
  Una estación móvil (un sensor en un auto que mide cada 3 minutos), un píxel de
  satélite (TROPOMI), un globo sonda.

La diferencia entre `Points` y `Obs` es dónde vive el lugar. En una estación
fija el lugar es fijo y el tiempo es un eje; en un `Obs` no hay eje de lugar,
cada medición dice dónde y cuándo se tomó. Por eso `Obs` es la forma más
general: unas estaciones se pueden desplegar en filas (`Points.to_obs()`), una
fila por estación y hora con dato.

**La regla que ordena todo: una `Grid` nunca se despliega en filas.** Una
década de CHIMERE son unas 10¹¹ celdas por hora. Cuando una grilla se cruza con
filas, la grilla se *indexa* en las filas, y el resultado tiene el tamaño de las
filas. `Grid.to_obs()` lanza un error que lo explica, y un test lo afirma.

Cada forma da lo que necesitan los operadores: su geometría (para pyresample,
desde las coordenadas, sin leer valores), su rango de tiempo y la unidad de cada
variable, guardada en el atributo `units` de la variable para que sobreviva a
NetCDF.

*Hoy: existe (Etapa 3).*

---

## 2. El camino de un dato

```
fuente ──ingest──▶ forma ──select──▶ ──comparación──▶ ──agregación──▶ gráfico
 (sources)          Grid/Points/Obs   (where/when)     (compare/match)  (timestep)   (plots)
```

Una idea se repite en todo el diseño: **las fuentes describen, los gráficos
piden, y el planner lee la unión de lo pedido.**

- La fuente dice qué archivos existen y cómo leerlos, pero no qué periodo.
- El gráfico dice qué periodo (`when`), qué lugares (`where`) y qué variables.
- El planner (Etapa 5) junta lo que piden todos los gráficos y lee cada fuente
  una sola vez, solo lo necesario.

Lo mismo con las estaciones: la fuente dice cuáles existen (su planilla), el
gráfico pide cuáles (`where`), y se leen solo esas.

---

## 3. Qué se lee: `Source`

`Source.ingest(vars, when, sites)` (`data/source.py`) es la única forma de leer,
y siempre es explícita. Ya no hay lectura escondida al tocar `Data.obj` desde
dentro del loop de gráficos.

**Qué archivos.** Una fuente nombra sus archivos con un glob, una lista, o una
plantilla:

- `{year}` y `{month}` toman los años (meses) de los `when` pedidos. Sin
  `when`, se ensanchan a `*`.
- `{site}` toma las estaciones pedidas. Sin estaciones pedidas toma todas las
  de la planilla, no `*`, porque `*` también calzaría con `stations.csv` cuando
  está en la misma carpeta que los datos.
- Con un glob o una lista, cada archivo dice qué intervalo cubre. WRF y CHIMERE
  lo dicen por su nombre (`wrfout_d02_2016-01-01_00:00:00`, `..._2018010100_24_...`),
  y 1953 archivos se indexan en unos 20 ms. Los demás readers de grilla leen la
  coordenada de tiempo de la cabecera (75 a 200 ms por archivo en el disco de
  red). Los CSV se leen enteros.
- `read.time_offset` corre el periodo a la hora de los archivos antes de
  elegirlos: las últimas horas del 31 de diciembre en hora local ya están en el
  archivo del 1 de enero en UTC.
- Un año pedido sin archivos da un aviso con la fuente y los años, y la corrida
  sigue.

**Qué variables.** Se leen las pedidas más las que usan sus operaciones
(`VelViento` necesita `U10` y `V10`); esas auxiliares se descartan al final. La
reducción de dimensiones (`reduce`) se aplica al leer: la de la fuente para
todas sus variables, y la de cada variable encima (O3 en superficie, NO2 sumado
en la columna). En la lectura por archivo de las grillas se aplica antes de
cargar, así un nivel descartado nunca se lee del disco.

**Qué estaciones.** La planilla (`sites: {table, key, id}`) dice cómo se llaman
las estaciones en los archivos (`key`, el código) y cómo deben llamarse en
títulos y archivos (`id`, el nombre). Al leer, cada estación queda nombrada por
su `id`, con su código como coordenada, y marcada con su red.

*Hoy: existe (Etapa 3); lo llama el planner (Etapa 5).*

---

## 4. Variables: el catálogo

Una variable tiene dos unidades, y la config las escribe en dos lugares
distintos:

- **La unidad nativa** es la de cada fuente, y va en la fuente:
  `Temperatura: T2 [K]` en WRF, `Temperatura: temperatura [degC]` en DMC. Dice
  en qué viene el dato, y queda guardada en la variable al leerla (atributo
  `units`).
- **La unidad de despliegue** es una sola, y va en el catálogo:

```yaml
variables:
  Temperatura: degC
  Precip: {unit: mm, aggregate: sum}
  Presion:                       # vacío: se queda en su unidad nativa
```

`Temperatura` es el **nombre canónico**: el mismo en todas las fuentes, aunque
cada archivo la llame distinto (`T2`, `temperatura`). Así WRF y DMC pueden
compararse por nombre.

El catálogo (`data/variables.py`, clase `Catalog`) se usa en cuatro lugares:

1. **Qué se puede dibujar.** Una variable que un gráfico pide tiene que estar en
   el catálogo; si no, la config no valida. Atrapa los typos, y separa las
   variables de interés de las auxiliares: `U10` y `V10` se leen para componer
   `VelViento`, pero no están en el catálogo y no se dibujan.
2. **Qué dibuja un gráfico sin `vars`.** Las variables del catálogo que declaran
   todas las fuentes que compara.
3. **A qué unidad se convierte.** `to_unit` convierte de la unidad nativa
   guardada a la del catálogo, con pint. Si se pide una unidad pero la nativa no
   se declaró, avisa y deja el dato como está. Un gráfico puede pedir otra unidad
   para sí mismo: `vars: {Temperatura: K}`.
4. **Cómo se agrega en el tiempo.** `aggregate` (`mean`, `sum`, `min`, `max`)
   dice cómo se junta la variable al pasar de horas a meses, y cómo se juntan las
   estaciones sobre el periodo de una fila (sección 8). Es una propiedad de la
   variable: la lluvia se suma en cualquier gráfico, sin repetirlo en cada uno.

**Cuándo se convierte: antes de comparar.** Hoy v1 convierte justo antes de
dibujar. En v2 la conversión pasa antes de que dos fuentes se crucen, porque
comparar (restar, enmascarar, parear) exige que estén en la misma unidad: WRF
en kelvin contra DMC en grados daría un sesgo de 273. `Comparison` lleva cada
fuente a la unidad del catálogo antes de muestrear. Si el catálogo no da unidad
y las fuentes comparadas declaran unidades nativas distintas, la config no
valida y pide declarar una en `variables:`.

Convertir antes de agregar es seguro para lo que se promedia: el promedio de
temperaturas en grados es el promedio en kelvin menos 273,15. No lo sería sumar
temperaturas, pero ninguna variable que se sume tiene un cero desplazado (mm,
kg, conteos).

*Hoy: existe. El catálogo, la validación y `to_unit` desde las etapas 2 y 3;
la conversión antes de comparar, en `Comparison` (Etapa 4).*

---

## 5. Seleccionar: `where` y `when`

Seleccionar es quedarse con menos, sin cambiar la forma ni el soporte. `where`
nombra lugares: estaciones por código o nombre, estaciones por un atributo de
su planilla (`region: 13`), un polígono, regiones de un shapefile, o la huella
de otra fuente (`clip_to: CHIMERE`). Varias claves en una entrada se
intersectan. `when` nombra periodos, en el formato de siempre o en ISO.

Un `where` sobre estaciones actúa sobre las estaciones del gráfico. Si el
gráfico tiene dos redes, filtra cada una con su propia planilla.

*Hoy: existe (Etapa 4): `selection/Selection` aplica una entrada de `where`
y `ops.select` el periodo y el lugar. La huella de `clip_to` sigue el borde de
la grilla celda a celda: una estación dentro de su caja lat/lon pero fuera de
la grilla queda fuera (un test lo afirma).*

---

## 6. Comparar: `compare`, `match` y el soporte

`compare: [DMC, WRF]` dice qué fuentes van juntas en un gráfico. Para
compararlas hay que ponerlas sobre un mismo soporte: los mismos lugares y las
mismas horas. La regla es **muestrear lo denso en lo esparcido**:

- **Grilla y estaciones**: el modelo se muestrea en las estaciones.
- **Grilla y varias redes**: en la unión de sus estaciones, cada una con su red.
  Nadie se parea con nadie, así que no se pierde ninguna estación.
- **Dos grillas**: la fina se promedia hacia la gruesa, porque al revés se
  inventaría detalle.
- **Cualquier cosa y un `Obs`**: se muestrea en las filas del `Obs`.

`match` dice cómo: el radio de búsqueda (por defecto, del tamaño de celda), el
método, la tolerancia de tiempo `dt`, y `onto` para forzar el soporte. `onto`
puede nombrar una fuente que no se dibuja: `compare: [CHIMERE]` con `onto: DMC`
muestrea CHIMERE en las estaciones de DMC (PM donde DMC no mide PM).

Hoy esto está escondido en el dominio (`resample_to`). En v2 la comparación es
una pieza aparte, `Comparison` en `ops/compare.py`, que elige el soporte y arma
los operadores.

**La comparación no co-muestreada.** `match: {support: own}` se salta el
soporte común: cada fuente se queda en sus propios lugares y se promedia entera.
Con WRF y DMC, la curva de DMC es el promedio de sus estaciones y la de WRF el
de toda la grilla. Es lo que v1 hacía cuando un gráfico comparaba sin dominio,
y compara cosas distintas: si las estaciones están al noroeste del centro de la
grilla, la diferencia entre las curvas incluye esa distancia y no solo el error
del modelo. Por eso es un override explícito, la figura lleva abajo a la
izquierda *"not co-sampled: each source over its own space"*, y no admite
`onto` (no hay soporte que nombrar). `migrate` lo escribe, con aviso, en los
gráficos v1 que comparaban sin `resample_to`.

*Hoy: existe (Etapa 4), en `ops/compare.py`; `support: own` desde la Etapa 6.
Con dos redes, una estación que las dos llaman igual pasa a `Pudahuel (SINCA)`
y `Pudahuel (DMC)`.*

---

## 7. `sample_at` paso a paso: el modelo en una estación móvil

El ejemplo usa una estación móvil sintética (la de `make_rows` en
`tests/test_ops/conftest.py`; antes en `pruebas/v2/5-obs/`, borrada): 40
mediciones de PM2.5 cada 3 minutos, de 08:00 a 09:57, cruzando la grilla en
diagonal. La grilla, el transecto y tres estaciones miden el mismo campo
analítico, así que cada valor se puede verificar contra el exacto.

La pregunta es qué valor tiene el modelo donde y cuando se tomó cada medición.
Son tres pasos:

1. **Lugar.** Se arma un kd-tree con los centros de las 441 celdas, una sola
   vez, y se consulta con la lat/lon de cada fila. Sale la celda más cercana a
   cada medición, dentro del radio.
2. **Hora.** Para cada fila, la hora del modelo más cercana: a las 08:57 le toca
   el modelo de las 09:00.
3. **Valor.** `modelo[hora de la fila, celda de la fila]`. Salen 40 valores,
   uno por medición, pareados con los 40 medidos.

El error contra el campo exacto quedó bajo media celda más media hora (0,59
contra una cota de 0,625 µg/m³), que es lo máximo que permite la resolución. El
resultado tiene el tamaño del transecto (40 valores), no el de la grilla
(21 168).

En la herramienta, ese gráfico se escribe `compare: [MOVIL, MODELO]`.
`Comparison` ve un `Obs` y una `Grid`, elige las filas como soporte e inserta
`sample_at`. El kd-tree se guarda por par de geometrías, así que diez gráficos
sobre el mismo transecto lo construyen una vez. Una fila sin hora del modelo
dentro de `dt` queda NaN. El resultado es un `Obs` con el valor medido y el del
modelo en cada fila, y el gráfico solo dibuja.

El mismo nombre cubre los otros cruces, con implementaciones distintas:

- **Modelo en estaciones fijas** (lo que hoy hace `resample_to`): el mismo
  kd-tree, sin el paso de la hora, porque la estación ya tiene eje de tiempo.
- **Estaciones en las filas de un `Obs`**: se juntan las estaciones cercanas a
  cada fila. La sección 8 explica cómo.
- **TROPOMI** (trabajo del alumno en práctica): los píxeles son las filas. Antes
  de comparar va el operador `column`, que integra el modelo en la vertical con
  el averaging kernel del producto.

*Hoy: existe (Etapa 4), en `ops/sample.py`; el ejemplo de `5-obs` lo usa, y
`tests/test_ops/test_sample.py` repite el mismo montaje como test. Una fila
justo a mitad de camino entre dos horas toma la anterior.*

---

## 8. Representatividad: qué periodo cubre cada valor

Para juntar estaciones en las filas de un `Obs` hay que separar el espacio del
tiempo, y la respuesta cambia según la variable.

**En el espacio, siempre se promedia, también la lluvia.** Dos pluviómetros
cerca de una fila son dos muestras del mismo campo en lugares distintos. Sumarlos
contaría la lluvia dos veces. El promedio, o la estación más cercana, representa
el lugar.

**En el tiempo depende de qué representa la fila:**

- **Si la fila es un instante** (una tasa en mm/h a la hora de paso de un
  satélite, o un sensor que reporta lo que mide en ese momento), se compara tasa
  con tasa: el promedio de la estación dentro de ±Δt. Sumar la lluvia de la
  estación en ±30 min daría "lluvia en una hora", un número que cambia si se
  elige otro Δt. Sería un defecto disfrazado de resultado.
- **Si la fila cubre un periodo** (un acumulado diario, un producto de 30
  minutos con inicio y fin), la estación se agrega exactamente sobre ese periodo
  con el método de la variable: suma para la precipitación, promedio para la
  temperatura. Ahí `aggregate` es justo lo correcto.

Para distinguir los dos casos, cada valor tiene que poder decir qué periodo
cubre. CF lo resuelve con `time_bnds` (los límites de cada valor) y
`cell_methods` (cómo se obtuvo: `time: sum`, `time: mean`).

**Lo que hace la Etapa 4:**

1. Un `Obs` puede llevar el periodo de cada fila (`time_bnds`), de forma
   opcional. El reader móvil lo toma de `read: {start_col, end_col}`, y pone
   `time` en el centro del periodo.
2. Con periodo, `sample_at` agrega las estaciones sobre exactamente ese periodo,
   con el `aggregate` de la variable.
3. Sin periodo, promedia dentro de ±Δt.
4. Una variable con `aggregate: sum` sobre filas sin periodo es un error al
   validar, que explica que el acumulado necesita el periodo de cada fila. Mejor
   que falle a que entregue un número que parece válido.

**Una convención fijada, a revisar.** Para juntar una estación sobre el
periodo de una fila hay que saber qué intervalo cubre cada valor de la
estación. Se tomó que un valor cubre el intervalo que *empieza* en su hora: el
dato de las 13:00 es de 13:00 a 14:00, y una fila de 12:00 a 15:00 junta los de
12, 13 y 14. Es la pregunta abierta de la propuesta ("SINCA: ¿el dato de las
13:00 promedia de 12 a 13 o de 13 a 14?"). Si resulta al revés para alguna red,
hará falta declararlo por fuente.

Lo mismo vale al agregar en el tiempo (`aggregate_time`, el `timestep` de un
gráfico). La lluvia mensual es la suma de las horas, y se guarda también cuántas
horas había (`count`): un mes con la mitad de las horas faltantes no puede
reportarse como un mes completo. El promedio de promedios diarios tampoco es el
promedio mensual cuando hay huecos; con `sum` y `count` se calcula bien.

---

## 9. Los operadores, uno por uno

Todos van de forma a forma (`ops/`) y se anotan en la historia del dato.

- **`select(form, when, where)`**: menos periodos o lugares, mismo soporte.
- **`sample_at(fuente, soporte)`**: los valores de la fuente en los lugares (y
  horas) del soporte. Grilla en estaciones, grilla en filas, estaciones en filas
  (sección 8), y estaciones en estaciones por distancia (para `onto`). Al revés
  no: lo esparcido nunca se muestrea en lo denso.
- **`regrid(fuente, sobre)`**: una grilla en las celdas de otra. De fina a
  gruesa promedia las celdas finas que caen en cada gruesa; de gruesa a fina
  toma la más cercana.
- **`bin_rows(filas, grilla, freq)`**: filas en celdas, por intervalo de
  tiempo, con cuántas filas hay detrás de cada valor.
- **`mask_like(a, b)`**: el co-muestreo. Deja en NaN cada valor de `a` donde
  `b` no tiene dato; con pasos de tiempo distintos (modelo horario, estaciones
  cada 15 minutos) cuenta como cubierta una hora con un dato cercano.
- **`aggregate_time(form, timestep)`**: a intervalos más largos, con el método
  de cada variable, guardando el conteo (`{var}_count`) y el método
  (`cell_methods`). Las filas no se agregan sin antes pasarlas a una grilla:
  no tienen un lugar fijo.
- **`reduce(form, spec)`**: colapsa dimensiones con el vocabulario de `reduce`.
  Si colapsa los lugares (por ejemplo el promedio de todas las estaciones), lo
  que queda es una serie sin geometría: la forma `Reduced`.
- **`Comparison`**: junta todo lo anterior para un gráfico. Convierte unidades,
  elige el soporte, lleva cada fuente a él y co-muestrea.

El kd-tree de cada búsqueda de vecinos se guarda por par de geometrías: diez
gráficos de la misma red contra la misma grilla lo construyen una vez (un test
cuenta las llamadas).

---

## 10. El planner: de la config a las figuras

Hasta la Etapa 4 cada pieza sabía hacer su parte, pero nadie las encadenaba.
El planner (`products/`) mira la config entera antes de leer un byte, arma un
grafo de pasos y lo ejecuta una vez.

**Todo se describe como capas.** Un gráfico es una lista de capas, como en
`custom`: un `timeseries` es una capa `series` por fuente comparada; un
`scatter`, una capa con los roles `x` e `y`; un `spatial-overlay`, un campo y
estaciones encima. Las capas de un `custom` son las suyas. Así, la Etapa 6
puede dibujar todo con el motor de `custom`, y comparar variables o niveles es
solo poner dos capas de la misma fuente:

```yaml
layers:
  - {type: series, source: MODEL, var: Temperatura, x: time, reduce: {z: {isel: 0}}}
  - {type: series, source: MODEL, var: Temperatura, x: time, reduce: {z: {isel: 2}}}
```

**El grafo.** Cada paso es un nodo con una llave que se calcula antes de
ejecutar: el operador, sus parámetros y las llaves de sus entradas. Dos pasos
con la misma llave son el mismo paso, así que el trabajo compartido se hace una
vez. Por cada gráfico, periodo y lugar la cadena es:

```
leer ─▶ select ─▶ unidades ─▶ [Comparison] ─▶ [aggregate_time] ─▶ capas
```

Cada fuente se lee una sola vez, con la unión de lo que piden todos sus usos:
variables, periodos y estaciones. Con el ejemplo de WRF contra DMC (dos
gráficos, mensual y anual, por estación) quedan 2 lecturas, **1 comparación
compartida** por los dos gráficos y 4 agregaciones. v1 remuestreaba en cada
una de las 30 figuras.

**Ejecutar.** Los pasos corren en orden. Un resultado de estaciones o filas
es chico y queda en memoria apenas existe, así los pasos y las figuras que lo
usan no releen las fuentes; las grillas siguen perezosas. Lo intermedio se
suelta cuando nadie más lo necesita. Al final se arma cada figura: se abren
sus estaciones (`per: site`), y cada capa se reduce a los ejes que dibuja (la
entrada `"*"` colapsa el resto, como en v1). Una figura sin nada que dibujar se
salta con un aviso que la nombra.

**Ver el plan antes de correr.** `ClimateGraph check cfg.yaml --plan` imprime
qué leerá cada fuente y qué pasos se comparten.

*Hoy: existe (Etapa 5). Las capas calzan con lo que v1 calculaba en sus loops
(un test lo compara sobre los datos de prueba). Dos meses del ejemplo de WRF
contra DMC corren en ~47 s sin workers. Desde la Etapa 6, `environment.workers`
levanta el cluster de dask igual que en v1.*

---

## 11. Dibujar: un motor para todos los gráficos

`ClimateGraph run v2.yaml` hace tres cosas, en orden: arma el plan, lo ejecuta
una vez, y dibuja cada figura (`plot/render.py`). El dibujo recibe la figura
con sus capas ya listas y no procesa nada: no lee, no convierte unidades, no
remuestrea.

**Los tipos con nombre son presets.** Todo se dibuja con las primitivas de
`custom` (`series`, `contourf`, `points`, …): un `timeseries` es una `series`
por fuente, un `spatial-map` es un `contourf` o unos `points`, y un
`spatial-overlay` es los dos sobre una misma escala de color. Cada preset
conserva el aspecto que tenía en v1. `scatter` (con su línea 1:1) y
`timecycle` (promedio por hora, día o mes, con la banda de dispersión de la
primera fuente) llevan además un poco de dibujo propio.

**v1 y v2 comparten el motor.** Las primitivas y decoraciones de `custom` y
lo común de los ejes (`plot/axes.py`: grilla, ticks, tamaños de figura) son
los mismos para los dos caminos. Cuando la Etapa 8 borre v1, el dibujo se queda.

**`style:` es lo único que llega directo a matplotlib.** `figsize`, `dpi`,
`linewidth`, … van ahí; lo demás es del esquema y se valida.

**Títulos y nombres de archivo siguen la misma regla.** Cada eje que separa
figuras (`site`, `var`, `when`, `where`) y que el título no nombra se agrega al
final con " — ". Así, un `per: site` nunca repite título:
`Timeseries comparison of Temperatura — Quinta Normal`. El nombre de archivo
es el de v1, sin los trozos vacíos (`ts-PM25-…`, no `ts--PM25-…`).

**Arreglos de paso.** Los ticks de `timecycle` caen donde se dibujan los puntos
(v1 los ponía en 0…n−1, así que los meses quedaban corridos en uno), y
`xlabel`, `ylabel` y `colorbar_label` funcionan en todos los tipos.

**Diferencias con v1, a propósito:**

- Las fechas del eje x usan el formato conciso de matplotlib (`Jun`, `02`,
  `03`…, con el año a un lado), así que las etiquetas no se pisan.
- Un `where` deja fuera las estaciones de afuera (sección 5). En un
  `spatial-overlay` con polígono, v1 dibujaba todas las estaciones como
  círculos vacíos y encuadraba la figura sobre ellas; v2 encuadra solo las de
  adentro.

*Hoy: existe (Etapa 6). Los 12 ejemplos de la documentación y
`test-definition`, traducidos con `migrate`, escriben los mismos archivos que
v1, y las figuras coinciden salvo por las dos diferencias de arriba.*

---

## 12. La caché: no leer dos veces lo mismo

Sin caché, cada corrida vuelve a leer todo: redibujar la década de WRF con otro
título serían otros 11 minutos de lectura para 5 segundos de dibujo. La caché
guarda en disco el resultado de cada paso chico, y la siguiente corrida lo
carga en vez de calcularlo.

**Qué se guarda.** Todo resultado chico: lo de estaciones o filas (selección,
unidades, comparación, agregación) y las capas de grilla ya reducidas a lo que
dibujan (un mapa es un campo 2-D, no la década entera). Nunca una grilla con
tiempo: sería copiar la fuente. Por eso la reducción de una capa de grilla es
un paso más del grafo, `reduce`.

**Cómo se encuentra.** Cada paso del grafo tiene una llave que sale de la
config, no de los datos (sección 10). El archivo se llama por lo que guarda,
comprimido, más cuatro caracteres de la llave:

```
cmp_DMC+WRF_prueba_2015-2019_3f9a.nc     la comparación
agg-month_WRF_prueba_2015-2019_b2c1.nc   WRF agregado por mes
red_WRF_PM25_20210608_77de.nc            un mapa ya reducido
```

Los cuatro caracteres separan lo que el nombre no dice (radio, método,
variables). La llave incluye la definición de cada fuente, así que cambiar
`T2 [K]` por otra variable nativa también invalida.

**Cuándo vale.** Cada archivo lleva su manifiesto: la llave, los pasos que lo
produjeron, y la lista de archivos que cada fuente podría abrir, con tamaño y
fecha de modificación. Al correr de nuevo se arma el plan, y por cada paso que
las figuras necesitan se busca su archivo: vale si la llave calza y la lista de
archivos de hoy (un glob y un `stat`, sin abrir ninguno) es igual a la
guardada. Un paso que vale poda todo lo que tiene antes: una fuente solo se lee
si algún paso que la necesita falta.

**Cuando no vale, dice por qué**, una vez por motivo:

```
Cache: match.radius: null → 20 km; computing again agg-month_DMC_…, cmp_DMC+MODEL_… .
Cache: DMC: 1 file(s) changed (e.g. 330020.csv); computing again …
```

Con otro radio, las estaciones ya preparadas siguen valiendo y solo el modelo
se vuelve a muestrear.

**Dónde y cómo.** Por defecto en `<output>/cache`; `environment.cache: <ruta>`
la cambia y `cache: false` la apaga. Los verbos:

- `ClimateGraph run`: carga lo que vale, calcula y guarda lo que falta, dibuja.
- `ClimateGraph process`: solo calcula y guarda, sin figuras.
- `ClimateGraph graph`: solo dibuja desde la caché; nunca lee una fuente, y si
  falta algo lo lista y pide `process`.
- `--force` (en `run` y `process`): recalcula todo y reescribe.
- `ClimateGraph check cfg.yaml --plan` marca qué pasos ya están guardados.

*Hoy: existe (Etapa 7). Los archivos viejos no se borran solos.*

---

## 13. Dónde vive cada cosa en el código

| idea | código | estado |
|---|---|---|
| la config v2 | `config/` | Etapa 2, existe |
| fuentes, formas, estaciones, catálogo | `data/source.py`, `forms.py`, `stations.py`, `variables.py` | Etapa 3, existe |
| leer cada formato | `reader/` (los de siempre, más `mobile-csv`) | existe |
| `where` | `selection/` (reemplaza a `domain/`) | Etapa 4, existe |
| `compare` + `match`, operadores | `ops/` (`Comparison`, `sample_at`, `aggregate_time`, …) | Etapa 4, existe |
| `per`, planner | `products/` | Etapa 5, existe |
| caché en disco | `products/cache.py` | Etapa 7, existe |
| dibujar | `plot/render.py` sobre las primitivas de `custom` | Etapa 6, existe |

El motor viejo sigue corriendo las configs v1 hasta la Etapa 8, que lo borra.
`ClimateGraph run` corre las dos: mira si el archivo empieza por `environment:`
(v2) o por `analysis:` (v1). `process` y `graph` son solo para v2 (sección 12).
`ClimateGraph migrate` traduce una config v1 a v2, y `ClimateGraph check`
valida una config v2 y cuenta sus figuras sin leer datos; con `--plan`, además
muestra el plan y qué pasos ya están en la caché.
