from __future__ import annotations

import json
import os
from pathlib import Path

import typer
from dotenv import load_dotenv

from .backlog import summarize_issues, write_backlog
from .conversor import convert_hu_dir
from .jira_client import JiraClient, has_linked_tests, issue_to_markdown
from .patterns import write_patterns
from .session_log import append_entry as append_session_entry
from .workspace_index import write_index
from .xray_client import JiraLinker, XrayClient

load_dotenv()

app = typer.Typer(help="Carga masiva de casos de prueba: Jira HU → TCs → Xray Cloud")

WORKSPACE = Path("workspace")
ACTIVE_FILE = Path(".active_project")


def _auto_refresh_index() -> None:
    """Regenera docs/workspace-index.md y docs/patterns.md después de operaciones
    que cambian el workspace. Silencioso: si falla, no rompe el comando principal."""
    try:
        out_idx, _ = write_index()
        typer.echo(f"  (docs/workspace-index.md actualizado)")
    except Exception as e:
        typer.echo(f"  (aviso: no se pudo actualizar workspace-index: {e})", err=True)
    try:
        write_patterns()
        typer.echo(f"  (docs/patterns.md actualizado)")
    except Exception as e:
        typer.echo(f"  (aviso: no se pudo actualizar patterns: {e})", err=True)


def _hu_title_from_md(hu_dir: Path) -> str | None:
    md = hu_dir / "HU.md"
    if not md.exists():
        return None
    lines = md.read_text().splitlines()
    if not lines:
        return None
    first = lines[0].lstrip("#").strip()
    if " — " in first:
        return first.split(" — ", 1)[1].strip()
    return first or None


def _execution_issuetype() -> str:
    return os.environ.get("XRAY_EXECUTION_ISSUETYPE", "Test Execution")


def _create_execution(
    hu_key: str,
    project_key: str,
    test_keys: list[str],
    test_ids: list[str],
    hu_dir: Path,
) -> dict:
    """Crea un Test Execution en Jira con summary 'Ejecución | <HU> | <título>' y le añade los tests vía Xray GraphQL."""
    title = _hu_title_from_md(hu_dir) or hu_key
    summary = f"Ejecución | {hu_key} | {title}"
    linker = JiraLinker()
    link_warning: str | None = None
    try:
        te = linker.create_issue(project_key, _execution_issuetype(), summary)
        te_key = te["key"]
        te_id = te["id"]
        try:
            linker.link_test_to_requirement(te_key, hu_key)
        except Exception as e:
            link_warning = f"TE creado pero no se pudo enlazar a {hu_key}: {e}"
    finally:
        linker.close()
    xray = XrayClient()
    try:
        gql = xray.add_tests_to_execution(te_id, test_ids)
    finally:
        xray.close()
    record = {
        "execution_key": te_key,
        "execution_id": te_id,
        "summary": summary,
        "linked_to": hu_key,
        "tests": test_keys,
        "test_ids": test_ids,
        "graphql_result": gql,
    }
    if link_warning:
        record["link_warning"] = link_warning
    (hu_dir / "execution_result.json").write_text(json.dumps(record, indent=2))
    return record


def _resolve_project(explicit: str | None, hu_key: str | None = None) -> str:
    if explicit:
        return explicit.upper()
    if hu_key and "-" in hu_key:
        return hu_key.split("-", 1)[0].upper()
    if ACTIVE_FILE.exists():
        return ACTIVE_FILE.read_text(encoding="utf-8").strip().upper()
    env = os.environ.get("JIRA_PROJECT_KEY")
    if env:
        return env.upper()
    raise typer.BadParameter(
        "No se pudo determinar el proyecto. Usa --project, define JIRA_PROJECT_KEY, "
        "o ejecuta `cm use <PROJECT_KEY>`."
    )


@app.command()
def use(project_key: str) -> None:
    """Fija el proyecto Jira/Xray activo para esta carpeta."""
    ACTIVE_FILE.write_text(project_key.upper(), encoding="utf-8")
    typer.echo(f"Proyecto activo: {project_key.upper()} (guardado en {ACTIVE_FILE})")


