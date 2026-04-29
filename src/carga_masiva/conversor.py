"""Parser tests.md → tests.json (Xray Cloud import format).

El formato de entrada es el que producen las skills `tc-generator` y
`tc-batch-generator`: bloques `[CP-XX]` con `[titulo]`, `[Criterios de
Aceptación Cubiertos]`, `[Técnicas de Prueba Aplicadas]` y una secuencia
de `[Paso N]` con `[Accion]` / `[Datos]` / `[Resultado Esperado]`.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


CP_HEADER = re.compile(r"^\[CP-[A-Za-z0-9_\-]+\]\s*$")
PASO_HEADER = re.compile(r"^\[Paso\s+(\d+)\]:?\s*$")

TITULO_LABELS = ("[titulo]:",)
CRITERIOS_LABELS = (
    "[Criterios de Aceptación Cubiertos]:",
    "[Criterios de Aceptacion Cubiertos]:",
)
TECNICAS_LABELS = (
    "[Técnicas de Prueba Aplicadas]:",
    "[Tecnicas de Prueba Aplicadas]:",
)
DATOS_HEADER_LABELS = ("[Datos de Prueba]:",)
ACCION_LABELS = ("[Accion]:", "[Acción]:")
DATOS_STEP_LABELS = ("[Datos]:",)
RESULTADO_LABELS = ("[Resultado Esperado]:",)

BLOQUEADA_MARKER = "⚠️ BLOQUEADA"


@dataclass
class ParsedCP:
    titulo: str
    criterios: list[str]
    tecnicas: list[str]
    steps: list[dict]


@dataclass
class ConversionResult:
    hu_key: str
    status: str  # "converted" | "partial" | "empty" | "skipped"
    total_blocks: int = 0
    converted: int = 0
    blocked: int = 0
    output_path: Path | None = None
    tests: list[dict] = field(default_factory=list)


def _match_label(stripped: str, labels: tuple[str, ...]) -> str | None:
    for label in labels:
        if stripped.startswith(label):
            return stripped[len(label):].strip()
    return None


def _split_cp_blocks(content: str) -> list[list[str]]:
    lines = content.splitlines()
    starts = [i for i, ln in enumerate(lines) if CP_HEADER.match(ln.strip())]
    if not starts:
        return []
    starts.append(len(lines))
    return [lines[starts[i]:starts[i + 1]] for i in range(len(starts) - 1)]


def _parse_cp_block(block_lines: list[str]) -> ParsedCP | None:
    if BLOQUEADA_MARKER in "\n".join(block_lines):
        return None

    titulo: str | None = None
    criterios: list[str] = []
    tecnicas: list[str] = []
    steps: list[dict] = []
    current_step: dict | None = None
    current_field: str | None = None
    section: str | None = None

    def flush_step():
        nonlocal current_step
        if current_step is not None and (
            current_step["action"] or current_step["data"] or current_step["result"]
        ):
            steps.append(current_step)
        current_step = None

    for raw in block_lines:
        stripped = raw.strip()

        if stripped.startswith("```") or CP_HEADER.match(stripped):
            continue

        v = _match_label(stripped, TITULO_LABELS)
        if v is not None:
            titulo = v
            section = None
            continue

        v = _match_label(stripped, CRITERIOS_LABELS)
        if v is not None:
            if v:
                criterios.append(v)
            section = "criterios"
            continue

        v = _match_label(stripped, TECNICAS_LABELS)
        if v is not None:
            if v:
                tecnicas.append(v)
            section = "tecnicas"
            continue

        v = _match_label(stripped, DATOS_HEADER_LABELS)
        if v is not None:
            section = None
            continue

        if PASO_HEADER.match(stripped):
            flush_step()
            current_step = {"action": "", "data": "", "result": ""}
            current_field = None
            section = "paso"
            continue

        field_matched = False
        for labels, fname in (
            (ACCION_LABELS, "action"),
            (DATOS_STEP_LABELS, "data"),
            (RESULTADO_LABELS, "result"),
        ):
            v = _match_label(stripped, labels)
            if v is not None:
                if current_step is None:
                    current_step = {"action": "", "data": "", "result": ""}
                current_step[fname] = v
                current_field = fname
                section = "paso_field"
                field_matched = True
                break
        if field_matched:
            continue

        if section == "criterios":
            if stripped.startswith("- "):
                criterios.append(stripped[2:].strip())
            elif stripped and criterios and not stripped.startswith("["):
                criterios[-1] += " " + stripped
        elif section == "tecnicas":
            if stripped.startswith("- "):
                tecnicas.append(stripped[2:].strip())
            elif stripped and tecnicas and not stripped.startswith("["):
                tecnicas[-1] += " " + stripped
        elif section == "paso_field" and current_step is not None and current_field:
            if stripped and not stripped.startswith("["):
                sep = " " if current_step[current_field] else ""
                current_step[current_field] += sep + stripped

    flush_step()

    if titulo is None:
        return None

    return ParsedCP(titulo=titulo, criterios=criterios, tecnicas=tecnicas, steps=steps)


def parse_tests_md(content: str) -> tuple[list[ParsedCP], int]:
    """Parse tests.md content. Returns (parsed_cps, blocked_count)."""
    blocks = _split_cp_blocks(content)
    parsed: list[ParsedCP] = []
    blocked = 0
    for block in blocks:
        p = _parse_cp_block(block)
        if p is None:
            blocked += 1
            continue
        parsed.append(p)
    return parsed, blocked


def build_xray_test(hu_key: str, cp: ParsedCP) -> dict:
    criterios_md = "\n".join(f"- {c}" for c in cp.criterios) if cp.criterios else ""
    tecnicas_md = "\n".join(f"- {t}" for t in cp.tecnicas) if cp.tecnicas else ""
    description = (
        f"**Criterios de Aceptación Cubiertos:**\n{criterios_md}\n\n"
        f"**Técnicas de Prueba Aplicadas:**\n{tecnicas_md}"
    )
    return {
        "testtype": "Manual",
        "fields": {
            "summary": f"TEST | {hu_key} | {cp.titulo}",
            "description": description,
        },
        "steps": cp.steps,
    }


def convert_hu_dir(hu_dir: Path, force: bool = False) -> ConversionResult:
    """Convierte un directorio `workspace/<HU-KEY>/` de tests.md a tests.json."""
    hu_key = hu_dir.name
    tests_md = hu_dir / "tests.md"
    tests_json = hu_dir / "tests.json"

    result = ConversionResult(hu_key=hu_key, status="empty")

    if not tests_md.exists():
        result.status = "empty"
        return result

    if tests_json.exists() and not force:
        result.status = "skipped"
        result.output_path = tests_json
        return result

    content = tests_md.read_text(encoding="utf-8")
    parsed_cps, blocked = parse_tests_md(content)
    result.total_blocks = len(parsed_cps) + blocked
    result.blocked = blocked

    tests_out = [build_xray_test(hu_key, cp) for cp in parsed_cps]
    if not tests_out:
        result.status = "empty"
        return result

    serialized = json.dumps(tests_out, ensure_ascii=False, indent=2)
    json.loads(serialized)
    tests_json.write_text(serialized, encoding="utf-8")

    result.converted = len(tests_out)
    result.tests = tests_out
    result.output_path = tests_json
    result.status = "partial" if blocked else "converted"
    return result
