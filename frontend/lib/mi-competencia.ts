// ---------------------------------------------------------------------------
// Mi competencia (Ivan, 15/12/2026): la página de cada comercial. Lo que se
// puede decir sin pantalla (puro, para probarlo): cómo se dice por qué se
// muestra una campaña, qué tan fuerte es, las fechas, los precios y el perfil.
// El servidor: backend/app/services/mi_competencia.py.
// ---------------------------------------------------------------------------

// ── Lo que viaja con la API (lib/api.ts: miCompetenciaApi) ─────────────────

/** Una acción planificada: qué sección, desde y hasta cuándo. */
export interface FocoComercial {
  seccion: string;
  desde: string;
  hasta: string;
  detalle: string;
}

/** Lo que sigue un comercial y lo que le contó al Escuadrón. */
export interface PerfilComercial {
  quien_soy: string;
  /** Secciones de Tienda («Almacén») o subsecciones («Almacén > Copetín»). */
  secciones: string[];
  /** Vacío = todas. */
  cadenas: string[];
  marcas: string[];
  planificacion: string;
  foco: FocoComercial[];
  reacciones: Record<string, "mas" | "no">;
}

/** Por qué le importa una campaña. */
export interface RazonDeCampana {
  tipo: "seccion" | "marca" | "foco" | "general" | "mas";
  valor: string;
  seccion?: string;
  desde?: string;
  hasta?: string;
}

export type NivelDeFuerza = "fuerte" | "media" | "suave";

export interface ProductoDeCampana {
  nombre: string | null;
  marca: string | null;
  moneda: string | null;
  precio: number | null;
  precio_antes: number | null;
  link: string | null;
}

/** Una campaña de la competencia, como la ve el comercial. */
export interface CampanaDelComercial {
  clave: string;
  cadena: string;
  promo: string;
  tipo: string;
  dias: string;
  medio_condicion: string;
  desde: string;
  hasta: string;
  vigencia: string;
  posicion: string;
  fuente: string;
  secciones: string[];
  subsecciones: string[];
  /** De dónde salió la sección: «productos», «la cadena», «el texto», «la marca», «Valentina»… */
  seccion_por: string;
  fuerza: { nivel: NivelDeFuerza; puntos: number; por_que: string };
  /** La huella del banner, si está guardado (se pide a la API). */
  banner: string | null;
  nueva: boolean;
  productos_total: number;
  productos: ProductoDeCampana[];
  por_que: RazonDeCampana[];
  reaccion: "mas" | "no" | null;
  puntaje: number;
}

/** Una de las que quedaron fuera de su filtro (lo mínimo). */
export type CampanaFuera = Pick<CampanaDelComercial, "clave" | "cadena" | "promo" | "secciones" | "fuerza" | "hasta" | "banner">;

export interface MiCompetencia {
  nombre: string;
  es_ejemplo: boolean;
  es_comercial: boolean;
  perfil: PerfilComercial;
  fecha: string | null;
  sin_corrida: boolean;
  generado?: string | null;
  campanas: CampanaDelComercial[];
  ocultas: number;
  fuera_de_tu_filtro: { total: number; por_seccion: { seccion: string; n: number }[]; campanas: CampanaFuera[] };
}

export interface OpcionesDeMiCompetencia {
  secciones: string[];
  subsecciones: string[];
  cadenas: string[];
}

// ── Lo puro ──────────────────────────────────────────────────────────────────

/** Cómo se escribe una subsección: «Almacén > Copetín». */
export const SEPARADOR = ' > '

/** «Almacén > Copetín» → «Copetín (Almacén)»; una sección entera queda igual. */
export function seccionDicha(s: string): string {
  const i = s.indexOf(SEPARADOR)
  if (i < 0) return s
  return `${s.slice(i + SEPARADOR.length)} (${s.slice(0, i)})`
}

/** La sección de arriba de una subsección («Almacén > Copetín» → «Almacén»). */
export function seccionDe(s: string): string {
  const i = s.indexOf(SEPARADOR)
  return i < 0 ? s : s.slice(0, i)
}

