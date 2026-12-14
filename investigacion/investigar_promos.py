"""Investigación (solo lectura, pocos pedidos): qué ata un producto a una promo en GDU, Ta-Ta y El Dorado."""
import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

sys.path.insert(0, "backend")
sys.path.insert(0, "backend/scripts/campanas")
import requests  # noqa: E402

import campanas_del_dia as C  # noqa: E402

UA = {"User-Agent": "ComparadorDePrecios/1.0"}
PALABRAS = re.compile(r"promo|cluster|highlight|teaser|discount|descuento|collection|coleccion|label|tag|badge|campaign|oferta|benefit", re.I)


def claves_promo(obj, ruta="", out=None, prof=0):
    """Rutas de claves que suenan a promo, con un ejemplo del valor."""
    out = {} if out is None else out
    if prof > 7:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            r = f"{ruta}.{k}" if ruta else k
            if PALABRAS.search(k) and r not in out:
                out[r] = json.dumps(v, ensure_ascii=False)[:300]
            claves_promo(v, r, out, prof + 1)
    elif isinstance(obj, list) and obj:
        claves_promo(obj[0], ruta + "[0]", out, prof + 1)
    return out


def estructura(obj, prof=0, maxp=3):
    if prof >= maxp:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: estructura(v, prof + 1, maxp) for k, v in list(obj.items())[:60]}
    if isinstance(obj, list):
        return [estructura(obj[0], prof + 1, maxp)] if obj else []
    return type(obj).__name__


UY = ZoneInfo("America/Montevideo")
ahora = dt.datetime.now(UY)
hoy = ahora.date()
web = C.Web()

print("################ 1. BANNERS DE HOY Y A DÓNDE LLEVAN")
for nombre, fn in [("GDU", lambda: C.recolectar_gdu(web, hoy, {})),
                   ("Ta-Ta", lambda: C.recolectar_tata(web, hoy)),
                   ("El Dorado", lambda: C.recolectar_eldorado(web, hoy, ahora, {}))]:
    try:
        items = fn()
    except Exception as e:  # noqa: BLE001
        print(f"=== {nombre}: ERROR {type(e).__name__}: {e}")
        continue
    banners = [i for i in items if i.get("tipo") in ("banner", "cinta", "destacado")]
    print(f"=== {nombre}: {len(items)} items, {len(banners)} banners/cintas")
    patrones = {}
    for it in banners:
        link = it.get("link") or ""
        p = urlparse(link)
        patron = re.sub(r"\d+", "N", p.path) + ("?" + re.sub(r"\d+", "N", p.query) if p.query else "")
        patrones[patron] = patrones.get(patron, 0) + 1
        print(" ", it.get("cadena"), "|", it.get("tipo"), "|", (it.get("titulo") or "")[:50], "|", link[:160],
              "|", it.get("coleccion", ""))
    print("  PATRONES DE LINK:", json.dumps(patrones, ensure_ascii=False))

print("\n################ 2. GDU: producto y precio en crudo")
try:
    from app.services.scraper import gdu_rest as G
    s = G._build_session(G._get_jwt(Path("/tmp/gdu_cache")))
    r = G._llamar(s, "GET", f"{G._BASE_PRODS}/api/accounts/{G._ACCOUNT}/products",
                  params={"Page": 1, "ItemsPerPage": 5, "IsActive": True, "Name": "coca cola"})
    j = r.json()
    print("estructura respuesta:", json.dumps(estructura(j, maxp=2), ensure_ascii=False)[:1500])
    prods = j.get("items") or []
    if prods:
        print("producto[0] completo:", json.dumps(prods[0], ensure_ascii=False)[:5000])
        print("dynamicFields:", [(d.get("fieldName"), str(d.get("fieldValue"))[:60]) for d in prods[0].get("dynamicFields") or []])
        print("claves promo producto:", json.dumps(claves_promo(prods[0]), ensure_ascii=False)[:3000])
        precios = G._get_prices_batch(s, [p["id"] for p in prods])
        print("precios: n =", len(precios))
        con_promo = [p for p in precios if (p.get("price") or {}).get("currentPrice")]
        muestra = con_promo[:2] or precios[:2]
        print("registro de precio (con promo si hay):", json.dumps(muestra, ensure_ascii=False)[:4000])
        print("claves promo precio:", json.dumps(claves_promo(muestra[0] if muestra else {}), ensure_ascii=False)[:2000])
except Exception as e:  # noqa: BLE001
    print("GDU ERROR", type(e).__name__, e)

print("\n################ 3. TA-TA: nodo del buscador en crudo")
try:
    from app.services.scraper import tata_graphql as T
    facets = T.categorias()[0]["hijos"][0]["slug"].split("/")
    url = T._build_url(facets, first=3)
    j = T._fetch(url)
    print("estructura respuesta:", json.dumps(estructura(j, maxp=5), ensure_ascii=False)[:2500])
    edges = (((j or {}).get("data") or {}).get("search") or {}).get("products", {}).get("edges") or []
    skus = []
    if edges:
        nodo = edges[0]["node"]
        print("nodo[0] completo:", json.dumps(nodo, ensure_ascii=False)[:5000])
        print("claves promo nodo:", json.dumps(claves_promo(nodo), ensure_ascii=False)[:3000])
        skus = [e["node"].get("sku") for e in edges if e["node"].get("sku")]
    # el catálogo que ya se consulta para los códigos de barras (de a 50)
    params = [("fq", f"skuId:{s}") for s in skus[:3]] + [("_from", 0), ("_to", 2), ("sc", T.CANAL)]
    r = T._SESSION.get(T.CATALOGO, params=params, timeout=20)
    cat = r.json() if r.status_code == 200 else []
    print("catálogo Ta-Ta: HTTP", r.status_code, "| n:", len(cat))
    if cat:
        print("claves producto catálogo:", list(cat[0].keys()))
        print("productClusters:", json.dumps(cat[0].get("productClusters"), ensure_ascii=False)[:1500])
        print("clusterHighlights:", json.dumps(cat[0].get("clusterHighlights"), ensure_ascii=False)[:800])
        co = (((cat[0].get("items") or [{}])[0].get("sellers") or [{}])[0].get("commertialOffer") or {})
        print("commertialOffer claves:", list(co.keys()))
        for k in ("Teasers", "PromotionTeasers", "DiscountHighLight"):
            print(" ", k, json.dumps(co.get(k), ensure_ascii=False)[:800])
