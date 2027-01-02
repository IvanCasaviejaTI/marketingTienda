'use client'
// ---------------------------------------------------------------------------
// Entregas por fases con rondas de corrección.
//
// Pedido de Ivan (15/11/2026): "Una tarea tiene fase 1, fase 2, fase 3…; se
// entrega, se aprueba o vuelve con correcciones, la agencia devuelve con las
// correcciones aplicadas, puede volver otra vez, hasta que se aprueba". Como
// las tarjetas de Trello con la agencia, pero adentro de la tarea.
//
// Ivan dice que COR (la referencia) "es espantoso y poco intuitivo, la gente
// se traba". Por eso todo lo de acá apunta a una sola cosa: que el próximo
// paso esté siempre a la vista ("Te toca: revisar lo que mandó Publicis") y
// que haya pocos botones. Desde el 26/11/2026, sin números: ver "Sin números".
//
// Las reglas (a quién le toca, cuándo se aprueba) las decide el servidor:
// backend/app/services/entregas.py. Acá están los nombres, el formulario del
// pedido según el tipo de pieza y la compresión de las imágenes.
// ---------------------------------------------------------------------------

import { medidasDeImagen, primeras, type Pieza } from './piezas'
import { extensionDe, extensionPorBytes } from './nombres'
import type { ContextoDeNomenclatura, NomenclaturaDeArchivo } from './nomenclatura'
import type { Adjunto } from './adjuntos'

export type TipoPieza = 'cenefa' | 'mailing' | 'banner' | 'redes' | 'otro'
/** Las columnas del tablero: le toca a la agencia, a un aprobador, volvió, terminó. */
export type MomentoEntrega = 'produccion' | 'revision' | 'cambios' | 'aprobada'
export type EstadoFase = 'pendiente' | 'en-curso' | 'aprobada'
/** 'reemplazada' (25/11/2026): la agencia mandó otra antes de que la
 *  revisaran ("ir y venir"); queda en el historial y nadie la decide. */
export type EstadoVersion = 'revision' | 'aprobada' | 'cambios' | 'avanzar' | 'reemplazada'
/** Se sacó «Aprobado con cambios» (19/11/2026), que confundía. Con marcas la
 *  pieza vuelve a la agencia; sin marcas, «Avanzar» (25/11/2026: el OK a esa
 *  ronda para que siga con lo que falta, sin cerrar nada) o «Aprobar y
 *  terminar». El servidor hace lo mismo. */
export type TipoDecision = 'aprobada' | 'cambios' | 'avanzar'

/** Las columnas del tablero estilo Trello (16/11/2026). La calcula el
 *  servidor (backend/app/services/entregas.py: columna_de). */
export type Columna = 'ingresado' | 'en-proceso' | 'esperando' | 'finalizado' | 'archivado'

/** Quién hace la tarjeta: una agencia de la plataforma, una de afuera (con
 *  quién del equipo carga sus entregas) o alguien de Tienda. */
export type QuienLaHace = { tipo: 'agencia' | 'fuera' | 'tienda'; nombre: string | null; carga?: string | null }

/** Lo que viaja con cada tarea en /calendario/datos: sin imágenes ni historia. */
export type ResumenEntrega = {
  tipoPieza: TipoPieza
  momento: MomentoEntrega
  /** En qué columna del tablero está. */
  columna?: Columna
  /** La última ronda de la fase actual (0 = todavía no se entregó nada).
   *  Sigue por dentro (el orden, comparar, las métricas): desde el 26/11/2026
   *  no se le muestra a nadie (ver `fechaDelEnvio`). */
  ronda: number
  faseActual: string | null
  aprobadorDeTurno: number | null
  aprobadores: number[]
  /** `motivo`: lo que hay que cambiar, si la fase la abrió una devolución.
   *  `automatica` (26/11/2026): la armó la plataforma («Pedido», «Reabierta
   *  el 26/11» y las viejas «Entrega N»): no se nombra. Un servidor de antes
   *  no la manda: ver `esFaseAutomatica`. */
  fases: { id: string; nombre: string; estado: EstadoFase; rondas: number; motivo?: string | null; automatica?: boolean }[]
}

export type Marca = {
  id: string
  numero: number
  imagenId: string
  /** De 0 a 1, relativos al ancho y al alto de la imagen. */
  x: number
  y: number
  texto: string
  // Antes había dos tipos de marca ('cambio' y 'ajuste', la de «Aprobado con
  // cambios»). Desde el 19/11/2026 toda marca es un cambio que vuelve a la
  // agencia: el tipo ya no se mira (si el servidor lo manda, se ignora).
  autor: number | null
  corregida: boolean
  corregidaEn: string | null
}

export type Decision = {
  aprobador: number | null
  decididoPor: number | null
  orden: number
  /** 'aprobada-con-cambios' solo llega en rondas de antes del 19/11/2026,
   *  cuando existía: se lee como aprobada (ver etiquetaDecision). */
  decision: TipoDecision | 'aprobada-con-cambios'
  comentario: string | null
  /** Solo para el equipo. A una cuenta externa (la agencia) no le llega ni la clave. */
  notaInterna?: string | null
  fecha: string | null
}

/** Una imagen de un envío. `ancho` y `alto` (26/11/2026): cuánto mide la
 *  guardada (la de 1600 px), para comparar cada pieza con la anterior de su
 *  misma medida (lib/calendario/comparar.ts). Un servidor de antes no los
 *  manda, y tampoco van si no se pudo leer el tamaño. */
export type ImagenDeVersion = {
  id: string; orden: number; purgada: boolean; ancho?: number | null; alto?: number | null
  /** De qué archivo del envío es (02/12/2026; null en las de antes). */
  archivo?: string | null
}

/** Un archivo de un envío con el nombre que le puso la plataforma (02/12/2026,
 *  Ivan: «los nombres de los archivos deben ser descriptivos realmente de lo
 *  que son esos banners»): «Header (web) 1920x416.png», con el nombre con el
 *  que llegó, su tamaño ORIGINAL, la pieza del pedido que es, si coincide con
 *  alguna medida del pedido (null: no se puede saber) y el SKU del producto. */
