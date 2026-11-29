"""
O04 — Inventario de disponibilidad de predictores en t0.
1. Cobertura, tipo y valores por predictor y cohorte.
2. Prueba de inmutabilidad: para la misma operación con la MISMA fecha inicial de asignación
   en dos cortes consecutivos, ¿cambian los atributos "iniciales"? Un cambio indica
   sobrescritura posterior (el valor no es necesariamente el conocido en t0).
3. Coherencia de la fecha inicial con el corte (MIN(fecha) dentro del mes, no posterior).
4. Plantilla de inventario con sugerencia automática y columnas para la decisión final
   (ADMITIR / EXCLUIR) respaldada con fuente, timestamp real y evidencia de carga.
El script NUNCA marca un predictor como ADMITIDO: eso exige evidencia externa.
"""
import hashlib

import numpy as np
import pandas as pd

import config as C
from comun import a_numero, cargar_efectividad, cortes_ordenados, escribir_excel, guardar_json, logger, parse_fecha

log = logger("04_predictores_t0")
df = cargar_efectividad(log)
preds = [p for p in C.PREDICTORES if p in df.columns]
attrs = [a for a in C.ATRIBUTOS_INICIALES if a in df.columns]
faltan = sorted(set(C.PREDICTORES + C.ATRIBUTOS_INICIALES) - set(df.columns))
if faltan:
    log.warning("Columnas no encontradas: %s", faltan)
df["COHORTE"] = df["CORTE"].dt.strftime("%Y-%m")

# ---------------------------------------------------------------- 1. cobertura por cohorte
cob = []
for p in preds:
    num = a_numero(df[p])
    es_num = num.notna().sum() >= 0.9 * df[p].notna().sum() and df[p].notna().any()
    for coh, g in df.groupby("COHORTE"):
        x = g[p]
        r = {"predictor": p, "cohorte": coh, "tipo_detectado": "numérico" if es_num else "categórico",
             "filas": len(g), "cobertura_pct": round(100 * x.notna().mean(), 2), "valores_distintos": x.nunique()}
        if es_num:
            xn = a_numero(x)
            r.update(minimo=xn.min(), p50=xn.median(), maximo=xn.max(), negativos=int((xn < 0).sum()))
        else:
            r["top_valores"] = "; ".join(f"{k}={v}" for k, v in x.value_counts().head(5).items())
        cob.append(r)
cob = pd.DataFrame(cob)

# ---------------------------------------------------------------- 2. inmutabilidad
cortes = cortes_ordenados()
inm, ejemplos = [], []
tiene_fini = C.COL_FECHA_INI and C.COL_FECHA_INI in df.columns
if tiene_fini:
    df["_FINI"] = parse_fecha(df[C.COL_FECHA_INI])
dup = df.duplicated([C.COL_OPERACION, "CORTE"], keep=False)
base = df[~dup]
for a, b in zip(cortes[:-1], cortes[1:]):
    A = base[base["CORTE"] == a].set_index(C.COL_OPERACION)
    B = base[base["CORTE"] == b].set_index(C.COL_OPERACION)
    todas = A.index.intersection(B.index)
    variantes = [("SIN control de fecha inicial (un cambio puede ser una reasignación legítima)", todas)]
    if tiene_fini:
        misma = A.loc[todas, "_FINI"].eq(B.loc[todas, "_FINI"]) & A.loc[todas, "_FINI"].notna()
        variantes.insert(0, ("misma fecha inicial", misma[misma].index))
    for control, comunes in variantes:
      for at in attrs:
        va = A.loc[comunes, at].astype("string").str.strip()
        vb = B.loc[comunes, at].astype("string").str.strip()
        cambia = ~(va.fillna("<NULO>") == vb.fillna("<NULO>"))
        inm.append({"atributo": at, "control": control, "corte_A": a.date(), "corte_B": b.date(),
                    "pares_comparados": len(comunes), "pares_con_cambio": int(cambia.sum()),
                    "pct_cambio": round(100 * cambia.mean(), 3) if len(comunes) else np.nan})
        for op in cambia[cambia].index[:3]:
            ejemplos.append({"atributo": at, "control": control,
                             "operacion_seudonimo": "OP-" + hashlib.sha256(str(op).encode()).hexdigest()[:10],
                             "corte_A": a.date(), "valor_A": va[op], "corte_B": b.date(), "valor_B": vb[op]})
inm = pd.DataFrame(inm)
res_inm = (inm.groupby(["atributo", "control"]).agg(pares=("pares_comparados", "sum"), cambios=("pares_con_cambio", "sum"))
           .assign(pct_cambio=lambda d: (100 * d["cambios"] / d["pares"].replace(0, np.nan)).round(3)).reset_index()
           if len(inm) else pd.DataFrame(columns=["atributo", "pares", "cambios", "pct_cambio"]))