/** Si todo lo que le mostramos es «para toda la tienda» (H-160): eligió
 *  secciones y ninguna campaña es de ellas (ni de sus marcas ni de su foco).
 *  Entonces la pantalla se lo dice primero, para que no crea que una promo
 *  general es «lo suyo». Sin secciones elegidas o sin campañas, no. */
export function soloGenerales(
  campanas: Pick<CampanaDelComercial, 'por_que'>[], perfil: Pick<PerfilComercial, 'secciones'> | null | undefined,
): boolean {
  if (!perfil?.secciones.length || !campanas.length) return false
  return campanas.every((c) => c.por_que.length > 0 && c.por_que.every((r) => r.tipo === 'general'))
}

/** «2026-12-21» → «21/12». Vacío si no es una fecha. */
export function diaCorto(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '')
  return m ? `${m[3]}/${m[2]}` : ''
}

/** Cuántos días faltan para `hasta` desde `hoy` (0 = termina hoy; negativo = ya terminó), o null. */
export function diasQueFaltan(hasta: string | null | undefined, hoy: string): number | null {
  if (!diaCorto(hasta) || !hasta) return null
  const a = Date.parse(`${hasta.slice(0, 10)}T00:00:00Z`)
  const b = Date.parse(`${hoy.slice(0, 10)}T00:00:00Z`)
  if (Number.isNaN(a) || Number.isNaN(b)) return null
  return Math.round((a - b) / 86_400_000)
}

/** «$ 1.299» / «US$ 12,50»: como se escriben los precios en Uruguay. */
export function precioDicho(moneda: string | null | undefined, precio: number | null | undefined): string {
  if (precio == null || !Number.isFinite(precio)) return ''
  const entero = Number.isInteger(precio)
  const numero = precio.toLocaleString('es-UY', { minimumFractionDigits: entero ? 0 : 2, maximumFractionDigits: 2 })
  const signo = (moneda || '$').trim()
  return `${signo} ${numero}`
}

/** El descuento entre el precio de antes y el de ahora, redondeado («-25%»), o vacío. */
export function descuentoDicho(precio: number | null | undefined, antes: number | null | undefined): string {
  if (precio == null || antes == null || !(antes > precio) || precio <= 0) return ''
  const pct = Math.round((1 - precio / antes) * 100)
  return pct >= 1 ? `-${pct}%` : ''
}

/** Si el perfil todavía no dice nada (para invitar a armarlo). */
export function perfilVacio(p: PerfilComercial | null | undefined): boolean {
  if (!p) return true
  return !p.quien_soy.trim() && !p.secciones.length && !p.marcas.length && !p.foco.length && !p.cadenas.length
}

/** Agrega sin repetir (sin importar mayúsculas), con tope. Pura. */
export function sumar(lista: string[], nuevos: string[], tope = 30): string[] {
  const out = [...lista]
  const ya = new Set(out.map(x => x.toLocaleLowerCase('es')))
  for (const n of nuevos) {
    const t = n.trim().replace(/\s+/g, ' ')
    if (!t || ya.has(t.toLocaleLowerCase('es'))) continue
    ya.add(t.toLocaleLowerCase('es'))
    out.push(t)
  }
  return out.slice(0, tope)
}

/** Las subsecciones que coinciden con lo que se escribe (sin tildes), sin las ya elegidas. */
export function buscarSecciones(todas: string[], texto: string, elegidas: string[], tope = 8): string[] {
  const sin = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  const q = sin(texto.trim())
  if (!q) return []
  const ya = new Set(elegidas)
  return todas.filter(s => !ya.has(s) && sin(s).includes(q)).slice(0, tope)
}

/** Un foco que se puede guardar: sección, fechas en orden y no más de 120 días. */
export function focoValido(f: FocoComercial): boolean {
  if (!f.seccion.trim()) return false
  const d = Date.parse(`${f.desde}T00:00:00Z`)
  const h = Date.parse(`${f.hasta}T00:00:00Z`)
  if (Number.isNaN(d) || Number.isNaN(h) || h < d) return false
  return (h - d) / 86_400_000 <= 120
}
