"""
Genera datos SINTÉTICOS con la misma estructura de los extractos para probar el flujo
completo sin tocar los datos reales. No usar sus resultados como evidencia.
Uso: python 99_datos_prueba.py  -> crea datos_prueba/ y config_prueba.py
Luego: copia config_prueba.py sobre config.py (guarda antes tu config real) o ejecuta
       los scripts con PRUEBA=1 (ver README).
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(7)
base = Path("datos_prueba"); (base / "gestion").mkdir(parents=True, exist_ok=True)
cortes = pd.date_range("2025-02-28", "2026-04-30", freq="ME")
N, G = 3000, 25
ops = pd.DataFrame({"CUENTA": [f"C{int(i):05d}" for i in np.floor(np.arange(9000) / 1.3)]})
ops["OPERACION"] = [f"{100000 + i}" for i in range(9000)]
ops["CUENTAOPERACION"] = ops["CUENTA"] + "-" + ops["OPERACION"]
ops["RIESGO"] = rng.normal(0, 1, 9000)
ops["CAPITAL_INI"] = np.round(rng.lognormal(8.5, 1, 9000), 2)
ops["MONEDA"] = np.where(rng.random(9000) < 0.01, "USD", "PEN")
ops["GESTOR"] = "G" + pd.Series(rng.integers(0, G, 9000)).astype(str)
activos = rng.choice(9000, N, replace=False)
estados = ["NORMAL", "PREJUDICIAL MENOR", "REFINANCIADO", "CASTIGADA", "COBRANZA JUDICIAL"]


def tramo(d):
    return np.select([np.isnan(d) | (d <= 0), d < 30, d < 60, d < 90, d < 120, d < 180],
                     ["0", "1", "2", "3", "4", "5"], "6")


for i, c in enumerate(cortes, start=1):
    keep = activos[rng.random(len(activos)) < 0.68]
    nuevos = rng.choice(np.setdiff1d(np.arange(9000), keep), N - len(keep), replace=False)
    activos = np.concatenate([keep, nuevos])
    d = ops.iloc[activos].copy()
    d["DIAS_INI"] = np.clip(np.round(60 + 40 * d["RIESGO"] + rng.normal(0, 20, len(d))), 1, 400)
    d["DIA_CONTABLE_CIERRE"] = np.clip(d["DIAS_INI"] + rng.normal(5, 25, len(d)).round(), 0, 430)
    d.loc[rng.random(len(d)) < 0.002, "DIA_CONTABLE_CIERRE"] = np.nan
    d["TRAMO_INI"] = tramo(d["DIAS_INI"].values)
    d["TRAMO_ASIGNADO_CONTABLE_CIERRE"] = tramo(d["DIA_CONTABLE_CIERRE"].values)
    d["LIB"] = (d["TRAMO_ASIGNADO_CONTABLE_CIERRE"] < d["TRAMO_INI"]).astype(int).astype(str)
    d.loc[d["DIA_CONTABLE_CIERRE"].isna(), "LIB"] = ""
    d["ESTADO"] = rng.choice(estados, len(d), p=[0.75, 0.16, 0.06, 0.02, 0.01])
    d["RETIRO"] = np.where(rng.random(len(d)) < 0.01, "REPROGRAMADO", "-")
    d["FECHA_INI"] = (c - pd.offsets.MonthBegin(1) + pd.to_timedelta(rng.integers(0, 3, len(d)), "D")).strftime("%d/%m/%Y")
    d["FECHA_PROCESO"] = (c + pd.Timedelta(days=3)).strftime("%d/%m/%Y")
    d["USUARIO_FIN"] = d["GESTOR"]
    d["USUARIO_INI"] = d["GESTOR"]
    d["CUOTAS_INI"] = np.clip((d["DIAS_INI"] // 30).astype(int), 0, 12)
    d["CUOTA_VENCIDA_INI"] = np.round(d["CAPITAL_INI"] * 0.05 * (1 + d["CUOTAS_INI"]), 2)
    d["Tipo Créd Inicial"] = np.where(d["RIESGO"] > 0.5, "MICROEMPRESA", "CONSUMO")
    d["REGION"] = "R" + (d["OPERACION"].astype(int) % 4).astype(str)
    d["SUCURSAL"] = "S" + (d["OPERACION"].astype(int) % 12).astype(str)
    d["DEPARTAMENTO"] = np.where(d["OPERACION"].astype(int) % 2 == 0, "DEP_A", "DEP_B")
    d["Nº"] = np.arange(1, len(d) + 1)
    cols = ["Nº", "CUENTAOPERACION", "CUENTA", "OPERACION", "MONEDA", "FECHA_INI", "USUARIO_INI", "CAPITAL_INI", "DIAS_INI",
            "TRAMO_INI", "USUARIO_FIN", "ESTADO", "DIA_CONTABLE_CIERRE", "CUOTAS_INI", "CUOTA_VENCIDA_INI",
            "TRAMO_ASIGNADO_CONTABLE_CIERRE", "LIB", "REGION", "SUCURSAL", "FECHA_PROCESO", "Tipo Créd Inicial",
            "DEPARTAMENTO", "RETIRO"]
    d[cols].to_csv(base / f"efectividad-{c:%Y%m}.csv", sep=";", index=False, encoding="utf-8-sig")
    # gestión del mes c: cuentas asignadas con el corte anterior (cohorte M -> gestión de M+1)
    prev = previo if i > 1 else d
    gst = prev.groupby("CUENTA").agg(CAPITAL=("CAPITAL_INI", "sum"), USUARIO_FIN=("GESTOR", "first")).reset_index()
    gst["CAPITAL"] = gst["CAPITAL"].round(2)
    cambia = rng.random(len(gst)) < 0.05
    gst.loc[cambia, "USUARIO_FIN"] = "G" + pd.Series(rng.integers(0, G, int(cambia.sum()))).astype(str).values
    gst["FECHA_FIN"] = c - pd.offsets.MonthBegin(1) + pd.to_timedelta(rng.integers(0, 27, len(gst)), "D")  # celdas fecha de Excel
    gst["FECHA"] = gst["FECHA_FIN"]
    cod = rng.choice(["01", "02", "03", "04", "05", "08", "09"], len(gst), p=[.12, .01, .46, .15, .03, .005, .225])
    txt = {"01": "CON COMPROMISO", "02": "FALLECIDO", "03": "CONTACTO DOMICILIARIO", "04": "BAJO PUERTA",
           "05": "CLIENTE MUDADO / FUGADO", "08": "DIRECCIÓN NO VALIDA", "09": "SIN GESTIÓN"}
    gst["REACCIÓN"] = [f"{k} {txt[k]}" for k in cod]
    gst["REACCIÓN2"] = np.select([cod == "09", cod == "08"], ["SIN GESTIÓN", "DATO NO VALIDO"], "GESTIÓN DOMICILIARIA")
    gst["REACCIÓN3"] = np.select([cod == "09", cod == "08"], ["SIN GESTIÓN", "DATO NO VALIDO"], "CON GESTIÓN")
    gst["TIPO_GESTION"] = np.where(cod == "09", None, rng.choice(["CERRADA", "NO CERRADA"], len(gst), p=[.98, .02]))
    gst["ESTADO"] = "NORMAL"
    previo = d
    gst.to_excel(base / "gestion" / f"Gestiones-{c:%Y%m}.xlsx", index=False)

cfg = Path("config.py").read_text(encoding="utf-8").split("# ---- modo prueba")[0]
cfg = cfg.replace('DIR_DATOS = Path("datos")', 'DIR_DATOS = Path("datos_prueba")')
cfg = cfg.replace('DIR_GESTION = Path("datos/gestion")', 'DIR_GESTION = Path("datos_prueba/gestion")')
cfg = cfg.replace('DIR_SALIDA = Path("salidas")', 'DIR_SALIDA = Path("salidas_prueba")')
cfg = cfg.replace('GESTION = {\n', 'GESTION = {\n' + "".join(f'    "{c:%Y-%m-%d}": "gestion_{c:%Y_%m}.csv",\n' for c in cortes))
cfg = cfg.replace('FECHA_PUBLICACION_DOCUMENTADA = {\n', 'FECHA_PUBLICACION_DOCUMENTADA = {\n' +
                  "".join(f'    "{c:%Y-%m-%d}": "{(c + pd.Timedelta(days=4)):%Y-%m-%d}",\n' for c in cortes[1:10]))
Path("config_prueba.py").write_text(cfg, encoding="utf-8")
print("Datos sintéticos en datos_prueba/ y configuración en config_prueba.py")
