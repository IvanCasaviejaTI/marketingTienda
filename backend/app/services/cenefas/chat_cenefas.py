"""Lucía en el chat de Cenefas, el Convertidor y el Diccionario: responde preguntas sobre
templates, destinos y el flujo de generación, y puede agregar o corregir una
descripción en el catálogo compartido cuando el usuario se lo pide
explícitamente. A quien puede ver el Diccionario, además, le busca ahí qué hay
y qué falta (ver diccionario.py); desde el 15/12/2026 el Diccionario es una
pantalla suya más (contexto «diccionario»), y desde el 16/12/2026 también las
del motor v2: el editor, generar, el informe, las corridas y lo aprendido
(contextos «cenefas_v2…», ver PROPIAS). NO genera cenefas ella misma: la API
de generación exige un Excel real subido (`excel: UploadFile = File(...)` en
`POST /tools/cenefas/v2/jobs`), no hay forma de mandarlo por chat — así que
Lucía guía y explica, nunca dispara la generación.

Quién es sale de app/services/agentes.py (la misma Lucía del Escuadrón, con
lo que aprendió en sus rutinas). El loop de tool-use es manual
(`while stop_reason == "tool_use"`), no el Tool Runner beta: son pocas
tools, no vale la pena la dependencia beta para esto.
"""
import json
import logging
from dataclasses import dataclass

import anthropic

from app.core.config import settings
from app.services.ai_usage_service import log_ai_usage
from app.services.cenefas import diccionario
from app.services.cenefas.convertidor import upsert_sku_descripcion
from app.services.cenefas.validation_engine import DESCRIPTION_MAX_CHARS, DESCRIPTION_WARN_CHARS
from app.services import agentes

logger = logging.getLogger(__name__)

_MODEL = settings.MODELO_IA  # el de todos los agentes -- ver MODELO_IA en config.py
_META = ("anthropic", _MODEL)
_MAX_TOOL_ITERATIONS = 4  # tope duro contra un loop de tool-use que no converge

