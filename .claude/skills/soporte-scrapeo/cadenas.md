# Las cadenas: API, topes y trampas

Lo que se sabe de cada una, del código de `backend/scripts/scrapeo_total.py` y
`backend/app/services/scraper/`. Cuando aprendas algo nuevo de una cadena, sumalo acá con la fecha, en el
mismo PR del arreglo.

Desde el 09/12/2026 son las 24 de Buscar precios (GDU son Disco, Devoto y Géant): las claves de los
lunes son `GDU Ta-Ta ElDorado LOi FarmaShop Pigalle Electrohogar CoverCompany Farmacity SanRoque ElClon
Mosca Divino Botiga DIMM Stienda ZonaTecno AMV Fama EstacionHogar SuperEnCasa Sodimac` (sin espacios: el
`.sh` las separa por espacio). Las filas llevan el nombre de Buscar precios («Zona Tecno», «Estación
Hogar», «Super en Casa»). Super en Casa y, desde el 29/12/2026, Electrohogar no dejan entrar al servidor
de la plataforma: no van en los lunes del servidor (`LUNES` del `.sh`, `veredicto_scrapeo.DEL_LUNES`) y se
bajan desde la PC de la oficina (`NO_DESDE_EL_SERVIDOR`, con su porqué en el mail).

Los topes de tiempo están en `precios_de_la_semana.sh`: GDU 60 min, FarmaShop 90, El Dorado 45, El Clon
40, Super en Casa 40, Ta-Ta 30, San Roque 30, Mosca 30, Fama 30, Estación Hogar 30, Sodimac 30 y el resto
20 (en el servidor, `TOPES_MIN` de `precios_en_la_plataforma.py`: los mismos, salvo GDU 100).

Lo que cada bajada deja en `resumen.json` (lo que lee el veredicto): `cobertura` (`publica`, lo que el
sitio dice que tiene, `null` si no se pudo leer; `vistos` y `con_precio`, en la misma unidad),
`sucursales` (lo mismo por sucursal, con sus `filas` y `fallidos`), `fallidos` y `fallidos_total` (lo
que no salió ni reintentando), `fin` (las que no dicen cuántos tienen), `extra` (lo propio de GDU, de
FarmaShop y Botiga y de Fama y Estación Hogar), `estado`, `error`, `segundos` y `limitada`. Las pruebas
de cada bajada, con sitios falsos, están en `tests/test_cobertura_scrapeo.py`,
`tests/test_scrapeo_magento.py`, `tests/test_cadenas_nuevas.py` (las cinco del 07/12/2026),
`tests/test_las_22_cadenas.py` (las siete del 09/12/2026) y `tests/test_super_en_casa_y_sodimac.py`,
con respuestas guardadas de cada sitio en `tests/data/`.

**«Precio sin cambios desde» (31/12/2026, `precio_desde` de cada fila).** Primero manda «Disponible»; solo donde
la cadena no publica el stock va la fecha (`historia_precios.py`). GDU: el `lastUpdatedDate` de su API de precios
(`gdu_rest.precio_desde`, en hora de Montevideo; GDU puede volver a cargar un precio igual y entonces la fecha es
la de esa carga). LOi, Sodimac y Super en Casa no traen nada del precio (LOi: `product_modify_date` es de cualquier
cambio del producto; Super en Casa: solo `fechaHastaOferta`; Sodimac: ninguna fecha): sale de nuestra historia, un
archivo por cadena en el Drive del Escuadrón (`Core Tienda/Precios/Historia/<cadena>.json.gz`, archivos fijos del
almacén), que se lee al empezar la cadena y se guarda solo si terminó bien y sin `--limite-paginas` (`--historia`:
«auto» en el servidor; en la PC de la oficina, `HISTORIA=drive` para Super en Casa). En `resumen.json`, esas tres
dicen `historia_precios` (desde cuándo, vistos, cambiaron, nuevos y si se guardó). Las demás cadenas van sin fecha.

## GDU: Disco, Devoto y Géant

- **Código:** `bajar_gdu`; `app/services/scraper/gdu_rest.py` (también lo usa la búsqueda de Precios).
- **API:** los microservicios de GDU, con un token público.
  - Token: `oauth.disco.com.uy/connect/token` (`client_credentials`, `gdu-blazor`). Dura unos 15 días y
    se guarda en `<carpeta>/cache/`.
  - Catálogo: `gdu-products.azurewebsites.net/api/accounts/gdu/products` (`Page`, `ItemsPerPage`,
    `IsActive=true`).
  - Precios: `gdu-productsprices.azurewebsites.net/api/accounts/gdu/products-prices/active`
    (`ProductsIds`, repetido).
  - Sucursales: `gdu-branchoffices.azurewebsites.net/api/accounts/gdu/branch-offices` (sin token).
- **Topes:** 100 por página (si pedís más, te da 100). 100 ids por consulta de precios (más, y corta sin
  avisar).
