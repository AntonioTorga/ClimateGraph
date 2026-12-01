# ClimateGraph v2 por dentro

Documento interno, para entender cómo funciona la arquitectura nueva y por qué
está hecha así. La sintaxis de la config está en `config-language.md`; aquí
están las ideas. Cada sección dice qué existe hoy y qué llega después.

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

*Hoy: existe (Etapa 3). Nadie lo llama todavía; lo llamará el planner.*

---

## 4. Seleccionar: `where` y `when`

Seleccionar es quedarse con menos, sin cambiar la forma ni el soporte. `where`
nombra lugares: estaciones por código o nombre, estaciones por un atributo de
su planilla (`region: 13`), un polígono, regiones de un shapefile, o la huella
de otra fuente (`clip_to: CHIMERE`). Varias claves en una entrada se
intersectan. `when` nombra periodos, en el formato de siempre o en ISO.

Un `where` sobre estaciones actúa sobre las estaciones del gráfico. Si el
gráfico tiene dos redes, filtra cada una con su propia planilla.

*Hoy: el esquema lo valida y `check` cuenta las estaciones; el operador
`select` llega en la Etapa 4, en `selection/`.*

---

## 5. Comparar: `compare`, `match` y el soporte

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

*Hoy: el esquema lo valida; `Comparison` llega en la Etapa 4.*

---

## 6. `sample_at` paso a paso: el modelo en una estación móvil

El ejemplo de `pruebas/v2/5-obs/` usa una estación móvil sintética: 40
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
  cada fila. La sección 7 explica cómo.
- **TROPOMI** (trabajo del alumno en práctica): los píxeles son las filas. Antes
  de comparar va el operador `column`, que integra el modelo en la vertical con
  el averaging kernel del producto.

*Hoy: el ejemplo lo hace con un adelanto escrito en el script; `sample_at`
llega en la Etapa 4, y este mismo montaje será su test.*

---

## 7. Representatividad: qué periodo cubre cada valor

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

**Lo que hará la Etapa 4:**

1. Un `Obs` puede llevar el periodo de cada fila (`time_bnds`), de forma
   opcional. El reader móvil lo toma de dos columnas `inicio`/`fin` si existen.
2. Con periodo, `sample_at` agrega las estaciones sobre exactamente ese periodo,
   con el `aggregate` de la variable.
3. Sin periodo, promedia dentro de ±Δt.
4. Una variable con `aggregate: sum` sobre filas sin periodo es un error al
   validar, que explica que el acumulado necesita el periodo de cada fila. Mejor
   que falle a que entregue un número que parece válido.

Lo mismo vale al agregar en el tiempo (`aggregate_time`, el `timestep` de un
gráfico). La lluvia mensual es la suma de las horas, y se guarda también cuántas
horas había (`count`): un mes con la mitad de las horas faltantes no puede
reportarse como un mes completo. El promedio de promedios diarios tampoco es el
promedio mensual cuando hay huecos; con `sum` y `count` se calcula bien.

---

## 8. Dónde vive cada cosa en el código

| idea | código | estado |
|---|---|---|
| la config v2 | `config/` | Etapa 2, existe |
| fuentes, formas, estaciones, variables | `data/source.py`, `forms.py`, `stations.py`, `variables.py` | Etapa 3, existe |
| leer cada formato | `reader/` (los de siempre, más `mobile-csv`) | existe |
| `where` | `selection/` (reemplaza a `domain/`) | Etapa 4 |
| `compare` + `match`, operadores | `ops/` (`Comparison`, `sample_at`, `aggregate_time`, …) | Etapa 4 |
| `per`, planner, caché | `products/` | Etapas 5 y 7 |
| dibujar | `plot/`, sin procesamiento | Etapa 6 |

El motor viejo sigue corriendo las configs v1 hasta la Etapa 8, que lo borra.
`ClimateGraph migrate` traduce una config v1 a v2, y `ClimateGraph check`
valida una config v2 y cuenta sus figuras sin leer datos.
