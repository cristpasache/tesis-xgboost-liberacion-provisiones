"""
O04 — Disponibilidad de los atributos iniciales al momento de asignar (prueba M-1 -> M).
Según la consulta de origen del reporte de efectividad, los atributos *_INI se toman de la foto diaria
de la cartera asignada (REP_CARTERA_COB_3_HIST) en FECHA_INI, y MONEDA, REGION y SUCURSAL del cierre
contable del mes anterior. Si eso es cierto, para las operaciones que están en M-1 y en M:
  1. TRAMO_INI(M) debe coincidir con el tramo contable de cierre de M-1 cuando la operación entra al
     inicio de M (cartera inicial), salvo pagos o atrasos ocurridos entre el cierre y FECHA_INI;
  2. DIAS_INI(M) debe ser DIA_CONTABLE_CIERRE(M-1) + (FECHA_INI(M) - cierre M-1), o menor si hubo pago;
  3. MONEDA, REGION, SUCURSAL y tipo de crédito deben repetirse entre M-1 y M;
  4. CAPITAL_INI(M) no debe superar el saldo de capital de cierre de M-1 (si la columna existe).
Solo se exportan conteos y porcentajes agregados; ningún identificador.
"""
import numpy as np
import pandas as pd

import config as C
from comun import a_numero, cargar_efectividad, escribir_excel, logger, parse_fecha

log = logger("09_disponibilidad_predictores")
df = cargar_efectividad(log)
op = C.COL_OPERACION


def primer(s):
    return s.astype("string").str.strip().str[:1]


df["_FINI"] = parse_fecha(df[C.COL_FECHA_INI]) if C.COL_FECHA_INI in df.columns else pd.NaT
df["_DIAS_INI"] = a_numero(df[C.COL_DIAS_INI])
df["_DIAS_CIE"] = a_numero(df[C.COL_DIAS_CIERRE])
df["_T_INI"] = primer(df[C.COL_TRAMO_INI])
df["_T_CIE"] = primer(df[C.COL_TRAMO_CIERRE])
df["_CAP_INI"] = a_numero(df[C.COL_SALDO])
tiene_saldo_cierre = "SALDO_CAPITAL_CIERRE" in df.columns
if tiene_saldo_cierre:
    df["_CAP_CIE"] = a_numero(df["SALDO_CAPITAL_CIERRE"]).abs()
estables = [c for c in [C.COL_MONEDA, "REGION", "SUCURSAL", "Tipo Créd Inicial"] if c in df.columns]

prev_cols = [op, "CORTE", "_DIAS_CIE", "_T_CIE"] + (["_CAP_CIE"] if tiene_saldo_cierre else []) + estables
prev = df[prev_cols].copy()
prev["CORTE"] = prev["CORTE"] + pd.offsets.MonthEnd(1)          # el cierre de M-1 se compara con M
prev = prev.rename(columns={c: c + "_prev" for c in prev_cols if c not in (op, "CORTE")})
cur = df[[op, "CORTE", "_FINI", "_DIAS_INI", "_T_INI", "_CAP_INI"] + estables]
m = cur.merge(prev, on=[op, "CORTE"], how="inner")
m["COHORTE"] = m["CORTE"].dt.strftime("%Y-%m")
cierre_prev = m["CORTE"] - pd.offsets.MonthEnd(1)
m["_dias_desde_cierre"] = (m["_FINI"] - cierre_prev).dt.days
m["_inicio_mes"] = m["_dias_desde_cierre"].between(1, 3)        # cartera inicial (1.º a 3.º día del mes)
m["_esperado"] = m["_DIAS_CIE_prev"] + m["_dias_desde_cierre"]
m["_dif"] = m["_DIAS_INI"] - m["_esperado"]
ok_d = m["_dif"].notna() & m["_DIAS_CIE_prev"].gt(0)            # comparación de días solo si había atraso al cierre
m["_tramo_igual"] = (m["_T_INI"] == m["_T_CIE_prev"])

log.info("Operaciones presentes en M-1 y M con fecha de inicio válida: %d", int(m["_FINI"].notna().sum()))


