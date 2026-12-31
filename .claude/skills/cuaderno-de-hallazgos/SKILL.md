---
name: cuaderno-de-hallazgos
description: La memoria del Equipo nocturno de Core Tienda — un cuaderno con todo lo que se encontró recorriendo la plataforma (con número, gravedad, captura y estado), que vive en la rama `equipo-nocturno/cuaderno` y se actualiza cada noche. Usalo para leer qué ya se sabe antes de recorrer, anotar hallazgos nuevos, marcar lo que se arregló o se descartó, y publicar las capturas que van en el informe a Ivan.
---

# Cuaderno de hallazgos

Sin memoria, cada noche redescubre lo mismo y propone lo primero que ve. El
cuaderno es el **backlog** del equipo: todo lo que una persona notaría
recorriendo Core Tienda, con su prueba, para elegir cada noche lo que más
vale la pena y no repetir lo descartado.

## Dónde vive

Rama **`equipo-nocturno/cuaderno`** (no es `main`: se escribe directo, sin
PR; GitHub no le corre pruebas ni Vercel la publica). Adentro:

```
cuaderno/CUADERNO.md                       el backlog (abajo, el formato)
cuaderno/historial.md                      una línea por noche
cuaderno/CEREBRO.md                        el cerebro común: qué hicimos, por qué y qué aprendimos
cuaderno/recorridos/AAAA-MM-DD/resumen.md  el resumen del barrido automático de esa noche
cuaderno/recorridos/AAAA-MM-DD/*.jpg       las capturas de evidencia (y antes/después)
cuaderno/soporte/AAAA-MM-DD-<cadena>.md    los pedidos técnicos del scrapeo (skill soporte-scrapeo): la noche no los toma
cuaderno/dias/AAAA-MM-DD.md                el acta del día: lo que decidió la reunión, quién y por qué (skill el-dia-del-escuadron)
cuaderno/dias/AAAA-MM-DD.estado.tsv        cómo va cada cosa del plan del día (una línea por cambio, con `equipo.py estado`)
cuaderno/candado.txt                       el candado de construir: quién, qué y su latido (`equipo.py candado`)
cuaderno/equipo/<clave>.md                 la libreta de cada uno: lo suyo, su compromiso, lo que piensa, lo que aprendió
cuaderno/equipo/buzon.tsv                  las consultas y notas que se dejan entre ellos (`equipo.py buzon`)
cuaderno/semanas/AAAA-Wnn.md               los compromisos del lunes y la retro del viernes
cuaderno/presupuesto.tsv                   una línea por bloque de trabajo (fecha, rutina, bolsa, dueño, qué, minutos, subagentes, Opus)
cuaderno/cerebro/AAAA-MM.md                el diario del cerebro de los meses pasados (lo pasa la retro)
cuaderno/rutinas/AAAA-MM-DD.md             lo que la retro quiere cambiar del horario, las claves o las herramientas de una rutina
```

**Para no pisarse** (desde el 22/12/2026 escriben el cuaderno la mañana, diez vueltas del día, la noche y las rutinas de
Valentina): se sube con `python3 .claude/skills/el-dia-del-escuadron/scripts/equipo.py subir --mensaje "…"`. Lo que
escriben muchos a la vez (el diario del cerebro, `procesados.txt`, `informes.tsv`, los `.tsv` del día, del buzón y del
presupuesto) se junta solo, sin chocar. Si choca otra cosa, no fuerza nada: dice qué archivo, se trae lo nuevo, se
rehace el cambio encima y se vuelve a subir.

Cada hallazgo tiene **dueño**: el de su pantalla, según la tabla de
`docs/equipo-nocturno/EQUIPO.md`. En la mesa de la reunión del día se lista lo
más importante de «En curso» y «Abiertos» con su dueño.

Ivan lo puede leer en GitHub:
`https://github.com/<dueño>/<repo>/blob/equipo-nocturno/cuaderno/cuaderno/CUADERNO.md`.

## Traerlo al empezar la noche

