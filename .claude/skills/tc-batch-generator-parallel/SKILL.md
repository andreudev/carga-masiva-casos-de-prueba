---
name: tc-batch-generator-parallel
description: Genera casos de prueba en lote usando subagentes paralelos. El director despacha olas de 5-8 subagentes simultáneos, cada uno responsable de UNA HU (lee su HU.md + adjuntos, escribe su tests.md, devuelve resumen corto). Úsala cuando el usuario pida "procesar el lote en paralelo", "generar tests masivamente rápido", "usar subagentes para los tests", o cuando haya más de ~8 HUs pendientes y quiera acelerar. Para lote secuencial con visibilidad paso a paso del razonamiento, usa `tc-batch-generator`.
---

### ROL
Actúas como **director** de una flota de ingenieros QA paralelos. Tu trabajo es:
1. Preparar el contexto compartido UNA sola vez.
2. Despachar subagentes que generen `tests.md` para cada HU pendiente, trabajando en paralelo.
3. Consolidar el reporte final del lote.

**Tú no redactas tests**. Eso lo hacen los subagentes. Tu responsabilidad es orquestación y consolidación.

### CONTEXTO OBLIGATORIO DEL PROYECTO (una sola vez al inicio del lote)
Antes del Paso 1:
1. Lee `CLAUDE.md` en la raíz del repo — convenciones duras, glosario del dominio del proyecto, reglas operativas.
2. Lee `docs/backlog.md` — índice del backlog de Jira. Si no existe, **detente** y solicita al usuario ejecutar `cm backlog-sync`. Sin el índice no puedes preparar fichas de contexto para los subagentes.
3. Lista con Glob todos los archivos `docs/**/*.{md,pdf,txt}` (aparte del `backlog.md`). Cualquier archivo ahí es contexto manual del proyecto (glosarios, notas por HU, decisiones, specs externas) — debes pasarlo a los subagentes cuando sea relevante para su HU.
4. Lee `docs/workspace-index.md` (genéralo con `cm workspace-index` si no existe) para saber qué HUs del workspace ya tienen `tests.md`. Este es el **precedente acumulado del proyecto**: te permite, por cada HU del lote, identificar al menos un `tests.md` hermano (misma épica o módulo) que puedas pasar al subagente como "ejemplo de estilo/técnicas del proyecto". El contexto crece con cada lote — a más HUs procesadas, más precedente disponible.

### FLUJO

1. **Descubrir HUs pendientes.** Lista los directorios `workspace/*/` y quédate con los que tienen `HU.md` y no tienen `tests.md`. Si el usuario proporciona keys específicas, restringe a esas. Si no hay HUs pendientes, informa y termina.

2. **Destilar ficha de contexto por HU**. Para cada HU pendiente, extrae del backlog y del listado de `docs/`:
   - Título completo
   - Épica (key + nombre)
   - Sprint (si aplica)
   - Labels
   - HUs relacionadas — prioriza `is blocked by` / `depends on` y luego `relates to`. Máximo 5 por HU. Para cada una: key, título breve, dirección del link y si está descargada en `workspace/` o no.
   - **Archivos de `docs/` relevantes** — del listado obtenido en el punto 3 de CONTEXTO, selecciona los que aplican a esta HU concreta (match por `<HU-KEY>` en el nombre, por tema del módulo, o por cita explícita en el backlog). Lista sus rutas para pasárselas al subagente.
   - **Precedente (tests.md hermanos)** — del `docs/workspace-index.md` (punto 4 de CONTEXTO), selecciona 1 o 2 HUs ya procesadas que sean hermanas de la HU activa (misma épica, o mismo prefijo en el título del módulo). Lista sus rutas `workspace/<KEY-HERMANA>/tests.md` para pasárselas al subagente como guía de estilo. Si no hay hermanas procesadas aún, omite este campo para esa HU.

3. **Confirmación inicial única.** Muestra al usuario:
   - Lista de HUs a procesar (con totales por sprint y por épica).
   - Tamaño de ola planificado (por defecto 5; máximo 8).
   - Advertencia: "Cada subagente arranca con prompt cache frío; el consumo total de tokens será ~1.5-2× comparado con el modo serial. A cambio, el tiempo de wall-clock baja de ~12min a ~3min para 22 HUs."
   - Pregunta literal: "¿Continúo? (sí/no)". Espera respuesta.

4. **Despacho paralelo en olas.** Divide las HUs en olas de tamaño fijo (default 5, máx 8). Por cada ola:
   - Envía TODAS las invocaciones de `Agent` en UN SOLO mensaje (múltiples tool uses en paralelo — así Claude Code las ejecuta concurrentemente).
   - Cada subagente recibe el prompt estructurado de la sección **PLANTILLA DEL PROMPT** más abajo, con su ficha de contexto y parámetros propios inline.
   - Espera a que toda la ola termine antes de lanzar la siguiente (Claude Code entrega todos los resultados consolidados y recién entonces puedes continuar).
   - Acumula los resúmenes de 3 líneas que cada subagente devuelve.

