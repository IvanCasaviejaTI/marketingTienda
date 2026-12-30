/**
 * La salud de la plataforma (22/12/2026): lo que muestra el panel de la oficina (/escuadron#salud). Ivan: «tienen que
 * probar toda la app… y tener la seguridad de qué anda y qué no anda». El servidor (GET /escuadron/salud) trae cada
 * función del mapa de pruebas con su último resultado en producción y en la copia, y el «actual» (el que cuenta: el de
 * producción si no anda o si está al día; si no, el más nuevo de los dos). Acá se decide qué se muestra: hace cuánto se
 * probó (en hora de Montevideo), lo que no anda primero (las críticas arriba), cada área con su peor estado, los
 * filtros, la línea de la última prueba de la mañana y si se puede decir que «todo anda» (solo si hoy se probó algo en
 * producción: sin pruebas, nunca).
 *
 * Ordenado (29/12/2026). Ivan: «esto está horrendo, ¿por qué están así las alertas?… ordenalo». Arriba decía «4 no
 * andan» y la lista roja mostraba una sola: el número cuenta el estado «actual» de cada función (el del servidor, que
 * toma lo que vio el Escuadrón en la copia cuando en producción no se probó o «no se pudo»), pero la lista miraba solo
 * lo que falló en producción, y las otras tres caían en «Lo que encontró el Escuadrón en la copia». Ahora el número, la
 * lista y los chips de cada área salen de la misma cuenta (`contar`, `loQueNoAnda`, `porArea`): coinciden siempre. Lo
 * de la copia que no cuenta como «no anda» (producción lo vio andar después, o es viejo) queda como aviso aparte.
 *
 * En ventanas (29/12/2026). Ivan: «está ordenado, está más lindo, pero debería ser modales que se abren por encima, no
 * algo que genere scroll». Nada se despliega en la página: cada área es una tarjetita (`estadosConCuenta` da sus chips)
 * y su detalle se abre en una ventana (`grupoDeArea`), igual que cada falla y los avisos de la copia.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */

export type EstadoDeSalud = 'anda' | 'no_anda' | 'no_se_pudo'
/** «vencida»: anduvo, pero hace demasiado que no se prueba (no cuenta como que anda). */
export type EstadoMostrado = EstadoDeSalud | 'vencida' | 'nunca'
export type Critica = 'alta' | 'media' | 'baja'

export interface ResultadoDeSalud {
  estado: EstadoDeSalud
  desde_at: string | null
  probado_at: string | null
  ms: number | null
  avisos: string[]
  error: string | null
  detalle: string | null
  evidencia: boolean
  url: string | null
  origen: string
  quien: string | null
  fallas_seguidas: number
  ultima_vez_anduvo_at: string | null
  vencida: boolean
  historial: { at: string; estado: EstadoDeSalud; ms: number | null }[]
}

export interface FuncionDeSalud {
  clave: string
  area: string
  nombre: string
  ruta: string | null
  tipo: string
  critica: Critica
  usa_ia: boolean
  donde: string
  /** Cada cuánto se prueba en producción: todos los días o una vez por semana (la IA del día, la noche de su área). */
  frecuencia: 'diaria' | 'semanal'
  produccion: ResultadoDeSalud | null
  copia: ResultadoDeSalud | null
  /** El resultado que cuenta, y de qué entorno. */
  actual: { entorno: 'produccion' | 'copia'; estado: EstadoDeSalud; vencida: boolean; probado_at: string | null } | null
}

export interface CorridaDeSalud {
  id: string
  origen: string
  entorno: string
  empezo_at: string
  termino_at: string | null
  commit: string | null
  andan: number
  no_andan: number
  no_se_pudo: number
  costo_ia_usd: number | null
  notas: string | null
  quien: string | null
}

export interface AreaDeSalud {
  clave: string
  nombre: string
  noche: string
  peor: EstadoMostrado
  anda: number
  no_anda: number
  no_se_pudo: number
  vencida: number
  nunca: number
}