@app.command()
def whoami() -> None:
    """Muestra el proyecto activo y credenciales cargadas (sin revelar secretos)."""
    active = ACTIVE_FILE.read_text(encoding="utf-8").strip() if ACTIVE_FILE.exists() else "—"
    typer.echo(f"Proyecto activo: {active}")
    typer.echo(f"JIRA_BASE_URL:  {os.environ.get('JIRA_BASE_URL', '—')}")
    typer.echo(f"JIRA_EMAIL:     {os.environ.get('JIRA_EMAIL', '—')}")
    typer.echo(f"XRAY_CLIENT_ID: {'configurado' if os.environ.get('XRAY_CLIENT_ID') else '—'}")


@app.command()
def fetch(
    hu_key: str = typer.Argument(..., help="Key de la HU, ej. PCGL-123"),
    project: str | None = typer.Option(None, "--project", "-p", help="Override del proyecto"),
    no_attachments: bool = typer.Option(
        False, "--no-attachments", help="No descargar adjuntos .md/.pdf/.txt"
    ),
) -> None:
    """Descarga una HU desde Jira (HU.md + adjuntos .md/.pdf/.txt) a workspace/<HU-KEY>/."""
    project_key = _resolve_project(project, hu_key)
    inferred = hu_key.split("-", 1)[0].upper()
    if project_key != inferred:
        typer.echo(
            f"Advertencia: la HU {hu_key} pertenece a {inferred}, pero el proyecto activo es "
            f"{project_key}. Continúo con la HU tal cual.",
            err=True,
        )

    client = JiraClient()
    try:
        issue = client.get_issue(hu_key)
        out_dir = WORKSPACE / issue.key
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "HU.md").write_text(issue_to_markdown(issue), encoding="utf-8")
        typer.echo(f"HU guardada en {out_dir / 'HU.md'}")

        if not no_attachments and issue.attachments:
            saved, skipped = client.download_attachments(issue, out_dir)
            if saved:
                typer.echo(f"  Adjuntos descargados ({len(saved)}): {', '.join(saved)}")
            if skipped:
                typer.echo(f"  Adjuntos omitidos ({len(skipped)}): {', '.join(skipped)}")
    finally:
        client.close()
    _auto_refresh_index()


@app.command()
def pending() -> None:
    """Lista HUs del workspace con HU.md pero sin tests.md."""
    if not WORKSPACE.exists():
        typer.echo("No existe el directorio workspace/ aún.")
        return
    pending_hus: list[str] = []
    ready: list[str] = []
    for d in sorted(WORKSPACE.iterdir()):
        if not d.is_dir() or not (d / "HU.md").exists():
            continue
        if (d / "tests.md").exists():
            ready.append(d.name)
        else:
            pending_hus.append(d.name)
    typer.echo(f"Pendientes de generar tests.md ({len(pending_hus)}):")
    for k in pending_hus:
        typer.echo(f"  - {k}")
    if ready:
        typer.echo(f"\nYa con tests.md ({len(ready)}):")
        for k in ready:
            typer.echo(f"  ✓ {k}")


