"""
O13 (y apoyo a O05) — Verificación del estimador de incertidumbre por simulación.
Genera paneles sintéticos con la estructura del conjunto de prueba (gestores, cuentas,
operaciones repetidas en los dos meses, reasignaciones, prevalencia, dependencia por
gestor) y dos puntajes intercambiables (diferencia poblacional NULA). En cada panel aplica
tres esquemas de remuestreo pareado:
  - gestor      : bootstrap por gestor (candidato principal de la tesis)
  - cuenta      : bootstrap por cuenta agrupadora
  - pigeonhole  : doble agrupamiento gestor × operación (Owen, 2007)
y registra la tasa de rechazo unilateral al 5 % y la cobertura del intervalo percentil 95 %
para la diferencia de AP (H1) y de captura bajo cupo (H2).
Criterio de aceptación (config): rechazo <= 0,06 y cobertura en [0,93; 0,97].
Uso:  python 06_simulacion_bootstrap.py            (configuración completa)
      python 06_simulacion_bootstrap.py --rapido   (prueba corta: 40 paneles, B = 200)
"""
import json
import sys
import time

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

import config as C
from comun import escribir_excel, guardar_json, logger

log = logger("06_simulacion_bootstrap")
RAPIDO = "--rapido" in sys.argv
N_PANELES = 40 if RAPIDO else C.SIM_PANELES
B = 200 if RAPIDO else C.SIM_B

ruta_est = C.DIR_SALIDA / "estructura_prueba.json"
if ruta_est.exists():
    E = json.load(open(ruta_est, encoding="utf-8"))["estructura"]
    origen = f"{ruta_est} (estimada con tus datos)"
else:
    E = dict(C.SIM_ESTRUCTURA_DEFECTO); origen = "config.SIM_ESTRUCTURA_DEFECTO"
G = int(E["gestores"]); A = int(E["cuentas_por_gestor"])
OPS = float(E["operaciones_por_cuenta_media"]); P_AMBOS = float(E["prop_operaciones_en_ambos_meses"])
P_REAS = float(E["prop_reasignadas"]); PREV = float(E["prevalencia"]); CUPO = float(E["cupo_prop"])
ICC_G = float(E.get("ICC_gestor", 0.03))
# varianzas en escala logit: gestor fijado por la ICC observada (aprox. latente)
S2_G = max(ICC_G, 0.005) * (np.pi ** 2 / 3) / max(1 - ICC_G, 0.5)
S2_CTA, S2_OP, S2_ERR, S2_ERR_G = 0.6, 0.8, 1.0, 0.15
log.info("Estructura (%s): %s | paneles=%d B=%d", origen, E, N_PANELES, B)


def generar(rng):
    """Panel de dos meses. Devuelve arrays por observación operación–mes."""
    filas = []
    op_id = 0
    cuentas = []
    for g in range(G):
        for a in range(A):
            k = 1 + rng.poisson(max(OPS - 1, 0))
            cuentas.append((g, len(cuentas), list(range(op_id, op_id + k))))
            op_id += k
    u_g = rng.normal(0, np.sqrt(S2_G), G)
    v_c = rng.normal(0, np.sqrt(S2_CTA), len(cuentas))
    w_o = rng.normal(0, np.sqrt(S2_OP), op_id)
    eg = rng.normal(0, np.sqrt(S2_ERR_G), (2, G))  # error de cada puntaje compartido por gestor
    for mes in (0, 1):
        for g, c, ops in cuentas:
            if mes == 1:
                if rng.random() > P_AMBOS:
                    continue
                if rng.random() < P_REAS:
                    g = int(rng.integers(G))
            for o in ops:
                filas.append((mes, g, c + mes * 0, o))
    f = np.array(filas)
    mes, gest, cta, op = f[:, 0], f[:, 1], f[:, 2], f[:, 3]
    eta = u_g[gest] + v_c[cta] + w_o[op]
    alfa = np.log(PREV / (1 - PREV)) - 0.0
    for _ in range(30):  # calibra el intercepto a la prevalencia
        p = 1 / (1 + np.exp(-(alfa + eta)))
        alfa += np.log(PREV / (1 - PREV)) - np.log(p.mean() / (1 - p.mean()))
    y = (rng.random(len(eta)) < 1 / (1 + np.exp(-(alfa + eta)))).astype(np.float64)
    sA = eta + eg[0, gest] + rng.normal(0, np.sqrt(S2_ERR), len(eta))
    sB = eta + eg[1, gest] + rng.normal(0, np.sqrt(S2_ERR), len(eta))
    bloque_cta = cta * 2 + mes  # cuenta–mes como unidad de selección
    return mes, gest, cta, op, y, sA, sB, bloque_cta