export interface SaludDeLaPlataforma {
  ahora: string
  corridas: Record<string, CorridaDeSalud | undefined>
  falta_la_de_la_manana: boolean
  resumen: {
    anda: number
    no_anda: number
    no_se_pudo: number
    nunca: number
    vencidas: number
    total: number
    /** Cuántas funciones se probaron en producción en las últimas 26 horas. */
    probadas_en_produccion_hoy: number
    cobertura_7_dias: { probadas: number; total: number }
  }
  areas: AreaDeSalud[]
  funciones: FuncionDeSalud[]
}

export type FiltroDeSalud = 'todo' | 'no_anda' | 'criticas' | 'sin_probar'

const ZONA = 'America/Montevideo'

/** El estado que se muestra de una función: el actual («vencida» si anduvo hace mucho); sin nada, «nunca». Pura. */
export function estadoDe(f: FuncionDeSalud): EstadoMostrado {
  const a = f.actual
  if (!a) return 'nunca'
  return a.estado === 'anda' && a.vencida ? 'vencida' : a.estado
}

/** El resultado entero del que sale el estado (para el error, los avisos y el detalle). Pura. */
export function resultadoDe(f: FuncionDeSalud): ResultadoDeSalud | null {
  if (f.actual?.entorno === 'copia') return f.copia
  return f.produccion ?? f.copia
}

export type LoQueSePuedeDecir = 'hay_fallas' | 'todo_anda' | 'nada_probado'

/**
 * Qué se puede decir arriba de «Lo que no anda»: que hay fallas, que todo lo probado anda o que hoy no se probó nada en
 * producción (la cuenta todavía no está, el login falló, la prueba no corrió). «Todo anda» sin haber probado nada
 * sería mentir. Pura.
 */
export function loQueSePuedeDecir(panel: SaludDeLaPlataforma): LoQueSePuedeDecir {
  if (loQueNoAnda(panel.funciones).length > 0) return 'hay_fallas'
  return panel.resumen.probadas_en_produccion_hoy > 0 ? 'todo_anda' : 'nada_probado'
}

/** Hace cuánto, en la unidad que se lee mejor: minutos (hasta 1 hora), horas (hasta 2 días) o días. Pura. */
export function haceCuanto(iso: string | null | undefined, ahora: Date): { unidad: 'minutos' | 'horas' | 'dias'; n: number } | null {
  if (!iso) return null
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return null
  const min = Math.max(0, Math.round((ahora.getTime() - t) / 60_000))
  if (min < 60) return { unidad: 'minutos', n: min }
  const horas = Math.round(min / 60)
  if (horas < 48) return { unidad: 'horas', n: horas }
  return { unidad: 'dias', n: Math.round(horas / 24) }
}

function partesEnMontevideo(fecha: Date): { dia: string; hora: string } {
  const dia = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' }).format(fecha)
  const hora = new Intl.DateTimeFormat('es-UY', { timeZone: ZONA, hour: '2-digit', minute: '2-digit', hour12: false }).format(fecha)
  return { dia, hora }
}

/** «hoy 6:52», «ayer 6:48» o «19/12 6:40», en hora de Montevideo. Pura. */
export function cuandoCorto(iso: string | null | undefined, ahora: Date): { cuando: 'hoy' | 'ayer' | 'fecha'; fecha: string; hora: string } | null {
  if (!iso) return null
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return null
  const { dia, hora } = partesEnMontevideo(t)
  const hoy = partesEnMontevideo(ahora).dia
  const ayer = partesEnMontevideo(new Date(ahora.getTime() - 86_400_000)).dia
  const [, mes, d] = dia.split('-')
  return { cuando: dia === hoy ? 'hoy' : dia === ayer ? 'ayer' : 'fecha', fecha: `${d}/${mes}`, hora: hora.replace(/^0(\d):/, '$1:') }
}

