/**
 * Responder y mencionar con @ en los comentarios de la tarjeta
 * (lib/calendario/menciones.ts, 01/12/2026).
 *
 *     npm run test:calendario
 */
import {
  citaCorta, filtrarMencionables, insertarMencion, mencionEnCurso, mencionesDelTexto, partesConMenciones,
  textoAlResponder, type Mencionable,
} from './menciones'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const LISTA: Mencionable[] = [
  { id: 1, nombre: 'Ana' },
  { id: 2, nombre: 'Ana Pérez' },
  { id: 3, nombre: 'Lucía Pérez' },
  { id: 4, nombre: 'Pedro Publicis', empresa: 'Publicis' },
  { id: 5, nombre: 'Valentina' },
]

console.log('Cuándo se abre la lista')
igual('una @ al principio', mencionEnCurso('@', 1), { desde: 0, consulta: '' })
igual('lo escrito después de la @', mencionEnCurso('hola @Luc', 9), { desde: 5, consulta: 'Luc' })
igual('con el apellido a medias', mencionEnCurso('hola @Lucía Pé', 14), { desde: 5, consulta: 'Lucía Pé' })
igual('después de una apertura', mencionEnCurso('(@Pe', 4), { desde: 1, consulta: 'Pe' })
igual('un mail no es una mención', mencionEnCurso('ana@tien', 8), null)
igual('«@ » suelto, no', mencionEnCurso('hola @ y', 8), null)
igual('dos espacios seguidos la cierran', mencionEnCurso('@Ana  hola', 10), null)
igual('otro renglón, no', mencionEnCurso('@Ana\nhola', 9), null)
igual('sin @, no', mencionEnCurso('hola', 4), null)
igual('mira hasta el cursor, no hasta el final', mencionEnCurso('@Ana y más', 4), { desde: 0, consulta: 'Ana' })
igual('demasiado lejos de la @, no', mencionEnCurso(`@${'a'.repeat(60)}`, 61), null)

console.log('Filtrar')
igual('sin nada escrito: los primeros', filtrarMencionables(LISTA, '', 3).map(p => p.id), [1, 2, 3])
igual('sin tildes ni mayúsculas, primero los que empiezan así', filtrarMencionables(LISTA, 'ANA').map(p => p.id), [1, 2])
igual('una palabra del medio (el apellido)', filtrarMencionables(LISTA, 'perez').map(p => p.id), [2, 3])
igual('nombre y apellido a medias', filtrarMencionables(LISTA, 'lucia pe').map(p => p.id), [3])
igual('por la agencia', filtrarMencionables(LISTA, 'publi').map(p => p.id), [4])
igual('nadie', filtrarMencionables(LISTA, 'zzz'), [])
igual('con el nombre entero y un espacio ya no coincide (la lista se cierra)',
  filtrarMencionables(LISTA, 'Lucía Pérez ').map(p => p.id), [])

console.log('Elegir de la lista')
igual('reemplaza lo escrito y deja un espacio',
  insertarMencion('hola @Luc', { desde: 5, consulta: 'Luc' }, 9, 'Lucía Pérez'), { texto: 'hola @Lucía Pérez ', cursor: 18 })
igual('en el medio del texto, sin duplicar el espacio',
  insertarMencion('@Pe ¿lo ves?', { desde: 0, consulta: 'Pe' }, 3, 'Pedro Publicis'),
  { texto: '@Pedro Publicis ¿lo ves?', cursor: 16 })

console.log('A quién se menciona')
igual('los que siguen escritos, en orden',
  mencionesDelTexto('@Pedro Publicis y @Lucía Pérez, ¿lo ven?', LISTA), [4, 3])
igual('el nombre más largo gana («Ana Pérez», no «Ana»)', mencionesDelTexto('@Ana Pérez hola', LISTA), [2])
igual('sin mirar mayúsculas', mencionesDelTexto('@valentina dale', LISTA), [5])
igual('borrado antes de mandar: no', mencionesDelTexto('Lucía Pérez sin arroba', LISTA), [])
igual('un mail no menciona', mencionesDelTexto('escribile a ana@Ana.com', LISTA), [])
igual('pegado a otra letra no es esa persona', mencionesDelTexto('@Valentinas', LISTA), [])
{
  const repetidos: Mencionable[] = [{ id: 7, nombre: 'Juan Gómez' }, { id: 8, nombre: 'Juan Gómez', empresa: 'Publicis' }]
  igual('dos que se llaman igual: el que se eligió', mencionesDelTexto('@Juan Gómez', repetidos, [8]), [8])
  igual('dos que se llaman igual sin elegir: ninguno', mencionesDelTexto('@Juan Gómez', repetidos), [])
}

console.log('Resaltar al mostrar')
igual('la mención aparte',
  partesConMenciones('@Lucía Pérez ¿lo ves?', ['Lucía Pérez']),
  [{ texto: '@Lucía Pérez', mencion: true }, { texto: ' ¿lo ves?', mencion: false }])
igual('dos menciones y texto entre medio',
  partesConMenciones('Hola @Ana y @Pedro Publicis.', ['Pedro Publicis', 'Ana']).map(p => [p.texto, p.mencion]),
  [['Hola ', false], ['@Ana', true], [' y ', false], ['@Pedro Publicis', true], ['.', false]])
igual('una @ que no es de nadie de la tarjeta queda como texto',
  partesConMenciones('@Valentina hola', []), [{ texto: '@Valentina hola', mencion: false }])
igual('vacío', partesConMenciones('', ['Ana']), [{ texto: '', mencion: false }])

console.log('Responder')
igual('arranca con la mención', textoAlResponder('', 'Lucía Pérez'), '@Lucía Pérez ')
igual('delante de lo que ya había', textoAlResponder('  ya lo vi', 'Lucía Pérez'), '@Lucía Pérez ya lo vi')
igual('si ya estaba mencionada, igual', textoAlResponder('@Lucía Pérez dale', 'Lucía Pérez'), '@Lucía Pérez dale')
igual('sin nombre (no se ve con nombre): sin mención', textoAlResponder('', null), '')
igual('la cita del original, en un renglón', citaCorta('¿Y el\n\nlegal?  '), '¿Y el legal?')
igual('la cita larga se corta', citaCorta('x'.repeat(200), 20), `${'x'.repeat(19)}…`)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
