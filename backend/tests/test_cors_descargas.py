"""La web lee el nombre de cada descarga de la cabecera Content-Disposition.

La web (Vercel) y la API (Render) son orígenes distintos: sin
expose_headers el navegador se la esconde a la página y toda cenefa suelta
bajaba como «cenefa.pptx» (Ramiro, 29/12/2026, H-201). Se prueba con la
configuración de CORS de la app de verdad, en una respuesta con Origin.
"""
import asyncio

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response


def _cors_de_la_app():
    from app.main import app

    capa = next(m for m in app.user_middleware if m.cls is CORSMiddleware)
    return capa.kwargs


def test_la_app_expone_content_disposition():
    assert "Content-Disposition" in _cors_de_la_app().get("expose_headers", [])


def test_una_descarga_con_origin_deja_leer_el_nombre():
    kwargs = dict(_cors_de_la_app())
    kwargs["allow_origins"] = ["https://web.prueba"]
    mini = FastAPI()
    mini.add_middleware(CORSMiddleware, **kwargs)

    @mini.get("/bajar")
    async def bajar():
        return Response(b"PK", headers={"Content-Disposition": 'attachment; filename="Cenefa A4 - Bebidas.pptx"'})

    async def pedir():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=mini), base_url="http://api.prueba") as http:
            return await http.get("/bajar", headers={"Origin": "https://web.prueba"})

    r = asyncio.run(pedir())
    assert r.headers["access-control-allow-origin"] == "https://web.prueba"
    expuestas = [h.strip().lower() for h in r.headers.get("access-control-expose-headers", "").split(",")]
    assert "content-disposition" in expuestas