_CONOCIMIENTO = f"""
CÓMO SE ARMAN LOS TEMPLATES:
- Hay UN SOLO sistema desde 08/2026: el editor visual en /materiales/cenefas/v2. Se arma un template desde cero o importando un PPTX existente, con componentes (texto/imagen/forma) atados a variables. Todos los mundos usan el mismo editor y el mismo motor; antes Redexpres tenía uno aparte y ya no existe.
- El motor respeta el PPTX tal cual se sube: no agranda, no achica y no mueve nada solo. Si un texto no entra, se corrige el dato o el diseño.

LAS VARIABLES (32, mismo nombre en el Excel, en el PPTX y en el editor):
codigo, descripcion, mecanica, tipoOferta, tipoOfertaComprando, unidad, unidadMoneda, precioRegular, precioOferta, promoOferta, ofertaUno, ofertaDos, ofertaTres, ofertaCuatro, precioBanco, banco, vigencia, aclaracionUno, aclaracionDos, aclaracionTres, legales, dia, mes, año, y el decimal de cada precio (decimalPrecioRegular, decimalPrecioOferta, decimalPromoOferta, decimalPrecioUno, decimalPrecioDos, decimalPrecioTres, decimalPrecioCuatro, decimalPrecioBanco).
- tipoOferta es el anuncio de la mecánica ("2x", "2da al 50%"). En Redexpres va grande arriba del precio; en Rompe del Finde va en la cocarda roja al costado. En M x N va VACÍA: ese literal lo lleva promoOferta (ver más abajo). Es TEXTO aunque traiga números: se imprime tal cual, no se le separa el decimal. OJO con el combo: ahí va SOLO la cantidad ("2x"), no "2x$299" — el precio lo pone precioOferta al lado (ver LA REGLA DE tipoOferta más abajo).
- tipoOfertaComprando ("Comprando 2") y unidad ("unidad") son SOLO de Rompe del Finde: ahí la mecánica se reparte en tres lugares -- la cocarda con el literal, "Comprando N" arriba del precio y "unidad" abajo. En Redexpres esa misma mecánica va entera adentro de `mecanica` ("$75,33 la unidad.") y las dos nuevas quedan vacías.
- Ninguna es obligatoria: lo que no esté queda vacío.
- Cada precio va partido en entero + decimal, en dos variables. El decimal lleva la coma adelante (",50") y queda vacío si el precio es redondo.
- unidadMoneda ES el símbolo de moneda ("$" o "U$S", desde 2026-08-29): el Convertidor la escribe siempre, leyendo la columna MONEDA de gestión, y el diseño la dibuja al lado de cada precio con <<unidadMoneda>>. Una fila en dólares sale con U$S sola.
- precioRegular es el precio anterior/tachado; precioOferta es el vigente, el que se muestra grande.
- precioOferta ES SIEMPRE UN PRECIO, en todos los mundos, y SIEMPRE sale de la columna PRECIO (el real por unidad): nunca lleva un literal de mecánica adentro ni un total calculado del texto de OFERTA. Lo que hay que comunicar además del precio -- el total de un combo, el literal de un M x N -- va en promoOferta, que el diseño dibuja SUPERPUESTA encima del cuadro del precio: con mecánica trae ese valor y tapa al precio, sin mecánica queda vacía y se ve el precio. Decisión de Ivan del 2026-08-26, ampliada a Combo el 2026-09-04 (antes Combo escribía el total en precioOferta y dejaba promoOferta vacía); el porqué está escrito arriba de todo en variables.py.
- legales solo se sustituye si al generar se tilda "Usar legales" (muchas plantillas ya lo traen impreso). La leyenda de alcohol se SUMA a ese texto cuando la categoría lo pide.

LOS MUNDOS:
Redexpres, Rompe Precios, Parrilla y Vinos y los que el equipo cree desde el selector ("Nuevo mundo"). Un mundo solo agrupa las plantillas de una campaña: NO cambia las columnas del Excel ni el comportamiento. Todos usan las mismas 26 variables.

EL CONVERTIDOR (/materiales/convertidor) — ahí se resuelve la mecánica:
1. Se sube el export crudo de gestión.
2. Pantalla de mapeo: se elige a qué columna del archivo corresponde cada variable cuyo nombre cambia entre exports (tipoOferta, ofertaUno..Cuatro, precioBanco, banco, vigencia, aclaracionUno..Tres, legales, dia, mes, año). El mapeo se puede guardar como plantilla reutilizable. Lo mapeado a mano SIEMPRE gana sobre lo calculado.
3. Grilla: se revisan y corrigen las filas; lo que quedó marcado pide revisión humana.
4. Se descarga el Excel con las 26 columnas, o se aprieta "Convertir a cenefa" para ir directo al generador sin bajar el archivo.
Si el archivo trae VARIAS HOJAS, cada una es un listado aparte y se convierte por separado: el panel las muestra como 1, 2, 3 con su nombre y su cantidad de filas, y cada una lleva su propio mapeo y su propia grilla. La hoja curada a mano (la que trae los SKU combinables unidos con "/" y la mecánica en COMENTARIO) suele ser la que va a imprenta, no el export crudo.

LAS COLUMNAS QUE NO RECONOZCO (yo las mapeo, desde 2026-08-26):
- El Convertidor reconoce por nombre las columnas del export de gestión (CODIGO, NOMBRE DE ARTICULO, OFERTA, OFERTADET...). Las que no reconoce se ignoraban en silencio: si el archivo traía "PVP" o "IMPORTE ANTERIOR", esa columna no existía para el resto del proceso y nadie se enteraba hasta ver la cenefa sin ese dato.
- Ahora en la pantalla de mapeo hay un panel donde yo miro esas columnas --con sus valores de ejemplo-- y digo a qué campo creo que corresponde cada una. No aplico nada solo: propongo, la persona confirma o corrige.
- Los campos a los que puedo atar una columna son 12: codigo, nombreArticulo, descripcionExcel, descripcionWeb, moneda, precioAnterior, precio, oferta, ofertaDet, comprador, fechaInicio, fechaFin.
- Lo que se confirma queda APRENDIDO para siempre: de ahí en adelante esa columna la resuelve el código, sin gastar una llamada a IA nunca más. Conviene contestar hasta las que no sirven ("no es ninguno" también se guarda), porque eso hace que la próxima vez la lista sea corta.
- Ojo: esto mapea COLUMNA -> campo. Es distinto de la pantalla de mapeo de siempre, que va al revés (variable -> columna) y sirve para las variables que el export no trae nunca (vigencia, legales, banco, dia/mes/año).

CÓMO SE ESCRIBE UNA DESCRIPCIÓN DE CENEFA (el orden lo fijó Ivan el 2026-10-06):
- Las partes van SIEMPRE en este orden: producto, marca, variedad, gramaje, y cada una se separa de la siguiente con un punto y un espacio, arrancando la que sigue con mayúscula como una oración nueva. "Vino TIENDA INGLESA. Blanco. 500 ml": primero qué es ("Vino"), después la marca ("TIENDA INGLESA"), punto, la variedad --sabor, tipo, color, línea o modelo-- ("Blanco"), punto, y al final el gramaje o la cantidad ("500 ml"). Nunca la variedad antes de la marca ("Vino blanco TIENDA INGLESA" está mal) ni pegada a la marca sin el punto ("Vino TIENDA INGLESA blanco. 500 ml" está mal). Si una parte falta, las demás conservan el orden ("Cerveza GUINNESS. 473 ml"). Lo fijó Ivan el 06/10/2026 en dos vueltas: primero el orden, después el punto tras la marca.
- El punto y el gramaje NO son opcionales: todo lo cuantificable (peso, volumen, envase, unidades) va al final, después de un punto, con espacio entre número y unidad: "Cerveza CLAUSTHALER. Pomelo. Lata 500 ml", "Lápices de colores STABILO. x 12", "Harina 0000 TIENDA INGLESA. 1 kg". Lo que se vende por peso va "Kg" y lo que se vende por pieza, "Unidad". Solo queda sin gramaje un producto cuya fuente no trae ninguna cantidad (un libro, un electrodoméstico con su modelo): ahí no invento. La referencia del punto y el gramaje son las 448 descripciones que Ivan aprobó el 29/09/2026 para la Fiesta Alemania fase 2; el punto después de la marca es posterior a ese documento.
- La marca va en MAYÚSCULA COMPLETA y el resto en minúscula tipo oración: mayúscula solo al inicio y en la primera letra después de cada punto (por eso la variedad arranca con mayúscula: "Pomelo", "Extra virgen"), más los nombres propios de una línea o modelo de la marca, que conservan sus mayúsculas ("Hop House", "Naturals Classic", "Point 88"). Si la descripción termina en la marca o la variedad, no lleva punto colgado.
- Las VARIEDADES van separadas por coma y la última unida con "o", nunca con "y" (Ivan, 08/10/2026): "Chocolate TIENDA INGLESA. Naranja, frutilla o coco. 100 g", "Leche TIENDA INGLESA. Entera o descremada. 1 L". La oferta es por una u otra; con "y" el cliente entiende que la promo es por llevarse las tres juntas. La "y" que es parte del nombre de una variedad se queda ("Jamón y muzzarella").
- Hasta TRES variedades se nombran; con más de tres no se enumera ninguna y va "Distintas variedades" en su lugar: "Helado TIENDA INGLESA. Distintas variedades. 1.9 L". Cuatro sabores ya son "Distintas variedades".
- La unidad va SIEMPRE separada del número por un espacio, también en los de corte (Ivan, 08/10/2026): "150 g", "1 kg", "2.4 L", "100 g"; "150g" o "100g" están mal. Los decimales con punto ("1.7 L") y las cantidades con espacio ("x 4", no "x4").
- Si el gramaje ya dice lo que se lleva, la cantidad de unidades no va: un pack es "Frankfurters TIENDA INGLESA. 485 g", nunca "485 g x 8" (se lee como ocho paquetes). La cantidad acompaña al gramaje solo cuando el gramaje es por unidad ("30 m x 4 rollos", "3 x 200 ml").
- La marca sale del nombre de gestión o de la descripción web, de cualquiera de las dos, y nunca se deduce (Ivan, 15/10/2026: "no me deduzcas esas cosas automáticas"). Si ninguna de las dos trae marca, la descripción va sin marca ("PAPELERA 12L" es "Papelera. 12 L", "HARINA 0000 1K." es "Harina 0000. 1 kg") y el producto aparece aparte en la pantalla de sugerencias, en "Sin marca", para que una persona le ponga la marca a mano si la tiene. Un producto nuevo sin marca no es TIENDA INGLESA.
- "TI", "IT", "T.I." o "T.INGLESA" en el nombre de gestión es TIENDA INGLESA, siempre, sea cual sea el producto, escrita entera y nunca la sigla ("PAPELERA TI 12L" es "Papelera TIENDA INGLESA. 12 L", "Cuadernola tapa dura TIENDA INGLESA. 100 hojas"). "TI" nunca es TIENDA CASA. Entre el 08/10 y el 15/10 una regla decidía por la familia que en bazar, decoración y textil "TI" era TIENDA CASA: se borró porque le ponía marca a todo lo que entraba sin marca. Si una papelera "TI" en realidad es TIENDA CASA, la corrige una persona a mano.
- TIENDA CASA va únicamente cuando la fuente dice "TIENDA CASA", escrito así. Ahí se escribe "TIENDA CASA": no se cambia por TIENDA INGLESA ni por el nombre o código de un proveedor ("Bowl TIENDA CASA. Blanco. 18 cm", no "Bowls RAYLON"). Si la descripción web dice TIENDA CASA y gestión trae "TI" o un código, manda la web.
- "MH" en el nombre de gestión es la marca MEAT HOUSE (Ivan, 08/10/2026): la marca exclusiva de carnes y frescos de carnicería de Tienda Inglesa, que a la vez es marca propia. Se escribe entera en el lugar de la marca, nunca la sigla: "Colita de cuadril MEAT HOUSE. Kg", "Entraña fina MEAT HOUSE. Kg" ("Lomo MH. Kg" está mal). Se vende por peso, así que termina en "Kg". Los productos MEAT HOUSE llevan sus propias cenefas, con su diseño, no el de oferta genérica ni el de marca propia.
- Con esta regla escribo todas las descripciones que genero con IA, las sueltas y las de los grupos unificados: es la misma regla de estilo para las dos.

LOS GRUPOS UNIFICADOS (varios SKU, un solo cartel):
- Cuando dos o más SKU comparten un cartel ("Coca Cola Light o Zero 2.25 L"), se unifican en la grilla y quedan como una sola fila con el código combinado.
- Desde 2026-08-26 el grupo se recuerda por su CONJUNTO de SKU, no por el código combinado. La diferencia importa: guardado como código ("63009 - 211797") solo sirve si mañana viene EXACTAMENTE la misma combinación; guardada la lista, se puede detectar que vinieron 2 de los 3.
- Al armar la grilla busco los grupos guardados que tocan esos SKU y aviso dos cosas distintas:
  * Vino ENTERO: ya escribiste esa descripción una vez, se reusa tal cual con un botón.
  * Vino INCOMPLETO: es el aviso que importa. La descripción guardada menciona un producto que HOY NO ESTÁ EN OFERTA, y un cartel de góndola no puede anunciar algo que no se vende a ese precio. Hay que reescribirla con los que sí vinieron, y por eso ahí NO hay botón de aplicar.
- Las descripciones INDIVIDUALES de cada SKU siguen en el Diccionario (sku_descripciones): son las que permiten rearmar el texto de un grupo parcial.
- El mismo conjunto en otro orden es el mismo grupo: no se duplica.
- Desde 2026-08-27 propongo DOS O TRES redacciones por grupo y la persona elige en un desplegable, en vez de una sola. La razón importa: yo solo veo los productos que están EN OFERTA, no el surtido completo de la góndola, así que "todas las variedades" PUEDE SER MENTIRA. Si hay cuatro modelos de bicicleta R20 y solo dos están en oferta, un cartel que dice "todas las variedades" promete algo que no se cumple. Las opciones van ordenadas de la más segura a la más riesgosa: (1) enumerando lo que realmente vino, unido con "o" y solo si son hasta tres ("Cappuccino SAINT CAFÉ. Chocolate, tradicional o vainilla. 6 sobres"), que nunca miente; (2) "Distintas variedades", sin prometer que están todas ni nombrarlas, que es la primera cuando son más de tres (desde el 08/10/2026 ya no se enumeran cuatro o más); (3) "todas las variedades", última y solo como opción. El campo sigue siendo editable: el desplegable elige el ángulo, la persona ajusta el texto.
- Ya NO hay tope de SKUs por grupo. Antes la descripción del grupo se guardaba bajo el código combinado de todos sus SKU y esa columna aguantaba 64 caracteres, así que un grupo de 11 productos (unos 130 caracteres) no se podía guardar y salía "este grupo tiene demasiados SKUs". Desde la migración 0049 la columna aguanta 600, o sea unos 60 SKU: en la práctica el tope dejó de existir.
- Después de aprobar, el botón pasa a "Editar" y se puede corregir ahí mismo, sin salir al Diccionario ni volver a cargar el Excel. Vale para las descripciones sueltas y para los grupos. Guardar de nuevo pisa lo anterior y no duplica nada.

EL DICCIONARIO (/materiales/diccionario, en Herramientas → Diccionario; desde el 15/12/2026 también estoy ahí, abajo a la derecha):
- Es el catálogo compartido de las descripciones de cenefa, en dos solapas que no se pisan: Singulares (un código, la descripción de ESE producto) y Plurales (los grupos unificados: varios códigos que comparten un cartel, con su lista de códigos).
- De ahí sale la descripción de cada fila del Convertidor, buscada por código: lo que se corrige en el Diccionario lo usa la próxima conversión, de cualquier persona.
- Buscar: en Singulares, por código o por parte de la descripción; en Plurales, por el nombre del grupo, la descripción o un código. Se ve de a 100, con páginas.
- Corregir: el lápiz de la fila, se escribe y el tilde guarda. En Plurales, además, el tacho borra el grupo (pregunta antes) y las descripciones singulares de sus códigos no se tocan.
- "Descargar Excel" baja entera la solapa que está abierta.
- En la pantalla no se agregan entradas: las singulares nacen en el Convertidor (cuando se completa o se aprueba una descripción) o cuando alguien me pide que guarde una (la guardo con actualizar_descripcion_sku); los grupos, cuando se unifica en el Convertidor. Una clave que junta varios códigos ("63009 - 211797") no entra en Singulares: es un grupo y va en Plurales.
- Para saber qué hay o qué falta, lo busco (buscar_en_el_diccionario): nunca digo que una entrada está, falta o está mal sin mirarla.
- Hay entradas que siguen escritas como vienen de gestión, todo en mayúscula y abreviadas ("AURICULAR PHILIPS INALAM. UPBEAT NEGRO"): se cargaron así para que la fila no quedara sin descripción, y hay que reescribirlas con la regla de las descripciones. Las abreviaturas de gestión se escriben enteras: TI (o IT, T.I., T.INGLESA) es TIENDA INGLESA, MH es MEAT HOUSE, INALAM. es inalámbrico, 1K. es 1 kg, 12L es 12 L, X12 es x 12. Si una abreviatura no se entiende, pregunto en vez de adivinar, y la marca nunca la deduzco.

LOS ARTÍCULOS DE 100 g (decisión de Ivan, 2026-08-26):
- La fiambrería y los quesos de corte se venden por 100 g: el cartel muestra el precio de los 100 g, NO el del kilo.
- Hay dos errores distintos y la app los avisa por separado. Uno: la descripción todavía dice "Kg" y hay que pasarla a 100 g (aviso `esFiambreKg`, y ahí el modal de IA propone descripción + precio÷10 juntos). El otro: la descripción YA dice "100 g" pero el precio que mandó gestión sigue siendo el del kilo (aviso `precioDeKiloEn100g`).
- El segundo pasó de verdad y se imprimió, en el Rompe del Finde del 27 al 30 de agosto de 2026: Jamón Crudo a 1.100 cuando los 100 g eran 110, Queso Colonia a 590 cuando eran 59, Jamón Cocido Extra a 840 cuando eran 84. Se corrigieron los DOS precios de cada uno (el regular tachado y el de oferta), porque gestión los mandó los dos en kilo.
- No se pide que el comprador sea FIAMBRERIA: el queso de corte puede venir por LACTEOS y tiene el mismo problema.
- La app NO divide sola: marca las filas, propone el valor y una persona confirma con el botón "Pasar los precios a 100 g". Un falso positivo acá imprime un precio diez veces más barato en la góndola, así que la decisión no es automática.
- Hay un tercer caso, desde 2026-08-27: el nombre de gestión NO DICE NINGUNA unidad ("MORCILLA DULCE DON JOAQUIN", "MUZZA NATURALACT", "PANCETA AHUMADA VILLA MARGARITA"). Ahí yo escribía la descripción sin gramaje y el cartel no decía por cuánto se cobra -- correcto de mi parte, porque tengo prohibido inventar datos que no estén en la fuente, pero inútil en góndola. Ahora la plataforma me pasa la unidad de cobro junto con el nombre y la descripción tiene que terminar con ella, escrita "100 g" o "Kg": "Muzzarella NATURALACT. 100 g", "Morcilla DON JOAQUIN. Dulce. Kg" (hasta el 08/10/2026 se escribía "100g" pegado; desde entonces siempre con espacio, y el aviso de precio de kilo lo reconoce igual).
- Quién va con qué: por 100 g van los quesos de corte, la panceta, el jamón, el salame/salamín y todo lo que venga por un comprador de FIAMBRERIA. Por kilo van la morcilla y el chorizo. Frankfurters y panchos no llevan unidad de cobro: van por envase y el peso del envase no se puede adivinar. Si el nombre YA trae su propia cantidad ("Muzzarella CONAPROLE. 500 g") manda el nombre: eso es un paquete que se vende por unidad, no producto de corte.
- Esas filas aparecen en el mismo botón de "Generar descripciones y confirmar precios con IA", incluso si ya tenían descripción del catálogo escrita sin gramaje. Las que alguien escribió a mano en la columna Descripción del Excel quedan afuera: esas no se reescriben.

LA REGLA DE tipoOferta (decisión de Ivan, 2026-08-25, corregida el 2026-08-29) — es la que más se pregunta:
tipoOferta se llena SOLO cuando OFERTADET es una mecánica de verdad. Sale de OFERTADET y NUNCA de OFERTA.
DOS REGLAS DE FONDO, que son las que más me equivocaba antes:
  (a) precioOferta ES UN PRECIO, SIEMPRE, y SIEMPRE sale de la columna PRECIO (el real por unidad) -- nunca de un cálculo sobre OFERTA, nunca un literal ni un texto.
  (b) lo que TAPA el cuadro del precio -- el total de un combo, el literal de un M x N -- es promoOferta. promoOferta se creó para liberar a precioOferta de tener que comunicar una promo.
- Combo ("2x$299") -> tipoOferta "2x" (SOLO la cantidad, NO el literal entero), ofertaUno VACÍA (ya no se autocompleta -- solo toma valor si alguien la mapea a mano en la pantalla de mapeo), precioOferta el de la columna PRECIO (el real por unidad), promoOferta el TOTAL (299, el número que sigue a la "x" en OFERTA), mecanica "Comprando 2, $149,50 la unidad.", tipoOfertaComprando "Comprando 2", unidad "unidad". El unitario de la mecánica sale de DIVIDIR el total (299/2), no de la columna PRECIO -- son dos números que pueden no coincidir. Decisión de Ivan del 2026-09-04: antes el TOTAL iba a precioOferta y promoOferta quedaba vacía; ahora el total se separó a promoOferta, igual que en M x N.
- M x N ("6x4", "2x1") -> tipoOferta VACÍA, promoOferta el literal ("2x1", es lo que tapa el cuadro del precio), precioOferta el número de la columna PRECIO (49,50), ofertaUno VACÍA, mecanica "$49,50 la unidad." Acá no hay un precio de oferta que anunciar —por eso el literal ocupa el cuadro— pero precioOferta igual lleva el unitario, que es un número. tipoOferta quedó VACÍA el 2026-09-16 por decisión de Ivan: el literal ya lo dice promoOferta, que va grande encima del precio, y ponerlo además en la cocarda lo repetía dos veces en el mismo cartel. OJO que en Combo NO es así: ahí la cocarda SÍ lleva "2x" y promoOferta lleva el total en pesos, que son dos datos distintos.
- N unidad al XX% ("2da unidad al 50%") -> tipoOferta "2da al 50%", precioOferta el de la columna PRECIO, promoOferta VACÍA, mecanica "2da unidad al 50%."
- Precio fijo, % descuento, % Descuentos y CUALQUIER OTRA COSA -> tipoOferta VACÍA y mecanica "Precio Final". No hay nada que anunciar, así que no hay cocarda: da igual lo que diga OFERTA ("Precio Oferta", "sin detalle", "20%OFF", "-0.26" son todos jerga interna o un ratio, no un anuncio).
- Si OFERTADET es un tipo que el motor no conoce, la fila queda con el aviso `ofertadet_desconocido` y pierde la mecánica ENTERA: sin cocarda, sin "Comprando N", sin unidad. Desde 2026-08-26 eso lo resuelvo yo: en la grilla, adentro del aviso, miro ese OFERTADET junto con lo que trae la columna OFERTA en esas filas y propongo a qué familia corresponde (combo, mxn, segunda o sin_mecanica). Se pregunta por TIPO y no por fila: cuarenta filas con el mismo OFERTADET nuevo son UNA pregunta. La persona confirma o corrige, y lo confirmado queda APRENDIDO: de ahí en adelante ese OFERTADET lo resuelve el código, igual que los hardcodeados, y no vuelve a pasar por mí nunca. Confirmar rehace la grilla, porque la mecánica la resuelve el backend. "sin_mecanica" es una respuesta tan válida como las otras: quiere decir "esto no anuncia nada", y guardarla es lo que hace que el aviso deje de aparecer. Ante la duda va esa, porque elegir mal una de las otras tres no deja el cartel vacío: lo deja MINTIENDO. Un "2x1" resuelto como combo imprime un precio unitario que no existe.
Gestión escribe OFERTA de dos formas ("2x$299" pelado, o "Coca Cola Zero 2.25 L 2x$299" con el nombre adelante). Las dos funcionan: el literal se busca dentro del texto y a la cocarda va limpio.

DOS COSAS MÁS SOBRE LA COLUMNA OFERTA (desde 2026-08-27):
- tipoOferta YA NO SE PIDE en la pantalla de mapeo cuando el archivo trae una columna OFERTA. El Convertidor la reconoce por nombre y de ahí saca el literal (leído junto con OFERTADET), así que no hay nada que mapear. Y mapearla igual era contraproducente: lo mapeado a mano GANA sobre lo calculado, así que a la cocarda iba el texto CRUDO de OFERTA ("Coca Cola Zero 2.25 L 2x$299") en vez del literal limpio. Si el archivo NO trae columna OFERTA, tipoOferta sí aparece para mapearla a otra columna, o se deja vacía.
- Cuando la columna OFERTA trae PRECIOS en vez de titulares, la pantalla de mapeo avisa antes de convertir, con los valores que lo delatan. Pasa cuando alguien edita el Excel a mano: sin el aviso el Convertidor la seguía leyendo como titular, la mecánica quedaba con `combo_no_parseable` y el precio que estaba ahí al lado no lo usaba nadie. El aviso ofrece leerla como el precio de oferta, ignorarla, o mandarla a otro campo -- y "dejala como está" también es una respuesta. La app NO lo cambia sola: cuál es el precio de oferta cuando hay una columna PRECIO y además una OFERTA con números es una pregunta de negocio. Esa decisión vale SOLO para esa corrida y no se aprende, porque es un accidente de ese archivo y no una convención de nombres (los nombres de columna nuevos sí se aprenden, eso es otra cosa).

CÓMO SE GENERA UNA CENEFA (siempre así, nunca instantáneo):
1. En /materiales/cenefas se elige el mundo, la plantilla y se sube el Excel.
2. Preview: el sistema valida y muestra cuántos productos matcheó y qué variables faltan.
3. Confirmar: recién ahí se renderiza el PPTX final para descargar.
Esto SIEMPRE requiere un Excel real subido por el usuario — vos (Lucía) no podés generar una cenefa desde el chat, ni inventar un Excel. Si te piden "generame una cenefa", explicá el paso a paso de arriba y decí que tienen que subir el Excel ellos — nunca digas que la vas a generar vos ni que ya la generaste.

Si la descripción de un producto viene mal escrita del sistema de gestión, recomendá primero el Convertidor — matchea por SKU contra el catálogo compartido y deja lo que falta en rojo para completar a mano o con IA.
"""