export type ArchivoDeVersion = {
  id: string
  nombre: string
  original: string
  origen: 'suelta' | 'zip'
  clase: 'imagen' | 'pdf' | 'video'
  ancho: number | null
  alto: number | null
  pieza: string | null
  coincide: boolean | null
  sku: string | null
  /** La ficha (31/12/2026, ver ficha.ts): lo que pesa el ORIGINAL, en bytes,
   *  y su tipo («image/png», «image/svg+xml»). Null en los de antes (y un
   *  servidor de antes no los manda). */
  peso?: number | null
  tipo?: string | null
  /** El control de la nomenclatura (31/12/2026): si el nombre con que llegó
   *  la seguía, si mide lo que pide su pieza y si va en su formato, con el
   *  porqué en palabras. Null en lo nombrado antes; un servidor de antes no
   *  lo manda. */
  nomenclatura?: NomenclaturaDeArchivo | null
  /** Imagen por imagen (31/12/2026, ver veredictos.ts): cómo quedó en este
   *  envío («aprobada», «cambios» o null: sin revisar, o revisado de la forma
   *  de antes), lo que se le escribió (lo ve la agencia), quién y cuándo.
   *  `veniaAprobada`: es arrastrado (viene aprobado de antes) y nadie lo volvió
   *  a mirar. `anterior`: el archivo del envío anterior que reemplaza (o, si
   *  es arrastrado, el mismo de antes). Un servidor de antes no los manda. */
  veredicto?: Veredicto | null
  comentarioVeredicto?: string | null
  veredictoPor?: number | null
  veredictoEl?: string | null
  veniaAprobada?: boolean
  anterior?: string | null
  arrastrado?: boolean
}

/** Lo que dijo quien revisa de un archivo (31/12/2026). */
export type Veredicto = 'aprobada' | 'cambios'

/** Un archivo que viene aprobado de un envío anterior (31/12/2026, Ivan: «lo
 *  que estaba bien se sigue arrastrando en los siguientes envíos»): no se
 *  volvió a mandar; sus imágenes son las del original. */
export type ArchivoArrastrado = ArchivoDeVersion & { imagenes: ImagenDeVersion[] }

/** El ZIP que vino con la ronda, tal cual lo mandó la agencia (19/11/2026):
 *  el original, que se baja desde la ficha. `guardado` en false: la base
 *  estaba llena y no se guardó (la entrega quedó igual). Desde el 02/12/2026
 *  se guarda con los archivos de adentro renombrados y se llama «<Acción> -
 *  <Tipo> - dd-mm-aaaa.zip»: `nombreOriginal` es el que traía; `renombrado`
 *  en true, que se cambió algún nombre de adentro; en false, que no se pudo
 *  renombrar (con contraseña o un formato raro); null, que no había nada que
 *  cambiar (o es de antes). */
export type ZipDeVersion = {
  nombre: string; tamano: number; guardado: boolean; fecha: string | null
  nombreOriginal?: string | null; renombrado?: boolean | null
}

export type Version = {
  id: string
  faseId: string
  ronda: number
  estado: EstadoVersion
  subidaPor: number | null
  fecha: string | null
  decididaEl: string | null
  comentario: string | null
  link: string | null
  corregidas: string[]
  imagenes: ImagenDeVersion[]
  /** Cada archivo del envío con su nombre (02/12/2026): vacía en los de antes. */
  archivos?: ArchivoDeVersion[]
  /** Lo que viene aprobado de antes, sin volver a mandarlo (31/12/2026). */
  arrastrados?: ArchivoArrastrado[]
  /** Si la ronda vino con un ZIP (un servidor de antes no lo manda). */
  zip?: ZipDeVersion | null
  /** Las piezas del pedido que no venían en la ronda (21/11/2026): sus
   *  nombres ("Header (mobile)"), y lo que escribió quien entrega en «¿Por
   *  qué no va todo?». Vacía: se midió y no faltaba nada. Null (o sin
   *  mandar): no se pudo medir, o es de antes; no se sabe (H-035). */
  faltan?: string[] | null
  porQueFaltan?: string | null
  decisiones: Decision[]
  marcas: Marca[]
}

export type FaseDetalle = {
  id: string
  orden: number
  nombre: string
  estado: EstadoFase
  aprobadaEl: string | null
  /** Si la abrió una devolución después de aprobada (17/11/2026): lo que hay
   *  que cambiar y quién lo pidió. `abiertaEl` (26/11/2026): cuándo, para
   *  «Reabierta el 26/11: …» (un servidor de antes no lo manda). */
  motivo?: string | null
  abiertaPor?: number | null
  abiertaEl?: string | null
  /** La armó la plataforma: no se nombra (ver `esFaseAutomatica`). */
  automatica?: boolean
  versiones: Version[]
}

export type AccionDeTarjeta = {
  id: string; mundo: string; nombre: string; color: string | null; desde: string; hasta: string
  /** Una tarjeta sin acción, creada desde Tableros (24/11/2026): se nombra
   *  "Sin acción" y no hay ficha de acción que abrir. */
  sinAccion?: boolean
}

export type DetalleEntregas = {
  /** Resumen de lo que se ve en la tarjeta: si cambia, cambió algo (20/11/2026). */
  huella?: string
  tarea: {
    id: string; titulo: string; descripcion: string | null; estado: string
    asignadoA: number | null; vence: string | null; creadoPor: number | null
    /** El responsable de Tienda, si la hace una agencia (0090). */
    responsable?: number | null
    ancla?: 'inicio' | 'fin' | null; anclaDias?: number | null
    /** El tipo de tarea (Banners, Cenefas…), lo tildado y los datos de más. */
    tipo?: string | null; opciones?: string[]; detalles?: Record<string, string | number>
    /** Lo pedido con sus medidas: "Banners: Header (web 1920×416 · mobile 640×260)". */
    pedido?: string | null
    /** Lo pedido, una pieza por medida (21/11/2026): con esto el formulario
     *  de entrega ve solo si falta alguna (lib/calendario/piezas.ts). */
    piezas?: Pieza[]
    /** La base del nombre de un archivo que no es de ninguna pieza
     *  («Banners», «Cenefas A4»; 02/12/2026, ver nombres.ts). Un servidor de
     *  antes no lo manda: entonces no se muestran los nombres. */
    nombreBase?: string
    /** La nomenclatura (31/12/2026): el material de la tarjeta, la acción y el
     *  mes que llevan los nombres. Un servidor de antes no lo manda: entonces
     *  se nombra como antes. */
    nomenclatura?: ContextoDeNomenclatura
    quienLaHace?: QuienLaHace
  }
  accion: AccionDeTarjeta & { seccion: string }
  tipoPieza: TipoPieza
  brief: Record<string, string | number>
  aprobadores: number[]
  /** Si cada archivo que se manda lleva el SKU del producto (02/12/2026: las
   *  de Destacados, y las que el equipo marcó en «Editar»), y si lo pide el
   *  tipo (en Destacados no se puede apagar). */
  pideSku?: boolean
  pideSkuFijo?: boolean
  resumen: ResumenEntrega
  fases: FaseDetalle[]
  /** id (como texto) -> nombre */
  personas: Record<string, string>
  columna?: Columna
  puedo: {
    /** Entregar: también esperando feedback (la nueva reemplaza a la que espera, 25/11/2026). */
    entregar: boolean; decidir: boolean; comoRespaldo: boolean; configurar: boolean
    /** Sumar archivos a la versión que espera, mientras nadie la decidió (25/11/2026). */
    sumar?: boolean
    /** Reabrir una pieza ya aprobada con un texto (por dentro abre otra fase). */
    devolver?: boolean
    /** Si ve lo que encontró la IA (aprobadores y quien gestiona; nunca quien entrega). */
    verRevisionIA?: boolean
    /** A qué columnas del tablero la puede llevar. */
    mover?: Columna[]
  }
  /** `bytesZip`: el tope del ZIP de la entrega (19/11/2026; un servidor de antes no lo manda). */
  limites: { imagenes: number; bytesImagen: number; marcas: number; bytesZip?: number }
  /** La conversación de la tarjeta, al costado como en Trello (17/11/2026). */
  comentarios?: ComentarioDeTarjeta[]
  /** Los archivos del pedido (24/11/2026), también los de la tarea de la que cuelga. */
  adjuntos?: Adjunto[]
  puedoAdjuntar?: boolean
}

