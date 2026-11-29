# Extracto anonimizado de Efectividad.ipynb (cálculo de fechas del reporte; resto del proceso: ejecución del SQL, exportación a Excel y envío por correo)
# Fechas dinámicas
hoy = datetime.date.today()
primer_dia_mes = hoy.replace(day=1)
ayer = hoy - datetime.timedelta(days=1)

# Calcular último día del mes anterior
ultimo_dia_mes_anterior = primer_dia_mes - datetime.timedelta(days=1)

fecha_ini_mes = primer_dia_mes.strftime("%d.%m.%Y")
fecha_fin_mes = ayer.strftime("%d.%m.%Y")
fecha_cierre_mes = ultimo_dia_mes_anterior.strftime("%d.%m.%Y")

# ===================== CALCULAR DOMINGOS AUTOMÁTICAMENTE =====================
fechas_mes = pd.date_range(
    start=pd.to_datetime(fecha_ini_mes, dayfirst=True),
    end=pd.to_datetime(fecha_fin_mes, dayfirst=True),
    freq="D"
)
        
dia_domingo = fechas_mes[fechas_mes.weekday == 6]  # 6 = domingo
        
fechas_excluir = [
    f"to_date('{d.strftime('%d.%m.%Y')}', 'dd.mm.yyyy')"
    for d in dia_domingo
]
        
# ===================== AGREGAR FECHA MANUAL (SI QUIERES) =====================
fechas_manual = [
    #"to_date('01.01.2026','dd.mm.yyyy')"   # <-- cambia o agrega más si quieres
]
        
fechas_excluir = fechas_excluir + fechas_manual
# 🔥 CORRECCIÓN IMPORTANTE: evita lista vacía
if len(fechas_excluir) == 0:
    domingos = "to_date('01.01.1900','dd.mm.yyyy')"  # fecha imposible (no excluye nada)
