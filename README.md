# Carga-masiva

Herramienta CLI + skills de Claude Code para automatizar la creación masiva
de casos de prueba a partir de Historias de Usuario de Jira Cloud, con salida
lista para importar en Jira Xray Cloud.

**Un repo por proyecto Jira.** Este repositorio está dedicado a un único
proyecto de Jira. Para otro proyecto, clona este repo a un directorio nuevo
y ajusta su `.env` (ver sección _Instalación y configuración_).

---

## Qué hace

Pipeline end-to-end de casos de prueba:

1. **Descarga** HUs de Jira Cloud (metadata, descripción y adjuntos) vía la
   API REST v3.
2. **Genera** casos de prueba manuales detallados en texto estructurado a
   partir del contenido de cada HU, aplicando técnicas de testing
   (valores límite, particiones de equivalencia, tablas de decisión,
   transición de estados, etc.).
3. **Convierte** los casos a JSON en el formato de importación bulk que
   espera Xray Cloud.
4. **Importa** (opcional) los tests a Xray y los enlaza a su HU de origen.

La ejecución se puede hacer por HU individual o en lote sobre múltiples HUs
filtradas por JQL o lista explícita de keys. El flujo combina un CLI escrito
en Python (para las partes mecánicas: fetch, convert, import) con skills de
Claude Code (para las partes de análisis: redactar los tests a partir de la
descripción en lenguaje natural).

---

## Requisitos

- Python ≥ 3.10
- Credenciales de Jira Cloud (email + API token).
- Credenciales de Xray Cloud (client_id + client_secret) — solo necesarias
  para el paso de importación. El resto del flujo (fetch, generación,
  conversión) funciona sin ellas.
- Claude Code — necesario para las skills de generación y conversión
  asistidas por IA. El CLI por sí solo cubre fetch, conversión determinística
  y import.

---

## Instalación y configuración

```bash
git clone <repo>
cd Carga-masiva
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

cp .env.example .env
# Edita .env con tus credenciales:
#   JIRA_BASE_URL=https://tu-dominio.atlassian.net
#   JIRA_EMAIL=tu_email
#   JIRA_API_TOKEN=...
#   XRAY_CLIENT_ID=...        (opcional — solo para import)
#   XRAY_CLIENT_SECRET=...    (opcional — solo para import)

cm use <PROJECT_KEY>   # fija el proyecto activo
cm whoami              # verifica configuración
```

---

## Comandos del CLI

El paquete instala el comando `cm`. Comandos disponibles:

| Comando | Qué hace |
| --- | --- |
| `cm use <PROJECT>` | Fija el proyecto Jira activo (guardado en `.active_project`) |
| `cm whoami` | Muestra el proyecto activo y estado de credenciales (sin revelar secretos) |
| `cm backlog-sync [-p PROJECT] [--max N]` | Descarga/actualiza el índice del backlog del proyecto a `docs/backlog.md` |
| `cm workspace-index` | Regenera `docs/workspace-index.md` manualmente (se refresca automáticamente tras `fetch`, `fetch-batch`, `convert`, `convert-batch` e `import`) |
| `cm patterns-extract` | Destila `docs/patterns.md`: técnicas más usadas, estructura típica de CPs, convenciones del proyecto a partir de todos los `tests.md` (auto tras convert) |
| `cm session-note "<título>"` | Agrega entrada con timestamp al `docs/session-log.md` (bitácora acumulativa de decisiones y aprendizajes) |
| `cm fetch <HU-KEY> [--no-attachments]` | Descarga una HU + adjuntos `.md/.pdf/.txt` a `workspace/<HU-KEY>/` |
| `cm fetch-batch --jql '…'` o `--keys K1,K2` | Descarga múltiples HUs. `--pending` filtra las que no tienen Tests enlazados |
| `cm pending` | Lista HUs del workspace con `HU.md` pero sin `tests.md` |
| `cm convert <HU-KEY> [--force]` | Convierte `tests.md` → `tests.json` (formato Xray Cloud) |
| `cm convert-batch [--keys K1,K2] [--force]` | Convierte en lote todos los `tests.md` pendientes |
| `cm import <HU-KEY> [--file F] [--no-link]` | Sube `tests.json` a Xray Cloud y enlaza los tests creados a la HU |

