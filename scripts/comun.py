"""Funciones compartidas: lectura, normalización, selección en M, vínculo M->M+1 y salida."""
import datetime as dt
import json
import logging
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import config as C

C.DIR_SALIDA.mkdir(parents=True, exist_ok=True)


def logger(nombre):
    log = logging.getLogger(nombre)
    if not log.handlers:
        log.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(name)s | %(levelname)s | %(message)s")
        fh = logging.FileHandler(C.DIR_SALIDA / f"{nombre}.log", encoding="utf-8")
        fh.setFormatter(fmt)
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        log.addHandler(fh)
        log.addHandler(sh)
        log.info("Python %s | pandas %s | numpy %s | %s", platform.python_version(),
                 pd.__version__, np.__version__, platform.platform())
    return log


def norm_txt(s):
    """Mayúsculas y espacios recortados; los nulos se conservan como nulos."""
    return s.astype("string").str.strip().str.upper()


def leer_csv(ruta):
    """Lee CSV (separador y codificación automáticos) o Excel; todo como texto."""
    ruta = Path(ruta)
    if ruta.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(ruta, dtype=str)
    else:
        kw = dict(sep=C.SEP, dtype=str, keep_default_na=False, na_values=["", " "])
        if C.SEP is None:
            kw["engine"] = "python"
        codifs = [C.ENCODING] if C.ENCODING else ["utf-8-sig", "latin-1"]
        for i, enc in enumerate(codifs):
            try:
                df = pd.read_csv(ruta, encoding=enc, **kw)
                break
            except UnicodeDecodeError:
                if i == len(codifs) - 1:
                    raise
    df.columns = [str(c).strip() for c in df.columns]
    return df


def cargar_efectividad(log=None):
    """Devuelve un DataFrame con todas las filas y la columna CORTE (fecha de cierre)."""
    partes = []
    for archivo, corte in C.CORTES.items():
        ruta = C.DIR_DATOS / archivo
        if not ruta.exists():
            raise FileNotFoundError(f"No existe {ruta}. Revisa DIR_DATOS y CORTES en config.py")
        df = leer_csv(ruta)
        df["CORTE"] = pd.Timestamp(corte)
        df["ARCHIVO"] = archivo
        df["REGISTRO_LOGICO"] = np.arange(1, len(df) + 1)
        partes.append(df)
        if log:
            log.info("Leído %s: %d filas", archivo, len(df))
    df = pd.concat(partes, ignore_index=True)
    req = [C.COL_OPERACION, C.COL_LIB, C.COL_ESTADO, C.COL_RETIRO]
    falt = [c for c in req if c not in df.columns]
    if falt:
        raise KeyError(f"Faltan columnas obligatorias {falt}. Ajusta config.py. Disponibles: {list(df.columns)[:40]}")
    df[C.COL_OPERACION] = df[C.COL_OPERACION].astype("string").str.strip()
    df["_ESTADO"] = norm_txt(df[C.COL_ESTADO])
    df["_RETIRO"] = norm_txt(df[C.COL_RETIRO])
    lib = df[C.COL_LIB].astype("string").str.strip()
    df["_LIB"] = pd.to_numeric(lib.where(lib.isin(["0", "1", "0.0", "1.0"])), errors="coerce").astype("Int64")
    return df


def col_ok(nombre):
    return nombre is not None


def motivo_exclusion(df):
    """Motivo principal (sin doble conteo) y conteo de condiciones concurrentes."""
    campo = {"ESTADO": "_ESTADO", "RETIRO": "_RETIRO"}
    motivo = pd.Series(pd.NA, index=df.index, dtype="string")
    concurrentes = {}
    for nombre, reglas in C.EXCLUSIONES:
        m = pd.Series(False, index=df.index)
        for c, valores in reglas.items():
            m |= df[campo[c]].isin({v.upper() for v in valores}).fillna(False)
        concurrentes[nombre] = m
        motivo = motivo.where(motivo.notna() | ~m, nombre)
    return motivo, pd.DataFrame(concurrentes)


def cortes_ordenados():
    return sorted(pd.Timestamp(v) for v in C.CORTES.values())


