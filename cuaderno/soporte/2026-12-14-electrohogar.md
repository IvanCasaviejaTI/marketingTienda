# 🔧 Electrohogar · 14/12/2026

- **Estado:** cerrado: ya no se baja los lunes (desde el 14/12/2026 los lunes van solo GDU de Maldonado y los dos Géant, Ta-Ta y El Dorado, lo que usa pricing; PR #183)
- **Vueltas:** 0 de 3
- **Rama:** —
- **PR:** —
- **Lo abrió:** Valentina, con el veredicto de la corrida del 14/12/2026
- **Visto:** 14/12

## Qué dio el veredicto
```text
HAY QUE ARREGLAR — 5 filas con precio inválido (vacío, cero, negativo o que no es un número).
```

## Del log (sin precios ni productos)
```
(el tramo de la cadena no tiene avisos)
```

## Cómo reproducirlo
```bash
mkdir -p /tmp/soporte/repro && CADENAS="Electrohogar" SOLO_BAJAR=1 PYTHON=/tmp/venv/bin/python nohup bash backend/scripts/precios_de_la_semana.sh /tmp/soporte/repro > /tmp/soporte/repro/corrida.log 2>&1 &
python3 backend/scripts/veredicto_scrapeo.py --dir /tmp/soporte/repro --cadenas Electrohogar --comparar /tmp/cuaderno/cuaderno/soporte/2026-12-14-electrohogar.md
```

## Los números del lunes
<!-- numeros-del-lunes: {"cadena": "Electrohogar", "fecha": "14/12/2026", "publica": 501, "vistos": 501, "con_precio": 501, "filas": 501, "sucursales": {}} -->

## Vueltas