export type ComentarioDeTarjeta = {
  id: string
  autor: number | null
  autorNombre: string | null
  /** Puede venir vacío si el comentario es solo archivos (01/12/2026). */
  texto: string
  fecha: string | null
  /** Si lo escribió quien mira. */
  mio: boolean
  /** A qué comentario de la tarjeta responde (01/12/2026; un servidor de
   *  antes no lo manda). */
  respuestaA?: string | null
  /** Los ids de las personas mencionadas con @ que el servidor dio por
   *  buenas: sus nombres (en `personas`) son los que se resaltan. */
  menciones?: number[]
  /** Lo adjuntado (01/12/2026): se baja por la ruta de los adjuntos del pedido. */
  adjuntos?: AdjuntoDeComentario[]
}

/** Un archivo de un comentario, sin los bytes (el sistema de adjuntos del
 *  pedido, 0089; ver lib/calendario/adjuntos.ts). */
export type AdjuntoDeComentario = { id: string; nombre: string; tipo: string; tamano: number }

/** Una tarjeta del tablero, de "Mis tareas" o del buscador. Liviana: la
 *  miniatura va por id (se pide cuando la tarjeta se ve) y nada de historia. */
export type Tarjeta = {
  tareaId: string
  titulo: string
  estado: string
  columna: Columna
  /** En proceso porque volvió con cambios (se ve en la tarjeta). */
  volvioConCambios: boolean
  /** Se archivó sin aprobarse (se canceló): no se entrega ni se revisa. */
  cancelada?: boolean
  vence: string | null
  ancla?: 'inicio' | 'fin' | null
  anclaDias?: number | null
  tipo?: string | null
  opciones?: string[]
  asignadoA: number | null
  responsable: string | null
  turno: string | null
  hace?: QuienLaHace
  accion: AccionDeTarjeta
  entrega: ResumenEntrega
  miniatura: string | null
  puedo?: { entregar: boolean; decidir: boolean; mover: Columna[] }
  archivadaEl?: string | null
  actualizada: string | null
}

export type GrupoDeMetricas = {
  clave: string | number | null
  nombre?: string
  fases: number
  rondasPromedio: number | null
  aLaPrimera: number | null
}

/** Cuánto tarda y cuántas piezas se pasan de fecha (Ivan, 20/11/2026), del
 *  total o de una agencia. Cómo se cuenta cada número: analisis_por_agencia
 *  en backend/app/services/entregas.py. */
export type TiemposDeEntrega = {
  /** Piezas con su primera entrega en el período. */
  entregadas: number
  /** Promedio de días desde que se pidió la pieza hasta su primera entrega. */
  diasHastaEntregar: number | null
  /** Piezas aprobadas enteras en el período. */
  aprobadas: number
  diasHastaAprobar: number | null
  /** % de las entregadas con vencimiento que llegaron a tiempo. */
  aTiempo: number | null
  entregaronTarde: number
  /** Hoy vencidas y le toca a quien la hace. */
  vencidas: number
  /** Las que entregaron tarde más las vencidas hoy, cada pieza una vez. */
  sePasaron: number
}

export type TiemposDeAgencia = TiemposDeEntrega & { clave: string; nombre: string }

/** El análisis de entregas (ex «Retrabajo»): GET /calendario/entregas/metricas. */
export type Metricas = {
  fases: number
  rondasPromedio: number | null
  aLaPrimera: number | null
  porTipo: GrupoDeMetricas[]
  porResponsable: GrupoDeMetricas[]
  porMundo: GrupoDeMetricas[]
  dias: number
  /** Opcionales: un servidor de antes del 20/11/2026 no los manda (Vercel y
   *  Render despliegan cada uno por su lado). */
  tiempos?: TiemposDeEntrega
  porAgencia?: TiemposDeAgencia[]
}

// ---------------------------------------------------------------------------
// El pedido a la agencia (brief), según el tipo de pieza
// ---------------------------------------------------------------------------
// Es el mismo formulario que valida el servidor (CAMPOS_DEL_BRIEF en
// backend/app/services/entregas.py): si cambia, cambia en los dos.

export type CampoBrief = {
  clave: string
  etiqueta: string
  tipo: 'texto' | 'numero' | 'fecha' | 'url' | 'largo' | 'opciones'
  opciones?: string[]
  placeholder?: string
  /** Lo que ocupa en la grilla de dos columnas de la notebook. */
  entero?: boolean
}

/** El texto libre: está en todos los tipos. Lo va a poder llenar el dictado por voz. */
export const CAMPO_DETALLE: CampoBrief = {
  clave: 'detalle', etiqueta: 'Qué se necesita (texto libre)', tipo: 'largo', entero: true,
  placeholder: 'Contale a la agencia lo que no entra en los otros campos: tono, referencias, qué no puede faltar…',
}

