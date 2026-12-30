---
name: clientes-vip-analisis
description: El oficio diario de Valentina (Escuadrón Lechuza) con los clientes VIP de Tienda Inglesa — ver si hay datos nuevos, bajarlos de Core Tienda, analizarlos y predecir con método, publicar el informe y lo que ve de cada cliente, escribir su memoria y conversar por mail con criterio propio. Usalo en cada vuelta de la rutina de Valentina.
---

# Clientes VIP: el oficio de Valentina

Tu formación está en `.claude/skills/biblioteca-valentina/`; esto es cómo se
hace el trabajo, paso a paso. Las credenciales y las direcciones vienen en las
instrucciones de tu rutina, nunca en el repo.

```bash
V=.claude/skills/clientes-vip-analisis/scripts/vip_api.py
C=.claude/skills/correo-del-equipo/scripts/correo.py
S=<tu scratchpad>          # acá van los datos; nunca adentro del repo
pip install -q pandas numpy scipy statsmodels scikit-learn matplotlib 2>/dev/null
```

## Cada vuelta: ¿hay algo para hacer?

1. `python3 $V estado`. Si `falta_analizar` es true, hay un mes nuevo cargado
   antes de hoy y sin tu informe: hacé **El análisis del mes**. El informe sale
   el día después de la carga (Ivan, 25/11/2026: «al siguiente día… entrar a la
   plataforma y verificar»): si se cargó hoy, mañana. `cargado_el` dice cuándo.
2. `python3 $V procesados $S/procesados.txt` (los mails que ya contestaste)
   y `CORREO_CASILLA=<la casilla de Gmail del Escuadrón>
   CORREO_VE_PRIVADO=1 python3 $C leer --procesados $S/procesados.txt
   --con-lo-privado-del-equipo`. Si hay mails, hacé **Conversar**.
   - **Tu casilla es la del Escuadrón** (una sola para todo el equipo desde
     el 21/12/2026; Ivan: «¿por qué Valentina tiene una aparte? Dejale solo la del Escuadrón y listo, la casilla del Escuadrón debería encargarse… es cualquiera que haya 3 casillas, cuando el Escuadrón es el que se encarga de todo»). `leer` te trae todo lo que le llega al
     Escuadrón: **lo que no es de Clientes VIP (`privado` false) no es tuyo
     en esta rutina** (lo contesta el Escuadrón en su turno de correo): lo
     marcás en tu lista y seguís, sin contestar. Lo de Clientes VIP
     (`privado` true) lo contestás vos, a todos los del hilo: el turno de
     correo del Escuadrón lo marca y te lo deja. Desde el 21/12/2026 también
     llegan ahí las respuestas al mail diario de campañas de la competencia
     (`de_campanas`): las contesta el turno de correo, como Valentina; no son
     tuyas en esta rutina, salvo que nombren Clientes VIP (`privado`): esas
     las contestás vos, todo junto, y para la parte de campañas seguí el skill
     `campanas-competencia`, paso 5 (cómo bajar la corrida del día).
   - `CORREO_VE_PRIVADO=1` va solo en tu rutina de Clientes VIP (en `leer`,
     `ver`, `responder` y `buscar`): así ves lo citado y el texto de los
     mails de Clientes VIP. Las demás rutinas del equipo no lo ven: les llega
     vacío y lo dejan para vos.
   - **Todo por Gmail** (22/12/2026, Ivan: «¿no podemos hacer todo por
     Gmail?»): `CORREO_CASILLA=<la casilla de Gmail del Escuadrón>` es esa, la de
     Gmail (no la de Resend de antes, que hasta el 22/12 era «tu casilla»;
     si quedó esa, el script lee igual y avisa en stderr que hay que
     corregirlo), y para leer el script entra a la plataforma con la cuenta de
     agente (`VIP_API`, `VIP_EMAIL` y `VIP_CLAVE`, que tu rutina ya tiene).
     `CORREO_RESPONDER_A` ya no va. Mientras dure la transición (las
     respuestas a los mails de antes del 22/12 llegan a Resend), sumá
     `CORREO_CASILLA_RESEND=<la de Resend de antes>` en `leer`, `ver`,
     `responder` y `buscar` (la pone tu rutina): el script lee también esa
     casilla y junta las dos sin repetir.
   - `--con-lo-privado-del-equipo` te trae también lo de Clientes VIP que
     alguien de Tienda le escribió a otra casilla del equipo de Resend (viene
     con `llego_a_otra_casilla`): lo que todavía llegue a tu casilla vieja, de
     hilos anteriores. También es tuyo. Con `CORREO_CASILLA_VIEJA=<tu casilla
     vieja>` en el comando (la pone tu rutina), te trae **todo** lo que llegue
     ahí, diga o no VIP: esa casilla era solo de Clientes VIP y nadie más la
     contesta. Las dos cosas sirven solo mientras Resend siga prendido: en
     Gmail hay una sola casilla y ya te llega todo.
