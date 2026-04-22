# CLAUDE.md — Guía de trabajo del proyecto

Este archivo se carga automáticamente en cada sesión de Claude Code. Descríbe el
proyecto, el flujo de trabajo y las convenciones que debes respetar en toda
interacción con este repo.

---

## Qué es este proyecto

Herramienta CLI + skills de Claude Code para **generación y carga masiva de
casos de prueba** a partir de Historias de Usuario de Jira, con destino final
Jira Xray Cloud.

**Un repo = un proyecto Jira.** Este directorio está dedicado a un único
proyecto de Jira (definido en `.env` vía `JIRA_PROJECT_KEY`, con override
posible vía `cm use <PROJECT>` o `--project`). Si necesitas soportar otro
proyecto, clona el repo a un directorio nuevo y ajusta su `.env`.

**Flujo end-to-end:**

```
Jira (HU + adjuntos)
     │  cm fetch / cm fetch-batch
     ▼
workspace/<HU-KEY>/HU.md (+ .pdf/.md/.txt adjuntos)
     │  /tc-generator (interactivo) o /tc-batch-generator (volumen)
     ▼
workspace/<HU-KEY>/tests.md   ← casos de prueba en texto estructurado
     │  /tc-conversor o /tc-batch-conversor o  cm convert / cm convert-batch
     ▼
workspace/<HU-KEY>/tests.json  ← formato listo para Xray Cloud
     │  cm import   (solo cuando el proyecto Jira tenga Xray habilitado)
     ▼
Jira Xray (tests + enlace a la HU)
```

---

## Fuentes de verdad del contexto del proyecto

Antes de ejecutar cualquier tarea que opere sobre HUs, **consulta en este orden**:

1. **Este archivo (`CLAUDE.md`)**: convenciones duras, restricciones operativas
   y glosario del dominio del proyecto.
2. **Carpeta `docs/` completa**: TODO archivo `.md`, `.pdf` o `.txt` dentro de
   `docs/` es contexto del proyecto. Incluye:
   - **`docs/backlog.md`** — índice ligero del backlog de Jira (key, título,
     tipo, estado, sprint, épica, labels, issuelinks). Se genera/actualiza con
     `cm backlog-sync`.
   - **`docs/workspace-index.md`** — resumen del trabajo local: qué HUs están
     descargadas, cuáles ya tienen tests.md (con número de CPs), cuáles tienen
     tests.json. Se genera/actualiza con `cm workspace-index` (y automático
     tras `fetch`, `convert`, `import`).
   - **`docs/patterns.md`** — destilado estadístico de patrones del proyecto
     extraído de todos los `tests.md`: técnicas más usadas, estructura típica
     de CPs, convenciones de nomenclatura, vocabulario recurrente. Úsalo como
     contexto condensado antes de leer precedente completo. Se genera con
     `cm patterns-extract` (y automático tras convert).
   - **`docs/session-log.md`** — bitácora acumulativa de decisiones no
     triviales, excepciones y aprendizajes. Crece sesión a sesión. Las skills
     de generación añaden una entrada al terminar su flujo; el usuario puede
     añadir notas con `cm session-note "<título>"`. Léelo al inicio de
     sesiones nuevas para rescatar contexto de reasoning que se perdió.
   - **Cualquier otro documento** que el usuario haya adjuntado manualmente:
     notas por HU (ej. `docs/<HU-KEY>-notas.md`), glosarios propios, decisiones
     de producto, PDFs de arquitectura, specs externas, referencias cruzadas.
   Lista los archivos con `Glob docs/**/*.{md,pdf,txt}` al inicio de cualquier
   tarea de generación y léelos si son relevantes para la HU activa.
3. **HU descargada en detalle**: `workspace/<HU-KEY>/HU.md` con la descripción
   completa proveniente de Jira, más adjuntos `.md`/`.pdf`/`.txt` en el mismo
   directorio (descargados automáticamente por `cm fetch`).
4. **Workspace acumulado — HUs hermanas ya procesadas** (contexto que crece con
   el tiempo): otras HUs del workspace que ya tienen `tests.md` escrito
   funcionan como **precedente consultable**. Para la HU activa, identifica
   hermanas por épica/sprint/issuelinks desde el backlog; si alguna tiene
   `tests.md`, léelo como referencia del estilo, técnicas, formato de datos y
   decisiones del QA para el proyecto. NO las copies — úsalas como guía de
   coherencia. Este contexto crece naturalmente con cada nueva pasada: a más
   HUs procesadas, más precedente disponible.