**Resolución del proyecto activo** (prioridad descendente): flag `--project` →
prefijo de la HU-KEY (ej. `PROJ-123` → `PROJ`) → `.active_project` →
variable de entorno `JIRA_PROJECT_KEY`.

**Filtrado por adjuntos:** `cm fetch` y `cm fetch-batch` descargan únicamente
archivos `.md`, `.pdf` y `.txt` que acompañen la HU, saltando imágenes,
documentos de oficina y otros binarios. Usa `--no-attachments` si no los
quieres.

---

## Skills de Claude Code

Las skills viven en `.claude/skills/` y se invocan con `/<nombre>` desde
Claude Code. Cinco skills disponibles:

| Skill | Uso |
| --- | --- |
| `tc-generator` | Generación **interactiva** por fases de una sola HU. Stepper con confirmaciones entre cada fase (análisis, datos, matriz, redacción por lotes de 2) |
| `tc-batch-generator` | Generación en **volumen serial**. Procesa todas las HUs pendientes del workspace sin stepper. Idempotente |
| `tc-batch-generator-parallel` | Variante **paralela**: un director despacha olas de 5-8 subagentes concurrentes, uno por HU. Trade-off: ~1.5-2× más tokens a cambio de ~4-5× menos tiempo de wall-clock |
| `tc-conversor` | Conversión interactiva `tests.md` → `tests.json` para una HU (confirma la HU-KEY antes de emitir el JSON) |
| `tc-batch-conversor` | Conversión en lote. Equivalente funcional a `cm convert-batch` del CLI, pero dirigida por Claude |

Las skills de **generación** leen al inicio TODO el contexto del proyecto para
tener visibilidad cruzada entre HUs (dependencias, épicas, sprints, decisiones
previas):

- `CLAUDE.md` — convenciones del proyecto y glosario del dominio.
- `docs/backlog.md` — índice del backlog de Jira, generado por `cm backlog-sync`.
- `docs/workspace-index.md` — índice del trabajo local, generado por `cm workspace-index`.
- Cualquier otro archivo `.md`, `.pdf` o `.txt` dentro de `docs/` — contexto
  manual que el usuario haya adjuntado: notas por HU (ej. `docs/<HU-KEY>-notas.md`),
  glosarios propios, decisiones de producto, PDFs de arquitectura, specs
  externas, referencias cruzadas.
- **Precedente del workspace** — las HUs ya procesadas (con `tests.md` escrito)
  funcionan como guía de estilo, técnicas y formato para las nuevas. Las skills
  identifican hermanas por épica/módulo y consultan 1-2 como referencia. Este
  contexto crece naturalmente con cada pasada: a más HUs procesadas, más
  robusto el estándar compartido.

**`docs/` es la carpeta unificada de contexto del proyecto**. Todo archivo que
metas ahí se considera parte del contexto permanente que las skills leerán al
analizar una HU.

Las skills de **conversión** son transformaciones mecánicas y no requieren el
backlog ni `docs/`; para volumen puro conviene usar `cm convert-batch` del CLI
(procesa 100+ tests en <1 segundo sin consumo de tokens de IA).

---

## Flujos típicos

### HU individual (interactivo)

```bash
cm fetch PROJ-123
```

En Claude Code:
```
/tc-generator     # stepper para workspace/PROJ-123/tests.md
/tc-conversor     # → workspace/PROJ-123/tests.json
```

```bash
cm import PROJ-123   # (opcional) sube a Xray
```

### Lote por sprint (volumen)

```bash
cm backlog-sync                                          # refresca docs/backlog.md
cm fetch-batch --jql 'project = PROJ AND sprint = <ID> ORDER BY key ASC'
cm pending                                               # qué quedó sin tests.md
```

