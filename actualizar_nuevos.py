# -*- coding: utf-8 -*-
"""
Actualiza los datos centrales de BetterECR desde la lista oficial de ECR.

1) nuevos.json: lista de modelos actuales + "detected" (slug -> fecha en que
   aparecio por primera vez; se conservan 180 dias).
2) conteos.json: una vez al dia (UTC) recalcula los coches subidos de cada
   modelo desde su ficha (suma por colores o por interiores, el mismo metodo
   del escaneo inicial). Si una ficha viene recortada en ambas listas, se
   conserva el conteo anterior. El resto de ejecuciones del dia no lo toca.

Lo ejecuta GitHub Actions cada 15 minutos (ver .github/workflows/actualizar.yml).
Uso local opcional:  py actualizar_nuevos.py [limite]   (limite = prueba sin guardar)
"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

SITEMAP = "https://exclusivecarregistry.com/sitemaps/sitemap-models.xml"
RAIZ = "https://exclusivecarregistry.com"
CARPETA = Path(__file__).resolve().parent
ARCHIVO = CARPETA / "nuevos.json"
CONTEOS_ARCHIVO = CARPETA / "conteos.json"
RETENER_DIAS = 180
CABECERA = {"User-Agent": "Mozilla/5.0"}


def bajar(url):
    peticion = urllib.request.Request(url, headers=CABECERA, method="GET")
    return urllib.request.urlopen(peticion, timeout=120).read().decode("utf-8", "replace")


def bajar_lista():
    xml = bajar(SITEMAP)
    return sorted(set(re.findall(r"/model/([^<]+)</loc>", xml)))


def texto(html):
    sin_scripts = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sin_scripts))


def suma_segmento(segmento, palabra):
    return sum(int(m.group(1)) for m in re.finditer(r"(\d+)\s+(?:HAS|HAVE) THIS " + palabra, segmento))


def estimar_subidos(slug):
    try:
        txt = texto(bajar(f"{RAIZ}/model/{slug}"))
        m_col = re.search(r"Colours\s*\(\d+\)(.*?)Interior Specs", txt)
        seg_colores = m_col.group(1) if m_col else ""
        m_int = re.search(r"Interior Specs\s*\(\d+\)(.*?)Options", txt)
        seg_interior = m_int.group(1) if m_int else ""
        if "See more" not in seg_colores:
            return slug, suma_segmento(seg_colores, "COLOR")
        if "See more" not in seg_interior:
            return slug, suma_segmento(seg_interior, "INTERIOR")
    except Exception:
        pass
    return slug, None


def refrescar_conteos(actuales, hoy, limite):
    previos = {}
    if CONTEOS_ARCHIVO.exists():
        datos = json.loads(CONTEOS_ARCHIVO.read_text(encoding="utf-8"))
        if not limite and datos.get("fecha") == hoy:
            print("Conteos ya actualizados hoy. Se omite la revision diaria.")
            return
        previos = dict(datos.get("conteos", {}))

    slugs = actuales[:limite] if limite else actuales
    print(f"Revision diaria de conteos: {len(slugs)} modelos...", flush=True)
    resultado = dict(previos) if limite else {}
    fallos = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for slug, n in ex.map(estimar_subidos, slugs):
            if n is not None:
                resultado[slug] = n
            elif slug in previos:
                resultado[slug] = previos[slug]
            else:
                fallos += 1
    if fallos:
        print(f"Conteos: {fallos} modelos sin dato (sin previo y ficha ilegible). Se continua sin ellos.", flush=True)

    if limite:
        print(f"Prueba con limite={limite}: calculados {sum(1 for s in slugs if s in resultado)}. No se guarda nada.")
        return

    salida = {"fecha": hoy, "conteos": {s: resultado[s] for s in sorted(resultado)}}
    CONTEOS_ARCHIVO.write_text(
        json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Conteos guardados: {len(resultado)} modelos (fecha {hoy})")


def main():
    limite = int(sys.argv[1]) if len(sys.argv) > 1 else 0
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

    limite_fecha = ahora.date() - timedelta(days=RETENER_DIAS)
    actuales_set = set(actuales)
    detectados = {
        slug: fecha for slug, fecha in detectados.items()
        if slug in actuales_set and fecha >= limite_fecha.isoformat()
    }

    if ARCHIVO.exists():
        anterior = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        if anterior.get("models") == actuales and anterior.get("detected") == detectados:
            print("Sin cambios en la lista de modelos. No se toca el archivo.")
        else:
            salida = {"updated": ahora.isoformat(), "models": actuales, "detected": detectados}
            ARCHIVO.write_text(
                json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            print(f"Guardado nuevos.json: {len(actuales)} modelos, {len(detectados)} detectados recientes")
    else:
        salida = {"updated": ahora.isoformat(), "models": actuales, "detected": detectados}
        ARCHIVO.write_text(
            json.dumps(salida, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"Guardado nuevos.json: {len(actuales)} modelos, {len(detectados)} detectados recientes")

    refrescar_conteos(actuales, hoy, limite)


if __name__ == "__main__":
    main()
