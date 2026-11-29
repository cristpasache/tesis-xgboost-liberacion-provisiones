"""
O09 / O02 — Paquete de reproducibilidad.
Genera: huella SHA-256 de cada archivo, metadatos del sistema de archivos, conteos por
corte, unicidad operación–corte, versiones del entorno y huella de los propios scripts.
Salidas: salidas/01_manifiesto.json, salidas/01_reproducibilidad.xlsx, salidas/01_reproducibilidad.log
"""
import datetime as dt
import hashlib
import importlib.metadata as md
import platform
from pathlib import Path

import pandas as pd

import config as C
from comun import cargar_efectividad, escribir_excel, guardar_json, logger

log = logger("01_reproducibilidad")


def sha256(ruta, bloque=1 << 20):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while chunk := f.read(bloque):
            h.update(chunk)
    return h.hexdigest()


def meta(ruta):
    st = ruta.stat()
    return {"archivo": str(ruta), "bytes": st.st_size, "sha256": sha256(ruta),
            "modificado_sistema_archivos": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


fuentes = []
for archivo, corte in C.CORTES.items():
    m = meta(C.DIR_DATOS / archivo)
    m.update(fuente="efectividad", corte=corte)
    fuentes.append(m)
for corte, archivo in C.GESTION.items():
    ruta = C.DIR_GESTION / archivo
    if ruta.exists():
        m = meta(ruta)
        m.update(fuente="gestion", corte=corte)
        fuentes.append(m)
    else:
        log.warning("Reporte de gestión no encontrado: %s", ruta)

df = cargar_efectividad(log)
g = df.groupby(["CORTE", "ARCHIVO"])
conteos = pd.DataFrame({
    "filas": g.size(),
    "operaciones_distintas": g[C.COL_OPERACION].nunique(),
    "id_operacion_vacio": g[C.COL_OPERACION].apply(lambda s: int((s.isna() | (s == "")).sum())),
    "claves_operacion_corte_repetidas": g[C.COL_OPERACION].apply(lambda s: int(s.duplicated(keep=False).sum())),
    "lib_0": g["_LIB"].apply(lambda s: int((s == 0).sum())),
    "lib_1": g["_LIB"].apply(lambda s: int((s == 1).sum())),
    "lib_nulo_o_invalido": g["_LIB"].apply(lambda s: int(s.isna().sum())),
}).reset_index()
conteos["CORTE"] = conteos["CORTE"].dt.strftime("%Y-%m-%d")
copias_exactas = int(df.drop(columns=["REGISTRO_LOGICO"]).duplicated().sum())

# Composición de la clave: CUENTAOPERACION = CUENTA + "-" + OPERACION (la operación pertenece a su cuenta)
composicion = pd.DataFrame()
cta_c, op_c = C.COL_CUENTA, getattr(C, "COL_OPERACION_SOLA", None)
if cta_c and op_c and cta_c in df.columns and op_c in df.columns:
    esperado = df[cta_c].astype("string").str.strip() + "-" + df[op_c].astype("string").str.strip()
    df["_CLAVE_OK"] = esperado.eq(df[C.COL_OPERACION]).fillna(False)
    composicion = df.groupby("ARCHIVO").agg(filas=("_CLAVE_OK", "size"),
                                            clave_compuesta_ok=("_CLAVE_OK", "sum")).reset_index()
    composicion["pct_ok"] = (100 * composicion["clave_compuesta_ok"] / composicion["filas"]).round(3)
    cpo = df.groupby(C.COL_OPERACION)[cta_c].nunique()
    log.info("Clave compuesta correcta en %.3f %% de filas; operaciones con más de una cuenta: %d",
             100 * df["_CLAVE_OK"].mean(), int((cpo > 1).sum()))
    df = df.drop(columns="_CLAVE_OK")

total = {
    "filas": int(len(df)), "cortes": int(df["CORTE"].nunique()),
    "operaciones_distintas_historia": int(df[C.COL_OPERACION].nunique()),
    "claves_operacion_corte_unicas": int((~df.duplicated([C.COL_OPERACION, "CORTE"])).sum()),
    "claves_repetidas_intramensuales": int(df.duplicated([C.COL_OPERACION, "CORTE"], keep=False).sum()),
    "copias_exactas_excedentes": copias_exactas,
    "cuentas_distintas_historia": int(df[C.COL_CUENTA].nunique()) if C.COL_CUENTA in df.columns else None,
    "lib_0": int((df["_LIB"] == 0).sum()), "lib_1": int((df["_LIB"] == 1).sum()),
    "lib_nulo_o_invalido": int(df["_LIB"].isna().sum()),
}
log.info("Totales: %s", total)

paquetes = {}
for p in ["pandas", "numpy", "scikit-learn", "openpyxl", "joblib", "xgboost", "optuna", "shap"]:
    try:
        paquetes[p] = md.version(p)
    except md.PackageNotFoundError:
        paquetes[p] = "no instalado"

scripts = [{"script": p.name, "sha256": sha256(p)} for p in sorted(Path(__file__).parent.glob("*.py"))]

manifiesto = {
    "id_ejecucion": dt.datetime.now().strftime("%Y%m%dT%H%M%S"),
    "equipo": platform.node(), "sistema": platform.platform(), "python": platform.python_version(),
    "paquetes": paquetes, "fuentes": fuentes, "totales": total,
    "conteos_por_corte": conteos.to_dict(orient="records"), "scripts": scripts,
    "advertencia": ("La fecha 'modificado_sistema_archivos' es la del archivo en este equipo; "
                    "NO acredita la fecha real de extracción ni de publicación en BI."),
}
guardar_json(C.DIR_SALIDA / "01_manifiesto.json", manifiesto)

escribir_excel(C.DIR_SALIDA / "01_reproducibilidad.xlsx", {
    "fuentes_hash": pd.DataFrame(fuentes),
    "conteos_por_corte": conteos,
    "clave_compuesta": composicion,
    "totales": pd.DataFrame([total]),
    "entorno": pd.DataFrame([{"paquete": k, "version": v} for k, v in paquetes.items()]
                            + [{"paquete": "python", "version": platform.python_version()}]),
    "scripts_hash": pd.DataFrame(scripts),
}, notas=[
    "O09/O02. Paquete de reproducibilidad generado automáticamente.",
    "Criterio de aceptación: conteos por corte coinciden con la Tabla 1; huellas SHA-256 registradas; "
    "versiones del entorno y de los scripts conservadas junto al log.",
    "Pendiente fuera del script: fecha real de extracción y accesos (evidencia de BI).",
])
log.info("Listo: %s", C.DIR_SALIDA / "01_reproducibilidad.xlsx")
