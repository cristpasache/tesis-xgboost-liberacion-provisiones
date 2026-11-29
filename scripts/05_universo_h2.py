"""
O06 / O07 — Reconstrucción del universo de H2 (cuentas, gestor, cupo) y de la referencia
reproducible inspirada en saldo.
1. Por cohorte M: cuentas con todas sus operaciones de interés verificables, gestor final
   único, cupo determinable; pérdidas por regla (sin imputar ni recortar por desempeño).
2. Cupo por bloque b = (gestor final, cohorte): cuentas de Q_b cuya gestión del mes (mejor reacción del cliente) es válida
   (reacción 01–05, canal domiciliario, con gestión, fecha en M+1). k_b = min(C_b, |Q_b|).
3. Referencia de saldo: saldo agregado por cuenta, chequeo de moneda mixta y empates,
   orden reproducible (saldo desc., id de cuenta asc.).
4. Captura esperada con orden aleatorio (margen real de mejora) y escenarios exploratorios
   de cupo del 10 %, 20 % y 30 % de Q_b. No modifican H2 ni son contrastes confirmatorios.
5. Congela el protocolo en salidas/protocolo_h2.json con su huella SHA-256.
Regla del código 08 (fijada antes de ver la prueba): la cuenta cuya gestión del mes tiene
código 08 sale de Q_b como pérdida informada y el bloque del gestor sigue evaluable. Descartar
el bloque completo se informa como sensibilidad.
Para no exponer la prueba, la captura de la referencia solo se calcula en desarrollo y
validación; en prueba se informan universo y cupos, sin resultados.
"""
import hashlib
import json
import re
import sys

import numpy as np
import pandas as pd

import config as C
from comun import a_numero, escribir_excel, guardar_json, leer_csv, logger, norm_txt, parse_fecha

log = logger("05_universo_h2")
req = {"COL_CUENTA": C.COL_CUENTA, "COL_GESTOR_FIN": C.COL_GESTOR_FIN}
falt = [k for k, v in req.items() if not v]
if falt:
    log.error("Configura %s en config.py para reconstruir H2.", falt)
    sys.exit(1)

panel = pd.read_csv(C.DIR_SALIDA / "panel.csv.gz", parse_dates=["CORTE"], low_memory=False,
                    dtype={C.COL_OPERACION: str, C.COL_CUENTA: str, C.COL_GESTOR_FIN: str})
for c in (C.COL_CUENTA, C.COL_GESTOR_FIN):
    if c not in panel.columns:
        log.error("La columna %s no está en panel.csv.gz; vuelve a correr 02 tras configurarla.", c)
        sys.exit(1)
sel = panel[~panel["EXCLUIDA"]].copy()
sel["_CTA"] = sel[C.COL_CUENTA].astype("string").str.strip()
sel["_GES"] = norm_txt(sel[C.COL_GESTOR_FIN])

# ---------------------------------------------------------------- 1. cuentas y pérdidas
cta = sel.groupby(["CORTE", "COHORTE", "PARTICION", "_CTA"]).agg(
    n_operaciones=(C.COL_OPERACION, "nunique"),
    n_verificables=("VERIFICABLE", "sum"),
    n_gestores=("_GES", lambda s: s.dropna().nunique()),
    gestor_faltante=("_GES", lambda s: s.isna().any()),
    gestor=("_GES", lambda s: s.dropna().iloc[0] if s.dropna().nunique() == 1 else pd.NA),
    eventos=("Y", "sum"),
).reset_index()
cta["completa"] = cta["n_verificables"] == cta["n_operaciones"]
cta["gestor_unico"] = (cta["n_gestores"] == 1) & ~cta["gestor_faltante"]
cta["motivo_perdida"] = np.select(
    [cta["_CTA"].isna(), ~cta["completa"], cta["gestor_faltante"] & (cta["n_gestores"] == 0),
     ~cta["gestor_unico"]],
    ["sin id de cuenta", "resultado incompleto", "gestor faltante", "gestor discordante"], default="")

# ---------------------------------------------------------------- 2. cupo desde gestión
DESFASE = int(getattr(C, "GESTION_DESFASE", 1))
G_CAPITAL = getattr(C, "G_CAPITAL", None)
G_GESTOR = getattr(C, "G_GESTOR", None)


