/**
 * La conversación con Don Tino y su burbuja (lib/chat/conversacion.ts).
 *
 *     npm run test:chat
 */
import * as fs from 'fs'
import {
  LUGAR_DE_DON_TINO, LUGAR_PARA_LA_BURBUJA, LUGAR_SIN_BURBUJA, MAX_LARGO_DEL_TURNO, MAX_TURNOS_DEL_AYUDANTE,
  PANTALLAS_CON_AYUDANTE, esHerramienta, historialDelAyudante, historialParaEnviar, lugarDeAbajo, muestraBurbuja,
  tieneAyudante, type MensajeDonTino,
} from './conversacion'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}
function ok(nombre: string, cond: boolean) {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}`) }
}

const m = (role: 'bot' | 'user', text: string): MensajeDonTino => ({ role, text, ts: 0 })

console.log('Lo que viaja con cada pregunta')
igual('sin el saludo ni la pregunta nueva', historialParaEnviar([m('bot', 'Hola'), m('user', 'a'), m('bot', 'b'), m('user', 'c')]),
  [{ role: 'user', content: 'a' }, { role: 'assistant', content: 'b' }])
igual('la primera pregunta va sola', historialParaEnviar([m('bot', 'Hola'), m('user', 'a')]), [])
const larga = [m('bot', 'Hola'), ...Array.from({ length: 30 }, (_, i) => m(i % 2 ? 'bot' : 'user', `${i}`))]
igual('hasta 10 mensajes, los últimos', historialParaEnviar(larga).map(x => x.content),
  ['19', '20', '21', '22', '23', '24', '25', '26', '27', '28'])

console.log('Lo que viaja con cada pregunta a un ayudante (Lucía, Valentina, Ramiro)')
{
  // 16/12/2026: el historial iba entero y la ruta acepta 20 turnos: desde la pregunta 12 contestaba 422.
  const charla = Array.from({ length: 30 }, (_, i) => ({ role: (i % 2 ? 'bot' : 'user') as 'bot' | 'user', text: `${i}` }))
  const h = historialDelAyudante(charla)
  igual('hasta 20 turnos, los últimos', h.map(x => x.content), Array.from({ length: 20 }, (_, i) => `${i + 10}`))
  igual('el tope es el de las rutas', MAX_TURNOS_DEL_AYUDANTE, 20)
  igual('arranca por una pregunta de la persona', h[0].role, 'user')
  igual('roles de la API', [...new Set(h.map(x => x.role))].sort(), ['assistant', 'user'])
  // Si quedara impar, no arranca con lo que contestó el ayudante.
  const impar = historialDelAyudante(charla.slice(0, 21))
  igual('…aunque recortar deje primero una respuesta', [impar.length, impar[0].role, impar[0].content], [19, 'user', '2'])
  igual('11 preguntas y 11 respuestas: viajan 20', historialDelAyudante(charla.slice(0, 22)).length, 20)
  // Un turno vacío o larguísimo también daba 422 (content: de 1 a 4.000 caracteres).
  const raros = historialDelAyudante([{ role: 'user', text: 'hola' }, { role: 'bot', text: '  ' },
    { role: 'bot', text: 'x'.repeat(5000) }])
  igual('sin turnos vacíos y cada uno hasta 4.000 caracteres', raros.map(x => x.content.length), [4, MAX_LARGO_DEL_TURNO])
  igual('la primera pregunta va sola', historialDelAyudante([]), [])
  // Los chats que llaman a esas rutas lo usan (el de Ramiro, el de cada pantalla y el de Clientes VIP).
  for (const f of ['components/escuadron/AyudanteDeLaPantalla.tsx', 'components/rrss/RamiroEnRrss.tsx',
    'components/clientes-vip/ValentinaEnClientesVip.tsx']) {
    const fuente = fs.readFileSync(f, 'utf8')
    ok(`${f} recorta el historial`, fuente.includes('const historial = historialDelAyudante(mensajes);')
      && !/const historial = mensajes\.map/.test(fuente))
  }
}

console.log('Dónde va la burbuja')
const equipo = { is_superuser: false, permissions: ['calendario.view', 'ai.don_tino'] }
igual('en el calendario, sí', muestraBurbuja('/calendario', equipo), true)
igual('en Inicio no (ahí el chat está grande)', muestraBurbuja('/home', equipo), false)
igual('sin el permiso, no', muestraBurbuja('/calendario', { is_superuser: false, permissions: ['calendario.view'] }), false)
igual('superadmin, sí', muestraBurbuja('/calendario', { is_superuser: true, permissions: [] }), true)
// Una sola burbuja por pantalla (25/11/2026): donde hay ayudante propio, va ese.
for (const p of ['/precios', '/materiales/cenefas', '/materiales/convertidor', '/materiales/diccionario', '/facturacion',
  '/facturacion/cuentas']) {
  igual(`en ${p} va su ayudante, no Don Tino`, muestraBurbuja(p, equipo), false)
}
{
  // Cada pantalla de la lista pone de verdad a su ayudante del Escuadrón (<LuciaEnCenefas, <ValentinaEnFinanzas…):
  // si no, quedaría el lugar de abajo vacío y sin nadie que ayude.
  const unAyudante = /<(?:Sofia|Martina|Lucia|Tomas|Bruno|Ramiro|Clara|Valentina)En[A-Z]\w*/
  // Lo que pone la pantalla: su página y, si su carpeta tiene layout (Clientes VIP, desde las herramientas del
  // 22/12/2026), el layout y los componentes que importa (ahí va el marco, que no se vuelve a montar entre sub-rutas).
  const loQuePone = (p: string) => {
    const carpeta = `app/(dashboard)${p}`
    const textos = [fs.readFileSync(`${carpeta}/page.tsx`, 'utf8')]
    if (fs.existsSync(`${carpeta}/layout.tsx`)) {
      const layout = fs.readFileSync(`${carpeta}/layout.tsx`, 'utf8')
      textos.push(layout)
      for (const m of layout.matchAll(/from "@\/(components\/[^"]+)"/g)) {
        if (fs.existsSync(`${m[1]}.tsx`)) textos.push(fs.readFileSync(`${m[1]}.tsx`, 'utf8'))
      }
    }
    return textos.join('\n')
  }
  const sinAyudante = PANTALLAS_CON_AYUDANTE.filter(p => !unAyudante.test(loQuePone(p)))
  igual('cada pantalla con ayudante lo pone en su página (o en el marco de su layout)', sinAyudante, [])
}
{
  // Ivan (15/12/2026): «el asistente de cada uno debe ser el que tiene la tarea». El Diccionario (las
  // descripciones de cenefa) es de Lucía y Cuentas de Finanzas, de Valentina; cada una con su permiso de IA,
  // el mismo que pide su chat en el servidor (si no, el botón contestaría 403).
  const diccionario = fs.readFileSync('app/(dashboard)/materiales/diccionario/page.tsx', 'utf8')
  ok('en el Diccionario está Lucía, con su contexto', diccionario.includes('<LuciaEnCenefas contexto="diccionario"'))
  ok('…solo con ai.cenefas', diccionario.includes('hasPermission(user, "ai.cenefas") && <LuciaEnCenefas'))
  const cuentas = fs.readFileSync('app/(dashboard)/facturacion/cuentas/page.tsx', 'utf8')
  ok('en Cuentas de Finanzas está Valentina, con su contexto', cuentas.includes('<ValentinaEnFinanzas contexto="cuentas"'))
  ok('…solo con ai.finanzas', cuentas.includes('hasPermission(user, "ai.finanzas") && <ValentinaEnFinanzas'))
}
{
  // 16/12/2026: el motor v2 de cenefas (el editor, generar, el informe, las corridas y lo aprendido) es de Lucía.
  const V2: [string, string][] = [['/materiales/cenefas/v2', 'cenefas_v2'], ['/materiales/cenefas/v2/generar', 'cenefas_v2_generar'],
    ['/materiales/cenefas/v2/informe', 'cenefas_v2_informe'], ['/materiales/cenefas/v2/jobs', 'cenefas_v2_jobs'],
    ['/materiales/cenefas/v2/conocimiento', 'cenefas_v2_conocimiento']]
  for (const [ruta, contexto] of V2) {
    ok(`${ruta} tiene ayudante`, PANTALLAS_CON_AYUDANTE.includes(ruta))
    igual(`…y deja lugar a su botón en ${ruta}`, lugarDeAbajo(ruta, equipo), LUGAR_PARA_LA_BURBUJA)
    const fuente = fs.readFileSync(`app/(dashboard)${ruta}/page.tsx`, 'utf8')
    ok(`…es Lucía, con su contexto y con ai.cenefas, en ${ruta}`,
      fuente.includes(`hasPermission(user, "ai.cenefas") && <LuciaEnCenefas contexto="${contexto}" />`))
  }
}
{
  // Ningún botón que conteste 403: cada ayudante sale solo con el permiso que pide su chat en el servidor.
  // (Lucía en Cenefas y en el Convertidor y Valentina en Buscar precios salían sin mirarlo, 16/12/2026.)
  const archivos: string[] = []
  const recorrer = (dir: string) => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      const ruta = `${dir}/${e.name}`
      if (e.isDirectory()) recorrer(ruta)
      else if (/\.tsx$/.test(e.name)) archivos.push(ruta)
    }
  }
  recorrer('app')
  recorrer('components')
  const PIDE: [RegExp, RegExp][] = [
    [/<LuciaEnCenefas\b/g, /hasPermission\(user, "ai\.cenefas"\) && $/],
    [/<ValentinaEnFinanzas\b/g, /hasPermission\(user, "ai\.finanzas"\) && $/],
    [/<ValentinaEnPrecios\b/g, /conValentina && \(\s*$/],
  ]
  const sueltos: string[] = []
  let cuantos = 0
  for (const f of archivos) {
    const fuente = fs.readFileSync(f, 'utf8')
    for (const [boton, permiso] of PIDE) {
      for (const m of fuente.matchAll(boton)) {
        cuantos++
        if (!permiso.test(fuente.slice(Math.max(0, (m.index ?? 0) - 80), m.index))) sueltos.push(`${f}: ${m[0]}`)
      }
    }
  }
  ok('se encontraron los botones de Lucía y de Valentina', cuantos >= 12)
  igual('cada botón de Lucía y de Valentina mira su permiso de IA', sueltos, [])
  const precios = fs.readFileSync('app/(dashboard)/precios/page.tsx', 'utf8')
  ok('en Buscar precios, conValentina es ai.precios', precios.includes('const conValentina = hasPermission(user, "ai.precios");'))
  ok('…y el gráfico también lo sabe', precios.includes('conValentina={conValentina}'))
}
igual('en Clientes VIP está Valentina, no Don Tino (15/12/2026)', muestraBurbuja('/clientes-vip', equipo), false)
// Las herramientas de Clientes VIP (22/12/2026): Valentina también en cada sub-ruta, y la pantalla le deja lugar.
for (const p of ['/clientes-vip/analisis', '/clientes-vip/que-hacer', '/clientes-vip/acciones', '/clientes-vip/perfil',
  '/clientes-vip/clientes', '/clientes-vip/datos']) {
  igual(`en ${p} está Valentina`, tieneAyudante(p), true)
  igual(`…y no Don Tino en ${p}`, muestraBurbuja(p, equipo), false)
  igual(`…y la pantalla deja lugar a su botón en ${p}`, lugarDeAbajo(p, equipo), LUGAR_PARA_LA_BURBUJA)
}
igual('una ruta que empieza igual que Clientes VIP no se confunde', tieneAyudante('/clientes-vipx'), false)
// Don Tino es la guía de la plataforma: en las herramientas no va (Ivan, 15/12/2026).
for (const p of ['/materiales/diccionario', '/redes-sociales/validacion', '/dashboard', '/canales', '/campaigns', '/settings',
  '/redexpres/planilla', '/redexpres/mi-pedido', '/facturacion/cuentas', '/mi-competencia', '/precios/listas',
  '/precios/tienda-inglesa', '/packaging/pedido', '/packaging/tablero', '/materiales/cenefas/v2/generar']) {
  igual(`en la herramienta ${p} no va Don Tino`, muestraBurbuja(p, equipo), false)
}
for (const p of ['/calendario', '/mis-tareas', '/entregas', '/ayuda', '/perfil', '/admin', '/colocacion']) {
  igual(`en ${p} (el día a día) sí va Don Tino`, muestraBurbuja(p, equipo), true)
}
{
  // Todas las herramientas del menú están en la lista (menos la guía: Don Tino, o Mini Fer para quien la tiene, e Inicio).
  const menu = fs.readFileSync('components/layout/Sidebar.tsx', 'utf8')
  const bloque = menu.slice(menu.indexOf('const herramientasAll = ['), menu.indexOf('];', menu.indexOf('const herramientasAll = [')))
  const rutas = [...bloque.matchAll(/href: "([^"]+)"/g)].map(m => m[1]).filter(r => r !== '/home' && r !== '/ayuda' && r !== '/mini-fer')
  ok('el menú tiene herramientas', rutas.length > 10)
  const sueltas = rutas.filter(r => !esHerramienta(r))
  igual('cada herramienta del menú está en HERRAMIENTAS (si no, ahí saldría Don Tino)', sueltas, [])
}
igual('en una subpantalla de una herramienta, tampoco', muestraBurbuja('/materiales/cenefas/v2/generar', equipo), false)
// En la oficina del Escuadrón (14/12/2026; antes Clara) ya se conversa: un chat por pantalla.
igual('en la oficina no va la burbuja', muestraBurbuja('/escuadron', equipo), false)
igual('…ni el superadmin', muestraBurbuja('/escuadron', { is_superuser: true, permissions: [] }), false)
igual('…y la pantalla no deja lugar para un botón flotante', lugarDeAbajo('/escuadron', equipo), LUGAR_SIN_BURBUJA)
igual('una ruta que empieza igual no se confunde', muestraBurbuja('/escuadronazo', equipo), true)
// La Triada tiene su propio chat (15/12/2026: se sacó el ayudante de adorno que había ahí).
igual('en La Triada no va la burbuja', muestraBurbuja('/analytics', equipo), false)
igual('la agencia, no', muestraBurbuja('/entregas', { ...equipo, es_externo: true }), false)
igual('sin usuario, no', muestraBurbuja('/calendario', null), false)

// H-025 (26/11/2026): la burbuja tapaba «Confirmar pedido» del local,
// «Validar placas» y el «Enviar» de La Triada. Donde hay un botón flotante,
// la pantalla deja lugar abajo para que lo último quede arriba de él.
console.log('La pantalla le deja lugar a la burbuja')
const local = { is_superuser: false, permissions: ['ai.don_tino'] }
// Mi pedido es una herramienta sin ayudante: sin Don Tino, sin botón flotante, lo de siempre. En Validación de RRSS está Ramiro.
igual('en Mi pedido del local, lo de siempre (Don Tino no va en las herramientas)', lugarDeAbajo('/redexpres/mi-pedido', local), LUGAR_SIN_BURBUJA)
igual('en Validación de RRSS (Ramiro, 15/12/2026), deja lugar a su botón', lugarDeAbajo('/redes-sociales/validacion', equipo), LUGAR_PARA_LA_BURBUJA)
igual('y ahí no va Don Tino: el ayudante es Ramiro', muestraBurbuja('/redes-sociales/validacion', equipo), false)
igual('en el Diccionario (Lucía, 15/12/2026), deja lugar a su botón', lugarDeAbajo('/materiales/diccionario', equipo), LUGAR_PARA_LA_BURBUJA)
igual('en Cuentas de Finanzas (Valentina, 15/12/2026), también', lugarDeAbajo('/facturacion/cuentas', equipo), LUGAR_PARA_LA_BURBUJA)
// Valentina en Listas de monitoreo, en Productos Tienda Inglesa y en Mi competencia (15/12/2026): la
// pantalla le deja lugar a su botón, y Don Tino sigue sin ir (ni para un comercial, que no tiene IA).
const comercial = { is_superuser: false, permissions: ['mi_competencia.view'] }
for (const p of ['/precios/listas', '/precios/tienda-inglesa', '/mi-competencia']) {
  igual(`en ${p} está Valentina: deja lugar a su botón`, lugarDeAbajo(p, equipo), LUGAR_PARA_LA_BURBUJA)
  igual(`…y no va Don Tino en ${p}`, muestraBurbuja(p, equipo), false)
}
igual('un comercial en Mi competencia también tiene a Valentina', lugarDeAbajo('/mi-competencia', comercial), LUGAR_PARA_LA_BURBUJA)
igual('una ruta que empieza igual no se confunde con Listas', lugarDeAbajo('/precios/listas-viejas', local), LUGAR_SIN_BURBUJA)
// Donde sí hay botón flotante (Don Tino en el calendario, un ayudante en Finanzas), deja lugar.
const enElCalendario = lugarDeAbajo('/calendario', local)
igual('en el calendario (Don Tino), deja lugar', enElCalendario, LUGAR_PARA_LA_BURBUJA)
igual('en Finanzas (Valentina), también', lugarDeAbajo('/facturacion', equipo), LUGAR_PARA_LA_BURBUJA)
igual('en La Triada, sin botón flotante, lo de siempre', lugarDeAbajo('/analytics', equipo), LUGAR_SIN_BURBUJA)
igual('en Inicio, sin burbuja, lo de siempre', lugarDeAbajo('/home', equipo), LUGAR_SIN_BURBUJA)
igual('la agencia, sin burbuja, lo de siempre', lugarDeAbajo('/entregas', { ...equipo, es_externo: true }), LUGAR_SIN_BURBUJA)

// Y que alcance: lo que queda libre abajo tiene que llegar más arriba que el
// botón flotante más alto (los ayudantes miden 4rem, w-16; Don Tino, 3,5rem).
// Si alguien sube la burbuja sin agrandar el lugar, esto avisa.
/** Lo que dice una clase de Tailwind, en rem: «pb-24» → 6, «md:bottom-5» → 1.25,
 *  «bottom-[calc(5.75rem+env(safe-area-inset-bottom))]» → 5.75. */
function rem(clases: string, prefijo: string): number {
  const valor = clases.split(' ').find(c => c.startsWith(prefijo))?.slice(prefijo.length) ?? ''
  const aMano = /^\[calc\(([\d.]+)rem\+env\(safe-area-inset-bottom\)\)\]$/.exec(valor)
  return aMano ? Number(aMano[1]) : Number(valor) / 4
}
const ALTO_DEL_AYUDANTE = 4
const aireArriba = (enPantalla: string, enBurbuja: string) =>
  rem(enElCalendario, enPantalla) - (rem(LUGAR_DE_DON_TINO, enBurbuja) + ALTO_DEL_AYUDANTE)
igual('en el celular, lo último de la pantalla puede quedar arriba de la burbuja', aireArriba('pb-', 'bottom-') >= 0.5, true)
igual('en la notebook, también', aireArriba('md:pb-', 'md:bottom-') >= 0.5, true)

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\nconversacion: todo bien')
