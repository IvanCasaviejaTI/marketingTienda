// ---------------------------------------------------------------------------
// La nomenclatura de lo que entrega la agencia (31/12/2026).
//
// Ivan: «tenemos que formar una nomenclatura de las piezas que se entregan (…)
// así la plataforma puede ver todo el tiempo cuánto tiene que medir realmente
// y si está midiendo lo que tiene que medir (…) El nombre de cada banner
// tendría que ser slider / la acción / 2026 octubre, algo así». Cada archivo
// se llama
//
//     <MATERIAL>[-<PIEZA>][-WEB|-MOBILE]_<ACCION>_<AAAA-MM>[_SKU<sku>][_<detalle>].<ext>
//
// «BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg». La tabla de códigos sale del
// catálogo, en el servidor (GET /calendario/nomenclatura): la pantalla no
// tiene una copia. Al leer un nombre se perdonan mayúsculas, tildes, espacios,
// guiones y el mes con letras («2026 octubre»). Con el nombre se sabe qué
// pieza es y se mira si mide lo que tiene que medir y si va en su formato. Un
// archivo cuyo nombre no dice qué pieza es no se manda así: se elige la pieza
// y la plataforma le pone el nombre.
//
// Es el espejo de backend/app/services/nomenclatura.py: las dos pruebas leen
// los mismos casos (nomenclatura-casos.json). Puro (sin React ni '@/') a
// propósito: se prueba con nomenclatura.test.ts.
// ---------------------------------------------------------------------------

import {
  CLASES, claseParaNombre, extensionDe, nombresDelEnvio, type ArchivoNombrado, type ArchivoParaNombrar,
} from './nombres'
import { TOLERANCIA_EXACTA, cubre, type Medidas, type Pieza } from './piezas'

export type MaterialDeNomenclatura = {
  codigo: string; nombre: string; tipo: string | null; claves: string[]; conPiezas: boolean; mundos?: string[] | null
}

export type PiezaDeNomenclatura = {
  /** «BANNER-HEADER-WEB». */
  codigo: string
  material: string
  /** El código de la pieza adentro del material («HEADER»); null si el material no tiene piezas. */
  pieza: string | null
  variante: 'web' | 'mobile' | null
  /** El nombre de la pieza, como en lo pedido: «Header (web)», «Redes 4:5». */
  nombre: string
  claves: string[]
  ancho: number | null
  alto: number | null
  proporcion: boolean
  altoMin: number | null
  altoMax: number | null
  orientacion: 'horizontal' | 'vertical' | null
  formatos: string[]
  /** Para leer: «1920×416 px», «proporción 4:5». */
  medida: string | null
  /** Desde cuántos bytes del original se avisa que pesa de más (31/12/2026,
   *  nunca frena); null: no se avisa (lo impreso). Y para qué es: «un banner web». */
  pesoAviso: number | null
  pesoAvisoPara: string | null
}

export type EjemploDeNomenclatura = { nombre: string; codigo: string; explica: string }

export type TablaDeNomenclatura = {
  patron: string
  materiales: MaterialDeNomenclatura[]
  piezas: PiezaDeNomenclatura[]
  ejemplos?: EjemploDeNomenclatura[]
}

/** Lo que la tarjeta le pone al nombre (lo arma el servidor: tarea.nomenclatura). */
export type ContextoDeNomenclatura = { material: string | null; accion: string; mes: string }

/** El control de un archivo: lo que se le dice a la agencia y ve quien revisa. */
export type NomenclaturaDeArchivo = {
  ok: boolean
  codigo: string | null
  pieza: string | null
  /** En palabras, todo lo que no está bien; null si está todo bien. */
  problema: string | null
  /** Si el nombre con que llegó seguía la nomenclatura. */
  seguia: boolean
  /** Si la plataforma le cambió el nombre. */
  renombrado: boolean
  /** Si el original pesa de más para su pieza, el aviso en palabras (no frena). */
  avisoDePeso: string | null
}

export type NombreLeido =
  | { ok: true; codigo: string; accion: string; mes: string; sku: string | null; detalle: string | null }
  | { ok: false; error: string }

export const KV = 'KV'
export const GENERICO = 'OTRO'
export const LARGO_ACCION = 40
export const LARGO_DETALLE = 30
export const SIN_ACCION = 'Sin-accion'
const PALABRAS_DE_PIEZA = 4