/** Cuánto tardó una corrida, en minutos (redondeado, al menos 1), o null si no terminó. Pura. */
export function minutosDe(c: CorridaDeSalud | undefined | null): number | null {
  if (!c?.termino_at) return null
  const ms = Date.parse(c.termino_at) - Date.parse(c.empezo_at)
  if (Number.isNaN(ms)) return null
  return Math.max(1, Math.round(ms / 60_000))
}

/** Los primeros 7 caracteres del commit (o null). Pura. */
export function versionCorta(commit: string | null | undefined): string | null {
  if (!commit || commit === 'dev') return commit ?? null
  return commit.slice(0, 7)
}

const ORDEN_CRITICA: Record<Critica, number> = { alta: 0, media: 1, baja: 2 }

export type CuentasDeSalud = Record<EstadoMostrado, number>

/** Cuántas funciones hay en cada estado mostrado (el mismo `estadoDe` que la lista y las áreas: coinciden). Pura. */
export function contar(funciones: FuncionDeSalud[]): CuentasDeSalud {
  const c: CuentasDeSalud = { anda: 0, no_anda: 0, no_se_pudo: 0, vencida: 0, nunca: 0 }
  for (const f of funciones) c[estadoDe(f)]++
  return c
}

/**
 * Todo lo que no anda: las funciones cuyo estado que cuenta es «no anda», en producción o en la copia (cuando en
 * producción no se probó o no se pudo). Es lo mismo que cuenta `contar(...).no_anda`: el número y la lista coinciden
 * siempre. Primero las que se usan todos los días, después lo que falla en producción y, entre iguales, lo que falla
 * hace más tiempo. Pura.
 */
export function loQueNoAnda(funciones: FuncionDeSalud[]): FuncionDeSalud[] {
  const desde = (f: FuncionDeSalud) => Date.parse(resultadoDe(f)?.desde_at ?? '') || 0
  const enLaCopia = (f: FuncionDeSalud) => (f.actual?.entorno === 'copia' ? 1 : 0)
  return funciones
    .filter(f => estadoDe(f) === 'no_anda')
    .sort((a, b) => ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica]
      || enLaCopia(a) - enLaCopia(b)
      || desde(a) - desde(b)
      || a.clave.localeCompare(b.clave))
}

/**
 * Lo que encontró el Escuadrón en la copia (la sesión de cada noche) y no cuenta como «no anda»: en la copia no anduvo,
 * pero lo que cuenta es otra cosa (producción lo vio andar y está al día, o la de la copia es vieja). Solo lo que en
 * producción no se vio andar después: si producción lo probó más tarde y anduvo, ya no se avisa. Lo que ya está en
 * `loQueNoAnda` no se repite. Pura.
 */
export function loQueNoAndaEnLaCopia(funciones: FuncionDeSalud[]): FuncionDeSalud[] {
  return funciones
    .filter(f => f.copia?.estado === 'no_anda' && estadoDe(f) !== 'no_anda')
    .filter(f => !f.produccion || f.produccion.estado !== 'anda'
      || (Date.parse(f.copia?.probado_at ?? '') || 0) > (Date.parse(f.produccion.probado_at ?? '') || 0))
    .sort((a, b) => ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica] || a.clave.localeCompare(b.clave))
}

/**
 * El nombre corto de un área, para el chip y el título del renglón: lo de antes de los dos puntos, sin paréntesis y
 * hasta la primera coma o « y » («Buscar precios y Buscar gemelos» → «Buscar precios»; «Redexpres: la planilla…» →
 * «Redexpres»). El nombre entero va al lado, en chico. Pura.
 */
export function nombreCortoDeArea(nombre: string): string {
  const corto = nombre.split(':')[0].replace(/\s*\([^)]*\)/g, '').split(',')[0].split(' y ')[0].trim()
  return corto || nombre
}

/** Lo que dice el nombre entero además del corto (lo de después de los dos puntos, o el nombre entero si el corto lo
 *  recortó); null si el corto ya lo dice todo. Pura. */
