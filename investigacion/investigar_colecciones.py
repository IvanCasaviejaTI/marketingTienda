"""Investigación 2 (solo lectura, pocos pedidos): ¿la página o la colección a la que lleva cada banner
ya trae sus productos? GDU (la landing GR_COL que la corrida de campañas ya abre), El Dorado (el mismo
pedido al catálogo que ya hace, con más filas) y Ta-Ta (el buscador filtrado por colección)."""
import json
import re
import sys
import time
import urllib.parse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, "backend")

UA = {"User-Agent": "ComparadorDePrecios/1.0"}
S = requests.Session()
S.headers.update(UA)


def pedir(metodo, url, **kw):
    time.sleep(1.25)
    return S.request(metodo, url, timeout=30, **kw)


print("################ 6. GDU: ¿la landing GR_COL trae los productos?")
for url in ["https://www.disco.com.uy/productos/landing/GR_COL_10328",
            "https://www.disco.com.uy/productos/landing/GR_COL_12666",
            "https://www.geant.com.uy/productos/landing/GR_COL_12571"]:
    try:
        r = pedir("GET", url)
        html = r.text
        soup = BeautifulSoup(html, "lxml")
        items = soup.select(".product-item")
        links = re.findall(r'href="(/product/[^"?#]+)', html)
        ids = list(dict.fromkeys(re.findall(r"/product/[^\"'?#]*?/(\d{4,})", html)))
        print(f"=== {url} -> HTTP {r.status_code}, {len(html)} bytes, título «{soup.title.get_text(strip=True) if soup.title else ''}»")
        print(f"  .product-item: {len(items)} | links /product/: {len(set(links))} | ids: {len(ids)} {ids[:12]}")
        if items:
            it = items[0]
            print("  primer product-item (texto):", re.sub(r"\s+", " ", it.get_text(" ", strip=True))[:300])
            print("  primer product-item (html):", str(it)[:1500])
        for pat in ["cargar más", "Cargar más", "ver más", "Ver más", "page=", "Page=", "totalItemCount", "GR_COL",
                    "azurewebsites", "_blazor", "blazor", "<!--Blazor", "collection", "Collection", "landing"]:
            n = html.count(pat)
            if n:
                i = html.find(pat)
                trozo = re.sub(r"\s+", " ", html[max(0, i - 150):i + 250])
                print(f"  «{pat}» x{n}: …{trozo}…")
        scripts = [s.get("src") for s in soup.find_all("script") if s.get("src")]
        print("  scripts:", scripts[:20])
        cuenta = re.findall(r"(\d+)\s*(?:productos|resultados)", html, re.I)
        print("  conteos en texto:", cuenta[:10])
    except Exception as e:  # noqa: BLE001
        print(f"=== {url} ERROR {type(e).__name__}: {e}")

print("\n################ 7. EL DORADO: el pedido que ya se hace (colección del banner), con más filas")
ED = "https://www.eldorado.com.uy"
skus_ed = []
for cid in ["788", "611"]:
    try:
        r = pedir("GET", f"{ED}/api/catalog_system/pub/products/search",
                  params={"fq": f"productClusterIds:{cid}", "_from": 0, "_to": 49})
        data = r.json()
        print(f"=== colección {cid}: HTTP {r.status_code} resources={r.headers.get('resources')} n={len(data)}")
        for p in data[:8]:
            it = (p.get("items") or [{}])[0]
            of = ((it.get("sellers") or [{}])[0].get("commertialOffer") or {})
            ean = it.get("ean")
            ref = [x.get("Value") for x in it.get("referenceId") or []]
            skus_ed.append(str(it.get("itemId")))
            print(f"  {p.get('productName')} | sku {it.get('itemId')} | ref {ref} | ean {ean} | Price {of.get('Price')} | "
                  f"ListPrice {of.get('ListPrice')} | PriceWithoutDiscount {of.get('PriceWithoutDiscount')} | "
                  f"teasers {json.dumps(of.get('Teasers') or of.get('teasers') or [], ensure_ascii=False)[:200]} | "
                  f"cluster {cid}={ (p.get('productClusters') or {}).get(cid) }")
    except Exception as e:  # noqa: BLE001
        print(f"=== colección {cid} ERROR {type(e).__name__}: {e}")

print("\n################ 8. EL DORADO: simulación de carrito (la del chequeo diario) con productos de una colección")
try:
    from app.services.scraper import por_codigo as P
    v = P._VTEX["ElDorado"]
    seller = next(iter(v.sucursales))
    r = pedir("POST", f"{v.base}/api/checkout/pub/orderForms/simulation", params={"sc": v.canal},
              json={"items": [{"id": s, "quantity": 1, "seller": seller} for s in skus_ed[:10]], "country": "URY"})
    j = r.json()
    print(f"HTTP {r.status_code} | seller {seller} | claves: {list(j)}")
    print("ratesAndBenefitsData:", json.dumps(j.get("ratesAndBenefitsData"), ensure_ascii=False)[:2500])
    for it in (j.get("items") or [])[:10]:
        print(f"  sku {it.get('id')} price {it.get('price')} listPrice {it.get('listPrice')} sellingPrice {it.get('sellingPrice')} "
              f"priceTags {json.dumps(it.get('priceTags'), ensure_ascii=False)[:400]}")
except Exception as e:  # noqa: BLE001
    print(f"SIMULACIÓN ERROR {type(e).__name__}: {e}")

print("\n################ 9. TA-TA: el buscador (el del lunes) filtrado por la colección del banner")
for clave in ["productClusterIds", "productclusterids", "collection"]:
    try:
        facets = [{"key": clave, "value": "8852"},
                  {"key": "channel", "value": '{"salesChannel":"4","regionId":""}'},
                  {"key": "locale", "value": "es-uy"}]
        variables = {"first": 50, "after": "0", "sort": "score_desc", "term": "", "selectedFacets": facets}
        url = ("https://www.tata.com.uy/api/graphql?operationName=ProductsQuery&variables="
               + urllib.parse.quote(json.dumps(variables)))
        r = pedir("GET", url)
        prods = (((r.json().get("data") or {}).get("search") or {}).get("products") or {})
        edges = prods.get("edges") or []
        total = (prods.get("pageInfo") or {}).get("totalCount")
        print(f"=== clave {clave}: HTTP {r.status_code} total={total} n={len(edges)} errores={str(r.json().get('errors'))[:300]}")
        for e in edges[:6]:
            n = e.get("node") or {}
            of = ((n.get("offers") or {}).get("offers") or [{}])[0]
            print(f"  {n.get('name')} | sku {n.get('sku')} | gtin {n.get('gtin')} | price {of.get('price')} listPrice {of.get('listPrice')} "
                  f"| en 8852: {'8852' in (n.get('collectionsIds') or [])}")
        if edges:
            break
    except Exception as e:  # noqa: BLE001
        print(f"=== clave {clave} ERROR {type(e).__name__}: {e}")