def periodo(corte, desfase):
    corte = pd.Timestamp(corte)
    return corte + pd.offsets.MonthEnd(desfase) if desfase else corte

gest = []
for corte, archivo in C.GESTION.items():
    if not (C.DIR_GESTION / archivo).exists():
        log.warning("No existe %s: ese período de gestión se omite", C.DIR_GESTION / archivo); continue
    g = leer_csv(C.DIR_GESTION / archivo)
    falt = [c for c in (C.G_CUENTA, C.G_FECHA, C.G_REACCION, C.G_CANAL, C.G_EXISTE) if c and c not in g.columns]
    if falt:
        log.error("Gestión %s: faltan columnas %s", archivo, falt); sys.exit(1)
    g["PERIODO_GESTION"] = pd.Timestamp(corte)
    gest.append(g)
if not gest:
    log.error("Configura GESTION en config.py (período de gestión -> archivo)."); sys.exit(1)
g = pd.concat(gest, ignore_index=True)
g["_CTA"] = g[C.G_CUENTA].astype("string").str.strip()
g["_FECHA"] = parse_fecha(g[C.G_FECHA])
# el código puede venir como "1", "01" o "01 - CONTACTO ...": se toman los dígitos iniciales
g["_REAC"] = g[C.G_REACCION].astype("string").str.extract(r"^\s*(\d{1,2})", expand=False).str.zfill(2)
g["_CANAL"] = norm_txt(g[C.G_CANAL]) if C.G_CANAL else pd.Series("NO EXIGIDO", index=g.index, dtype="string")
g["_EXISTE"] = norm_txt(g[C.G_EXISTE]) if C.G_EXISTE else pd.Series("NO EXIGIDO", index=g.index, dtype="string")
g["_CAPITAL_G"] = a_numero(g[G_CAPITAL]) if G_CAPITAL and G_CAPITAL in g.columns else np.nan
g["_GESTOR_G"] = norm_txt(g[G_GESTOR]) if G_GESTOR and G_GESTOR in g.columns else pd.NA
n_bruto = len(g)
g = g.drop_duplicates(["PERIODO_GESTION", "_CTA", "_FECHA", "_REAC", "_CANAL", "_EXISTE"])
copias = n_bruto - len(g)
g = g.sort_values(["PERIODO_GESTION", "_CTA", "_FECHA"])
ult = g.groupby(["PERIODO_GESTION", "_CTA"]).tail(1)
empate = g.merge(ult[["PERIODO_GESTION", "_CTA", "_FECHA"]], on=["PERIODO_GESTION", "_CTA", "_FECHA"])
emp = empate.groupby(["PERIODO_GESTION", "_CTA"]).size()
discord = set(emp[emp > 1].index)
ult = ult.set_index(["PERIODO_GESTION", "_CTA"])
ult["estado_gestion"] = np.select(
    [ult.index.isin(discord), ult["_REAC"] == "08",
     ult["_REAC"].isin(C.REACCIONES_VALIDAS)
     & (ult["_CANAL"].str.contains("|".join(re.escape(v.upper()) for v in C.VALORES_CANAL_DOMICILIARIO),
                                   regex=True, na=False) | (not C.G_CANAL))
     & (ult["_EXISTE"].isin({v.upper() for v in C.VALORES_CON_GESTION}) | (not C.G_EXISTE))
     & ult["_FECHA"].notna()],
    ["indeterminada (empate discordante)", "indeterminada (código 08)", "valida"], default="no valida")
# motivo por el que la gestión del mes no es válida (diagnóstico; una fila puede fallar en varios criterios)
_canal_ok = (ult["_CANAL"].str.contains("|".join(re.escape(v.upper()) for v in C.VALORES_CANAL_DOMICILIARIO),
                                        regex=True, na=False) | (not C.G_CANAL))