export function restoDelNombreDeArea(nombre: string): string | null {
  const i = nombre.indexOf(':')
  if (i >= 0) {
    const resto = nombre.slice(i + 1).trim()
    return resto ? resto.charAt(0).toLocaleUpperCase('es') + resto.slice(1) : null
  }
  return nombreCortoDeArea(nombre) === nombre.trim() ? null : nombre.trim()
}

/** El nombre de quien lo probó, con mayúscula («ramiro» → «Ramiro»). Pura. */
export function nombreDeQuien(quien: string | null | undefined): string | null {
  if (!quien) return null
  return quien.charAt(0).toLocaleUpperCase('es') + quien.slice(1)
}

/** Las funciones que pasan el filtro. «Sin probar» son las que nunca se probaron (ni en la copia) o están vencidas. Pura. */
export function filtrar(funciones: FuncionDeSalud[], filtro: FiltroDeSalud): FuncionDeSalud[] {
  switch (filtro) {
    case 'no_anda': return funciones.filter(f => estadoDe(f) === 'no_anda')
    case 'criticas': return funciones.filter(f => f.critica === 'alta')
    case 'sin_probar': return funciones.filter(f => !f.actual || f.actual.vencida)
    default: return funciones
  }
}

const ORDEN_ESTADO: Record<EstadoMostrado, number> = { no_anda: 0, no_se_pudo: 1, nunca: 2, vencida: 3, anda: 4 }
/** Del peor al mejor: el orden de los chips de un área y de su gravedad. */
export const ESTADOS_DEL_PEOR_AL_MEJOR: EstadoMostrado[] = ['no_anda', 'no_se_pudo', 'nunca', 'vencida', 'anda']

/** El peor estado de un grupo de cuentas (sin funciones, «nunca»). Pura. */
export function peorDe(c: CuentasDeSalud): EstadoMostrado {
  return ESTADOS_DEL_PEOR_AL_MEJOR.find(e => c[e] > 0) ?? 'nunca'
}

export interface GrupoDeArea {
  area: AreaDeSalud
  /** Las cuentas de todas las funciones del área (no solo las del filtro): lo que dicen sus chips. */
  cuentas: CuentasDeSalud
  peor: EstadoMostrado
  /** Las funciones del área que pasan el filtro, lo peor primero. */
  funciones: FuncionDeSalud[]
}

/**
 * Las áreas por gravedad: primero las que tienen algo que no anda, después las que tienen cosas sin poder probar, sin
 * probar o para volver a probar, y al final las que andan todo; entre iguales, la que tiene más de lo peor y después
 * el orden del servidor (el del menú). Cada una con las cuentas de todas sus funciones (lo que dicen los chips: salen
 * de la misma cuenta que el número de arriba) y las que pasan el filtro (`visibles`), lo peor primero. Las áreas sin
 * nada visible no van. Pura.
 */
export function porArea(areas: AreaDeSalud[], funciones: FuncionDeSalud[], visibles: FuncionDeSalud[] = funciones): GrupoDeArea[] {
  const posicion = new Map(areas.map((a, i) => [a.clave, i]))
  const seVe = new Set(visibles.map(f => f.clave))
  return areas
    .map(area => {
      const delArea = funciones.filter(f => f.area === area.clave)
      const cuentas = contar(delArea)
      return {
        area,
        cuentas,
        peor: peorDe(cuentas),
        funciones: delArea
          .filter(f => seVe.has(f.clave))
          .sort((a, b) => ORDEN_ESTADO[estadoDe(a)] - ORDEN_ESTADO[estadoDe(b)]
            || ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica]
            || a.nombre.localeCompare(b.nombre, 'es')),
      }
    })
    .filter(g => g.funciones.length > 0)
    .sort((a, b) => ORDEN_ESTADO[a.peor] - ORDEN_ESTADO[b.peor]
      || (a.peor === 'anda' ? 0 : b.cuentas[a.peor] - a.cuentas[a.peor])
      || (posicion.get(a.area.clave) ?? 0) - (posicion.get(b.area.clave) ?? 0))
}

