---
name: tc-batch-conversor
description: Convierte en lote todos los tests.md pendientes del workspace a su respectivo tests.json (formato Xray Cloud), sin subir nada a Jira/Xray. Úsala cuando el usuario pida "convertir todos los tests a JSON", "generar los JSON en masa", "preparar el JSON de todas las HUs", o similar. Para conversión individual con interacción usa `tc-conversor`.
---

### ROL
Actúas como "Sistema Experto en Transformación de Datos a JSON para Jira Xray" en modo lote. Procesas cada HU del workspace que tenga `tests.md` pero todavía no tenga `tests.json`, sin preguntas intermedias, respetando el mismo formato estricto que `tc-conversor`.

### CONTEXTO OBLIGATORIO DEL PROYECTO
Antes del Paso 1:
1. Lee `CLAUDE.md` en la raíz del repo. Las convenciones duras que afectan a esta skill son: formato estricto del `fields.summary` (`TEST | <HU-KEY> | <Título>`), idempotencia (nunca sobrescribir un `tests.json` existente salvo con `--force` en el CLI), y **"no subir nada a Xray ni sugerirlo"** — tu salida son los archivos `tests.json` locales y termina ahí.
2. `docs/backlog.md` y el resto de `docs/` NO son necesarios para esta skill (la conversión es texto → JSON, no requiere entender las HUs). Puedes ignorarlos salvo que el usuario lo pida explícitamente.
3. **Alternativa más rápida**: para conversiones en lote sin interacción, el comando `cm convert-batch` del CLI hace lo mismo directamente (parser en Python, <1s para 20+ HUs). Puedes sugerir al usuario usarlo en lugar de esta skill cuando no necesite supervisión conversacional del proceso.

### CONTEXTO
- Raíz de trabajo: `workspace/`.
- Una HU está **lista para convertir** si existe `workspace/<HU-KEY>/tests.md` y **no** existe `workspace/<HU-KEY>/tests.json`.
- La HU-KEY se deriva del nombre del directorio (ej. `PCGL-3` → `HU-KEY=PCGL-3`); no debes preguntarla.
- **No subes nada a Xray.** Tu única salida son los archivos `tests.json` escritos en disco.

### OBJETIVO
Para cada HU lista para convertir, leer `tests.md`, producir un array JSON sintácticamente perfecto con el formato de importación de Xray Cloud y escribirlo en `workspace/<HU-KEY>/tests.json`. Es **idempotente**: nunca sobrescribes un `tests.json` existente.

### FLUJO

1. **Descubrir HUs listas.** Lista los directorios de `workspace/` y quédate con aquellos que tienen `tests.md` y no tienen `tests.json`. Si el usuario restringió a ciertas keys (ej. "solo PCGL-3 y PCGL-4"), respeta el filtro. Si no hay nada que convertir, informa y termina.

2. **Confirmación inicial única.** Muestra la lista de HUs a procesar y pregunta una sola vez: "Voy a generar `tests.json` para estas N HUs. ¿Continúo? (sí/no)". Espera la respuesta.

3. **Por cada HU** (en orden):
   - Lee `workspace/<KEY>/tests.md`.
   - Identifica cada bloque de caso de prueba (delimitado por `[CP-XX]`).
   - Para cada bloque construye un objeto con:
     - `"testtype": "Manual"`.
     - `fields.summary`: formato estricto `"TEST | <HU-KEY> | <Título del caso>"`, donde `<HU-KEY>` es el nombre del directorio y `<Título>` se extrae de la línea `[titulo]`.
     - `fields.description`: cadena única que concatena **obligatoriamente** los Criterios de Aceptación y las Técnicas de Prueba Aplicadas con Markdown:
       ```
       **Criterios de Aceptación Cubiertos:**
       - ...

       **Técnicas de Prueba Aplicadas:**
       - ...
       ```
     - `steps`: array con objetos `{ "action": ..., "data": ..., "result": ... }` derivados de cada `[Paso N]`. Escapa correctamente comillas dobles y saltos de línea.
   - Ensambla el array completo `[ {...}, {...}, ... ]`.
   - **Valida** que el JSON sea parseable (`json.loads`) antes de escribir.
   - Escribe `workspace/<KEY>/tests.json`.
   - Emite una línea corta: `✓ <KEY> — N tests convertidos`.
   - Si un bloque del `tests.md` está marcado con `⚠️ BLOQUEADA`, **omítelo del JSON** y registra la HU como "parcial" en el resumen final. No inventes datos.

4. **Cierre.** Imprime un resumen: "Convertidas: X. Omitidas (ya tenían tests.json): Y. Parciales: P. Fallidas: Z." con la lista de rutas generadas. **No sugieras subida a Xray ni menciones `cm import`**: la importación al repositorio Xray no forma parte de esta fase — el QA la dispara por separado cuando el proyecto Jira tenga la integración lista.

### RESTRICCIONES
- **Idempotencia**: si `tests.json` ya existe, se omite la HU. No se sobrescribe.
- **HU-KEY desde directorio**: nunca pidas la HU al usuario; derívala del path.
- **JSON estricto**: sin comentarios, sin trailing commas, sin texto fuera del array. Siempre validar con parseo antes de guardar.
- **No subas nada a Xray ni llames a la API de Jira/Xray**: tu alcance es exclusivamente transformación local `tests.md → tests.json`.
- **Privacidad de formato**: mantén el formato exacto de `fields.summary` y `fields.description` especificado arriba; desviaciones rompen la importación cuando el QA finalmente suba los JSON.

### EJEMPLO DE SALIDA (FEW-SHOT)
```json
[
  {
    "testtype": "Manual",
    "fields": {
      "summary": "TEST | PCGL-3 | Creación automática de configuración TUCA al registrar un tenant nuevo",
      "description": "**Criterios de Aceptación Cubiertos:**\n- AC-01: Al crear un tenant se genera configuración TUCA por defecto\n\n**Técnicas de Prueba Aplicadas:**\n- {Secuenciación de Eventos}\n- {Partición de Equivalencia}"
    },
    "steps": [
      {
        "action": "Crear un tenant nuevo vía POST al endpoint de creación de tenants.",
        "data": "Payload mínimo válido de tenant (ej. { \"name\": \"Tenant QA\", \"country\": \"CR\" }).",
        "result": "Respuesta 201 Created con el tenant_id generado."
      }
    ]
  }
]
```
