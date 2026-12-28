// ---------------------------------------------------------------------------
// Clientes VIP, etapa 3: el filtro general (Carolina y Emilia, Fidelidad, 21/12/2026).
//
// Un filtro que aplica a todo el tablero a la vez: sucursal principal, canal principal (Salón o Ecommerce),
// estado, quintil de gasto (Q5: el 20% que más gasta) y tipo de cliente (el de la etapa 2). Desde la etapa 6 (#14),
// también sexo (femenino, masculino, otro) y tramo de edad (18_24 … 75_o_mas): los sube Fidelidad y, mientras no están,
// el perfil dice «Acá va» y los dos cortes quedan apagados. Queda en la URL para compartir el link
// (?mes=2026-11&canal=ecommerce&quintil=5&sexo=femenino, y vs_canal=salon para «Comparar»).
//
// Las listas cerradas y los textos son los mismos del servidor (backend/app/services/clientes_vip_filtro.py): la
// pantalla manda los valores cortos (ecommerce, en_riesgo, almacen_y_limpieza) y la sucursal por su nombre. Lo que
// devuelve /gestion/perfil y /gestion/comparar también está tipado acá. Puro: se prueba con npm run
// test:clientes-vip (filtro.test.ts).
// ---------------------------------------------------------------------------
import { mesLargo, numero, type PerfilDelCliente } from './tipos'

export const DIMENSIONES = ['sucursal', 'canal', 'estado', 'quintil', 'tipo', 'sexo', 'edad'] as const
export type Dimension = (typeof DIMENSIONES)[number]

export const CANALES = { salon: 'Salón', ecommerce: 'Ecommerce' } as const
export type Canal = keyof typeof CANALES

/** Los estados, con su valor corto (el del link) y su nombre (el de la lista de clientes). */
export const ESTADOS: Record<string, string> = {
  creciendo: 'Creciendo', estable: 'Estable', nuevo: 'Nuevo', bajando: 'Bajando', en_riesgo: 'En riesgo', perdido: 'Perdido',
}

/** Los tipos de cliente de la etapa 2 (por lo que compra), con su valor corto. */
export const TIPOS: Record<string, string> = {
  frescos: 'Frescos', rotiseria: 'Rotisería', almacen_y_limpieza: 'Almacén y limpieza',
  electro_y_no_alimentos: 'Electro y no alimentos', mixto: 'Mixto', sin_compras: 'Sin compras',
}

/** El sexo (etapa 6, #14), con su valor corto: el mismo de clientes_vip_persona.SEXO_SLUG. */
export const SEXOS: Record<string, string> = { femenino: 'Femenino', masculino: 'Masculino', otro: 'Otro' }

/** Los tramos de edad (etapa 6, #14), de menor a mayor: los mismos de clientes_vip_persona.TRAMOS. */
export const EDADES: Record<string, string> = {
  '18_24': '18 a 24', '25_34': '25 a 34', '35_44': '35 a 44', '45_54': '45 a 54', '55_64': '55 a 64', '65_74': '65 a 74',
  '75_o_mas': '75 o más',
}

/** Del más alto al más bajo: Q5 es el 20% que más gasta. El 0: los que no compraron en 12 meses («Sin compras en 12
 *  meses»), que también se elige (si no, quedaban fuera de todo grupo de quintil y los quintiles no sumaban el total). */
export const QUINTILES = [5, 4, 3, 2, 1, 0] as const

/** El largo máximo de una sucursal en el link (el mismo tope del servidor). */
export const MAX_SUCURSAL = 80

export type Filtro = {
  sucursal: string | null; canal: Canal | null; estado: string | null; quintil: number | null; tipo: string | null
  /** Etapa 6 (#14): femenino | masculino | otro, y el tramo de edad (18_24 … 75_o_mas). */
  sexo: string | null; edad: string | null
}

export const SIN_FILTRO: Filtro = { sucursal: null, canal: null, estado: null, quintil: null, tipo: null, sexo: null, edad: null }

