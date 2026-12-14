#!/usr/bin/env python3
"""Valentina y la plataforma: lo que deja la corrida de los precios de la semana, para el mail de los
lunes a pricing.

La corrida la hace el servidor de la plataforma los lunes a las 0 (precios_en_la_plataforma.py). La
rutina «📊 precios de la semana» entra con la cuenta de Valentina (permiso precios_semana.leer), con
las mismas variables que la de Clientes VIP y la de las campañas: VIP_API (la dirección de la API,
terminada en /api/v1), VIP_EMAIL y VIP_CLAVE. Las pone la rutina en cada comando; no van en el repo
(es público) y nunca se muestran.

    python3 plataforma_precios.py estado [--fecha AAAA-MM-DD]
    python3 plataforma_precios.py esperar [--fecha F] [--minutos 25]   # hasta que la corrida termine
    python3 plataforma_precios.py bajar --destino $S [--fecha F]
    python3 plataforma_precios.py pedidos --veredicto $S/veredicto.json --carpeta cuaderno/soporte

«bajar» deja en $S lo mismo que dejaba precios_de_la_semana.sh en la nube, para que lo demás no
cambie: resumen_semana.json, veredicto.json, excel/links.json, archivos.md (el bloque «📥 Los
archivos» del mail, tal cual), «Precios competencia F (resumen).xlsx» (el adjunto) y plataforma.json
(el estado de la corrida y qué se bajó). Lo que la plataforma no tiene, no lo deja.

«pedidos» deja los pedidos técnicos del veredicto en el cuaderno (veredicto_scrapeo.escribir_pedidos,
lo mismo que hacía --pedidos en la nube): el servidor no tiene el cuaderno.

«esperar» y «bajar» además le cuentan a la oficina del Escuadrón Lechuza qué está haciendo Valentina
(EN_LA_OFICINA). Si la plataforma no lo acepta, el comando sigue igual.

Sin dependencias: solo la biblioteca estándar (y veredicto_scrapeo.py, que vive al lado).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
for carpeta in (AQUI, AQUI / "campanas"):
    if str(carpeta) not in sys.path:
        sys.path.insert(0, str(carpeta))

from plataforma_campanas import ErrorDePlataforma, Plataforma, hoy_uy  # noqa: E402  (entrar, reintentar)

ESTADOS_FINALES = ("terminada", "fallo", "sin corrida")
# Lo que la oficina del Escuadrón muestra de Valentina en cada paso, y por cuántos minutos.
EN_LA_OFICINA = {
    "esperar": ("Esperando la corrida de los precios de la semana", 30),
    "bajar": ("Armando para pricing los precios de la competencia", 60),
}
# Lo que se baja: (ruta de la API, archivo en $S, si es binario).
ARCHIVOS = [
    ("resumen", "resumen_semana.json", False),
    ("veredicto", "veredicto.json", False),
    ("links", "excel/links.json", False),
    ("archivos", "archivos.md", True),
    ("liviano", "Precios competencia {fecha} (resumen).xlsx", True),
]


class PlataformaPrecios(Plataforma):
    agente = "escuadron-lechuza-valentina-precios"

    def estado(self, fecha: str) -> dict:
        return self.pedir("GET", f"/precios-semana/estado?fecha={fecha}") or {}

    def esperar(self, fecha: str, minutos: float = 25, cada: float = 60, **kw) -> dict:
        """Hasta que la corrida terminó (bien o mal) o pasan `minutos`. En la nube una tarea se corta
        a los 30 minutos: si sigue corriendo, se vuelve a llamar."""
        return super().esperar(fecha, minutos=minutos, cada=cada, **kw)

    def bajar(self, fecha: str, destino: Path) -> dict:
        destino.mkdir(parents=True, exist_ok=True)
        estado = self.estado(fecha)
        resumen = {"fecha": fecha, "estado": estado.get("estado"), "bajados": [], "faltan": []}
        for que, nombre, crudo in ARCHIVOS:
            datos = self.pedir("GET", f"/precios-semana/{que}?fecha={fecha}", crudo=True)
            if not datos:
                resumen["faltan"].append(que)
                continue
            ruta = destino / nombre.format(fecha=fecha)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
            resumen["bajados"].append(que)
        resumen["corrida"] = estado
        (destino / "plataforma.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
        return {k: v for k, v in resumen.items() if k != "corrida"}


def pedidos(veredicto: Path, carpeta: Path) -> list[str]:
    """Los pedidos técnicos del veredicto que dejó el servidor, en el cuaderno."""
    import veredicto_scrapeo as vs  # noqa: PLC0415  (vive al lado; solo biblioteca estándar)

    datos = json.loads(veredicto.read_text(encoding="utf-8"))
    if not datos.get("fecha") or not isinstance(datos.get("cadenas"), list):
        raise ErrorDePlataforma(f"{veredicto.name} no es un veredicto (falta la fecha o las cadenas)")
    return vs.escribir_pedidos(carpeta, datos["cadenas"], datos.get("preparacion"), date.fromisoformat(datos["fecha"]))


def main(argv=None, plataforma: PlataformaPrecios | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("estado", "esperar", "bajar"):
        p = sub.add_parser(nombre)
        p.add_argument("--fecha", help="AAAA-MM-DD; por defecto, hoy en Uruguay")
        if nombre == "esperar":
            p.add_argument("--minutos", type=float, default=25)
        if nombre == "bajar":
            p.add_argument("--destino", required=True)
    pe = sub.add_parser("pedidos")
    pe.add_argument("--veredicto", required=True)
    pe.add_argument("--carpeta", required=True, help="cuaderno/soporte")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    try:
        if a.cmd == "pedidos":
            tocados = pedidos(Path(a.veredicto), Path(a.carpeta))
            print("Pedidos: " + ("; ".join(tocados) if tocados else "ninguno que tocar"))
            return 0
        p = plataforma or PlataformaPrecios.desde_el_entorno()
        fecha = a.fecha or hoy_uy()
        if a.cmd in EN_LA_OFICINA:
            p.contar(*EN_LA_OFICINA[a.cmd])
        if a.cmd == "estado":
            print(json.dumps(p.estado(fecha), ensure_ascii=False, indent=1))
        elif a.cmd == "esperar":
            e = p.esperar(fecha, a.minutos)
            print(json.dumps(e, ensure_ascii=False, indent=1))
            return 0 if e.get("estado") == "terminada" else 3
        else:
            r = p.bajar(fecha, Path(a.destino))
            print(json.dumps(r, ensure_ascii=False))
            return 0 if r["estado"] == "terminada" and not r["faltan"] else 3
    except ErrorDePlataforma as e:
        print(f"!!! {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