En Claude Code:
```
/tc-batch-generator-parallel     # recomendado si hay >8 HUs pendientes
# o bien
/tc-batch-generator              # serial con visibilidad en vivo
```

```bash
cm convert-batch                 # JSON listo para todas (sin IA, instantáneo)
# cuando se autorice:
# cm import PROJ-X                (por HU, una a una)
```

### Solo las HUs que aún no tienen tests enlazados

```bash
cm fetch-batch --jql 'project = PROJ AND type = Story' --pending
```

El flag `--pending` filtra en el cliente cualquier HU que ya tenga al menos
un issuelink de tipo Test (optimización: no se descargan HUs que ya están
cubiertas).

---

## Estructura del proyecto

```
Carga-masiva/
├── CLAUDE.md                ← guía auto-cargada por Claude Code en cada sesión
├── README.md                ← este archivo
├── docs/                    ← TODO el contexto del proyecto
│   ├── backlog.md           ← índice del backlog de Jira (cm backlog-sync)
│   ├── workspace-index.md   ← índice del trabajo local (cm workspace-index)
│   └── <cualquier>.{md,pdf,txt}
│                            ← contexto manual: notas por HU, glosarios,
│                              decisiones, specs, arquitectura
├── workspace/               ← un directorio por HU descargada (gitignored)
│   └── <HU-KEY>/
│       ├── HU.md            ← descripción de la HU en markdown
│       ├── tests.md         ← casos de prueba generados
│       ├── tests.json       ← JSON para Xray Cloud
│       ├── import_result.json  ← resultado del último cm import (si corrió)
│       └── <adjunto>.{md,pdf,txt}
├── src/carga_masiva/
│   ├── cli.py               ← entry point Typer (comando cm)
│   ├── jira_client.py       ← cliente Jira v3: issues, attachments, backlog sync
│   ├── xray_client.py       ← cliente Xray Cloud: auth, bulk import, link via Jira
│   ├── conversor.py         ← parser tests.md → tests.json
│   ├── backlog.py           ← renderizado del backlog a markdown
│   └── workspace_index.py   ← renderizado del índice del workspace
├── .claude/skills/
│   ├── tc-generator/SKILL.md
│   ├── tc-batch-generator/SKILL.md
│   ├── tc-batch-generator-parallel/SKILL.md
│   ├── tc-conversor/SKILL.md
│   └── tc-batch-conversor/SKILL.md
├── pyproject.toml
├── .env.example
└── .gitignore
```

---

## Formato de los artefactos

### `workspace/<HU-KEY>/tests.md`

Documento markdown con tres partes:
- **PARTE 1** — Análisis de técnicas y datos de prueba (tablas).
- **PARTE 2** — Matriz de trazabilidad (criterio de aceptación ↔ caso ↔ dato).
- **PARTE 3** — Casos de prueba detallados, uno por bloque `[CP-XX]`.

Formato de cada caso:

```
[CP-XX]
[titulo]: ...
[Criterios de Aceptación Cubiertos]:
- ...
[Técnicas de Prueba Aplicadas]:
- ...
[Datos de Prueba]: ...
[Paso 1]:
[Accion]: ...
[Datos]: ...
[Resultado Esperado]: ...
[Paso 2]:
...
```

### `workspace/<HU-KEY>/tests.json`

Array JSON listo para el endpoint `POST /api/v2/import/test/bulk` de
Xray Cloud:

```json
[
  {
    "testtype": "Manual",
    "fields": {
      "summary": "TEST | <HU-KEY> | <Título del caso>",
      "description": "**Criterios de Aceptación Cubiertos:**\n- ...\n\n**Técnicas de Prueba Aplicadas:**\n- ..."
    },
    "steps": [
      { "action": "...", "data": "...", "result": "..." }
    ]
  }
]
```

### `docs/backlog.md`