def seleccion(score, gest, mes, bloque_cta):
    """Top k cuentas por gestor–mes según suma de puntajes (k = CUPO × cuentas del bloque)."""
    d = pd.DataFrame({"g": gest, "m": mes, "b": bloque_cta, "s": 1 / (1 + np.exp(-score))})
    s = d.groupby(["g", "m", "b"])["s"].sum().reset_index()
    s["r"] = s.groupby(["g", "m"])["s"].rank(ascending=False, method="first")
    s["n"] = s.groupby(["g", "m"])["b"].transform("size")
    elegidas = set(s.loc[s["r"] <= np.ceil(CUPO * s["n"]), "b"])
    return np.isin(bloque_cta, list(elegidas)).astype(np.float64)


def ap_ponderada(orden, y, W):
    """AP para varias filas de pesos W (B × n) con el orden fijo del puntaje (desc.)."""
    yo, Wo = y[orden], W[:, orden]
    tp = np.cumsum(Wo * yo, axis=1)
    tot = np.cumsum(Wo, axis=1)
    prec = np.divide(tp, tot, out=np.zeros_like(tp), where=tot > 0)
    num = (prec * Wo * yo).sum(axis=1)
    den = (Wo * yo).sum(axis=1)
    return np.divide(num, den, out=np.full_like(num, np.nan), where=den > 0)


def pesos(esquema, rng, gest, cta, op, nb):
    if esquema == "gestor":
        cg = rng.multinomial(G, np.full(G, 1 / G), size=nb)
        return cg[:, gest]
    if esquema == "cuenta":
        u, inv = np.unique(cta, return_inverse=True)
        cc = rng.multinomial(len(u), np.full(len(u), 1 / len(u)), size=nb)
        return cc[:, inv]
    u, inv = np.unique(op, return_inverse=True)
    cg = rng.multinomial(G, np.full(G, 1 / G), size=nb)
    co = rng.multinomial(len(u), np.full(len(u), 1 / len(u)), size=nb)
    return cg[:, gest] * co[:, inv]


def un_panel(semilla):
    rng = np.random.default_rng(semilla)
    mes, gest, cta, op, y, sA, sB, bc = generar(rng)
    oA, oB = np.argsort(-sA, kind="stable"), np.argsort(-sB, kind="stable")
    selA, selB = seleccion(sA, gest, mes, bc), seleccion(sB, gest, mes, bc)
    uno = np.ones((1, len(y)))
    d_ap = (ap_ponderada(oA, y, uno) - ap_ponderada(oB, y, uno))[0]
    d_cap = ((y * selA).sum() - (y * selB).sum()) / y.sum()
    out = {"semilla": semilla, "n_obs": len(y), "prevalencia": y.mean(), "d_ap": d_ap, "d_cap": d_cap}
    for esq in ("gestor", "cuenta", "pigeonhole"):
        dap, dcap = [], []
        for ini in range(0, B, 50):
            W = pesos(esq, rng, gest, cta, op, min(50, B - ini)).astype(np.float64)
            dap.append(ap_ponderada(oA, y, W) - ap_ponderada(oB, y, W))
            ey = W @ y
            dcap.append(np.divide(W @ (y * selA) - W @ (y * selB), ey, out=np.full_like(ey, np.nan), where=ey > 0))
        for nombre, obs, rep in (("ap", d_ap, np.concatenate(dap)), ("cap", d_cap, np.concatenate(dcap))):
            rep = rep[np.isfinite(rep)]
            T = rep - obs
            p = (1 + np.sum(T >= obs)) / (len(rep) + 1)
            lo, hi = np.quantile(rep, [0.025, 0.975])
            out[f"{esq}_{nombre}_p"] = p
            out[f"{esq}_{nombre}_cubre0"] = lo <= 0 <= hi
            out[f"{esq}_{nombre}_ee"] = rep.std(ddof=1)
            out[f"{esq}_{nombre}_validas"] = len(rep)
    return out