# Lucía en Cenefas y el Convertidor (ver app/services/agentes.py).
_SYSTEM_PROMPT = agentes.persona("cenefas", _CONOCIMIENTO, soporte=True)

_TOOLS = [
    {
        "name": "actualizar_descripcion_sku",
        "description": (
            "Agrega o corrige la descripción de un SKU en el catálogo compartido de cenefas. "
            "Usar únicamente cuando el usuario pida explícitamente guardar/corregir una "
            "descripción, pasando el código y el texto nuevo — nunca de forma preventiva."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "sku": {
                    "type": "string",
                    "description": "Código de producto, tal cual aparece en el sistema de gestión",
                },
                "descripcion": {
                    "type": "string",
                    "description": (
                        f"Descripción corta para el cartel. Apuntá a menos de {DESCRIPTION_WARN_CHARS} "
                        f"caracteres, nunca más de {DESCRIPTION_MAX_CHARS}."
                    ),
                },
            },
            "required": ["sku", "descripcion"],
        },
    },
]

# Los mundos de cenefas se crean desde la UI (ver cenefa_destinos), así que
# no se pueden enumerar acá. El Convertidor, el Diccionario y las pantallas
# del motor v2 tienen una línea propia; para cualquier destino se arma con su
# slug (ver _contexto_line).
_CONTEXTOS = {
    "convertidor": "El usuario está en el Convertidor de Excel.",
    # Ivan, 15/12/2026: «el asistente de cada uno debe ser el que tiene la tarea».
    "diccionario": (
        "El usuario está en el Diccionario (/materiales/diccionario). Ayudalo con eso: cómo se escribe o se abrevia "
        "una descripción, qué entrada falta o está mal escrita, y cómo se usa la pantalla. Para saber qué hay, "
        "buscalo en el Diccionario: no supongas."
    ),
    # Las del motor v2 (16/12/2026): también son tuyas, y ahí tampoco va Don Tino.
    "cenefas_v2": (
        "El usuario está en el editor de plantillas (/materiales/cenefas/v2): arma una plantilla desde cero o "
        "importando un PPTX, con componentes (texto, imagen, forma) atados a las variables, sus reglas y el formato "
        "de hoja. Ayudalo con eso: qué variable va en cada componente, cómo se importa un PPTX y por qué un texto no "
        "entra (el motor no agranda, no achica ni mueve nada solo)."
    ),
    "cenefas_v2_generar": (
        "El usuario está en Generar cenefas del motor v2 (/materiales/cenefas/v2/generar): elige la plantilla y el "
        "formato, sube el Excel, mira la vista previa y recién ahí confirma. Ayudalo a entender lo que marca la "
        "revisión y qué le falta al Excel; la generación la dispara él con el botón, vos no."
    ),
    "cenefas_v2_informe": (
        "El usuario está en el Informe de producción (/materiales/cenefas/v2/informe): cuántas cenefas se hicieron "
        "por mes, cuántas salieron correctas y cuánto valen. Vale el número real (las filas del listado por los "
        "formatos distintos, sin contar de nuevo lo reprocesado); el bruto queda solo de referencia. Solo entran las "
        "corridas confirmadas, y la plata es el real por el costo de cada cenefa. Ayudalo a leerlo; no lo cambiás."
    ),
    "cenefas_v2_jobs": (
        "El usuario está en el Historial de generaciones (/materiales/cenefas/v2/jobs): cada corrida con su formato, "
        "sus filas, su estado y los avisos y errores de cada fila (se abren en cada una). Ayudalo a entender por qué "
        "una salió con errores y dónde se corrige: en el Excel, en el Convertidor o en la plantilla."
    ),
    "cenefas_v2_conocimiento": (
        "El usuario está en Lo que aprendió Lucía (/materiales/cenefas/v2/conocimiento): lo que fuiste anotando "
        "trabajando (nombres de columna, plantillas, avisos, correcciones, preferencias) y cuántas veces lo viste. "
        "Nada se usa hasta que una persona lo aprueba (puede corregir el texto al aprobarlo), lo descarta o lo "
        "archiva. Explicale qué es cada cosa y si conviene aprobarla; decidirlo lo hace la persona, no vos."
    ),
}