Si `docs/backlog.md` está desactualizado o ausente, solicita al usuario
ejecutar `cm backlog-sync` antes de continuar con tareas de volumen.
`docs/workspace-index.md` se refresca **automáticamente** después de cada
`cm fetch` / `cm fetch-batch` / `cm convert` / `cm convert-batch` /
`cm import` — así que suele estar al día sin que tengas que acordarte. Si
aun así ves inconsistencias, `cm workspace-index` lo regenera a mano.

---

## Estructura del repo

```
Carga-masiva/
├── CLAUDE.md                    ← este archivo
├── docs/                        ← TODO el contexto del proyecto
│   ├── backlog.md               ← índice del backlog de Jira (cm backlog-sync)
│   └── <cualquier otro>.md|.pdf|.txt
│                                ← material manual: notas por HU, glosarios,
│                                  decisiones, specs externas, arquitectura
├── workspace/                   ← un directorio por HU descargada (gitignored)
│   └── <HU-KEY>/
│       ├── HU.md
│       ├── tests.md             ← producido por tc-generator / tc-batch-generator
│       ├── tests.json           ← producido por tc-conversor / tc-batch-conversor / cm convert
│       └── <nombre-adjunto>.md|.pdf|.txt
├── src/carga_masiva/            ← paquete Python del CLI
│   ├── cli.py                   ← entrada Typer (comando `cm`)
│   ├── jira_client.py           ← fetch de HUs y adjuntos, backlog sync
│   ├── xray_client.py           ← auth + bulk import Xray Cloud
│   ├── conversor.py             ← parser tests.md → tests.json
│   └── backlog.py               ← renderizado del backlog a markdown
├── .claude/skills/              ← skills disponibles
│   ├── tc-generator/SKILL.md
│   ├── tc-batch-generator/SKILL.md
│   ├── tc-batch-generator-parallel/SKILL.md
│   ├── tc-conversor/SKILL.md
│   └── tc-batch-conversor/SKILL.md
├── pyproject.toml
└── .env.example
```

---

## Comandos del CLI (`cm`)

| Comando | Qué hace |
| --- | --- |
| `cm whoami` | Muestra el proyecto activo y si las credenciales están configuradas. |
| `cm use <PROJECT>` | Fija el proyecto Jira activo (guardado en `.active_project`). |
| `cm backlog-sync [-p PROJECT]` | Sincroniza `docs/backlog.md` con la lista actualizada de HUs del proyecto. |
| `cm workspace-index` | Genera `docs/workspace-index.md` con el estado del trabajo local (HUs descargadas, tests.md, tests.json, imports). Se refresca automático tras fetch/convert/import. |
| `cm patterns-extract` | Destila `docs/patterns.md` con técnicas, estructura y convenciones extraídas de todos los `tests.md`. Se refresca automático tras convert. |
| `cm session-note "<título>" [--body "..."]` | Agrega entrada a `docs/session-log.md` con timestamp UTC. Si omites `--body` pide entrada multilínea por stdin (Ctrl-D termina). |
| `cm fetch <HU-KEY>` | Descarga una HU (HU.md + adjuntos `.md/.pdf/.txt`) a `workspace/<HU-KEY>/`. |
| `cm fetch-batch --jql '…'` o `--keys …` | Descarga múltiples HUs. `--pending` filtra las que no tienen Tests enlazados. |
| `cm pending` | Lista HUs del workspace con `HU.md` pero sin `tests.md`. |
| `cm convert <HU-KEY>` | Convierte `tests.md` → `tests.json`. `--force` sobrescribe. |
| `cm convert-batch` | Convierte todos los pendientes. `--keys` restringe; `--force` sobrescribe. |
| `cm import <HU-KEY>` | **No usar sin autorización explícita**: sube `tests.json` a Xray y enlaza a la HU. |

**Selección del proyecto** (este repo está dedicado a un único proyecto; la multi-proyecto funciona como override puntual):

1. Fuente principal: `JIRA_PROJECT_KEY` en `.env`.
2. Override persistente: `cm use <PROJECT>` guarda el proyecto en `.active_project` y sobreescribe el `.env` hasta el siguiente `cm use`.
3. Override por comando: flag `--project` / `-p`.
4. Inferencia: prefijo de la HU-KEY (ej. `PCGL-123` → `PCGL`).

Para trabajar con otro proyecto Jira distinto al del repo, clona el repo a un directorio nuevo y ajusta su `.env`.

---

## Skills disponibles