@app.command("fetch-batch")
def fetch_batch(
    jql: str | None = typer.Option(
        None, "--jql", help='JQL, ej. \'project = PCGL AND issuetype = Story AND status = "Ready for QA"\''
    ),
    keys: str | None = typer.Option(
        None, "--keys", help="Lista de HU-KEYs separadas por coma, ej. PCGL-1,PCGL-2,PCGL-3"
    ),
    pending: bool = typer.Option(
        False, "--pending", help="Solo HUs que aún no tienen Tests enlazados"
    ),
    project: str | None = typer.Option(None, "--project", "-p"),
    max_results: int = typer.Option(500, "--max", help="Tope de HUs a traer"),
    no_attachments: bool = typer.Option(
        False, "--no-attachments", help="No descargar adjuntos .md/.pdf/.txt"
    ),
) -> None:
    """Descarga múltiples HUs (HU.md + adjuntos .md/.pdf/.txt) a workspace/<KEY>/."""
    if not jql and not keys:
        raise typer.BadParameter("Debes especificar --jql o --keys.")

    key_list: list[str] = []
    client = JiraClient()
    try:
        if keys:
            key_list.extend(k.strip().upper() for k in keys.split(",") if k.strip())
        if jql:
            if project:
                proj = project.upper()
                if f"project = {proj}" not in jql.lower().replace('"', "").replace("'", ""):
                    jql = f"project = {proj} AND ({jql})"
            key_list.extend(client.search_keys(jql, max_results=max_results))

        key_list = list(dict.fromkeys(key_list))
        if not key_list:
            typer.echo("No se encontraron HUs con los criterios dados.")
            return

        typer.echo(f"Encontradas {len(key_list)} HU(s). Descargando...")
        fetched: list[str] = []
        skipped_issues: list[tuple[str, str]] = []
        total_attachments = 0

        for k in key_list:
            try:
                issue = client.get_issue(k)
            except Exception as e:
                skipped_issues.append((k, f"error al traer: {e}"))
                continue
            if pending and has_linked_tests(issue):
                skipped_issues.append((k, "ya tiene Tests enlazados"))
                continue
            out_dir = WORKSPACE / issue.key
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "HU.md").write_text(issue_to_markdown(issue), encoding="utf-8")
            fetched.append(issue.key)

            line = f"  ✓ {issue.key} — {issue.summary[:70]}"
            if not no_attachments and issue.attachments:
                try:
                    saved, _ = client.download_attachments(issue, out_dir)
                    total_attachments += len(saved)
                    if saved:
                        line += f"  [+{len(saved)} adjunto(s)]"
                except Exception as e:
                    line += f"  [adjuntos fallaron: {e}]"
            typer.echo(line)
    finally:
        client.close()

    typer.echo(
        f"\nDescargadas: {len(fetched)}  |  Omitidas: {len(skipped_issues)}  "
        f"|  Adjuntos: {total_attachments}"
    )
    for k, reason in skipped_issues:
        typer.echo(f"  - {k}: {reason}")
    if fetched:
        _auto_refresh_index()


@app.command("backlog-sync")
def backlog_sync(
    project: str | None = typer.Option(
        None, "--project", "-p", help="Clave del proyecto (ej. PCGL). Si omites, usa el activo."
    ),
    max_results: int = typer.Option(5000, "--max", help="Tope de HUs a descargar"),
) -> None:
    """Descarga índice ligero del backlog del proyecto a docs/backlog.md."""
    project_key = _resolve_project(project)
    typer.echo(f"Sincronizando backlog de {project_key}...")
    client = JiraClient()
    try:
        issues = client.fetch_backlog(project_key, max_results=max_results)
    finally:
        client.close()
    summaries = summarize_issues(issues)
    out = write_backlog(project_key, summaries)
    typer.echo(f"Backlog de {project_key}: {len(summaries)} HUs → {out}")


@app.command("workspace-index")
def workspace_index_cmd() -> None:
    """Genera docs/workspace-index.md con el estado actual del workspace local."""
    out, n = write_index()
    typer.echo(f"Workspace: {n} HUs → {out}")


@app.command("patterns-extract")
def patterns_extract_cmd() -> None:
    """Destila patrones del proyecto a docs/patterns.md analizando todos los tests.md."""
    out, hus, cps = write_patterns()
    typer.echo(f"Patrones: {hus} HUs, {cps} CPs analizados → {out}")


@app.command("session-note")
def session_note_cmd(
    title: str = typer.Argument(..., help="Título de la entrada (ej. 'PCGL-93 contradicción Gherkin')"),
    body: str = typer.Option("", "--body", "-b", help="Cuerpo opcional con detalle (si se omite, se pide)"),
) -> None:
    """Agrega una entrada al docs/session-log.md con timestamp UTC."""
    if not body:
        typer.echo("Escribe el cuerpo de la nota (finaliza con línea vacía + Ctrl-D):")
        try:
            lines: list[str] = []
            while True:
                line = input()
                lines.append(line)
        except EOFError:
            body = "\n".join(lines).strip()
    out = append_session_entry(title, body or "(sin detalle)")
    typer.echo(f"Entrada añadida a {out}")


