// ---------------------------------------------------------------------------
// «Descargar todo» (app/descargas/precios): bajar las partes del Storage, lo
// que queda en la pestaña y qué decir cuando algo falla. Está acá, sin React,
// para probarlo con tsc + node (descarga.test.ts); la página solo lo muestra.
//
// Lo bajado no se vuelve a bajar mientras la pestaña esté abierta (revisión
// del 02/12/2026). Cada «Descargar todo» baja ~160 MB del Storage del proyecto
// de producción, y el plan gratis de Supabase da 5 GB de transferencia por mes
// para la base, Auth y Storage juntos: pasado el tope, Supabase puede
// restringir el proyecto entero, base incluida. Así, «guardalo desde acá»,
// una cadena después de «todo» y el reintento después de un corte o de
// Cancelar bajan solo lo que falta.
// ---------------------------------------------------------------------------
import {
  ManifiestoInvalido, TIPO_XLSX, armarExcel, crc32DePiezas, leerManifiesto, linkDelStorage, medida, respirar, venceElLink,
  zipDeTodo, type CadenaDeLaSemana, type ExcelListo, type Manifiesto, type ParteBajada,
} from './unir'

const MB = 1024 * 1024

// ---------------------------------------------------------------------------
// Bajar del Storage
// ---------------------------------------------------------------------------

/**
 * El Storage no aceptó el link (400, 401 o 403): venció, o lo cortaron o lo
 * tocaron, o cambió la clave con que se firmó. Si venció, lo dice la fecha.
 */
export class LinkRechazado extends Error {}
/** El archivo no está (404): cada lunes, la corrida nueva borra la semana anterior. */
export class YaNoEsta extends Error {}
/** Se cortó la conexión (o no había). */
export class SinConexion extends Error {}

/** Como fetch: las pruebas pasan uno falso. */
export type Traer = (url: string, init: RequestInit) => Promise<Response>
const traerDeVerdad: Traer = (url, init) => fetch(url, init)

