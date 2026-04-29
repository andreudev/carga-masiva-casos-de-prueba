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

## 2026-04-23 21:53 UTC — PCGL-1: Configuración Infornet (6 CPs, cobertura parcial 11/12)

- **Duplicidad PCGL-1 ↔ PCGL-24**: ambas HUs tienen título idéntico ("Buros_2_1 — Configuración de credenciales, endpoints, ambientes y WSDL Infornet"), misma descripción, mismos flujos y los mismos 12 ACs. PCGL-1 está en la épica PCGL-14 (Burós_TUCA, incorrecta) y PCGL-24 en PCGL-35 (Burós_INFORNET, correcta). Se continuó con PCGL-1 por decisión del QA; queda para alinear con el PO — puede implicar cerrar una de las dos como duplicada y regenerar tests en la otra para evitar doble esfuerzo de ejecución.
- **Decisión Q1–Q7 "queda a implementación de los devs"**: el QA optó por no bloquear la generación preguntando al PO/dev detalles no especificados por la HU. Los CPs se ciñen estrictamente a los 12 ACs Gherkin + lo textualmente claro del funcionamiento. Quedan sin CP explícito: códigos de error de validación en PUT sandbox-custom, warning tras health-check fallido en guardado (Flujo B paso 5), sub-escenarios de caché expirado / Infornet caído, contrato exacto del body de test-connection, mecanismo de auditoría (tabla vs. log), autorización por rol y captura de `updated_by`. Las aserciones que dependen de esos detalles se redactaron en términos genéricos ("según la implementación elegida por los devs").
- **`max_retries = 1` no se valida en CP-01 / AC-01**: el funcionamiento lo lista como default pero el Gherkin del Escenario 1 no lo menciona; por Q1 se dejó fuera del CP y queda implícito a lo que validen los tests del conector SOAP (PCGL-31).
- **Cobertura parcial 11/12 — falta AC-11 (rollback a sandbox conserva credenciales de producción)**: el QA cerró la redacción después de 6 CPs (CP-01..CP-06). El CP-07 que cubriría AC-11 (transición T5) quedó pendiente de generar. Dejar anotado para la siguiente pasada — es un CP integral chico sobre TENANT-D, con PUT cambiando a sandbox y verificación de que los campos `production_*` quedan intactos en BD.
- **Ambiente estándar del módulo Buros**: el QA confirmó que el flujo de ejecución (Postman/cURL contra QA interno con JWT estándar, acceso a BD para validar persistencia/cifrado, tenants de prueba disponibles, sandbox real o mock de Infornet según el caso) es el mismo que se asume por defecto para todas las HUs del módulo Buros. No requiere indicaciones específicas adicionales por HU.