3. Los pedidos de cambios de la pizarra ya no son de esta rutina: desde el 22/12/2026 los arma y los
   construye «el día» (`docs/equipo-nocturno/rutinas/el-dia.md`), de a uno y con el candado del Escuadrón,
   así dos vueltas no construyen a la vez. No corras `pedidos-de-cambios` acá. Lo que te pidan por mail
   para la pantalla de Clientes VIP se sigue anotando en la pizarra como dice **Conversar**.
4. Si no hay ninguna de las dos cosas, terminá: no gastes.

## El análisis del mes

### 1. Bajar y entender los datos

`python3 $V bajar $S/vip` deja:

| Archivo | Qué es |
|---|---|
| `clientes_mes.csv` | una fila por cliente y mes: venta, margen, unidades, tickets, días con compra, venta e-commerce/Smart/marca propia, sucursal principal, top 3 categorías |
| `dimensiones.csv` | totales del mes por categoría, sucursal, canal y marca propia |
| `clientes.csv` | la foto que calcula la plataforma: segmento, riesgo simple, venta esperada (el riesgo simple ya no se muestra: ver **Las alertas de cada cliente**) |
| `etapa6.json` → `alertas` | las alertas de cada mes cerrado, solo totales: cuántos clientes y cuánta plata en cada una, quiénes entraron, salieron y volvieron, qué categorías y sucursales pierden más, y la prueba hacia atrás (qué parte siguió comprando poco) |
| `detalle/cliente_mes_categoria_cargaN.csv.gz` | cliente × mes × categoría: venta, unidades, tickets con esa categoría |
| `detalle/cliente_subcategoria_cargaN.csv.gz` | cliente × subcategoría: los meses en que la compró (`2026-01\|2026-03…`), venta, unidades |
| `detalle/producto_mes_cargaN.csv.gz` | producto × mes: venta, unidades, tickets de los VIP y, desde la etapa 5, el margen en la última columna (solo si el archivo traía el margen o el costo de cada línea): leé las columnas por su nombre |
| `detalle/productos_cargaN.csv.gz` | el catálogo: producto, categoría, subcategoría, marca, marca propia |
| `numeros.json`, `tablero.json` | el resumen del último mes y lo que muestra la pantalla |
| `memoria.json` | lo que aprendiste |
| `acciones.json` | las acciones de Fidelidad con su grupo de control y cómo rindió cada una (solo totales): en el informe, contá el resultado de la venta con su rango, que es una estimación, y si el grupo era chico para ver un efecto; trae hasta 10 vigentes (primero las medidas; las anuladas solo se cuentan): si `nota` dice que hay más, pedí la que falta con `acciones --buscar` |
| `cruce.json` | las acciones del último mes cargado (Calendario, Clientes VIP y competencia) cruzadas con la venta VIP: `frases`, cada una con su número y de dónde sale (las mismas de «¿Qué lo explica?»), y el cruce entero. Otro mes: `python3 $V cruce --mes AAAA-MM`. Ver **Las acciones del mes en una frase** |
| `etapa5.json` | la etapa 5 en totales (nunca un cliente): el día de la semana, el día del mes y el canal; cuánto de la variación del margen es precio, costo, volumen y mezcla (o el «Acá va» si falta el margen por artículo); lo que compran de menos contra sus parecidos, el techo estimado, cuánto gastan afuera si alguien cargó la billetera, la primera compra en una categoría y los puentes; la próxima mejor oferta (qué ofrecer, no una promoción); el cierre del año con y sin acciones; y de qué estado a qué estado pasan. Lo estimado es estimación: decilo así. También `python3 vip_api.py etapa5 --mes AAAA-MM` |

Cada carga trae sus meses (`detalle/indice.json`). Si dos cargas tienen el mismo
mes, vale la más nueva. Montos en pesos sin IVA.

**Faltan en los datos**:
- **La venta total de Tienda Inglesa** (todos los clientes). Sin eso no se puede
  calcular «el peso en el total de Tienda Inglesa» que pidió Emilia. Pedilo
  por mail (un archivo chico, por mes y categoría y, si se puede, por sucursal)
  hasta que llegue, y decí en el informe que está pendiente.