_exist_ok = (ult["_EXISTE"].isin({v.upper() for v in C.VALORES_CON_GESTION}) | (not C.G_EXISTE))
diag_validez = pd.DataFrame({
    "periodo_gestion": ult.index.get_level_values(0).strftime("%Y-%m"),
    "reaccion_no_01_05": ~ult["_REAC"].isin(C.REACCIONES_VALIDAS),
    "canal_no_domiciliario": ~_canal_ok, "sin_gestion": ~_exist_ok, "fecha_nula": ult["_FECHA"].isna(),
    "valida": ult["estado_gestion"] == "valida"}).groupby("periodo_gestion").agg(
    cuentas=("valida", "size"), validas=("valida", "sum"), reaccion_no_01_05=("reaccion_no_01_05", "sum"),
    canal_no_domiciliario=("canal_no_domiciliario", "sum"), sin_gestion=("sin_gestion", "sum"),
    fecha_nula=("fecha_nula", "sum")).reset_index()
diag_validez["pct_validas"] = (100 * diag_validez["validas"] / diag_validez["cuentas"]).round(2)
log.info("Validez de la gestión del mes (mejor reacción del cliente) por período:\n%s", diag_validez.to_string(index=False))
if diag_validez["validas"].sum() == 0:
    log.error("Ninguna gestión del mes es válida: revisa G_REACCION, G_CANAL, G_EXISTE y sus valores en config.")
reac_valores = (g[C.G_REACCION].astype("string").value_counts().head(15)
                .rename_axis("valor_reaccion").reset_index(name="filas"))
ult = ult.reset_index()

# ---- verificación de la alineación cohorte -> período de gestión (por cuenta, sin sumar el capital consolidado)
alineacion = pd.DataFrame()
if C.COL_SALDO and C.COL_SALDO in sel.columns and G_CAPITAL:
    cap_e = (sel.assign(_S=a_numero(sel[C.COL_SALDO])).groupby(["CORTE", "_CTA"])["_S"].sum().reset_index())
    filas = []
    for d in (0, 1):
        x = cap_e.assign(PERIODO_GESTION=cap_e["CORTE"].map(lambda c: periodo(c, d))).merge(
            ult[["PERIODO_GESTION", "_CTA", "_CAPITAL_G"]], on=["PERIODO_GESTION", "_CTA"], how="left")
        con = x["_CAPITAL_G"].notna()
        rel = (x["_S"] - x["_CAPITAL_G"]).abs() / x["_CAPITAL_G"].abs().replace(0, np.nan)
        for coh, gx in x.assign(_rel=rel, _con=con).groupby(x["CORTE"].dt.strftime("%Y-%m")):
            filas.append({"cohorte": coh, "desfase": d, "cuentas_efectividad": len(gx),
                          "cuentas_halladas_en_gestion_pct": round(100 * gx["_con"].mean(), 2),
                          "capital_coincide_1pct": round(100 * (gx["_rel"] <= 0.01).sum() / max(gx["_con"].sum(), 1), 2)})
    alineacion = pd.DataFrame(filas)
    alineacion["lectura"] = np.where(
        alineacion["desfase"] == 0,
        "gestión y efectividad del mismo mes: verifica que describen la misma asignación",
        "gestión del mes del resultado (M+1, regla de H2): incluye cuentas que no pasan a M+1")
    res_al = alineacion.groupby("desfase")[["cuentas_halladas_en_gestion_pct", "capital_coincide_1pct"]].median()
    log.info("Alineación (mediana por cohorte):\n%s", res_al.to_string())
    log.info("Lectura: si el desfase 0 concilia casi todo, gestión del mes P describe la misma asignación que "
             "efectividad P. Como LIB(M+1) se mide en el extracto M+1, el cupo de la cohorte M se toma de la gestión "
             "de M+1 (GESTION_DESFASE = 1). Un desfase 1 más bajo es esperable: el 24 % de operaciones no pasa a M+1.")

cta["PERIODO_GESTION"] = cta["CORTE"].map(lambda c: periodo(c, DESFASE))
cta = cta.merge(ult[["PERIODO_GESTION", "_CTA", "_FECHA", "estado_gestion", "_GESTOR_G"]],
                on=["PERIODO_GESTION", "_CTA"], how="left")