- **Trampas:**
  - Solo valen las listas de precios con id numérico: `_YA` es la de la tarjeta, `_NORMAL` la de lista y
    `discouy*` la de la web.
  - La cadena de cada sucursal sale del rango del id (Disco 100-199, Devoto 3000-3999, Géant 1501 y
    5201) y, si no, del nombre. Hay ids que no son tiendas (`CDPerimetral`, `Marketplace`, `SUC-01`,
    `string`, `{{branchId}}`, `2606`).
  - La API de precios publica tres listas numéricas que no son ninguna sucursal: 131, 179 y 3115 (no
    están en la API de sucursales, que tiene 107 entradas, todas activas; visto el 02/12/2026 en cinco
    páginas del catálogo). Están en `_GDU_LISTAS_SIN_SUCURSAL`, en `scrapeo_total.py`.
  - Si la lista de sucursales en vivo no contesta, se usa `sucursales_gdu.json`. Una vez quedó vieja y
    costó 27 sucursales: `scripts/actualizar_sucursales_gdu.py` la regenera. Una lista con precio que no
    está en la de sucursales (ni en las de arriba) sale en `extra.sucursales_desconocidas`: puede ser una
    sucursal nueva.
  - Los productos en dólares (`FRONT_BACKEND|precioDolar`) vienen en pesos y se pasan a dólares con la
    cotización del sitio, que cambia según la lista de precios (07/12/2026: 39,95 Disco y casi todo
    Devoto, 41,73 Géant y Devoto Sayago). No la publica: `gdu_rest.tasas_gdu` la calcula con productos
    de muestra (los pesos de la API contra los U$S de su página en `www.disco.com.uy`). Las listas con
    precios viejos que no dan el de la página quedan «dudosas» y ahí no se muestran. Sin el sitio, la
    última calculada; sin ninguna, quedan en pesos: `extra.cotizacion` lo dice (`sitio`, `cache`,
    `cache vencida` o `sin cotización`) y el veredicto lo marca. Nunca el BROU: con él, un monitor que
    el sitio muestra a U$S 729 salía U$S 759,29.
  - `normalPrice` es el de mostrador; `currentPrice`, el de la promoción o la tarjeta.
  - Hay sucursales que no publican precios en la web: no es una falla (van en
    `extra.sucursales_sin_filas`; el 02/12/2026 eran 9). Los productos inactivos quedan afuera a
    propósito.
- **Cómo se mide:** productos vistos en el catálogo contra `totalItemCount`. Por sucursal la API no dice
  cuántos publica: está completa si no quedó ningún lote de precios fallido (cada lote trae todas).
  Contra el lunes se comparan sus `filas`.
- **Prueba chica (2 consultas):** la página 1 con `ItemsPerPage=1` (lee `totalItemCount`) y un lote de
  precios de pocos ids.

## Ta-Ta

- **Código:** `bajar_tata`; `app/services/scraper/tata_graphql.py`.
- **API:** el GraphQL de `www.tata.com.uy` (`/api/graphql?operationName=ProductsQuery`, GET), sobre VTEX
  Intelligent Search. La sucursal va en la faceta `channel` (`regionId` = base64 de «SW#» + el
  vendedor); 15 regiones fijas en `SUCURSALES`.
- **Topes:** `first` hasta 100 (101 da HTTP 500). `after + first` hasta 2.500 por consulta: más allá no
  devuelve nada. Por eso va por categoría, y la que declara más de 2.500, por sus hijas. La que declara
  más de 2.500 y no tiene hijas queda como fallida («se bajan 2.500»).
- **Dólares:** lo que tiene `hasMulticurrencyPrice` (heladeras, televisores…) viene en pesos y la
  página lo muestra en dólares, dividido por su cotización: `www.tata.com.uy/api/getUsdRates`
  (`cotizaciones.tasa`; 41 el 07/12/2026). Si no contesta, la última que dio; sin ninguna, en pesos.
- **Trampas:**
  - El árbol de categorías está guardado (`categorias_tata.json`, niveles 1 y 2). Sale de
    `tatauy.vtexcommercestable.com.br/api/catalog_system/pub/category/tree/2`: `www.tata.com.uy` no lo
    publica y la nube puede no llegar a ese dominio. Una categoría nueva se ve como cobertura debajo del
    99 % sin errores: hay que actualizar el JSON.
  - Ante un 429 espera 30 s. `_fetch` devuelve `None` cuando falla (no levanta) y no dice por qué: la
    primera vez que algo falla en la corrida, `bajar_tata` repite esa consulta y deja el motivo en el log
    («Ta-Ta: repetí una consulta que falló para ver por qué …»).
  - **Una sucursal nueva no se detecta.** Las 15 de `SUCURSALES` son las que se recorren y también las
    que el veredicto espera (`sucursales_esperadas`): si Ta-Ta abre una, la cadena sale COMPLETA igual, y
    «falta X» no salta nunca (si una sucursal levanta una excepción, se corta la cadena entera). El
    código no consulta ninguna lista de regiones del sitio: si aparece una sucursal (en la web, o porque
    lo dice pricing), se suma a mano a `SUCURSALES`, con su `regionId`.
- **Cómo se mide:** por sucursal, los SKU vistos (con o sin precio) contra `totalCount` de la búsqueda
  vacía de esa región. Los que no tienen precio en una sucursal no son filas, pero cuentan como vistos.
- **Prueba chica (2 consultas):** `totalCount` de una región con `first=1`, y el de una categoría.

## El Dorado

- **Código:** `bajar_eldorado`; `app/services/scraper/eldorado_rest.py`.
- **API:** VTEX IO Intelligent Search de `www.eldorado.com.uy`:
  - `/_v/api/intelligent-search/product_search/<ruta>` (`from`, `to`, `count`, `regionId`, `sort`,
    `hideUnavailableItems=false`);
  - las facetas, en `/_v/api/intelligent-search/facets/<ruta>`;
  - los departamentos, en `/api/catalog_system/pub/category/tree/1` (si no contesta, la lista
    `DEPARTAMENTOS`).
  17 tiendas con su `regionId` fijo (salen de `/api/checkout/pub/regions` con el código postal).
