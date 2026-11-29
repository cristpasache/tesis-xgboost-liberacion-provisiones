"""
Configuración única para los scripts de cierre de observaciones.
Edita SOLO este archivo: rutas, nombres de columnas y parámetros.
Si una columna no existe en tus archivos, déjala en None: el script que la
necesita lo informará y omitirá ese bloque, sin inventar valores.
"""
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------- rutas
DIR_DATOS = Path("datos")            # carpeta con los 15 extractos de efectividad
DIR_GESTION = Path("datos/gestion")  # carpeta con los reportes de gestión (uno por mes)
DIR_SALIDA = Path("salidas")         # aquí se escriben Excel, JSON y logs

# Archivo de efectividad -> fecha de corte (cierre de mes). Orden cronológico.
CORTES = {f"efectividad-{c:%Y%m}.csv": f"{c:%Y-%m-%d}" for c in pd.date_range("2025-02-28", "2026-04-30", freq="ME")}
# Reportes de gestión: período de gestión (fecha de cierre del mes en que se gestionó) -> archivo.
# La cohorte M usa la gestión del mes M+1. Tus archivos: Gestiones-202502.xlsx ... Gestiones-202604.xlsx.
# Si falta algún mes, las secciones lo avisan y siguen con los disponibles.
GESTION = {f"{c:%Y-%m-%d}": f"Gestiones-{c:%Y%m}.xlsx"
           for c in pd.date_range("2025-02-28", "2026-04-30", freq="ME")}

# Lectura. SEP=None detecta el separador. ENCODING=None prueba UTF-8 y luego latin-1
# (importa por columnas con tilde o "º", como "Nº" o "Tipo Créd Inicial").
# Si tus archivos son .xlsx, pon el nombre .xlsx en CORTES/GESTION: también se leen.
SEP = None
ENCODING = None

# ---------------------------------------------------------------- columnas de efectividad
COL_OPERACION = "CUENTAOPERACION"      # id de operación (seguimiento M -> M+1), como en el Anexo 02
COL_OPERACION_SOLA = "OPERACION"       # se verifica CUENTAOPERACION = CUENTA + "-" + OPERACION
COL_CUENTA = "CUENTA"                  # cuenta agrupadora (unidad de selección en H2)
COL_FECHA_PROCESO = "FECHA_PROCESO"
COL_LIB = "LIB"
COL_ESTADO = "ESTADO"
COL_RETIRO = "RETIRO"
COL_DIAS_INI = "DIAS_INI"
COL_DIAS_CIERRE = "DIA_CONTABLE_CIERRE"
COL_TRAMO_INI = "TRAMO_INI"
COL_TRAMO_CIERRE = "TRAMO_ASIGNADO_CONTABLE_CIERRE"
COL_FECHA_INI = "FECHA_INI"            # MIN(fecha) del subconjunto consultado
COL_GESTOR_INI = "USUARIO_INI"         # trazabilidad
COL_GESTOR_FIN = "USUARIO_FIN"         # atribución de H2 (no es predictor)
COL_SALDO = "CAPITAL_INI"              # referencia de saldo en moneda original (se controla moneda mixta)
COL_MONEDA = "MONEDA"

# Predictores candidatos. AJUSTA esta lista a tus diez X CONDICIONADA de la tesis.
# Propuesta por familia de la Tabla 4 (solo atributos "_INI" o del crédito, ninguno de cierre/pago):
PREDICTORES = [
    "DIAS_INI", "TRAMO_INI", "CUOTAS_INI",            # X1 riesgo / mora
    "CAPITAL_INI", "CUOTA_VENCIDA_INI", "MONEDA",     # X2 montos / exposición
    "Tipo Créd Inicial",                              # X5 producto
    "REGION", "SUCURSAL",                             # X6 territorio (DEPARTAMENTO excluido: 0 % de cobertura en feb-2025)
]
# Atributos "iniciales" cuya inmutabilidad se contrasta entre cortes (O04).
ATRIBUTOS_INICIALES = ["DIAS_INI", "TRAMO_INI", "CUOTAS_INI", "CAPITAL_INI",
                       "CUOTA_VENCIDA_INI", "USUARIO_INI", "FECHA_INI"]