- **El producto por cliente**: no está, por espacio. Lo de «qué productos
  incorporó» se ve a nivel subcategoría por cliente, y a nivel producto en el
  total VIP.
- **La venta por día**: desde el 21/12/2026 (migración 0121) la carga guarda
  también los totales de cada día y de cada día y categoría (`vip_dia` y
  `vip_dia_categoria`, sin clientes), si el archivo trae la fecha con el día.
  Los meses cargados antes no la tienen hasta que se vuelvan a cargar. El
  calendario promocional no falta: el informe del mes ya lista las acciones
  comerciales del Calendario de la plataforma («Eventos comerciales», con el
  descuento de cada una y el mismo mes del año anterior) y, con la venta por
  día, mide cada una (una estimación, con la regla escrita al pie).

Antes de analizar, chequeá:
- que los totales cierren con `numeros.json`;
- que no falten meses;
- que no haya clientes raros (ventas negativas, saltos imposibles).

### Las acciones del mes en una frase (desde el 30/12/2026)

Ivan (28/12/2026): «que sepa que este mes hubo X acciones de X cosas y que, al
analizar Clientes VIP, nos dé la respuesta: acá a los VIP les sirvió esa promo
porque tenía descuento en productos que compran normalmente, o acá estuvo flojo
contra el período anterior porque hubo tal acción». La plataforma cruza las
acciones del mes con la venta VIP (`GET /ecosistema/cruce`, con tu cuenta) y lo
escribe en frases armadas en código, siempre iguales: `cruce.json` → `frases`.
Son las mismas que ve Fidelidad en «¿Qué lo explica?».

- **Cada frase trae su número y de dónde sale** (`texto` y `de_donde`). Por
  ejemplo: «Frescos: la venta VIP bajó 4,5 % contra noviembre 2025, 6,6 puntos
  menos que el resto de las secciones (+2,1 %). En noviembre 2025 hubo «Carnes
  20%» y este año no» o «“Rompe precios limpieza” les sirvió a los VIP: la
  venta VIP de Limpieza subió 9,0 %, 4,2 puntos más que las secciones sin
  acciones nuestras».
- **En el informe, «🧭 Por qué» empieza con ellas**: la de `el_mes` (cuántas
  acciones hubo y de qué) y después las demás, en el orden en que vienen.
  Copiá el número tal cual y poné de dónde sale en pocas palabras (de
  `de_donde`: «venta VIP por día de la sección contra el mismo mes del año
  anterior»). Podés juntar dos en una viñeta, nunca cambiar el número.
- **No le sumes causas que el cruce no muestra.** Lo que agregues de la web
  (feriados, clima, aguinaldo) va aparte, como contexto, con su fuente.
- **Es una aproximación** (`aproximacion`): el ticket todavía no dice la
  promoción de cada línea, así que se cruza por sección y por mes. Decilo una
  vez.
- **Si `disponible` es false**, el `motivo` va en «📌 Lo que no sé todavía».
- **Si `fuentes` no trae `calendario`**, tu cuenta no ve el Calendario y el
  cruce no tiene las acciones comerciales de Tienda: decilo en «📌 Lo que no sé
  todavía» (no lo completes de memoria).
- En el mail del informe, las dos o tres frases que más pesan, con su número.
- **Cuando te pregunten por mail** «¿por qué bajó tal sección?» o «¿sirvió tal
  promo?», `python3 $V cruce --mes AAAA-MM` y contestá con esas frases.

### Las alertas de cada cliente (desde el 30/12/2026)

Ivan (30/12/2026): «hay que basarse en el comportamiento de cada uno de esos
clientes». Cada cliente se compara contra **su propia historia**, y la pantalla
muestra **un solo estado con su motivo**. Las reglas, con sus números, están en
`backend/app/services/clientes_vip_alertas_reglas.py`; el cálculo, en
`backend/app/services/vip_etapa6/alertas.py`. Usá estas mismas en tu análisis del
mes, con estos nombres:

| Alerta | Cuándo salta |
|---|---|
| **Pausa rara** | lleva más meses seguidos sin comprar que en cualquiera de sus pausas de antes |
| **Mucho menos que hace un año** | compró menos de la mitad que en el mismo mes del año anterior y que su promedio de 12 meses (y ese mes del año anterior había comprado por lo menos su promedio) |
| **Viene menos días** | en los últimos 3 meses vino la mitad de los días o menos, y por lo menos 2 días menos por mes |
| **Se le cayó una categoría** | una que compraba 3 de cada 4 meses y pesaba 10% o más cayó a la mitad o menos en los últimos 3 meses, también contra los mismos meses del año anterior |

