/**
 * Pruebas de lib/precios/soporte.ts (Valentina como soporte, 03/12/2026).
 *
 *     npm run test:precios
 */
import {
  comoMensajeDelChat, conversacionDeLaDireccion, destinoDeCadenaArreglada, fraseDeLaQueNoRespondio, listaConY,
  separarNoRespondieron, sinPorQue, sumarSinRepetir,
} from './soporte'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

// Las que arregla el equipo técnico, aparte de las de afuera.
const farma = { cadena: 'FarmaShop', nombre: 'FarmaShop', motivo: 'no nos dejó entrar', de_afuera: false }
const caida = { cadena: 'Electrohogar', nombre: 'Electrohogar', motivo: 'su página no existe', de_afuera: true }
igual('separa las del código de las de afuera', separarNoRespondieron([farma, caida]), { delCodigo: [farma], deAfuera: [caida] })
igual('sin lista, nada', separarNoRespondieron(undefined), { delCodigo: [], deAfuera: [] })

igual('una sola', listaConY(['Ta-Ta']), 'Ta-Ta')
igual('dos, con «y»', listaConY(['Ta-Ta', 'El Dorado']), 'Ta-Ta y El Dorado')
igual('tres, con coma y «y»', listaConY(['Ta-Ta', 'El Dorado', 'Disco']), 'Ta-Ta, El Dorado y Disco')

// El aviso de la campanita lleva a la conversación (como destino_del_aviso del backend).
igual('con conversación', destinoDeCadenaArreglada('42:FarmaShop'), '/precios?conversacion=42')
igual('sin conversación (Don Tino, Solo este producto)', destinoDeCadenaArreglada(':FarmaShop'), '/precios')
igual('sin referencia', destinoDeCadenaArreglada(null), '/precios')
igual('una referencia rara no arma una dirección', destinoDeCadenaArreglada('x/../1:FarmaShop'), '/precios')

igual('el número de la dirección', conversacionDeLaDireccion('17'), 17)
igual('cero no es una conversación', conversacionDeLaDireccion('0'), null)
igual('texto no es una conversación', conversacionDeLaDireccion('17abc'), null)
igual('sin valor', conversacionDeLaDireccion(null), null)

igual('lo de la persona, a la derecha', comoMensajeDelChat({ rol: 'persona', texto: 'hola' }), { role: 'user', text: 'hola' })
igual('lo de Valentina, a la izquierda', comoMensajeDelChat({ rol: 'tina', texto: 'Te traje lo de Ta-Ta.' }), { role: 'bot', text: 'Te traje lo de Ta-Ta.' })

// Lo completado se suma sin repetir lo que ya estaba.
const fila = (tienda: string, nombre: string, sucursal_id: string | null = null, precio = 100) => ({ tienda, nombre, sucursal_id, precio })
const actuales = [fila('Ta-Ta', 'Producto 1', 'mvd'), fila('Ta-Ta', 'Producto 1', 'salto')]
const nuevos = [fila('FarmaShop', 'Producto 2'), fila('Ta-Ta', 'Producto 1', 'mvd'), fila('FarmaShop', 'Producto 2')]
igual('suma lo nuevo una sola vez', sumarSinRepetir(actuales, nuevos).map((r) => `${r.tienda}/${r.sucursal_id}`),
  ['Ta-Ta/mvd', 'Ta-Ta/salto', 'FarmaShop/null'])
igual('otro precio en la misma sucursal es otra fila', sumarSinRepetir(actuales, [fila('Ta-Ta', 'Producto 1', 'mvd', 90)]).length, 3)

// Ivan, 29/12/2026: la que no deja entrar al servidor lo dice así, nunca «0 resultados» ni «no respondió».
const bloqueada = { cadena: 'Electrohogar', nombre: 'Electrohogar', motivo: 'no deja entrar al servidor de la plataforma',
  de_afuera: false, frase: 'Electrohogar no deja entrar al servidor de la plataforma' }
igual('con la frase del servidor', fraseDeLaQueNoRespondio(bloqueada), 'Electrohogar no deja entrar al servidor de la plataforma')
igual('sin frase (un servidor de antes), «no respondió» con el motivo', fraseDeLaQueNoRespondio(farma),
  'FarmaShop no respondió: no nos dejó entrar')
igual('gemelos: las que dijeron por qué no van en «no contestaron»', sinPorQue(['Electrohogar', 'Pigalle'], [bloqueada]), ['Pigalle'])
igual('gemelos: sin la lista del servidor, todas', sinPorQue(['Pigalle'], undefined), ['Pigalle'])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nsoporte: todo bien')
