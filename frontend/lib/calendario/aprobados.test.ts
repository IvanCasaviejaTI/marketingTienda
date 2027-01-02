/**
 * Lo aprobado, al Drive (lib/calendario/aprobados.ts, 01/01/2027): qué
 * originales viajan al entregar y lo que dice «Ver lo aprobado en el Drive».
 *
 *     npm run test:calendario
 */
import {
  MAX_BYTES_DEL_ENVIO, MAX_BYTES_ORIGINAL, avisoDeOriginales, botonDeLoAprobado, originalesQueViajan, sigueGuardando,
  type EstadoDeLoAprobado,
} from './aprobados'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const MB = 1024 * 1024
/** Un original de mentira: solo importa lo que pesa. */
const de = (bytes: number) => ({ size: bytes } as Blob)

console.log('\nqué originales viajan')
igual('una suelta chica, sí', originalesQueViajan([{ original: de(3 * MB) }], 0), [true])
igual('lo que salió del ZIP, no (el ZIP es su original)', originalesQueViajan([{ original: de(MB), deZip: 4 }], 0), [false])
igual('sin original (un borrador de antes), no', originalesQueViajan([{}, { original: null }], 0), [false, false])
igual('justo 25 MB, sí; uno más, no',
  originalesQueViajan([{ original: de(MAX_BYTES_ORIGINAL) }, { original: de(MAX_BYTES_ORIGINAL + 1) }], 0), [true, false])
igual('mientras entren en el envío (en orden; el chico de después entra)',
  originalesQueViajan([{ original: de(20 * MB) }, { original: de(20 * MB) }, { original: de(20 * MB) }, { original: de(5 * MB) }],
    MAX_BYTES_DEL_ENVIO - 45 * MB),
  [true, true, false, true])
igual('con un ZIP de 40 MB queda menos lugar',
  originalesQueViajan([{ original: de(24 * MB) }, { original: de(24 * MB) }, { original: de(24 * MB) }], 40 * MB),
  [true, true, false])
igual('un envío que ya no tiene lugar: ninguno', originalesQueViajan([{ original: de(1) }], MAX_BYTES_DEL_ENVIO), [false])
igual('vacío, no', originalesQueViajan([{ original: de(0) }], 0), [false])

console.log('\nlo que se dice antes de mandar')
igual('van todos: nada', avisoDeOriginales([{ original: de(1) }, { deZip: 0 }], [true, false]), null)
igual('una sin el original',
  avisoDeOriginales([{ original: de(30 * MB) }], [false]),
  'Una imagen va sin el original (pesa más de 25 MB o no entra en el envío): si se aprueba, Tienda te la va a pedir.')
igual('dos sin el original',
  avisoDeOriginales([{ original: de(30 * MB) }, { original: de(30 * MB) }, { deZip: 1 }], [false, false, false]),
  '2 imágenes van sin el original (pesan más de 25 MB o no entran en el envío): si se aprueban, Tienda te las va a pedir.')

console.log('\n«Ver lo aprobado en el Drive»')
const vacio = { archivados: 0, pendientes: 0, fallidos: 0, sinOriginal: [] as string[] }
const estado = (cambios: Partial<EstadoDeLoAprobado> = {}): EstadoDeLoAprobado => ({
  link: 'https://drive.google.com/drive/folders/abc', carpeta: 'Ciberlunes 2026', ...vacio, ...cambios,
})
igual('sin respuesta: nada', botonDeLoAprobado(null), null)
igual('nada aprobado todavía: no se muestra', botonDeLoAprobado(estado({ link: null })), null)
igual('12 archivos', botonDeLoAprobado(estado({ archivados: 12 })),
  { link: 'https://drive.google.com/drive/folders/abc', carpeta: 'Ciberlunes 2026', detalle: ['12 archivos'], atencion: false })
igual('1 archivo, en singular', botonDeLoAprobado(estado({ archivados: 1 }))?.detalle, ['1 archivo'])
igual('guardándose (todavía sin carpeta: sin link)', botonDeLoAprobado(estado({ link: null, pendientes: 2 })),
  { link: null, carpeta: 'Ciberlunes 2026', detalle: ['Guardando 2 en el Drive…'], atencion: false })
igual('sin el original y lo que falló piden hacer algo',
  botonDeLoAprobado(estado({ archivados: 3, fallidos: 1, sinOriginal: ['BANNER-CHECKOUT_X.jpg'] })),
  {
    link: 'https://drive.google.com/drive/folders/abc', carpeta: 'Ciberlunes 2026',
    detalle: ['3 archivos', '1 no se pudo guardar: avisale a quien administra', '1 sin el original: pedíselo a la agencia'],
    atencion: true,
  })
igual('dos que fallaron, en plural', botonDeLoAprobado(estado({ fallidos: 2 }))?.detalle,
  ['2 no se pudieron guardar: avisale a quien administra'])
igual('en la tarjeta: lo de ella', botonDeLoAprobado(estado({ archivados: 12, tarea: { ...vacio, archivados: 3 } }), true)?.detalle,
  ['3 archivos de esta tarjeta'])
igual('en la tarjeta sin nada suyo: no se muestra (aunque la acción tenga)',
  botonDeLoAprobado(estado({ archivados: 12, tarea: vacio }), true), null)
igual('en la tarjeta, una respuesta sin `tarea`: no se muestra', botonDeLoAprobado(estado({ archivados: 12 }), true), null)

console.log('\nsi se vuelve a preguntar')
igual('guardándose, sí', sigueGuardando(estado({ pendientes: 1 })), true)
igual('todo guardado, no', sigueGuardando(estado({ archivados: 4 })), false)
igual('en la tarjeta, lo de ella', sigueGuardando(estado({ pendientes: 3, tarea: vacio }), true), false)
igual('sin respuesta, no', sigueGuardando(undefined), false)

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ntodo bien')