conc_gestor = pd.DataFrame()
if G_GESTOR:
    # misma asignación: gestor final de efectividad P vs. USUARIO_FIN de gestión P
    g0 = cta[["CORTE", "COHORTE", "_CTA", "gestor"]].assign(PERIODO_GESTION=cta["CORTE"]).merge(
        ult[["PERIODO_GESTION", "_CTA", "_GESTOR_G"]].rename(columns={"_GESTOR_G": "_G0"}),
        on=["PERIODO_GESTION", "_CTA"], how="inner")
    m = g0["_G0"].notna() & g0["gestor"].notna()
    conc_gestor = (g0[m].assign(coincide=lambda d: d["_G0"] == d["gestor"])
                   .groupby("COHORTE")["coincide"].agg(cuentas="size", coinciden="sum").reset_index())
    conc_gestor["pct_coincide"] = (100 * conc_gestor["coinciden"] / conc_gestor["cuentas"]).round(2)
    conc_gestor["comparacion"] = "efectividad P vs gestión P (misma asignación)"
    log.info("Concordancia de gestor (misma asignación), mediana: %.2f %%", conc_gestor["pct_coincide"].median())
fuera = cta["_FECHA"].notna() & ((cta["_FECHA"] > cta["PERIODO_GESTION"]) |
                                  (cta["_FECHA"] < cta["PERIODO_GESTION"] - pd.offsets.MonthBegin(1)))
cta.loc[fuera & (cta["estado_gestion"] == "valida"), "estado_gestion"] = "no valida (fecha fuera de M+1)"
cta["estado_gestion"] = cta["estado_gestion"].fillna("sin registro de gestión")
# Código 08: la cuenta sale de Q_b como pérdida informada (el bloque sigue evaluable)
es08 = (cta["motivo_perdida"] == "") & (cta["estado_gestion"] == "indeterminada (código 08)")
cta.loc[es08, "motivo_perdida"] = "código 08 (cupo indeterminado)"
cta["en_Q"] = cta["motivo_perdida"] == ""
n08_bloque = (cta[es08].groupby(["COHORTE", "gestor"]).size().rename("cuentas_08_excluidas").reset_index())

q = cta[cta["en_Q"]]
bloques = q.groupby(["COHORTE", "PARTICION", "gestor"]).agg(
    cuentas_Q=("_CTA", "nunique"),
    C_ultima=("estado_gestion", lambda s: int((s == "valida").sum())),  # gestión del mes válida (mejor reacción del cliente)
    indeterminadas=("estado_gestion", lambda s: int(s.str.startswith("indeterminada").sum())),
    operaciones=("n_operaciones", "sum"), eventos=("eventos", "sum")).reset_index()
bloques["k_b"] = np.minimum(bloques["C_ultima"], bloques["cuentas_Q"])
bloques = bloques.merge(n08_bloque, on=["COHORTE", "gestor"], how="left")
bloques["cuentas_08_excluidas"] = bloques["cuentas_08_excluidas"].fillna(0).astype(int)
bloques["estado_bloque"] = np.select(
    [bloques["indeterminadas"] > 0, bloques["k_b"] == 0],
    ["no evaluable (empate discordante)", "sin cupo (k_b = 0)"], default="evaluable")
# sensibilidad: regla anterior (cualquier cuenta 08 invalida el bloque completo)
bloques["estado_bloque_sens_regla_bloque"] = np.where(
    (bloques["estado_bloque"] == "evaluable") & (bloques["cuentas_08_excluidas"] > 0),
    "no evaluable (regla de bloque por 08)", bloques["estado_bloque"])
# Cupo histórico ex ante (sensibilidad prevista en la tesis): mediana del cupo C_b de cada gestor en las
# cohortes de desarrollo (meses ausentes no cuentan como cero). Se conoce antes de asignar las cohortes
# posteriores; solo se aplica fuera de desarrollo. Gestor sin historia en desarrollo = sin cupo histórico.
_med_dev = (bloques[bloques["PARTICION"] == "desarrollo"].groupby("gestor")["C_ultima"].median())
bloques["k_hist"] = np.where(bloques["PARTICION"] == "desarrollo", np.nan,
                             np.minimum(bloques["gestor"].map(_med_dev), bloques["cuentas_Q"]))
bloques["k_hist"] = np.floor(bloques["k_hist"])
bloques.loc[bloques["PARTICION"] == "prueba", "eventos"] = np.nan  # no exponer la prueba

