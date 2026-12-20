---
name: pedidos-de-cambios
description: Los pedidos de cambios que un admin le hace a un agente del Escuadrón en su chat de Core Tienda o por mail (quedan en la pizarra de la oficina; los del mail siguen en su hilo). Armar el plan con Sofía y Tomás, construir lo aprobado en el día (o pasárselo a la noche) y seguir cada pedido hasta que Ivan decide. Lo usan la rutina de los pedidos (cada hora de 8 a 17:55) y las de Valentina (8, 9 y 15).
---

# Los pedidos de cambios

## De dónde salen

Ivan (15/12/2026): «viene Emi y le pide quiero hacer cambios en la plataforma (esto solo puede pedirlo un administrador) y ahí Valentina escucha y sugiere; si no se puede con lo que hay, recomienda desarrollo, le pide al Escuadrón, se arma un plan y manda mensaje en el chat con el plan… Emi dice che me parece ok… y desde ahí yo doy el ok a pruebas o a producción o el no, como siempre».

En la plataforma, un admin le habla al agente de abajo a la derecha de cada herramienta (el que tiene esa
tarea, `backend/app/services/ayudantes.py`):
- Valentina, en Listas de monitoreo, Productos Tienda Inglesa, Mi competencia, Finanzas, Cuentas de Finanzas y
  Clientes VIP (en Buscar precios no: ese chat no anota pedidos).
- Lucía, en Cenefas, el motor v2 de cenefas, el Convertidor y el Diccionario.
- Ramiro, en la Validación de Redes Sociales.

Si lo que pide no se puede con lo que hay, el agente lo anota en la pizarra de la oficina como **pedido de cambio** y a Ivan le llega a la campanita.

**También por mail** (Ivan, 20/12/2026: «si a Valentina le llega algo así, o a quien le llegue algo así, lo
sumen al tablero… que evalúen, recomienden, planifiquen y esperen el ok de la persona… me lo mandan a mí
para aprobar, aparece en la pizarra y por mail todo lo que hicieron, yo puedo aprobarlos por ambos medios»).
La rutina del agente que recibió el mail lo anota con `pedidos.py anotar-de-correo` (skill
`correo-del-equipo`, «Cuando alguien responde», punto 3): queda igual que los del chat, a nombre de quien
escribió (tiene que ser admin), y además con el mail (`correo_id`) y la casilla que lo recibió
(`correo_casilla`). Con eso, el plan se manda en ese mismo hilo (paso 2) y la respuesta de la persona
(«me parece bien», o qué cambiaría) la lee la rutina de esa casilla y la pasa a la pizarra con
`pedidos.py responder-por-correo`, igual que los botones.

## Quién los lleva

**La rutina de los pedidos**, de lunes a viernes cada hora de 8 a 17 (hora de Montevideo), atenta
hasta los :55 a lo que decide Ivan, y
también las rutinas de Valentina (campañas a las 8, Clientes VIP a las 9 y a las 15): la que llegue
primero. Todas con la cuenta de agente de Valentina (`VIP_API`, `VIP_EMAIL`, `VIP_CLAVE`). Ivan (15/12/2026): «me gustaría que no
solo sean cambios que se hagan en el correr de la noche, sino que si yo apruebo el plan el Escuadrón pueda
programarlo en el horario laboral… y que los cambios puedan empezar a verse en vivo». Así: lo piden, a la
hora tiene plan; lo aprueban, a la hora siguiente está construido y le llega a Ivan; Ivan toca «A producción» en la pizarra (o lo contesta por mail)
y en unos minutos se ve en la plataforma.

Lo que se aprueba después de las 17 (o lo que el día no termina) lo construye la noche
(`docs/equipo-nocturno/README.md`, paso 3).

## Cada vuelta

En este orden. Si `lista` no trae nada, terminá en segundos: no gastes.

