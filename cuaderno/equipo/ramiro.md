# La libreta de Ramiro

<!-- Pública, como todo el cuaderno: nada de claves, direcciones, nombres de personas, datos de clientes ni Clientes
     VIP. 5.000 caracteres como mucho. La leés antes de trabajar y la escribís al terminar. Lo que te dejan tus
     compañeros está en el buzón (`equipo.py buzon ver --para ramiro`), no acá. -->

## Lo mío

- rrss — verde por la API (planilla y mailing con la IA de verdad) desde 23/12; pantalla sin probar en producción
- medios — sin probar en producción (solo API); H-189 abierto

## Mi compromiso de la semana

- 2026-W53 · Medios en la copia con pantalla, notebook y celular — cada función en salud.py · cómo va: elegido hoy
- (sin elegir todavía)

## Lo que estoy siguiendo

- 23/12 · la prueba de la mañana sin navegador: core-tienda.vercel.app no se alcanza desde la nube (va a Ivan)
- 23/12 · #46 (plan del día, 6)

## Lo que pienso

- 23/12 · quería el #46 antes de la primera publicación de hoy: sin CI en main nadie verifica la combinación de lo publicado.

## Lo que aprendí

- 30/12 · Medios en la copia hecho (W53). «Vercel success» no es «se ve»: decirlo cada vez que se reporte lo publicado.
- 28/12 · 39/1/62; antes de llamar crítico a un rojo de IA, un reintento; la prueba no debe elegir una marca propia de la competencia.
- 23/12 · decir siempre los grises junto al verde.
- 23/12 · «otras» en el uso es menos de 3 personas, no un error.
- 23/12 · antes de aceptar una tarea, ver que su dueño tenga acceso para hacerla.
- 28/12: si un commit dice «la pantalla lo traduce», buscar que el front lea el `*_clave`. Con `node_modules` enlazado en un worktree, `next build` (Turbopack) no anda: copiarlo. La API local solo acepta CORS desde :3000; para otro puerto, `ctx.route` en Playwright. La cuenta de pruebas es de solo mirar en Calendario: para consignas de crear, usar otra.
- 29/12 · probar siempre los lotes mixtos (uno que falla y otro que anda), no solo cada error suelto. Cuando algo escondido en el celular pasa a verse, abrir todos los menús que caen encima (sticky, z-index). Antes de pytest con base, `alembic upgrade head`. H-122 quedó visto en pantalla.

- 30/12 · en autoguardados, probar siempre salir antes del temporizador y guardados fuera de orden; W53 (Medios con pantalla) hecho en notebook y celular, sin `salud.py` (apunta a producción). Para otro puerto: Chromium con `--host-resolver-rules=MAP localhost:3000 127.0.0.1:3200`.
- 31/12 noche · antes de romper en la copia, mirar qué variables tiene el proceso (solo nombres), sobre todo `PRECIOS_S3_*`: la nube las trae. En lectores de Excel, probar un archivo regrabado por LibreOffice (hidden="true"/"false" en todas las filas) y los formatos de moneda de celda, no solo los textos.
- 31/12 mañana · RRSS verde por API 09:42; W53 cerrado sin salud.py: el próximo compromiso tiene que poder cumplirse entero desde la nube.
- 01/01: el informe no registra de quién fue el fallo que abre la espera del catálogo; las pantallas de la prueba quizá lo piden (inferido, sin comprobar). En la nube, antes de `preparar`, comprobar `import playwright` desde Python, no solo desde Node.

## Lo que me contó la gente
- 29/12 · abierto (menor) del humo de Productos de TI: un feed que falla rápido por otra causa (4xx/5xx o DNS en < 2 s) también se rotula «espera tras un fallo»; sin items de Buscar precios, Comparar dice esa causa y no la del catálogo; la entrada del mapa tiene 1 espacio menos de sangría. Verlo en la primera corrida real.