export const TIPOS_DE_PIEZA: { tipo: TipoPieza; nombre: string; fases: string[]; campos: CampoBrief[] }[] = [
  {
    tipo: 'cenefa', nombre: 'Cenefa', fases: ['Boceto', 'Arte final'],
    campos: [
      { clave: 'medidas', etiqueta: 'Medidas', tipo: 'texto', placeholder: 'Ej: A4 apaisada, 3xA4' },
      { clave: 'cantidad', etiqueta: 'Cantidad', tipo: 'numero', placeholder: 'Ej: 120' },
      { clave: 'precio', etiqueta: 'Precio', tipo: 'texto', placeholder: 'Ej: $ 199 o 2x1' },
      { clave: 'vigenciaDesde', etiqueta: 'Vigencia desde', tipo: 'fecha' },
      { clave: 'vigenciaHasta', etiqueta: 'Vigencia hasta', tipo: 'fecha' },
      { clave: 'legales', etiqueta: 'Legales', tipo: 'largo', entero: true, placeholder: 'Ej: Válido hasta agotar stock. No acumulable.' },
    ],
  },
  {
    tipo: 'mailing', nombre: 'Email marketing (EMM)', fases: ['Boceto', 'Arte final'],
    campos: [
      { clave: 'asunto', etiqueta: 'Asunto', tipo: 'texto', entero: true, placeholder: 'Ej: ¡Llegó la Navidad a Tienda Inglesa!' },
      { clave: 'segmento', etiqueta: 'Segmento', tipo: 'texto', placeholder: 'Ej: Clientes Club con compras en 2026' },
      { clave: 'fechaEnvio', etiqueta: 'Fecha de envío', tipo: 'fecha' },
      { clave: 'llamado', etiqueta: 'Llamado a la acción', tipo: 'texto', entero: true, placeholder: 'Ej: Comprá online' },
    ],
  },
  {
    tipo: 'banner', nombre: 'Banner web', fases: ['Boceto', 'Arte final', 'Adaptaciones'],
    campos: [
      { clave: 'medidas', etiqueta: 'Medidas', tipo: 'texto', placeholder: 'Ej: 1920x480 y 768x768' },
      { clave: 'link', etiqueta: 'Link de destino', tipo: 'url', placeholder: 'https://www.tiendainglesa.com.uy/…' },
      { clave: 'desde', etiqueta: 'Desde', tipo: 'fecha' },
      { clave: 'hasta', etiqueta: 'Hasta', tipo: 'fecha' },
    ],
  },
  {
    tipo: 'redes', nombre: 'Redes', fases: ['Boceto', 'Arte final', 'Adaptaciones'],
    campos: [
      { clave: 'formato', etiqueta: 'Formato', tipo: 'opciones', opciones: ['Post', 'Story', 'Reel', 'Carrusel'] },
      { clave: 'fecha', etiqueta: 'Fecha de publicación', tipo: 'fecha' },
      { clave: 'copy', etiqueta: 'Copy', tipo: 'largo', entero: true, placeholder: 'El texto que acompaña la publicación' },
    ],
  },
  { tipo: 'otro', nombre: 'Otro', fases: ['Boceto', 'Arte final'], campos: [] },
]

export function tipoDePieza(tipo: string | null | undefined) {
  return TIPOS_DE_PIEZA.find(t => t.tipo === tipo) ?? TIPOS_DE_PIEZA[TIPOS_DE_PIEZA.length - 1]
}

/** Todos los campos del formulario de un tipo, con el texto libre al final. */
export function camposDe(tipo: TipoPieza): CampoBrief[] {
  return [...tipoDePieza(tipo).campos, CAMPO_DETALLE]
}

// ---------------------------------------------------------------------------
// Cómo se dice
// ---------------------------------------------------------------------------

export const COLUMNAS: { momento: MomentoEntrega; titulo: string; bajada: string }[] = [
  { momento: 'produccion', titulo: 'En producción', bajada: 'Le toca a la agencia' },
  { momento: 'revision', titulo: 'Para revisar', bajada: 'Le toca a un aprobador' },
  { momento: 'cambios', titulo: 'Con cambios', bajada: 'Volvió a la agencia' },
  { momento: 'aprobada', titulo: 'Aprobadas', bajada: 'Últimos 30 días' },
]

export const TONO_MOMENTO: Record<MomentoEntrega, string> = {
  produccion: 'bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-200',
  revision: 'bg-amber-100 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200',
  cambios: 'bg-rose-100 text-rose-800 dark:bg-rose-500/15 dark:text-rose-200',
  aprobada: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-200',
}

export const ETIQUETA_DECISION: Record<TipoDecision, string> = {
  aprobada: 'Aprobó',
  cambios: 'Pidió cambios',
  avanzar: 'Dio el OK para avanzar',
}

/** Qué decidió alguien, para leer: "Pidió cambios" o "Aprobó". Una ronda
 *  vieja puede traer «Aprobado con cambios» (sacada el 19/11/2026): se lee
 *  como aprobada, que es lo que fue. */
export function etiquetaDecision(decision: Decision['decision']): string {
  if (decision === 'cambios' || decision === 'avanzar') return ETIQUETA_DECISION[decision]
  return ETIQUETA_DECISION.aprobada
}

/**
 * Si a quien la hace le dieron el OK para avanzar (25/11/2026): le toca
 * entregar y la fase en curso ya tiene rondas. Solo pasa después de
 * «Avanzar»: con cambios el momento es 'cambios', y una fase nueva arranca
 * sin rondas. Lo mismo que reglas.con_ok en el servidor. Pura.
 */
export function conOk(resumen: Pick<ResumenEntrega, 'momento' | 'ronda'>): boolean {
  return resumen.momento === 'produccion' && resumen.ronda > 0
}

/**
 * El botón grande al revisar (Ivan, 25/11/2026): «Avanzar», salvo que ya
 * estén todas las piezas del pedido; ahí, «Aprobar y terminar». Se sabe que
 * están todas cuando el pedido tiene piezas, la versión trae una imagen por
 * pieza (hasta el tope de imágenes: lo demás viene en el ZIP) y la
 * plataforma midió al entregar que no falta ninguna (`faltan` vacía; null o
 * sin mandar es que no se pudo medir). Si no se sabe, Avanzar: no cierra
 * nada. Lo mismo mira el servidor (reglas.vinieron_todas). Pura.
 *
 * H-035 de la auditoría del 25/11/2026: decía «Ya están todas las piezas del
 * pedido» con el carrito sin venir. «No falta nada» y «no se pudo medir» (un
 * ZIP que acá no se lee, uno con el folleto en PDF: el servidor llena la
 * versión con sus páginas) llegaban igual, como la lista vacía. Desde el
 * 26/11/2026 la lista vacía es solo lo medido. Una imagen por pieza queda
 * de resguardo: por ejemplo, si al pedido le sumaron piezas después de que
 * se entregó.
 */
export function botonGrandeAlRevisar(
  piezasPedidas: number, imagenes: number, faltan: readonly string[] | null | undefined, tope = Infinity,
): 'avanzar' | 'terminar' {
  const alcanzan = imagenes > 0 && imagenes >= Math.min(piezasPedidas, tope)
  const seMidioYNoFalta = faltan != null && faltan.length === 0
  return piezasPedidas > 0 && alcanzan && seMidioYNoFalta ? 'terminar' : 'avanzar'
}

/**
 * Si «Avanzar» se frena para pedir que se diga qué falta: ya vinieron todas
 * las piezas del pedido (el botón grande es «Aprobar y terminar») y el
 * comentario para la agencia está vacío. Avanzar es seguir con lo que
 * falta: si la plataforma no ve nada que falte, lo tiene que decir quien
 * revisa. Lo mismo controla el servidor (reglas.vinieron_todas). Pura.
 *
 * H-036 de la auditoría del 25/11/2026: con todas las piezas, «¿Falta algo?
 * Avanzar» le decía a la agencia «Te dieron el OK: entregá lo que falta» y
 * no faltaba nada: una ronda de más y una agencia que no sabe qué mandar.
 */