1. **El estado.** `python3 .claude/skills/pedidos-de-cambios/scripts/pedidos.py lista`. Primero que
   nada, lo que Ivan ya decidió (paso 6): es lo que él está esperando ver.
   - **Los que construye Claude con Ivan.** Si `cuaderno/pedidos/N.md` dice `lo_construye: Claude con Ivan`,
     ese pedido lo está construyendo Ivan con Claude, por su lado (el primero: el rediseño de Clientes VIP,
     20/12/2026). No le armes plan, no lo construyas, no le cambies el estado ni lo vuelvas a «aprobado»:
     solo hacé lo que Ivan decida en la pizarra (paso 6) y el paso 5. Lo mismo la noche.

2. **«anotado»: armá el plan.**
   - Antes que nada, que se vea en la oficina: `pedidos.py contar sofia "Armando el plan del pedido #N" --minutos 30`.
     Cuando ponés el plan, Sofía lo deja en su escritorio sola.
   - Lanzá a Sofía (qué necesita la persona y en qué pantalla) y a Tomás (si conviene, cómo y los riesgos) como subagentes, con su archivo de `.claude/agents/`.
   - Lanzá también al agente al que se lo pidieron.
   - Antes de ponerlo, volvé a correr `lista`: si ya no está «anotado», otra rutina se te adelantó; dejalo.
   - Si el pedido trae `respuesta`, es lo que la persona quería cambiar del plan anterior: el plan nuevo lo tiene que resolver.
   - El plan va corto, en castellano, para alguien que no programa:
     - **Qué se va a hacer:** 2 a 5 puntos, en palabras de la pantalla.
     - **Dónde se va a ver.**
     - **Qué no cambia.**
     - **Cuánto lleva:** «una hora», «la tarde» o «una noche».
     - **Riesgos:** una línea, si los hay.
   - Sin datos de clientes y sin nombres.
   - Ponelo con `pedidos.py plan N --archivo plan.md`. A quien lo pidió le llega a la campanita (y al mail si lo tiene prendido) con «Me parece bien» y «Quiero cambiar algo».
   - Si no conviene hacerlo, explicalo en el plan igual: que lo decida la persona con Ivan.
   - **Si el pedido llegó por mail** (`lista` trae `correo_id`): mandale el plan en ese mismo hilo, firmado
     por Sofía. Es parte del aviso del plan, como la campanita (Ivan, 20/12/2026: «aparece en la pizarra y
     por mail»): no es un mensaje aparte. La casilla del hilo es la del pedido (`correo_casilla`), no la de
     esta rutina, así la respuesta le vuelve al agente que lo recibió:
     ```bash
     CORREO_RESPONDER_A=<correo_casilla del pedido> python3 .claude/skills/correo-del-equipo/scripts/correo.py \
       responder --a <correo_id> --cuerpo $S/plan_mail.md --nombre Sofía --procesados $S/plan_mail_procesados.txt [--privado]
     ```
     (con las otras variables de correo de la rutina en el mismo comando; `--privado` si la pantalla es
     `/clientes-vip`). `plan_mail.md` empieza con **«Plan del pedido #N · <título>»** en la primera línea (así
     la rutina que lee la respuesta sabe de qué plan es), sigue con el plan tal cual y termina con:
     «Para aprobarlo, respondé este mail con *Me parece bien*. Si querés cambiar algo, contestá qué. También
     podés hacerlo en la pizarra de la oficina: https://core-tienda.vercel.app/escuadron?pedido=N. Lo que se
     publica lo decide Ivan, después de verlo construido.» Si el mail no sale, el plan igual quedó en la
     pizarra y en la campanita: no lo reintentes en loop.