/** Un archivo del Storage, entero en memoria, avisando lo que va llegando. */
export async function bajar(
  url: string, senal: AbortSignal, alAvanzar: (bytes: number) => void, traer: Traer = traerDeVerdad,
): Promise<Uint8Array<ArrayBuffer>> {
  let r: Response
  try {
    // no-store: que no quede ni en la caché del navegador.
    r = await traer(url, { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer', signal: senal })
  } catch (e) {
    if (senal.aborted) throw e
    throw new SinConexion()
  }
  if (r.status === 400 || r.status === 401 || r.status === 403) throw new LinkRechazado(`El Storage contestó ${r.status}`)
  if (r.status === 404) throw new YaNoEsta('El Storage contestó 404')
  if (!r.ok || !r.body) throw new Error(`El Storage contestó ${r.status}`)
  const largo = Number(r.headers.get('content-length')) || 0
  let datos = new Uint8Array(largo)
  let n = 0
  const lector = r.body.getReader()
  try {
    for (;;) {
      const { done, value } = await lector.read()
      if (done) break
      if (n + value.byteLength > datos.byteLength) {
        // Sin el largo (o llegó más de lo dicho): se agranda.
        const mayor = new Uint8Array(Math.max(datos.byteLength * 2, n + value.byteLength, MB))
        mayor.set(datos.subarray(0, n))
        datos = mayor
      }
      datos.set(value, n)
      n += value.byteLength
      alAvanzar(value.byteLength)
    }
  } catch (e) {
    if (senal.aborted) throw e
    throw new SinConexion()
  }
  return n === datos.byteLength ? datos : datos.slice(0, n)
}

// ---------------------------------------------------------------------------
// La semana: el manifiesto, desde «m»
// ---------------------------------------------------------------------------

export type Semana =
  | { tipo: 'leyendo' }
  /** Sin «m», de otro lado, o un link que el Storage no acepta sin haber vencido: cortado o tocado. */
  | { tipo: 'no-sirve' }
  /** Solo cuando la fecha ya pasó. */
  | { tipo: 'vencida'; vence: Date }
  /** 404 antes de vencer: el lunes se cambiaron por los de la semana nueva. */
  | { tipo: 'ya-no-esta' }
  | { tipo: 'error'; mensaje: string }
  | { tipo: 'lista'; manifiesto: Manifiesto }

export const PEDILE_LOS_NUEVOS = 'Pedile los nuevos a Valentina respondiendo su mail.'

/**
 * El manifiesto de la semana, desde «m». Nunca falla: devuelve qué mostrar.
 * «Vencida» solo si la fecha ya pasó (la del link o la del manifiesto): un
 * 400 o 403 antes de esa fecha es un link cortado o tocado, y un 404, que los
 * archivos ya se cambiaron por los de la semana nueva.
 */
export async function leerLaSemana(
  m: string | null, senal: AbortSignal, traer: Traer = traerDeVerdad, ahora: () => number = Date.now,
): Promise<Semana> {
  const link = linkDelStorage(m)
  if (!link) return { tipo: 'no-sirve' }
  const vencio = (d: Date | null): d is Date => d !== null && d.getTime() <= ahora()
  const vence = venceElLink(link)
  if (vencio(vence)) return { tipo: 'vencida', vence }
  try {
    const datos = await bajar(link.href, senal, () => {}, traer)
    const manifiesto = leerManifiesto(JSON.parse(new TextDecoder().decode(datos)))
    if (vencio(manifiesto.vence)) return { tipo: 'vencida', vence: manifiesto.vence }
    return { tipo: 'lista', manifiesto }
  } catch (e) {
    if (e instanceof LinkRechazado || e instanceof YaNoEsta) {
      // Pudo vencer mientras bajaba.
      if (vencio(vence)) return { tipo: 'vencida', vence }
      return e instanceof YaNoEsta ? { tipo: 'ya-no-esta' } : { tipo: 'no-sirve' }
    }
    if (e instanceof SinConexion) {
      return { tipo: 'error', mensaje: 'No se pudo traer la lista de esta semana. Revisá la conexión y recargá la página.' }
    }
    const motivo = e instanceof ManifiestoInvalido ? ` (${e.message})` : ''
    return { tipo: 'error', mensaje: `El link no trae la lista de esta semana como se espera${motivo}. ${PEDILE_LOS_NUEVOS}` }
  }
}

// ---------------------------------------------------------------------------
// Qué decir cuando algo falla a mitad de camino
// ---------------------------------------------------------------------------

/** Lo que ya está en la pestaña cuando algo falla: cambia lo que conviene hacer. */
export type LoQueQueda = { armadas: string[]; algoBajado: boolean }

/** «Disco», «Disco y Devoto», «Disco, Devoto y Géant». */
function enumerar(nombres: string[]): string {
  return nombres.length > 1 ? `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}` : nombres.join('')
}

/** Qué decirle a la persona cuando algo falló a mitad de camino. «Vencieron», solo si la fecha ya pasó. */
export function explicar(e: unknown, vence: Date, queda: LoQueQueda = { armadas: [], algoBajado: false }, ahora = Date.now()): string {
  if (e instanceof LinkRechazado || e instanceof YaNoEsta) {
    const texto = vence.getTime() <= ahora
      ? `Los links de esta semana ya vencieron (duran 7 días). ${PEDILE_LOS_NUEVOS}`
      : e instanceof YaNoEsta
        ? `Estos archivos ya no están: cada lunes se cambian por los de la semana nueva. ${PEDILE_LOS_NUEVOS}`
        : 'Este link no sirve: el Storage no lo aceptó (puede que esté cortado o tocado). Abrí el link del mail de '
          + 'Valentina tal cual y, si sigue sin andar, pedile uno nuevo respondiendo su mail.'
    // Probar de nuevo no sirve, pero lo que ya se armó se puede guardar igual.
    return queda.armadas.length
      ? `${texto} Lo que ya se armó (${enumerar(queda.armadas)}) lo podés bajar igual con su botón, sin volver a bajar nada.`
      : texto
  }
  let texto: string
  if (e instanceof SinConexion) texto = 'Se cortó la conexión mientras bajaba. Probá de nuevo.'
  else if (e instanceof RangeError || (e instanceof Error && /memory|allocation/i.test(e.message))) {
    texto = 'Tu navegador se quedó sin memoria para armar el archivo. Cerrá otras pestañas y probá de nuevo, o bajá las cadenas de a una.'
  } else {
    const detalle = e instanceof Error ? e.message : String(e)
    texto = `No se pudo armar: ${detalle.charAt(0).toLowerCase()}${detalle.slice(1)}. Probá de nuevo; si vuelve a pasar, avisale a Valentina respondiendo su mail.`
  }
  return queda.algoBajado ? `${texto} Lo que ya se bajó queda en esta pestaña: al probar de nuevo se baja solo lo que falta.` : texto
}

// ---------------------------------------------------------------------------
// Lo que queda en la pestaña, y cada descarga
// ---------------------------------------------------------------------------

export type Avance = { texto: string; hechos: number; total: number }
export type Listo = { blob: Blob; nombre: string }

/**
 * Lo bajado y lo armado de la semana, mientras la pestaña esté abierta. Cada
 * parte queda hasta que su cadena se arma (si se canceló o se cortó a mitad
 * de una cadena, el próximo intento no la vuelve a bajar) y cada cadena
 * armada, hasta que se cierra o se recarga la pestaña: en un Blob, que el
 * navegador puede llevar al disco.
 */
export class Descargas {
  private readonly armadas = new Map<string, ExcelListo<Blob>>()
  private readonly bajadas = new Map<string, Uint8Array<ArrayBuffer>>()

  constructor(
    readonly manifiesto: Manifiesto,
    private readonly traer: Traer = traerDeVerdad,
    private readonly pausa: () => Promise<void> = respirar,
  ) {}

  /** Lo que ya está en la pestaña, para explicar(). */
  queda(): LoQueQueda {
    return {
      armadas: this.manifiesto.cadenas.filter(c => this.armadas.has(c.cadena)).map(c => c.cadena),
      algoBajado: this.armadas.size > 0 || this.bajadas.size > 0,
    }
  }

  /** Lo que falta bajar de estas cadenas, en bytes (lo que dice el manifiesto). */
  faltaBajar(cuales: CadenaDeLaSemana[]): number {
    return cuales.filter(c => !this.armadas.has(c.cadena)).flatMap(c => c.partes)
      .filter(p => !this.bajadas.has(p.url)).reduce((n, p) => n + p.mb * MB, 0)
  }

  /**
   * El Excel de una cadena o, con `todo`, el .zip con un Excel por cadena.
   * Baja solo lo que no está en la pestaña. Con la señal abortada (Cancelar)
   * no avisa nada más: la pantalla ya volvió a empezar, o arrancó otra
   * descarga, y lo que siga corriendo de esta no la tiene que pisar.
   */
  async descargar(cuales: CadenaDeLaSemana[], todo: boolean, senal: AbortSignal, alAvanzar: (a: Avance) => void): Promise<Listo> {
    if (cuales.length === 0) throw new Error('No hay ninguna cadena para bajar')
    const total = this.faltaBajar(cuales)
    let hechos = 0
    const avisar = (texto: string, bytes = 0) => {
      if (senal.aborted) return
      hechos += bytes
      alAvanzar({ texto, hechos, total })
    }
    const excels: ExcelListo<Blob>[] = []
    for (const cadena of cuales) {
      senal.throwIfAborted()
      excels.push(await this.armar(cadena, senal, avisar))
    }
    senal.throwIfAborted()
    if (!todo) return { blob: excels[0].contenido, nombre: excels[0].nombre }
    avisar('Armando el .zip…')
    return { blob: new Blob(zipDeTodo(excels), { type: 'application/zip' }), nombre: `Precios competencia ${this.manifiesto.fecha}.zip` }
  }

  private async armar(cadena: CadenaDeLaSemana, senal: AbortSignal, avisar: (texto: string, bytes?: number) => void): Promise<ExcelListo<Blob>> {
    const armada = this.armadas.get(cadena.cadena)
    if (armada) return armada
    const partes: ParteBajada[] = []
    for (const [k, p] of cadena.partes.entries()) {
      senal.throwIfAborted()
      const texto = cadena.partes.length > 1
        ? `Uniendo ${cadena.cadena}: parte ${k + 1} de ${cadena.partes.length}…`
        : `Bajando ${cadena.cadena}…`
      avisar(texto)
      let datos = this.bajadas.get(p.url)
      if (!datos) {
        datos = await bajar(p.url, senal, b => avisar(texto, b), this.traer)
        this.bajadas.set(p.url, datos)
      }
      partes.push({ datos, filas: p.filas, sucursales: p.sucursales })
    }
    senal.throwIfAborted()
    try {
      const piezas = await armarExcel(cadena.cadena, this.manifiesto.fecha, partes)
      const crc = await crc32DePiezas(piezas, this.pausa)
      const excel: ExcelListo<Blob> = { nombre: cadena.archivo, tamano: medida(piezas), crc, contenido: new Blob(piezas, { type: TIPO_XLSX }) }
      this.armadas.set(cadena.cadena, excel)
      return excel
    } finally {
      // Ya están en el Excel armado o, si alguna no servía, el próximo intento las vuelve a bajar.
      for (const p of cadena.partes) this.bajadas.delete(p.url)
    }
  }
}