perd = (cta.assign(motivo=cta["motivo_perdida"].replace("", "en Q_b"))
        .pivot_table(index="COHORTE", columns="motivo", values="_CTA", aggfunc="count", fill_value=0).reset_index())
res_bloq = bloques.groupby("COHORTE").agg(
    bloques=("gestor", "size"), bloques_evaluables=("estado_bloque", lambda s: int((s == "evaluable").sum())),
    bloques_evaluables_sens_regla_bloque=("estado_bloque_sens_regla_bloque", lambda s: int((s == "evaluable").sum())),
    cuentas_08_excluidas=("cuentas_08_excluidas", "sum"),
    cuentas_Q=("cuentas_Q", "sum"), cupo_total_k=("k_b", "sum")).reset_index()
res_bloq["cupo_sobre_Q_pct"] = (100 * res_bloq["cupo_total_k"] / res_bloq["cuentas_Q"]).round(2)
_kh = bloques[bloques["PARTICION"] != "desarrollo"].groupby("COHORTE").agg(
    bloques_con_cupo_historico=("k_hist", lambda s: int(s.notna().sum())),
    cupo_historico_total=("k_hist", "sum"))
res_bloq = res_bloq.merge(_kh, on="COHORTE", how="left")
res_bloq["cupo_historico_sobre_Q_pct"] = (100 * res_bloq["cupo_historico_total"] / res_bloq["cuentas_Q"]).round(2)
res_bloq["cupo_historico_sobre_reconstruido_pct"] = (100 * res_bloq["cupo_historico_total"] / res_bloq["cupo_total_k"]).round(2)