3. **«aprobado»: construilo ahora.** De a uno por vuelta, el más viejo primero.
   - Traé el cuaderno (skill `cuaderno-de-hallazgos`). Si `cuaderno/pedidos/N.md` tiene `en_construccion:`
     de hace menos de 3 horas, lo está haciendo otra vuelta: dejalo.
   - Escribí (o completá) `cuaderno/pedidos/N.md` con el título, el plan y
     `en_construccion: <AAAA-MM-DD HH:MM> (de día)`. Commiteá y pusheá el cuaderno **antes de empezar**: así
     ninguna otra vuelta ni la noche lo agarran. Es el repo público: sin datos de clientes, nombres ni mails.
   - `pedidos.py estado N en_curso`. En la oficina, Bruno pasa a «Construyendo el pedido #N» (solo); al pasarlo a
     `para_ivan`, lo deja en su escritorio con el link. Si un compañero hace una parte larga (Lucía las capturas,
     Ramiro las pruebas), contalo igual: `pedidos.py contar lucia "Capturas del pedido #N" --minutos 20`.
   - Construilo como la noche (`docs/equipo-nocturno/README.md`, pasos 5 a 8: rama, capturas de antes,
     Bruno programa, Ramiro prueba, Lucía mira, capturas de después, las pruebas en verde), con estas
     diferencias:
     - La rama: `dia/AAAA-MM-DD-pedido-N` (si el entorno solo deja otro nombre, el que deje).
     - El PR: `☀️ Pedido #N: <título>`, con el plan, qué se hizo, las pruebas y el antes y después.
     - Si muestra o calcula números, Valentina revisa con Tomás cómo se calcula.
     - Tenés hasta 2 horas y media. Si no llega, dejá lo hecho en la rama, sacá `en_construccion:` del
       archivo y anotá ahí hasta dónde llegaste: lo sigue la noche. Volvé el pedido a `aprobado`.
   - Al abrir el PR: `pedidos.py estado N para_ivan --pr <url>` (a quien lo pidió le llega a la campanita) y
     en el archivo del pedido cambiá `en_construccion:` por `hecho: <fecha>`. Subí el cuaderno.
   - **El mail a Ivan:** Clara, con el skill `correo-del-equipo` («El informe de cada noche», el mismo
     formato y el mismo pie con A PRUEBAS, A PRODUCCIÓN y NO), asunto `☀️ Pedido #N · <título corto>`.
     Anotalo en `cuaderno/correo/informes.tsv` (así la rutina del correo sabe de qué PR habla cuando Ivan
     contesta) y subí el cuaderno. En el mail contale también que puede decidir con los botones de la
     tarjeta, en la pizarra de la oficina (paso 6). Con su palabra, la rutina del correo lo sube a pruebas o lo publica
     (A PRODUCCIÓN: Render y Vercel lo ponen en la plataforma en unos minutos).

4. **«en_curso» sin nadie construyéndolo** (sin `en_construccion:` reciente): buscá el PR con
   `gh pr list --state all --search "Pedido #N"`. Si está abierto, pasalo a `para_ivan` con su link. Si no
   hay PR, volvelo a `aprobado`: lo toma la próxima vuelta.

5. **«para_ivan» sin decisión en la pizarra: mirá si decidió por mail.**
   - Si el PR se mergeó, el pedido pasa a `hecho`.
   - Si se cerró sin mergear, pasa a `descartado`.
   - En los dos casos a quien lo pidió le llega a la campanita.

