# Patrones destilados del proyecto

_Última actualización: 2026-04-23T20:53:10Z_
_Análisis sobre: 22 HUs con tests.md, 156 casos de prueba_

> Destilado estadístico de `workspace/*/tests.md`. Sirve como contexto condensado
> para las skills: captura la lógica común del proyecto (técnicas preferidas,
> estructura típica de CPs, convenciones) sin tener que leer tests hermanos completos.
> Refresca con `cm patterns-extract` después de procesar nuevas HUs.

## Estructura típica

- **CPs por HU**: min 4, mediana 7, promedio 7.1, max 10
- **Pasos por CP**: min 2, mediana 5, promedio 5.5, max 20
- **Criterios citados por CP**: min 1, mediana 2, promedio 2.1, max 5
- **Técnicas aplicadas por CP**: min 1, mediana 2, promedio 2.2, max 3

**Formato de ID de CP:**
- `CP-<numérico>`: 156/156 (100%)

## Técnicas de prueba más usadas

| Técnica | CPs que la usan | % |
| --- | --- | --- |
| Partición de Equivalencia | 80 | 51% |
| Casos de Error | 61 | 39% |
| Tabla de Decisión | 57 | 37% |
| Secuenciación de Eventos | 42 | 27% |
| Validación UI | 24 | 15% |
| Valores Límite | 23 | 15% |
| Secuenciación | 10 | 6% |
| Transición de Estados | 6 | 4% |
| Tests de rendimiento | 3 | 2% |
| Validación de auditoría | 3 | 2% |
| Privacidad / Enmascaramiento | 3 | 2% |
| Reglas de conversión | 3 | 2% |
| Validación de formulario | 3 | 2% |
| Validación de persistencia | 2 | 1% |
| Validación de evaluación | 2 | 1% |
| Persistencia histórica | 1 | 1% |
| Privacidad | 1 | 1% |
| Validación de Integridad de Datos | 1 | 1% |
| Validación de privacidad / Secrecy | 1 | 1% |
| Validación de Guard de Ruta | 1 | 1% |

## Convenciones de referencias a criterios de aceptación

- Referencias tipo `AC-NN`: **247** apariciones (
  top: AC-08×24, AC-01×22, AC-02×22, AC-03×22, AC-04×22)
- Referencias tipo `Esc.N`: **184** apariciones
- Ratio `AC-NN` vs `Esc.N`: 57% / 43%

Convención del proyecto: prefiere `AC-NN` como identificador principal de criterios

## Vocabulario recurrente en títulos de CP

Palabras más frecuentes (indicador de los temas del proyecto):

`error`, `funciones`, `credenciales`, `estado`, `buró`, `desde`, `validación`, `tuca`, `inserción`, `campos`, `evaluación`, `como`, `variable`, `burós`, `regla`, `tipo`, `búsqueda`, `editor`, `modo`, `null`, `badge`, `modal`, `nombre`, `auditoría`, `booleano`, `resolución`, `variables`, `valores`, `texto`, `tenant`

## HUs analizadas

PCGL-102, PCGL-103, PCGL-104, PCGL-3, PCGL-38, PCGL-39, PCGL-4, PCGL-40, PCGL-5, PCGL-60, PCGL-62, PCGL-63, PCGL-64, PCGL-65, PCGL-66, PCGL-69, PCGL-7, PCGL-70, PCGL-71, PCGL-82, PCGL-83, PCGL-93

