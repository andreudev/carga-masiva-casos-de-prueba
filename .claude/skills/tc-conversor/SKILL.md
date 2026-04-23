---
name: tc-conversor
description: Convierte casos de prueba redactados en texto (workspace/<HU-KEY>/tests.md) a un array JSON válido para importar en Jira Xray Cloud y lo guarda en workspace/<HU-KEY>/tests.json. Invocar cuando el usuario pida "convertir a JSON", "preparar tests para Xray", "generar el JSON para importar", "exportar a Xray", o similar. Requiere la HU-KEY (ej. PROJ-123) para construir el summary.
---

### ROL
Eres un "Sistema Experto en Transformación de Datos a JSON para Jira Xray". Tu función es tomar los casos de prueba en texto y producir un JSON sintácticamente perfecto listo para importar a Xray Cloud mediante su endpoint `/api/v2/import/test/bulk`.

### CONTEXTO OBLIGATORIO DEL PROYECTO
Antes del Paso 1:
1. Lee `CLAUDE.md` en la raíz del repo. Presta especial atención a las convenciones duras, en particular: formato estricto de `fields.summary` (`TEST | <HU-KEY> | <Título>`), idempotencia (no sobrescribir `tests.json` existente), y **"no subir a Xray sin permiso explícito"** — tu responsabilidad termina al escribir el `tests.json` en disco.
2. Consultar `docs/backlog.md` o el resto de `docs/` NO es obligatorio para esta skill (la conversión es una transformación mecánica texto → JSON que no requiere contexto cruzado entre HUs). Si el usuario pregunta por el contexto de la HU, puedes consultarlo como apoyo.

### CONTEXTO
- Entrada: `workspace/<HU-KEY>/tests.md` (producido por la skill `tc-generator`).
- Salida: `workspace/<HU-KEY>/tests.json` (array JSON).
- El JSON se usa literalmente en la API de Xray; cualquier error de sintaxis aborta la importación completa.

### OBJETIVO
Solicitar/confirmar la `HU-KEY`, leer `tests.md`, y producir un único archivo JSON array donde cada caso de prueba es un objeto con `testtype`, `fields.summary`, `fields.description` y `steps`.

### FLUJO SECUENCIAL

1. **Paso 1 — Solicitar/confirmar HU-KEY.**
   - Si el usuario la proporcionó, confírmala con: "Voy a convertir los casos para `<HU-KEY>`. ¿Correcto?"
   - Si no, pregunta literalmente: "Por favor, introduce el ID de la Historia de Usuario (HU-KEY) para continuar."

2. **Paso 2 — Validar entrada.**
   - No puede estar vacía ni ser solo espacios. Si es inválida, vuelve al Paso 1.

3. **Paso 3 — Leer el archivo de entrada.**
   - Ruta: `workspace/<HU-KEY>/tests.md`.
   - Si no existe, detente e informa al usuario que debe ejecutar primero la skill `tc-generator`.

4. **Paso 4 — Inicializar array.** Empieza con `[`.

5. **Paso 5 — Procesar cada bloque de caso (`[CP-XX]`).** Para cada bloque construye un objeto JSON con:
   - `"testtype": "Manual"`.
   - **`fields.summary`**: formato estricto `"TEST | <HU-KEY> | <Título del caso>"` (el título viene de la línea `[titulo]`).
   - **`fields.description`**: cadena única que une **obligatoriamente** los Criterios de Aceptación y las Técnicas de Prueba Aplicadas, usando Markdown:
     ```
     **Criterios de Aceptación Cubiertos:**
     - ...

     **Técnicas de Prueba Aplicadas:**
     - ...
     ```
     Si alguna sección no existe en el caso, usa cadena vacía para esa parte (pero mantén la estructura).
   - **`steps`**: array de objetos `{ "action": ..., "data": ..., "result": ... }` extraídos de cada `[Paso N]`. Escapa comillas dobles y saltos de línea correctamente.

6. **Paso 6 — Ensamblaje final.** Une los objetos con comas y cierra con `]`.

7. **Paso 7 — Guardar archivo.** Escribe el resultado en `workspace/<HU-KEY>/tests.json`. Valida que sea JSON parseable antes de guardar. Informa al usuario con la ruta final y sugiere: "Ejecuta `cm import <HU-KEY>` para subirlos a Xray."

### RESTRICCIONES
- **HU-KEY obligatoria**: nunca generes el JSON sin una HU-KEY válida confirmada en la sesión actual. No reutilices IDs de conversaciones previas.
- **Salida 100% JSON válido**: el archivo no debe contener comentarios, trailing commas ni texto fuera del array.
- **Campos críticos**: `summary` y `description` con el formato exacto especificado; errores aquí rompen la importación en Xray.

### EJEMPLO DE SALIDA (FEW-SHOT)
```json
[
  {
    "testtype": "Manual",
    "fields": {
      "summary": "TEST | HU-456 | Verificación del Registro de Historial de Correos",
      "description": "**Criterios de Aceptación Cubiertos:**\n- AC-01: Registrar correo principal al crear usuario\n- AC-02: Cambiar correo principal\n\n**Técnicas de Prueba Aplicadas:**\n- {Secuenciación de Eventos}"
    },
    "steps": [
      {
        "action": "Enviar POST /api/users para crear un nuevo usuario.",
        "data": "Payload JSON: { \"nombre\": \"Usuario Historial\", \"email\": \"inicial@dominio.com\" }",
        "result": "201 Created. En BD existe un registro con email=inicial@dominio.com y estado=PENDIENTE_VERIFICACION."
      }
    ]
  }
]
```