def resumen(g):
    d = {"pares_M-1_M": len(g),
         "pct_cartera_inicial": round(100 * g["_inicio_mes"].mean(), 2)}
    gi = g[g["_inicio_mes"]]
    d["pares_cartera_inicial"] = len(gi)
    d["pct_tramo_ini_igual_tramo_cierre_previo"] = round(100 * gi["_tramo_igual"].mean(), 2) if len(gi) else np.nan
    gd = gi[ok_d.loc[gi.index]]
    d["pares_con_atraso_al_cierre"] = len(gd)
    if len(gd):
        d["pct_dias_exactos"] = round(100 * gd["_dif"].eq(0).mean(), 2)
        d["pct_dias_dif_abs_le_3"] = round(100 * gd["_dif"].abs().le(3).mean(), 2)
        d["pct_dias_menores_(pago)"] = round(100 * gd["_dif"].lt(-3).mean(), 2)
        d["pct_dias_mayores"] = round(100 * gd["_dif"].gt(3).mean(), 2)
        d["mediana_dif_dias"] = float(gd["_dif"].median())
    for c in estables:
        a, b = g[c].astype("string").str.strip(), g[c + "_prev"].astype("string").str.strip()
        d[f"pct_{c}_igual_M-1"] = round(100 * (a == b).mean(), 2)
    if tiene_saldo_cierre:
        ok = g["_CAP_CIE_prev"].gt(0) & g["_CAP_INI"].notna()
        r = g.loc[ok, "_CAP_INI"] / g.loc[ok, "_CAP_CIE_prev"]
        d["pct_capital_ini_le_saldo_cierre_previo"] = round(100 * r.le(1.001).mean(), 2) if ok.any() else np.nan
        d["pct_capital_ini_igual_saldo_cierre_previo_1pct"] = round(100 * (r - 1).abs().le(0.01).mean(), 2) if ok.any() else np.nan
    return pd.Series(d)


por_cohorte = m.groupby("COHORTE").apply(resumen, include_groups=False).reset_index()
total = resumen(m).to_frame().T
total.insert(0, "COHORTE", "Total")
tabla = pd.concat([por_cohorte, total], ignore_index=True)

# distribución de la diferencia de días (cartera inicial con atraso al cierre)
gd = m[m["_inicio_mes"] & ok_d]
bins = [-10_000, -31, -4, -1, 0, 3, 30, 10_000]
etq = ["≤ -31", "-30 a -4", "-3 a -1", "0", "1 a 3", "4 a 30", "≥ 31"]
dist = (pd.cut(gd["_dif"], bins=bins, labels=etq).value_counts(sort=False)
        .rename_axis("DIAS_INI(M) - esperado").reset_index(name="pares"))
dist["pct"] = (100 * dist["pares"] / dist["pares"].sum()).round(2)

# matriz tramo de cierre M-1 x tramo inicial M (cartera inicial)
mat = pd.crosstab(m.loc[m["_inicio_mes"], "_T_CIE_prev"], m.loc[m["_inicio_mes"], "_T_INI"],
                  rownames=["tramo_cierre_M-1"], colnames=["tramo_ini_M"])

log.info("Resultado total (cartera inicial):\n%s", total.T.to_string(header=False))
log.info("Diferencia DIAS_INI(M) - (DIA_CONTABLE_CIERRE(M-1) + días transcurridos):\n%s", dist.to_string(index=False))

escribir_excel(C.DIR_SALIDA / "09_disponibilidad_predictores.xlsx",
               {"resumen_por_cohorte": tabla, "distribucion_dif_dias": dist,
                "tramo_cierre_previo_x_tramo_ini": mat.reset_index()},
               notas=[
                   "Pares: operaciones presentes en el extracto M-1 y en el extracto M (misma CUENTAOPERACION).",
                   "Cartera inicial: FECHA_INI entre el 1.º y el 3.º día de M (incluye no laborables iniciales).",
                   "Esperado: DIA_CONTABLE_CIERRE(M-1) + días entre el cierre de M-1 y FECHA_INI(M). Una diferencia negativa indica pago o reprogramación antes de la asignación.",
                   "Si el tramo y los días iniciales reproducen el cierre previo, los atributos *_INI provienen de información disponible al asignar.",
                   "Atributos estables: misma MONEDA, REGION, SUCURSAL y tipo de crédito entre M-1 y M (la consulta los toma del cierre de M-1).",
                   "Solo conteos y porcentajes; no se exportan identificadores.",
               ])
log.info("Listo: 09_disponibilidad_predictores.xlsx")
