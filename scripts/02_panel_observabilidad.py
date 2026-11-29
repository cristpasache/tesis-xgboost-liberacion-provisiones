"""
O03 / O12 — Embudo final por cohorte y análisis de observabilidad selectiva.
1. Embudo por cohorte (formato Tabla 5) con prevalencia entre verificables y cotas.
2. Exclusiones por motivo principal y condiciones concurrentes (formato Tabla 6).
3. Contraste conocidas vs. desconocidas por cohorte y predictor (SMD, medianas, cobertura).
4. Modelo descriptivo de la probabilidad de observar el resultado (solo cohortes de
   desarrollo) y pesos por probabilidad inversa de observación para la sensibilidad.
Los desconocidos NUNCA se convierten en negativos.
Salidas: salidas/02_observabilidad.xlsx, salidas/panel.csv.gz, salidas/02_resumen.json
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import cross_val_predict, StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

import config as C
from comun import (a_numero, cargar_efectividad, construir_panel, escribir_excel,
                   guardar_json, logger, particion)

log = logger("02_panel_observabilidad")
df = cargar_efectividad(log)
panel = construir_panel(df, log)
panel["PARTICION"] = panel["CORTE"].map(particion)

# ---------------------------------------------------------------- 1. embudo
def embudo(g):
    sel = g[~g["EXCLUIDA"]]
    n_sel = len(sel)
    pos = int((sel["ESTADO_RESULTADO"] == "positivo").sum())
    neg = int((sel["ESTADO_RESULTADO"] == "negativo").sum())
    desc = n_sel - pos - neg
    return pd.Series({
        "origen": len(g), "excluidas": int(g["EXCLUIDA"].sum()),
        "pct_excluidas_origen": 100 * g["EXCLUIDA"].mean(),
        "seleccionadas": n_sel,
        "sin_vinculo": int((sel["ESTADO_RESULTADO"] == "sin_vinculo").sum()),
        "lib_nulo_invalido": int((sel["ESTADO_RESULTADO"] == "lib_nulo_invalido").sum()),
        "conflicto_clave": int((sel["ESTADO_RESULTADO"] == "conflicto_clave").sum()),
        "desconocidas": desc,
        "verificables": pos + neg,
        "pct_verificables_seleccionadas": 100 * (pos + neg) / n_sel if n_sel else np.nan,
        "positivas": pos, "negativas": neg,
        "prevalencia_verificables_pct": 100 * pos / (pos + neg) if pos + neg else np.nan,
        "cota_inf_prevalencia_seleccionadas_pct": 100 * pos / n_sel if n_sel else np.nan,
        "cota_sup_prevalencia_seleccionadas_pct": 100 * (pos + desc) / n_sel if n_sel else np.nan,
        "operaciones_unicas_verificables": int(sel.loc[sel["VERIFICABLE"], C.COL_OPERACION].nunique()),
    })

emb = panel.groupby("COHORTE").apply(embudo).reset_index()
tot = embudo(panel); tot["COHORTE"] = "Total"
emb = pd.concat([emb, tot.to_frame().T], ignore_index=True)
emb_part = panel.groupby("PARTICION").apply(embudo).reset_index()
emb = emb.round(2); emb_part = emb_part.round(2)
log.info("Embudo total:\n%s", tot.to_string())

# ---------------------------------------------------------------- 2. exclusiones
exc = panel[panel["EXCLUIDA"]]
conds = [c for c in panel.columns if c.startswith("COND_")]
t6 = pd.DataFrame({
    "motivo_principal": exc["MOTIVO_EXCLUSION"].value_counts(),
}).reindex([n for n, _ in C.EXCLUSIONES]).fillna(0).astype(int)
t6["pct_excluidas"] = (100 * t6["motivo_principal"] / max(len(exc), 1)).round(2)
t6["presenta_condicion"] = [int(exc["COND_" + n.upper()].sum()) for n in t6.index]
t6 = t6.reset_index().rename(columns={"index": "condicion"})
exc_coh = pd.crosstab(exc["COHORTE"], exc["MOTIVO_EXCLUSION"]).reset_index()
multi = int((exc["N_CONDICIONES"] > 1).sum())

# ---------------------------------------------------------------- 3. conocidas vs desconocidas
sel = panel[~panel["EXCLUIDA"]].copy()
sel["GRUPO"] = np.where(sel["VERIFICABLE"], "conocida", "desconocida")
preds = [p for p in C.PREDICTORES if p in sel.columns]
faltan = [p for p in C.PREDICTORES if p not in sel.columns]
if faltan:
    log.warning("Predictores no encontrados (se omiten): %s", faltan)

num, cat = [], []
for p in preds:
    x = a_numero(sel[p])
    if x.notna().mean() >= 0.9 * sel[p].notna().mean() and sel[p].notna().any():
        sel[p + "__num"] = x; num.append(p)
    else:
        sel[p + "__cat"] = sel[p].astype("string").str.strip().str.upper(); cat.append(p)

filas = []
for coh, g in list(sel.groupby("COHORTE")) + [("Total", sel)]:
    k, u = g[g["GRUPO"] == "conocida"], g[g["GRUPO"] == "desconocida"]
    for p in num:
        a, b = k[p + "__num"], u[p + "__num"]
        sd = np.sqrt((a.var() + b.var()) / 2) if len(a) > 1 and len(b) > 1 else np.nan
        filas.append({"cohorte": coh, "predictor": p, "tipo": "numérico", "categoria": "",
                      "n_conocidas": len(k), "n_desconocidas": len(u),
                      "cobertura_conocidas_pct": 100 * a.notna().mean() if len(a) else np.nan,
                      "cobertura_desconocidas_pct": 100 * b.notna().mean() if len(b) else np.nan,
                      "media_conocidas": a.mean(), "media_desconocidas": b.mean(),
                      "mediana_conocidas": a.median(), "mediana_desconocidas": b.median(),
                      "p25_conocidas": a.quantile(.25), "p75_conocidas": a.quantile(.75),
                      "p25_desconocidas": b.quantile(.25), "p75_desconocidas": b.quantile(.75),
                      "SMD": (b.mean() - a.mean()) / sd if sd and sd > 0 else np.nan})
    for p in cat:
        a, b = k[p + "__cat"], u[p + "__cat"]
        top = sel[p + "__cat"].value_counts().index[:15]
        for c in top:
            pa = (a == c).mean() if len(a) else np.nan
            pb = (b == c).mean() if len(b) else np.nan
            pm = (pa + pb) / 2 if pd.notna(pa) and pd.notna(pb) else np.nan
            smd = (pb - pa) / np.sqrt(pm * (1 - pm)) if pd.notna(pm) and 0 < pm < 1 else np.nan
            filas.append({"cohorte": coh, "predictor": p, "tipo": "categórico", "categoria": c,
                          "n_conocidas": len(k), "n_desconocidas": len(u),
                          "cobertura_conocidas_pct": 100 * a.notna().mean() if len(a) else np.nan,
                          "cobertura_desconocidas_pct": 100 * b.notna().mean() if len(b) else np.nan,
                          "prop_conocidas_pct": 100 * pa, "prop_desconocidas_pct": 100 * pb, "SMD": smd})
contraste = pd.DataFrame(filas).round(4)
resumen_smd = (contraste[contraste["cohorte"] != "Total"].assign(abs_smd=lambda d: d["SMD"].abs())
               .groupby(["predictor", "categoria"]).agg(cohortes=("cohorte", "nunique"),
               smd_min=("SMD", "min"), smd_max=("SMD", "max"), max_abs_smd=("abs_smd", "max"),
               cohortes_abs_smd_mayor_0_1=("abs_smd", lambda s: int((s > 0.1).sum()))).reset_index().round(4))

# ---------------------------------------------------------------- 4. modelo de observabilidad
res_modelo = {"estado": "no ejecutado"}
sel["P_OBS"] = np.nan
sel["PESO_IPW"] = np.nan
X_cols = [p + "__num" for p in num] + [p + "__cat" for p in cat]
if X_cols:
    pre = ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()),
         [p + "__num" for p in num]),
        ("cat", make_pipeline(SimpleImputer(strategy="constant", fill_value="FALTANTE"),
                              OneHotEncoder(handle_unknown="ignore", min_frequency=50)),
         [p + "__cat" for p in cat]),
    ])
    modelo = make_pipeline(pre, LogisticRegression(max_iter=5000))
    dev = sel["PARTICION"] == "desarrollo"
    Xd = sel.loc[dev, X_cols].astype(object).where(sel.loc[dev, X_cols].notna(), np.nan)
    yd = sel.loc[dev, "VERIFICABLE"].astype(int)
    if yd.nunique() == 2:
        cv = StratifiedKFold(5, shuffle=True, random_state=C.SEMILLA)
        p_cv = cross_val_predict(modelo, Xd, yd, cv=cv, method="predict_proba")[:, 1]
        modelo.fit(Xd, yd)
        Xa = sel[X_cols].astype(object).where(sel[X_cols].notna(), np.nan)
        sel["P_OBS"] = modelo.predict_proba(Xa)[:, 1]
        sel.loc[dev, "P_OBS"] = p_cv  # fuera de muestra en desarrollo
        p = sel["P_OBS"].clip(0.02, 1)
        tasa = sel.groupby("COHORTE")["VERIFICABLE"].transform("mean")
        sel["PESO_IPW"] = np.where(sel["VERIFICABLE"], tasa / p, np.nan)  # pesos estabilizados
        auc = {"desarrollo_cv5": roc_auc_score(yd, p_cv)}
        for part in ["separacion", "validacion", "prueba"]:
            m = sel["PARTICION"] == part
            if m.any() and sel.loc[m, "VERIFICABLE"].nunique() == 2:
                auc[part] = roc_auc_score(sel.loc[m, "VERIFICABLE"], sel.loc[m, "P_OBS"])
        w = sel.loc[sel["VERIFICABLE"], "PESO_IPW"]
        res_modelo = {"estado": "ejecutado", "predictores": num + cat,
                      "auc_observabilidad": {k: round(v, 4) for k, v in auc.items()},
                      "pesos_ipw": {"min": round(w.min(), 4), "p50": round(w.median(), 4),
                                    "p99": round(w.quantile(.99), 4), "max": round(w.max(), 4),
                                    "n_efectivo_kish": round(w.sum() ** 2 / (w ** 2).sum(), 1),
                                    "n_verificables": int(len(w))},
                      "interpretacion": ("AUC cercano a 0,5 = observabilidad poco relacionada con los "
                                         "predictores; AUC alto = selección fuerte. Supuesto: ausencia "
                                         "dependiente solo de variables observadas (MAR).")}
        log.info("Modelo de observabilidad: %s", res_modelo["auc_observabilidad"])
    else:
        res_modelo = {"estado": "no ejecutado: una sola clase de observabilidad en desarrollo"}

# ---------------------------------------------------------------- salidas
cols_panel = [C.COL_OPERACION, "COHORTE", "CORTE", "PARTICION", "EXCLUIDA", "MOTIVO_EXCLUSION",
              "ESTADO_RESULTADO", "VERIFICABLE", "Y", "P_OBS", "PESO_IPW"]
cols_panel += [c for c in [C.COL_CUENTA, C.COL_GESTOR_INI, C.COL_GESTOR_FIN, C.COL_SALDO, C.COL_MONEDA,
                           C.COL_FECHA_INI] if c and c in panel.columns and c not in cols_panel]
cols_panel += [p for p in preds if p not in cols_panel]
out = panel[[c for c in cols_panel if c in panel.columns and c not in ("P_OBS", "PESO_IPW")]].copy()
out = out.join(sel[["P_OBS", "PESO_IPW"]])
out.to_csv(C.DIR_SALIDA / "panel.csv.gz", index=False, compression="gzip")

escribir_excel(C.DIR_SALIDA / "02_observabilidad.xlsx", {
    "T5_embudo_cohorte": emb, "embudo_particion": emb_part,
    "T6_exclusiones": t6, "exclusiones_cohorte": exc_coh,
    "contraste_conocidas_desconoc": contraste, "resumen_SMD": resumen_smd,
}, notas=[
    "O03/O12. Embudo final, exclusiones y contraste de observabilidad.",
    "Las desconocidas (sin vínculo, LIB nulo/inválido o conflicto de clave) no se convierten en negativas.",
    "Cotas de prevalencia: inferior = todas las desconocidas negativas; superior = todas positivas. Son descriptivas, no etiquetas.",
    "SMD = (media desconocidas − media conocidas)/DE combinada. |SMD| > 0,1 suele considerarse desbalance relevante.",
    f"Observaciones excluidas con más de una condición: {multi}.",
    "Criterio de aceptación O03: tabla por cohorte con regla, prevalencia y contraste conocidas/desconocidas publicada.",
    "Criterio de aceptación O12: comparación por cohorte + cobertura + sensibilidad IPW (ver 02_resumen.json y panel.csv.gz).",
])
guardar_json(C.DIR_SALIDA / "02_resumen.json", {
    "embudo_total": tot.to_dict(), "exclusiones": t6.to_dict(orient="records"),
    "excluidas_con_varias_condiciones": multi, "modelo_observabilidad": res_modelo,
    "predictores_omitidos": faltan})
log.info("Listo: 02_observabilidad.xlsx y panel.csv.gz")
