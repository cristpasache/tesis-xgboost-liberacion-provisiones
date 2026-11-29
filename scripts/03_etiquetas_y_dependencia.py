"""
O05 — Cronograma de disponibilidad de etiquetas y diagnóstico de dependencia.
1. Por cohorte: cierre M+1, fecha máxima de proceso en el extracto M+1, fecha del archivo en
   este equipo y fecha de publicación DOCUMENTADA (config). Por fold y por reentrenamiento
   final: si cada etiqueta usada estaba disponible antes del inicio del mes puntuado.
2. Dependencia: repetición de operaciones, operaciones por cuenta, cuentas por gestor,
   reasignaciones, concentración y correlación intraclase (ICC) del resultado.
3. Guarda la estructura del conjunto de prueba para la simulación del script 06.
Requiere haber ejecutado 02_panel_observabilidad.py (usa salidas/panel.csv.gz).
"""
import datetime as dt

import numpy as np
import pandas as pd

import config as C
from comun import cargar_efectividad, cortes_ordenados, escribir_excel, guardar_json, logger, parse_fecha

log = logger("03_etiquetas_y_dependencia")
panel = pd.read_csv(C.DIR_SALIDA / "panel.csv.gz", parse_dates=["CORTE"], low_memory=False, dtype={C.COL_OPERACION: str})
df = cargar_efectividad(log)
cortes = cortes_ordenados()
sig = {cortes[i]: cortes[i + 1] for i in range(len(cortes) - 1)}
archivo_de = {pd.Timestamp(v): k for k, v in C.CORTES.items()}

# ---------------------------------------------------------------- 1. disponibilidad de etiquetas
fp = None
if C.COL_FECHA_PROCESO in df.columns:
    fp = parse_fecha(df[C.COL_FECHA_PROCESO])
filas = []
for m, m1 in sig.items():
    arch = archivo_de[m1]
    ruta = C.DIR_DATOS / arch
    doc = C.FECHA_PUBLICACION_DOCUMENTADA.get(m1.strftime("%Y-%m-%d"))
    filas.append({
        "cohorte_M": m.strftime("%Y-%m"), "cierre_resultado_M+1": m1.strftime("%Y-%m-%d"),
        "archivo_M+1": arch,
        "fecha_proceso_max_en_extracto": fp[df["CORTE"] == m1].max() if fp is not None else pd.NaT,
        "fecha_archivo_en_equipo": dt.datetime.fromtimestamp(ruta.stat().st_mtime).date() if ruta.exists() else None,
        "fecha_publicacion_documentada": pd.Timestamp(doc) if doc else pd.NaT,
        "evidencia": "documentada" if doc else "SIN EVIDENCIA (completar en config.py)",
    })
etiquetas = pd.DataFrame(filas)
pub = dict(zip(etiquetas["cohorte_M"], etiquetas["fecha_publicacion_documentada"]))


def mes(s):
    return pd.Timestamp(s + "-01")


def disenio(embargo):
    """Folds de ventana creciente. Con embargo = e, el ajuste omite sus últimas e cohortes de etiqueta."""
    base = [("Fold 1", "2025-03", "2025-05"), ("Fold 2", "2025-04", "2025-06"), ("Fold 3", "2025-05", "2025-07"),
            ("Fold 4", "2025-06", "2025-08"), ("Fold 5", "2025-07", "2025-09"),
            ("Reentrenamiento final", "2025-12", "2026-02")]
    out = []
    for nombre, ultima, puntuada in base:
        fin = mes(ultima) - pd.DateOffset(months=embargo)
        ajuste = [d.strftime("%Y-%m") for d in pd.date_range("2025-02-01", fin, freq="MS")]
        out.append((nombre, ajuste, puntuada))
    return out