# ---------------------------------------------------------------- 3. referencia de saldo
ref_diag, ref_cap, ref_esc, ref_esc_res, ref_hist = (pd.DataFrame() for _ in range(5))
if C.COL_SALDO and C.COL_SALDO in sel.columns:
    sel["_SALDO"] = a_numero(sel[C.COL_SALDO])
    agg = {"saldo_agregado": ("_SALDO", "sum"), "saldo_nulo": ("_SALDO", lambda s: s.isna().any())}
    if C.COL_MONEDA and C.COL_MONEDA in sel.columns:
        agg["monedas"] = (C.COL_MONEDA, lambda s: s.dropna().nunique())
    s = sel.groupby(["CORTE", "_CTA"]).agg(**agg).reset_index()
    cta = cta.merge(s, on=["CORTE", "_CTA"], how="left")
    q = cta[cta["en_Q"]].copy()
    q["empate_saldo"] = q.duplicated(["COHORTE", "gestor", "saldo_agregado"], keep=False)
    ref_diag = q.groupby("COHORTE").agg(
        cuentas=("_CTA", "size"), saldo_nulo=("saldo_nulo", "sum"),
        moneda_mixta=("monedas", lambda x: int((x > 1).sum())) if "monedas" in q else ("_CTA", lambda x: np.nan),
        cuentas_en_empate=("empate_saldo", "sum")).reset_index()
    q = q.sort_values(["COHORTE", "gestor", "saldo_agregado", "_CTA"], ascending=[True, True, False, True])
    q["orden"] = q.groupby(["COHORTE", "gestor"]).cumcount() + 1
    q = q.merge(bloques[["COHORTE", "gestor", "k_b", "estado_bloque"]], on=["COHORTE", "gestor"])
    q["seleccionada"] = q["orden"] <= q["k_b"]
    q = q.merge(bloques[["COHORTE", "gestor", "cuentas_Q"]], on=["COHORTE", "gestor"])
    ev = q[(q["estado_bloque"] == "evaluable") & q["PARTICION"].isin(["desarrollo", "validacion"])].copy()

    def captura_por_cohorte(d, k_col, etiqueta):
        """Captura de la referencia de saldo y captura ESPERADA con orden aleatorio dentro del bloque.
        Azar: cada cuenta de Q_b se elige con probabilidad k_b/|Q_b| => E[capturados] = Σ T_cuenta·k_b/|Q_b|."""
        sel_ref = d["orden"] <= d[k_col]
        p_azar = (d[k_col] / d["cuentas_Q"]).clip(upper=1)
        T = d["eventos"].sum()
        cap_ref = d.loc[sel_ref, "eventos"].sum() / T if T else np.nan
        cap_azar = (d["eventos"] * p_azar).sum() / T if T else np.nan
        return pd.Series({
            "escenario": etiqueta, "cuentas_Q": len(d), "cupo_k": int(d.groupby("gestor")[k_col].first().sum()),
            "cupo_sobre_Q_pct": round(100 * d.groupby("gestor")[k_col].first().sum() / len(d), 2) if len(d) else np.nan,
            "eventos_universo": T, "eventos_capturados_referencia": d.loc[sel_ref, "eventos"].sum(),
            "captura_referencia": cap_ref, "captura_esperada_azar": cap_azar,
            "ganancia_referencia_sobre_azar_pp": 100 * (cap_ref - cap_azar) if T else np.nan,
            "margen_maximo_sobre_referencia_pp": 100 * (1 - cap_ref) if T else np.nan,
            "operaciones_seleccionadas": d.loc[sel_ref, "n_operaciones"].sum(),
            "cuentas_seleccionadas": int(sel_ref.sum())})

    filas = [captura_por_cohorte(d, "k_b", "principal: cupo reconstruido").rename(coh)
             for coh, d in ev.groupby("COHORTE")]
    ref_cap = pd.DataFrame(filas).rename_axis("COHORTE").reset_index().round(4)
    # escenarios exploratorios: k = ceil(p·|Q_b|) por bloque (no confirmatorios)
    esc = []
    for pct in (0.10, 0.20, 0.30):
        ev["_k_esc"] = np.ceil(pct * ev["cuentas_Q"]).astype(int)
        for coh, d in ev.groupby("COHORTE"):
            esc.append(captura_por_cohorte(d, "_k_esc", f"exploratorio: {int(pct * 100)} % de Q_b").rename(coh))
    ref_esc = pd.DataFrame(esc).rename_axis("COHORTE").reset_index().round(4)
    ref_esc_res = ref_esc.groupby("escenario")[["captura_referencia", "captura_esperada_azar",
                                                "ganancia_referencia_sobre_azar_pp"]].mean().round(4).reset_index()
    ref_esc_res = pd.concat([ref_cap.groupby("escenario")[["captura_referencia", "captura_esperada_azar",
                                                           "ganancia_referencia_sobre_azar_pp"]].mean().round(4).reset_index(),
                             ref_esc_res], ignore_index=True)
    # sensibilidad de capacidad ex ante: cupo histórico (solo validación, con historia de desarrollo)
    ev_val = ev[ev["PARTICION"] == "validacion"].merge(bloques[["COHORTE", "gestor", "k_hist"]], on=["COHORTE", "gestor"], how="left")
    sin_hist = ev_val[ev_val["k_hist"].isna()]
    ev_val = ev_val[ev_val["k_hist"].notna()].copy()
    ev_val["_k_hist"] = ev_val["k_hist"].astype(int)
    ev_val["_k_rec"] = ev_val["k_b"].astype(int)
    filas_h = []
    for coh, d in ev_val.groupby("COHORTE"):
        filas_h.append(captura_por_cohorte(d, "_k_hist", "sensibilidad: cupo histórico (mediana de desarrollo)").rename(coh))
        filas_h.append(captura_por_cohorte(d, "_k_rec", "principal en el mismo universo (gestores con historia)").rename(coh))
    ref_hist = pd.DataFrame(filas_h).rename_axis("COHORTE").reset_index().round(4)
    ref_hist["cuentas_sin_historia_excluidas"] = ref_hist["COHORTE"].map(sin_hist.groupby("COHORTE").size()).fillna(0).astype(int)
    ref_esc_res = pd.concat([ref_esc_res, ref_hist[ref_hist["escenario"].str.startswith("sensibilidad")]
                             .groupby("escenario")[["captura_referencia", "captura_esperada_azar",
                                                    "ganancia_referencia_sobre_azar_pp"]].mean().round(4).reset_index()],
                            ignore_index=True)
    log.info("Captura media (desarrollo y validación) por escenario:\n%s", ref_esc_res.to_string(index=False))
    log.info("Cupo histórico en validación (mediana de desarrollo):\n%s",
             ref_hist[["COHORTE", "escenario", "cupo_sobre_Q_pct", "captura_referencia", "captura_esperada_azar"]].to_string(index=False))
