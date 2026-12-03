# Propuesta: mejorar las rutas de las abejas ante embotellamientos y semáforos

## Resumen

Hoy las abejas siguen siempre la ruta más corta en número de celdas y no consideran el tráfico ni los semáforos. Si hay una cola o un semáforo en rojo, esperan. Nunca eligen otro camino.

Esta propuesta cambia el costo de cada celda para que A\* tenga en cuenta las colas y la espera de los semáforos, y deja que la abeja cambie de ruta cuando queda bloqueada. No se cambia la lógica de los semáforos ni el mapa.

Antes de cambiar nada se propone una prueba de fuego que mida cómo funciona el algoritmo actual. Los resultados de esa prueba son la línea base contra la que se compara la mejora.

## 1. Cómo funciona hoy

Todo está en `BaseProject/TrafficBackend/traffic_base/agent.py`.

1. **Grafo fijo.** `build_road_graph` crea una vez, al iniciar el modelo, un grafo dirigido con las celdas de calle y los semáforos. Las aristas son: avanzar, girar en un cruce, cambiar de carril y entrar a un panal vecino. Todas valen 1.
2. **Destino al nacer.** La abeja elige al azar un panal que pueda alcanzar con A\* y que no sea el suyo.
3. **Ruta en cada paso.** `Bee.move` calcula A\* (heurística de distancia Manhattan) desde su celda hasta el destino y da un paso por la primera celda de esa ruta.
4. **Bloqueos.** `Bee.can_enter` rechaza la celda si tiene una abeja o un semáforo que no está en verde. En ese caso la abeja espera donde está.
5. **Llegada.** Al llegar a su panal, la abeja se elimina.

### Limitaciones que se identificaron

- **No esquiva el tráfico.** El grafo no cambia y todas las aristas valen lo mismo, así que recalcular A\* en cada paso devuelve siempre la misma ruta.
- **No elige entre rutas iguales.** Si varias rutas miden lo mismo, A\* siempre devuelve la misma. Todas las abejas con el mismo origen y destino usan el mismo carril.
- **Puede haber bloqueos circulares.** Si varias abejas se esperan unas a otras en un cruce, ninguna avanza y nada lo detecta.
- **Costo por paso.** Cada abeja corre un A\* en cada paso, y al nacer corre uno por cada panal. Con muchas abejas el servidor se vuelve lento.
- **Un semáforo no se puede evitar.** Está dentro del carril. Lo único que se puede elegir es cuándo y por dónde cruzarlo.

## 2. Propuesta

La unidad de costo es el **paso**. Una celda normal cuesta 1, y cada penalización se suma a eso, así que se compara directo con el largo de la ruta. La heurística de Manhattan sigue siendo válida, porque los costos nunca bajan de 1.

### 2.1 Penalización por cola (abejas detenidas)

**Qué mide.** Cuántas abejas detenidas hay en la celda y en las 2 siguientes, siguiendo la dirección de la calle. Se usa la dirección de la calle y no un radio, para no contar el carril contrario ni la calle de al lado. Una abeja está detenida si lleva 1 o más pasos sin moverse, así que cada `Bee` guarda un contador `waiting`.

**Fórmula.** `penalización = 2 × abejas detenidas en esa celda y las 2 siguientes`, con un tope de 6.

**Casos en que se activa**

| Caso | Qué pasa |
|---|---|
| Cola detrás de un semáforo | El rojo o el amarillo deja abejas paradas antes de la flor. Esas celdas suben de costo. |
| Dos calles que se unen en un carril | La abeja que entra por atrás se detiene mientras pasa la otra. |
| Esquinas de aparición | Con `beesPerSpawn` alto, las abejas nacen apiladas en las celdas más cercanas a la esquina. |
| La celda siguiente tiene una abeja esperando | Esa celda ya cuesta +2. |

**Cuándo no se activa.** El tráfico que fluye no se penaliza. Una calle llena pero en movimiento sigue siendo buena opción.

**Efecto en la decisión.** El cambio de carril cuesta 1. Si el carril propio tiene 3 abejas detenidas (+6), gana la ruta por el carril vecino. Si no hay una alternativa de largo similar, la ruta no cambia.

### 2.2 Penalización por semáforo (espera del verde)

**Qué mide.** Cuántos pasos va a esperar la abeja cuando llegue al semáforo. El ciclo es determinista, así que se calcula y no se estima.

**Fórmula.** En una celda con semáforo, con `T = timeToChange` y `YELLOW = 2`:

```
llegada = paso actual + pasos de la ruta hasta esa celda
q       = (llegada + offset) % (2T)

rojo     si q < T
verde    si T <= q < 2T - YELLOW
amarillo si q >= 2T - YELLOW
```

