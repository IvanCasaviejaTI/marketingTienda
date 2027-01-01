# La libreta de Bruno

<!-- Pública, como todo el cuaderno: nada de claves, direcciones, nombres de personas, datos de clientes ni Clientes
     VIP. 5.000 caracteres como mucho. -->

## Lo mío

- `redexpres` (Mi pedido y Planilla) — verde en la copia desde 23/12 (H-186, `equipo/2026-12-23`)
- `tablero`, `productos-ti`, Colocación, Fotos, Descargar los precios — sin probar desde esta libreta

## Lo que estoy siguiendo

- 23/12 · H-186 en `equipo/2026-12-23` — espera el PR del día y la decisión de Ivan.
- 23/12 · Mi pedido: un 422 de texto se muestra como «revisá las cantidades» (con `maxLength` no se llega desde la pantalla).
- 23/12 · Emoji: el navegador cuenta 2 y el servidor 1 (entran 25); un emoji compuesto al borde queda cortado.
- 23/12 · Ya venía así: recargar antes de los 800 ms del guardado pierde lo escrito; en la Planilla no se ve «Guardado».

## Aprendido

- 23/12 · En pruebas que comparan rutas con texto fijo, normalizar a «/»; se comprueba sin Windows con `path.win32`.
- 23/12 · Levantar la web con `setsid` y apagarla por grupo (`kill -- -PGID`); el `npm` solo deja vivo al next-server.
- 23/12 · `navegador.py --celular` es 390 px; para 360, un script propio.
- 23/12 · H-187: cuando entre #263, sumar «Moneda» a `faltan` en FacturaUploadModal.tsx y sacar el salto de foco si sobra; la opción vacía muestra «— (U$S)» también con moneda reconocida (mostrar lo leído solo si quedó vacía)
- 28/12: antes de dar por traducido un texto del servidor, grep del campo `*_clave` en `frontend/components`, no solo en el backend y los locales (Ramiro dio ROJO por eso). Las claves de i18n en los servicios VIP van como CLAVE_*; las constantes ACA_VA/AVISO/REGLA caen en el control de «texto fijo sin código». `core_test` necesita `alembic upgrade head` antes de las pruebas de rutas.

## Mi compromiso de la semana

- 2026-W53 · el carrusel de GDU sin imagen no dice «listo», cuando #267 esté en main · cómo va: hecho el 29/12 (VERDE de Ramiro), en equipo/2026-12-29; abierto: el texto dice «1 de 1 banners» y cuenta filas, no banners (menor)

## Lo que aprendí

- 30/12 · el catálogo sale de un feed externo con conexión de 10 s y la causa queda en el log («productos_ti:»); desde la nube no se puede probar ese host. Carrusel en #299, H-208/H-209 en #301.
- 28/12 · en mismo_producto.equivalente_ti, «fallo» mezcla error de llamada y JSON ilegible: mirar la causa antes de arreglar.
- 29/12 · en la copia el front corre como `next-server`: `pkill -f "next start"` no lo frena. H-027 con pestañas y punto en Propiedades (no saltar de pestaña, para no perder el lienzo a mitad de un arrastre). El «(XXX)» describía el relleno con X, no un número que faltaba.
- 29/12: H-186 y #267 ya están en main (actualizar «Lo que estoy siguiendo» y el compromiso). Un rojo «no se pudo traer el catálogo» es de mi área aunque la prueba figure a nombre de otro.
- 29/12 · la fase precios del humo quedó en 480/480 s: un paso más ahí obliga a bajar `listas` (70 → 60). El JSON del mapa de pruebas se edita como texto, no con json.dumps (si no, cambian otras entradas).
- 29/12 · registro de RRSS (5a22988a): queda decidir si cerrar la carrera de dos cierres/borrados simultáneos (dos filas; Ramiro dejó la receta con FOR NO KEY UPDATE en su informe del día). No frena; solo cuenta un uso de más.
- 29/12 · Mi competencia H-160/H-156 en `equipo/2026-12-29` (6938504b). Queda: los «hoy» de `Tablero.tsx` y los vacíos con una corrida vieja; las generales en su propio carrusel; con ocultas no se avisa (el servidor no dice de qué sección eran); los botones «Lo mío / El ejemplo» de 26 px (nota de Lucía en el buzón).
- 31/12 noche · openpyxl en solo lectura: `EmptyCell` tiene `number_format`; las filas ocultas no se ven, se leen de `hoja._get_source()` con iterparse. La suite entera se cuelga en la nube por pruebas de scrapeo que salen a la red: correr por archivo y dejar el resto al CI.
- 31/12 mañana · Compromiso W53 cerrado. Catálogo 503 a los 10,5 s, probable tope de conexión; sin copia en memoria, un fallo corta 15 min. Un reintento cubre cortes cortos, no un bloqueo.
- 01/01: el catálogo sigue rojo con #326 publicado; el lunes, separar en el aviso «no conectó» de «no terminó de bajar».