R = C.REZAGO_PUBLICACION_DECLARADO_DIAS
filas = []
for diseno, emb in (("principal: embargo de %d mes" % C.EMBARGO_MESES, C.EMBARGO_MESES), ("sensibilidad: sin embargo", 0)):
    for nombre, ajuste, puntuada in disenio(emb):
        limite = mes(puntuada)  # inicio del mes puntuado ~ asignación inicial (t0)
        for c in ajuste:
            cierre = mes(c) + pd.offsets.MonthEnd(1) + pd.offsets.MonthEnd(1)
            margen = (limite - cierre).days
            f = pub.get(c, pd.NaT)
            if pd.notna(f):
                estado = "ADMISIBLE (fecha documentada)" if f < limite else "NO ADMISIBLE (fecha documentada)"
            elif margen > R:
                estado = f"ADMISIBLE (rezago declarado ≤ {R} días)"
            else:
                estado = f"NO ADMISIBLE (margen {margen} d ≤ rezago declarado)"
            filas.append({"diseno": diseno, "ajuste": nombre, "cohorte_puntuada": puntuada, "fecha_limite_t0": limite.date(),
                          "cohorte_etiqueta": c, "cierre_M+1": cierre.date(), "margen_dias": margen,
                          "publicacion_documentada": f, "estado": estado})
admis = pd.DataFrame(filas)
res_folds = (admis.groupby(["diseno", "ajuste"]).agg(
    cohortes_ajuste=("cohorte_etiqueta", "size"), primera=("cohorte_etiqueta", "min"), ultima=("cohorte_etiqueta", "max"),
    cohorte_puntuada=("cohorte_puntuada", "first"), margen_minimo_dias=("margen_dias", "min"),
    admisibles=("estado", lambda s: int(s.str.startswith("ADMISIBLE").sum())),
    no_admisibles=("estado", lambda s: int(s.str.startswith("NO ADMISIBLE").sum()))).reset_index())
# observaciones verificables que aporta cada ajuste (costo del embargo)
v_ = panel[panel["VERIFICABLE"]].groupby("COHORTE").size()
res_folds["obs_verificables_ajuste"] = [int(v_.reindex(admis[(admis.diseno == d) & (admis.ajuste == a)]["cohorte_etiqueta"]).fillna(0).sum())
                                        for d, a in zip(res_folds["diseno"], res_folds["ajuste"])]
log.info("Admisibilidad de etiquetas por diseño y ajuste (rezago declarado = %d días):\n%s", R, res_folds.to_string(index=False))

# ---------------------------------------------------------------- 2. dependencia
def icc(y, grupo):
    """ICC(1) por ANOVA de un factor. Mide cuánto se parecen los resultados dentro del grupo."""
    d = pd.DataFrame({"y": y, "g": grupo}).dropna()
    if d["g"].nunique() < 2:
        return np.nan
    k = d.groupby("g")["y"].agg(["mean", "size"])
    n, a = len(d), len(k)
    gm = d["y"].mean()
    msb = (k["size"] * (k["mean"] - gm) ** 2).sum() / (a - 1)
    msw = ((d["y"] - d["g"].map(k["mean"])) ** 2).sum() / (n - a)
    n0 = (n - (k["size"] ** 2).sum() / n) / (a - 1)
    return (msb - msw) / (msb + (n0 - 1) * msw) if (msb + (n0 - 1) * msw) > 0 else np.nan