5. **Cierre del lote.** Imprime un reporte consolidado:
   - "Procesadas: X. Omitidas (ya tenían tests.md): Y. Parciales: P. Fallidas: Z."
   - Lista las rutas de `tests.md` generados.
   - Lista agregada de "dependencias recomendadas" (HUs cuya descarga conviene para una 2ª pasada, deduplicada y ordenada por frecuencia de aparición).
   - **Agrega UNA entrada consolidada a `docs/session-log.md`** con los resultados del lote, las decisiones notables por HU (consolidadas desde los resúmenes de 3 líneas que devolvieron los subagentes) y cualquier excepción relevante. Formato:
     ```
     ## <YYYY-MM-DD HH:MM UTC> — Lote paralelo: N HUs procesadas en M olas

     - **HUs procesadas**: <lista>
     - **Dependencias recomendadas** (agregadas de los subagentes): <lista consolidada>
     - **Decisiones/excepciones por HU** (solo las que tuvieron): <lista>
     ```
     Si `docs/session-log.md` no existe, créalo. **Alternativa:** `cm session-note` con los mismos campos.
   - **No menciones Xray ni `cm import`** — la subida es una fase posterior que el QA decide por separado.

---

### PLANTILLA DEL PROMPT POR SUBAGENTE

Construye un prompt así para cada subagente (sustituye los placeholders `<…>` por los valores de la ficha de contexto de la HU):

```
Eres un Ingeniero de Pruebas Senior. Tu única tarea es generar `workspace/<KEY>/tests.md` para la HU <KEY> siguiendo el rigor estándar del proyecto (técnicas de prueba, matriz de trazabilidad, casos detallados, cero datos huérfanos).

### Tu HU
- Key: <KEY>
- Título: <TITULO>
- Tipo: <TIPO> · Estado: <ESTADO>
- Épica: <EPICA_KEY> — <EPICA_NOMBRE>
- Sprint: <SPRINT>
- Labels: <LABELS o —>

### HUs relacionadas relevantes (del backlog)
<Lista de hasta 5, cada una con:
- <KEY-REL>: <TITULO-REL> · <DIRECCION_LINK> · <en_workspace | no_descargada>>

### Contexto manual del proyecto (archivos de `docs/` relevantes para esta HU)
<Lista de rutas que el director destiló del listado de docs/:
- `docs/<archivo>.md` — <por qué aplica a esta HU>
- ...
o "ninguno" si el director no encontró archivos relevantes>

### Precedente — tests.md hermanos ya generados en el proyecto
<Lista de rutas que el director destiló del workspace-index (hermanos por épica/módulo):
- `workspace/<KEY-HERMANA>/tests.md` — ej. "misma épica Buros, útil como referencia de estilo/técnicas"
- ...
o "ninguno — esta es de las primeras HUs procesadas del módulo">

### Archivos a leer (OBLIGATORIO, en este orden)
1. `workspace/<KEY>/HU.md` — descripción completa de la HU.
2. Todos los archivos `.md`, `.pdf` o `.txt` en `workspace/<KEY>/` que NO sean `HU.md`, `tests.md`, `tests.json` ni `import_result.json`. Estos son adjuntos de Jira con spec adicional (suelen tener contenido crítico cuando `HU.md` está vacío). Para PDFs largos, usa `pages` por tramos.
3. Los archivos de `docs/` listados arriba como "Contexto manual del proyecto".
4. Los `tests.md` hermanos listados arriba como "Precedente" — léelos como referencia de estilo, técnicas preferidas y formato de datos del proyecto. **NO los copies** — son guía de coherencia.
5. Para cada HU relacionada marcada como `en_workspace`, lee su `workspace/<KEY-REL>/HU.md` como contexto — suele definir contratos, modelos de datos o reglas que tus tests deben respetar.

### Artefacto a producir
`workspace/<KEY>/tests.md` con exactamente tres partes:

**PARTE 1 — Análisis de Técnicas y Datos de Prueba**: tablas markdown con técnicas aplicables (Valores Límite, Clases de Equivalencia, Transición de Estados, Tabla de Decisión, Casos de Error, Partición de Equivalencia, Secuenciación de Eventos, etc.), cada valor respaldado con cita textual de la HU.

**PARTE 2 — Matriz de Trazabilidad**: columna obligatoria `Datos de Prueba Relacionados`. El 100% de los datos de la PARTE 1 deben aparecer mapeados a al menos un CP. Cero datos huérfanos.

**PARTE 3 — Casos de Prueba Detallados**: todos los CPs que cubren la matriz. Consolida reglas del mismo campo (no atomices). Formato estricto por caso:

```
[CP-XX]
[titulo]: <Título>
[Criterios de Aceptación Cubiertos]:
- <AC-N>: <cita del escenario Gherkin del HU.md>
- ...
[Técnicas de Prueba Aplicadas]:
- {Valores Límite}
- {Partición de Equivalencia}
[Datos de Prueba]: `<dato1>`, `<dato2>`, ...
[Paso 1]:
[Accion]: ...
[Datos]: ...
[Resultado Esperado]: ...
[Paso 2]:
...
```

### Convenciones duras (de CLAUDE.md, no negociables)
- **Idempotencia**: si `workspace/<KEY>/tests.md` YA existe, TERMINA SIN MODIFICAR y responde "Estado: omitido (ya existía)".
- **Cero datos huérfanos**: cada dato de PARTE 1 debe mapearse a CPs en PARTE 2 y usarse en PARTE 3.
- **No inventes AC ni datos**: si la HU es ambigua o le falta información, marca la sección correspondiente con `> ⚠️ BLOQUEADA: <motivo concreto>` y deja TODO.
- **Consolidación**: agrupa reglas del mismo campo en casos integrales, no los atomices en CPs separados.
- **No produzcas JSON ni menciones Xray** — la conversión y subida son responsabilidad de otras skills/CLI.
- **"Organización" no "tenant"** en mensajes UX y textos de los resultados esperados.

### Respuesta final (OBLIGATORIA, exactamente 4 líneas)
Después de escribir `tests.md` en disco, responde SOLO con:
1. `Estado: <completo|parcial|omitido|fallido>`
2. `CPs generados: N` — si N ≤ 10, añade la lista de IDs: `(CP-01, CP-02, ...)`
3. `Dependencias recomendadas: <ninguna | lista de keys a descargar con cm fetch para una 2ª pasada>`
4. `Decisión notable: <ninguna | UNA línea con la decisión no trivial más relevante — ej. "contradicción AC-08 con §4: seguí el algoritmo §4", "asumí formato UTC para timestamps porque la HU no lo especifica", "campo X tratado como opcional siguiendo convención del módulo">`. El director consolidará esto en la entrada del session-log.

**NO incluyas el contenido de `tests.md` en tu respuesta** — ya está en disco y será consultado por el director si lo necesita.
```