t0 = time.time()
semillas = np.random.SeedSequence(C.SIM_SEMILLA).generate_state(N_PANELES)
res = Parallel(n_jobs=C.SIM_NUCLEOS, verbose=5)(delayed(un_panel)(int(s)) for s in semillas)
res = pd.DataFrame(res)
log.info("Simulación terminada en %.1f min", (time.time() - t0) / 60)

tabla = []
for esq in ("gestor", "cuenta", "pigeonhole"):
    for nombre, etiqueta in (("ap", "H1: diferencia de AP"), ("cap", "H2: diferencia de captura")):
        rech = (res[f"{esq}_{nombre}_p"] < C.SIM_ALFA).mean()
        cob = res[f"{esq}_{nombre}_cubre0"].mean()
        ee_mc = np.sqrt(rech * (1 - rech) / len(res))
        tabla.append({"esquema": esq, "metrica": etiqueta, "paneles": len(res),
                      "tasa_rechazo_5pct": round(rech, 4), "error_MC_rechazo": round(ee_mc, 4),
                      "cobertura_IC95": round(cob, 4),
                      "EE_bootstrap_medio": round(res[f"{esq}_{nombre}_ee"].mean(), 5),
                      "DE_real_entre_paneles": round(res[f"d_{nombre}"].std(ddof=1), 5),
                      "cumple": bool(rech <= C.SIM_MAX_RECHAZO and C.SIM_COBERTURA[0] <= cob <= C.SIM_COBERTURA[1])})
tabla = pd.DataFrame(tabla)
cumplen = tabla.groupby("esquema")["cumple"].all()
orden = ["gestor", "pigeonhole", "cuenta"]
elegido = next((e for e in orden if cumplen.get(e, False)), None)
decision = (f"Esquema principal: bootstrap por {elegido}. Cumple el criterio en H1 y H2." if elegido else
            "Ningún esquema cumple el criterio: H1 y H2 se informarán con alcance exploratorio, "
            "intervalos descriptivos y sin p-valores confirmatorios.")
log.info("\n%s\n%s", tabla.to_string(), decision)

guardar_json(C.DIR_SALIDA / "06_simulacion.json", {
    "modo": "rápido (solo prueba del script)" if RAPIDO else "completo",
    "paneles": N_PANELES, "B": B, "estructura": E, "origen_estructura": origen,
    "varianzas_logit": {"gestor": S2_G, "cuenta": S2_CTA, "operacion": S2_OP, "error": S2_ERR, "error_gestor": S2_ERR_G},
    "criterio": {"max_rechazo": C.SIM_MAX_RECHAZO, "cobertura": C.SIM_COBERTURA},
    "resultados": tabla.to_dict(orient="records"), "decision": decision})
escribir_excel(C.DIR_SALIDA / "06_simulacion_bootstrap.xlsx", {"resumen": tabla, "paneles": res}, notas=[
    "O13. Verificación previa del estimador de incertidumbre (simulación bajo diferencia nula).",
    f"Modo: {'RÁPIDO — no usar como evidencia' if RAPIDO else 'completo'}; paneles = {N_PANELES}; réplicas = {B}.",
    f"Estructura tomada de: {origen}.",
    "Tasa de rechazo: proporción de paneles con p unilateral < 0,05 cuando la diferencia real es 0 (ideal 0,05).",
    "Cobertura: proporción de paneles cuyo IC percentil 95 % contiene 0 (ideal 0,95).",
    "EE bootstrap medio vs. DE real entre paneles: si el EE es mucho menor, el esquema subestima la incertidumbre.",
    f"Decisión: {decision}",
    "Congelar este resultado (archivo + hash del 01) antes del hito H3; no repetir la simulación tras ver la prueba.",
])
log.info("Listo: 06_simulacion_bootstrap.xlsx")
