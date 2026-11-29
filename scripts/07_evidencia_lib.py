"""
O01 / O10 — Paquete de evidencia técnica de LIB para la revisión institucional (BI/Riesgos/Contabilidad).
1. Tabla de correspondencia tramo inicial × tramo contable de cierre × LIB por cohorte, y
   pares de tramos con LIB mixto (señal de reglas no explicadas por el tramo).
2. Recalcula el tramo con la regla CASE documentada en el Anexo 02 y la contrasta con el
   tramo del extracto.
3. Muestra estratificada de casos (positivo, negativo, excluido, desconocido) para que la
   entidad los verifique y firme:
     - salidas/07_muestra_PUBLICA.xlsx   (seudónimos; puede ir al anexo)
     - salidas/PRIVADO_07_muestra_ids.xlsx (ids reales; SOLO para la entidad, no publicar)
Requiere haber ejecutado 02_panel_observabilidad.py.
"""
import hashlib

import numpy as np
import pandas as pd

import config as C
from comun import a_numero, cargar_efectividad, escribir_excel, logger

log = logger("07_evidencia_lib")
df = cargar_efectividad(log)
df["COHORTE"] = df["CORTE"].dt.strftime("%Y-%m")
tiene_tramos = C.COL_TRAMO_INI in df.columns and C.COL_TRAMO_CIERRE in df.columns


def primer(s):
    return s.astype("string").str.strip().str[:1]


def tramo_case(dias):
    d = a_numero(dias)
    t = np.select([d.isna() | (d <= 0), d < 30, d < 60, d < 90, d < 120, d < 180], ["0", "1", "2", "3", "4", "5"], "6")
    return pd.Series(t, index=dias.index)


hojas = {}
if tiene_tramos:
    df["_TI"] = primer(df[C.COL_TRAMO_INI]); df["_TC"] = primer(df[C.COL_TRAMO_CIERRE])
    corr = (df.assign(LIB=df["_LIB"].astype("string").fillna("NULO"))
            .pivot_table(index=["_TI", "_TC"], columns="LIB", values=C.COL_OPERACION, aggfunc="count", fill_value=0)
            .reset_index().rename(columns={"_TI": "tramo_inicial", "_TC": "tramo_cierre"}))
    libcols = [c for c in corr.columns if c in ("0", "1")]
    corr["LIB_mixto"] = (corr[libcols] > 0).sum(axis=1) > 1 if libcols else False
    hojas["correspondencia_tramos_LIB"] = corr
    hojas["correspondencia_por_cohorte"] = (df.groupby(["COHORTE", "_TI", "_TC"])["_LIB"]
                                            .agg(filas="size", lib1="sum", lib_nulo=lambda s: int(s.isna().sum()))
                                            .reset_index().rename(columns={"_TI": "tramo_inicial", "_TC": "tramo_cierre"}))
    log.info("Pares de tramos con LIB mixto: %d", int(corr["LIB_mixto"].sum()))
    for dias, tramo, nombre in ((C.COL_DIAS_INI, "_TI", "inicial"), (C.COL_DIAS_CIERRE, "_TC", "cierre")):
        if dias in df.columns:
            calc = tramo_case(df[dias])
            ok = calc.eq(df[tramo].fillna(""))
            hojas[f"CASE_vs_extracto_{nombre}"] = (pd.crosstab(df[tramo].fillna("VACÍO"), calc, margins=True)
                                                   .rename_axis(index=f"tramo_{nombre}_extracto", columns="tramo_CASE")
                                                   .reset_index())
            log.info("Tramo %s: coincidencia CASE vs extracto = %.2f %%", nombre, 100 * ok.mean())
else:
    log.warning("Columnas de tramo no configuradas; se omite la correspondencia.")

panel = pd.read_csv(C.DIR_SALIDA / "panel.csv.gz", parse_dates=["CORTE"], low_memory=False, dtype={C.COL_OPERACION: str})
panel["CATEGORIA"] = np.select(
    [panel["EXCLUIDA"], panel["ESTADO_RESULTADO"] == "positivo", panel["ESTADO_RESULTADO"] == "negativo"],
    ["excluido", "positivo", "negativo"], "desconocido")
muestra = pd.concat([g.sample(min(len(g), 10), random_state=C.SEMILLA)
                     for _, g in panel.groupby("CATEGORIA")], ignore_index=True)
cols_m = [C.COL_OPERACION, "CORTE", C.COL_ESTADO, C.COL_RETIRO, C.COL_DIAS_INI, C.COL_DIAS_CIERRE,
          C.COL_TRAMO_INI, C.COL_TRAMO_CIERRE, C.COL_LIB, "ARCHIVO", "REGISTRO_LOGICO"]
m = muestra[[C.COL_OPERACION, "CORTE", "CATEGORIA", "MOTIVO_EXCLUSION", "ESTADO_RESULTADO"]].merge(
    df[[c for c in cols_m if c in df.columns]], on=[C.COL_OPERACION, "CORTE"], how="left")
m["caso"] = m.groupby("CATEGORIA").cumcount().add(1).astype(str).radd(m["CATEGORIA"].str[0].str.upper() + "-")
m["seudonimo"] = m[C.COL_OPERACION].map(lambda x: "OP-" + hashlib.sha256(str(x).encode()).hexdigest()[:10])
m["CORTE"] = m["CORTE"].dt.strftime("%Y-%m-%d")
for c in ("conforme_entidad (SÍ/NO)", "observacion_entidad"):
    m[c] = ""
publica = m.drop(columns=[C.COL_OPERACION])
publica = publica[["caso", "seudonimo"] + [c for c in publica.columns if c not in ("caso", "seudonimo")]]

escribir_excel(C.DIR_SALIDA / "07_evidencia_lib.xlsx", hojas, notas=[
    "O01. Evidencia técnica de la lógica de LIB para la revisión institucional.",
    "LIB_mixto = un mismo par (tramo inicial, tramo de cierre) presenta LIB 0 y 1: la regla no depende solo del tramo; pedir explicación a BI.",
    "CASE_vs_extracto: tramo recalculado con la regla del Anexo 02 frente al tramo del extracto; los desajustes deben explicarse.",
    "Esta evidencia es técnica: NO sustituye el acta firmada (criterio de aceptación O01).",
])
escribir_excel(C.DIR_SALIDA / "07_muestra_PUBLICA.xlsx", {"muestra": publica}, notas=[
    "Muestra estratificada de casos (10 por categoría) con seudónimos. Puede anexarse al acta.",
])
escribir_excel(C.DIR_SALIDA / "PRIVADO_07_muestra_ids.xlsx", {"muestra": m}, notas=[
    "CONFIDENCIAL: contiene identificadores reales. Solo para verificación de la entidad. No publicar ni anexar a la tesis.",
])
log.info("Listo: 07_evidencia_lib.xlsx, 07_muestra_PUBLICA.xlsx y PRIVADO_07_muestra_ids.xlsx")