# Columnas que NO pueden ser predictores: posteriores a t0, derivadas del resultado,
# de atribución final, identificadores o datos personales. 04 marca EXCLUIR POR ROL si aparecen en PREDICTORES.
COLUMNAS_NO_PREDICTORAS = [
    # resultado y cierre
    "LIB", "CON", "LIB_PROY", "CON_PROY", "SALDO_LIB_CON_MN", "SALDO_LIB_CON_MN_P",
    "DIA_CONTABLE_CIERRE", "TRAMO_ASIGNADO_CONTABLE_CIERRE", "SALDO_CAPITAL_CIERRE",
    "DIAS_PROYECTADOS", "TRAMO_PROYECTADO_CONTABLE",
    # valores finales del período
    "FECHA_FIN", "USUARIO_FIN", "CAPITAL_FIN", "DIAS_FIN", "TRAMO_FIN", "CUOTAS_FIN", "CUOTA_VENCIDA_FIN",
    "COD_ESTADO", "ESTADO", "RETIRO", "Reprogramados", "Refinanciada",
    # pagos del período (ocurren después de asignar)
    "CUOTAS_PAGADAS_F", "MONTO_PAGADO", "CAPITAL_PAGADO", "CAPITALPAGADO_MN", "CAPITAL_PAGADO_MN",
    "AMORTIZACION", "AMORTIZACION_MN", "AMORTIZACION__MN", "CUOTAS_PAG_FIN",
    "Cuotas Vencidas Recuperadas", "Pagos anticipados", "Pagos Parciales",
    # organización / atribución final y metas
    "ZONA DE GESTIÓN", "Nº ZONA", "SUPERVISOR", "RESPONSABLE", "CARGO2", "SUPER", "FUNCION", "CARGO",
    "META_MN", "Meta", "Meta S/.", "Capital Cartera Asignada", "PRIORIDAD_CALL",
    "FECHA_REG", "TIPO_REG", "FECHA_PROCESO",
    # identificadores y datos personales
    "Nº", "CUENTAOPERACION", "CUENTA", "OPERACION", "PEPAIS", "PETDOC", "PENDOC", "TITULAR",
]

# ---------------------------------------------------------------- columnas de gestión
# El reporte de gestión es POR CUENTA y conserva solo la ÚLTIMA gestión del período.
# Se cruza con efectividad por CUENTA (nunca por CUENTAOPERACION). Su CAPITAL es consolidado
# por cuenta: no se suma después del cruce.
G_CUENTA = "CUENTA"          # cruza con CUENTA de efectividad
G_FECHA = "FECHA_FIN"        # fecha de la gestión retenida por el reporte (mejor reacción del cliente en el mes)
G_CAPITAL = "CAPITAL"        # capital consolidado de la cuenta (solo para verificar la alineación de períodos)
G_GESTOR = "USUARIO_FIN"     # gestor en el reporte de gestión (solo para contrastar la atribución)
# Desfase entre la cohorte de efectividad M y el período de gestión: 1 = la cohorte M usa la
# gestión de M+1 (regla de la tesis). 05 informa cuál desfase concilia mejor el capital.
GESTION_DESFASE = 1
G_REACCION = "REACCIÓN"     # "03 CONTACTO DOMICILIARIO": se extrae el código inicial (01–09)
G_CANAL = "REACCIÓN2"      # canal: "GESTIÓN DOMICILIARIA" (TIPO_GESTION solo dice CERRADA/NO CERRADA)
G_EXISTE = "REACCIÓN3"     # "CON GESTIÓN" / "SIN GESTIÓN" / "DATO NO VALIDO"
VALORES_CANAL_DOMICILIARIO = {"DOMICILIARIA"}   # se busca dentro del texto de REACCIÓN2
VALORES_CON_GESTION = {"CON GESTIÓN", "CON GESTION"}
REACCIONES_VALIDAS = {"01", "02", "03", "04", "05"}