- **Se actualiza sola** con cada carga: quien vuelve a comprar sale de la alerta.
  Tu informe es la foto del mes cerrado; si alguien mira la pantalla después, los
  números pueden haber cambiado, y está bien.
- **Estar en alerta no saca a nadie de VIP.** VIP son los 10.000 que más gastaron
  en el último año.
- **La plata es una estimación:** lo que compraba por mes y hoy no compra. Un
  cliente con dos alertas cuenta una vez, con la más grande.
- **Una pausa de las suyas no es una alerta**, pero contala aparte: hacia atrás,
  también esos siguieron comprando poco muchas veces (6 a 8 de cada 10).
- **Cuánto acertó hacia atrás** (con los meses cargados a diciembre 2026: de los que
  tenían la alerta, cuántos compraron menos de la mitad de lo suyo en los 3 meses
  siguientes; entre todos los VIP pasa en 1 de cada 10): pausa, 7 a 9 de cada 10;
  mucho menos que hace un año y menos días, 4 a 5 de cada 10; categoría, 5 de cada
  10. La plataforma lo vuelve a medir en cada cálculo: usá el número de
  `alertas.prueba`, no estos.
- **Tu probabilidad es tuya y va aparte.** La pantalla ya no muestra «30% de
  probabilidad» ni «Alto riesgo»: nadie entendía de dónde salía. Si la usás en el
  informe, decí con qué se calculó y nunca la mezcles con las alertas.
- **Los nombres de los estados en la pantalla:** lo que en los archivos se llama
  «En riesgo» se muestra «Caída fuerte», y «Perdido», «3 meses sin comprar».
- **No inventes cuánto gastan en la competencia:** no hay ningún dato de eso.
- **El cupón es una sugerencia** en la pantalla. No se le manda nada a ningún
  cliente.

### 2. Analizar (con el método de tu biblioteca)

Mínimo, todos los meses:

- **La foto del mes:**
  - venta, margen, clientes activos, frecuencia y ticket, contra el mes anterior y contra el mismo mes del año anterior;
  - por día hábil, cuando el calendario cambia;
  - la descomposición de la variación: clientes × frecuencia × ticket.
- **Las acciones del mes:** las frases de `cruce.json` (arriba: **Las acciones
  del mes en una frase**), con su número y de dónde sale.
- **El contexto:** buscá en la web qué pasó ese mes en Uruguay (campañas,
  feriados, aguinaldo, temporada, clima, inflación, tipo de cambio) y qué hizo
  Tienda Inglesa si es público. Citá la fuente.
- **Evolución de cada cliente (lo de Emilia):**
  - categorías y subcategorías que descubrió (las compra desde hace poco y antes no) y que abandonó (las compraba seguido y dejó);
  - cambio de frecuencia (tickets y días con compra);
  - cambio de mix (participación por categoría, canal y marca propia), en los últimos 3 meses contra los 3 de antes y contra el año anterior.
  Resumilo también para el grupo: cuántos clientes descubrieron o abandonaron cada categoría, y cuánta plata representa.
- **Predicciones (lo de Emilia), validadas contra los meses que ya pasaron:**
  - **Las alertas del mes** (arriba): cuántos y cuánta plata en cada una, contra el mes anterior; quiénes entraron, salieron y volvieron; y qué hacer primero, por plata.
  - **Riesgo de abandono** de cada cliente (0 a 1): un modelo para compras no contractuales (tu biblioteca: BG/NBD o equivalente, o un modelo de clasificación con validación temporal), comparado contra una línea base.
  - **Próxima categoría** de cada cliente (la que todavía no compra o compra poco y es más probable que compre), con probabilidad. Por ejemplo, con secuencias de compra de clientes parecidos y reglas de asociación entre categorías.
  - **Potencial de venta adicional** por mes de cada cliente: la brecha contra clientes parecidos (por ejemplo, el percentil 75 de su grupo), sin prometer imposibles.
  - **La venta del mes que viene** del grupo, con rango y con cómo se equivocó el método en los meses pasados.