except Exception as e:  # noqa: BLE001
    print("TA-TA ERROR", type(e).__name__, e)

print("\n################ 4. EL DORADO: producto de intelligent search en crudo")
try:
    r = requests.get("https://www.eldorado.com.uy/_v/api/intelligent-search/product_search/",
                     params={"query": "coca cola", "count": 2}, headers=UA, timeout=20)
    j = r.json()
    ps = j.get("products") or []
    print("recordsFiltered:", j.get("recordsFiltered"), "| n:", len(ps))
    if ps:
        print("claves producto:", list(ps[0].keys()))
        print("productClusters:", json.dumps(ps[0].get("productClusters"), ensure_ascii=False)[:1500])
        print("clusterHighlights:", json.dumps(ps[0].get("clusterHighlights"), ensure_ascii=False)[:800])
        co = (((ps[0].get("items") or [{}])[0].get("sellers") or [{}])[0].get("commertialOffer") or {})
        print("commertialOffer claves:", list(co.keys()))
        for k in ("teasers", "Teasers", "PromotionTeasers", "discountHighlights", "DiscountHighLight"):
            if k in co:
                print(" ", k, json.dumps(co[k], ensure_ascii=False)[:800])
        print("claves promo producto:", json.dumps(claves_promo(ps[0]), ensure_ascii=False)[:3000])
    # el tamaño de una colección de banner: cuántos productos trae, sin bajarlos
    r = requests.get("https://www.eldorado.com.uy/api/catalog_system/pub/products/search",
                     params={"fq": "productClusterIds:788", "_from": 0, "_to": 0}, headers=UA, timeout=20)
    print("colección 788: HTTP", r.status_code, "| resources:", r.headers.get("resources"))
except Exception as e:  # noqa: BLE001
    print("EL DORADO ERROR", type(e).__name__, e)

print("\n################ 5. SIMULACIÓN DE CARRITO (la que ya usa el chequeo diario): promos por producto")
try:
    from app.services.scraper import por_codigo as P
    ses = requests.Session()
    ses.headers.update(UA)
    # SKUs con descuento: los del buscador de cada cadena que vienen con precio de lista mayor
    muestras = {}
    try:
        j = T._fetch(T._build_url(["almacen"], first=50))
        edges = (((j or {}).get("data") or {}).get("search") or {}).get("products", {}).get("edges") or []
        muestras["Ta-Ta"] = [e["node"].get("sku") for e in edges if e["node"].get("sku")][:40]
    except Exception as e:  # noqa: BLE001
        print("Ta-Ta muestra ERROR", e)
    try:
        r = requests.get("https://www.eldorado.com.uy/_v/api/intelligent-search/product_search/",
                         params={"query": "oferta", "count": 40}, headers=UA, timeout=20)
        ids = []
        for p in r.json().get("products") or []:
            for it in p.get("items") or []:
                if it.get("itemId"):
                    ids.append(it["itemId"])
        muestras["ElDorado"] = ids[:40]
    except Exception as e:  # noqa: BLE001
        print("El Dorado muestra ERROR", e)
    for cadena, skus in muestras.items():
        v = P._VTEX[cadena]
        seller = next(iter(v.sucursales))
        r = ses.post(f"{v.base}/api/checkout/pub/orderForms/simulation", params={"sc": v.canal},
                     json={"items": [{"id": s, "quantity": 1, "seller": seller} for s in skus], "country": "URY"},
                     timeout=30)
        j = r.json()
        print(f"=== {cadena} (vendedor {seller}): HTTP {r.status_code}, {len(j.get('items') or [])} ítems")
        print("claves respuesta:", list(j.keys()))
        rab = (j.get("ratesAndBenefitsData") or {}).get("rateAndBenefitsIdentifiers") or []
        print("promociones del carrito (ratesAndBenefitsData):", len(rab))
        for x in rab[:25]:
            print("  ", json.dumps({k: x.get(k) for k in ("id", "name", "description", "featured", "matchedParameters")}, ensure_ascii=False)[:400])
        con = [it for it in j.get("items") or [] if it.get("priceTags")]
        print("ítems con priceTags:", len(con))
        for it in con[:6]:
            print("  ", it.get("id"), "| precio", it.get("price"), "| lista", it.get("listPrice"), "| venta", it.get("sellingPrice"),
                  "| priceTags", json.dumps(it.get("priceTags"), ensure_ascii=False)[:500])
except Exception as e:  # noqa: BLE001
    print("SIMULACIÓN ERROR", type(e).__name__, e)