- **Dólares:** lo que tiene la propiedad `precioDolar` viene en pesos y la página lo muestra en dólares,
  dividido por el `dollarQuote` de `/files/productPriceCustomCurrencyConfig-master.json` (en centésimos:
  4123 = 41,23 el 07/12/2026; `cotizaciones.tasa`).
- **Topes:** 100 por página; 50 páginas por consulta (5.000; más allá, HTTP 400). Una página recortada
  (de 1000 a 1008) también da HTTP 400: siempre páginas enteras de 100. Por eso va por departamento y,
  si uno pasa de 5.000, por sus subcategorías.
- **Trampas:** el orden por nombre no es estable con nombres repetidos: se repasa ordenado por precio (si
  el repaso falla, queda como fallido). Un registro por SKU, pero se cuenta por producto (`productId`).
  Si una tienda cambia su `regionId`, esa sucursal se va a cero o trae otro catálogo. **Una tienda nueva
  no se detecta:** las 17 de `SUCURSALES` son las que se recorren y las que el veredicto espera, así que
  la cadena sale COMPLETA igual. Los `regionId` se sacaron de a un código postal, no de una lista del
  sitio: si aparece una tienda, se suma a mano.
- **Cómo se mide:** por tienda, los productos vistos contra `recordsFiltered` de la búsqueda vacía.
- **Prueba chica (2 consultas):** `recordsFiltered` de una tienda (`from=0&to=0`) y el de un
  departamento.

## LOi

- **Código:** `bajar_loi`; `live_search._loi_post` y `_extraer_algolia_key`.
- **API:** Algolia (`90i0mrelm2-dsn.algolia.net`, índice `uy_products`), con la key de búsqueda que el
  sitio le da a cualquier visitante; filtro `product_enabled:1`.
- **Topes:** 1.000 resultados por consulta: va por la faceta `category`. Una categoría de más de 1.000
  queda como fallida (Algolia no da más).
- **Ofertas por tiempo:** `datosHotSale` («USD 449, termina en…»): mientras dura (`inicio` a `final`,
  hora de Uruguay) su `precio_final` es el precio, y `product_price_int` queda tachado
  (`live_search.precio_loi`). Los descuentos por medio de pago no cuentan.
- **Trampas:** LOi rota la key. Ante un 403 se relee del HTML de `loi.com.uy` (el input oculto
  `algolia_key` o, desde que el sitio pasó a Next.js, `\"searchKey\":\"…\"`): si cambió la página, la
  falla está ahí (`tests/test_loi_key.py`). El feed público de LOi (`/api/v1/products.json`) es un
  subconjunto incompleto: no sirve. La nube necesita el dominio de Algolia habilitado, y también
  `loi.com.uy` para releer la key: si Algolia contesta 403 y la red no deja pasar `loi.com.uy`, el
  veredicto dice NO ES DEL CÓDIGO (`SECUNDARIOS_CON_403`). Una categoría que falla se reintenta al final,
  después de una pausa (antes cortaba en silencio).
- **El código:** `product_sku` («017257»; si no hay, su id), el mismo en el scrapeo, la búsqueda y el
  chequeo (`live_search.sku_loi`). Hasta el 09/12/2026 LOi no estaba en el chequeo diario
  (`watchlist_service._BUSCAR_POR_CADENA`): sus ítems nunca se ponían al día. Va de a uno (su key no deja
  filtrar por `product_sku`: no es una faceta).
- **Cómo se mide:** productos vistos contra `nbHits`.
- **Prueba chica (1 consulta):** `hitsPerPage=1` con la faceta `category`.

## FarmaShop, Botiga, Pigalle y Mosca (Magento 2)

- **Código:** `bajar_magento` (y `_raiz_magento`).
- **API:** el GraphQL (`POST <base>/graphql`): `products(filter: {category_id: {eq}})`, y `categoryList`
  para las hijas. Bases: `tienda.farmashop.com.uy`, `botiga.farmashop.com.uy`, `www.pigalle.com.uy` y
  `www.mosca.com.uy`.
