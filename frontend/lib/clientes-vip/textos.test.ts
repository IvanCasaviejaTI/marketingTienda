// Pruebas de los textos fijos del servidor en el idioma de la pantalla (pedido #43): npm run test:clientes-vip
// Traduce con el código, vuelve al castellano sin código o con uno que no está, y no rompe con null. Que cada código
// esté en es, en y pt (y que es.json diga lo mismo que el servidor) lo controla backend/tests/test_vip_textos.py.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { textoServidor } from './textos'
import type { Traducir } from './filtro'

const leer = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8'))
/** Un t() como el de i18next: la clave sin traducción vuelve tal cual. */
const tDe = (arbol: Record<string, unknown>): Traducir => (clave) => {
  let x: unknown = arbol
  for (const p of clave.split('.')) x = x && typeof x === 'object' ? (x as Record<string, unknown>)[p] : undefined
  return typeof x === 'string' ? x : clave
}
const en = tDe(leer('en'))
const pt = tDe(leer('pt'))
const es = leer('es')
const ACA_VA_TIENDA = es.clientesVip.servidor.acaVa.tienda as string

// Con el código: la traducción.
assert.match(textoServidor(en, ACA_VA_TIENDA, 'clientesVip.servidor.acaVa.tienda'), /^Goes here: total store sales/)
assert.match(textoServidor(pt, ACA_VA_TIENDA, 'clientesVip.servidor.acaVa.tienda'), /^Aqui vai: falta a venda total/)
assert.match(textoServidor(en, 'x', 'clientesVip.servidor.reglaPesoConIva'), /VAT/)
// Sin código, o con uno que la pantalla no conoce (un servidor más nuevo): el castellano del servidor.
assert.equal(textoServidor(en, 'Acá va: faltan meses de Loyalty (marzo de 2026)'), 'Acá va: faltan meses de Loyalty (marzo de 2026)')
assert.equal(textoServidor(en, ACA_VA_TIENDA, null), ACA_VA_TIENDA)
assert.equal(textoServidor(en, ACA_VA_TIENDA, 'clientesVip.servidor.unoQueNoEsta'), ACA_VA_TIENDA)
// Sin texto: no rompe y no inventa uno.
assert.equal(textoServidor(en, null, 'clientesVip.servidor.acaVa.tienda'), null)
assert.equal(textoServidor(en, undefined, null), undefined)
assert.equal(textoServidor(en, '', 'clientesVip.servidor.acaVa.tienda'), '')

// Con meses (`aca_va_params`): la plantilla del código con los meses en el idioma de la pantalla.
/** Un t() que además interpola {{x}}, como i18next. */
const conValores = (arbol: Record<string, unknown>): Traducir => (clave, valores) => {
  const x = tDe(arbol)(clave)
  return x.replace(/\{\{(\w+)\}\}/g, (todo, k: string) => (valores && k in valores ? String(valores[k]) : todo))
}
const VIP = 'clientesVip.servidor.acaVa.faltanMesesVip'
const LOY = 'clientesVip.servidor.acaVa.faltanMesesLoyalty'
const CASTELLANO = 'Acá va: faltan meses de la venta VIP para comparar (marzo 2026); los pasa Fidelidad con el archivo VIP.'
const cinco = { meses: ['2026-01', '2026-02', '2026-03', '2026-05'], mas: true }
const enLargo = textoServidor(conValores(leer('en')), CASTELLANO, VIP, cinco, 'en')
assert.match(enLargo, /\(January 2026, February 2026, March 2026, May 2026…\)/)
assert.match(enLargo, /^Goes here: months of VIP sales/)
const ptLoy = textoServidor(conValores(leer('pt')), 'x', LOY, { meses: ['2025-06'], mas: false, desde: '2025-05', hasta: '2025-10' }, 'pt')
assert.match(ptLoy, /\(junho de 2025; a base vai de maio de 2025 a outubro de 2025\)/)
assert.ok(!ptLoy.includes('{{') && !ptLoy.includes('…'))
const ptMas = textoServidor(conValores(leer('pt')), 'x', VIP, cinco, 'pt')
assert.match(ptMas, /maio de 2026…\)/)
// En castellano, con es.json, el mismo texto que arma el servidor (vip_etapa6/loyalty.py).
assert.equal(textoServidor(conValores(es), 'x', VIP, { meses: ['2026-03'], mas: false }, 'es'), CASTELLANO)
// Sin params: como antes (el código sin interpolar no aparece, porque no hay huecos en los fijos).
assert.match(textoServidor(conValores(leer('en')), ACA_VA_TIENDA, 'clientesVip.servidor.acaVa.tienda', null, 'en'), /^Goes here: total store sales/)
// Con params pero un código que la pantalla no conoce: el castellano del servidor.
assert.equal(textoServidor(conValores(leer('en')), CASTELLANO, 'clientesVip.servidor.acaVa.otroQueNoEsta', cinco, 'en'), CASTELLANO)
// Blindaje: con el código pero params rotos, un mes raro o un idioma que Intl no conoce, el castellano del servidor
// (nunca una plantilla a medias ni un RangeError que voltee la pantalla).
const tEn = conValores(leer('en'))
const rotos: unknown[] = [
  {},                                                       // sin meses
  { meses: 'marzo' },                                       // meses no es lista
  { meses: [] },                                            // lista vacía
  { meses: ['abc'] },                                       // un mes que no es AAAA-MM
  { meses: ['2026-13'] },
  { meses: [3] },
  { meses: ['2026-03'], desde: 'abc', hasta: '2026-04' },
]
for (const p of rotos) assert.equal(textoServidor(tEn, CASTELLANO, VIP, p as never, 'en'), CASTELLANO, JSON.stringify(p))
// Params null con un código que los necesita: el castellano.
assert.equal(textoServidor(tEn, CASTELLANO, LOY, null, 'en'), CASTELLANO)
// La de Loyalty sin desde/hasta: quedaría «{{desde}}» en la plantilla, así que va el castellano.
assert.equal(textoServidor(tEn, CASTELLANO, LOY, { meses: ['2026-03'], mas: false }, 'en'), CASTELLANO)
// Un idioma que Intl no acepta («en_US») no tira: el castellano.
assert.equal(textoServidor(tEn, CASTELLANO, VIP, { meses: ['2026-03'] }, 'en_US'), CASTELLANO)
console.log('textos: ok')