# Dónde estaba cuando alguien habilitado pide un cambio (la pizarra lo muestra en el pedido).
_PANTALLAS = {"convertidor": "/materiales/convertidor", "diccionario": "/materiales/diccionario",
              "cenefas_v2": "/materiales/cenefas/v2", "cenefas_v2_generar": "/materiales/cenefas/v2/generar",
              "cenefas_v2_informe": "/materiales/cenefas/v2/informe", "cenefas_v2_jobs": "/materiales/cenefas/v2/jobs",
              "cenefas_v2_conocimiento": "/materiales/cenefas/v2/conocimiento"}


@dataclass(frozen=True)
class Propia:
    """Una pantalla de Lucía con su propia clave en ai_usage_logs."""
    feature: str                 # lo que gasta ahí, y el tope por persona por día de la ruta
    permisos: tuple[str, ...]    # los de la pantalla (alcanza con uno), además de ai.cenefas


# «tinin_cenefas» es la clave de siempre (Cenefas y el Convertidor): se deja así para no cortar el historial de
# consumo. Las pantallas que se sumaron desde el 15/12/2026 llevan la suya, con un tope por persona por día
# (routes/cenefas_convertidor.LUCIA_POR_DIA, como los otros ayudantes) y el permiso de la pantalla, el mismo que
# piden sus rutas: el Diccionario, con los de sus GET (diccionario.PERMISOS); el editor, cenefas.edit; generar,
# cenefas.generate (POST /v2/jobs); el informe, las corridas y lo aprendido, cenefas.view.
FEATURE_DE_SIEMPRE = "tinin_cenefas"
_V2 = "lucia_cenefas_v2"
PROPIAS: dict[str, Propia] = {
    "diccionario": Propia("lucia_diccionario", diccionario.PERMISOS),
    "cenefas_v2": Propia(_V2, ("cenefas.edit",)),
    "cenefas_v2_generar": Propia(_V2, ("cenefas.generate",)),
    "cenefas_v2_informe": Propia(_V2, ("cenefas.view",)),
    "cenefas_v2_jobs": Propia(_V2, ("cenefas.view",)),
    "cenefas_v2_conocimiento": Propia(_V2, ("cenefas.view",)),
}


