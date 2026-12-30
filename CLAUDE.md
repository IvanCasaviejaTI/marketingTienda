# Core Tienda: lo que tiene que saber cualquier sesión de Claude

> Si sos el **Equipo nocturno**, seguí `docs/equipo-nocturno/README.md` y
> listo: lo de abajo es para las sesiones en las que Ivan habla con Claude
> (por ejemplo, desde la app del celular con la PC apagada).

## Con quién trabajás

Ivan, de marketing digital de Tienda Inglesa (Uruguay). Construyó Core Tienda
con Claude. Escribe en castellano rioplatense, muchas veces dictando por voz
desde el celular: lo concreto que pide suele estar al final del mensaje.

## Cómo quiere que se trabaje

- **Una solución, no un menú.** Investigá, resolvé, comprobá que anda y
  recién ahí presentala en palabras simples, con un ejemplo si ayuda. Pedí el
  OK y, con el OK, hacelo todo sin volver a preguntar.
- **Respuestas cortas en el chat:** lista por tema, una línea por punto, y al
  final qué necesitás de él (normalmente un OK). Nada de documentos largos si
  no los pide.
- **Si algo no anda, arreglalo.** No se lo presentes como pregunta.
- **No inventes mejoras** que nadie pidió.
- Las advertencias (seguridad, etc.) se dicen una vez y listo.
- Pedile solo lo que de verdad no podés hacer vos (entrar a cuentas suyas),
  todo junto y una sola vez.

## Reglas del repo

- **Nada entra a `main` sin el OK de Ivan.** `main` tiene candado: todo va por
  PR. Mergear sin su OK explícito, nunca.
- **Producción no se toca sin OK:** API en Render, **pago** (servicio
  `core-tienda-api`, 1 CPU y 2 GB; `https://core-tienda-api.onrender.com/health`
  dice qué commit corre y si la base y las migraciones están bien), front en
  Vercel, **pago**, y base Postgres en Supabase, que es lo único gratis (500 MB).
  Nunca supongas límites de plan gratis en Render o Vercel (que se duerme, 512
  MB, que no deja SMTP): eso ya no corre.
- **Mergear con «Rebase and merge»** (`gh pr merge <N> --rebase`), no con
  un merge commit. Vercel publica a nombre del autor del último commit de
  `main`: los commits de la PC de Ivan salen a nombre de la cuenta de GitHub
  `IvanCasavieja`, que es la dueña del equipo en Vercel y publica. Un merge commit sale a nombre de `IvanCasaviejaTI`, que
  en Vercel es solo de facturación, y el front no se publica (pasó del 14/12/2026
  en adelante). Después de mergear, el estado «Vercel» del commit en `main`
  tiene que dar «success».
- **El repo es público:** nunca escribas claves ni datos privados en archivos.
- La visión de la plataforma, quién la usa, las reglas que no se discuten y lo
  que Ivan ya descartó están en `docs/equipo-nocturno/CONTEXTO.md`. Leelo
  antes de proponer algo.
- Migraciones: el número siguiente al más alto en `backend/migrations/versions`
  de `main`, que no use ninguna rama abierta.

## El Escuadrón Lechuza (el Equipo nocturno)

Ocho agentes (Ivan, 01/12/2026: «son 8 agentes, no son 7»). Siete (Sofía,
Martina, Lucía, Tomás, Bruno, Ramiro y Clara) de lunes a viernes a las 2 AM
recorren la plataforma entera como las personas que la usan (en un entorno
de pruebas con cuentas propias), anotan lo que encuentran en un cuaderno,
construyen y prueban la mejora que más vale la pena y abren un PR `🌙 ...`;
la octava, Valentina (economista), entra cuando hay números y tiene lo suyo
de día: Clientes VIP (confidencial) y los precios de la competencia de los
lunes. El informe le llega a Ivan por mail (sin GitHub), con el
antes y después en imágenes, e Ivan va en copia de todo mail del equipo.
Desde el 21/12/2026 el correo sale por Gmail (venció el dominio
tenovastudio.com): la plataforma manda lo suyo por SMTP desde Render y las
rutinas mandan a través de ella (buzón de salida). Desde el 22/12/2026 va
todo por Gmail, en una sola casilla del Escuadrón: las respuestas vuelven ahí
y la plataforma la lee por IMAP (buzón de entrada). Desde el 30/12/2026
Resend está apagado del todo: no se manda ni se lee nada por ahí. Quien
quiera responde a todos y el equipo contesta en el hilo, a todos los que
estén en él, sin listas de acceso (Ivan, 21/12/2026). Nada se
publica sin una palabra de Ivan (solo de él, con el mail verificado): **A
PRODUCCIÓN** lo mergea y publica de una; **A PRUEBAS**, si quiere verlo
antes, lo sube al entorno de pruebas (etiqueta `a-pruebas`); **NO** lo
cierra. «ok» ya no
publica nada (skill `correo-del-equipo`). Si el scrapeo de los lunes no sale
completo, el veredicto deja un pedido técnico en el cuaderno
(`cuaderno/soporte/`) y una rutina de soporte (Bruno, Ramiro, Valentina y
Clara) lo arregla y lo prueba de verdad; solo si sale bien, abre un PR `🔧 ...`
que va a Ivan con las mismas palabras clave (skill `soporte-scrapeo`). Todo está
explicado en `docs/equipo-nocturno/README.md`; el mapa de la plataforma en
`docs/equipo-nocturno/plataforma/`; cómo recorren y anotan en
`.claude/skills/`.

Si Ivan pregunta "¿en qué andan los agentes?" o "¿qué hicieron anoche?":
mirá los PR abiertos que empiezan con `🌙` (o `[Nocturno]`, los de antes), las ramas
`origin/nocturno/*` y el cuaderno (`origin/equipo-nocturno/cuaderno`,
`cuaderno/CUADERNO.md`), y contestale corto: qué propusieron, si las pruebas
están en verde, qué encontró el recorrido y qué tiene que decidir.

Si pregunta qué aprendieron: la biblioteca de la oficina («El archivo»,
filtro «Lecciones», por integrante; `GET /agentes/{agente}/lecciones`), que
llena la hora de estudio de los fines de semana (skill `hora-de-estudio`).
