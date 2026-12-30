/**
 * Pruebas del zoom y las medidas de la rejilla.
 *
 * La primera es la que importa: el bug era que las columnas se declaraban
 * `minmax(${zoom}px, 1fr)`. El `1fr` las estira para llenar el contenedor, así
 * que el zoom solo funcionaba de un lado — al alejar, la rejilla se veía
 * idéntica porque el `1fr` repartía igual todo el ancho disponible.
 */
import {
  ANCHO_DIA_MAXIMO, ANCHO_ETIQUETA, ZOOMS, ZOOM_MAX, ZOOM_MIN, ZOOM_POR_DEFECTO,
  abarcaDia, anchoDias, anchoTotal, columnasDe, diaMarcadoEn, limitarZoom, porcentajeZoom,
  renglonesVisibles, sePuedeAcercar, sePuedeAlejar, siguienteZoom, zoomParaAncho, zoomParaNombres,
} from './rejilla'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

console.log('\ncolumnas: ancho fijo, nunca 1fr')
igual('30 días al zoom natural', columnasDe(30, 38), 'repeat(30, 38px)')
ok('no queda ni un fr', ZOOMS.every(z => !columnasDe(31, z).includes('fr')))
ok('no queda ningún minmax', ZOOMS.every(z => !columnasDe(31, z).includes('minmax')))

console.log('\ncada paso de zoom tiene que cambiar el ancho de verdad')
const anchos = ZOOMS.map(z => anchoDias(30, z))
igual('cada nivel da un ancho distinto', new Set(anchos).size, ZOOMS.length)
ok('y siempre crecen', anchos.every((a, i) => i === 0 || a > anchos[i - 1]), anchos.join(' '))
// El bug viejo: en una pantalla de 1920 el contenedor daba ~1536px para 30 días,
// o sea 51px por columna, y todo zoom por debajo de eso se veía igual.
const anchoViejo = 1536
const comoSeVeiaAntes = ZOOMS.map(z => Math.max(anchoDias(30, z), anchoViejo))
// Con el bug, todos los niveles de menos de 51px por día daban el mismo ancho
// (con los 7 niveles de entonces, 5 se veían idénticos).
const porEncima = ZOOMS.filter(z => anchoDias(30, z) > anchoViejo).length
ok('antes, todos los niveles angostos se veían idénticos',
  new Set(comoSeVeiaAntes).size === porEncima + 1, `antes daban ${new Set(comoSeVeiaAntes).size} anchos distintos`)

console.log('\nancho total')
igual('etiquetas + días', anchoTotal(30, 38), ANCHO_ETIQUETA + 30 * 38)
igual('mes de 31', anchoTotal(31, 20), ANCHO_ETIQUETA + 620)

console.log('\npasos de zoom')
igual('desde el natural, acercar', siguienteZoom(38, 1), 48)
igual('desde el natural, alejar', siguienteZoom(38, -1), 32)
igual('no se pasa del máximo', siguienteZoom(ZOOM_MAX, 1), ZOOM_MAX)
igual('no se pasa del mínimo', siguienteZoom(ZOOM_MIN, -1), ZOOM_MIN)
// Después de "ajustar al ancho" el zoom queda en un número que no está en la lista
igual('desde 41 (fuera de la lista), acercar da 48', siguienteZoom(41, 1), 48)
igual('desde 41, alejar da 38', siguienteZoom(41, -1), 38)
igual('desde 35, acercar da 38', siguienteZoom(35, 1), 38)
igual('desde 35, alejar da 32', siguienteZoom(35, -1), 32)
ok('alejar siempre achica', [20, 21, 35, 41, 55, 76, 90].every(z => siguienteZoom(z, -1) < z || z <= ZOOM_MIN))
ok('acercar siempre agranda', [10, 20, 35, 41, 55, 60].every(z => siguienteZoom(z, 1) > z))

console.log('\nbotones habilitados')
ok('en el máximo no se puede acercar', !sePuedeAcercar(ZOOM_MAX))
ok('en el mínimo no se puede alejar', !sePuedeAlejar(ZOOM_MIN))
ok('en el natural se puede para los dos lados', sePuedeAcercar(38) && sePuedeAlejar(38))

console.log('\najustar al ancho')
// caja de 1536px, 30 días: (1536 - 232) / 30 = 43.46 -> 43
igual('pantalla ancha, 30 días', zoomParaAncho(1536, 30), 43)
ok('y con eso entra sin scroll', anchoTotal(30, zoomParaAncho(1536, 30)) <= 1536,
  `da ${anchoTotal(30, zoomParaAncho(1536, 30))} contra 1536`)
// notebook 1366: caja util ~1302
igual('notebook de 1366, 31 días', zoomParaAncho(1302, 31), 34)
ok('entra sin scroll', anchoTotal(31, zoomParaAncho(1302, 31)) <= 1302)
ok('en pantalla chica cae al mínimo, no a negativo', zoomParaAncho(400, 31) === ZOOM_MIN)
ok('en pantalla enorme no se pasa del máximo', zoomParaAncho(5000, 28) === ZOOM_MAX)
ok('nunca devuelve algo fuera de rango',
  [300, 800, 1302, 1536, 1800, 4000].every(a => {
    const z = zoomParaAncho(a, 31)
    return z >= ZOOM_MIN && z <= ZOOM_MAX
  }))

