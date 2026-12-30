# 🔧 Electrohogar · búsqueda en vivo · 29/12/2026

- **Estado:** cerrado (volvió a andar en la plataforma el 30/12/2026 02:21; estaba «abierto»)
- **Vueltas:** 0 de 3
- **Rama:** —
- **PR:** —
- **Lo abrió:** la plataforma (lo notó Valentina), porque la cadena no contesta en la búsqueda en vivo
- **Visto:** 29/12, 30/12

## Qué pasa
Electrohogar no contesta en la búsqueda en vivo de la plataforma (Buscar precios, el chat con Valentina, Don Tino y «Solo este producto»). A las personas les dice qué cadenas trajo y que esta quedó anotada para el equipo técnico; cuando vuelva a andar, les llega un aviso en la campanita que las lleva de vuelta a su consulta.

## Cómo está ahora
```text
No contesta desde: 29/12/2026 18:04 (hora de Montevideo)
Por qué: bloqueo — no nos dejó entrar
Detalle: HTTP 202 text/html: una verificación anti-robots en vez de los productos
Búsquedas de personas que la vieron fallar: 2
Última vez que falló: 29/12/2026 18:06
Última prueba de la plataforma: 30/12/2026 00:21
```

## Cómo reproducirlo
```bash
cd backend && python scripts/probar_cadena_en_vivo.py Electrohogar
```

## Cómo se cierra
Solo: la plataforma la vuelve a probar cada 15 minutos (y a los 2 minutos de cada publicación). Cuando anda, avisa a las personas y este pedido pasa a «cerrado» en la próxima pasada del workflow «Pedidos de la plataforma».

## Vueltas
