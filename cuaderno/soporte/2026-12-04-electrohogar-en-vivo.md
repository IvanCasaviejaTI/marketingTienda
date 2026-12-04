# 🔧 Electrohogar · búsqueda en vivo · 04/12/2026

- **Estado:** en curso desde 2026-12-04 10:34 UTC
- **Vueltas:** 0 de 3
- **Rama:** soporte/2026-12-04-electrohogar-en-vivo
- **PR:** —
- **Lo abrió:** la plataforma (Doña Tina), porque la cadena no contesta en la búsqueda en vivo
- **Visto:** 04/12

## Qué pasa
Electrohogar no contesta en la búsqueda en vivo de la plataforma (Buscar precios, el chat de Doña Tina, Don Tino y «Solo este producto»). A las personas les dice qué cadenas trajo y que esta quedó anotada para el equipo técnico; cuando vuelva a andar, les llega un aviso en la campanita que las lleva de vuelta a su consulta.

## Cómo está ahora
```text
No contesta desde: 03/12/2026 15:31 (hora de Montevideo)
Por qué: cambio — cambió cómo muestra los productos
Detalle: JSONDecodeError: Expecting value: line 1 column 1 (char 0)
Búsquedas de personas que la vieron fallar: 1
Última vez que falló: 03/12/2026 15:31
Última prueba de la plataforma: 04/12/2026 06:41
```

## Cómo reproducirlo
```bash
cd backend && python scripts/probar_cadena_en_vivo.py Electrohogar
```

## Cómo se cierra
Solo: la plataforma la vuelve a probar cada 15 minutos (y a los 2 minutos de cada publicación). Cuando anda, avisa a las personas y este pedido pasa a «cerrado» en la próxima pasada del workflow «Pedidos de la plataforma».

## Vueltas