# ---------------------------------------------------------------- 3. coherencia de la fecha inicial
coh_f = pd.DataFrame()
if tiene_fini:
    d = df.assign(INICIO_MES=df["CORTE"] - pd.offsets.MonthBegin(1))
    coh_f = d.groupby("COHORTE").apply(lambda g: pd.Series({
        "filas": len(g), "fecha_ini_nula": int(g["_FINI"].isna().sum()),
        "fecha_ini_posterior_al_corte": int((g["_FINI"] > g["CORTE"]).sum()),
        "fecha_ini_antes_del_mes": int((g["_FINI"] < g["INICIO_MES"]).sum()),
        "fecha_ini_dentro_del_mes": int(((g["_FINI"] >= g["INICIO_MES"]) & (g["_FINI"] <= g["CORTE"])).sum()),
        "fecha_ini_min": g["_FINI"].min(), "fecha_ini_max": g["_FINI"].max()})).reset_index()
else:
    log.warning("COL_FECHA_INI no configurada: se omite la coherencia de la fecha inicial.")

# ---------------------------------------------------------------- 4. inventario
inv = []
rol = set(getattr(C, "COLUMNAS_NO_PREDICTORAS", []))
for p in C.PREDICTORES:
    if p in rol:
        inv.append({"predictor": p, "sugerencia_automatica": "EXCLUIR POR ROL: columna posterior a t0, "
                    "del resultado, de atribución final, identificador o dato personal"})
        log.warning("%s está en COLUMNAS_NO_PREDICTORAS: se marca EXCLUIR POR ROL", p); continue
    if p not in df.columns:
        inv.append({"predictor": p, "sugerencia_automatica": "NO ENCONTRADO en extractos"}); continue
    c = cob[cob["predictor"] == p]
    fila = {"predictor": p, "tipo": c["tipo_detectado"].iloc[0],
            "cobertura_min_pct": c["cobertura_pct"].min(), "cobertura_max_pct": c["cobertura_pct"].max()}
    r = res_inm[(res_inm["atributo"] == p) & (res_inm["pares"] > 0)]
    if len(r) and (r["control"] == "misma fecha inicial").any():
        r = r[r["control"] == "misma fecha inicial"]
    if len(r):
        fila["control_usado"] = r["control"].iloc[0]
        fila["pct_cambio_entre_cortes"] = r["pct_cambio"].iloc[0]
        controlado = r["control"].iloc[0] == "misma fecha inicial"
        if not controlado:
            sug = ("CONDICIONADA: no hay pares con la misma fecha inicial; los cambios entre cortes pueden ser "
                   "reasignaciones legítimas y no prueban ni descartan sobrescritura")
        elif pd.notna(r["pct_cambio"].iloc[0]) and r["pct_cambio"].iloc[0] > 1:
            sug = "EXCLUIR o restringir: el valor 'inicial' cambia con la misma fecha inicial (sobrescritura)"
        elif fila["cobertura_min_pct"] < 70:
            sug = "CONDICIONADA: cobertura baja en alguna cohorte"
        else:
            sug = "CANDIDATA: sin cambios detectados; requiere evidencia de carga/versión"
    else:
        sug = "CONDICIONADA: inmutabilidad no evaluada (no está en ATRIBUTOS_INICIALES)"
    fila["sugerencia_automatica"] = sug
    fila.update({"fuente_real": "", "timestamp_real_de_carga": "", "evidencia_de_version": "",
                 "decision_final (ADMITIR/EXCLUIR)": "", "cohortes_admitidas": "",
                 "responsable_y_fecha": ""})
    inv.append(fila)
inv = pd.DataFrame(inv)

escribir_excel(C.DIR_SALIDA / "04_predictores_t0.xlsx", {
    "inventario_O04": inv, "cobertura_por_cohorte": cob, "inmutabilidad_resumen": res_inm,
    "inmutabilidad_detalle": inm, "ejemplos_cambio": pd.DataFrame(ejemplos), "fecha_inicial": coh_f,
}, notas=[
    "O04. Inventario de disponibilidad de predictores en t0.",
    "La sugerencia automática NUNCA equivale a ADMITIR: la decisión final exige fuente, timestamp real y evidencia de carga/versión.",
    "Un cambio del atributo 'inicial' con la misma fecha inicial en dos cortes indica sobrescritura: el valor puede no ser el conocido en t0.",
    "Los ejemplos usan un seudónimo de la operación; no se exportan identificadores reales.",
    "Criterio de aceptación O04: columna 'decision_final' completa para cada predictor y cohorte, con evidencia; los no verificables se excluyen o se restringe la población.",
])
guardar_json(C.DIR_SALIDA / "04_resumen.json", {"inmutabilidad": res_inm.to_dict(orient="records"),
                                                "columnas_no_encontradas": faltan,
                                                "control_fecha_inicial": bool(tiene_fini)})
log.info("Listo: 04_predictores_t0.xlsx")
