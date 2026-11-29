# Extracto anonimizado de Cobertura.py (orquestación: crea UNI_GESTIONES, UNIVERSO_GESTIONES y GESTIONES y lee el resultado)
def main():
    # Cerrar Excel si está abierto
    import subprocess
    subprocess.call(['taskkill', '/F', '/IM', 'EXCEL.EXE'], 
                    stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    time.sleep(1)
    
    output = construir_ruta_salida()
    
    # Oracle
    with conexion_oracle() as conn:
        create_table_uni_gestiones(conn)
        create_table_universo_gestiones(conn)
        create_table_gestiones(conn)
        df = obtener_dataframe(conn)
        df_resumen = obtener_resumen_dataframe(conn)

    # ===================== OBTENER FECHA MÁXIMA =====================
    fecha_max = df['FECHA_FIN'].max()
    fecha_max_str = fecha_max.strftime("%d/%m/%Y")
    
    # Excel - crear archivo inicial con openpyxl