console.log('\nrenglones vacíos: no ocupan lugar')
igual('los vacíos del medio se saltean y cada uno conserva su carril',
  renglonesVisibles([['a'], [], ['b', 'c'], []]),
  [{ fila: ['a'], carril: 0 }, { fila: ['b', 'c'], carril: 2 }])
igual('si están todos vacíos queda uno, para poder cargar',
  renglonesVisibles([[], [], []]), [{ fila: [], carril: 0 }])
igual('una categoría sin nada tiene su renglón', renglonesVisibles([[]]), [{ fila: [], carril: 0 }])
igual('sin renglones, igual queda uno', renglonesVisibles([]), [{ fila: [], carril: 0 }])
igual('si no hay vacíos no cambia nada',
  renglonesVisibles([['a'], ['b']]), [{ fila: ['a'], carril: 0 }, { fila: ['b'], carril: 1 }])

console.log('\nel día marcado, en el mes que se mira')
igual('del mes que se mira, su número', diaMarcadoEn('2026-11', '2026-11-14'), 14)
igual('el primero', diaMarcadoEn('2026-11', '2026-11-01'), 1)
igual('de otro mes, nada', diaMarcadoEn('2026-12', '2026-11-14'), null)
igual('del mismo mes de otro año, nada', diaMarcadoEn('2027-11', '2026-11-14'), null)
igual('sin marca, nada', diaMarcadoEn('2026-11', null), null)
igual('una fecha rota, nada', diaMarcadoEn('2026-11', '2026-11-xx'), null)

console.log('\nsolo se resalta la acción que incluye hoy')
ok('una acción que cruza hoy', abarcaDia(4, 8, 6))
ok('una acción que termina antes de hoy', !abarcaDia(1, 5, 6))
ok('una acción que empieza después de hoy', !abarcaDia(7, 9, 6))
ok('sin hoy en el mes, no se resalta ninguna', !abarcaDia(1, 31, null))

console.log('\nel nombre entero de cada acción (06/12/2026)')
igual('sin acciones queda el zoom de la persona', zoomParaNombres([], 38), 38)
igual('nombres que ya entran no cambian el zoom', zoomParaNombres([{ ancho: 60, palabra: 40, dias: 3 }], 38), 38)
igual('una acción de un día ensancha los días hasta que su nombre entra', zoomParaNombres([{ ancho: 100, palabra: 60, dias: 1 }], 38), 100)
igual('una de varios días reparte su nombre entre sus días', zoomParaNombres([{ ancho: 150, palabra: 60, dias: 3 }], 38), 50)
igual('manda la más apretada', zoomParaNombres([{ ancho: 150, palabra: 60, dias: 3 }, { ancho: 90, palabra: 50, dias: 1 }, { ancho: 400, palabra: 70, dias: 10 }], 38), 90)
igual('pasado el tope, el nombre va en dos renglones', zoomParaNombres([{ ancho: 300, palabra: 80, dias: 1 }], 38), ANCHO_DIA_MAXIMO)
igual('pero la palabra más larga entra entera', zoomParaNombres([{ ancho: 300, palabra: 150, dias: 1 }], 38), 150)
igual('el zoom de la persona, si es más grande, gana', zoomParaNombres([{ ancho: 90, palabra: 50, dias: 1 }], 120), 120)
// H-177 (21/12/2026): con «−» ×3 Comercial quedaba en 79 px por día y Envíos
// y Retail Media en 26. Si la persona eligió su zoom, manda ese en los tres.
{
  const ciberlunes = [{ ancho: 170, palabra: 90, dias: 2 }] // «Ciberlunes de diciembre», 2 días
  igual('con zoom elegido, el de la persona aunque el nombre no entre', zoomParaNombres(ciberlunes, 26, ANCHO_DIA_MAXIMO, true), 26)
  igual('y el mismo en una sección sin acciones', zoomParaNombres([], 26, ANCHO_DIA_MAXIMO, true), 26)
  igual('sin elegir, se ensancha como el 06/12', zoomParaNombres(ciberlunes, 26), 85)
}
// H-051 (30/12/2026): en el celular, un nombre largo de un día dejaba dos días
// a la vista. Con el techo del celular, ni su palabra más larga pasa de ahí.
{
  const unDia = [{ ancho: 300, palabra: 150, dias: 1 }]
  igual('con techo, la palabra larga no lo pasa', zoomParaNombres(unDia, 40, 56, false, 93), 93)
  igual('el tope del celular: el nombre baja de renglón', zoomParaNombres([{ ancho: 300, palabra: 50, dias: 1 }], 40, 56, false, 93), 56)
  igual('el techo nunca baja de la base', zoomParaNombres(unDia, 40, 56, false, 20), 40)
  igual('con zoom elegido, el techo no cuenta', zoomParaNombres(unDia, 26, 56, true, 93), 26)
  igual('sin techo, como siempre', zoomParaNombres(unDia, 40, 56), 150)
}

console.log('\nlímites y porcentaje')
igual('recorta por abajo', limitarZoom(5), ZOOM_MIN)
igual('recorta por arriba', limitarZoom(999), ZOOM_MAX)
igual('redondea', limitarZoom(38.7), 39)
igual('el natural es 100%', porcentajeZoom(ZOOM_POR_DEFECTO), 100)
igual('el doble es 200%', porcentajeZoom(76), 200)
igual('el mínimo', porcentajeZoom(20), 53)

console.log(`\n${fallos === 0 ? 'TODO OK' : fallos + ' FALLAS'}\n`)
process.exit(fallos === 0 ? 0 : 1)