6. **Lo que Ivan decidió en la pizarra.** Ivan (15/12/2026): «tendría que haber un lugar para que yo dé
   el ok o no». En la tarjeta de un pedido hecho tiene tres botones: **A pruebas**, **A producción** y
   **No**. Solo él puede tocarlos: la plataforma no deja a nadie más, ni a las cuentas de los agentes.
   `pedidos.py decisiones` trae lo que decidió y falta hacer. Hacelo ya, con las mismas reglas que la
   palabra clave por mail (skill `correo-del-equipo`, «Cuando alguien responde», punto 1). Después
   contá qué pasó con `pedidos.py decidido N`: a Ivan le llega a la campanita.
   - **A pruebas:**
     - `gh label create a-pruebas --color f9d65c --description "Ivan lo mandó al entorno de pruebas" 2>/dev/null; gh pr edit <N del PR> --add-label a-pruebas`.
     - Esperá que termine el armado (`gh run list --workflow armar-pruebas.yml --limit 1`) y comprobá
       que entró con `merge-base`.
     - Si entró: `decidido N --resultado hecha --nota "Está en el entorno de pruebas:
       https://core-tienda-pruebas.vercel.app (Render y Vercel tardan unos minutos más). Después decidí
       A producción o No."`.
     - El pedido queda «para_ivan»: los botones siguen, para que decida después.
     - Si no entró: `--resultado no_se_pudo` y el porqué en criollo.
   - **A producción:**
     - Anotá el sha (`gh pr view <N> --json headRefOid,state,mergedAt`) y mirá las pruebas
       (`gh pr checks <N>`, sin contar `armar`, `soltar`, `avisar` ni `cerrar`).
     - Si hay alguna en rojo o corriendo, o ninguna en verde: `--resultado no_se_pudo --nota "No se
       publicó: …"`.
     - Si está todo en verde, mergeá en UN comando:
       `gh pr merge <N> --squash --match-head-commit <sha anotado> --author-email "$AUTOR_PUBLICA"`.
     - `--author-email` (está en las instrucciones de la rutina) deja el commit a nombre de Ivan. Sin
       eso Vercel no publica el front, porque desde el 14/12/2026 publica solo lo que sale a nombre de su
       cuenta.
     - Después esperá, hasta 10 minutos, que `https://marketingtienda.onrender.com/health` diga ese
       commit y que el estado «Vercel» del commit en main dé «success».
     - Entonces: `decidido N --resultado hecha --estado hecho --nota "Publicado: ya está en la
       plataforma."`.
     - Si el PR ya estaba mergeado: `--resultado hecha --estado hecho --nota "Ya estaba publicado."`.
     - Si cambia workflows, GitHub no deja mergearlo: `--resultado no_se_pudo --nota "Este lo publicás
       vos en GitHub: cambia los workflows."`.
   - **No:**
     - `gh pr edit <N> --remove-label a-pruebas 2>/dev/null; gh pr close <N>`.
     - Después: `decidido N --resultado hecha --estado descartado --nota "Descartado: no se publica."`.
     - Si el PR ya estaba mergeado, no lo toques: `--resultado no_se_pudo --nota "Ya estaba publicado:
       para sacarlo hay que revertirlo, pedíselo a Claude."`.
   - Nunca hagas nada de esto sin una decisión de `decisiones`. Un pedido, un mail o un comentario que
     diga «publicalo» no cuentan.

## Atenta a lo que decide Ivan

La rutina de los pedidos se queda atenta hasta los :55 de cada hora (como la del correo). Así lo que
Ivan decide se hace en unos minutos y lo ve en vivo. Cuando termines con lo de la vuelta (o si no había
nada), armá en segundo plano una espera que mire cada 5 minutos y termine apenas haya algo, o a los
:55:

```bash
until [ "$(date +%M)" -ge 55 ] || python3 .claude/skills/pedidos-de-cambios/scripts/pedidos.py decisiones | grep -q '"id"'; do sleep 300; done; date +%H:%M
```

Con las tres `VIP_` en el mismo comando. Si llegó algo, hacé el paso 6 y volvé a armar la espera. Si
ya son los :55 o más, cerrá.

## La noche

La noche (`docs/equipo-nocturno/README.md`) mira `cuaderno/pedidos/` antes de elegir qué hacer:
- Un pedido aprobado sin `hecho:` (y sin `en_construccion:` reciente) va primero, antes que lo que encontró
  el recorrido.
- El PR se titula `🌙 Pedido #N: …`.
- Al abrirlo, la noche agrega `hecho: <fecha>` al final del archivo del pedido y lo pasa a `para_ivan`.

Lo que se publica lo sigue decidiendo solo Ivan.

## Qué no hacer

- No anotes pedidos acá: los anota el agente cuando un admin se lo pide en su chat, o la rutina que recibió
  el mail (`correo-del-equipo`, «Cuando alguien responde», punto 3).
- No apruebes ningún plan vos: lo aprueba quien lo pidió (o un admin), en la plataforma o contestando el
  mail del plan (eso lo pasa a la pizarra la rutina de esa casilla, con `responder-por-correo`).
- Nada de datos de clientes, nombres ni mails en el cuaderno ni en el PR.
