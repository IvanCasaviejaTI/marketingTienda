/**
 * Mini Fer, el asistente personal (lib/miniFer.ts): quién entra, qué dice mientras espera, cada cuánto revisa la
 * bandeja, cómo cuenta cada borrador y que su página no lleve a ningún otro lado.
 *
 *     npm run test:mini-fer
 */
import * as fs from 'fs'
import {
  FUERA_DE_HORARIO, LO_ESTA_VIENDO, avisoDeEspera, cadaCuantoRevisar, correoValido, enHorario, enMontevideo,
  estadoDelBorrador, horaCorta, itemsVisibles, nombreDe, puedeEntrarAMiniFer, saludoDeMiniFer, seDecide,
  separarCorreos, textoParaContestar, tieneMiniFer, vaSinElegirMundo, type ItemDeMiniFer,
} from './miniFer'
import { volverA } from './volver'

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

const item = (extra: Partial<ItemDeMiniFer>): ItemDeMiniFer => ({
  id: 1, tipo: 'mensaje', estado: 'pendiente', texto: 'hola', respondeA: null, correoId: '', de: '', asunto: '',
  importancia: '', recibido: null, para: [], cc: [], aTodos: false, adjuntos: '', como: '', fuentes: [], decidido: null,
  resuelto: null, nota: '', creado: '2026-12-30T13:00:00+00:00', ...extra,
})

console.log('Quién entra')
igual('su dueña', puedeEntrarAMiniFer({ permissions: ['calendario.view'], mini_fer: true }), true)
igual('un admin, para probar', puedeEntrarAMiniFer({ permissions: ['platform.admin'] }), true)
igual('el superadmin, para probar', puedeEntrarAMiniFer({ is_superuser: true, permissions: [] }), true)
igual('otra persona, no', puedeEntrarAMiniFer({ permissions: ['ai.don_tino', 'calendario.view'] }), false)
igual('la cuenta de agente, no', puedeEntrarAMiniFer({ permissions: ['escuadron.contar'] }), false)
igual('una agencia, nunca', puedeEntrarAMiniFer({ permissions: ['platform.admin'], es_externo: true, mini_fer: true }), false)
igual('sin usuario, no', puedeEntrarAMiniFer(null), false)
igual('Mini Fer en lugar de Don Tino: solo su dueña', [tieneMiniFer({ mini_fer: true }), tieneMiniFer({ is_superuser: true })], [true, false])

console.log('El login vuelve a /mini-fer, y solo a direcciones de adentro')
igual('/mini-fer es de adentro', volverA('/mini-fer'), '/mini-fer')
igual('otro sitio, no', [volverA('//otro.com/mini-fer'), volverA('https://otro.com/mini-fer')], [null, null])
igual('va derecho, sin elegir mundo', [vaSinElegirMundo('/mini-fer'), vaSinElegirMundo('/mini-fer?x=1')], [true, true])
igual('lo demás pide el mundo', [vaSinElegirMundo('/calendario'), vaSinElegirMundo('/mini-ferretería'), vaSinElegirMundo(null)], [false, false, false])
{
  const login = fs.readFileSync('app/(auth)/login/page.tsx', 'utf8')
  ok('el login lo usa', login.includes('vaSinElegirMundo(volver)') && login.includes('volverDeLaBusqueda(window.location.search)'))
}

console.log('El horario de la rutina: de lunes a viernes, de 8 a 18 (Montevideo)')
const lunes10 = new Date('2026-12-28T13:00:00Z') // 10:00 en Montevideo (UTC-3)
igual('Montevideo', enMontevideo(lunes10), { dia: 1, hora: 10, minuto: 0 })
igual('lunes a las 10, sí', enHorario(lunes10), true)
igual('a las 7:59, no', enHorario(new Date('2026-12-28T10:59:00Z')), false)
igual('a las 18, no', enHorario(new Date('2026-12-28T21:00:00Z')), false)
igual('el sábado, no', enHorario(new Date('2027-01-02T13:00:00Z')), false)

console.log('Mientras espera')
igual('nada pendiente, nada que decir', avisoDeEspera([item({ estado: 'contestado' })], lunes10), null)
igual('en horario: «lo está viendo»', avisoDeEspera([item({})], lunes10), LO_ESTA_VIENDO)
igual('fuera de horario: cuándo contesta', avisoDeEspera([item({})], new Date('2027-01-02T13:00:00Z')), FUERA_DE_HORARIO)
igual('el texto de fuera de horario', FUERA_DE_HORARIO, 'Mini Fer contesta de lunes a viernes de 8 a 18.')
igual('revisa cada 30 s si espera una respuesta', cadaCuantoRevisar([item({})]), 30_000)
igual('…o que mande un borrador aprobado', cadaCuantoRevisar([item({ tipo: 'borrador', estado: 'aprobado' })]), 30_000)
igual('si no, cada 60 s', cadaCuantoRevisar([item({ estado: 'contestado' })]), 60_000)

