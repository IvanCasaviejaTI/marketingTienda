/**
 * La conversación con Don Tino y su burbuja (lib/chat/conversacion.ts).
 *
 *     npm run test:chat
 */
import * as fs from 'fs'
import {
  LUGAR_DE_DON_TINO, LUGAR_PARA_LA_BURBUJA, LUGAR_SIN_BURBUJA, PANTALLAS_CON_AYUDANTE, esHerramienta, historialParaEnviar,
  lugarDeAbajo, muestraBurbuja, type MensajeDonTino,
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
  const sinAyudante = PANTALLAS_CON_AYUDANTE.filter(p => !unAyudante.test(fs.readFileSync(`app/(dashboard)${p}/page.tsx`, 'utf8')))
  igual('cada pantalla con ayudante lo pone en su página', sinAyudante, [])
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
igual('en Clientes VIP está Valentina, no Don Tino (15/12/2026)', muestraBurbuja('/clientes-vip', equipo), false)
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
  // Todas las herramientas del menú están en la lista (menos la guía: Don Tino e Inicio).
  const menu = fs.readFileSync('components/layout/Sidebar.tsx', 'utf8')
  const bloque = menu.slice(menu.indexOf('const herramientasAll = ['), menu.indexOf('];', menu.indexOf('const herramientasAll = [')))
  const rutas = [...bloque.matchAll(/href: "([^"]+)"/g)].map(m => m[1]).filter(r => r !== '/home' && r !== '/ayuda')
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