| Color al llegar | Penalización |
|---|---|
| Verde | 0 |
| Rojo | `T - q` |
| Amarillo | `(2T - q) + T`, porque tiene que pasar el rojo completo |

**Ejemplo con una `S` (T = 15)**

| Llegada (`q`) | Color | Espera |
|---|---|---|
| 16 | verde | 0 pasos |
| 10 | rojo | 5 pasos |
| 28 | amarillo | 17 pasos (2 de amarillo y 15 de rojo) |

**Casos en que se activa**

- Dos rutas del mismo largo, una con semáforos: gana la que llega en verde o la que no pasa por flores.
- Una ruta más larga sin semáforos puede ganar a una corta que llega en amarillo. Por ejemplo, 17 pasos de espera contra 6 pasos de rodeo.

**Cuándo no ayuda.** Si la única calle hacia el panal pasa por un semáforo, la abeja espera igual que hoy. No se evita el semáforo, solo se elige cuándo y por dónde cruzarlo.

**Nota técnica.** El costo depende de cuántos pasos lleva la ruta hasta esa celda, así que A\* calcula el costo de cada arista con ese acumulado. Funciona porque esperar nunca hace llegar antes.

### 2.3 Penalización por bloqueo inmediato

**Qué mide.** La celda siguiente de la ruta está ocupada ahora mismo.

**Regla.** Si la abeja lleva 2 o más pasos bloqueada, se recalcula la ruta con +4 en esa celda. Es solo para ese cálculo y no es un costo permanente.

**Casos**

- Otra abeja delante que no avanza, por ejemplo la que espera un rojo.
- Dos abejas quieren entrar a la misma celda. Hoy gana la primera que se procesa y la otra espera. Si la espera se alarga, la segunda busca otro camino.

**Por qué 2 pasos y no 1.** Con un solo paso bloqueada es normal, porque la abeja de enfrente avanza el paso siguiente.

### 2.4 Cuándo recalcular la ruta

Hoy se recalcula en cada paso aunque no cambie. Se propone:

- Calcular la ruta al nacer.
- Recalcularla solo si la abeja está bloqueada 2 o más pasos, o cada 5 pasos.
- Cambiar de ruta solo si la nueva cuesta al menos 2 pasos menos que la actual. Así no cambia de calle por una diferencia de 1.

Esto también reduce el uso de CPU.

## 3. Lo que esta propuesta no cubre

- **Información del futuro.** Las colas se miden en el paso actual. Una cola que se forma justo cuando la abeja llega no se ve.
- **Bloqueos circulares en cruces.** Si varias calles se bloquean entre sí en círculo, estas penalizaciones no lo resuelven. Haría falta una regla adicional: una abeja no entra a un cruce si la celda de salida está ocupada. Se deja para una segunda etapa, si la prueba muestra que aún hay atascos.

## 4. Prueba de fuego

Un script sin navegador, `TrafficBackend/stress_test.py`, que corra cada mapa (2021 a 2025) con carga creciente (`beesPerSpawn` de 1 a 10) y reporte, para la versión actual y para la propuesta:

| Métrica | Qué indica |
|---|---|
| Llegadas por cada 100 pasos | Cuántas abejas completan su viaje. |
| Tiempo de viaje contra el óptimo | Pasos que tardó dividido entre el largo de la ruta más corta sin tráfico. |
| Abejas atascadas | Las que llevan 20 o más pasos sin moverse. |
| Tiempo de CPU por paso | Costo de calcular las rutas. |

Se compara con la misma semilla y el mismo mapa. La mejora se considera válida si aumentan las llegadas por cada 100 pasos y baja el tiempo de viaje contra el óptimo, sin subir mucho el tiempo de CPU.

## 5. Orden de trabajo sugerido

1. **Corrección del primer spawn.** Las abejas hoy aparecen en el paso 10, que con `updateDelay` de 1000 ms son 10 segundos de mapa vacío. Basta con crear también en el primer paso: `if self.steps == 1 or self.steps % self.spawn_every == 0`.
2. **Script de medición** y línea base con el algoritmo actual.
3. **Penalizaciones 2.1, 2.2 y 2.3 con la regla de recálculo 2.4**, todas juntas, que son las de más efecto.
4. **Comparación** contra la línea base y ajuste de los valores (los factores 2, el tope de 6, el +4 y el umbral de 2 pasos).
5. **Regla del cruce** (sección 3) solo si todavía hay atascos.

Los cambios tocan `agent.py` y `model.py`, que son del agente de la simulación. Conviene que lo implemente o lo revise quien los mantiene.