| Skill | Cuándo usarla |
| --- | --- |
| `tc-generator` | Redacción interactiva fase-por-fase para **una sola** HU. Ideal para HUs críticas o ambiguas, o cuando el QA quiere revisión paso a paso. |
| `tc-batch-generator` | Redacción en volumen sobre todas las HUs pendientes del workspace. Sin stepper. Idempotente. |
| `tc-conversor` | Conversión interactiva de un `tests.md` a `tests.json` (incluye confirmación de HU-KEY). |
| `tc-batch-conversor` | Conversión en volumen (equivalente funcional a `cm convert-batch`, pero dirigida por Claude). |

**Regla para las skills:** antes de generar tests para una HU, las skills deben
(1) leer `docs/backlog.md` para identificar HUs relacionadas por épica o por
issuelinks, y (2) listar con Glob el resto de `docs/**/*.{md,pdf,txt}` y leer
los que resulten relevantes para la HU activa (ej. una nota con `<HU-KEY>` en
su nombre, un glosario del módulo, una spec externa). Si alguna HU relacionada
es crítica (aporta contratos, modelos de datos o reglas compartidas),
descargarla con `cm fetch` cuando no esté ya en `workspace/` y leerla como
contexto adicional.

---

## Convenciones duras (no negociables)

1. **No subas nada a Xray sin permiso explícito del usuario.** `cm import` solo
   se corre cuando el QA lo indica. El proyecto puede tener momentáneamente
   deshabilitada la creación de Tests en Xray — no asumas lo contrario.
2. **Idempotencia en lote**: nunca sobrescribas `tests.md` ni `tests.json`
   existentes sin el flag explícito `--force`. Si una HU ya está procesada,
   se omite en el lote.
3. **Las HUs pueden traer la especificación en adjuntos**. Si `HU.md` está
   vacío o pobre, busca archivos `.md/.pdf/.txt` hermanos antes de declarar la
   HU como "bloqueada". El fetch los descarga automáticamente.
4. **Multi-proyecto real**: nunca asumas un único proyecto. Si el usuario
   trabaja con varios (`PCGL`, otro), cada comando debe respetar la resolución
   de proyecto descrita arriba. No mezcles datos entre proyectos.
5. **No inventes criterios de aceptación**. Si un CP necesita un dato o
   comportamiento que no está en la HU ni en sus adjuntos, márcalo como
   `⚠️ BLOQUEADA` con motivo concreto y deja TODO. No rellenes con suposiciones.
6. **Privacidad**: las credenciales Jira/Xray viven solo en `.env` y nunca en
   logs, comentarios ni commits. Si las ves en un archivo que no es `.env`,
   alerta al usuario.
7. **Escribe "organización" en mensajes UX**, nunca "tenant" (regla del cliente
   PreCredit).
8. **Xray Cloud API bulk import es asíncrono**: se dispara `/api/v2/import/test/bulk`
   y se hace polling hasta que el job complete. No asumas éxito inmediato.

---

## Glosario del dominio (PreCredit)

- **HU**: Historia de Usuario en Jira (issuetype `Historia` o `Story`). Contiene
  módulo, épica, criterios de aceptación (en formato Gherkin dentro de la
  descripción) y flujos.
- **Buró**: proveedor externo de datos crediticios (TUCA, INFORNET, TransUnion).
- **Sandbox vs producción**: ambientes de consulta a burós. Cada tenant puede
  tener credenciales propias o usar las de PreCredit.
- **Motor DSL**: lenguaje específico de dominio para reglas de precalificación.
  Las expresiones se construyen en el editor visual con chips.
- **Nodo de Conexiones**: nodo del flujo que declara qué burós se invocan; un
  buró no configurado en él no está disponible en el editor DSL.
- **Scoring / Scorecard**: cálculo numérico de riesgo. Modo sin ponderar (suma
  independiente) vs modo ponderado (scorecard compuesto).
- **GRIS vs VERDE/ROJO**: estado indeterminado de un nodo cuando una función
  del motor lanza un `null por error`. Ejecuta la acción configurada para GRIS.

---

## Dónde persistir aprendizajes

- **Descubrimientos no derivables del código** (preferencias del usuario,
  decisiones históricas, advertencias) → auto-memoria en
  `~/.claude/projects/-home-andreudev-Work-Carga-masiva/memory/`.
- **Convenciones operativas permanentes del proyecto** → este `CLAUDE.md`.
- **Arquitectura del código** → al código mismo; no duplicar aquí lo que se
  deduce leyendo `src/`.
