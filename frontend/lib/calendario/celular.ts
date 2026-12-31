// ---------------------------------------------------------------------------
// El calendario en el celular (H-051, rediseño con el OK de Ivan del
// 30/12/2026): «mirar el mes entre dos reuniones». Lo que tiene lógica, puro
// y sin React, para poder probarlo (celular.test.ts). La notebook no usa nada
// de esto: queda como estaba.
// ---------------------------------------------------------------------------

/** Debajo de 768 px es el celular (el `md` de Tailwind). */
export const CONSULTA_CELULAR = '(max-width: 767px)'

/** Dónde se guarda, en el navegador, la vista que eligió la persona en el celular. */
export const CLAVE_VISTA_CELULAR = 'calendario-vista-celular'
/** Y si quiere ver su agenda (Outlook o Google) arriba del calendario. */
export const CLAVE_AGENDA_CELULAR = 'calendario-agenda-celular'

/** Las vistas del calendario (la misma lista que `Vista` en store.ts). */
export type VistaDelCalendario = 'tiempo' | 'lista' | 'equipo'

/**
 * Con qué vista abre el calendario en el celular. La primera vez, la Lista:
 * es la que se lee bien en una pantalla angosta (el mes en una rejilla
 * necesita ancho). Después, la última que eligió la persona en el celular.
 * «Equipo» solo si todavía reparte tareas.
 */
export function vistaDelCelular(guardada: unknown, gestionaTareas: boolean): VistaDelCalendario {
  if (guardada === 'tiempo' || guardada === 'lista') return guardada
  if (guardada === 'equipo' && gestionaTareas) return 'equipo'
  return 'lista'
}

/** Lo mínimo de localStorage que hace falta (en las pruebas, un objeto cualquiera). */
type Almacen = { getItem(clave: string): string | null; setItem(clave: string, valor: string): void }

function almacenDelNavegador(): Almacen | null {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    // Con los datos del sitio bloqueados, solo nombrar localStorage ya falla.
    return null
  }
}

/** Lo guardado con esa clave, o null si no hay o no se puede leer (ventana privada, bloqueado). */
export function leerGuardado(clave: string, almacen: Almacen | null = almacenDelNavegador()): string | null {
  try {
    return almacen?.getItem(clave) ?? null
  } catch {
    return null
  }
}

/** Guarda sin romper nada si no se puede: es una comodidad, no un dato. */
export function guardar(clave: string, valor: string, almacen: Almacen | null = almacenDelNavegador()): void {
  try {
    almacen?.setItem(clave, valor)
  } catch {
    // Sin lugar o bloqueado: la próxima vez abre con lo de siempre.
  }
}

/**
 * Si algo que se desliza de costado tiene más para ver a cada lado: es lo
 * que prende la flechita y el desvanecido de ese lado (los filtros, el mes).
 * `margen` deja de lado el medio píxel que queda al llegar a la punta.
 */
export function bordesDelScroll(
  scrollLeft: number, anchoVisible: number, anchoTotal: number, margen = 4,
): { izquierda: boolean; derecha: boolean } {
  if (anchoTotal <= anchoVisible + margen) return { izquierda: false, derecha: false }
  return {
    izquierda: scrollLeft > margen,
    derecha: scrollLeft + anchoVisible < anchoTotal - margen,
  }
}

/**
 * Cuánto bajar lo que se desliza para que algo que apareció abajo (el aviso
 * debajo de una casilla) quede arriba de lo que tapa el borde de abajo (la
 * barra del teléfono o el teclado), con `aire` de margen. Si ya se ve, 0. Lo
 * justo y nunca tanto como para que se vaya su borde de arriba. Pura: todo en
 * píxeles de la ventana (getBoundingClientRect).
 */
export function corrimientoParaVer(
  arriba: number, abajo: number, bordeDeArriba: number, bordeDeAbajo: number, aire = 12,
): number {
  const falta = abajo + aire - bordeDeAbajo
  if (falta <= 0) return 0
  return Math.max(0, Math.min(falta, arriba - bordeDeArriba - aire))
}

