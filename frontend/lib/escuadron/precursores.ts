// ---------------------------------------------------------------------------
// El cuadro de honor de la oficina (Ivan, 15/12/2026: «hagamos un cuadro en
// honor a los agentes precursores… cuadritos para cada uno de los que ya no
// están, clickeables, que los muestre animados como de costumbre»).
//
// Doña Tina, Tinín, DogTi y CatTi fueron los primeros agentes de Core Tienda.
// El 15/12/2026 sus tareas las heredaron Valentina, Lucía y Ramiro, del
// Escuadrón Lechuza (backend/app/services/agentes.py). Los números son los de
// ai_usage_logs hasta ese día: cuánto trabajó cada uno.
// ---------------------------------------------------------------------------

export type ClaveDePrecursor = 'dona_tina' | 'tinin' | 'dogti' | 'catti'

export interface Precursor {
  clave: ClaveDePrecursor
  nombre: string
  /** Lo que era, en pocas palabras (como se lo conocía). */
  apodo: string
  /** Lo que hacía, en una frase. */
  queHacia: string
  /** Su primer y su último día de trabajo (AAAA-MM-DD). */
  desde: string
  hasta: string
  /** Cuántas veces trabajó (pedidos a la IA registrados) y en qué. */
  veces: number
  enQue: string
  /** Quién sigue con lo suyo, y dónde. */
  heredo: { clave: 'valentina' | 'lucia' | 'ramiro'; nombre: string; donde: string }
}

export const PRECURSORES: readonly Precursor[] = [
  {
    clave: 'dona_tina', nombre: 'Doña Tina', apodo: 'la experta en precios',
    queHacia: 'Buscaba los precios de la competencia, filtraba lo que no era, comparaba con Tienda Inglesa y decidía qué productos eran gemelos.',
    desde: '2026-07-10', hasta: '2026-12-15', veces: 10094, enQue: 'consultas de precios',
    heredo: { clave: 'valentina', nombre: 'Valentina', donde: 'Precios' },
  },
  {
    clave: 'tinin', nombre: 'Tinín', apodo: 'el más chico de la familia',
    queHacia: 'Escribía las descripciones de los carteles de precio y ordenaba los Excel del Convertidor.',
    desde: '2026-07-17', hasta: '2026-12-15', veces: 1157, enQue: 'descripciones y columnas',
    heredo: { clave: 'lucia', nombre: 'Lucía', donde: 'Cenefas y el Convertidor' },
  },
  {
    clave: 'dogti', nombre: 'DogTi', apodo: 'el perro de la familia',
    queHacia: 'Leía las facturas en PDF y olfateaba los gastos raros del presupuesto.',
    desde: '2026-08-11', hasta: '2026-12-15', veces: 12, enQue: 'facturas leídas',
    heredo: { clave: 'valentina', nombre: 'Valentina', donde: 'Finanzas' },
  },
  {
    clave: 'catti', nombre: 'CatTi', apodo: 'la gata de la familia',
    queHacia: 'Revisaba las placas de redes sociales contra el mailing, letra por letra, sin que se le escapara una coma.',
    desde: '2026-09-21', hasta: '2026-12-15', veces: 432, enQue: 'placas revisadas',
    heredo: { clave: 'ramiro', nombre: 'Ramiro', donde: 'la validación de Redes Sociales' },
  },
]

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

/** «2026-07-10» → «julio de 2026». Pura. */
export function mesDicho(iso: string): string {
  const m = /^(\d{4})-(\d{2})/.exec(iso)
  if (!m) return ''
  return `${MESES[Number(m[2]) - 1]} de ${m[1]}`
}

/** «De julio a diciembre de 2026» (o «De julio de 2025 a diciembre de 2026»). Pura. */
export function periodoDicho(desde: string, hasta: string): string {
  const a = mesDicho(desde)
  const b = mesDicho(hasta)
  if (!a || !b) return ''
  if (desde.slice(0, 4) === hasta.slice(0, 4)) {
    const mesA = a.split(' de ')[0]
    return mesA === b.split(' de ')[0] ? `En ${b}` : `De ${mesA} a ${b}`
  }
  return `De ${a} a ${b}`
}

/** «10.094 consultas de precios»: como se escriben los números en Uruguay. Pura. */
export function vecesDicho(p: Pick<Precursor, 'veces' | 'enQue'>): string {
  return `${p.veces.toLocaleString('es-UY')} ${p.enQue}`
}