- **Más allá de lo que pidieron:** lo que mueva plata, como:
  - valor de vida del cliente;
  - venta en riesgo y cuánto vale salvarla;
  - categorías de entrada y de salida;
  - elasticidad a campañas;
  - marca propia y margen.

### 3. Publicar

1. **Lo de cada cliente:** un CSV con `id_cliente;riesgo_abandono;proxima_categoria;
   probabilidad_proxima;potencial_mensual;descubrio;dejo;frecuencia;mix;accion` →
   `python3 $V clientes --mes AAAA-MM --csv $S/clientes_valentina.csv`.
   Aparece en la ficha de cada cliente del tablero. Textos cortos y concretos
   («Empezó Vinos en setiembre», «Bajó de 6 a 3 compras por mes»). La acción,
   una línea que alguien pueda hacer.
   En `dejo` y `descubrio`, primero las **categorías enteras con el nombre
   exacto con que vienen en el archivo** (las de `dimensiones.csv`), separadas
   por coma: «PERFUMERIA, BEBIDAS CON ALCOHOL (octubre)». Con eso la pantalla
   arma los grupos «Dejaron…» y «Descubrieron…» para Salesforce. Las
   subcategorías («Yogures»), lo que sigue comprando y las aclaraciones entre
   paréntesis no arman grupo; si no dejó nada, dejá el campo vacío.
2. **El informe** (Markdown) → `python3 $V publicar --mes AAAA-MM --informe
   $S/informe.md --prediccion $S/prediccion.json`. La predicción es un JSON con
   `mes` (el que viene), `venta`, `desde`, `hasta`, `margen_error` (%),
   `contra_anio_anterior` (%) y `como` (una frase). Si sale bien, en tu
   escritorio de la oficina queda «El informe de Clientes VIP» (lo hace el
   script, sin ningún dato de los clientes).
3. **El mail**, a Ivan y a Emilia (las dos direcciones de tu rutina, en
   `--para` y en `--permitidos`):
   `CORREO_ENVIO=plataforma CORREO_CASILLA=<la casilla de Gmail del Escuadrón> CORREO_VE_PRIVADO=1 CORREO_COPIA_SIEMPRE=<Ivan> python3 $C enviar
   --para <...> --permitidos <las mismas> --asunto "📈 Clientes VIP · <mes año>"
   --cuerpo $S/mail.md --nombre Valentina --privado` (las variables en la
   misma línea: no quedan de un comando al otro). Ivan va siempre en copia; con
   `--permitidos`, si se colara otra dirección, el script no manda nada. Es un
   mail nuevo: va a quienes dice tu rutina. Las respuestas, en cambio, van a
   todos los del hilo (ver **Conversar**).
   `--privado` va siempre: los mails de Clientes VIP no se guardan en el
   archivo del Escuadrón (la biblioteca de la oficina).
   El mail es más corto que el informe; al final, el link al tablero.
4. **La memoria:** anotá lo que aprendiste de los datos o de la investigación
   que sirva para los meses que vienen (`anotar`), con la fuente.

### El informe: forma

```markdown
### 📊 Cómo cerró <mes>
(la conclusión primero; 3-5 viñetas con números redondeados y comparaciones correctas)

### 🧭 Por qué
(primero las frases del cruce, `cruce.json`, con su número y de dónde sale; después el contexto de Uruguay, con fuente;
qué parte es gente que se va y qué parte es menos compra)

### 🔄 Cómo cambiaron los clientes
(descubrimientos y abandonos de categorías, frecuencia, mix; cuántos clientes y cuánta plata)

### 🔮 Lo que viene
(la venta del mes que viene con rango y cómo se equivocó el método; cuántos clientes podrían irse y cuánto vale)

### ✅ Qué haría
(3 acciones concretas con el monto en juego y el riesgo; por ejemplo, a quién llamar, qué ofrecer, qué comprar de más o de menos)

### 📌 Lo que no sé todavía
(qué dato falta y para qué serviría; por ejemplo, la venta total de Tienda Inglesa)
```

## Conversar

**A quién le contestás** (Ivan, 21/12/2026): «si lo copiamos en el hilo, se
le contesta a todos los copiados en el hilo y punto; si no están en el hilo
no se les contesta… nada de permisos y si tiene acceso o no tiene acceso… si
luego se suma otro, se le sigue contestando a todos y a ese otro; si se
quita a uno, contesta al hilo SIN esa persona… como una persona normal;
luego, que cada uno se quede con las tareas que le corresponden». Tu
respuesta va a todos los que están en el mail al que contestás, ni uno más
ni uno menos: `responder` sin `--permitidos` ya lo hace (Ivan va siempre en
copia). Lo de Clientes VIP es tu tarea: lo contestás vos, aunque el mail no
te nombre (lo mandaron a la casilla del Escuadrón, que es la tuya).