/** Lo que el servidor dice del filtro en cada respuesta: el texto y sobre cuántos clientes se calcula. */
export type InfoDelFiltro = {
  clave: string; parametros?: Record<string, string>; texto: string; mes_del_perfil: string
  clientes: number; de: number; sobre: string
  /** En un mes viejo: el grupo es de cómo estaban ese mes, pero el estado de la lista y de la ficha es el de hoy. Con
   *  un estado, lo que ese estado ya dice de su venta. */
  aviso?: string | null
  /** Si el grupo es de un mes que no es el último (para armar el aviso en otro idioma). */
  mes_viejo?: boolean
}

// ---------------------------------------------------------------------------
// Leer y escribir el filtro (la URL y los parámetros de la API)
// ---------------------------------------------------------------------------

/** El valor corto de un texto, como `_slug` del servidor: sin tildes, en minúsculas y con «_» entre palabras
 *  («En riesgo» → en_riesgo, «Almacén y limpieza» → almacen_y_limpieza). Pura. */
export function corto(texto: string): string {
  return texto.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
}

/** La clave de una sucursal, como `clave_de_nombre` del servidor: «Atlántico», «ATLANTICO» y «Atlantico » son la
 *  misma. Pura. */
export function claveDeSucursal(nombre: string): string {
  const simple = nombre.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ')
  return /[a-z0-9]/.test(simple) ? simple : nombre
}

type Parametros = { get(nombre: string): string | null }

/** El filtro de la URL (o de otros parámetros), con `prefijo` («vs_» para el grupo B de «Comparar»). Lo que no
 *  existe se ignora (el link viejo o mal copiado no rompe la pantalla: queda sin ese corte). Pura. */
export function leerFiltro(params: Parametros, prefijo = ''): Filtro {
  const valor = (nombre: string) => {
    const x = params.get(prefijo + nombre)
    return x === null ? null : x.trim() || null
  }
  const sucursal = valor('sucursal')
  const canal = valor('canal')
  const estado = valor('estado')
  const quintil = valor('quintil')
  const tipo = valor('tipo')
  const sexo = valor('sexo')
  const edad = valor('edad')
  const q = quintil ? Number(quintil.toUpperCase().replace(/^Q/, '')) : NaN
  const c = canal ? corto(canal) : null
  const e = estado ? corto(estado) : null
  const t = tipo ? corto(tipo) : null
  return {
    sucursal: sucursal && sucursal.length <= MAX_SUCURSAL ? sucursal.split(/\s+/).join(' ') : null,
    canal: c && c in CANALES ? (c as Canal) : null,
    estado: e && e in ESTADOS ? e : null,
    quintil: Number.isInteger(q) && (QUINTILES as readonly number[]).includes(q) ? q : null,
    tipo: t && t in TIPOS ? t : null,
    sexo: sexo && corto(sexo) in SEXOS ? corto(sexo) : null,
    edad: edad && corto(edad) in EDADES ? corto(edad) : null,
  }
}

/** Los valores del link que no existen y que `leerFiltro` saca («quintil=9», «canal=telefono»), para decirlo: si no,
 *  la pantalla mostraba todos los VIP sin avisar y el link seguía diciendo quintil=9. Pura. */
export function ignoradosDelLink(params: Parametros, prefijo = ''): string[] {
  const leido = leerFiltro(params, prefijo)
  return DIMENSIONES.flatMap((d) => {
    const x = params.get(prefijo + d)
    return x !== null && x.trim() !== '' && leido[d] === null ? [`${prefijo}${d}=${x.trim()}`] : []
  })
}

export function esVacio(f: Filtro): boolean {
  return DIMENSIONES.every((d) => f[d] === null)
}

/** Cuántos cortes tiene el filtro. Pura. */
export function cortes(f: Filtro): number {
  return DIMENSIONES.filter((d) => f[d] !== null).length
}

/** La sucursal junto con otro corte: la etapa 2 (productos, categorías por tipo) no se puede filtrar así. Pura. */
export function sucursalYOtro(f: Filtro): boolean {
  return f.sucursal !== null && cortes(f) > 1
}

/** La clave canónica, como `Filtro.clave` del servidor: «canal=ecommerce;quintil=5», en orden de dimensión y con la
 *  sucursal por su clave. Vacía sin filtro. La pantalla la usa para saber qué informe es de qué filtro. Pura. */
export function claveDelFiltro(f: Filtro): string {
  return [...DIMENSIONES].sort()
    .filter((d) => f[d] !== null)
    .map((d) => `${d}=${d === 'sucursal' ? claveDeSucursal(String(f.sucursal)) : String(f[d])}`)
    .join(';')
}