/**
 * El ancho de un día en el celular, según el lugar que queda para los días
 * (el ancho de la sección menos la columna de categorías): una semana entera
 * a la vista. Ni menos de 32 px (no se leería) ni más de 48 (en una pantalla
 * un poco más ancha, más días y no días más gordos).
 */
export function zoomDelCelular(anchoParaLosDias: number): number {
  return Math.min(48, Math.max(32, Math.floor(anchoParaLosDias / 7)))
}

/**
 * Hasta dónde se ensancha un día del celular por los nombres de las acciones
 * (ver zoomParaNombres en rejilla.ts), a partir de su ancho de semana:
 * - `tope`: para que un nombre entre en un renglón, hasta cinco días a la
 *   vista; pasado eso, el nombre baja de renglón;
 * - `techo`: ni la palabra más larga lo ensancha más que tres días a la vista.
 * Antes un nombre largo de un día dejaba dos días a la vista (H-177, H-051).
 */
export function topesDelCelular(base: number): { tope: number; techo: number } {
  return { tope: Math.floor((base * 7) / 5), techo: Math.floor((base * 7) / 3) }
}

// ---------------------------------------------------------------------------
// La lista del celular, por día
// ---------------------------------------------------------------------------

const DIAS_SEMANA = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'setiembre', 'octubre', 'noviembre', 'diciembre']

/** 'jueves 31 de diciembre'. El día de la semana sale de la fecha, sin zona horaria. */
export function diaConNombre(iso: string): string {
  const [a, m, d] = iso.split('-').map(Number)
  const semana = new Date(Date.UTC(a, m - 1, d)).getUTCDay()
  return `${DIAS_SEMANA[semana]} ${d} de ${MESES[m - 1]}`
}

const aUTC = (iso: string) => { const [a, m, d] = iso.split('-').map(Number); return Date.UTC(a, m - 1, d) }
/** Días de `desde` a `hasta` (1 si es el día siguiente). */
const diasDe = (desde: string, hasta: string) => Math.round((aUTC(hasta) - aUTC(desde)) / 86_400_000)

const mayuscula = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

export type GrupoDelDia<T> = {
  /** 'hoy', 'paso' o la fecha en que arrancan ('2026-12-31'). */
  id: string
  tono: 'hoy' | 'viene' | 'paso'
  titulo: string
  bajada: string
  barras: T[]
}

/**
 * La lista del celular como una agenda: primero lo que está en curso hoy,
 * después lo que viene, un grupo por cada día en que arranca algo («Mañana»,
 * «Lunes 4 de enero»), y al final lo que ya terminó. Cada grupo en orden de
 * fecha y de nombre; lo terminado, lo más reciente primero.
 */
export function agendaPorDia<T extends { desde: string; hasta: string; nombre: string }>(
  barras: T[], hoy: string,
): GrupoDelDia<T>[] {
  const porFecha = (a: T, b: T) => a.desde.localeCompare(b.desde) || a.nombre.localeCompare(b.nombre)
  const grupos: GrupoDelDia<T>[] = []

  const enCurso = barras.filter(b => b.desde <= hoy && b.hasta >= hoy).sort(porFecha)
  if (enCurso.length) grupos.push({ id: 'hoy', tono: 'hoy', titulo: 'Hoy', bajada: diaConNombre(hoy), barras: enCurso })

  const proximas = barras.filter(b => b.desde > hoy).sort(porFecha)
  for (const b of proximas) {
    const ultimo = grupos[grupos.length - 1]
    if (ultimo && ultimo.id === b.desde) { ultimo.barras.push(b); continue }
    const faltan = diasDe(hoy, b.desde)
    grupos.push({
      id: b.desde,
      tono: 'viene',
      titulo: faltan === 1 ? 'Mañana' : mayuscula(diaConNombre(b.desde)),
      bajada: faltan === 1 ? diaConNombre(b.desde) : `En ${faltan} días`,
      barras: [b],
    })
  }

  const pasadas = barras.filter(b => b.hasta < hoy).sort((a, b) => b.hasta.localeCompare(a.hasta) || a.nombre.localeCompare(b.nombre))
  if (pasadas.length) grupos.push({ id: 'paso', tono: 'paso', titulo: 'Ya terminaron', bajada: 'De este mes', barras: pasadas })

  return grupos
}