export function avanzarSinDecirQueFalta(grande: 'avanzar' | 'terminar', comentario: string): boolean {
  return grande === 'terminar' && !comentario.trim()
}

/**
 * Lo que dice el aviso verde después de pedir cambios (H-097, 01/12/2026:
 * pidiendo cambios solo con un comentario, sin marcas, decía «volvió a la
 * agencia con tus marcas»). A quién vuelve: la agencia por su nombre, o la
 * persona de Tienda que la hace; si no se sabe, «quien la hace». Pura.
 */
export function textoAlPedirCambios(marcas: number, aQuien: string | null | undefined): string {
  const quien = aQuien?.trim() || 'quien la hace'
  if (marcas <= 0) return `Listo: volvió a ${quien} con tu comentario.`
  return `Listo: volvió a ${quien} con ${marcas === 1 ? 'tu marca' : `tus ${marcas} marcas`}.`
}

/**
 * Quiénes decidieron un envío para que quedara como está (H-113, 26/11/2026:
 * la línea decía «Aprobada · Agencia de prueba» y no se sabía quién de
 * Tienda la había aprobado; Martina: «yo no aprobé nada, ¿quién la
 * aprobó?»). Las decisiones del mismo tipo que su estado (aprobada: todos
 * los de la cadena que la aprobaron, en orden; con cambios u OK para
 * avanzar: quien lo hizo), cada persona una vez: quien decidió como
 * respaldo, si fue otra. `fecha`: la de la última. Null si el envío no
 * está decidido (en revisión, reemplazado) o no tiene decisiones (datos
 * viejos). Pura.
 */
export function quienesDecidieron(
  version: Pick<Version, 'estado' | 'decisiones'>,
): { personas: number[]; fecha: string | null } | null {
  const tipo: TipoDecision | null = version.estado === 'aprobada' || version.estado === 'cambios' || version.estado === 'avanzar'
    ? version.estado : null
  if (!tipo) return null
  const deEsas = [...version.decisiones]
    .map((d, i) => ({ d, i }))
    .filter(({ d }) => (d.decision === 'aprobada-con-cambios' ? 'aprobada' : d.decision) === tipo)
    .sort((a, b) => (a.d.orden - b.d.orden) || (a.i - b.i))
    .map(({ d }) => d)
  if (deEsas.length === 0) return null
  const personas: number[] = []
  for (const d of deEsas) {
    const quien = d.decididoPor ?? d.aprobador
    if (quien != null && !personas.includes(quien)) personas.push(quien)
  }
  return { personas, fecha: deEsas[deEsas.length - 1].fecha }
}

/** «Aprobar y terminar» solo si aprobar termina de verdad: es la última fase
 *  y no queda nadie después en la cadena. Si no, «Aprobar». Pura. */
export function textoDeAprobar(esUltimaFase: boolean, quedanDespuesEnLaCadena: number): string {
  return esUltimaFase && quedanDespuesEnLaCadena <= 0 ? 'Aprobar y terminar' : 'Aprobar'
}

/**
 * Si hay que preguntar antes de aprobar: al aprobar una versión a la que le
 * faltan piezas del pedido. Devuelve cuántas son, las primeras y cuántas
 * otras, para decirlas en la pregunta («Falta 1 pieza del pedido: Carrito.
 * ¿Aprobar igual?»; si son muchas, «…: Carrito, Checkout, Cocardas y 7
 * más»); null si no hay que preguntar. Se corta como los chips (primeras):
 * «y 1 más» ocupa lo mismo que nombrarla. Pura.
 *
 * H-023 de la auditoría del 25/11/2026: «¿Ya está todo? Aprobar y terminar»
 * aprobaba sin preguntar con «Falta 1 pieza del pedido» en rojo al lado, y
 * la pieza no llegaba nunca. Avanzar no pregunta: es justo para eso.
 */
export function faltanAlAprobar(
  decision: TipoDecision, faltan: readonly string[] | null | undefined, tope = 3,
): { count: number; piezas: string; otras: number } | null {
  if (decision !== 'aprobada' || !faltan?.length) return null
  const { vistas, resto } = primeras(faltan, tope)
  return { count: faltan.length, piezas: vistas.join(', '), otras: resto }
}

/**
 * Si hay que preguntar antes de dar el OK a una ronda que vino solo con un
 * link: nadie lo abrió desde la revisión. Con imágenes, o si ya se abrió el
 * link, no pregunta; al pedir cambios, tampoco. Pura.
 *
 * H-135 del Escuadrón (01/12/2026): una entrega que era solo un link de
 * WeTransfer se aprobaba con «Aprobar y terminar» sin que nada advirtiera que
 * nadie vio la pieza, y así puede ir a imprenta o a la web sin revisar.
 */
export function preguntarSinAbrir(
  decision: TipoDecision, imagenes: number, link: string | null | undefined, abrio: boolean,
): boolean {
  return (decision === 'aprobada' || decision === 'avanzar') && imagenes === 0 && !!link?.trim() && !abrio
}

// ---------------------------------------------------------------------------
// Sin números (Ivan, 25-26/11/2026: "eliminar «entrega 1, entrega 2,
// entrega 3…»")
// ---------------------------------------------------------------------------
// Con la agencia se trabaja por partes: primero un key visual o una placa
// para probar; aprobada, las adaptaciones; después otras piezas que no tienen
// que ver con las anteriores (los sliders). «Versión 3» o «Entrega 2» no
// dicen nada de eso. La ronda y las fases siguen por dentro (el orden,
// comparar, las métricas, el reuso del control previo); a la gente se le dice
// qué y cuándo: «Envío del 26/11, 14:32», «Reabierta el 26/11: …». Las fases
// que alguien armó a mano (Boceto, Arte final) sí se nombran: nombran el
// trabajo.

/** Las fases que arma la plataforma sola: la de nacer («Pedido»), la de
 *  reabrir («Reabierta el 26/11») y las de antes del 26/11/2026 («Entrega»,
 *  «Entrega 2»…). La misma regla que es_fase_automatica en el servidor. */
const FASE_AUTOMATICA = /^(?:entrega(?: \d+)?|pedido|reabierta el \d{1,2}\/\d{1,2})$/

/** Si la fase la armó la plataforma: no se le muestra a nadie. Manda lo que
 *  dice el servidor (`automatica`); uno de antes no lo manda (Vercel y Render
 *  se publican por separado) y se mira el nombre. Pura. */
export function esFaseAutomatica(fase: { nombre: string; automatica?: boolean | null }): boolean {
  if (typeof fase.automatica === 'boolean') return fase.automatica
  return FASE_AUTOMATICA.test((fase.nombre ?? '').trim().split(/\s+/).join(' ').toLowerCase())
}

/** Si las fases se nombran: cuando hay dos o más armadas a mano (Boceto, Arte
 *  final…). Ahí se ven la línea de fases y el nombre en los textos; con una
 *  sola, o solo las de la plataforma, no se nombra ninguna. Pura. */
