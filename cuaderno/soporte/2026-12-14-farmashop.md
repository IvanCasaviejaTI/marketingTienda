# 🔧 FarmaShop · 14/12/2026

- **Estado:** cerrado: ya no se baja los lunes (desde el 14/12/2026 los lunes van solo GDU de Maldonado y los dos Géant, Ta-Ta y El Dorado, lo que usa pricing; PR #183)
- **Vueltas:** 0 de 3
- **Rama:** —
- **PR:** —
- **Lo abrió:** Valentina, con el veredicto de la corrida del 14/12/2026
- **Visto:** 14/12

## Qué dio el veredicto
```text
HAY QUE ARREGLAR — se cortó: RuntimeError: FarmaShop: no contestó.
```

## Del log (sin precios ni productos)
```
07:26:18 WARNING FarmaShop: {'cat': '2', 'pageSize': 1, 'currentPage': 1}, intento 1/3 — 403 Client Error: Forbidden for url: https://tienda.farmashop.com.uy/graphql
07:26:21 WARNING FarmaShop: {'cat': '2', 'pageSize': 1, 'currentPage': 1}, intento 2/3 — 403 Client Error: Forbidden for url: https://tienda.farmashop.com.uy/graphql
07:26:27 WARNING FarmaShop: {'cat': '2', 'pageSize': 1, 'currentPage': 1}, intento 3/3 — 403 Client Error: Forbidden for url: https://tienda.farmashop.com.uy/graphql
07:26:27 ERROR FarmaShop: se cortó — FarmaShop: no contestó
07:26:27 WARNING FarmaShop: la corrida no terminó bien — queda el archivo anterior tal cual
!!! FarmaShop terminó con error (código 1)
```

## Cómo reproducirlo
```bash
# FarmaShop le contestó 403 a la nube (01/12/2026, el mismo servidor de FarmaShop y Botiga): diagnosticá si sigue; Magento se prueba con Pigalle
mkdir -p /tmp/soporte/repro && CADENAS="FarmaShop" SOLO_BAJAR=1 PYTHON=/tmp/venv/bin/python nohup bash backend/scripts/precios_de_la_semana.sh /tmp/soporte/repro > /tmp/soporte/repro/corrida.log 2>&1 &
python3 backend/scripts/veredicto_scrapeo.py --dir /tmp/soporte/repro --cadenas FarmaShop --comparar /tmp/cuaderno/cuaderno/soporte/2026-12-14-farmashop.md
```

## Los números del lunes
<!-- numeros-del-lunes: {"cadena": "FarmaShop", "fecha": "14/12/2026", "publica": null, "vistos": null, "con_precio": null, "filas": 0, "sucursales": {}} -->

## Vueltas
