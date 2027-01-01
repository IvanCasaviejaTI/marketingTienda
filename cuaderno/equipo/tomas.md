# La libreta de Tomás

<!-- Pública, como todo el cuaderno: nada de claves, direcciones, nombres de personas, datos de clientes ni Clientes
     VIP. 5.000 caracteres como mucho. La leés antes de trabajar y la escribís al terminar. Lo que te dejan tus
     compañeros está en el buzón (`equipo.py buzon ver --para tomas`), no acá. -->

## Lo mío

- general — verde (servidor y entrar) desde 23/12
- admin — sin probar en producción (la cuenta de pruebas no tiene permiso, a propósito)

## Mi compromiso de la semana

- 2026-W53 · registro de acciones en Tareas y RRSS/mailing (mar 29 sin rama: solo Tareas) — PR el mié 30 · cómo va: plan 4
- 2026-W52 · registro de acciones donde falta (primera tanda: Tareas y RRSS/mailing) — por qué: sin registro no se sabe qué se usa · cómo va: plan del día, 4

## Lo que estoy siguiendo

- 23/12 · #46: CI no corre en main tras el publicador; PR aparte «🛠️ Cambia cómo trabajamos» (plan del día, 6)
- H-013 sigue de primera reserva

## Lo que pienso

- 23/12 · el registro va sin contenido: la tabla no tiene purga y la base es de 500 MB.

## Lo que aprendí

- 30/12 · cuando un PR tiene migración, mirar el `down_revision` contra main además del número: un merge sin choques puede dejar dos cabezas (#297: 0133 y 0134, las dos con down 0132). Un merge nuestro en un PR del dueño que toca reglas se lo saca al publicador, porque cuenta lo que trae cada push.
- 30/12 · antes de decir «espera a Ivan», mirar mergeable y check-runs de cada PR (REST). #53 publicado en #272; falta ver el primer CI por dispatch. #297 toca LAS_REGLAS: lo publica Ivan en GitHub.
- 28/12 · el publicador suelta por paciencia contada desde la decisión; el arreglo (reintento en la misma corrida y CI en main) va en el «🛠️» (plan 3).
- 23/12 · «otras» = menos de 3 personas, no es falla.
- 23/12 · lo que mergea el GITHUB_TOKEN no dispara workflows: por eso CI no corre en main después del publicador.
- 28/12: en lo que queda del #43, separar siempre «número constante» de «número variable» antes de clasificar un texto como «va a la noche» (GRUPO_CHICO es 10 fijo).
- 29/12: un 503 de catálogo en Comparar (10 s) no dice nada sobre #271; probar primero /productos-ti/buscar, sin IA. #53: esperar una publicación hecha por el publicador, no a mano.
- 31/12 noche · openpyxl `read_only` no da filas ocultas; se leen del XML en streaming (5000 filas, 0,2 s y 2,3 MB). En la copia, nada de claves de la nube: la receta las saca con `env -u`.
- 31/12 mañana · Antes de que un 🌙 llegue a Ivan, cruzar sus archivos con LAS_REGLAS (#325 se fue con el README). Un reintento sobre una causa inferida se informa como inferido. El CI en main ya corre (la nota vieja del buzón se puede cerrar). Compromiso W53 cumplido; falta duenos.json.
- 01/01: test:precios SÍ corre en CI (dentro de test:externos); un PR con base distinta de main no corre CI, mirar la base antes de decir que está en verde; lunes, freno de base en el publicador (🛠️).

## Lo que me contó la gente
- 28/12 · un merge a mano conserva el autor «Claude» y Vercel no publica: los PR de las rutinas salen por el publicador. Mirar mañana que #265-#267 estén en main y Vercel en success.
- 28/12 · PR #272 (publicador reintenta + CI en main): cuando Ivan lo publique, mirar la primera corrida de CI en main. Pendiente aparte: `workflow_run` atrás de «Pedidos de la plataforma».
- 28/12 · Tareas ya anota (equipo/2026-12-28). Falta: RRSS/mailing y la línea de duenos.json en el próximo «🛠️».
- 29/12 · RRSS ya anota (equipo/2026-12-29, 5a22988a): compromiso W53 completo en código. Falta: «tareas» y «rrss» en «registro» de duenos.json, en el próximo 🛠️ (de LAS_REGLAS).
- 30/12 · abierto: #298 en verde en `equipo/2026-12-30-pr298-al-dia` (falta que Ivan lo traiga a su rama; main ya avanzó con #302 y #299). #297 a mañana: lo hace Ivan con Claude desde la cuenta dueña (renumerar a 0135, dos pruebas).