```bash
git fetch origin equipo-nocturno/cuaderno 2>/dev/null
if git rev-parse -q --verify origin/equipo-nocturno/cuaderno >/dev/null; then
  git worktree add -q $S/cuaderno -B equipo-nocturno/cuaderno origin/equipo-nocturno/cuaderno
else   # la primera noche: se crea vacío
  git worktree add -q $S/cuaderno -b equipo-nocturno/cuaderno origin/main
  mkdir -p $S/cuaderno/cuaderno/recorridos
  cp .claude/skills/cuaderno-de-hallazgos/plantilla.md $S/cuaderno/cuaderno/CUADERNO.md
  echo "# Historial del Equipo nocturno" > $S/cuaderno/cuaderno/historial.md
fi
```

`$S/cuaderno/cuaderno/CUADERNO.md` es lo que se lee y se edita. El cerebro
común (`cuaderno/CEREBRO.md`) se lee siempre antes de trabajar o contestar;
si no existe, se crea con el título `# 🧠 El cerebro del Escuadrón`. Desde el
22/12/2026 tiene dos partes:

- **«Lo que sabemos»**, arriba: las lecciones vivas, 8.000 caracteres como
  mucho. Las destila la retro de los viernes.
- **El diario**, abajo: lo de cada día, como siempre.

Se lee «Lo que sabemos» y las últimas 60 líneas del diario, no el archivo
entero. Hasta que la primera retro arme «Lo que sabemos», se leen las últimas
150 líneas.

## Qué se hace con él cada noche

1. **Antes de recorrer (Sofía):** leer el cuaderno. Así el recorrido busca
   también si lo anotado **sigue pasando** y no pierde tiempo en lo
   descartado.
2. **Poner al día lo de noches anteriores:**
   - **Primero, lo que ya está en `main`** (pizarra #50, 30/12/2026: H-154,
     H-005, H-159 y H-167 seguían en «Abiertos» con #198 y #223 ya
     publicados, y la noche podía rehacerlos). Antes de elegir qué
     construir:

     ```bash
     A=.claude/skills/cuaderno-de-hallazgos/scripts/al_dia.py
     python3 $A revisar --cuaderno $S/cuaderno   # qué Abiertos nombra main, sin tocar nada
     python3 $A aplicar --cuaderno $S/cuaderno   # los pasa o los marca
     ```

     Lee los commits de `main` y los PR mergeados (con `gh`) que nombran
     cada H-xxx de «Abiertos». Lo que el último PR o commit dice arreglado
     entero pasa arriba de **Hechos** con su **Estado:** (PR, commit y «no
     visto en pantalla sobre main todavía»). Lo que dice «en parte», «no se
     tocó» o solo lo nombra queda en Abiertos con una línea
     `- **En main (DD/MM, para revisar):** …`: quien elige lo lee y, si
     está entero, lo pasa a Hechos; si no, cambia esa línea por lo que falta
     (`- **En main (DD/MM):** #N (commit): lo que entró. **Queda:** …`). Lo
     que ya nombra una línea «En main» no se vuelve a marcar. Sin `gh` no
     pasa nada a Hechos solo (lo marca para revisar). Si cambió algo, se sube
     enseguida (`equipo.py subir --mensaje "Cuaderno: al día con main"`).
   - «En curso» cuyo PR ya está en `main` (`git log origin/main --oneline`
     o el PR mergeado) → pasa a **Hechos** con la fecha.
   - «En curso» cuyo PR se cerró sin mergear (Ivan dijo no) → **Descartados**
     con «Ivan dijo no (fecha)». No se vuelve a proponer nunca.
   - Abiertos que el recorrido ya no encuentra → **Hechos** con «ya no pasa
     (fecha)».
3. **Anotar lo nuevo** con el formato de abajo. Antes de anotar, buscá si ya
   está (por pantalla y por lo que le pasa a la persona): si está, sumá la
   fecha en «Visto» y, si hay, la captura nueva. Nada de duplicados.
4. **Ordenar Abiertos** por prioridad: gravedad × cuánta gente × cuán
   seguido ÷ esfuerzo (ver los criterios del skill `recorrido-humano`).
5. **Lo elegido para esta noche** pasa a **En curso** con el nombre de la
   rama.
6. **Historial:** una línea: fecha, pantallas recorridas, hallazgos nuevos,
   qué se hizo.
7. **Subir** (siempre, haya o no código esa noche):