# ---------------------------------------------------------------- reglas de exclusión (reporte M)
# Orden = prioridad del motivo principal (sin doble conteo), como en la Tabla 6.
EXCLUSIONES = [
    ("Refinanciación", {"ESTADO": {"REFINANCIADO", "REFINANCIADO PJM", "REFINANCIADO JUDICIAL"},
                        "RETIRO": {"REFINANCIADO"}}),
    ("Reprogramación", {"RETIRO": {"REPROGRAMADO"}}),
    ("Castigo",        {"ESTADO": {"CASTIGADA"}}),
    ("Judicialización", {"ESTADO": {"C. JUDICIAL", "COBRANZA JUDICIAL"},
                         "RETIRO": {"C. JUDICIAL", "COBRANZA JUDICIAL"}}),
]

# ---------------------------------------------------------------- calendario (Tabla 2)
COHORTES_DESARROLLO = ["2025-02-28", "2025-03-31", "2025-04-30", "2025-05-31",
                       "2025-06-30", "2025-07-31", "2025-08-31", "2025-09-30"]
COHORTE_SEPARACION = ["2025-10-31"]
COHORTES_VALIDACION = ["2025-11-30", "2025-12-31", "2026-01-31"]
COHORTES_PRUEBA = ["2026-02-28", "2026-03-31"]

# Fecha documentada en que cada cierre M+1 estuvo disponible para consulta (O05).
# Llénala SOLO con fechas que tengas respaldadas (correo, log, acta). Lo demás queda vacío.
FECHA_PUBLICACION_DOCUMENTADA = {
    # "2025-03-31": "2025-04-05",
}

# Rezago de publicación declarado por el tesista (O05): el reporte de efectividad del cierre M+1 estaba
# disponible en BI entre 1 y 5 días hábiles después del cierre; 7 días calendario lo cubren con holgura.
# Es una declaración, no una fecha documentada: las etiquetas así admitidas se marcan como tales.
REZAGO_PUBLICACION_DECLARADO_DIAS = 7
# Embargo de etiquetas (diseño principal de O05): cada ajuste omite su última cohorte de etiqueta, de modo
# que el cierre M+1 más reciente usado termina al menos un mes antes del inicio del mes puntuado (t0).
EMBARGO_MESES = 1

# ---------------------------------------------------------------- simulación (O13)
SIM_PANELES = 1000        # paneles sintéticos (criterio del proyecto: >= 1000)
SIM_B = 500               # réplicas bootstrap por panel dentro de la simulación
SIM_ALFA = 0.05
SIM_MAX_RECHAZO = 0.06    # criterio de aceptación: tasa de rechazo <= 0,06
SIM_COBERTURA = (0.93, 0.97)
SIM_SEMILLA = 42
SIM_NUCLEOS = -1          # -1 = todos los núcleos disponibles
# Estructura del conjunto de prueba. 03_etiquetas_y_dependencia.py la estima con tus
# datos y la guarda en salidas/estructura_prueba.json; si existe, se usa esa.
SIM_ESTRUCTURA_DEFECTO = {
    "gestores": 60,
    "cuentas_por_gestor": 300,
    "operaciones_por_cuenta_media": 1.3,
    "prop_operaciones_en_ambos_meses": 0.63,
    "prop_reasignadas": 0.336,
    "prevalencia": 0.2401,
    "cupo_prop": 0.30,
}

SEMILLA = 42

# ---- modo prueba (no editar): con la variable de entorno PRUEBA=1 se usan los datos sintéticos
import os as _os
if _os.environ.get("PRUEBA") == "1":
    from config_prueba import *  # noqa: F401,F403
