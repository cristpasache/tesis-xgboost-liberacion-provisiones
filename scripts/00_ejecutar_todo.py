"""Ejecuta los scripts en orden y se detiene en el primer error.
Uso: python 00_ejecutar_todo.py            (simulación completa)
     python 00_ejecutar_todo.py --rapido   (simulación corta, solo para probar)
"""
import subprocess
import sys

pasos = ["08_explorar_columnas.py", "01_reproducibilidad.py", "02_panel_observabilidad.py", "03_etiquetas_y_dependencia.py",
         "04_predictores_t0.py", "09_disponibilidad_predictores.py", "05_universo_h2.py", "07_evidencia_lib.py", "06_simulacion_bootstrap.py"]
extra = ["--rapido"] if "--rapido" in sys.argv else []
for p in pasos:
    print(f"\n===== {p} =====", flush=True)
    r = subprocess.run([sys.executable, p] + (extra if p.startswith("06") else []))
    if r.returncode != 0:
        if p.startswith("05"):
            print("05 se omitió (faltan columnas de cuenta/gestor o reportes de gestión). Continúo.")
            continue
        sys.exit(f"Falló {p}. Revisa salidas/{p[:-3]}.log")
print("\nListo. Resultados en la carpeta de salidas.")
