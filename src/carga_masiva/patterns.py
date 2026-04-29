"""Destilado estadístico de patrones del proyecto a `docs/patterns.md`.

Escanea todos los `workspace/*/tests.md` existentes y extrae patrones que
las skills puedan usar como contexto condensado: técnicas más usadas,
estructura típica de CPs, convenciones de nomenclatura, etc.

La idea es que `patterns.md` sea una alternativa de bajo consumo de tokens
al leer `tests.md` hermanos completos — captura la "lógica del proyecto"
destilada en lugar del contenido completo.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .conversor import _split_cp_blocks, _parse_cp_block


WORKSPACE_DIR = Path("workspace")
DOCS_DIR = Path("docs")
PATTERNS_FILENAME = "patterns.md"

TECNICA_INLINE = re.compile(r"\{([^}]+)\}")
AC_REF = re.compile(r"\bAC[- ]?\d+[a-z]?\b", re.IGNORECASE)
ESC_REF = re.compile(r"\bEsc\.?\s?\d+[a-z]?\b", re.IGNORECASE)
CP_ID = re.compile(r"^\[CP-([A-Za-z0-9_\-]+)\]\s*$")


def _tokenize_title(title: str) -> list[str]:
    """Extrae palabras clave significativas de un título de CP."""
    words = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ][\w]*", title)
    stop = {
        "de", "del", "la", "el", "los", "las", "y", "o", "con", "sin",
        "para", "por", "un", "una", "en", "al", "se", "es", "que", "ya",
        "tras", "antes", "después", "despues",
    }
    return [w.lower() for w in words if w.lower() not in stop and len(w) > 2]


def collect_patterns() -> dict:
    """Recorre workspace y acumula estadísticas."""
    if not WORKSPACE_DIR.exists():
        return {"total_hus": 0, "total_cps": 0}

    total_hus_with_tests = 0
    total_cps = 0
    cps_per_hu: list[int] = []
    steps_per_cp: list[int] = []
    criterios_per_cp: list[int] = []
    tecnicas_per_cp: list[int] = []
    tecnicas_counter: Counter = Counter()
    ac_prefix_counter: Counter = Counter()
    esc_prefix_counter: Counter = Counter()
    cp_id_format_counter: Counter = Counter()
    title_tokens: Counter = Counter()
    hu_keys_with_tests: list[str] = []

    for d in sorted(WORKSPACE_DIR.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        tests_md = d / "tests.md"
        if not tests_md.exists():
            continue
        content = tests_md.read_text(encoding="utf-8")
        blocks = _split_cp_blocks(content)
        if not blocks:
            continue

        total_hus_with_tests += 1
        hu_keys_with_tests.append(d.name)
        hu_cp_count = 0

        for block in blocks:
            parsed = _parse_cp_block(block)
            if parsed is None:
                continue
            total_cps += 1
            hu_cp_count += 1
            steps_per_cp.append(len(parsed.steps))
            criterios_per_cp.append(len(parsed.criterios))
            tecnicas_per_cp.append(len(parsed.tecnicas))

            for t in parsed.tecnicas:
                for match in TECNICA_INLINE.findall(t):
                    tecnicas_counter[match.strip()] += 1
                if not TECNICA_INLINE.search(t):
                    tecnicas_counter[t.strip()] += 1

            for c in parsed.criterios:
                for m in AC_REF.findall(c):
                    ac_prefix_counter[m.upper().replace(" ", "-")] += 1
                for m in ESC_REF.findall(c):
                    esc_prefix_counter[m] += 1

            title_tokens.update(_tokenize_title(parsed.titulo))

            for line in block:
                m = CP_ID.match(line.strip())
                if m:
                    raw = m.group(1)
                    kind = (
                        "CP-<numérico>" if raw.isdigit()
                        else "CP-<alfanumérico>" if any(c.isalpha() for c in raw)
                        else "CP-<otro>"
                    )
                    cp_id_format_counter[kind] += 1
                    break

        cps_per_hu.append(hu_cp_count)

    return {
        "total_hus": total_hus_with_tests,
        "total_cps": total_cps,
        "cps_per_hu": cps_per_hu,
        "steps_per_cp": steps_per_cp,
        "criterios_per_cp": criterios_per_cp,
        "tecnicas_per_cp": tecnicas_per_cp,
        "tecnicas_counter": tecnicas_counter,
        "ac_prefix_counter": ac_prefix_counter,
        "esc_prefix_counter": esc_prefix_counter,
        "cp_id_format_counter": cp_id_format_counter,
        "title_tokens": title_tokens,
        "hu_keys": hu_keys_with_tests,
    }


def _stats(values: list[int]) -> str:
    if not values:
        return "—"
    values_sorted = sorted(values)
    n = len(values_sorted)
    mid = n // 2
    median = values_sorted[mid] if n % 2 else (values_sorted[mid - 1] + values_sorted[mid]) / 2
    avg = sum(values_sorted) / n
    return f"min {min(values_sorted)}, mediana {median:g}, promedio {avg:.1f}, max {max(values_sorted)}"


def render_patterns_md(data: dict) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines: list[str] = []
    lines.append("# Patrones destilados del proyecto")
    lines.append("")
    lines.append(f"_Última actualización: {timestamp}_")
    lines.append(f"_Análisis sobre: {data['total_hus']} HUs con tests.md, {data['total_cps']} casos de prueba_")
    lines.append("")
    lines.append("> Destilado estadístico de `workspace/*/tests.md`. Sirve como contexto condensado")
    lines.append("> para las skills: captura la lógica común del proyecto (técnicas preferidas,")
    lines.append("> estructura típica de CPs, convenciones) sin tener que leer tests hermanos completos.")
    lines.append("> Refresca con `cm patterns-extract` después de procesar nuevas HUs.")
    lines.append("")

    if data["total_hus"] == 0:
        lines.append("_(No hay tests.md aún en el workspace. Genera algunos y vuelve a ejecutar `cm patterns-extract`.)_")
        return "\n".join(lines) + "\n"

    lines.append("## Estructura típica")
    lines.append("")
    lines.append(f"- **CPs por HU**: {_stats(data['cps_per_hu'])}")
    lines.append(f"- **Pasos por CP**: {_stats(data['steps_per_cp'])}")
    lines.append(f"- **Criterios citados por CP**: {_stats(data['criterios_per_cp'])}")
    lines.append(f"- **Técnicas aplicadas por CP**: {_stats(data['tecnicas_per_cp'])}")
    lines.append("")
    total_cp_ids = sum(data["cp_id_format_counter"].values())
    if total_cp_ids:
        lines.append("**Formato de ID de CP:**")
        for fmt, n in data["cp_id_format_counter"].most_common():
            pct = 100 * n / total_cp_ids
            lines.append(f"- `{fmt}`: {n}/{total_cp_ids} ({pct:.0f}%)")
        lines.append("")

    lines.append("## Técnicas de prueba más usadas")
    lines.append("")
    tecnicas = data["tecnicas_counter"]
    if tecnicas:
        total = data["total_cps"]
        lines.append("| Técnica | CPs que la usan | % |")
        lines.append("| --- | --- | --- |")
        for name, count in tecnicas.most_common(20):
            pct = 100 * count / total if total else 0
            lines.append(f"| {name} | {count} | {pct:.0f}% |")
    else:
        lines.append("_(ninguna técnica detectada en el formato `- {Nombre}`)_")
    lines.append("")

    lines.append("## Convenciones de referencias a criterios de aceptación")
    lines.append("")
    total_ac = sum(data["ac_prefix_counter"].values())
    total_esc = sum(data["esc_prefix_counter"].values())
    if total_ac or total_esc:
        lines.append(f"- Referencias tipo `AC-NN`: **{total_ac}** apariciones (")
        top_ac = ", ".join(f"{k}×{v}" for k, v in data["ac_prefix_counter"].most_common(5))
        lines.append(f"  top: {top_ac or '—'})")
        lines.append(f"- Referencias tipo `Esc.N`: **{total_esc}** apariciones")
        if total_ac > 0 and total_esc > 0:
            ratio = total_ac / (total_ac + total_esc)
            lines.append(f"- Ratio `AC-NN` vs `Esc.N`: {ratio*100:.0f}% / {(1-ratio)*100:.0f}%")
        lines.append("")
        lines.append("Convención del proyecto: " + (
            "prefiere `AC-NN` como identificador principal de criterios"
            if total_ac >= total_esc else
            "prefiere `Esc.N` como identificador principal de criterios"
        ))
    else:
        lines.append("_(no se detectaron referencias explícitas a AC o Escenarios)_")
    lines.append("")

    lines.append("## Vocabulario recurrente en títulos de CP")
    lines.append("")
    top_tokens = data["title_tokens"].most_common(30)
    if top_tokens:
        lines.append("Palabras más frecuentes (indicador de los temas del proyecto):")
        lines.append("")
        lines.append("`" + "`, `".join(t for t, _ in top_tokens) + "`")
    else:
        lines.append("_(sin datos)_")
    lines.append("")

    lines.append("## HUs analizadas")
    lines.append("")
    lines.append(", ".join(data["hu_keys"]))
    lines.append("")

    return "\n".join(lines) + "\n"


def write_patterns() -> tuple[Path, int, int]:
    data = collect_patterns()
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DOCS_DIR / PATTERNS_FILENAME
    out_path.write_text(render_patterns_md(data), encoding="utf-8")
    return out_path, data.get("total_hus", 0), data.get("total_cps", 0)