@app.command()
def convert(
    hu_key: str = typer.Argument(..., help="HU-KEY, ej. PCGL-3"),
    force: bool = typer.Option(False, "--force", "-f", help="Sobrescribir tests.json existente"),
) -> None:
    """Convierte workspace/<HU-KEY>/tests.md → tests.json (formato Xray Cloud)."""
    hu_dir = WORKSPACE / hu_key
    if not hu_dir.is_dir():
        raise typer.BadParameter(f"No existe {hu_dir}/")
    result = convert_hu_dir(hu_dir, force=force)
    if result.status == "skipped":
        typer.echo(f"  - {hu_key}: ya tenía tests.json (usa --force para sobrescribir)")
    elif result.status == "empty":
        typer.echo(f"  - {hu_key}: sin casos convertibles (tests.md vacío o todos bloqueados)")
    elif result.status == "partial":
        typer.echo(f"  ⚠️ {hu_key}: {result.converted} tests, {result.blocked} CP bloqueados")
        _auto_refresh_index()
    else:
        typer.echo(f"  ✓ {hu_key}: {result.converted} tests → {result.output_path}")
        _auto_refresh_index()


@app.command("convert-batch")
def convert_batch(
    keys: str | None = typer.Option(
        None, "--keys", help="Restringir a HU-KEYs separadas por coma (ej. PCGL-3,PCGL-4)"
    ),
    force: bool = typer.Option(False, "--force", "-f", help="Sobrescribir tests.json existentes"),
) -> None:
    """Convierte en lote todos los tests.md pendientes a tests.json."""
    if not WORKSPACE.exists():
        typer.echo("No existe el directorio workspace/ aún.")
        return

    only: set[str] | None = None
    if keys:
        only = {k.strip().upper() for k in keys.split(",") if k.strip()}

    converted: list[str] = []
    skipped: list[str] = []
    partial: list[tuple[str, int, int]] = []
    empty: list[str] = []
    failed: list[tuple[str, str]] = []

    for d in sorted(WORKSPACE.iterdir(), key=lambda p: p.name):
        if not d.is_dir() or not (d / "tests.md").exists():
            continue
        if only is not None and d.name.upper() not in only:
            continue
        try:
            result = convert_hu_dir(d, force=force)
        except Exception as e:
            failed.append((d.name, str(e)))
            continue
        if result.status == "skipped":
            skipped.append(d.name)
        elif result.status == "empty":
            empty.append(d.name)
        elif result.status == "partial":
            partial.append((d.name, result.converted, result.blocked))
            typer.echo(f"  ⚠️ {d.name} — {result.converted} tests, {result.blocked} bloqueados")
        else:
            converted.append(d.name)
            typer.echo(f"  ✓ {d.name} — {result.converted} tests")

    typer.echo(
        f"\nConvertidas: {len(converted)}  |  Omitidas (ya había tests.json): {len(skipped)}  "
        f"|  Parciales: {len(partial)}  |  Vacías: {len(empty)}  |  Fallidas: {len(failed)}"
    )
    for key, err in failed:
        typer.echo(f"  FALLÓ {key}: {err}", err=True)
    if converted or partial:
        _auto_refresh_index()