else:
    log.warning("COL_SALDO no configurada: se omite la referencia de saldo.")

# ---------------------------------------------------------------- 4. protocolo congelado
protocolo = {
    "unidad_resultado": "operación (CUENTAOPERACION)", "unidad_seleccion": "cuenta agrupadora (CUENTA)",
    "cruce_gestion": f"por CUENTA; cohorte M con gestión del período M+{DESFASE}; gestión del mes resuelta por el reporte de cobertura: mejor reacción del cliente (código más bajo; a igualdad, la más reciente), sin reacciones telefónicas",
    "universo_Q_b": "cuentas con todas sus operaciones de interés verificables y gestor final único en M",
    "atribucion": "gestor final único de todas las operaciones de interés de la cuenta en M; faltante o discordante = pérdida",
    "cupo": {"fuente": "gestión del mes M+1 por cliente (mejor reacción), asignada a sus cuentas en el reporte de gestión; CON GESTIÓN = al menos una gestión domiciliaria 01–05 en el mes",
             "columnas_gestion": {"cuenta": C.G_CUENTA, "fecha": C.G_FECHA, "reaccion": C.G_REACCION,
                                  "canal": C.G_CANAL, "existencia": C.G_EXISTE},
             "valida": {"reacciones": sorted(C.REACCIONES_VALIDAS),
                        "canal": sorted(C.VALORES_CANAL_DOMICILIARIO) if C.G_CANAL else "no exigido (sin columna)",
                        "con_gestion": sorted(C.VALORES_CON_GESTION) if C.G_EXISTE else "no exigido (sin columna)",
                        "fecha": "dentro de M+1"},
             "indeterminada": ["código 08", "empate discordante de última fecha"],
             "regla_codigo_08": "la cuenta sale de Q_b como pérdida informada; el bloque sigue evaluable "
                                "(sensibilidad: descartar el bloque completo)",
             "regla_empate_discordante": "bloque no evaluable para todas las estrategias",
             "k_b": "min(C_b, |Q_b|)"},
    "referencia_azar": "captura esperada con selección aleatoria de k_b cuentas en cada bloque: Σ T·k_b/|Q_b| / ΣT",
    "escenarios_exploratorios": {"cupos": ["10 %", "20 %", "30 % de Q_b (k = techo(p·|Q_b|))"],
                                 "alcance": "exploratorio; no modifica H2 ni se contrasta de forma confirmatoria"},
    "analisis_principal_H2": "cupo reconstruido k_b",
    "sensibilidad_capacidad_ex_ante": "cupo histórico = mediana de C_b del gestor en las cohortes de desarrollo "
                                      "(meses ausentes no cuentan como cero), acotado por |Q_b|; se aplica fuera de "
                                      "desarrollo; gestor sin historia queda fuera de esta sensibilidad",
    "puntaje_modelo": "suma de probabilidades de las operaciones de la cuenta; máximo como sensibilidad",
    "referencia": "saldo agregado de la cuenta en M (moneda y fecha verificables), orden descendente",
    "desempate": "id de cuenta ascendente",
    "metricas": {"captura": "ΣH/ΣT (micro)", "precision": "ΣH/ΣN_sel", "lift": "precision/(ΣT/ΣN)",
                 "rendimiento_por_cuenta": "ΣH/Σk (puede superar 1)"},
    "comparaciones": ["XGBoost vs referencia de saldo", "XGBoost vs regresión logística"],
    "ajuste": "Holm, alfa familiar 0,05, contrastes unilaterales",
}
txt = json.dumps(protocolo, ensure_ascii=False, sort_keys=True)
protocolo["sha256_protocolo"] = hashlib.sha256(txt.encode()).hexdigest()
guardar_json(C.DIR_SALIDA / "protocolo_h2.json", protocolo)

