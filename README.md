# Cierre de observaciones de la tesis: XGBoost para predecir eventos de liberación válida de provisiones

Código de verificación reproducible de la tesis de maestría **«XGBoost para predecir eventos de liberación válida de provisiones en cobranza de campo de una entidad microfinanciera»** (Maestría en Ciencia de los Datos, Universidad Ricardo Palma), de Cristhian Junior Pasache Rivas.

El repositorio responde a la observación **O09 (fuentes, consultas y trazabilidad reproducible)** del Informe de seguimiento del 14/11/2026. Contiene **todo el código y las consultas**, pero **ningún dato**. Cualquier revisor puede ejecutarlo de principio a fin con datos sintéticos que imitan la estructura de los extractos reales.

> **Privacidad.** Los extractos de la entidad no se publican: tienen identificadores de clientes, cuentas y gestores. Su origen, su custodia y su anonimización se rigen por la declaración jurada del Anexo 06 de la tesis. La entidad no se nombra.

## Contenido

| Carpeta | Qué contiene |
|---|---|
| `notebook/` | `Cierre_Observaciones_Tesis.ipynb`: notebook único con las secciones 01 a 09 (sin salidas). |
| `scripts/` | Las mismas secciones como scripts `.py`, más `00_ejecutar_todo.py` y el generador de datos sintéticos `99_datos_prueba.py`. |
| `sql_origen/` | Consultas Oracle y extractos de los scripts que generaban los reportes de efectividad y gestión, anonimizados (Anexo 08 de la tesis). |
| `docs/` | Huellas SHA-256 de los 30 archivos de origen y conteos por corte de la ejecución de referencia. |

## Secciones y observaciones que respaldan

| Sección | Observación | Salida principal |
|---|---|---|
| 01 Reproducibilidad | O09 | `01_manifiesto.json` (huellas, entorno y conteos) |
| 02 Panel y observabilidad | O02, O03 | `02_observabilidad.xlsx` |
| 03 Etiquetas y dependencia | O05, O13 | `03_etiquetas_y_dependencia.xlsx` (embargo de un mes) |
| 04 Predictores en t0 | O04 | `04_predictores_t0.xlsx` |
| 09 Disponibilidad al asignar (M−1 → M) | O04 | `09_disponibilidad_predictores.xlsx` |
| 05 Universo y cupo de H2 | O06, O07 | `05_universo_h2.xlsx`, `protocolo_h2.json` |
| 07 Evidencia de LIB | O01 | `07_evidencia_lib.xlsx`, `07_muestra_PUBLICA.xlsx` |
| 06 Simulación bootstrap | O13 | `06_simulacion_bootstrap.xlsx` |
| 08 Exploración de columnas | O09 | `08_valores_columnas.xlsx` |

## Cómo ejecutarlo con datos sintéticos

Requiere Python 3.11 o superior (la referencia usó 3.13.1).

```bash
pip install -r requirements.txt
```

**Opción A, notebook.** Abre `notebook/Cierre_Observaciones_Tesis.ipynb`, cambia en la primera celda `PRUEBA = True` y `SIM_RAPIDO = True`, y ejecuta todo. Los datos sintéticos se generan en `datos_prueba/` y las salidas en `salidas_prueba/`. Tarda unos minutos.

**Opción B, scripts.**

```bash
cd scripts
python 99_datos_prueba.py
PRUEBA=1 python 00_ejecutar_todo.py --rapido      # en Windows: set PRUEBA=1 && python 00_ejecutar_todo.py --rapido
```

Las salidas de los datos sintéticos **no son evidencia**: solo demuestran que el código corre. Lo que sí puede comprobarse con ellos es la huella del protocolo de H2, porque depende solo de las reglas y no de los datos. Debe dar:

```
protocolo_h2.json  sha256 = d037fb837a8c71c33be9992ae38a09334b329bba9c94ec683982e4aaba754509
```

Es la misma huella del protocolo de H2 versión 1.2 (Anexo 05 de la tesis).

## Cómo ejecutarlo con los datos reales

1. Copia los 15 extractos `efectividad-AAAAMM.csv` en `datos/` y los 15 reportes `Gestiones-AAAAMM.xlsx` en `datos/gestion/`.
2. Deja `PRUEBA = False` y `SIM_RAPIDO = False`.
3. Ejecuta todo. La simulación completa (1 000 paneles, B = 500) tarda entre 45 y 80 minutos.
4. Compara las huellas de `salidas/01_manifiesto.json` con `docs/huellas_fuentes.csv`. Si coinciden, los datos son exactamente los de la tesis.

## Ejecución de referencia

| Elemento | Valor |
|---|---|
| Identificador | 20261126T180750 |
| Entorno | Windows 11, Python 3.13.1, pandas 2.2.3, numpy 2.2.0, scikit-learn 1.9.1 |
| Filas / operaciones / cuentas | 584 865 / 144 815 / 124 845 |
| Verificables / positivas | 377 986 / 83 608 |
| Huella del protocolo de H2 (v1.2) | `d037fb83…4754509` |
| Ejecuciones con resultados idénticos | 7 (20 a 26 de noviembre de 2026) |

El notebook de este repositorio difiere del ejecutado solo en la configuración por defecto (nombres de archivo `efectividad-AAAAMM.csv`) y en una etiqueta del generador sintético; las reglas y los cálculos son los mismos.

## Consultas de origen

`sql_origen/` contiene las consultas que generaban los reportes, con marcadores `<…>` en lugar de esquemas personales, enlaces de base de datos, códigos y nombres de supervisores, rutas y correos. La lógica de cálculo no se modificó. Documentan:

- el origen de cada predictor (foto diaria de la cartera asignada en la fecha inicial y cierre contable del mes anterior);
- el cálculo de LIB con la tabla de transiciones `INDICADOR`;
- la gestión del mes por cliente (mejor reacción, sin reacciones telefónicas);
- la fecha de corte (día anterior a la ejecución).

Las líneas marcadas con `--*` son parámetros manuales del mes.

## Cita

Ver `CITATION.cff`.

## Licencia

Código bajo licencia MIT (ver `LICENSE`). Las consultas de `sql_origen/` se publican solo con fines de trazabilidad académica.
