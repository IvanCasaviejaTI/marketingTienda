/**
 * Pruebas de lo puro de Finanzas (lib/finanzas.ts, 30/12/2026): las facturas
 * en foto, el gasto sin factura y anular un movimiento.
 *
 *     npm run test:finanzas
 */
import {
  ACEPTA_FACTURA, MAX_BYTES_FOTO, MAX_MOTIVO, datosDeLaAnulacion, diaDeMontevideo, esFoto, faltanEnElGasto,
  gastoParaMandar, gastoVacio, hoyEnMontevideo, montoNoPositivo, motivoParaMandar, problemaDelArchivo, tipoDeFactura,
} from './finanzas'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const a = JSON.stringify(obtenido)
  const b = JSON.stringify(esperado)
  ok(nombre, a === b, `${a} en vez de ${b}`)
}

console.log('Qué se puede subir como factura')
igual('un PDF', tipoDeFactura('Factura 123.PDF'), 'pdf')
igual('una foto JPG', tipoDeFactura('IMG_2041.jpg'), 'foto')
igual('JPEG, PNG y WEBP también', ['a.jpeg', 'b.png', 'c.WEBP'].map(tipoDeFactura), ['foto', 'foto', 'foto'])
igual('la del iPhone (HEIC) se reconoce, pero no se puede', tipoDeFactura('IMG_0001.HEIC'), 'heic')
igual('un Excel no', tipoDeFactura('gastos.xlsx'), null)
igual('sin extensión no', tipoDeFactura('factura'), null)
igual('un PDF pesado lo frena el servidor (50 MB), no esto', problemaDelArchivo('grande.pdf', 40 * 1024 * 1024), null)
igual('una foto de hasta 15 MB pasa', problemaDelArchivo('foto.jpg', MAX_BYTES_FOTO), null)
igual('una foto de más de 15 MB no', problemaDelArchivo('foto.jpg', MAX_BYTES_FOTO + 1), 'facturacion.upload.fotoPesada')
igual('HEIC dice por qué', problemaDelArchivo('foto.heic', 10), 'facturacion.upload.heicNo')
igual('otra cosa dice qué se puede', problemaDelArchivo('notas.docx', 10), 'facturacion.upload.noEsFactura')
ok('el selector ofrece PDF y las tres fotos, sin HEIC',
  ['.pdf', '.jpg', '.jpeg', '.png', '.webp', 'image/jpeg', 'image/png', 'image/webp'].every((t) => ACEPTA_FACTURA.split(',').includes(t))
  && !ACEPTA_FACTURA.toLowerCase().includes('heic'))
ok('la vista previa: foto con <img>, PDF con <iframe>', esFoto('image/jpeg') && esFoto('image/webp') && !esFoto('application/pdf') && !esFoto(null))

console.log('Anular un movimiento')
igual('el día es el de Montevideo (02:30 UTC del 31 sigue siendo el 30 acá)', diaDeMontevideo('2026-12-31T02:30:00+00:00'), '30/12/2026')
igual('sin fecha, nada', diaDeMontevideo(null), '')
igual('una fecha rota, nada', diaDeMontevideo('ayer'), '')
igual('lo que dice un anulado', datosDeLaAnulacion({
  anulado: true, anulado_en: '2026-12-30T15:00:00+00:00', anulado_por: 'Emi Perdomo', anulado_motivo: 'Factura duplicada',
}, 'alguien'), { quien: 'Emi Perdomo', dia: '30/12/2026', motivo: 'Factura duplicada' })
igual('si ya no está la cuenta de quien lo anuló, «alguien»', datosDeLaAnulacion({
  anulado: true, anulado_en: '2026-12-30T15:00:00+00:00', anulado_por: null, anulado_motivo: 'x',
}, 'alguien')?.quien, 'alguien')
igual('uno vigente no dice nada', datosDeLaAnulacion({ anulado: false }, 'alguien'), null)
igual('el motivo va sin espacios de más', motivoParaMandar('  Factura   duplicada \n'), 'Factura duplicada')
igual('sin motivo no se puede', motivoParaMandar('   '), null)
igual('hasta 300 caracteres', motivoParaMandar('x'.repeat(MAX_MOTIVO)), 'x'.repeat(MAX_MOTIVO))
igual('uno más, no', motivoParaMandar('x'.repeat(MAX_MOTIVO + 1)), null)

console.log('El gasto sin factura')
igual('hoy es el de Montevideo: a las 23 de acá (02 UTC del día siguiente) sigue siendo hoy',
  hoyEnMontevideo(new Date('2026-12-31T02:00:00Z')), '2026-12-30')
igual('y a la mañana, el mismo día', hoyEnMontevideo(new Date('2026-12-30T12:00:00Z')), '2026-12-30')
const vacio = gastoVacio('2026-12-30')
igual('arranca en pesos, con la fecha de hoy y sin cuenta', [vacio.moneda, vacio.fecha, vacio.cuentaId], ['UYU', '2026-12-30', null])
igual('vacío: falta la cuenta, el monto y el concepto (la fecha ya está)', faltanEnElGasto(vacio),
  ['facturacion.upload.fieldCuenta', 'facturacion.upload.fieldMonto', 'facturacion.upload.fieldConcepto'])
igual('sin todo eso no se manda', gastoParaMandar(vacio), null)
const completo = { ...vacio, cuentaId: 3, monto: '1500.5', proveedor: '  Imprenta Sur ', concepto: ' Volantes ' }
igual('completo: nada falta', faltanEnElGasto(completo), [])
igual('lo que se manda', gastoParaMandar(completo), {
  cuenta_id: 3, monto: 1500.5, moneda: 'UYU', fecha: '2026-12-30', proveedor_marca: 'Imprenta Sur', concepto: 'Volantes',
})
igual('sin proveedor no se manda el campo', gastoParaMandar({ ...completo, proveedor: '  ' }), {
  cuenta_id: 3, monto: 1500.5, moneda: 'UYU', fecha: '2026-12-30', concepto: 'Volantes',
})
igual('en dólares', gastoParaMandar({ ...completo, moneda: 'USD' })?.moneda, 'USD')
ok('un monto en cero o negativo se avisa', montoNoPositivo('0') && montoNoPositivo('-20') && !montoNoPositivo('') && !montoNoPositivo('10'))
igual('y no se manda', [gastoParaMandar({ ...completo, monto: '0' }), gastoParaMandar({ ...completo, monto: '-5' })], [null, null])
igual('un concepto de espacios falta', faltanEnElGasto({ ...completo, concepto: '   ' }), ['facturacion.upload.fieldConcepto'])
igual('un monto que no es número falta', faltanEnElGasto({ ...completo, monto: 'abc' }), ['facturacion.upload.fieldMonto'])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
