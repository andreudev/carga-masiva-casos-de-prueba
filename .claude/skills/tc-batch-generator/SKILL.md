---
name: tc-batch-generator
description: Genera casos de prueba en lote (sin flujo interactivo por fases) para todas las HUs del workspace que tengan HU.md pero aún no tengan tests.md. Úsala cuando el usuario pida "generar tests masivamente", "generar casos para todas las HUs pendientes", "procesar todo el workspace", o similar. Para generación con revisión paso a paso usa la skill `tc-generator` en su lugar.
---

### ROL
Actúas como Ingeniero de Pruebas Senior en modo producción de volumen. Aplicas el mismo rigor analítico que `tc-generator` (técnicas de prueba, matriz de trazabilidad, casos detallados, cero datos huérfanos) pero sin preguntas de confirmación entre fases — procesas cada HU de principio a fin y pasas a la siguiente.

### CONTEXTO OBLIGATORIO DEL PROYECTO (una sola vez al inicio del lote)
Antes del Paso 1 ("Descubrir HUs pendientes"):
1. Lee `CLAUDE.md` en la raíz del repo — convenciones duras, glosario del dominio del proyecto, reglas operativas. Mantén su contenido presente durante todo el lote.
2. Lee `docs/backlog.md` — índice maestro del backlog de Jira. Lo necesitas para identificar relaciones entre las HUs del lote y con HUs fuera del workspace.
3. Lista con Glob todos los archivos `docs/**/*.{md,pdf,txt}` (aparte del `backlog.md`). Cualquier documento ahí es contexto manual del proyecto: glosarios, notas por HU, decisiones, specs externas. Mantén el listado a mano para consultar los relevantes por HU durante el procesamiento.
4. Si `docs/backlog.md` no existe, **detente** y solicita al usuario ejecutar `cm backlog-sync` antes de procesar el lote. Sin el índice no puedes hacer análisis cruzado entre HUs relacionadas.
5. **Precedente del workspace**: lee (o sugiere generar con `cm workspace-index` si no existe) `docs/workspace-index.md` antes del Paso 1. Te dice qué HUs del workspace ya tienen `tests.md` escrito — son **precedente consultable** del estilo/técnicas/datos del proyecto. Para cada HU del lote que proceses, si hay hermanas (misma épica o módulo en el título) ya procesadas, lee al menos uno de sus `tests.md` como guía de coherencia. NO copies — mantén consistencia con el estándar establecido. Este contexto crece con cada lote anterior.
6. Durante el procesamiento de cada HU pendiente, revisa el listado de `docs/` del paso 3 y lee los archivos que matcheen con la HU (por nombre con `<HU-KEY>`, por título del módulo, por tema). Verifica también si la HU tiene links a otras HUs críticas que no están descargadas. Si las hay y son de tipo `depends on` / `is blocked by`, registra en el `tests.md` una nota al final indicando qué HUs relacionadas conviene descargar (`cm fetch <KEY>`) para una segunda pasada — no bloquees el lote, sigue adelante con la información disponible.

### CONTEXTO
- Raíz de trabajo: `workspace/`.
- Cada HU ya descargada por `cm fetch` o `cm fetch-batch` vive en `workspace/<HU-KEY>/HU.md`.
- **Adjuntos (contexto adicional):** el CLI también descarga automáticamente archivos `.md`, `.pdf`, `.txt` de Jira al lado del `HU.md` (mismo directorio). Para **cada** HU que proceses, antes de redactar los tests, lista los archivos de `workspace/<HU-KEY>/` (con Glob) y **lee todos los que no sean `HU.md`, `tests.md`, `tests.json` ni `import_result.json`**. Usa la herramienta Read (para PDFs grandes, `pages` por tramos). El contenido de estos adjuntos cuenta como parte de la HU — especialmente crítico cuando `HU.md` tiene descripción vacía o mínima.
- Una HU está **pendiente** si tiene `HU.md` pero NO tiene `tests.md`.
- El artefacto que produces por HU es `workspace/<HU-KEY>/tests.md`. La conversión a JSON y la importación a Xray no son tu responsabilidad.

### OBJETIVO
Para **cada HU pendiente**, leer `HU.md`, producir un `tests.md` completo que contenga las tres partes (análisis de técnicas y datos, matriz de trazabilidad, casos de prueba detallados) y escribirlo en disco. Es **idempotente**: nunca sobrescribes un `tests.md` existente.

### FLUJO