/** Los parámetros del filtro, para la API y para el link (con `prefijo` para el grupo B). Sin los vacíos. Pura. */
export function aParametros(f: Filtro, prefijo = ''): Record<string, string> {
  const salida: Record<string, string> = {}
  for (const d of DIMENSIONES) if (f[d] !== null) salida[prefijo + d] = String(f[d])
  return salida
}

/** Si el link trae un grupo B elegido (`vs=1` o algún corte con «vs_»). Pura. */
export function hayGrupoB(params: Parametros): boolean {
  return params.get('vs') !== null || DIMENSIONES.some((d) => params.get(`vs_${d}`) !== null)
}

/** El link nuevo (lo que va después de «?») a partir del actual: cambia el mes, el filtro (A) y el grupo B, y deja
 *  lo demás como estaba. `b: null` saca el grupo B elegido (vuelve al de siempre). Siempre en el mismo orden, así
 *  el mismo filtro da el mismo link. Pura. */
export function nuevaBusqueda(actual: string, cambios: { mes?: string | null; a?: Filtro; b?: Filtro | null }): string {
  const p = new URLSearchParams(actual)
  const salida = new URLSearchParams()
  const propios = new Set(['mes', 'vs', ...DIMENSIONES, ...DIMENSIONES.map((d) => `vs_${d}`)])
  const mes = cambios.mes !== undefined ? cambios.mes : p.get('mes')
  if (mes) salida.set('mes', mes)
  const a = cambios.a !== undefined ? cambios.a : leerFiltro(p)
  for (const [k, v] of Object.entries(aParametros(a))) salida.set(k, v)
  const b = cambios.b !== undefined ? cambios.b : (hayGrupoB(p) ? leerFiltro(p, 'vs_') : null)
  if (b) {
    salida.set('vs', '1')
    for (const [k, v] of Object.entries(aParametros(b, 'vs_'))) salida.set(k, v)
  }
  // Lo que no es del filtro (otra cosa que alguien sume al link) queda al final, como estaba.
  p.forEach((v, k) => { if (!propios.has(k)) salida.append(k, v) })
  return salida.toString()
}

/** El mes del link, si tiene la forma AAAA-MM (si no, null: el último). Pura. */
export function mesDelLink(texto: string | null): string | null {
  return texto && /^\d{4}-(0[1-9]|1[0-2])$/.test(texto) ? texto : null
}

// ---------------------------------------------------------------------------
// Los textos
// ---------------------------------------------------------------------------

/** «Q5 (el 20% que más gasta)», «Q1 (el 20% que menos gasta)», «Q3»; el 0, «Sin compras en 12 meses». Pura. */
export function quintilEnPalabras(q: number): string {
  if (q === 0) return 'Sin compras en 12 meses'
  return `Q${q}${q === 5 ? ' (el 20% que más gasta)' : q === 1 ? ' (el 20% que menos gasta)' : ''}`
}

/** El filtro en palabras, como `texto` del servidor: «Ecommerce · Q5 (el 20% que más gasta) · En riesgo · Carrasco ·
 *  Frescos». Con `sucursales` (las del perfil del mes), la sucursal con su nombre como viene. Pura. */
export function textoDelFiltro(f: Filtro, sucursales: string[] = []): string {
  const partes: string[] = []
  if (f.canal) partes.push(CANALES[f.canal])
  if (f.quintil !== null) partes.push(quintilEnPalabras(f.quintil))
  if (f.estado) partes.push(ESTADOS[f.estado] ?? f.estado)
  if (f.sucursal) {
    const k = claveDeSucursal(f.sucursal)
    partes.push(sucursales.find((s) => claveDeSucursal(s) === k) ?? f.sucursal)
  }
  if (f.tipo) partes.push(TIPOS[f.tipo] ?? f.tipo)
  if (f.sexo) partes.push(SEXOS[f.sexo] ?? f.sexo)
  if (f.edad) partes.push(`${EDADES[f.edad] ?? f.edad} años`)
  return partes.join(' · ') || 'Todos los clientes VIP'
}