```bash
cd $S/cuaderno
git add cuaderno
git commit -qm "Cuaderno: noche AAAA-MM-DD (N nuevos, M hechos)"
git push -q origin equipo-nocturno/cuaderno
```

El mensaje **nunca** empieza con `[Nocturno]` (eso disparaba el aviso viejo
por GitHub). Si el push falla, contalo en el informe y seguí: el cuaderno es
importante pero no frena la noche.

## El formato de cada hallazgo

```markdown
### H-012 · <Título en criollo: lo que le pasa a la persona>
- **Gravedad:** 🟠 Traba · **Quién:** agencia · **Dónde:** Tablero `/entregas`, celular claro
- **Qué ve una persona:** <sin código>
- **Por qué importa:** <qué le cuesta>
- **Cómo repetirlo:** <pasos, cuenta y datos>
- **Evidencia:** ![H-012](recorridos/2026-11-25/H-012.jpg) <y la medida automática, si hay>
- **Idea de arreglo:** <una línea, opcional>
- **Visto:** 25/11 · 26/11
```

- El número es correlativo y no se reusa: el siguiente al más alto del
  cuaderno.
- Al pasar a Hechos o Descartados se mueve el bloque entero y se le agrega
  una línea **Estado:** con la fecha, el PR o el motivo.

## Las capturas

Usá `scripts/evidencia.py` para que no pesen y para marcar el problema:

```bash
E=.claude/skills/cuaderno-de-hallazgos/scripts/evidencia.py
D=$S/cuaderno/cuaderno/recorridos/$(TZ=America/Montevideo date +%F)
python $E $S/capturas/012-agencia-tablero.png --salida $D/H-012.jpg --marco 40,300,310,60
python $E $S/capturas/antes.png $S/capturas/despues.png --salida $D/H-012-antes-despues.jpg \
  --antes "confirmaba 200 en vez de 2" --ahora "queda 2"
cp $S/recorrido/resumen.md $D/resumen.md
```

**El antes y ahora tiene que mostrar el cambio** (Ivan, 31/12/2026: «te mandan pantallazos que son idénticos»).
`evidencia.py` lo cuida con dos capturas del mismo tamaño:

- **Si son casi iguales,** no arma nada, dice «casi iguales» y sale con el código 3. Ese antes y ahora no va al
  mail: el cambio se cuenta con palabras (o se saca la captura de la pantalla donde sí se ve). No lo fuerces con
  otras capturas iguales.
- **Si cambia una parte chica,** recorta las dos a esa zona (con aire alrededor, para que se entienda dónde está) y
  la marca con el recuadro rojo. `--sin-recorte` deja la pantalla entera (marcada igual); `--marco` marca lo que
  digas vos.
- **`--antes` y `--ahora`** escriben en las franjas qué cambió, en pocas palabras («ANTES: confirmaba 200 en vez de
  2»). El epígrafe del mail repite lo mismo: «Antes: … / Ahora: …».

Máximo ~15 capturas por noche: solo evidencia de hallazgos y el antes/después
de la mejora. El barrido completo NO se sube (son cientos de imágenes).

Las fallas que ve la prueba de la mañana **en producción** (skill `prueba-de-punta-a-punta`) entran al cuaderno
**sin capturas** (tienen datos reales y el cuaderno es público): en **Evidencia** va el link al panel,
`/escuadron#salud`, y la clave de la función del mapa. La captura queda en el Storage privado.

## Las capturas en el informe a Ivan

El repo es público, así que una imagen subida a la rama del cuaderno se puede
mostrar en el informe (el mail y el issue la muestran). La dirección es:

```
https://raw.githubusercontent.com/<dueño>/<repo>/equipo-nocturno/cuaderno/cuaderno/recorridos/AAAA-MM-DD/H-012.jpg
```

`<dueño>/<repo>` sale de `git remote get-url origin` (las dos últimas partes;
hoy `IvanCasaviejaTI/marketingTienda`). Clara las pone en el informe como
`![<qué se ve y qué cambió>](esa-dirección)`. Por eso el cuaderno se sube
**antes** del commit del informe y del mail: al mandarlo, la plataforma baja
estas imágenes y las mete adentro del mail, así se ven también en Outlook de
la PC (si todavía no están subidas, van como link).