def _import_hu(
    hu_key: str,
    project_key: str,
    path: Path,
    link: bool,
    create_execution: bool,
    verbose: bool = True,
) -> dict:
    """Sube tests.json a Xray, los enlaza a la HU y opcionalmente crea Test Execution.
    Retorna dict con: created_keys, execution_key (o None), errors."""
    tests = json.loads(path.read_text())
    if not isinstance(tests, list) or not tests:
        raise ValueError(f"{path} debe ser un array JSON no vacío.")

    if verbose:
        typer.echo(f"Importando {len(tests)} tests a proyecto {project_key}...")
    xray = XrayClient()
    try:
        result = xray.import_tests_bulk(tests, project_key=project_key)
    finally:
        xray.close()

    if verbose:
        typer.echo(f"Estado del job: {result.get('status')}")
    issues = result.get("result", {}).get("issues", []) or result.get("issues", [])
    created_keys = [i.get("key") for i in issues if i.get("key")]
    created_ids = [str(i.get("id")) for i in issues if i.get("id")]
    if verbose:
        typer.echo(f"Tests creados: {created_keys or '—'}")

    (path.parent / "import_result.json").write_text(json.dumps(result, indent=2))

    errors: list[str] = []

    if link and created_keys:
        linker = JiraLinker()
        try:
            for key in created_keys:
                try:
                    linker.link_test_to_requirement(key, hu_key)
                    if verbose:
                        typer.echo(f"  {key} → Tests → {hu_key}")
                except Exception as e:
                    msg = f"link {key}: {e}"
                    errors.append(msg)
                    typer.echo(f"  fallo al enlazar {key}: {e}", err=True)
        finally:
            linker.close()

    execution_key: str | None = None
    if create_execution and created_keys:
        try:
            record = _create_execution(
                hu_key, project_key, created_keys, created_ids, path.parent
            )
            execution_key = record["execution_key"]
            if verbose:
                typer.echo(
                    f"  Test Execution {record['execution_key']} creado con "
                    f"{len(created_keys)} test(s): {record['summary']}"
                )
        except Exception as e:
            errors.append(f"execution: {e}")
            typer.echo(f"  fallo al crear Test Execution: {e}", err=True)

    return {
        "created_keys": created_keys,
        "execution_key": execution_key,
        "errors": errors,
    }


@app.command(name="import")
def import_tests(
    hu_key: str = typer.Argument(..., help="HU-KEY asociada, ej. PCGL-123"),
    project: str | None = typer.Option(None, "--project", "-p"),
    tests_json: Path | None = typer.Option(
        None, "--file", "-f", help="Ruta al JSON (default: workspace/<HU-KEY>/tests.json)"
    ),
    link: bool = typer.Option(True, help="Enlazar los tests creados a la HU con 'Tests'"),
    create_execution: bool = typer.Option(
        True,
        "--execution/--no-execution",
        help="Crear un Test Execution en el mismo proyecto y agregarle los tests subidos",
    ),
) -> None:
    """Importa los tests del JSON a Xray Cloud y los enlaza a la HU."""
    project_key = _resolve_project(project, hu_key)
    path = tests_json or (WORKSPACE / hu_key / "tests.json")
    if not path.exists():
        raise typer.BadParameter(f"No existe {path}. Ejecuta primero la skill `tc-conversor`.")

    try:
        _import_hu(hu_key, project_key, path, link, create_execution)
    except ValueError as e:
        raise typer.BadParameter(str(e))
    _auto_refresh_index()