export function seNombranLasFases(fases: readonly { nombre: string; automatica?: boolean | null }[]): boolean {
  return fases.filter(f => !esFaseAutomatica(f)).length >= 2
}

/** El nombre de una fase para mostrar («Arte final»), o null si no se nombra. Pura. */
export function nombreDeFase(
  fase: { nombre: string; automatica?: boolean | null } | null | undefined,
  fases: readonly { nombre: string; automatica?: boolean | null }[],
): string | null {
  return fase && seNombranLasFases(fases) && !esFaseAutomatica(fase) ? fase.nombre : null
}

/** La línea corta del estado de una fase armada a mano (la línea de fases). */
export function estadoDeFase(
  fase: ResumenEntrega['fases'][number], resumen: ResumenEntrega,
): { texto: string; tono: 'hecha' | 'actual' | 'cambios' | 'pendiente' } {
  if (fase.estado === 'aprobada') return { texto: fase.rondas === 1 ? 'Aprobada a la primera' : 'Aprobada', tono: 'hecha' }
  if (fase.estado === 'pendiente') return { texto: 'Pendiente', tono: 'pendiente' }
  if (resumen.momento === 'revision') return { texto: 'En revisión', tono: 'actual' }
  if (resumen.momento === 'cambios') return { texto: 'Con cambios', tono: 'cambios' }
  if (conOk(resumen)) return { texto: 'Con el OK · falta lo demás', tono: 'actual' }
  return { texto: 'En producción', tono: 'actual' }
}

/**
 * El próximo paso en la vista de UNA tarjeta, donde el servidor dice si la
 * persona puede decidir. Si la cadena dice que le toca pero lo mandó ella,
 * no es su turno: nadie aprueba lo que mandó (17/11/2026: antes decía «Te
 * toca: revisar» y no aparecía ningún botón). Las listas (tablero, ficha,
 * Mis tareas) no tienen ese dato y muestran el turno de la cadena.
 */
export function pasoEnLaVista(paso: ProximoPaso, puedeDecidir: boolean, laSubioYo: boolean): ProximoPaso {
  if (paso.accion === 'revisar' && !puedeDecidir && laSubioYo) {
    return {
      texto: 'Lo mandaste vos: lo revisa otra persona del equipo (nadie aprueba lo que mandó)',
      accion: null, aQuien: 'otro',
    }
  }
  return paso
}

export type ProximoPaso = {
  /** «Te toca: revisar lo que mandó Publicis» */
  texto: string
  /** Lo que hace el botón principal, si es la persona que mira la que tiene que hacer algo. */
  accion: 'entregar' | 'revisar' | null
  /** Si le toca a quien mira (se destaca), a otra persona o a nadie. */
  aQuien: 'vos' | 'otro' | 'nadie'
}

/**
 * El próximo paso, dicho para quien mira. Es lo primero que se ve en la
 * tarea, en el tablero y en "Mis tareas": la respuesta a "¿y ahora qué?".
 *
 * Sin números desde el 26/11/2026: «Te toca: mandar a aprobar», «corregir y
 * volver a mandar», «Te dieron el OK: mandá lo que falta», «revisar lo que
 * mandó Publicis». La fase se nombra solo si es de las armadas a mano y hay
 * varias («… (Arte final)»): «entregar Entrega 2» no le decía nada a nadie.
 */
export function proximoPaso(
  resumen: ResumenEntrega,
  responsableId: number | null,
  usuarioId: number | null,
  nombreDe: (id: number | null) => string,
  puedeDecidir = false,
  /** Para las tarjetas de una agencia (16/11/2026): si quien mira la entrega
   *  (es de la agencia de la tarjeta) y cómo se nombra a quien la hace. */
  quien: { entregoYo?: boolean; hace?: QuienLaHace | null } = {},
): ProximoPaso {
  const fase = resumen.fases.find(f => f.id === resumen.faseActual)
  if (resumen.momento === 'aprobada' || !fase) {
    return {
      texto: seNombranLasFases(resumen.fases) ? 'Aprobada: todas las fases quedaron aprobadas' : 'Finalizada: está aprobada',
      accion: null, aQuien: 'nadie',
    }
  }
  const nombre = nombreDeFase(fase, resumen.fases)
  const deFase = nombre ? ` (${nombre})` : ''
  if (resumen.momento === 'revision') {
    // Quién lo mandó: a quien la hace, «lo que mandaste»; si no, la agencia
    // (o la persona de Tienda que la hace).
    const quienManda = quien.entregoYo ? 'mandaste' : quien.hace?.nombre ? `mandó ${quien.hace.nombre}` : 'mandaron'
    const que = `revisar lo que ${quienManda}${deFase}`
    if (puedeDecidir || (usuarioId != null && resumen.aprobadorDeTurno === usuarioId)) {
      return { texto: `Te toca: ${que}`, accion: 'revisar', aQuien: 'vos' }
    }
    return {
      texto: resumen.aprobadorDeTurno != null
        ? `Le toca a ${nombreDe(resumen.aprobadorDeTurno)}: ${que}`
        : `Falta quién revise lo que ${quienManda}${deFase}`,
      accion: null, aQuien: 'otro',
    }
  }
  const ok = conOk(resumen)
  const que = resumen.momento === 'cambios' ? `corregir y volver a mandar${deFase}`
    : ok ? `mandar lo que falta${deFase}`
      : `mandar a aprobar${deFase}`
  const soyYo = quien.entregoYo ?? (usuarioId != null && responsableId === usuarioId)
  // Con el OK para avanzar (25/11/2026), a quien la hace se le dice así.
  if (soyYo && ok) return { texto: `Te dieron el OK: mandá lo que falta${deFase}`, accion: 'entregar', aQuien: 'vos' }
  if (soyYo) return { texto: `Te toca: ${que}`, accion: 'entregar', aQuien: 'vos' }
  // Una agencia (de la plataforma o de afuera) se nombra por la agencia.
  if (quien.hace && quien.hace.tipo !== 'tienda' && quien.hace.nombre) {
    return { texto: `Le toca a ${quien.hace.nombre}: ${que}`, accion: null, aQuien: 'otro' }
  }
  if (responsableId == null) return { texto: `Falta asignar quién la hace: ${que}`, accion: null, aQuien: 'nadie' }
  return { texto: `Le toca a ${nombreDe(responsableId)}: ${que}`, accion: null, aQuien: 'otro' }
}

/** Lo que se le pidió a una versión: la anterior de la misma fase sin contar
 *  las que la agencia reemplazó antes de que las revisaran (25/11/2026: sobre
 *  esas nadie pidió nada). La de antes, si volvió con cambios, tiene las
 *  marcas; si no hay, es la primera de la fase. Pura. */