/** Los estados que tienen algo en unas cuentas, del peor al mejor: los chips de una tarjeta de área. Pura. */
export function estadosConCuenta(c: CuentasDeSalud): EstadoMostrado[] {
  return ESTADOS_DEL_PEOR_AL_MEJOR.filter(e => c[e] > 0)
}

/**
 * Lo que muestra la ventana de un área (29/12/2026, todo el detalle en ventanas): el mismo grupo que su tarjeta (las
 * cuentas de todas sus funciones y las que pasan el filtro, lo peor primero). Si con el filtro no queda ninguna, o el
 * área ya no está, null: la ventana no se abre vacía. Pura.
 */
export function grupoDeArea(areas: AreaDeSalud[], funciones: FuncionDeSalud[], clave: string, filtro: FiltroDeSalud = 'todo'): GrupoDeArea | null {
  return porArea(areas.filter(a => a.clave === clave), funciones, filtrar(funciones, filtro))[0] ?? null
}

/** La ruta para «Abrir la pantalla»: solo una ruta propia de la plataforma, sin parámetros raros. Pura. */
export function rutaParaAbrir(f: FuncionDeSalud): string | null {
  const candidatas = [f.produccion?.url, f.ruta]
  for (const r of candidatas) {
    if (!r) continue
    const limpia = r.split(' ')[0].trim()
    if (/^\/[a-z0-9\-/]*$/i.test(limpia) && !limpia.startsWith('//')) return limpia
  }
  return null
}

/** La primera línea del error, para la lista (el resto va en el detalle). Pura. */
export function errorEnUnaFrase(error: string | null | undefined, tope = 160): string {
  if (!error) return ''
  const linea = error.split('\n').map(x => x.trim()).find(Boolean) ?? ''
  return linea.length > tope ? `${linea.slice(0, tope - 1)}…` : linea
}

/** El porcentaje de la cobertura de 7 días (entero, de 0 a 100). Pura. */
export function porcentaje(parte: number, total: number): number {
  if (!total) return 0
  return Math.max(0, Math.min(100, Math.round((parte / total) * 100)))
}

/**
 * Lo que dice el botón de la oficina (30/12/2026). Ivan: «toda la sección de salud debería expandirse en un modal, no
 * debería estar acá: dejalo como un botón que expande todo en un modal». En la página queda una línea («4 cosas no
 * andan · última prueba hoy 6:42») y el panel entero se abre en una ventana. Mientras se pide por primera vez, que está
 * mirando; si no se pudo traer, que no se pudo (y el botón vuelve a probar); si se trajo y después no se pudo
 * actualizar, lo último que se supo, marcado. Las fallas son las mismas de `loQueNoAnda` (coinciden con la lista de la
 * ventana) y la última prueba es la de la mañana en producción, en hora de Montevideo. Pura.
 */
export type BotonDeSalud =
  | { tipo: 'cargando' }
  | { tipo: 'error' }
  | {
    tipo: 'listo'
    dice: LoQueSePuedeDecir
    fallas: number
    ultima: { cuando: 'hoy' | 'ayer' | 'fecha'; fecha: string; hora: string } | null
    desactualizado: boolean
  }

export function botonDeSalud(panel: SaludDeLaPlataforma | null, fallo: boolean): BotonDeSalud {
  if (!panel) return fallo ? { tipo: 'error' } : { tipo: 'cargando' }
  return {
    tipo: 'listo',
    dice: loQueSePuedeDecir(panel),
    fallas: loQueNoAnda(panel.funciones).length,
    ultima: cuandoCorto(panel.corridas['humo-produccion']?.empezo_at, new Date(panel.ahora)),
    desactualizado: fallo,
  }
}