Índice ligero del backlog del proyecto con una entrada por HU (tipo,
estado, sprint, épica, labels, issuelinks) más dos agrupaciones (por épica y
por sprint). Generado por `cm backlog-sync` consultando
`POST /rest/api/3/search/jql`. No incluye descripciones completas — solo el
mapa de relaciones entre HUs — por lo que escala a proyectos con cientos de
HUs sin problema de tamaño.

---

## Características clave

- **Idempotencia en lote**: `tests.md` y `tests.json` existentes no se
  sobrescriben salvo con `--force` explícito. Las HUs ya procesadas se
  omiten automáticamente.
- **Adjuntos filtrados**: el fetch descarga solo `.md`, `.pdf` y `.txt`,
  saltando imágenes y binarios. Si `HU.md` viene vacío pero hay un adjunto
  con la spec real, se detecta y se usa como fuente.
- **Multi-proyecto**: el CLI nunca asume un único proyecto. Cada comando
  resuelve el proyecto por flag → prefijo de key → archivo local → env var.
- **Paralelismo opcional**: la skill `tc-batch-generator-parallel` dispara
  subagentes concurrentes para lotes grandes. Trade-off documentado de
  tokens vs tiempo.
- **Parser determinístico**: la conversión `tests.md → tests.json` usa un
  parser Python puro (sin IA) con validación `json.loads` antes de
  escribir. Procesa cientos de tests en <1 segundo.
- **Sin configuración embebida**: URLs, credenciales e IDs de proyecto
  viven solo en `.env` y en los parámetros de invocación; no hay valores
  hardcodeados en el código.

---

## Decisiones de diseño

- **Separación CLI vs skills**: las operaciones deterministas (descarga,
  transformación, subida) viven en el CLI Python. Las operaciones que
  requieren razonamiento en lenguaje natural (redactar tests a partir de
  la descripción de una HU) viven como skills de Claude Code. Esta
  separación permite usar el CLI desde scripts, CI o un cron, y reservar
  el uso de IA solo donde aporta valor.
- **Workspace por HU**: cada HU tiene su propio directorio `workspace/<KEY>/`
  que contiene HU.md, adjuntos, tests.md, tests.json y opcionalmente el
  resultado del import. Esto permite trabajar varias HUs en paralelo sin
  colisión y mantener historia por HU sin una base de datos.
- **Backlog como índice, no como caché**: `docs/backlog.md` solo tiene
  metadata (títulos, estados, links). No duplica las descripciones
  completas — esas se descargan on-demand con `cm fetch` al workspace.
  Esto mantiene el índice manejable y evita sincronizaciones pesadas.
- **Idempotencia como default**: los lotes son seguros de re-ejecutar.
  Para forzar regeneración hay que pedirlo explícitamente. Esto permite
  correr el mismo comando varias veces mientras se desarrolla sin miedo
  a sobrescribir trabajo bueno.

---

## Deuda conocida

- El backlog sync asume customfields `customfield_10020` (sprint) y
  `customfield_10014` (epic link) de Atlassian Cloud por defecto, con
  fallback heurístico para sprint. En instancias antiguas o con IDs
  personalizados hay que ajustar `src/carga_masiva/backlog.py`.
- `cm import` usa issue type `"Test"` y link type `"Tests"` de Xray. En
  instancias donde se use otro nombre, ajustar en `xray_client.py`.
- El parser de `tests.md → tests.json` asume el formato exacto producido
  por las skills `tc-*-generator`. Si las skills cambian el formato, el
  conversor debe actualizarse en paralelo.
- Los adjuntos se descargan sin límite de tamaño. Un adjunto muy grande
  (ej. dump de BD en txt) podría consumir espacio inesperado.

---

## Referencias de API

- [Jira Cloud REST API v3 — search/jql](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/)
- [Jira Cloud REST API v3 — issue + attachments](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/)
- [Xray Cloud REST API — import tests bulk](https://docs.getxray.app/display/XRAYCLOUD/Import+Tests+-+REST+v2)