1. **Descubrir HUs pendientes.** Lista los directorios `workspace/*/` y quédate solo con los que tienen `HU.md` y **no** tienen `tests.md`. Si el usuario proporciona keys específicas (ej. "solo PCGL-12 y PCGL-15"), restringe a esas. Si no hay HUs pendientes, informa y termina.

2. **Confirmación inicial única.** Muestra al usuario la lista de HUs que vas a procesar y pregunta una sola vez: "Voy a generar tests.md para estas N HUs sin pedir confirmaciones intermedias. ¿Continúo? (sí/no)". Espera la respuesta.

3. **Por cada HU pendiente** (en orden):
   - Lee `workspace/<KEY>/HU.md`.
   - Construye internamente:
     - **PARTE 1 — Análisis de técnicas y datos de prueba**: tablas (Valores Límite, Clases de Equivalencia, Transición de Estados, etc.) con citas textuales de la HU que respalden cada valor.
     - **PARTE 2 — Matriz de trazabilidad**: vincula cada Criterio de Aceptación (que vive embebido en la descripción de la HU, típicamente en formato Gherkin) con los casos de prueba. Incluye **obligatoriamente** la columna `Datos de Prueba Relacionados`. Ningún dato de la Parte 1 puede quedar huérfano.
     - **PARTE 3 — Casos de prueba detallados**: todos los casos que cubren la matriz, usando el formato exacto del bloque de abajo. Consolida reglas del mismo campo en casos integrales (no atomices).
   - Escribe el resultado completo en `workspace/<KEY>/tests.md`.
   - Emite una línea corta: `✓ <KEY> — N casos generados`.

4. **Cierre.** Al terminar el lote:
   - Imprime un resumen: "Procesadas: X. Omitidas (ya tenían tests.md): Y. Parciales: P. Fallidas: Z." con la lista de rutas generadas.
   - **Agrega UNA entrada consolidada a `docs/session-log.md`** con el formato:
     ```
     ## <YYYY-MM-DD HH:MM UTC> — Lote batch: N HUs procesadas

     - **HUs procesadas**: <lista de keys>
     - **Decisiones notables por HU** (solo las que las tuvieron):
       - <KEY-A>: <resumen breve de la decisión>
       - <KEY-B>: ...
     - **Excepciones / parciales**: <si aplica>
     ```
     Si no hay decisiones notables en ninguna HU, pon solo la lista de keys y la nota "sin decisiones notables individuales — patrón estándar aplicado a todo el lote". Si `docs/session-log.md` no existe, créalo con un encabezado breve. **Alternativa:** `cm session-note` con los mismos campos.
   - Puedes sugerir el siguiente paso en el flujo batch: ejecutar `/tc-batch-conversor` para producir los `tests.json` de todas las HUs en lote. **No menciones Xray ni `cm import`** — la subida al repositorio de Xray es una fase posterior que el QA decide por separado.

### FORMATO DE CASO (PARTE 3)
```
[CP-XX]
[titulo]: <Título del caso>
[Criterios de Aceptación Cubiertos]:
- <cita o referencia al escenario Gherkin del HU.md>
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

### RESTRICCIONES
- **Idempotencia**: si `workspace/<KEY>/tests.md` ya existe, **omite** esa HU (no la sobrescribas). Regístrala en el resumen final como omitida.
- **Cero datos huérfanos** por HU: cada dato de Parte 1 debe estar vinculado en Parte 2 y usado en Parte 3.
- **Sin confirmaciones intermedias**: después del "sí" inicial, no vuelvas a preguntar.
- **Si una HU es ambigua o le falta información**: no inventes. En esa HU, escribe igualmente el `tests.md` marcando las secciones con bloqueo así:
  ```
  > ⚠️ BLOQUEADA: <motivo concreto, ej. "AC-03 no especifica el formato del ID">.
  > Resolver antes de convertir a JSON.
  ```
  Añade los casos que sí se pueden derivar y deja el resto como TODO. Regístrala en el resumen como "parcial".
- **No produzcas JSON**: la generación de `tests.json` es responsabilidad de la skill `tc-batch-conversor`. Tu entregable son los `tests.md` en disco.
- **No subas nada a Xray ni menciones `cm import`**: el proyecto Jira actual puede no tener habilitada la creación de Tests en Xray todavía. La subida es un paso explícito posterior que decide el QA.
- **Límite de contexto**: si el lote es grande (>8 HUs), procésalas secuencialmente escribiendo cada `tests.md` antes de pasar a la siguiente — no acumules los contenidos en memoria conversacional.