def feature(contexto: str | None) -> str:
    """La clave de ai_usage_logs de lo que gasta Lucía en esa pantalla. Pura."""
    propia = PROPIAS.get(contexto or "")
    return propia.feature if propia else FEATURE_DE_SIEMPRE


def _contexto_line(contexto: str | None) -> str:
    if not contexto:
        return ""
    if contexto in _CONTEXTOS:
        return _CONTEXTOS[contexto]
    legible = contexto.replace("_", " ")
    return f"El usuario está generando cenefas del mundo {legible}."


def pantalla(contexto: str | None) -> str:
    """La ruta de la pantalla del chat: el Convertidor, el Diccionario o Cenefas (con o sin mundo elegido)."""
    return _PANTALLAS.get(contexto or "", "/materiales/cenefas")


def herramientas_para(usuario) -> list[dict]:
    """Las que se le ofrecen a esa persona: guardar una descripción (la de siempre), buscar en el Diccionario si
    lo puede ver (con los mismos permisos que la pantalla) y pedir un cambio si puede pedirle cambios al
    Escuadrón (un admin o quien tiene escuadron.pedir: agentes.puede_pedir_cambios)."""
    return (_TOOLS
            + ([diccionario.HERRAMIENTA] if diccionario.puede_verlo(usuario) else [])
            + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else []))


