# Session log del proyecto

_Bitácora acumulativa de decisiones, excepciones y aprendizajes. Se va_
_creciendo sesión a sesión — cada entrada es un snapshot del reasoning_
_del momento. Las skills de generación y el comando `cm session-note`_
_agregan entradas aquí._


## 2026-04-22 01:39 UTC — Inicio del session-log: arquitectura de contexto acumulativo

Se añadieron 3 mejoras para que el contexto general del proyecto crezca con cada pasada:
1. Auto-refresh de docs/workspace-index.md tras fetch/convert/import (ya no requiere comando manual).
2. Nuevo docs/patterns.md con destilado estadístico (técnicas, estructura de CPs, convenciones). 22 HUs analizadas, 156 CPs: top técnicas son Partición de Equivalencia (51%), Casos de Error (39%), Tabla de Decisión (37%). Formato de CP 100% numérico, convención AC-NN preferida sobre Esc.N (57/43).
3. Esta bitácora (session-log.md) — se crece con cada entrada.
Estado del proyecto: 22 HUs procesadas del sprint 2844. Pendientes para próxima sesión: resolver contradicción PCGL-93 con PO (Esc.8 Gherkin vs §4 algoritmo), confirmar códigos HTTP de error runtime en PCGL-7 con backend.

## 2026-04-23 20:56 UTC — Fix link_type Xray en JiraLinker

Import de PCGL-3 (7 tests PCGL-242..PCGL-248) falló el enlace con 404 en /rest/api/3/issueLink. Causa: JiraLinker usaba link_type='Tests' (plural), que no existe en la instancia Jira de DoublevPartners. Link types disponibles incluyen 'Test' (singular, inward='is tested by', outward='tests') y 'QAlity Test'. Corregido en src/carga_masiva/xray_client.py (default ahora 'Test'). Los 7 tests ya creados se enlazaron manualmente. Verificar antes del próximo import que siga funcionando con otras HUs.