export function versionConLoPedido(fases: FaseDetalle[], version: Version): Version | null {
  const fase = fases.find(f => f.id === version.faseId)
  if (!fase) return null
  return fase.versiones
    .filter(v => v.ronda < version.ronda && v.estado !== 'reemplazada')
    .sort((a, b) => b.ronda - a.ronda)[0] ?? null
}

/** La versión con la que se compara una: la anterior de la misma fase (aunque
 *  la hayan reemplazado: "tenemos el historial a mano para comparar") o, si es
 *  la primera, la aprobada de la fase anterior (Boceto → Arte final). */
export function versionAnterior(fases: FaseDetalle[], version: Version): Version | null {
  const i = fases.findIndex(f => f.id === version.faseId)
  if (i === -1) return null
  const misma = fases[i].versiones.filter(v => v.ronda < version.ronda).sort((a, b) => b.ronda - a.ronda)[0]
  if (misma) return misma
  for (let j = i - 1; j >= 0; j--) {
    const aprobada = fases[j].versiones.find(v => v.estado === 'aprobada')
    if (aprobada) return aprobada
  }
  return null
}

/**
 * Con qué se puede comparar un envío al revisar (Ivan, 26/11/2026: «en la
 * comparación deberíamos poder elegir con qué entrega comparar ese
 * material»: un triple de una categoría terminaba al lado de un genérico,
 * que era lo último que había llegado). Los envíos anteriores de la tarjeta,
 * de todas las fases, que tengan alguna imagen guardada, del más nuevo al
 * más viejo (el orden de «Lo que mandaron»). Con cuál se compara de entrada
 * lo decide `conQueComparar` (lib/calendario/comparar.ts): la anterior de la
 * misma medida o, si no hay, `versionAnterior`. Pura.
 */
export function enviosParaComparar(fases: readonly FaseDetalle[], version: Version): Version[] {
  const todos = enviosPorFecha(fases)
  const aca = todos.findIndex(e => e.version.id === version.id)
  return todos.slice(aca + 1).map(e => e.version).filter(v => v.imagenes.some(i => !i.purgada))
}