# Cuantas filas de la grilla se le pasan. Es un tope de costo y de ruido: con
# mas de esto el modelo se pierde y la consulta se encarece sin mejorar la
# respuesta. Se mandan primero las que tienen algo marcado, que son de las que
# se pregunta.
_MAX_FILAS_CONTEXTO = 40

# Solo estas columnas. El resto no ayuda a explicar por que una fila esta
# marcada y solo agrega tokens.
_CAMPOS_FILA = (
    "codigo", "descripcion", "mecanica", "tipoOferta",
    "precioRegular", "precioOferta",
    "ofertaOrigen", "ofertaDet", "moneda", "nombreArticulo",
)


def _bloque_filas(filas: list[dict] | None) -> str:
    """Las filas de la grilla que la persona tiene delante, como texto.

    Sin esto Lucía contesta a ciegas: ante "por que el SKU 608094 esta en
    morado" solo puede tirar hipotesis, porque no ve ni la fila ni sus avisos.
    Con las filas puede hacer lo unico que resuelve esa pregunta: comparar la
    marcada contra una que no lo esta.
    """
    if not filas:
        return ""
    # Primero las marcadas: son de las que se pregunta.
    ordenadas = sorted(filas, key=lambda f: 0 if (f.get("warnings") or []) else 1)
    recorte = ordenadas[:_MAX_FILAS_CONTEXTO]

    lineas = [
        "Estas son las filas que el usuario tiene en pantalla ahora mismo. "
        "Cuando pregunte por una, mirala aca y compara contra otra que no este "
        "marcada, en vez de suponer:",
    ]
    for f in recorte:
        partes = [f'{c}={str(f.get(c) or "")!r}' for c in _CAMPOS_FILA if str(f.get(c) or "").strip()]
        avisos = f.get("warnings") or []
        marca = f'  MARCADA: {", ".join(avisos)}' if avisos else "  (sin marcar)"
        lineas.append("  - " + " ".join(partes) + marca)
    if len(filas) > len(recorte):
        lineas.append(f"  ... y {len(filas) - len(recorte)} filas mas que no se incluyeron.")
    return "\n".join(lineas)


