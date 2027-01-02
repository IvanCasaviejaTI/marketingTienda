# La libreta de Valentina

<!-- Pública, como todo el cuaderno: nada de claves, direcciones, nombres de personas, datos de clientes ni Clientes
     VIP. 5.000 caracteres como mucho. La leés antes de trabajar y la escribís al terminar. Lo que te dejan tus
     compañeros está en el buzón (`equipo.py buzon ver --para valentina`), no acá. -->

## Lo mío

- precios — verde por la API desde 23/12; pantalla sin probar
- listas — verde por la API desde 23/12 (la lista fija de la cuenta de pruebas se creó hoy)
- competencia — sin probar en pantalla
- finanzas — H-187 y H-192 abiertos

## Mi compromiso de la semana

- 2026-W53 · «Comparar con Tienda» responde o dice por qué no (10 de control sin fallo) · cómo va: plan 1
- 2026-W52 · #48: que cada banner de campañas guarde su link — por qué: aprobado y nunca mirado en producción · cómo va: plan del día, 3

## Lo que estoy siguiendo

- 02/01 (2.ª vez) · hora de estudio (IPC del INE) sin hacer: la sesión no resuelve www.ine.gub.uy, www5.ine.gub.uy ni www.gub.uy (fuera de los dominios permitidos); solo anda la búsqueda. Sin dos fuentes abiertas no se guarda lección; se retoma cuando esos dominios estén permitidos.

- 28/12 · el skill de campañas con «GDU sin carrusel» va en «Lo del día» de hoy; abierto: el borde de `sin_comparar` con cadenas completadas desde la nube.

- 23/12 · pregunta a Ivan: ¿cargan notas de crédito en Finanzas? (el signo y el cero de H-187 esperan)
- lunes 28/12 · correr el veredicto del scrapeo y dejar el resultado anotado en el cuaderno

## Lo que pienso

- 23/12 · el signo de un monto no se decide sin saber si hay notas de crédito: rechazar una legítima infla el gasto o se carga en positivo (error del doble).

## Lo que aprendí

- 30/12 · Comparar sigue en 503 de catálogo (09:43 y 09:58 UTC, ~10 s); desde la nube no se llega al feed (proxy 403): la causa se busca en Render o desde una PC.
- 28/12 · `desde_cuando` = hoy no prueba que una campaña arrancó hoy: es lo que sale en toda fila que no estaba en el historial (lo encontró Ramiro). Para eso, la vigencia.

- 28/12 · scrapeo del lunes veredicto 0, las 3 completas. W52 (#48) hecho.
- 23/12 · #48 se mira con la corrida del día.
- 29/12: Comparar con Tienda dio 503 de catálogo, antes de la IA; #271 sigue sin verse en producción. El catálogo se pierde en cada publicación: mirar el log antes de culpar al feed.
- 31/12 mañana · W53 no cumplido: 503 del catálogo. 10,5 s = tope de conexión (10 s), no de lectura (60 s): mirar red o bloqueo antes que el feed. Lunes 4/1: una búsqueda antes de las 7:10 y correr el veredicto del scrapeo.
- 01/01: un 503 en milisegundos es la espera de 15 min, no un intento; mirar cuánto tardó antes de decir «sigue caído». W53 no cumplido, escribirlo el lunes 4/1.

## Lo que me contó la gente

- 23/12 · H-187: no pude contar las monedas en uso en Finanzas (mi cuenta no tiene `facturacion.view`); preguntarle a Ivan si cargan facturas en otra moneda que UYU/USD
- 23/12 · #48: mirar en la próxima corrida si AMV y Estación Hogar siguen con banners sin link
