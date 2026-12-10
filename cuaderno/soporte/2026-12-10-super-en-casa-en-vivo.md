# 🔧 Super en Casa · búsqueda en vivo · 10/12/2026

- **Estado:** no es del código
- **Vueltas:** 0 de 3
- **Rama:** —
- **PR:** #180 (sale de la búsqueda en vivo) y #181 (el lunes, YA CONOCIDO)
- **Lo abrió:** la plataforma (Doña Tina), porque la cadena no contesta en la búsqueda en vivo
- **Visto:** 10/12

## Qué pasa
Super en Casa no contesta en la búsqueda en vivo de la plataforma (Buscar precios, el chat de Doña Tina, Don Tino y «Solo este producto»). A las personas les dice qué cadenas trajo y que esta quedó anotada para el equipo técnico; cuando vuelva a andar, les llega un aviso en la campanita que las lleva de vuelta a su consulta.

## Cómo está ahora
```text
No contesta desde: 09/12/2026 15:48 (hora de Montevideo)
Por qué: bloqueo — no nos dejó entrar
Detalle: HTTP 403
Búsquedas de personas que la vieron fallar: 1
Última vez que falló: 09/12/2026 15:48
Última prueba de la plataforma: 10/12/2026 02:50
```

## Cómo reproducirlo
```bash
cd backend && python scripts/probar_cadena_en_vivo.py Super en Casa
```

## Cómo se cierra
Solo: la plataforma la vuelve a probar cada 15 minutos (y a los 2 minutos de cada publicación). Cuando anda, avisa a las personas y este pedido pasa a «cerrado» en la próxima pasada del workflow «Pedidos de la plataforma».

## Vueltas

### 10/12/2026 · en sesión con Ivan
- **NO ES DEL CÓDIGO.** Super en Casa no deja entrar a servidores de fuera de Uruguay: desde 20 servidores de 14 países (Brasil, Estados Unidos, Alemania…) su API y su página de inicio dan 403 con la página de Apache «You don't have permission to access this resource»; desde Uruguay, 200. El servidor de la plataforma está en Estados Unidos: nunca la pudo leer desde que se publicó (09/12).
- Ivan decidió: sale de la búsqueda en vivo y se baja los lunes desde la PC de la oficina, avisándole antes. El lunes el veredicto la da YA CONOCIDO.
- Lo único que la haría andar desde el servidor: que Super en Casa habilite al servidor de la plataforma.