- **FarmaShop y Botiga son dos tiendas del mismo Magento** (09/12/2026; Ivan: «son dos e-commerce
  distintos… FarmaShop no vende televisores, Botiga vende televisores»). El mismo GraphQL contesta en los
  dos dominios: sin el header `Store`, como FarmaShop (`store_code` default, raíz 2, «Base»); con
  `Store: botiga_view` (`live_search.BOTIGA_STORE`), como Botiga (raíz 48001, «Botiga_Base»: Novedades,
  Electrobelleza, Hogar…). Botiga va siempre con el header y su raíz sale de su `storeConfig`; si el
  GraphQL no contesta como `botiga_view`, la cadena se corta (bajaría lo de FarmaShop con el nombre de
  Botiga).
  - **El filtro por categoría no separa las tiendas:** el árbol de FarmaShop trae casi todo lo de Botiga
    (su «Hogar» dice 342 productos y el filtro trae más de 1.000) y su raíz, todo el sitio (18.500). Lo
    que separa es lo que el producto tiene **en esa tienda**, pedido con su header: **su página
    (`url_rewrites`) y sus categorías, las dos** (`_MAGENTO_CATALOGO_CON_PAGINA`). El televisor LG 931806
    no tiene ninguna en FarmaShop y las dos en Botiga («lg-tv-smart-uhd-4k-50.html»); la melatonina
    753807, al revés; el camión 755511 tiene página en FarmaShop pero no categorías, y ahí da 404
    (`tests/data/magento_botiga.json`). El que no tiene las dos es de la otra: no es fila ni cuenta como
    visto, y va en `extra.de_la_otra_tienda`. El link es el de su página.
  - Medido el 09/12/2026 barriendo la raíz de cada tienda y abriendo 25 páginas de cada caso: con las
    dos, abrían 25 de 25 (14.960 en FarmaShop, 2.506 en Botiga); sin ninguna, 0 de 25; con página y sin
    categorías, 0 de 25 en FarmaShop (211) y 10 de 25 en Botiga (43); con categorías y sin página, 3 de
    25 y 3 de 10 (el resto, 404 o redirigidas). Con solo la página se colaban los 211 de FarmaShop. Lo
    que venden las dos (~200) está en las dos, una vez en cada una. El barrido de la raíz pide solo la
    página (`_MAGENTO_CATALOGO_SOLO_PAGINA`): con las categorías, sus páginas hondas pasan de 18 s a más
    de 30 y el servidor corta (la 15 a la 18 de FarmaShop no contestaron en ninguna vuelta ese día). Lo
    que cuelga solo de la raíz no tiene categorías aunque se venda: ahí vale la página sola (de los que
    suma así, abren ~7 de cada 10). Sin las categorías, las páginas hondas igual fallan a veces en una
    vuelta (la 15 y la 18): las otras vueltas las recuperan.
  - Antes, Botiga quedaba afuera «para no contar dos veces», y FarmaShop se llevaba ~2.300 productos de
    Botiga (televisores, heladeras, lavarropas…) con un link a `tienda.farmashop.com.uy` que daba 404.
- **Topes:** la búsqueda vacía da 0: se parte de la raíz (`category_id` 2). Hasta 1.000 por consulta
  (con 5.000 el servidor corta a los 30 s). FarmaShop tarda hasta 25 s por consulta: timeout de 60 s y
  3 intentos. **Mosca, hasta 500** (`_MAGENTO_PAGINA_DE`): con 501 o más contesta `total_count: 0` y
  ninguno, sin error (07/12/2026). Si Mosca sale con 0 filas y sin errores, mirá eso primero.
- **Trampas:**
  - Paginando, el catálogo se reordena entre una página y otra (empates, réplicas): el 02/12/2026
    salieron 3.970 de 18.134. Ordenar no sirve: solo acepta `position`, `relevance` y `special_pickup`
    (se vio con la introspección del GraphQL). Por eso cada categoría va en UNA consulta; la de más de
    1.000, por sus hijas; lo que cuelga solo de la raíz, barriendo por páginas hasta que una vuelta no
    trae nada nuevo.
  - Pigalle devolvió 99 en una página del medio: el barrido va por cantidad de páginas, no hasta la
    primera corta.
  - En el barrido, una página que no contesta en ninguna vuelta queda como fallida. El 02/12/2026 las
    páginas 15, 17 y 18 de la raíz de FarmaShop fallaron los tres intentos en una vuelta y contestaron en
    la siguiente: esas no cuentan.
  - El link: FarmaShop y Botiga, el de su página (`url_rewrites`, termina en `.html`); Pigalle y Mosca,
    `url_key` sin `.html` (con `.html`, 404): `live_search.sufijo_magento`.
  - Los nombres vienen con entidades HTML en Mosca y Pigalle («15,6&quot;»): se desescapan
    (`_sin_entidades`, 09/12/2026), como en la búsqueda en vivo.
  - Mosca (papelería, juguetería, libros, regalos y tecnología; ~12.250 productos): su `robots.txt` no
    deja pedir links con «?». El GraphQL va por POST, sin «?».
  - **Mosca muestra cada producto en su moneda** («U$S 249» un auricular, «$ 690» un cuaderno) y su
    GraphQL dice `UYU` en todos: el número es el que se ve, la moneda está en el atributo `currency` del
    producto (`custom_attributesV2`; `live_search.MAGENTO_ATRIBUTO_MONEDA`). Pedirlo con el catálogo
    hace cada consulta de 500 unas 8 veces más lenta: los lunes se baja el catálogo y después la moneda,
    de a 200 códigos (`_monedas_magento`); el 07/12/2026, 1.128 en dólares y 11.105 en pesos, en 12 min
    en total. El producto cuya moneda no se supo no es una fila y queda en
    `fallidos` («la moneda de N productos»). La búsqueda en vivo y el chequeo diario la piden junto con
    el precio.
  - **FarmaShop le contestó 403 a la nube** el 01/12/2026 (desde una PC en Uruguay andaba). Desde el
    03/12/2026 es algo para arreglar, no «ya conocido» (Ivan): diagnosticá si sigue y por qué antes de
    darlo por bloqueo. Mientras la nube no llegue, el código de Magento se prueba de verdad con Pigalle.
    Botiga es el mismo servidor: lo mismo.
  - **Pigalle, en vivo (09/12/2026):** su búsqueda usaba el autocompletar (`/search/ajax/suggest/`), que no
    trae el SKU, porque su GraphQL contestaba «Internal server error» a toda búsqueda. Ese día el GraphQL
    ya buscaba bien (`products(search:)`, 2 a 3 s por página): la búsqueda y el chequeo en lote (10 SKU por
    pedido, como FarmaShop) van por ahí, con el mismo SKU y precio que el scrapeo. Si vuelve a fallar, queda
    el autocompletar (sin SKU; el chequeo lo encuentra por el nombre). Un GraphQL que contesta con errores
    y sin productos es una falla de la cadena, no «no lo tiene». Ojo: su GraphQL no muestra lo que no tiene
    stock (ni buscando, ni por SKU, ni por `url_key`) y el scrapeo sí lo baja: en el control de precios
    salen como «no aparece» (4 de 40 el 09/12/2026, todos «Sin stock» en su página).