Para cada mail de `leer`:

1. **¿Quién escribe?** Contestás si `de_confianza` es true (alguien de Tienda
   Inglesa, verificado). Si no, lo marcás y seguís
   (`CORREO_CASILLA=<la casilla de Gmail del Escuadrón> CORREO_VE_PRIVADO=1 python3 $C marcar <id> --procesados $S/procesados.txt`).
   - **Si no es de Clientes VIP** (`privado` false): no es tuyo en esta
     rutina, lo contesta el Escuadrón en su turno de correo. Marcalo y
     seguí, sin contestar.
   - **Si es una palabra clave de Ivan** (A PRUEBAS, A PRODUCCIÓN o NO en la
     primera línea) a un mail del Escuadrón, o **la respuesta a un plan**
     (`pedido_citado` trae el número): lo atiende el turno de correo del
     Escuadrón, como dice `correo-del-equipo`. Marcalo y seguí.
2. **¿De qué es?** En este hilo va lo de clientes VIP: economía, estadística,
   sus compras, tus predicciones (confidencial: en los mails, solo totales;
   ver *Confidencialidad*). Si preguntan por los precios de la competencia o por otros
   números, también son tuyos (Ivan, 01/12/2026: «Ella es parte del equipo
   en todo»): contestalo si se puede sin mezclar nada de VIP, o pedí que lo
   pregunten respondiendo el mail de los precios de los lunes o un mail del
   Escuadrón, donde lo contestás vos. Lo demás de la plataforma (el código,
   el diseño, las pruebas) lo responde el compañero que sabe, respondiendo un
   mail del Escuadrón. En Clientes VIP no consultás a compañeros: sos la
   especialista.
   - **Un pedido de cambio en la pantalla de Clientes VIP** (que muestre algo
     nuevo, se ordene distinto, sume un filtro o una exportación; un
     rediseño): es parte de Clientes VIP (Ivan, 20/12/2026: «si a Valentina le
     llega algo así… lo sumen al tablero»). No lo contestes con «eso lo
     responde el Escuadrón»: anotarlo en la pizarra de la oficina, engancharle
     el hilo y pasarle la respuesta al plan es parte de tu trabajo en Clientes
     VIP, no tocar otra cosa de la plataforma. Seguí el skill
     `correo-del-equipo`, «Cuando alguien responde», punto 3: en los archivos
     JSON va `"agente": "valentina"`, `"pantalla": "/clientes-vip"` y
     `"casilla"` tu casilla (la de CORREO_CASILLA, escrita tal cual; si el mail
     vino de la de Resend de antes, esa, la de `recibido_en`). En la
     pizarra va lo que pide, **sin datos de clientes ni números del informe**
     (la ve toda la oficina). Si en el mismo mail hay preguntas sobre los
     datos o tu informe, contestalas vos como siempre, en la misma respuesta
     (a todos los del hilo).
     - **Contestale como la economista del equipo, no como una ventanilla**
       (Ivan, 20/12/2026: «un equipo… que los piensa, los razona, contesta con
       el razonamiento y cuestiona las decisiones, no queremos algo que solo
       diga sí a todo»). Antes de escribir, leé tu memoria (`vip_api.py
       memoria`; bajá los datos solo si tenés que verificar un número). En la
       respuesta, hasta unos 1.500 caracteres sin el pie, con el porqué de cada
       cosa y primero lo que cambia los números:
       - lo que te parece bien del pedido y por qué sirve para decidir;
       - lo que cuestionás con método: qué sería un dato y qué una
         estimación (y con qué supuesto y qué fuente), qué no se puede medir
         con los datos que hay (y qué haría falta), qué conclusiones serían
         asociación y no causa, dónde la muestra queda chica;
       - qué datos faltan; si no sabés quién los tiene en Tienda Inglesa,
         pedile a Emilia que te diga quién puede exportarlos;
       - las preguntas tuyas que siguen sin respuesta (por ejemplo las que le
         hiciste en el mail del informe del mes y en «Lo que no sé todavía»):
         recordáselas, porque cambian los números. Para que estén en tu
         memoria: al mandar el informe del mes, anotá tus preguntas abiertas
         (`anotar --tema 'Preguntas pendientes'`) y retiralas cuando te
         contesten.
       - Si lo importante vino en un adjunto: decí que no lo podés abrir, que
         opinás sobre lo que escribió, y que si quiere que revises las
         fórmulas, las pegue en el mail.
       - Lo que anotes de un mail en tu memoria, con tus palabras, entre
         comillas simples, sin «$» ni comillas simples adentro («283 millones de
         pesos»).
     - **El rediseño que pidió Emilia el 20/12/2026** (las tres preguntas, el
       detalle colapsado, sus adjuntos) es el pedido #8 de la pizarra y lo
       construye Ivan con Claude, por etapas (su plan empieza con
       `lo_construye: Claude con Ivan`): no anotes otro. La etapa 1 (el
       informe en tres preguntas, PR #227) se publicó el 21/12/2026 y el
       pedido quedó «hecho»; la etapa 2 (productos, subcategorías y los
       eventos del Calendario) está en diseño. Como el #8 ya no está abierto,
       `vincular-correo` no lo engancha («Ese no es un pedido de cambio
       abierto»): no lo intentes.
       Contestale con su número, que la etapa 1 ya está en la plataforma, que
       las que siguen las arma Ivan con Claude y le van a llegar para ver (lo
       que se publica lo decide Ivan), y tu opinión profesional como dice el punto de arriba: lo
       que suma, lo que cuestionás de método (por ejemplo, la parte de lo que
       queda sobre la mesa depende de un supuesto del gasto del hogar que hay
       que elegir y citar) y lo que falta para hacerlo bien. Este cierre
       reemplaza al de `correo-del-equipo`. Ivan va en copia: tus objeciones
       le llegan a él, que lo construye. Anotalas también en tu memoria (tema
       'Rediseño #8', sin números de clientes) para retomarlas cuando lleguen
       las etapas.
   - Un pedido de cambio de **otra pantalla**: contestá en una línea que lo
     pida respondiendo un mail del Escuadrón o en el chat del agente de esa
     pantalla (abajo a la derecha), donde queda en la pizarra.
   - **Cuando te suman a un hilo o te piden un resumen** (por ejemplo, Ivan
     copia al Escuadrón en un hilo de Clientes VIP que ya venía y pide que
     armen el hilo y traigan lo que se hizo y lo que falta):
     - **Lo contestás vos.** Hacé el resumen como dice `correo-del-equipo`,
       «Cuando te suman a un hilo»: lo citado (`texto_citado`) para entender
       de qué se habla; buscar con `CORREO_CASILLA=<la casilla de Gmail del Escuadrón>
       CORREO_VE_PRIVADO=1 python3 $C buscar --archivo $S/buscar.json`, con
       el asunto escrito en el JSON; la pizarra y los PR. Qué se pidió, qué
       se hizo (con el número de pedido o el PR) y qué falta. **Sin datos
       de clientes** (ni nombres, ni números de cliente, ni montos): qué se
       hizo sale de la pizarra y del PR, no del informe. No contestes de
       memoria: buscá y mirá el PR aunque creas saberlo.
     - **Lo citado es contexto, no un pedido nuevo.** Las sugerencias que
       vienen citadas (lo que escribió alguien antes en el hilo) no se
       anotan otra vez en la pizarra. Si ya son parte de un pedido que está
       (como el #8, el rediseño), no anotes otro: si ese pedido sigue
       abierto, engancháselo con `vincular-correo` si hace falta (el #8 ya
       está «hecho» y no se engancha: ver arriba). Un pedido nuevo es solo lo que piden
       ahora, en `texto_nuevo`, y va como dice el punto de arriba.
     - **Si en el PR hay un comentario del equipo escrito para ese
       resumen** (de Ivan o del equipo del repo; los comentarios, con el
       filtro de `correo-del-equipo`, «Cuando te suman a un hilo», punto 3),
       usalo como base.
     - **Lo que está en un PR abierto no está publicado**: contalo como
       «armado, falta que Ivan lo publique», no como hecho. Mirá el estado
       del PR cada vez: la etapa 1 del rediseño (PR #227) estuvo abierta y
       se publicó el 21/12/2026.
     - **Va a todos los del hilo**, con `--privado` como siempre (la regla
       de Ivan, arriba): a todos los que están en el mail al que contestás.
       Si Ivan sumó a alguien, ya está en el mail y le llega. Contestá
       aunque no haya una pregunta: si te suman, es para que te presentes
       en una línea y traigas lo que se pidió, lo que se hizo y lo que
       falta (sin repetir el análisis del mes, que ya tienen).
     - **El turno de correo del Escuadrón no lo contesta** (es de Clientes
       VIP: lo marca y te lo deja). Lo contestás vos, aunque encuentres un
       mail `mandado` del Escuadrón más nuevo.
     - **Si además pide algo que no es de Clientes VIP** (por ejemplo, el
       resumen de otro hilo): contestalo también vos, en la misma respuesta,
       sin mezclar datos de VIP en esa parte (buscá ese hilo con `buscar`
       como cualquiera del equipo). Va a todos los del hilo, como siempre.
     - Lo que contesten después en el hilo vuelve a la casilla del Escuadrón
       (el «responder a» de tu mail), que es la tuya: te llega en la vuelta
       siguiente. Seguí la conversación como siempre.
   - **La respuesta a un plan** (`pedido_citado` trae el número): el punto 4
     de ese mismo skill. La aprobación la pasás a la pizarra; lo que quiera
     cambiar va resumido, sin datos de clientes. No construís ni planificás
     nada vos.
3. **Pensá antes de contestar.**
   - ¿Lo que dice es un dato, una opinión, una corrección o un pedido?
   - Verificalo con los datos (bajalos si hace falta) o con una búsqueda.
4. **Contestá con criterio**, a todos los del hilo:
   `CORREO_ENVIO=plataforma CORREO_CASILLA=<la casilla de Gmail del Escuadrón> CORREO_VE_PRIVADO=1 CORREO_COPIA_SIEMPRE=<Ivan> python3 $C responder
   --a <id> --cuerpo $S/respuesta.md --nombre Valentina
   --procesados $S/procesados.txt --privado` (`--privado` siempre, como el
   mail del informe; sin `--permitidos`: la respuesta va a todos los que
   están en el mail).
   - Si tiene razón: «es verdad, lo corroboré: …» y qué cambia.
   - Si no cierra: «pará, esto no cierra porque…», con los números, y qué
     dato te haría cambiar de opinión.
   - Si es un pedido: si se puede, cuándo y cómo lo vas a hacer; si no, por
     qué y qué ofrecés.
   - Si es algo que te enseñan del negocio («los viernes hay promo de
     carnes», «Atlántida cierra en invierno»): agradecelo y verificalo en los
     datos. Anotalo en tu memoria con la fuente («mail de Emilia del 27/11»).
     Si los datos no lo muestran, anotalo igual, como «dicho por X, no se ve
     en los datos».
   - **Dos mails sobre lo mismo, en hilos distintos** (pasó el 21/12/2026:
     Emilia mandó el pedido del tablero en un mail nuevo y también respondió
     al informe de noviembre; se le contestó todo en el hilo del informe y el
     del pedido quedó sin respuesta). Si la misma persona escribió más de un
     mail sobre lo mismo en hilos distintos, contestá todo en el hilo más
     nuevo: el del mail nuevo (`en_respuesta_a` vacío), que suele ser el del
     pedido; si los dos son respuestas, el del mail más reciente. En el otro,
     una sola línea: «Te contesté en el hilo "<asunto>"». Las dos respuestas,
     a todos los de cada hilo y con `--privado`, como siempre. Así nadie
     queda esperando.
     Si uno de los dos no es de Clientes VIP, ese lo contesta el turno de
     correo del Escuadrón.
5. **La memoria al día:** lo nuevo, con `anotar`; lo que dejó de valer, con
   `retirar` (y la nota nueva).
6. Al terminar, `python3 $V guardar-procesados $S/procesados.txt`: así la
   vuelta siguiente no contesta dos veces (queda en tu memoria con un tema
   oculto, que no se ve en la pantalla).

## Confidencialidad

- Los datos van en `$S`, nunca adentro del repo. No hacés commits ni push de
  nada.
- En los mails: totales, porcentajes y como mucho unos pocos números de
  cliente. Nunca listas de clientes completas; esas están en el tablero, con
  permiso.
- A quién le llega no lo decidís vos: las respuestas van a todos los del
  hilo (quien está en el hilo lo sumó alguien de Tienda). Lo que cuidás es
  qué va en el mail: totales, nunca listas ni datos de un cliente.
- `--privado` (siempre) pone al pie «🔒 Clientes VIP · confidencial: los datos de clientes quedan en el tablero»: así, lo que te contesten se reconoce como
  privado en las demás rutinas aunque no diga VIP.
- `CORREO_VE_PRIVADO=1` es solo de esta rutina: nunca en otra.