console.log('Los borradores')
const ahora = new Date('2026-12-30T15:00:00Z')
igual('propuesto', estadoDelBorrador(item({ tipo: 'borrador', estado: 'propuesto' }), ahora).texto, 'Para que lo revises')
igual('aprobado para mandar', estadoDelBorrador(item({ tipo: 'borrador', estado: 'aprobado', como: 'enviar' }), ahora).texto, 'Lo mando en unos minutos')
igual('mandado, con la hora de Montevideo',
  estadoDelBorrador(item({ tipo: 'borrador', estado: 'enviado', resuelto: '2026-12-30T13:42:00Z' }), ahora), { texto: 'Mandado a las 10:42', tono: 'listo' })
igual('en sus Borradores, con lo que falta adjuntar',
  estadoDelBorrador(item({ tipo: 'borrador', estado: 'en_borradores', nota: 'adjuntá la planilla y mandalo' }), ahora).texto,
  'Quedó en tus Borradores de Outlook: adjuntá la planilla y mandalo')
igual('si falló, por qué', estadoDelBorrador(item({ tipo: 'borrador', estado: 'fallo', nota: 'sin el conector' }), ahora),
  { texto: 'No se pudo mandar: sin el conector', tono: 'error' })
igual('se decide propuesto o si falló', ['propuesto', 'fallo', 'aprobado', 'enviado'].map(e => seDecide(item({ tipo: 'borrador', estado: e }))), [true, true, false, false])
igual('los descartados no se ven y va en orden',
  itemsVisibles([item({ id: 3 }), item({ id: 2, tipo: 'borrador', estado: 'descartado' }), item({ id: 1 })]).map(i => i.id), [1, 3])
igual('la hora de otro día lleva el día', horaCorta('2026-12-29T13:42:00Z', ahora), '29/12 10:42')
igual('una fecha que no es fecha, nada', horaCorta('cualquiera', ahora), '')

console.log('Las direcciones y los resúmenes')
igual('separa y no repite', separarCorreos('ana@ejemplo.test, ANA@ejemplo.test; beto@ejemplo.test'), ['ana@ejemplo.test', 'beto@ejemplo.test'])
igual('valida como el servidor', ['ana@ejemplo.test', 'ana', 'Ana <ana@ejemplo.test>'].map(correoValido), [true, false, false])
igual('el nombre de quien escribe', [nombreDe('Ana Proveedora <ana@ejemplo.test>'), nombreDe('<ana@ejemplo.test>'), nombreDe('ana@ejemplo.test')],
  ['Ana Proveedora', 'ana@ejemplo.test', 'ana@ejemplo.test'])
igual('«Contestale» deja el pedido escrito',
  textoParaContestar(item({ tipo: 'resumen', de: 'Ana Proveedora <ana@ejemplo.test>', asunto: 'Presupuesto' })),
  'Preparame una respuesta para el correo de Ana Proveedora («Presupuesto»): ')
ok('el saludo con su nombre', saludoDeMiniFer('Fernanda Inventada').startsWith('¡Hola, Fernanda! Soy Mini Fer'))

console.log('La página es solo el chat y no lleva a ningún otro lado')
{
  ok('vive afuera del marco con menú', fs.existsSync('app/mini-fer/page.tsx') && !fs.existsSync('app/(dashboard)/mini-fer'))
  const archivos = ['app/mini-fer/page.tsx', 'components/miniFer/ChatMiniFer.tsx', 'components/miniFer/TarjetaBorrador.tsx',
    'components/miniFer/TarjetaResumen.tsx', 'components/miniFer/MemoriaMiniFer.tsx']
  for (const a of archivos) {
    const fuente = fs.readFileSync(a, 'utf8')
    ok(`${a}: sin links internos`, !/from ["']next\/link["']/.test(fuente) && !/href=["']\//.test(fuente))
    ok(`${a}: sin menú`, !/Sidebar|NavegacionInferior/.test(fuente))
  }
  const chat = fs.readFileSync('components/miniFer/ChatMiniFer.tsx', 'utf8')
  ok('lo que contesta se lee sin links que lleven a otro lado', chat.includes('<RespuestaDelBot texto={texto} sinLinks />'))
  ok('alto completo y márgenes seguros', chat.includes('h-[100dvh]') && chat.includes('safe-area-inset-bottom') && chat.includes('safe-area-inset-top'))
  ok('sin scroll de costado', chat.includes('overflow-x-hidden'))
  ok('Mini Fer en pixel art arriba, como los de la oficina',
    fs.readFileSync('components/miniFer/RetratoMiniFer.tsx', 'utf8').includes("from '@/lib/escuadron/escena'"))
}

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\nmini-fer: todo bien')
