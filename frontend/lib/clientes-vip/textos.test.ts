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
console.log('textos: ok')
