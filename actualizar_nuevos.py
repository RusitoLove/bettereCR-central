# -*- coding: utf-8 -*-
"""
Actualiza nuevos.json comparando la lista oficial de modelos de ECR
con la lista guardada en este repositorio.

- Si no existe nuevos.json, lo crea con la lista actual y sin detectados
  (es la foto inicial: nadie lo marca como nuevo en falso).
- Si existe, los modelos que aparecen por primera vez se apuntan en
  "detected" con la fecha de hoy (UTC, mismo dia para todo el mundo).
- Los detectados se conservan 180 dias y solo mientras el modelo siga en la lista.

Lo ejecuta GitHub Actions cada hora (ver .github/workflows/actualizar.yml)
y tambien se puede ejecutar a mano en local:  py actualizar_nuevos.py
"""
import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SITEMAP = "https://exclusivecarregistry.com/sitemaps/sitemap-models.xml"
ARCHIVO = Path(__file__).resolve().parent / "nuevos.json"
RETENER_DIAS = 180


def bajar_lista():
    peticion = urllib.request.Request(SITEMAP, headers={"User-Agent": "Mozilla/5.0"})
    xml = urllib.request.urlopen(peticion, timeout=120).read().decode("utf-8", "replace")
    return sorted(set(re.findall(r"/model/([^<]+)</loc>", xml)))


def main():
    ahora = datetime.now(timezone.utc)
    hoy = ahora.date().isoformat()
    actuales = bajar_lista()

    if ARCHIVO.exists():
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        anteriores = set(datos.get("models", []))
        detectados = dict(datos.get("detected", {}))
        nuevos = [s for s in actuales if s not in anteriores]
        for slug in nuevos:
            detectados[slug] = hoy
        print(f"Modelos actuales: {len(actuales)} | Nuevos desde la ultima vez: {len(nuevos)}")
        for slug in nuevos:
            print(f"  NUEVO {slug} ({hoy})")
    else:
        detectados = {}
        print(f"Primera vez: foto inicial con {len(actuales)} modelos, sin detectados.")

    limite = ahora.date() - timedelta(days=RETENER_DIAS)
    actuales_set = set(actuales)
    detectados = {
        slug: fecha for slug, fecha in detectados.items()
        if slug in actuales_set and fecha >= limite.isoformat()
    }

    if ARCHIVO.exists():
        anterior = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        if anterior.get("models") == actuales and anterior.get("detected") == detectados:
            print("Sin cambios en la lista de modelos. No se toca el archivo.")
            return

    salida = {
        "updated": ahora.isoformat(),
        "models": actuales,
        "detected": detectados,
    }
    ARCHIVO.write_text(json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Guardado {ARCHIVO.name}: {len(actuales)} modelos, {len(detectados)} detectados recientes")


if __name__ == "__main__":
    main()