@app.command("import-batch")
def import_batch(
    keys: str | None = typer.Option(
        None, "--keys", help="Restringir a HU-KEYs separadas por coma (ej. PCGL-3,PCGL-4)"
    ),
    project: str | None = typer.Option(None, "--project", "-p"),
    link: bool = typer.Option(True, help="Enlazar tests creados a la HU con 'Tests'"),
    create_execution: bool = typer.Option(
        True,
        "--execution/--no-execution",
        help="Crear Test Execution por HU y agregarle los tests subidos",
    ),
    force: bool = typer.Option(
        False, "--force", "-f", help="Reimportar aunque exista import_result.json"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Solo lista las HUs que se importarían"
    ),
) -> None:
    """Sube en lote todos los tests.json del workspace a Xray (idempotente: salta los ya importados)."""
    if not WORKSPACE.exists():
        typer.echo("No existe el directorio workspace/ aún.")
        return

    only: set[str] | None = None
    if keys:
        only = {k.strip().upper() for k in keys.split(",") if k.strip()}

    candidates: list[tuple[str, Path]] = []
    skipped: list[str] = []
    for d in sorted(WORKSPACE.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        if only is not None and d.name.upper() not in only:
            continue
        json_path = d / "tests.json"
        if not json_path.exists():
            continue
        if (d / "import_result.json").exists() and not force:
            skipped.append(d.name)
            continue
        candidates.append((d.name, json_path))

    if skipped:
        typer.echo(f"Saltadas (ya con import_result.json, usa --force para reimportar): {len(skipped)}")
        for k in skipped:
            typer.echo(f"  - {k}")

    if not candidates:
        typer.echo("No hay HUs pendientes de importar.")
        return

    typer.echo(f"\nA importar: {len(candidates)} HU(s)")
    for hu_key, _ in candidates:
        typer.echo(f"  - {hu_key}")
    if dry_run:
        return

    succeeded: list[str] = []
    failed: list[tuple[str, str]] = []
    for hu_key, json_path in candidates:
        proj = _resolve_project(project, hu_key)
        typer.echo(f"\n=== {hu_key} ===")
        try:
            r = _import_hu(hu_key, proj, json_path, link, create_execution)
            tag = f"{len(r['created_keys'])} tests"
            if r["execution_key"]:
                tag += f", TE {r['execution_key']}"
            if r["errors"]:
                tag += f", {len(r['errors'])} aviso(s)"
            typer.echo(f"  ✓ {hu_key} — {tag}")
            succeeded.append(hu_key)
        except Exception as e:
            typer.echo(f"  FALLÓ {hu_key}: {e}", err=True)
            failed.append((hu_key, str(e)))

    typer.echo(f"\nImportadas: {len(succeeded)}  |  Fallidas: {len(failed)}")
    for k, err in failed:
        typer.echo(f"  FALLÓ {k}: {err}", err=True)
    if succeeded:
        _auto_refresh_index()


@app.command("executions-sync")
def executions_sync(
    keys: str | None = typer.Option(
        None, "--keys", help="Restringir a HU-KEYs separadas por coma (ej. PCGL-3,PCGL-4)"
    ),
    project: str | None = typer.Option(None, "--project", "-p"),
    force: bool = typer.Option(
        False, "--force", "-f", help="Recrear el Test Execution aunque ya exista execution_result.json"
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Solo lista las HUs que necesitarían Test Execution"
    ),
) -> None:
    """Crea Test Executions para HUs cuyos tests ya se subieron pero no tienen ejecución."""
    if not WORKSPACE.exists():
        typer.echo("No existe el directorio workspace/ aún.")
        return

    only: set[str] | None = None
    if keys:
        only = {k.strip().upper() for k in keys.split(",") if k.strip()}

    candidates: list[tuple[str, list[str], list[str]]] = []
    for d in sorted(WORKSPACE.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        if only is not None and d.name.upper() not in only:
            continue
        import_file = d / "import_result.json"
        if not import_file.exists():
            continue
        if (d / "execution_result.json").exists() and not force:
            continue
        try:
            data = json.loads(import_file.read_text())
        except Exception as e:
            typer.echo(f"  aviso: {d.name} import_result.json ilegible: {e}", err=True)
            continue
        issues = data.get("result", {}).get("issues", []) or data.get("issues", [])
        test_keys = [i.get("key") for i in issues if i.get("key")]
        test_ids = [str(i.get("id")) for i in issues if i.get("id")]
        if not test_keys or not test_ids:
            continue
        candidates.append((d.name, test_keys, test_ids))

    if not candidates:
        typer.echo("No hay HUs pendientes de Test Execution.")
        return

    typer.echo(f"HUs sin Test Execution: {len(candidates)}")
    for hu_key, test_keys, _ in candidates:
        typer.echo(f"  - {hu_key} ({len(test_keys)} tests)")
    if dry_run:
        return

    created: list[str] = []
    failed: list[tuple[str, str]] = []
    for hu_key, test_keys, test_ids in candidates:
        proj = _resolve_project(project, hu_key)
        try:
            record = _create_execution(
                hu_key, proj, test_keys, test_ids, WORKSPACE / hu_key
            )
            typer.echo(f"  ✓ {hu_key} → {record['execution_key']} ({len(test_keys)} tests)")
            created.append(hu_key)
        except Exception as e:
            typer.echo(f"  FALLÓ {hu_key}: {e}", err=True)
            failed.append((hu_key, str(e)))

    typer.echo(f"\nCreadas: {len(created)}  |  Fallidas: {len(failed)}")
    if created:
        _auto_refresh_index()


if __name__ == "__main__":
    app()