const VARIANTES: Record<string, 'web' | 'mobile'> = { WEB: 'web', DESKTOP: 'web', MOBILE: 'mobile', MOB: 'mobile', MOVIL: 'mobile' }
const MESES: Record<string, number> = {
  ENERO: 1, ENE: 1, FEBRERO: 2, FEB: 2, MARZO: 3, MAR: 3, ABRIL: 4, ABR: 4, MAYO: 5, MAY: 5,
  JUNIO: 6, JUN: 6, JULIO: 7, JUL: 7, AGOSTO: 8, AGO: 8, SEPTIEMBRE: 9, SETIEMBRE: 9, SEP: 9,
  SET: 9, OCTUBRE: 10, OCT: 10, NOVIEMBRE: 11, NOV: 11, DICIEMBRE: 12, DIC: 12,
}
const FORMATOS_PARA_LEER: Record<string, string> = { jpg: 'JPG', png: 'PNG', webp: 'WebP', pdf: 'PDF' }

const sinMarcas = (texto: string | null | undefined) => (texto ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '')

/** «Día del Niño» → «Dia-del-Nino»: sin tildes, lo que no es letra o número
 *  pasa a un guion, sin guiones en las puntas, hasta `largo` letras. Pura. */
export function slug(texto: string | null | undefined, largo = LARGO_ACCION): string {
  const limpio = sinMarcas(texto).replace(/[^A-Za-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
  return limpio.slice(0, largo).replace(/^-+|-+$/g, '')
}

/** ['jpg', 'png', 'webp'] → «JPG, PNG o WebP». Pura. */
export function formatosParaLeer(formatos: readonly string[]): string {
  const vistos = formatos.map(f => FORMATOS_PARA_LEER[f] ?? f.toUpperCase())
  return vistos.length <= 1 ? vistos.join('') : `${vistos.slice(0, -1).join(', ')} o ${vistos[vistos.length - 1]}`
}

const px = (ancho: number, alto: number) => `${ancho}×${alto}`

/** La tabla, lista para leer nombres rápido. */
type Indice = {
  materiales: MaterialDeNomenclatura[]
  piezas: PiezaDeNomenclatura[]
  materialPorClave: Map<string, MaterialDeNomenclatura>
  materialPorCodigo: Map<string, MaterialDeNomenclatura>
  porCodigo: Map<string, PiezaDeNomenclatura>
  piezaPorClave: Map<string, Map<string, string>>
  deLaPieza: Map<string, PiezaDeNomenclatura[]>
}

const indices = new WeakMap<TablaDeNomenclatura, Indice>()

function indiceDe(tabla: TablaDeNomenclatura): Indice {
  const hecho = indices.get(tabla)
  if (hecho) return hecho
  const materialPorClave = new Map<string, MaterialDeNomenclatura>()
  for (const m of tabla.materiales) for (const c of m.claves) if (!materialPorClave.has(c)) materialPorClave.set(c, m)
  const piezaPorClave = new Map<string, Map<string, string>>()
  const deLaPieza = new Map<string, PiezaDeNomenclatura[]>()
  for (const p of tabla.piezas) {
    const k = `${p.material}|${p.pieza ?? ''}`
    deLaPieza.set(k, [...(deLaPieza.get(k) ?? []), p])
    if (p.pieza) {
      const porClave = piezaPorClave.get(p.material) ?? new Map<string, string>()
      for (const c of p.claves) if (!porClave.has(c)) porClave.set(c, p.pieza)
      piezaPorClave.set(p.material, porClave)
    }
  }
  const indice: Indice = {
    materiales: tabla.materiales, piezas: tabla.piezas, materialPorClave,
    materialPorCodigo: new Map(tabla.materiales.map(m => [m.codigo, m])),
    porCodigo: new Map(tabla.piezas.map(p => [p.codigo, p])), piezaPorClave, deLaPieza,
  }
  indices.set(tabla, indice)
  return indice
}

function partir(nombre: string): [string, string] {
  const limpio = (nombre ?? '').replace(/\\/g, '/')
  const corte = limpio.lastIndexOf('/') + 1
  return [limpio.slice(0, corte), limpio.slice(corte)]
}

function sinExtension(archivo: string): string {
  const punto = archivo.lastIndexOf('.')
  return punto <= 0 ? archivo : archivo.slice(0, punto)
}

function mesDe(texto: string): number | null {
  if (/^[0-9]{1,2}$/.test(texto)) {
    const n = Number(texto)
    return n >= 1 && n <= 12 ? n : null
  }
  return MESES[texto] ?? null
}

/** Lo que dice el nombre de un archivo según la nomenclatura (la carpeta y la
 *  extensión no cuentan). Mal: el porqué, para seguir a «No sigue la
 *  nomenclatura: …». Como leer_nombre del servidor. Pura. */
export function leerNombre(nombre: string | null | undefined, tabla: TablaDeNomenclatura): NombreLeido {
  const ind = indiceDe(tabla)
  const base = sinExtension(partir(nombre ?? '')[1])
  const palabras = sinMarcas(base).split(/[^A-Za-z0-9]+/).filter(Boolean)
  const mayus = palabras.map(p => p.toUpperCase())
  if (palabras.length === 0) return { ok: false, error: 'no tiene nombre' }
  const material = ind.materialPorClave.get(mayus[0])
  if (!material) {
    return { ok: false, error: `no empieza con el material (${ind.materiales.slice(0, 3).map(m => m.codigo).join(', ')}…)` }
  }
  const mat = material.codigo
  let i = 1
  let pieza: string | null = null
  if (material.conPiezas) {
    const porClave = ind.piezaPorClave.get(mat) ?? new Map<string, string>()
    for (let k = Math.min(PALABRAS_DE_PIEZA, palabras.length - 1); k > 0; k--) {
      const encontrada = porClave.get(mayus.slice(1, 1 + k).join(''))
      if (encontrada != null) { pieza = encontrada; i += k; break }
    }
    if (pieza == null) {
      const vistas: string[] = []
      for (const p of ind.piezas) if (p.material === mat && p.pieza && !vistas.includes(p.pieza)) vistas.push(p.pieza)
      return { ok: false, error: `después de ${mat} falta la pieza (${vistas.slice(0, 3).join(', ')}…)` }
    }
  }
  let variante: 'web' | 'mobile' | null = null
  if (i < palabras.length && VARIANTES[mayus[i]]) { variante = VARIANTES[mayus[i]]; i++ }
  const opciones = ind.deLaPieza.get(`${mat}|${pieza ?? ''}`) ?? []
  const conVariante = opciones.filter(p => p.variante)
  let elegida: PiezaDeNomenclatura
  if (conVariante.length > 0) {
    const de = conVariante.find(p => p.variante === variante)
    if (!de) return { ok: false, error: `falta -WEB o -MOBILE: ${mat}-${pieza} tiene las dos medidas` }
    elegida = de
  } else {
    elegida = opciones[0]
    if (variante === 'mobile') return { ok: false, error: `${elegida.codigo} no tiene versión MOBILE` }
  }
  // El año y el mes: el último par (año, mes) con alguna palabra de acción antes.
  let fecha: number | null = null
  for (let j = palabras.length - 2; j > i; j--) {
    if (/^20[0-9]{2}$/.test(mayus[j]) && mesDe(mayus[j + 1]) != null) { fecha = j; break }
  }
  if (fecha == null) {
    if (i >= palabras.length) return { ok: false, error: 'después de la pieza va la acción y el mes (_Navidad_2026-12)' }
    if (i + 1 < palabras.length && /^20[0-9]{2}$/.test(mayus[i]) && mesDe(mayus[i + 1]) != null) {
      return { ok: false, error: 'falta la acción antes del mes (_Navidad_2026-12)' }
    }
    return { ok: false, error: 'falta el año y el mes al final (_2026-12)' }
  }
  let resto = palabras.slice(fecha + 2)
  let sku: string | null = null
  if (resto.length > 0) {
    const primera = resto[0].toUpperCase()
    const pegado = /^SKU([0-9]{4,8})$/.exec(primera)
    if (pegado) { sku = pegado[1]; resto = resto.slice(1) }
    else if (primera === 'SKU' && resto.length > 1 && /^[0-9]{4,8}$/.test(resto[1])) { sku = resto[1]; resto = resto.slice(2) }
    else if (/^[0-9]{4,8}$/.test(primera)) { sku = resto[0]; resto = resto.slice(1) }
  }
  const mes = mesDe(mayus[fecha + 1]) as number
  return {
    ok: true, codigo: elegida.codigo, accion: palabras.slice(i, fecha).join('-'),
    mes: `${mayus[fecha]}-${String(mes).padStart(2, '0')}`, sku, detalle: slug(resto.join('-'), LARGO_DETALLE) || null,
  }
}

/** «BANNER-HEADER-WEB_Ciberlunes_2026-11_SKU580735_tapa.jpg». Pura. */
export function nombreConNomenclatura(
  codigo: string, accion: string, mes: string, sku?: string | null, detalle?: string | null, ext?: string | null,
): string {
  const partes = [codigo, slug(accion) || SIN_ACCION, mes]
  if (sku) partes.push(`SKU${sku}`)
  const d = slug(detalle, LARGO_DETALLE)
  if (d) partes.push(d)
  const nombre = partes.join('_')
  return ext ? `${nombre}.${ext}` : nombre
}

function conNumero(nombre: string, n: number): string {
  const [carpeta, archivo] = partir(nombre)
  const punto = archivo.lastIndexOf('.')
  return punto <= 0 ? `${carpeta}${archivo}_${n}` : `${carpeta}${archivo.slice(0, punto)}_${n}${archivo.slice(punto)}`
}

/** Los nombres, únicos sin mirar mayúsculas: el que repite lleva «_2», «_3»…
 *  antes de la extensión. Pura. */
export function sinRepetirConNumero(nombres: readonly string[], ocupados: readonly string[] = []): string[] {
  const usados = new Set(ocupados.map(n => n.toLowerCase()))
  return nombres.map(nombre => {
    let candidato = nombre
    for (let n = 2; usados.has(candidato.toLowerCase()); n++) candidato = conNumero(nombre, n)
    usados.add(candidato.toLowerCase())
    return candidato
  })
}

function orientacionDe(ancho: number, alto: number): string {
  return ancho > alto ? 'horizontal' : alto > ancho ? 'vertical' : 'cuadrada'
}

/** Si mide lo que pide la pieza: [true, null], [false, el porqué] o [null,
 *  null] si no se sabe. Las de ancho×alto, como en lo que falta (`cubre`: una
 *  @2x vale). Pura. */
export function problemaDeMedida(pieza: PiezaDeNomenclatura, medidas: Medidas | null): [boolean | null, string | null] {
  if (!medidas) return [null, null]
  const { ancho, alto } = medidas
  const cod = pieza.codigo
  if (pieza.ancho && pieza.alto) {
    const comoPieza: Pieza = { nombre: pieza.nombre, ancho: pieza.ancho, alto: pieza.alto, proporcion: pieza.proporcion }
    if (cubre(medidas, comoPieza)) return [true, null]
    return pieza.proporcion
      ? [false, `Mide ${px(ancho, alto)} y ${cod} va en proporción ${pieza.ancho}:${pieza.alto}.`]
      : [false, `Mide ${px(ancho, alto)} y ${cod} va en ${px(pieza.ancho, pieza.alto)}.`]
  }
  let revisado = false
  if (pieza.ancho) {
    revisado = true
    if (Math.abs(ancho - pieza.ancho) > TOLERANCIA_EXACTA) return [false, `Mide ${ancho} px de ancho y ${cod} va en ${pieza.ancho}.`]
  }
  const { altoMin: minimo, altoMax: maximo } = pieza
  if (minimo != null || maximo != null) {
    revisado = true
    if ((minimo != null && alto < minimo) || (maximo != null && alto > maximo)) {
      const rango = minimo != null && maximo != null ? `de ${minimo} a ${maximo}` : maximo != null ? `hasta ${maximo}` : `desde ${minimo}`
      return [false, `Mide ${alto} px de alto y ${cod} va ${rango}.`]
    }
  }
  if (pieza.orientacion) {
    revisado = true
    const es = orientacionDe(ancho, alto)
    if (es !== pieza.orientacion) return [false, `Es ${es} y ${cod} va ${pieza.orientacion}.`]
  }
  return revisado ? [true, null] : [null, null]
}

/** «820 KB», «1,4 MB»: con una coma y redondeando para arriba desde la mitad
 *  (igual que el servidor). Pura. */
export function pesoLegible(n: number): string {
  if (n >= 1024 * 1024) {
    const valor = Math.floor((n / (1024 * 1024)) * 10 + 0.5) / 10
    return `${valor.toFixed(1).replace('.', ',').replace(/,0$/, '')} MB`
  }
  return `${Math.floor(n / 1024 + 0.5)} KB`
}

/** Si el original pesa de más para su pieza: «Pesa 1,4 MB; para un banner web
 *  lo recomendable es menos de 500 KB. Se puede mandar igual.» Nunca frena
 *  (Ivan, 31/12/2026). Como problema_de_peso del servidor. Pura. */
export function problemaDePeso(pieza: PiezaDeNomenclatura, peso: number | null | undefined): string | null {
  const umbral = pieza.pesoAviso
  if (!umbral || peso == null || peso < umbral) return null
  return `Pesa ${pesoLegible(peso)}; para ${pieza.pesoAvisoPara} lo recomendable es menos de ${pesoLegible(umbral)}. Se puede mandar igual.`
}

/** Si va en un formato que la pieza no acepta: el porqué. Pura. */
export function problemaDeFormato(pieza: PiezaDeNomenclatura, ext: string | null | undefined): string | null {
  const e = (ext ?? '').toLowerCase() === 'jpeg' ? 'jpg' : (ext ?? '').toLowerCase()
  if (pieza.formatos.length === 0 || !e || pieza.formatos.includes(e)) return null
  return `Es ${FORMATOS_PARA_LEER[e] ?? e.toUpperCase()} y ${pieza.codigo} va en ${formatosParaLeer(pieza.formatos)}.`
}

function problemaDeMaterial(pieza: PiezaDeNomenclatura, contexto: ContextoDeNomenclatura, ind: Indice): string | null {
  const deLaTarjeta = contexto.material
  if (!deLaTarjeta || [deLaTarjeta, KV, GENERICO].includes(pieza.material)) return null
  const suyo = ind.materialPorCodigo.get(pieza.material)?.nombre ?? pieza.material
  const tarjeta = ind.materialPorCodigo.get(deLaTarjeta)?.nombre ?? deLaTarjeta
  return `Es de ${suyo} y esta tarjeta es de ${tarjeta}.`
}

const noSeguia = (error: string) => `No seguía la nomenclatura: ${error}.`

/** El porqué de un nombre que no sigue la nomenclatura; null si la sigue. */
export const errorDe = (leido: NombreLeido): string | null => ('error' in leido ? leido.error : null)

/** [coincide, problemas] de un archivo que ya se sabe qué pieza es. Pura. */
export function revisarArchivo(
  pieza: PiezaDeNomenclatura, medidas: Medidas | null, ext: string | null | undefined,
  contexto: ContextoDeNomenclatura, tabla: TablaDeNomenclatura, errorDelNombre: string | null = null,
  peso: number | null = null,
): [boolean | null, string[]] {
  const problemas: string[] = []
  if (errorDelNombre) problemas.push(noSeguia(errorDelNombre))
  const [coincide, deMedida] = problemaDeMedida(pieza, medidas)
  for (const p of [deMedida, problemaDeFormato(pieza, ext), problemaDePeso(pieza, peso),
    problemaDeMaterial(pieza, contexto, indiceDe(tabla))]) {
    if (p) problemas.push(p)
  }
  return [coincide, problemas]
}

/** La pieza elegida en «¿Qué pieza es?»: su código, o el nombre de una pieza
 *  del pedido (de una pantalla de antes). Pura. */
export function piezaElegida(
  valor: string | null | undefined, tabla: TablaDeNomenclatura, material: string | null = null,
): PiezaDeNomenclatura | null {
  if (!valor) return null
  const ind = indiceDe(tabla)
  const porCodigo = ind.porCodigo.get(valor.trim().toUpperCase())
  if (porCodigo) return porCodigo
  const conNombre = ind.piezas.filter(p => p.nombre === valor.trim())
  return conNombre.find(p => p.material === material) ?? conNombre[0] ?? null
}

/** Un archivo con su nomenclatura (lo de nombresDelEnvio, más lo de acá). */
export type ArchivoConNomenclatura = ArchivoNombrado & {
  codigo: string | null
  /** No dice qué pieza es (ni por el nombre ni por lo elegido): así no se manda. */
  faltaPieza: boolean
  /** La pieza que sugiere la medida, para el que no la dice. */
  sugerida: string | null
  nomenclatura: NomenclaturaDeArchivo | null
  /** Para la pantalla: por qué el nombre no sigue la nomenclatura (o null), y
   *  lo demás para mirar (la medida, el formato, el material), aparte. */
  errorDelNombre: string | null
  avisos: string[]
}

/**
 * El nombre de cada archivo de un envío con la nomenclatura, en su orden.
 * Como nombres_con_nomenclatura del servidor: la pieza sale del nombre si lo
 * sigue; si no, de lo elegido (y se renombra); si no hay ninguna, `faltaPieza`
 * y conserva su nombre. Lo demás del ZIP no se toca. Pura.
 */
export function nombresConNomenclatura(
  archivos: readonly ArchivoParaNombrar[], piezasDelPedido: readonly Pieza[], base: string, pideSku: boolean,
  tabla: TablaDeNomenclatura, contexto: ContextoDeNomenclatura,
  ocupados: readonly string[] = [], cubiertas: readonly string[] = [],
): ArchivoConNomenclatura[] {
  const ind = indiceDe(tabla)
  const material = contexto.material
  const dichos = archivos.map(a => {
    const leido = leerNombre(a.nombre, tabla)
    const pieza = leido.ok ? ind.porCodigo.get(leido.codigo) ?? null : piezaElegida(a.pieza, tabla, material)
    return { pieza, leido }
  })
  const paraElReparto = archivos.map((a, k) => ({ ...a, pieza: dichos[k].pieza?.nombre ?? null }))
  const porMedida = nombresDelEnvio(paraElReparto, piezasDelPedido, base, pideSku, ocupados, cubiertas)
  const porNombre = new Map<string, string>()
  for (const p of ind.piezas) if (p.material === material && !porNombre.has(p.nombre)) porNombre.set(p.nombre, p.codigo)

  const salida: ArchivoConNomenclatura[] = archivos.map((a, k) => {
    const n = porMedida[k]
    const { pieza, leido } = dichos[k]
    const s: ArchivoConNomenclatura = {
      ...n, codigo: null, faltaPieza: false, sugerida: null, nomenclatura: null, errorDelNombre: null, avisos: [],
    }
    if (!CLASES.includes(n.clase)) return s
    s.errorDelNombre = errorDe(leido)
    const original = a.nombre ?? ''
    const carpeta = a.origen === 'zip' ? partir(original)[0] : ''
    if (s.sku == null && s.skuMalo == null && 'sku' in leido && leido.sku) { s.sku = leido.sku; s.faltaSku = false }
    if (!pieza) {
      s.nombre = original
      s.pieza = null
      s.coincide = null
      s.faltaPieza = true
      s.sugerida = n.pieza ? porNombre.get(n.pieza) ?? null : null
      s.nomenclatura = {
        ok: false, codigo: null, pieza: null, problema: noSeguia(errorDe(leido) ?? ''), seguia: false, renombrado: false,
        avisoDePeso: null,
      }
      return s
    }
    const ext = a.ext || extensionDe(original) || null
    const medidas = n.clase === 'imagen' && a.medidas ? a.medidas : null
    const peso = a.peso ?? null
    const [coincide, problemas] = revisarArchivo(pieza, medidas, ext, contexto, tabla, errorDe(leido), peso)
    s.nombre = carpeta + nombreConNomenclatura(pieza.codigo, contexto.accion, contexto.mes, s.sku, 'detalle' in leido ? leido.detalle : null, ext)
    s.pieza = pieza.nombre
    s.coincide = coincide
    s.codigo = pieza.codigo
    s.avisos = s.errorDelNombre ? problemas.slice(1) : problemas
    s.nomenclatura = {
      ok: problemas.length === 0, codigo: pieza.codigo, pieza: pieza.nombre, problema: problemas.join(' ') || null,
      seguia: leido.ok, renombrado: false, avisoDePeso: problemaDePeso(pieza, peso),
    }
    return s
  })

  // Únicos. Lo del ZIP que queda como vino (y lo que no se pudo nombrar) no se
  // toca y nadie más lleva su nombre; el resto, en su orden, con «_2».
  const fijos = new Set(archivos.map((_, k) => k).filter(k => salida[k].faltaPieza || salida[k].nomenclatura == null
    || (archivos[k].origen === 'zip' && salida[k].nombre === archivos[k].nombre)))
  const reservados = [...[...fijos].sort((x, y) => x - y).map(k => salida[k].nombre), ...ocupados]
  const otros = salida.map((_, k) => k).filter(k => !fijos.has(k))
  sinRepetirConNumero(otros.map(k => salida[k].nombre), reservados).forEach((nombre, i) => { salida[otros[i]].nombre = nombre })
  salida.forEach((s, k) => {
    if (s.nomenclatura && !s.faltaPieza) s.nomenclatura.renombrado = partir(s.nombre)[1] !== partir(archivos[k].nombre ?? '')[1]
  })
  return salida
}

/** Una pieza para elegir en «¿Qué pieza es?», con su grupo. */
export type OpcionDePieza = { codigo: string; nombre: string; medida: string | null; grupo: string }

/**
 * Lo que se puede elegir en «¿Qué pieza es?»: en una tarjeta con tipo, lo
 * pedido primero, después lo demás de su material y el KV; sin tipo (u
 * «Otro»), todo, por material. Pura.
 */
export function opcionesDePieza(
  tabla: TablaDeNomenclatura, contexto: ContextoDeNomenclatura, piezasDelPedido: readonly Pieza[] = [],
): OpcionDePieza[] {
  const ind = indiceDe(tabla)
  const opcion = (p: PiezaDeNomenclatura, grupo: string): OpcionDePieza => ({ codigo: p.codigo, nombre: p.nombre, medida: p.medida, grupo })
  const material = contexto.material ? ind.materialPorCodigo.get(contexto.material) : undefined
  if (!material) {
    return ind.piezas.map(p => opcion(p, ind.materialPorCodigo.get(p.material)?.nombre ?? p.material))
  }
  const delMaterial = ind.piezas.filter(p => p.material === material.codigo)
  const pedidas = piezasDelPedido.flatMap(pp => delMaterial.filter(p => p.nombre === pp.nombre))
  const resto = delMaterial.filter(p => !pedidas.includes(p))
  const kv = ind.porCodigo.get(KV)
  return [
    ...pedidas.map(p => opcion(p, 'Lo que se pidió')),
    ...resto.map(p => opcion(p, pedidas.length > 0 ? `Otras de ${material.nombre}` : material.nombre)),
    ...(kv ? [opcion(kv, 'En cualquier tarjeta')] : []),
  ]
}

/** Lo que dice la pantalla de un envío con la nomenclatura mientras se arma. */
export type RevisionConNomenclatura = {
  nombrados: ArchivoConNomenclatura[]
  /** Cuántos no dicen qué pieza son (no se manda), cuántos tienen algo para mirar. */
  faltanPieza: number
  conProblemas: number
  faltanSku: number
  skuMalos: number
  opciones: OpcionDePieza[]
}

/** `nombresConNomenclatura` y lo que falta para poder mandar. Pura. */
export function revisarConNomenclatura(
  archivos: readonly ArchivoParaNombrar[], piezasDelPedido: readonly Pieza[], base: string, pideSku: boolean,
  tabla: TablaDeNomenclatura, contexto: ContextoDeNomenclatura,
  ocupados: readonly string[] = [], cubiertas: readonly string[] = [],
): RevisionConNomenclatura {
  const nombrados = nombresConNomenclatura(archivos, piezasDelPedido, base, pideSku, tabla, contexto, ocupados, cubiertas)
  return {
    nombrados,
    faltanPieza: nombrados.filter(n => n.faltaPieza).length,
    conProblemas: nombrados.filter(n => n.nomenclatura && !n.nomenclatura.ok && !n.faltaPieza).length,
    faltanSku: nombrados.filter(n => n.faltaSku).length,
    skuMalos: nombrados.filter(n => n.skuMalo != null).length,
    opciones: opcionesDePieza(tabla, contexto, piezasDelPedido),
  }
}

/** Si el archivo se nombra (imágenes, PDF y videos): lo demás del ZIP no. */
export const seNombra = (nombre: string, origen: 'suelta' | 'zip') => origen === 'suelta' || CLASES.includes(claseParaNombre(nombre))
