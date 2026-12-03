"""Las fotos de los productos de las listas relacionadas (Ivan, 03/12/2026):

1. Completa el link de la foto de los que no lo tienen, sacándolo de la página
   del producto (relacionados.foto_de_publicacion: og:image o, en GDU, los
   datos del producto). Disco, Devoto y Géant usan la misma foto: se busca una
   vez por producto y se pone en las tres.
2. Guarda para siempre las que todavía no están en la base (fotos_de_cadenas),
   ya achicadas para la pantalla, con la misma función que usa
   GET /relacionados/foto («guardalas, que queden ahí siempre»).

Se puede correr las veces que haga falta: lo que ya está no se vuelve a bajar.

Uso, desde backend/ y con DATABASE_URL:
    python -m scripts.guardar_fotos_relacionadas
"""
import asyncio

from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.models.foto_de_cadena import FotoDeCadena
from app.models.watchlist_item import WatchlistItem
from app.services import relacionados as r

A_LA_VEZ = 4
GDU = ("Disco", "Devoto", "Geant")


async def completar_links() -> None:
    async with AsyncSessionLocal() as db:
        sin_foto = list((await db.execute(
            select(WatchlistItem).where(WatchlistItem.relacion_id.isnot(None), WatchlistItem.imagen.is_(None))
        )).scalars().all())
        # Un pedido por producto: en GDU, por número de producto (las tres cadenas comparten la foto).
        grupos: dict[tuple, list[WatchlistItem]] = {}
        for it in sin_foto:
            clave = ("GDU", it.sku) if it.tienda in GDU and it.sku else (it.tienda, it.url)
            grupos.setdefault(clave, []).append(it)
        turno = asyncio.Semaphore(A_LA_VEZ)

        async def link(items: list[WatchlistItem]) -> str | None:
            async with turno:
                return await r.foto_de_publicacion(items[0].url, items[0].sku, items[0].nombre)

        links = await asyncio.gather(*(link(items) for items in grupos.values()))
        completados = 0
        for items, url in zip(grupos.values(), links):
            if url:
                for it in items:
                    it.imagen = url
                    completados += 1
        await db.commit()
    print(f"sin link de foto: {len(sin_foto)} ítems ({len(grupos)} productos); "
          f"completados: {completados} ítems ({sum(1 for u in links if u)} productos)")


async def main() -> None:
    await completar_links()
    async with AsyncSessionLocal() as db:
        urls = sorted({
            u for (u,) in (await db.execute(
                select(WatchlistItem.imagen).where(WatchlistItem.relacion_id.isnot(None), WatchlistItem.imagen.isnot(None))
            )).all() if r._es_link_web(u)
        })
        ya = {h for (h,) in (await db.execute(select(FotoDeCadena.url_hash))).all()}
    faltan = [u for u in urls if r.clave_de_foto(u) not in ya]
    print(f"fotos distintas en las listas relacionadas: {len(urls)}; ya guardadas: {len(urls) - len(faltan)}; "
          f"a bajar: {len(faltan)}")

    turno = asyncio.Semaphore(A_LA_VEZ)

    async def una(url: str) -> bool:
        async with turno, AsyncSessionLocal() as db:
            return bool(await r.foto_para_pantalla(url, db))

    bien = sum(await asyncio.gather(*(una(u) for u in faltan)))
    async with AsyncSessionLocal() as db:
        cuantas, bytes_ = (await db.execute(
            select(func.count(), func.coalesce(func.sum(FotoDeCadena.tamano), 0))
        )).one()
    print(f"guardadas ahora: {bien}; no se pudieron bajar: {len(faltan) - bien}")
    print(f"en la base: {cuantas} fotos, {bytes_ / 1024 / 1024:.2f} MB "
          f"(promedio {bytes_ / max(cuantas, 1) / 1024:.1f} KB)")


if __name__ == "__main__":
    asyncio.run(main())