/** «Sobre N de M clientes VIP (x%), como estaban en <mes>»; sin filtro, «Sobre los M clientes VIP». El mismo texto
 *  que `sobre_cuantos` del servidor (la pantalla usa el del servidor; este es para mientras llega). Pura. */
export function sobreCuantos(n: number, total: number, mes: string | null, filtrado = true): string {
  if (!filtrado) return `Sobre los ${numero(total)} clientes VIP`
  const pct = total ? numero((100 * n) / total, 1) : '0'
  return `Sobre ${numero(n)} de ${numero(total)} clientes VIP (${pct}%)${mes ? `, como estaban en ${mesLargo(mes)}` : ''}`
}

/** El grupo B por defecto de «Comparar»: el canal contrario al de A (Ecommerce contra Salón, con los demás cortes
 *  iguales). Si A no tiene canal (o el mes no trae el canal: `hayCanal` falso), B son todos los VIP (el grupo contra
 *  el total). Sin filtro arriba, A ya son todos: B también, y no se compara nada hasta que alguien elija (antes B era
 *  Salón y se comparaba todos contra Salón, que comparten todos los de Salón; y en un mes sin canal, daba error sin
 *  que nadie eligiera nada). Pura. */
export function grupoBPorDefecto(a: Filtro, hayCanal = true): Filtro {
  if (a.canal && hayCanal) return { ...a, canal: a.canal === 'ecommerce' ? 'salon' : 'ecommerce' }
  return SIN_FILTRO
}

/** Lo que dice la fila del grupo B de «Comparar» sobre cuántos se calcula: vacío si no se compara, null mientras se
 *  calcula y, si falló, que no se pudo (el motivo va abajo): antes se quedaba «Calculando…» para siempre. Pura. */
export function sobreDelGrupoB(x: { nada: boolean; iguales: boolean; alDia: boolean; sobre: string | null; error: string | null },
                               noSeCalculo: string): string | null {
  if (x.nada || x.iguales) return ''
  if (!x.alDia) return null
  if (x.sobre) return x.sobre
  return x.error ? noSeCalculo : null
}

/** El filtro del informe que está a la vista (el que mandó el servidor), no el de la URL: mientras llega el de otro
 *  filtro, el de antes queda a la vista y sus listas para Salesforce tienen que bajarse con su filtro. Pura. */
export function filtroDelInforme(info: { parametros?: Record<string, string> } | null | undefined): Filtro | null {
  if (!info?.parametros) return null
  const f = leerFiltro(new URLSearchParams(info.parametros))
  return esVacio(f) ? null : f
}

/** El nombre del archivo de una lista para Salesforce, si el navegador no deja leer el que manda el servidor: con el
 *  grupo, el filtro y el mes (antes todas bajaban como «vip_grupo.csv»). Pura. */
export function nombreDeLaLista(clave: string, mes: string, filtro: Filtro | null): string {
  const parte = (x: string) => corto(x).slice(0, 60)
  const conFiltro = filtro && !esVacio(filtro) ? `_${parte(claveDelFiltro(filtro))}` : ''
  return `vip_grupo_${parte(clave) || 'lista'}${conFiltro}_${mes}.csv`
}

/** El resumen de un desplegable del Detalle: sin filtro, los clientes VIP; con filtro, los del grupo sobre el total
 *  (antes decía el total aunque adentro todo fuera del grupo). Pura. */
export function resumenDeClientes(total: number, info: InfoDelFiltro | null | undefined, hay: boolean): string {
  if (!hay) return `${numero(total)} clientes`
  return info ? `${numero(info.clientes)} de ${numero(info.de)} clientes (el grupo)` : 'los del grupo'
}

/** Si un error de la etapa 3 (el perfil, comparar) es de un servidor de antes, que todavía no tiene la ruta (Vercel
 *  publica antes que Render): un 404 «Not Found» de FastAPI. Pura. */
