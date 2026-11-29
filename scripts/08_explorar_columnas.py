"""
CORRER PRIMERO. Revisa que config.py coincida con tus archivos y muestra los valores reales
de las columnas que definen reglas (exclusiones, reacción, canal, moneda, fechas).
No calcula resultados. Salida: salidas/08_valores_columnas.xlsx
Con esa salida confirma en config.py:
  - EXCLUSIONES: textos exactos de ESTADO y RETIRO (refinanciado, castigada, judicial...).
  - G_REACCION: cuál de REACCIÓN / REACCIÓN2 / REACCIÓN3 trae los códigos 01–09.
  - G_CANAL y VALORES_CANAL_DOMICILIARIO: valores de TIPO_GESTION que significan visita de campo.
  - G_EXISTE: si alguna columna indica con/sin gestión.
  - Formato de fechas (FECHA_INI, FECHA, FECHA_PROCESO).
"""
import pandas as pd

import config as C
from comun import escribir_excel, leer_csv, logger, parse_fecha

log = logger("08_explorar_columnas")

EFE = [C.COL_ESTADO, C.COL_RETIRO, C.COL_MONEDA, "COD_ESTADO", C.COL_LIB, C.COL_TRAMO_INI,
       C.COL_TRAMO_CIERRE, "Reprogramados", "Refinanciada", "Tipo Créd Inicial", "REGION", "ASIGNA SI - NO"]
GES = [C.G_REACCION, "REACCIÓN", "REACCIÓN2", "REACCIÓN3", C.G_CANAL, "TIPO_GESTION", "ESTADO",
       "ASIGNACIÓN", C.G_EXISTE]
FECHAS_E = [C.COL_FECHA_INI, "FECHA_FIN", C.COL_FECHA_PROCESO]
FECHAS_G = [C.G_FECHA, "FECHA_INI", "FECHA_FIN"]


def explorar(archivos, columnas, fechas, fuente):
    conteos, muestras, presencia = {}, [], []
    cols_ref = None
    for arch in archivos:
        if not arch.exists():
            log.warning("No existe %s", arch); continue
        d = leer_csv(arch)
        cols = list(d.columns)
        if cols_ref is None:
            cols_ref = cols
        elif cols != cols_ref:
            log.warning("%s: columnas distintas al primer archivo (faltan %s, sobran %s)", arch.name,
                        sorted(set(cols_ref) - set(cols)), sorted(set(cols) - set(cols_ref)))
        presencia.append({"fuente": fuente, "archivo": arch.name, "filas": len(d), "columnas": len(cols)})
        for c in dict.fromkeys(x for x in columnas if x):
            if c in d.columns:
                vc = d[c].astype("string").str.strip().fillna("<VACÍO>").value_counts()
                conteos[c] = conteos.get(c, pd.Series(dtype="int64")).add(vc, fill_value=0)
        for c in dict.fromkeys(x for x in fechas if x):
            if c in d.columns:
                ej = d[c].dropna().astype(str).head(3).tolist()
                parse = parse_fecha(d[c])
                muestras.append({"fuente": fuente, "archivo": arch.name, "columna": c, "ejemplos": " | ".join(ej),
                                 "no_convertibles": int((parse.isna() & d[c].notna()).sum()),
                                 "min": parse.min(), "max": parse.max()})
    filas = []
    for c, vc in conteos.items():
        vc = vc.sort_values(ascending=False)
        for v, n in vc.head(60).items():
            filas.append({"fuente": fuente, "columna": c, "valor": v, "filas": int(n)})
        if len(vc) > 60:
            filas.append({"fuente": fuente, "columna": c, "valor": f"... {len(vc) - 60} valores más", "filas": None})
    return pd.DataFrame(filas), pd.DataFrame(muestras), pd.DataFrame(presencia), cols_ref or []


v_e, f_e, p_e, cols_e = explorar([C.DIR_DATOS / a for a in C.CORTES], EFE, FECHAS_E, "efectividad")
v_g, f_g, p_g, cols_g = explorar([C.DIR_GESTION / a for a in C.GESTION.values()], GES, FECHAS_G, "gestion")

chequeo = []
for nombre in [n for n in dir(C) if n.startswith("COL_")]:
    v = getattr(C, nombre)
    chequeo.append({"parametro": nombre, "columna": v, "existe": (v in cols_e) if v else "no configurada"})
for p in C.PREDICTORES + C.ATRIBUTOS_INICIALES:
    chequeo.append({"parametro": "PREDICTORES/ATRIBUTOS", "columna": p, "existe": p in cols_e})
for nombre in ("G_CUENTA", "G_FECHA", "G_REACCION", "G_CANAL", "G_EXISTE"):
    v = getattr(C, nombre)
    chequeo.append({"parametro": nombre, "columna": v,
                    "existe": ((v in cols_g) if cols_g else "sin archivos de gestión") if v else "no configurada"})
chequeo = pd.DataFrame(chequeo)
mal = chequeo[chequeo["existe"] == False]  # noqa: E712
if len(mal):
    log.warning("Columnas configuradas que NO existen en tus archivos:\n%s", mal.to_string(index=False))
else:
    log.info("Todas las columnas configuradas existen.")

escribir_excel(C.DIR_SALIDA / "08_valores_columnas.xlsx", {
    "chequeo_config": chequeo, "valores_efectividad": v_e, "valores_gestion": v_g,
    "fechas": pd.concat([f_e, f_g], ignore_index=True), "archivos": pd.concat([p_e, p_g], ignore_index=True),
    "columnas_efectividad": pd.DataFrame({"columna": cols_e}),
    "columnas_gestion": pd.DataFrame({"columna": cols_g}),
}, notas=[
    "Revisión previa: confirma en config.py los textos exactos de las reglas antes de correr 00_ejecutar_todo.py.",
    "No contiene identificadores ni resultados por operación; solo frecuencias de valores.",
])
log.info("Listo: 08_valores_columnas.xlsx")