escribir_excel(C.DIR_SALIDA / "05_universo_h2.xlsx", {
    "perdidas_por_cohorte": perd, "resumen_bloques": res_bloq, "bloques_gestor_cohorte": bloques,
    "referencia_saldo_diagnostico": ref_diag, "referencia_saldo_captura_dev": ref_cap,
    "escenarios_cupo_exploratorio": ref_esc, "resumen_escenarios": ref_esc_res,
    "cupo_historico_validacion": ref_hist,
    "gestion_estado": cta["estado_gestion"].value_counts().rename_axis("estado").reset_index(name="cuentas"),
    "validez_ultima_gestion": diag_validez, "valores_reaccion": reac_valores,
    "alineacion_periodos": alineacion, "gestor_efectividad_vs_gestion": conc_gestor,
}, notas=[
    "Gestión se cruza por CUENTA. El reporte de cobertura resuelve una gestión por cliente y mes: la mejor reacción "
    "(código más bajo; a igualdad, la más reciente), sin reacciones telefónicas, y la asigna a las operaciones con el mayor "
    "DIAS_INI del cliente. Por eso CON GESTIÓN equivale a que el cliente recibió al menos una gestión domiciliaria 01–05 en el mes; "
    "las cuentas del cliente con menor atraso no aparecen en gestión y cuentan como sin gestión (cupo conservador).",
    "El CAPITAL de gestión es consolidado por cuenta: solo se usa para verificar la alineación de períodos y nunca se suma tras el cruce.",
    f"Desfase usado: cohorte M -> gestión de M+{DESFASE} (mes en que se mide LIB). alineacion_periodos: el desfase 0 verifica que gestión P y efectividad P describen la misma asignación; el desfase 1 es más bajo por construcción (24 % de operaciones no pasa a M+1).",
    "validez_ultima_gestion: cuentas por período y criterio que falla (reacción 01–05, canal domiciliario en REACCIÓN2, CON GESTIÓN en REACCIÓN3, fecha).",
    "gestor_efectividad_vs_gestion: USUARIO_FIN de efectividad P vs gestión P (misma asignación); descriptivo, la atribución de H2 sigue siendo la de efectividad.",
    "estado_bloque: 'sin cupo (k_b = 0)' = el gestor no tiene ninguna cuenta con gestión del mes válida; no aporta a la captura.",
    "Código 08: la cuenta sale de Q_b como pérdida informada y el bloque sigue evaluable (regla fijada antes de ver la prueba). "
    "estado_bloque_sens_regla_bloque y bloques_evaluables_sens_regla_bloque muestran la regla anterior como sensibilidad.",
    "captura_esperada_azar: captura esperada si se eligieran k_b cuentas al azar en cada bloque. La diferencia con 1 − captura "
    "de la referencia muestra el margen real de mejora con el cupo reconstruido.",
    "cupo_historico_validacion: sensibilidad de capacidad conocida al decidir (mediana del cupo del gestor en desarrollo), "
    "comparada con el cupo reconstruido en el mismo universo. k_hist también se informa por bloque (incluida la prueba, sin eventos).",
    "escenarios_cupo_exploratorio: cupos del 10 %, 20 % y 30 % de Q_b, solo desarrollo y validación. Exploratorios: "
    "no modifican H2 ni se contrastan de forma confirmatoria. El análisis principal sigue siendo el cupo reconstruido.",
    "O06/O07. Universo de H2, cupos por gestor–cohorte y referencia reproducible inspirada en saldo.",
    f"Gestión: {n_bruto} filas leídas, {copias} copias idénticas consolidadas; empates discordantes = indeterminados.",
    "Las pérdidas se informan por regla; no se recortan cuentas para favorecer estrategias ni se imputan resultados.",
    "En la partición de prueba no se muestran eventos ni captura (sin exposición previa al test).",
    "protocolo_h2.json contiene las reglas congeladas y su huella SHA-256: adjúntalo al protocolo que firmará el asesor/Cobranza.",
    "Criterio de aceptación O06: protocolo firmado + conciliación de cuentas, pérdidas y cupos por cohorte.",
    "Criterio de aceptación O07: fórmula, moneda/fecha, desempates y alcance de la referencia validados por Cobranza o el asesor.",
])
log.info("Listo: 05_universo_h2.xlsx y protocolo_h2.json (sha256 %s)", protocolo["sha256_protocolo"][:12])