def construir_panel(df, log=None):
    """
    Selección retrospectiva en M + vínculo uno a uno con M+1.
    Devuelve una fila por observación de origen (cohortes M con cierre M+1 disponible) con:
    EXCLUIDA, MOTIVO, ESTADO_RESULTADO in {positivo, negativo, sin_vinculo, lib_nulo_invalido,
    conflicto_clave} y Y (0/1 solo si verificable).
    """
    cortes = cortes_ordenados()
    sig = {cortes[i]: cortes[i + 1] for i in range(len(cortes) - 1)}
    origen = df[df["CORTE"].isin(sig.keys())].copy()
    origen["CORTE_M1"] = origen["CORTE"].map(sig)
    motivo, conc = motivo_exclusion(origen)
    origen["MOTIVO_EXCLUSION"] = motivo
    origen["EXCLUIDA"] = motivo.notna()
    origen["N_CONDICIONES"] = conc.sum(axis=1)
    for c in conc.columns:
        origen["COND_" + c.upper()] = conc[c].values

    # duplicados de clave operación–corte (en M o en M+1) -> conflicto, nunca keep-first
    dup = df.duplicated([C.COL_OPERACION, "CORTE"], keep=False)
    claves_dup = set(map(tuple, df.loc[dup, [C.COL_OPERACION, "CORTE"]].astype(str).values))
    m1 = df.loc[~dup, [C.COL_OPERACION, "CORTE", "_LIB", "ARCHIVO", "REGISTRO_LOGICO"]].rename(
        columns={"CORTE": "CORTE_M1", "_LIB": "LIB_M1", "ARCHIVO": "ARCHIVO_M1", "REGISTRO_LOGICO": "REGISTRO_M1"})
    panel = origen.merge(m1, on=[C.COL_OPERACION, "CORTE_M1"], how="left", validate="many_to_one")
    clave_m = list(zip(panel[C.COL_OPERACION].astype(str), panel["CORTE"].astype(str)))
    clave_m1 = list(zip(panel[C.COL_OPERACION].astype(str), panel["CORTE_M1"].astype(str)))
    conflicto = pd.Series([a in claves_dup or b in claves_dup for a, b in zip(clave_m, clave_m1)], index=panel.index)

    est = np.select(
        [conflicto.to_numpy(bool), panel["ARCHIVO_M1"].isna().to_numpy(bool), panel["LIB_M1"].isna().to_numpy(bool),
         (panel["LIB_M1"] == 1).fillna(False).to_numpy(bool)],
        ["conflicto_clave", "sin_vinculo", "lib_nulo_invalido", "positivo"], default="negativo")
    panel["ESTADO_RESULTADO"] = pd.Series(est, index=panel.index).where(~panel["EXCLUIDA"], "excluida")
    panel["VERIFICABLE"] = panel["ESTADO_RESULTADO"].isin(["positivo", "negativo"])
    panel["Y"] = np.where(panel["VERIFICABLE"], (panel["ESTADO_RESULTADO"] == "positivo").astype(int), np.nan)
    panel["COHORTE"] = panel["CORTE"].dt.strftime("%Y-%m")
    if log:
        log.info("Panel: %d de origen, %d excluidas, %d verificables", len(panel),
                 int(panel["EXCLUIDA"].sum()), int(panel["VERIFICABLE"].sum()))
    return panel


def particion(corte):
    c = pd.Timestamp(corte).strftime("%Y-%m-%d")
    if c in C.COHORTES_DESARROLLO: return "desarrollo"
    if c in C.COHORTE_SEPARACION: return "separacion"
    if c in C.COHORTES_VALIDACION: return "validacion"
    if c in C.COHORTES_PRUEBA: return "prueba"
    return "fuera_calendario"


def parse_fecha(s):
    """Fechas mixtas: ISO (2025-02-05 o 2025-02-05 00:00:00, típico de Excel) y dd/mm/aaaa (CSV).
    Cada valor se interpreta con su propio formato; nunca se invierten día y mes."""
    s = s.astype("string").str.strip()
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    iso = s.str.match(r"^\d{4}-\d{2}-\d{2}", na=False)
    dmy = s.str.match(r"^\d{1,2}/\d{1,2}/\d{4}", na=False)
    out[iso] = pd.to_datetime(s[iso].str[:10], format="%Y-%m-%d", errors="coerce")
    out[dmy] = pd.to_datetime(s[dmy].str.split(" ").str[0], format="%d/%m/%Y", errors="coerce")
    resto = ~(iso | dmy) & s.notna()
    if resto.any():
        out[resto] = pd.to_datetime(s[resto], errors="coerce", dayfirst=True)
    return out


def a_numero(s):
    """Convierte texto con coma o punto decimal a número; lo no convertible queda nulo."""
    s = s.astype("string").str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(s, errors="coerce").astype("float64")


def escribir_excel(ruta, hojas, notas=None):
    with pd.ExcelWriter(ruta, engine="openpyxl") as xw:
        if notas:
            pd.DataFrame({"Nota": notas}).to_excel(xw, sheet_name="LEEME", index=False)
        for nombre, df in hojas.items():
            df.to_excel(xw, sheet_name=nombre[:31], index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ancho = min(60, max(10, *(len(str(c.value)) if c.value is not None else 0 for c in col)))
                ws.column_dimensions[col[0].column_letter].width = ancho + 2
            ws.freeze_panes = "A2"


def guardar_json(ruta, obj):
    obj = dict(obj)
    obj.setdefault("generado", dt.datetime.now().isoformat(timespec="seconds"))
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