export function esServidorViejo(e: unknown): boolean {
  const r = (e as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response
  return r?.status === 404 && r.data?.detail === 'Not Found'
}

/** El código de un error de axios (400, 404, 409…), o null. Pura. */
export function estadoDelError(e: unknown): number | null {
  return (e as { response?: { status?: number } } | null)?.response?.status ?? null
}

// ---------------------------------------------------------------------------
// Los textos en el idioma de la pantalla (revisión del 22/12/2026: en inglés y portugués quedaba mezclado con lo que
// manda el servidor, que va en castellano). Se arman con las claves de clientesVip.filtro (es, en y pt) a partir de
// los números y los valores cortos; en castellano dan lo mismo que el servidor.
// ---------------------------------------------------------------------------

export type Traducir = (clave: string, valores?: Record<string, unknown>) => string

/** «Salón», «En riesgo», «Almacén y limpieza»… en el idioma de la pantalla. Pura. */
export function nombreDelValor(t: Traducir, dim: 'canal' | 'estado' | 'tipo' | 'sexo' | 'edad', valor: string): string {
  return t(`clientesVip.filtro.valor.${dim}.${valor}`)
}

/** «Q5 (el 20% que más gasta)», «Q3», «Sin compras en 12 meses», en el idioma de la pantalla. Pura. */
export function quintilEn(t: Traducir, q: number): string {
  return q === 0 || q === 1 || q === 5 ? t(`clientesVip.filtro.valor.quintil.${q}`) : t('clientesVip.filtro.valor.quintil.otro', { q })
}

/** El filtro en palabras, como `textoDelFiltro`, en el idioma de la pantalla. Pura. */
export function textoDelFiltroEn(t: Traducir, f: Filtro, sucursales: string[] = []): string {
  return partesDelFiltro(t, f, sucursales).map((p) => p.texto).join(' · ') || t('clientesVip.filtro.valor.todos')
}

/** Los cortes elegidos del filtro, uno por uno y en el orden en que se leen, con su texto en el idioma de la pantalla:
 *  el texto del filtro los une, y el filtro plegado (28/12/2026) pone cada uno en un chip que se puede sacar. Pura. */
export function partesDelFiltro(t: Traducir, f: Filtro, sucursales: string[] = []): { corte: Dimension; texto: string }[] {
  const partes: { corte: Dimension; texto: string }[] = []
  if (f.canal) partes.push({ corte: 'canal', texto: nombreDelValor(t, 'canal', f.canal) })
  if (f.quintil !== null) partes.push({ corte: 'quintil', texto: quintilEn(t, f.quintil) })
  if (f.estado) partes.push({ corte: 'estado', texto: nombreDelValor(t, 'estado', f.estado) })
  if (f.sucursal) {
    const k = claveDeSucursal(f.sucursal)
    partes.push({ corte: 'sucursal', texto: sucursales.find((s) => claveDeSucursal(s) === k) ?? f.sucursal })
  }
  if (f.tipo) partes.push({ corte: 'tipo', texto: nombreDelValor(t, 'tipo', f.tipo) })
  if (f.sexo) partes.push({ corte: 'sexo', texto: nombreDelValor(t, 'sexo', f.sexo) })
  if (f.edad) partes.push({ corte: 'edad', texto: t('clientesVip.filtro.valor.edadAnios', { tramo: nombreDelValor(t, 'edad', f.edad) }) })
  return partes
}

/** El texto de un grupo que mandó el servidor, en el idioma de la pantalla (de sus parámetros); si no los trae (un
 *  servidor de antes), el texto como vino. Pura. */
export function textoDelGrupo(t: Traducir, info: { texto: string; parametros?: Record<string, string> } | null | undefined,
                              sucursales: string[] = []): string {
  if (!info) return ''
  if (!info.parametros) return info.texto
  return textoDelFiltroEn(t, leerFiltro(new URLSearchParams(info.parametros)), sucursales)
}

/** «noviembre 2026» en castellano (como el resto de la pantalla); «November 2026», «novembro de 2026». Pura. */
export function mesEn(mes: string, idioma: string | undefined): string {
  if (!idioma || idioma.startsWith('es')) return mesLargo(mes)
  const [a, m] = mes.split('-').map(Number)
  return new Intl.DateTimeFormat(idioma, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, 15)))
}

/** «Sobre N de M clientes VIP (x%), como estaban en <mes>» (o «Sobre los M clientes VIP» sin filtro), armado con los
 *  números que manda el servidor, en el idioma de la pantalla. En castellano, el mismo texto que `sobre_cuantos`. */