def diagnostico(p, etiqueta):
    v = p[p["VERIFICABLE"]]
    r = {"conjunto": etiqueta, "observaciones_verificables": len(v),
         "operaciones_unicas": v[C.COL_OPERACION].nunique(),
         "cohortes": v["COHORTE"].nunique(), "prevalencia": round(v["Y"].mean(), 4) if len(v) else np.nan}
    veces = v.groupby(C.COL_OPERACION).size()
    r["prop_operaciones_en_mas_de_una_cohorte"] = round((veces > 1).mean(), 4)
    r["ICC_operacion"] = round(icc(v["Y"], v[C.COL_OPERACION]), 4)
    if C.COL_CUENTA and C.COL_CUENTA in v.columns:
        opc = v.groupby(["COHORTE", C.COL_CUENTA])[C.COL_OPERACION].nunique()
        r.update(cuentas=int(v[C.COL_CUENTA].nunique()), operaciones_por_cuenta_media=round(opc.mean(), 3),
                 operaciones_por_cuenta_p95=float(opc.quantile(.95)),
                 ICC_cuenta=round(icc(v["Y"], v[C.COL_CUENTA].astype(str) + "|" + v["COHORTE"]), 4))
    gcol = C.COL_GESTOR_FIN if C.COL_GESTOR_FIN and C.COL_GESTOR_FIN in v.columns else None
    if gcol:
        cg = v.groupby(["COHORTE", gcol]).size()
        r.update(gestores=int(v[gcol].nunique()), obs_por_gestor_mes_media=round(cg.mean(), 1),
                 concentracion_top10pct_gestores=round(cg.sort_values(ascending=False)
                                                       .head(max(1, len(cg) // 10)).sum() / cg.sum(), 4),
                 ICC_gestor=round(icc(v["Y"], v[gcol]), 4))
        if C.COL_CUENTA and C.COL_CUENTA in v.columns:
            r["cuentas_por_gestor_media"] = round(v.groupby(["COHORTE", gcol])[C.COL_CUENTA].nunique().mean(), 1)
        rep = v.sort_values("CORTE").groupby(C.COL_OPERACION)[gcol].agg(lambda s: s.dropna().nunique())
        rep = rep[veces.reindex(rep.index) > 1]
        r["prop_reasignadas_entre_cohortes"] = round((rep > 1).mean(), 4) if len(rep) else np.nan
    return r


diag = [diagnostico(panel, "Todas las cohortes")]
for part in ["desarrollo", "validacion", "prueba"]:
    diag.append(diagnostico(panel[panel["PARTICION"] == part], part))
diag = pd.DataFrame(diag)

prueba = diag[diag["conjunto"] == "prueba"].iloc[0].to_dict()
est = dict(C.SIM_ESTRUCTURA_DEFECTO)
mapa = {"gestores": "gestores", "prop_operaciones_en_ambos_meses": "prop_operaciones_en_mas_de_una_cohorte",
        "prop_reasignadas": "prop_reasignadas_entre_cohortes", "prevalencia": "prevalencia",
        "operaciones_por_cuenta_media": "operaciones_por_cuenta_media"}
origen = {}
for k, v in mapa.items():
    if v in prueba and pd.notna(prueba[v]):
        est[k] = float(prueba[v]); origen[k] = "datos"
    else:
        origen[k] = "valor por defecto de config.py"
if "cuentas_por_gestor_media" in prueba and pd.notna(prueba.get("cuentas_por_gestor_media")):
    est["cuentas_por_gestor"] = int(round(prueba["cuentas_por_gestor_media"])); origen["cuentas_por_gestor"] = "datos"
for k in ("ICC_gestor", "ICC_cuenta", "ICC_operacion"):
    if k in prueba and pd.notna(prueba[k]):
        est[k] = float(prueba[k])
est["gestores"] = int(est["gestores"])
guardar_json(C.DIR_SALIDA / "estructura_prueba.json", {"estructura": est, "origen": origen})

escribir_excel(C.DIR_SALIDA / "03_etiquetas_y_dependencia.xlsx", {
    "cronograma_etiquetas": etiquetas, "admisibilidad_por_ajuste": admis,
    "resumen_admisibilidad": res_folds, "diagnostico_dependencia": diag,
}, notas=[
    "O05. Cronograma de disponibilidad de etiquetas y diagnóstico de dependencia.",
    "La fecha del archivo en este equipo y la fecha máxima de proceso NO acreditan publicación; solo la fecha documentada cuenta.",
    "Regla: una etiqueta es ADMISIBLE para un ajuste si su cierre M+1 estaba publicado antes del inicio del mes puntuado (t0).",
    "Sin fecha documentada se usa el rezago declarado por el tesista (REZAGO_PUBLICACION_DECLARADO_DIAS): la etiqueta es admisible si el margen entre el cierre M+1 y t0 lo supera.",
    "Diseño principal: embargo de un mes (cada ajuste omite su última cohorte de etiqueta). Sensibilidad: folds sin embargo, cuyo margen mínimo es de 1 día.",
    "ICC: 0 = resultados independientes dentro del grupo; valores mayores indican dependencia que el remuestreo debe respetar.",
    "Criterio de aceptación O05: todas las etiquetas de cada ajuste ADMISIBLE (o ajuste reducido/declarado retrospectivo condicionado) y dependencia cuantificada.",
])
log.info("Listo: 03_etiquetas_y_dependencia.xlsx y estructura_prueba.json")
