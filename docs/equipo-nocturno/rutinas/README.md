# Los pasos de las rutinas del Escuadrón

Desde el 22/12/2026, las rutinas programadas del Escuadrón son finas. Cada una tiene su nombre, su horario, las
claves y una sola orden: seguir su archivo de esta carpeta, tal como está en `main`.

| Rutina | Su archivo |
|---|---|
| 🦉 Escuadrón Lechuza: la mañana | [`la-manana.md`](la-manana.md) |
| 🦉 Escuadrón Lechuza: el día | [`el-dia.md`](el-dia.md) |
| 🦉 Escuadrón Lechuza: la noche | [`la-noche.md`](la-noche.md) |
| 🦉 Escuadrón Lechuza: la hora de estudio | [`la-hora-de-estudio.md`](la-hora-de-estudio.md) |

Así el equipo cambia su propia forma de trabajar sin pasar por Claude (Ivan: «no quiero seguir siendo nosotros dos los
que se encargan de todo»):

- **Los pasos se cambian con un PR aparte,** «🛠️ Cambia cómo trabajamos · DD/MM», con su mail: qué regla cambia, por
  qué y qué podría pasar si sale mal. Lo propone la retro de los viernes. Esta carpeta es parte de lo que controla
  cómo trabaja el equipo (`LAS_REGLAS` en `.github/scripts/publicar_decisiones.py`): un PR del Escuadrón que la toca
  no lo publica el publicador aunque Ivan conteste A PRODUCCIÓN, lo mira y lo publica él en GitHub. Nunca va
  mezclada con «Lo del día», un pedido o la noche.
- **El horario, las claves y las herramientas** viven en la rutina programada: eso lo cambian Claude e Ivan. El texto
  va a `cuaderno/rutinas/AAAA-MM-DD.md` y al cierre.

Lo que dice cada archivo vale junto con [`../EQUIPO.md`](../EQUIPO.md) (dueños, libertad, límites y presupuesto) y el
skill `el-dia-del-escuadron` (cómo se hace cada parte). Si un archivo de acá choca con una regla de oro del
[README](../README.md) (nunca `main`, nunca claves, nunca saltearse el VERDE), manda la regla de oro.

**Se prenden por etapas:** primero «el día»; «la mañana» cuando estén en `main` el skill `prueba-de-punta-a-punta` y
su mapa de pruebas; y «la noche» nueva recién después de la mañana, porque su sesión de romper necesita el mapa y los
límites de ese skill.

**Las claves no se escriben nunca en estos archivos.** La rutina las tiene y las pasa como variables: cada archivo
dice cuáles usa.