export function sobreEn(t: Traducir, idioma: string | undefined,
                        info: { clientes: number; de: number; mes_del_perfil: string; sobre?: string }, filtrado: boolean): string {
  if (!filtrado) return t('clientesVip.filtro.sobreTodos', { n: numero(info.de) })
  const pct = info.de ? numero((100 * info.clientes) / info.de, 1) : '0'
  return t('clientesVip.filtro.sobre', { n: numero(info.clientes), de: numero(info.de), pct, mes: mesEn(info.mes_del_perfil, idioma) })
}

/** Los avisos del grupo en el idioma de la pantalla: lo que ya dice su estado (por cómo se define) y, en un mes viejo,
 *  que el estado de la lista es el de hoy. Un servidor de antes (sin `mes_viejo`): su aviso como vino. Pura. */
export function avisosDelGrupo(t: Traducir, idioma: string | undefined, info: InfoDelFiltro | null | undefined): string | null {
  if (!info) return null
  if (info.mes_viejo === undefined) return info.aviso ?? null
  const partes: string[] = []
  const estado = info.parametros?.estado
  if (estado && ['perdido', 'en_riesgo', 'nuevo', 'creciendo', 'bajando'].includes(estado)) {
    partes.push(t(`clientesVip.filtro.avisoEstado.${estado}`))
  }
  if (info.mes_viejo) partes.push(t('clientesVip.filtro.avisoMesViejo', { mes: mesEn(info.mes_del_perfil, idioma) }))
  return partes.join(' ') || null
}

// Las etiquetas que manda el servidor en el Perfil (en castellano) y su clave.
const DEL_SERVIDOR: Record<string, string> = {
  'Salón': 'canal.salon', 'Ecommerce': 'canal.ecommerce',
  ...Object.fromEntries(Object.entries(ESTADOS).map(([k, n]) => [n, `estado.${k}`])),
  'Sin datos': 'estado.sin_datos',
  ...Object.fromEntries(Object.entries(TIPOS).map(([k, n]) => [n, `tipo.${k}`])),
  'Sin compras en 12 meses': 'quintil.0', 'Sin compras en 24 meses': 'sinDato.sinCompras24',
  // La de antes del 28/12/2026 (un servidor de antes, o un resultado guardado): quien no tenía canal era eso.
  'Sin compras en 15 meses': 'sinDato.sinCompras15',
  'Sin sucursal': 'sinDato.sinSucursal', 'Sin datos en los últimos 15 meses': 'sinDato.sinDatos15',
  // Etapa 6 (#14): el sexo, los tramos de edad y el «Sin dato» de los dos.
  ...Object.fromEntries(Object.entries(SEXOS).map(([k, n]) => [n, `sexo.${k}`])),
  ...Object.fromEntries(Object.entries(EDADES).map(([k, n]) => [n, `edad.${k}`])),
  'Sin dato': 'sinDato.sinDato',
}

/** Una etiqueta del Perfil que manda el servidor («Salón», «En riesgo», «Sin compras en 12 meses»…) en el idioma de la
 *  pantalla; lo que no es de una lista cerrada (una sucursal, «Q4») queda como vino. Pura. */
export function etiquetaEn(t: Traducir, valor: string): string {
  const clave = DEL_SERVIDOR[valor]
  return clave ? t(`clientesVip.filtro.valor.${clave}`) : valor
}

/** El filtro que deja Valentina en el chat (etapa 3: con sucursal, canal, estado, quintil y tipo; un servidor de
 *  antes manda solo el segmento, que es el estado). Lo que no existe queda afuera. Pura. */
export function filtroDeValentina(v: {
  segmento?: string | null; sucursal?: string | null; canal?: string | null; estado?: string | null
  quintil?: number | string | null; tipo?: string | null
}): Filtro {
  // Valentina no recibe el sexo ni la edad de ningún cliente (etapa 6): su filtro nunca los trae.
  const texto = (x: unknown) => (x === null || x === undefined ? null : String(x))
  return leerFiltro({
    get: (k: string) => {
      if (k === 'estado') return texto(v.estado) ?? texto(v.segmento)
      if (k === 'sucursal' || k === 'canal' || k === 'quintil' || k === 'tipo') return texto(v[k])
      return null
    },
  })
}

// ---------------------------------------------------------------------------
// Lo que devuelven /gestion/perfil y /gestion/comparar
// ---------------------------------------------------------------------------