- **Cómo se mide:** SKU vistos contra `total_count` de la raíz. En FarmaShop y Botiga, contra el de su
  raíz menos lo que es de la otra tienda (`extra.de_la_otra_tienda`): el 09/12/2026, Botiga 2.531 de
  2.911 − 380, y FarmaShop 15.836 de 18.500 − 2.664 (control de precios: 15 de 15 en cada una).
- **Prueba chica (2 consultas):** `total_count` de la raíz con `pageSize: 1`, y la lista de sus hijas.
  Para Botiga, antes, `{ storeConfig { store_code root_category_id } }` con `Store: botiga_view`.

## Electrohogar (WooCommerce)

- **Desde la oficina (29/12/2026):** está en SiteGround, y desde por lo menos el 21/12/2026 le contesta al
  servidor de la plataforma (Render, Estados Unidos) un HTTP 202 `text/html` con su verificación anti-robots
  (`/.well-known/sgcaptcha/`) en vez de los productos; el 15/12 todavía andaba, y desde una PC en Uruguay anda
  (con el User-Agent de requests: con cara de Chrome corta la conexión). Ivan: como Super en Casa. No se busca en
  vivo, el chequeo diario de las listas no mira sus productos, no va en los lunes del servidor (se baja desde la
  PC de la oficina) y las campañas la informan «se baja desde la oficina». No se esquiva: el día que deje entrar,
  `probar_cadena_en_vivo.py Electrohogar` lo dice y vuelve con un PR (sacarla de `DESDE_LA_OFICINA` y de
  `NO_DESDE_EL_SERVIDOR`, y del `LUNES` del `.sh`).
- **Código:** `bajar_woocommerce`.
- **API:** la Store API (`<base>/wp-json/wc/store/v1/products?per_page=100&page=N`), sin login. El total
  viene en las cabeceras `X-WP-Total` y `X-WP-TotalPages` de la primera página. Los precios, en la
  unidad mínima (`currency_minor_unit`). El GET va sin `Content-Type` (algunos firewalls de WordPress
  contestan 403).
- **Topes:** 100 por página.
- **Trampas:** una página que falla se reintenta una vez después de una pausa y, si no sale, queda
  como fallida y se sigue con la próxima (antes cortaba todo lo que venía después); tres seguidas que
  fallan cortan con `fin: error`. Si la primera no contesta, la cadena se corta.