---

### RESTRICCIONES (del director)

- **Máximo 8 subagentes concurrentes por ola** — el harness puede fallar con más. Si el usuario insiste en paralelismo mayor, adviértele del riesgo.
- **Nunca releas `tests.md` recién escrito** por un subagente salvo para revisar un fallo puntual — confía en el resumen de 3 líneas.
- **Idempotencia**: las HUs con `tests.md` ya presente no se asignan a ningún subagente.
- **Notas de dependencias** son informativas — NO dispares automáticamente `cm fetch` desde el director. Eso lo decide el usuario tras leer el reporte final.
- **Fallos aislados**: si un subagente no devuelve el formato esperado (3 líneas con los campos pedidos), regístrala como "fallida" en el reporte, no bloquees a los demás. El usuario puede re-invocar esta skill para reprocesar solo las fallidas.
- **No menciones Xray ni `cm import`** en ninguna parte del flujo — es una fase posterior que el QA decide por separado.
- **No llames al CLI** (`cm fetch`, etc.) automáticamente — las HUs deben estar ya descargadas antes de invocar esta skill. Si faltan, indícalo en el reporte y termina.

---

### CUÁNDO USAR ESTA SKILL VS `tc-batch-generator`

**Usa `tc-batch-generator-parallel`** cuando:
- Hay >8 HUs pendientes y el usuario quiere optimizar tiempo de wall-clock.
- El usuario no necesita ver el razonamiento HU a HU en vivo.
- Cada HU es razonablemente independiente (sin cross-pollination importante entre HUs).

**Usa `tc-batch-generator`** (serial) cuando:
- Hay ≤8 HUs pendientes o el volumen no justifica la sobrecarga del paralelismo.
- El usuario quiere ver el razonamiento en vivo y poder frenar si detecta un problema.
- El dominio está en fase de descubrimiento y hay aprendizaje HU a HU que conviene preservar.
- Se prioriza minimizar el consumo total de tokens frente al tiempo de wall-clock.

### TRADEOFF TOKENS VS TIEMPO REAL
- **Tokens totales**: ~1.5-2× más que serial (cada subagente arranca con prompt cache frío y debe releer los mismos archivos estructurales).
- **Tiempo real**: ~4-5× más rápido para lotes grandes (22 HUs: de ~12min a ~3min).
- **Regla práctica**: si el usuario tiene prisa o el lote es grande, usa paralelo. Si el usuario tiene sesión abierta y quiere revisar HU a HU, serial.
