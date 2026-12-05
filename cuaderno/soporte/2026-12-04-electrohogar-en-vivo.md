# 🔧 Electrohogar · búsqueda en vivo · 04/12/2026

- **Estado:** cerrado (volvió a andar en la plataforma el 05/12/2026 07:13; estaba «no es del código: desde la nube anda, solo la plataforma»)
- **Vueltas:** 1 de 3
- **Rama:** soporte/2026-12-04-electrohogar-en-vivo
- **PR:** —
- **Lo abrió:** la plataforma (Doña Tina), porque la cadena no contesta en la búsqueda en vivo
- **Visto:** 04/12, 05/12

## Qué pasa
Electrohogar no contesta en la búsqueda en vivo de la plataforma (Buscar precios, el chat de Doña Tina, Don Tino y «Solo este producto»). A las personas les dice qué cadenas trajo y que esta quedó anotada para el equipo técnico; cuando vuelva a andar, les llega un aviso en la campanita que las lleva de vuelta a su consulta.

## Cómo está ahora
```text
No contesta desde: 03/12/2026 15:31 (hora de Montevideo)
Por qué: cambio — cambió cómo muestra los productos
Detalle: JSONDecodeError: Expecting value: line 1 column 1 (char 0)
Búsquedas de personas que la vieron fallar: 6
Última vez que falló: 04/12/2026 15:38
Última prueba de la plataforma: 05/12/2026 06:43
```

## Cómo reproducirlo
```bash
cd backend && python scripts/probar_cadena_en_vivo.py Electrohogar
```

## Cómo se cierra
Solo: la plataforma la vuelve a probar cada 15 minutos (y a los 2 minutos de cada publicación). Cuando anda, avisa a las personas y este pedido pasa a «cerrado» en la próxima pasada del workflow «Pedidos de la plataforma».

## Vueltas

### Vuelta 1 · 04/12/2026 (soporte)
- **Bruno:** NO ES DEL CÓDIGO. La búsqueda en vivo hace un GET a la Store API de WooCommerce (`/wp-json/wc/store/products?search=…&per_page=30`). Desde la nube del Escuadrón esa ruta (y `/wc/store/v1/products`) contestó siempre 200, `application/json`, cuerpo que empieza con `[`; `X-WP-Total` = 501 con `per_page=1` (catálogo entero). 15 términos (tildes, ñ, comillas, `&`, `/`, `%`, apóstrofe): todos JSON. Descartado que dependa de lo que busca la persona.
- El «ANDA — 0 productos con «televisor»» de `probar_cadena_en_vivo.py` es real (JSON `[]`, `X-WP-Total=0`: el sitio usa «TV»); con «tv», `probar_cadena("Electrohogar", "tv")` anda con 29 productos. Mismo resultado con el código de main y de la rama (sin commits).
- En Render, en cambio, llega un 2xx con un cuerpo que no es JSON (`JSONDecodeError … char 0`) de forma continua desde 03/12 15:31. El sitio tiene un nginx con caché propio (`X-Proxy-Cache`): lo más probable es un filtro del sitio o su hosting hacia las IP de Render. No demostrado: desde la nube no se alcanza la plataforma para ver qué cuerpo recibe.
- Nada de rodeos (ni proxies, ni cambiar de identidad, ni reintentos). 24 consultas, de a una, con 1,5–2 s de pausa.
- Queda: si vuelve a andar, el workflow lo cierra solo. Si sigue, lo que lo destraba es ver desde Render qué cuerpo llega (el detalle no guarda el content-type) o pedirle a Electrohogar que deje pasar la Store API a la plataforma.
- Vueltas: 1 de 3.