- **El código:** Electrohogar no carga SKU (viene `""`): va el id del producto, en el scrapeo y, desde el
  09/12/2026, también en la búsqueda en vivo (antes, ninguno: el chequeo no encontraba nada del scrapeo).
  El chequeo diario lo pide por el id, de a 100 (`include=`, `por_codigo._lote_woocommerce`): su búsqueda
  no encuentra algunos productos por el nombre entero (4 de 15 en el control de ese día; hay dos «HORNO DE
  EMPOTRAR – SMARTLIFE»). Los nombres traen entidades de HTML («&#8211;»): el chequeo las compara sin
  ellas, y desde el 09/12/2026 el scrapeo las desescapa (`_sin_entidades`: 82 filas ese día), como la
  búsqueda.
- **Cómo se mide:** productos vistos contra `X-WP-Total`.
- **Prueba chica (1 consulta):** la página 1 con `per_page=1`, para leer la cabecera.

## CoverCompany (Shopify)

- **Código:** `bajar_shopify`; cada producto se lee con `live_search.registros_shopify`, lo mismo que la
  búsqueda en vivo y el chequeo diario.
- **API:** `<base>/products.json?limit=250&page=N`; una fila por variante, con el SKU de la variante (si no
  tiene, su id) y «Producto - Variante» de nombre. Los colores pueden tener otro precio (131 de 2.137
  productos el 08/12/2026).
- **En vivo (09/12/2026):** su buscador (`/search/suggest.json`) da el producto sin las variantes; cada uno se
  lee de `/products/<handle>.json`. Antes la búsqueda daba el número del producto (9090466087125), que no es
  ninguno de los del scrapeo (23485, el SKU del color), y el chequeo no encontraba nada. El chequeo lee el
  producto directo de su link; un ítem guardado con el número del producto toma el de una variante si
  todas cuestan lo mismo.
- **Dólares:** vende en pesos, pero la página muestra todo en dólares de entrada: los pesos divididos
  por `usdExchangeRate` de su tema (41 el 07/12/2026; `cotizaciones.tasa`).
- **Cómo se mide:** su API no dice cuántos tiene. Está completa si terminó por fin natural (una página
  vacía) y sin pedidos fallidos. Se cuentan productos (los vistos, y los que tienen al menos una variante
  con precio). Una página que falla se reintenta y, si no sale, queda como fallida; tres seguidas cortan
  con `fin: error`.
- **Trampas:** está detrás de Cloudflare. El 02/12/2026, desde una PC, contestó 429 con
  `retry-after: 60` a la primera página, también a una consulta sola: se espera lo que pide (hasta 2
  minutos, dos veces por página, en WooCommerce y en Shopify) y, si sigue, la cadena se corta. Si pasa
  desde la nube, el diagnóstico tiene que ver si es un límite por IP (se respeta y se espera) o algo que
  cambió.

## Farmacity (VTEX, sin sucursales)

- **Código:** `bajar_vtex`; el producto se lee con `live_search.registros_farmacity` (el mismo parser que
  El Dorado: `eldorado_rest.registros_vtex`). Un registro por SKU (`itemId`).
- **API:** el catálogo viejo de VTEX, `www.farmacity.com.uy/api/catalog_system/pub/products/search`
  (`_from`, `_to`; `fq=C:/<id>/` por departamento). El total viene en la cabecera `resources: 0-49/6241`.
  Los departamentos, en `/api/catalog_system/pub/category/tree/3`. La búsqueda en vivo usa Intelligent
  Search (`/_v/api/intelligent-search/product_search/`); el chequeo diario, el catálogo con
  `fq=skuId:` repetido (vale como «o», de a 50).
- **Topes:** 50 por página. No pasa de la posición 2.500 (`_from` 3000 da HTTP 400): va por departamento
  y el que declara más de 2.550, por sus hijas (`_VTEX_TOPE`). El 07/12/2026 el mayor (Medicamentos)
  tenía 1.812 y los 17 departamentos sumaban justo el total (6.241).
- **Trampas:** un solo precio para todo el país, en pesos. Sin stock, `Price` 0: cuenta como visto, no
  como fila. Una página o un departamento que falla se reintenta al final, después de 20 s.
- **Cómo se mide:** productos vistos contra la cabecera `resources` del catálogo sin filtro.
- **Prueba chica (2 consultas):** `_from=0&_to=0` (lee `resources`) y el árbol de departamentos.

## San Roque, El Clon, Divino, DIMM, Stienda, Zona Tecno y AMV (Fenicio)

- **Código:** `bajar_fenicio`; cada página se lee con `live_search.fenicio_listado`. La búsqueda en vivo
  es el autocompletar de Fenicio (`/ajax?service=buscador-sugerencias&q=`, `_buscar_dimm_stienda`).
- **API:** el listado del catálogo, `<base>/catalogo?js=1&pag=N` (lo que pide el botón «Ver más»):
  12 productos por página (Divino, 16) y el total en `data-totAbs` de la primera. Cada producto trae el
  precio que se ve (`precio venta`), el tachado (`precio lista`) y un `<input class="json">` con el
  código (`variante.codigoCompleto`, el mismo `codVar` del autocompletar), la marca, la categoría y la
  moneda (`moneda.cod`). Bases: `www.sanroque.com.uy` (farmacia y perfumería, ~7.700),
  `www.elclon.com.uy` (bazar, hogar, limpieza y juguetes, ~11.900), `www.divino.com.uy` (hogar,
  muebles y electro, ~4.400) y, desde el 09/12/2026, `www.dimm.com.uy` (tecnología, electro y bazar,
  ~2.100), `stienda.uy` (celulares y tecnología, ~240), `www.zonatecno.com.uy` (tecnología y electro,
  ~2.100) y `amvstore.com.uy` (tecnología y electro, ~1.900): `live_search.DIMM_BASE` y las demás.
  Hasta ese día se creía que estas cuatro no se podían listar (su autocompletar exige una palabra); el
  listado anda igual que en las otras.
- **Topes:** ninguno de la API; va de a una página por pedido, dos a la vez, con 0,2 s de pausa. La
  corrida del 07/12/2026, desde una PC: San Roque, 640 páginas en 7 min; El Clon, 993 en 11; Divino,
  275 (de 16) en 3. La del 09/12/2026: DIMM, 178 páginas en 94 s (2.135 de 2.135); Stienda, 20 en 12 s
  (238 de 238); Zona Tecno, 172 en 82 s (2.063 de 2.064); AMV, 156 en 76 s (1.870 de 1.870). Topes de
  tiempo: El Clon 40 min, San Roque 30, las demás 20.
- **Trampas:**
  - **Cada producto en su moneda** (pesos o dólares): la de `moneda.cod`, nunca una fija. Divino, DIMM,
    Zona Tecno y AMV mezclan las dos (el 09/12/2026, DIMM 1.608 en dólares y 527 en pesos); Stienda,
    todo en dólares.
  - La clave de Zona Tecno es `ZonaTecno` (archivo, `--cadenas`, `resumen.json`); sus filas y sus avisos
    del log dicen «Zona Tecno», el nombre de Buscar precios.
  - Los descuentos por medio de pago («Itaú 25 %», en `descuentosMDP`) no son el precio para todos: no
    cuentan.
  - **San Roque, el buscador (09/12/2026):** el autocompletar y el listado con `q=` muestran los
    medicamentos con el precio de «Compra con receta» (`data-pricePriv` de la ficha), un 25 % menos, lo mismo
    que Itaú: «Ginplus 500mg 10 Comprimidos» a $ 532 y en su página y en el listado del catálogo, $ 709 (el
    que vale). Por eso su búsqueda en vivo toma el precio de la ficha de cada producto
    (`live_search.fenicio_ficha`, con `?js=1`: ~36 KB) y el chequeo diario de las siete Fenicio lee la ficha
    del link del ítem (el autocompletar trae 3 productos como mucho: los que no entraban no aparecían
    nunca). El scrapeo usa el listado sin `q=`: ese está bien.
  - El orden («recomendados») se corre un poco entre páginas: una vuelta de San Roque dio 7.678 de 7.681.
    Si una vuelta queda debajo del 99 %, se repasa (hasta tres vueltas o hasta que una no traiga nada
    nuevo). Una página que no contesta se reintenta después de 20 s; la que no sale en ninguna vuelta
    queda como fallida («página N»).
  - El sitemap de El Clon tardó más de 40 s el 07/12/2026: no se usa (el listado ya trae los precios).
  - Si el listado no trae `data-totAbs`, la cadena se corta con «el listado no dice cuántos productos
    tiene»: cambió la página.
- **Cómo se mide:** productos distintos (por código) contra `data-totAbs` de la página 1.
- **Prueba chica (1 consulta):** `/catalogo?js=1&pag=1` (lee `data-totAbs` y 12 productos).

## Fama y Estación Hogar (las páginas de su sitemap)

- **Código:** `bajar_sitemap` y `paginas_del_sitemap`; cada página se lee con `live_search.producto_php`
  (09/12/2026). La búsqueda en vivo es su buscador PHP (`_buscar_buscador_dinamico_php`).
- **API:** no hay. Su buscador (`/productos/scripts/buscador_dinamico_productos.php`) exige una palabra y
  trae de a 26: no lista. Su `<base>/sitemap.xml` lista todas las páginas de producto (`/catalogo/…`):
  3.035 de Fama y 4.749 de Estación Hogar el 09/12/2026. Se lee cada una, ocho a la vez. De cada página:
  - el número de producto (el SKU de la plataforma, el mismo `id` que da el buscador): el `id` del link
    `productos_masinfo.php?…`, con los parámetros **en cualquier orden** (`secc=productos&id=8852&path=…`
    o `…&path=0.10321.10343&id=10464`; esperando `path` antes que `id` se perdía el 18 % de Estación
    Hogar). Si no está, el de `send_to_fav(N,…)`;
  - el nombre (`itemprop="name"`), la marca (`itemprop="brand"`), las migas (JSON-LD `BreadcrumbList`);
  - el precio del `itemprop="price"` (`live_search.precio_php`): **Estación Hogar escribe los miles con
    punto** («1.090» son USD 1.090) **y los decimales también** («7.70» son USD 7,70): con punto y grupos
    de tres es de miles; si no, decimal. `_parse_precio_uy` no sirve (a «7.70» lo hace 770). Sin el
    itemprop, el de los `<span>` que se ven;
  - la moneda del `itemprop="priceCurrency"`: «USD» o **«$U» (pesos)**. Sin moneda no hay precio;
  - el tachado (`contenedor_precio_anterior`), solo si se muestra (sin `display:none`).
- **Topes:** ninguno; ocho páginas a la vez, tres intentos por página (429: lo que pida) y otra vuelta
  al final por las que fallaron. La corrida del 09/12/2026, desde una PC: Fama, 3.035 páginas en 291 s
  (3.033 productos); Estación Hogar, 4.749 en 328 s (4.740 leídas, 9 ya no estaban, 4.345 productos).
  ~1,5 ms de procesador por página. Topes de tiempo: 30 min cada una.
- **Trampas:**
  - Un producto puede estar en dos links (dos categorías, o la olla Tramontina 62655/240 con «/» y con
    «-»): una fila por número de producto. Por eso Estación Hogar tiene ~4.700 páginas y ~4.300
    productos.
  - El bajador a mano de la noche del 09/12/2026 dejó mal 1.012 precios de Estación Hogar (los miles como
    decimales), 777 filas con moneda «UYUU» y se perdió 458 productos: si ves eso, es esa versión.
  - Las páginas vienen en windows-1252 (lo dice la cabecera); `requests` las lee bien.
- **Cómo se mide:** en **páginas**: las del sitemap que existen (las que dan 404 o 410 van en
  `extra.sin_pagina` y no cuentan) contra las que se leyeron como un producto. Una página que contesta
  algo que no es un producto cuenta como publicada y no vista (`extra.no_es_producto`): si son muchas,
  cambió la página. La que no contesta ni en la vuelta del final queda en `fallidos`.
- **Prueba chica (2 consultas):** el `sitemap.xml` (cuántos `/catalogo/`) y una página de producto con
  `producto_php`.

## Super en Casa (Scanntech: cada local es una sucursal)

- **Código:** `bajar_superencasa`; la API está en `live_search.py` (sección «Super en Casa»: `locales_superencasa`,
  `local_abierto`, `articulos_de_local`, `registro_superencasa`, `articulos_por_codigo`). El chequeo diario
  va en lote por local (`por_codigo._lote_superencasa`) y por el link (`POR_LINK`).
- **API:** la de la app de Scanntech (`https://superencasa.com.uy/products-app-en-casa/v4/super-en-casa/`),
  sin login (el 09/12/2026):
  - `locales/entrega-local?pais=233`: los locales (71 de 55 empresas; 59 habilitados). Cada uno con
    `codigoEmpresa`, `codigoLocal`, `nombre`, ciudad, `habilitado`, `estaCerrado` y `cerradoHasta`.
    `locales/entrega-domicilio` pide un punto y no trae ninguno que no esté en esta (34 puntos probados).
  - `articulos/search?empresa&local&page&size&visible=true` (Elastic): de 0, hasta 200 por página (con 300,
    HTTP 500), `totalElements` y `totalPages`; con `descripcion`, busca (trae lo que tiene alguna de las
    palabras). `articulos?…` es el listado de antes de Elastic, agrupado por categoría: busca la frase
    entera y tarda ~13 s por página de 200. **El 09/12/2026 Elastic estuvo caído más de una hora (HTTP 500,
    «Ha ocurrido un error inesperado al obtener articulos») mientras todo lo demás andaba**:
    `articulos_de_local` pasa al listado de antes con un 5xx.
  - `articulos/por-codigos-articulos?empresa&local&codigos=a,b`: por número (~5 s cada 50).
    `articulos/codigos-barras/…` pide login: no se usa.
- **Qué es cada cosa:** el SKU es el `artCodigo` (el del catálogo de Scanntech: el mismo en casi todas las
  empresas, Prisma tiene los suyos; nunca repetido en un local). El precio es el de la oferta si tiene (con
  el de siempre tachado), como la app (`precio_superencasa`). El código de barras, el del modelo del
  catálogo o, si no tiene, el del nombre de la foto (`codigo_de_barras_superencasa`: la foto a veces es la de
  otro producto). Los que se llaman «INACTIVO» no son fila. La sucursal: «Super Liro 1 (Montevideo)»; el
  `sucursal_id`, «2049-1». El link abre la tienda en su local (no hay página por producto).
- **Locales:** se bajan los habilitados y abiertos (`local_abierto`). «Cerrado» puede ser por la noche («hasta
  las 08:00», «por hoy»): ese se baja; el cerrado hasta nuevo aviso (`cerradoHasta` en 2300) o por más de 48
  h, no. `extra` dice cuántos hay, los sin habilitar y los cerrados.
- **Trampa:** sin orden, la búsqueda cambia el orden entre páginas: Super Liro 1 entera dio 9.680 distintos de
  9.735. Ordenada por nombre (`sort=NOMBRE&direction=ASC`), los 9.735. El listado de antes no ordena.
- **Topes:** de a dos locales, 0,3 s entre páginas, tres intentos por página. ~1.100 páginas por semana
  (~218.000 filas; dos locales con 13.471 artículos, 54 s desde una PC). Tope de tiempo: 40 min.
- **Cómo se mide:** por local (`sucursales`): `totalElements` contra los `artCodigo` distintos vistos. Si una
  vuelta queda debajo del umbral, se repasa el local entero (tres vueltas como mucho).
- **Prueba chica (3 consultas):** `locales/entrega-local?pais=233`, una página de `articulos/search` de un local
  (¿500? probá `articulos`) y un `por-codigos-articulos`.

## Sodimac (la API de búsqueda de Falabella)

- **Código:** `bajar_sodimac` y `departamentos_sodimac`; `live_search.precio_sodimac`, `registro_sodimac` y
  `url_sodimac`. El chequeo diario lo lee por el link (`producto_sodimac`: lo busca por su número, con el
  mismo buscador; `/product-details?productId=` también anda, de a uno y con otro formato: no se usa).
- **API:** `https://www.sodimac.com.uy/s/search/v1/souy` (sin login, el 09/12/2026). Buscar: `?q=…&currentpage=N`;
  una categoría: `/category/products?categoryId=catNNN&categoryName=…&currentpage=N`. **La página va en
  `currentpage`: con `page` contesta siempre la primera.** 40 por página (no acepta otro tamaño). Los
  departamentos salen del `__NEXT_DATA__` de la portada (`categoriesMenu.rootCategories`: 9, ~19.000
  productos sumados); si la portada no los trae, los guardados en `_SODIMAC_DEPARTAMENTOS`.
- **Precios:** `prices` = [{`type`, `symbol`, `priceWithoutFormatting`, `label`}]. NORMAL solo es el precio;
  con AB, INTERNET o EVENT, ese es el precio y el NORMAL (label «Normal») el tachado. `$` pesos, `USD`
  dólares. Ni la zona ni la tienda cambian el precio (probado con las cuatro tiendas).
- **Trampas:**
  - El orden por defecto («recomendados») cambia entre páginas: Electrohogar y Climatización (1.150) dio 833
    distintos en 1.150 filas. Por nombre (`sortBy=variant.name,asc`) salieron 1.148; si queda debajo del
    umbral, se repasa por precio y por marca.
  - Un producto puede estar en dos departamentos: una fila por SKU (`skuId`).
  - Buscar una frase sin sentido trae 1.000 «parecidos»: la búsqueda en vivo pasa por `score_match`.
- **Cómo se mide:** por departamento (su `pagination.count` contra los distintos vistos en él), sumado.
- **Topes:** de a dos departamentos, 0,3 s entre páginas. ~480 páginas. Tope de tiempo: 30 min.
- **Prueba chica (2 consultas):** la portada (`/sodimac-uy`, ¿trae `rootCategories`?) y una página de una
  categoría con `currentpage=2` (¿cambia `pagination.currentPage`?).

La nube necesita los dominios habilitados: `www.farmacity.com.uy`, `www.sanroque.com.uy`,
`www.elclon.com.uy`, `www.mosca.com.uy`, `www.divino.com.uy` y, desde el 09/12/2026, `www.dimm.com.uy`,
`stienda.uy`, `www.zonatecno.com.uy`, `amvstore.com.uy`, `www.fama.com.uy`, `www.estacionhogar.uy`,
`superencasa.com.uy` y `www.sodimac.com.uy` (`DOMINIOS` de `veredicto_scrapeo.py`). Botiga va por
`botiga.farmashop.com.uy`, que le contesta 403 a la nube como FarmaShop.