export type ValorDelReparto = { valor: string; clientes: number; pct: number | null; venta_12m: number }

/** Cómo se reparte el grupo en una dimensión: sobre cuántos hay dato y cada valor (la edad, con su regla). O el «Acá
 *  va» si falta. */
export type Reparto =
  | { con_dato: number; de: number; sin_dato: { etiqueta: string; clientes: number }; valores: ValorDelReparto[]; regla?: string
      regla_clave?: string | null }
  /** `rearmando`: Fidelidad ya los cargó y el mes se está rearmando (la pantalla vuelve a mirar sola). */
  | { aca_va: string; aca_va_clave?: string | null; rearmando?: boolean }

export function esAcaVa(r: Reparto | null | undefined): r is { aca_va: string; aca_va_clave?: string | null } {
  return !!r && (r as { aca_va?: string }).aca_va !== undefined
}

export type PerfilVip = {
  mes: string; ultimo_mes: string; filtro: InfoDelFiltro; sucursales: string[]; hay_canal: boolean
  perfil: {
    clientes: number; sucursal: Reparto; canal: Reparto; quintil: Reparto; tipo: Reparto; estado: Reparto
    sexo: Reparto; edad: Reparto
  }
  definiciones: Record<string, string>
}

export type Medida = { ahora: number | null; antes: number | null; variacion: number | null }
export type RiesgoDelGrupo = { pct: number; clientes: number; de: number }

export type LadoComparado = {
  clientes_del_grupo: number
  venta: Medida; clientes: Medida; frecuencia: Medida; ticket: Medida
  riesgo: {
    ahora: RiesgoDelGrupo | null; antes: RiesgoDelGrupo | null; puntos: number | null
    valentina: { probabilidad_promedio: number | null; alto_riesgo: number; con_analisis: number; es_estimacion: boolean }
  }
  venta_esperada: { total: number; clientes: number; es_estimacion: boolean } | null
}

export type ComparacionDeGrupos = {
  mes: string; anterior: string; factor_dias: number
  lados: { A: LadoComparado; B: LadoComparado }
  a: InfoDelFiltro; b: InfoDelFiltro
  comparten: number; aviso_comparten: string | null; riesgo_antes_disponible: boolean
  definiciones: Record<string, string>
}

/** El ancho de cada barra del Perfil (en % del valor más grande), para que la más grande llene la fila. Pura. */
export function anchos(valores: number[]): number[] {
  const max = Math.max(0, ...valores)
  return valores.map((v) => (max > 0 ? (100 * Math.max(0, v)) / max : 0))
}

/** Los indicadores del mes de un grupo, armados con la serie del informe filtrado (venta, margen, clientes y
 *  compras de cada mes): el ticket es la venta sobre las compras y la frecuencia, las compras sobre los clientes que
 *  compraron. Lo que la serie no trae (unidades, canal, marca propia) va en cero: los indicadores no lo usan. Pura. */
export function indicadoresDeLaSerie(serie: { mes: string; venta: number; margen: number; clientes: number; tickets: number }[]) {
  return serie.map((s) => ({
    mes: s.mes, venta: s.venta, margen: s.margen, clientes: s.clientes, tickets: s.tickets, unidades: 0,
    venta_ecommerce: 0, venta_smart: 0, venta_marca_propia: 0,
    ticket_promedio: s.tickets ? s.venta / s.tickets : 0, frecuencia: s.clientes ? s.tickets / s.clientes : 0,
  }))
}

/** El canal principal en la ficha y en la lista: «Ecommerce (80% online)». Sin la venta online en el archivo, el
 *  «Acá va» (no «0% online», que se lee como de Salón); quien no compró en 24 meses, eso. Sin perfil (un servidor de
 *  antes), la parte online como antes. Pura. */
export function canalDeLaFicha(p: PerfilDelCliente | null | undefined, parteEcommerce: number): string {
  if (!p) return `${numero(parteEcommerce)}% online`
  if (p.hay_canal === false) return 'Acá va: el archivo no trae la venta online de cada cliente (lo pasa Fidelidad)'
  if (!p.canal) return 'Sin compras en 24 meses'
  return `${p.canal}${p.online_pct !== null ? ` (${numero(p.online_pct)}% online)` : ''}`
}