/** "19/11": el día de una versión, para el renglón de cada ronda. */
export function fechaDia(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  return `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
}

/** "15/11 14:32" */
export function fechaYHora(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  return `${dd}/${mm} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

/** El día y la hora de una fecha en Uruguay (como «Reabierta el 26/11» en el
 *  servidor), sin depender de la hora de la compu. Null si no se lee. */
function enUruguay(iso: string | null | undefined): { dia: string; mes: string; hora: string; minuto: string } | null {
  if (!iso) return null
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  try {
    const partes: Record<string, string> = {}
    for (const p of new Intl.DateTimeFormat('es-UY', {
      timeZone: 'America/Montevideo', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(d)) partes[p.type] = p.value
    return { dia: partes.day, mes: partes.month, hora: partes.hour, minuto: partes.minute }
  } catch {
    const dos = (n: number) => String(n).padStart(2, '0')
    return { dia: dos(d.getDate()), mes: dos(d.getMonth() + 1), hora: dos(d.getHours()), minuto: dos(d.getMinutes()) }
  }
}

/** «26/11, 14:32»: cuándo llegó un envío. Es como se nombra cada envío desde
 *  el 26/11/2026 («Envío del 26/11, 14:32»), en lugar de «versión 3». Pura. */
export function fechaDelEnvio(iso: string | null | undefined): string {
  const f = enUruguay(iso)
  return f ? `${f.dia}/${f.mes}, ${f.hora}:${f.minuto}` : ''
}

/** «26/11»: el día, para «Reabierta el 26/11» y «lo anterior (25/11)». Pura. */
export function diaDelEnvio(iso: string | null | undefined): string {
  const f = enUruguay(iso)
  return f ? `${f.dia}/${f.mes}` : ''
}

/** Un envío de la tarjeta, con la fase de la que es. */
export type EnvioDeLaTarjeta = { fase: FaseDetalle; version: Version }

/** Lo que mandaron, del más nuevo al más viejo y de todas las fases (también
 *  las «Entrega 2» de antes del 26/11/2026): el historial de la tarjeta, por
 *  fecha. Si dos tienen la misma fecha (o no tienen), por fase y por ronda. Pura. */
export function enviosPorFecha(fases: readonly FaseDetalle[]): EnvioDeLaTarjeta[] {
  const cuando = (v: Version) => {
    const t = v.fecha ? Date.parse(v.fecha) : NaN
    return Number.isNaN(t) ? -Infinity : t
  }
  return fases
    .flatMap(f => f.versiones.map(v => ({ fase: f, version: v })))
    .sort((a, b) => (cuando(b.version) - cuando(a.version)) || (b.fase.orden - a.fase.orden) || (b.version.ronda - a.version.ronda))
}

/** Lo que se pidió al reabrir una pieza aprobada: cuándo («26/11», si se
 *  sabe), qué y quién. `actual`: es lo que hay que hacer ahora. */
export type Reapertura = { faseId: string; dia: string | null; motivo: string; abiertaPor: number | null; actual: boolean }

/** Cada vez que se reabrió la pieza (17/11/2026), en el orden en que pasó:
 *  van con el pedido, porque son otro pedido («Reabierta el 26/11: cambió el
 *  precio»). Hasta el 26/11/2026 eran fases «Entrega 2», «Entrega 3»…: se
 *  muestran igual, por su fecha. El día sale de `abiertaEl` (un servidor de
 *  antes no lo manda: del nombre «Reabierta el 26/11», o sin día). Pura. */
export function reaperturas(fases: readonly FaseDetalle[], faseActual: string | null): Reapertura[] {
  return [...fases]
    .sort((a, b) => a.orden - b.orden)
    .filter(f => (f.motivo ?? '').trim() !== '')
    .map(f => {
      const delNombre = /^reabierta el (\d{1,2})\/(\d{1,2})$/i.exec((f.nombre ?? '').trim())
      const dia = diaDelEnvio(f.abiertaEl)
        || (delNombre ? `${delNombre[1].padStart(2, '0')}/${delNombre[2].padStart(2, '0')}` : '')
      return {
        faseId: f.id, dia: dia || null, motivo: (f.motivo ?? '').trim(), abiertaPor: f.abiertaPor ?? null,
        actual: f.id === faseActual,
      }
    })
}

/** "1,6" — el promedio de rondas, con coma. */
export function numero(n: number | null, decimales = 1): string {
  if (n == null) return '—'
  return n.toFixed(decimales).replace('.', ',').replace(/,0+$/, '')
}

export function nuevoIdDeVersion(): string {
  const azar = typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID().replace(/-/g, '').slice(0, 16)
    : Math.random().toString(36).slice(2, 18)
  return `ve-${azar}`
}

// ---------------------------------------------------------------------------
// Las imágenes: se comprimen en el navegador antes de subir
// ---------------------------------------------------------------------------
// La base es de 500 MB para TODA la plataforma (Supabase gratis, y no se va a
// pagar más): una foto del teléfono pesa 3-8 MB y acá sale en 50-250 KB.
// Lado mayor 1600 px (alcanza para ver un error de tilde en una cenefa) en
// JPEG 0,75, y una miniatura de 320 px para el tablero y la historia. Lo que
// pesa cada cosa, y cuándo se borra, está en backend/app/models/entregas.py.

export const LADO_MAYOR = 1600
export const CALIDAD = 0.75
export const LADO_MINIATURA = 320
/** El tope del servidor por imagen. Comprimida, una nunca llega ni cerca. */
export const MAX_BYTES_IMAGEN = 2 * 1024 * 1024

function cargar(archivo: Blob): Promise<HTMLImageElement> {
  return new Promise((resolver, rechazar) => {
    const url = URL.createObjectURL(archivo)
    const img = new Image()
    // El navegador ya endereza la foto según su EXIF (la del teléfono sale
    // de costado si no): dibujarla en el canvas la deja derecha.
    img.onload = () => { URL.revokeObjectURL(url); resolver(img) }
    img.onerror = () => { URL.revokeObjectURL(url); rechazar(new Error('No se pudo leer la imagen')) }
    img.src = url
  })
}

function aJpeg(img: HTMLImageElement, lado: number, calidad: number): Promise<Blob> {
  const escala = Math.min(1, lado / Math.max(img.naturalWidth, img.naturalHeight))
  const ancho = Math.max(1, Math.round(img.naturalWidth * escala))
  const alto = Math.max(1, Math.round(img.naturalHeight * escala))
  const canvas = document.createElement('canvas')
  canvas.width = ancho
  canvas.height = alto
  const ctx = canvas.getContext('2d')
  if (!ctx) return Promise.reject(new Error('Este navegador no puede preparar la imagen'))
  // Un PNG con transparencia saldría con el fondo negro en JPEG: va en blanco.
  ctx.fillStyle = '#ffffff'
  ctx.fillRect(0, 0, ancho, alto)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(img, 0, 0, ancho, alto)
  return new Promise((resolver, rechazar) => {
    canvas.toBlob(b => (b ? resolver(b) : rechazar(new Error('No se pudo comprimir la imagen'))), 'image/jpeg', calidad)
  })
}

/** `ancho` y `alto`: el tamaño ORIGINAL, de antes de achicarla (21/11/2026:
 *  con eso se ve si falta alguna pieza del pedido, ver piezas.ts). Desde el
 *  02/12/2026, para el nombre de cada archivo (nombres.ts): `cabecera`, el
 *  principio del archivo original (el servidor no recibe el original y mide
 *  con esto; null si no es JPG, PNG ni WebP) y `ext`, su extensión. Desde el
 *  31/12/2026, para la ficha de cada archivo (ficha.ts): `peso`, lo que pesa
 *  el original en bytes, y `tipo`, el que le da el navegador («image/svg+xml»).
 *  Desde el 01/01/2027 (lo aprobado al Drive), `original`: el archivo entero,
 *  que viaja con la vista previa para guardarlo en el Drive si se aprueba
 *  (hasta 25 MB y lo que entre en el envío: lib/calendario/aprobados.ts). */
export type ImagenLista = {
  grande: Blob; mini: Blob; vista: string; nombre: string; ancho: number; alto: number
  cabecera?: Blob | null; ext?: string
  peso?: number; tipo?: string
  original?: Blob | null
}

/** Lo que va de cada suelta en `archivos` para la ficha (31/12/2026): lo que
 *  pesa el original y su tipo. El servidor no recibe el original (sube
 *  achicada): el peso lo sabe solo el navegador. El tipo real lo saca el
 *  servidor de la cabecera cuando puede; este es para cuando no (un SVG). */
export function datosDelOriginal(im: Pick<ImagenLista, 'peso' | 'tipo'>): { peso?: number; tipo?: string } {
  return {
    ...(typeof im.peso === 'number' && Number.isInteger(im.peso) && im.peso >= 0 ? { peso: im.peso } : {}),
    ...(im.tipo ? { tipo: im.tipo.slice(0, 100) } : {}),
  }
}

/** Lo que se prueba leer del principio del original para saber su tamaño:
 *  casi siempre alcanza con lo primero (un JPG de Photoshop trae antes el
 *  perfil de color y una miniatura). El último es MAX_BYTES_CABECERA del
 *  servidor. */
const PARTES_DE_CABECERA = [64 * 1024, 256 * 1024, 1024 * 1024, 4 * 1024 * 1024]

/** El principio del archivo original que alcanza para leer su tamaño, y su
 *  tipo real; null si no es JPG, PNG ni WebP o el tamaño no aparece. */
async function cabeceraDe(archivo: Blob): Promise<{ cabecera: Blob; ext: string | null } | null> {
  for (const tope of PARTES_DE_CABECERA) {
    const parte = archivo.slice(0, tope)
    const bytes = new Uint8Array(await parte.arrayBuffer())
    const medidas = medidasDeImagen(bytes)
    if (medidas === null) return null
    if (medidas !== 'faltan-bytes') return { cabecera: parte, ext: extensionPorBytes(bytes) }
    if (bytes.byteLength < tope) return null
  }
  return null
}

/** La extensión del original: la de su tipo real (por los primeros bytes);
 *  si no, la de su tipo; si no, la de su nombre. */
function extensionDelOriginal(archivo: File, real: string | null): string {
  if (real) return real
  const delTipo = /^image\/([a-z0-9.+-]+)$/i.exec(archivo.type)?.[1]?.toLowerCase().split('+')[0]
  if (delTipo) return delTipo === 'jpeg' ? 'jpg' : delTipo
  return extensionDe(archivo.name) || 'jpg'
}

/** La imagen lista para subir: la grande y la miniatura, en JPEG. */
export async function prepararImagen(archivo: File): Promise<ImagenLista> {
  if (!archivo.type.startsWith('image/')) throw new Error(`«${archivo.name}» no es una imagen`)
  const img = await cargar(archivo)
  const [grande, mini] = await Promise.all([aJpeg(img, LADO_MAYOR, CALIDAD), aJpeg(img, LADO_MINIATURA, 0.75)])
  if (grande.size > MAX_BYTES_IMAGEN) throw new Error(`«${archivo.name}» sigue pesando demasiado después de achicarla`)
  const leida = await cabeceraDe(archivo).catch(() => null)
  // El tamaño como lo muestra el navegador (ya derecha, según su EXIF).
  return {
    grande, mini, vista: URL.createObjectURL(mini), nombre: archivo.name, ancho: img.naturalWidth, alto: img.naturalHeight,
    cabecera: leida?.cabecera ?? null, ext: extensionDelOriginal(archivo, leida?.ext ?? null),
    peso: archivo.size, tipo: archivo.type, original: archivo,
  }
}