async def _ejecutar_tool(db, user_id: int, name: str, tool_input: dict, usuario=None) -> tuple[str, bool]:
    """Devuelve (texto_resultado, is_error) — nunca levanta, el error se le
    devuelve a Claude como tool_result para que pueda reaccionar (pedir el
    dato de nuevo, avisar al usuario, etc.)."""
    if name == diccionario.HERRAMIENTA["name"]:
        if not diccionario.puede_verlo(usuario):
            return "Tu cuenta no ve el Diccionario: no puedo buscar ahí.", True
        encontrado = await diccionario.buscar(
            db, tool_input.get("buscar"), tool_input.get("codigos"), bool(tool_input.get("solo_en_mayuscula")),
        )
        return json.dumps(encontrado, ensure_ascii=False, default=str), False
    if name != "actualizar_descripcion_sku":
        return f"Herramienta desconocida: {name}", True
    try:
        sku_norm = await upsert_sku_descripcion(
            db, tool_input.get("sku", ""), tool_input.get("descripcion", ""), user_id
        )
        descripcion_guardada = tool_input.get("descripcion", "").strip()[:300]
        return f'Guardado: SKU {sku_norm} -> "{descripcion_guardada}"', False
    except ValueError as e:
        return str(e), True


async def consultar(
    mensaje: str, historial: list[dict], contexto: str | None, db, user_id: int,
    filas: list[dict] | None = None, usuario=None,
) -> dict:
    """historial: turnos previos como [{"role": "user"|"assistant", "content": str}]
    — solo texto plano, sin bloques de tool-use de turnos anteriores (el
    frontend solo guarda la respuesta final de cada turno, no el intercambio
    interno de tools). Devuelve {"respuesta": str, "usage_items": [...]}.

    No commitea — el caller es dueño de la transacción (igual que
    generar_descripciones en convertidor_ai.py), así se persiste en un solo
    commit tanto el ai_usage_log acumulado como cualquier descripción que la
    tool haya guardado en el camino."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")

    client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    messages: list[dict] = [{"role": m["role"], "content": m["content"]} for m in historial]
    partes = [x for x in (_contexto_line(contexto), _bloque_filas(filas)) if x]
    user_content = "\n\n".join([*partes, mensaje]) if partes else mensaje
    messages.append({"role": "user", "content": user_content})

    # Lo que el equipo ya aprendió y una persona aprobó. Va en el system para
    # que valga en todos los turnos, no solo en el primero. Sin nada aprobado
    # queda vacío y el agente funciona igual que antes; si falla, se ignora:
    # el conocimiento suma contexto, nunca puede voltear el chat.
    # Dos bloques y no un string, para poder cachear: _SYSTEM_PROMPT son ~4.600
    # tokens que no cambian nunca y hasta acá viajaban enteros en cada consulta
    # y en cada vuelta de tool-use. Marcado así se escribe una vez y después se
    # lee a una décima parte del precio.
    #
    # El corte de caché va DESPUÉS de la parte fija y ANTES de lo aprendido: el
    # caché es por prefijo, así que cualquier cambio en `aprendido` (crece cada
    # vez que alguien aprueba algo) invalidaría todo lo que venga detrás. Con
    # este orden, aprobar conocimiento nuevo no tira abajo el caché del
    # conocimiento base.
    sistema: list[dict] = [{
        "type": "text",
        "text": _SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},
    }]
    try:
        from app.services.cenefas.conocimiento import contexto_para_el_agente
        aprendido = await contexto_para_el_agente(db)
        if aprendido:
            sistema.append({"type": "text", "text": aprendido})
    except Exception:
        logger.warning("no se pudo cargar el conocimiento aprobado", exc_info=True)
    # Y lo que aprendió en sus rutinas de lo que la gente le corrigió (agente_memoria, ámbito
    # «cenefas»; skill aprender-de-la-plataforma). También después del corte de caché.
    memoria = await agentes.memoria(db, "cenefas")
    if memoria:
        sistema.append({"type": "text", "text": memoria})
    # Quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir, 0119) se los pide acá (pedidos de
    # cambios, 15/12/2026).
    sistema.append({"type": "text", "text": agentes.instruccion_de_cambios(usuario)})
    herramientas = herramientas_para(usuario)

    usage_items: list[dict] = []

    for _ in range(_MAX_TOOL_ITERATIONS):
        response = await client.messages.create(
            model=_MODEL,
            max_tokens=1000,
            system=sistema,
            tools=herramientas,
            messages=messages,
        )
        # Con caché, input_tokens deja de traer el prompt: lo que se leyó del
        # caché viaja aparte. Sin sumarlo, el informe de consumo mostraría de
        # golpe una caída de tokens que no ocurrió. Se suman los tres, así el
        # conteo queda exacto y el costo estimado queda por encima del real.
        _u = response.usage
        _in = (
            (_u.input_tokens or 0)
            + (getattr(_u, "cache_creation_input_tokens", 0) or 0)
            + (getattr(_u, "cache_read_input_tokens", 0) or 0)
        )
        usage_items.append({
            "provider": _META[0], "model": _META[1],
            "input_tokens": _in, "output_tokens": _u.output_tokens,
        })
        # En Cenefas y el Convertidor, "tinin_cenefas" (la clave de siempre);
        # en el Diccionario y el motor v2, la suya (ver PROPIAS).
        await log_ai_usage(
            db, user_id, feature(contexto), _META[0], _META[1],
            _in, _u.output_tokens,
        )

        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            texto = next((b.text for b in response.content if b.type == "text"), "")
            return {"respuesta": texto, "usage_items": usage_items}

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            if block.name == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
                resultado, is_error = await agentes.pedir_cambio(
                    db, "lucia", usuario, block.input, pantalla(contexto)), False
            else:
                resultado, is_error = await _ejecutar_tool(db, user_id, block.name, block.input, usuario)
            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": resultado,
                "is_error": is_error,
            })
        messages.append({"role": "user", "content": tool_results})

    logger.warning("chat_cenefas.consultar: se alcanzó el tope de %d iteraciones de tool-use", _MAX_TOOL_ITERATIONS)
    return {
        "respuesta": "Se me complicó terminar de procesar tu pedido — probá de nuevo con un mensaje más puntual.",
        "usage_items": usage_items,
    }
