'use client'

import { useEffect, useRef, useState } from 'react'
import { Camera, FileArchive, ImagePlus, Loader2, X } from 'lucide-react'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import { entregasApi } from '@/lib/api'
import { preguntar } from '@/store/preguntas'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { claveDeBorrador } from '@/lib/calendario/borrador'
import {
  conLugar, hayQueControlar, mismasImagenes, type ControlPrevio, type ObservacionDelControl,
} from '@/lib/calendario/control-previo'
import { TIPO_OBSERVACION, agruparIguales, textoDeImagenes } from '@/lib/calendario/revision-ia'
import { loQueTePidieronCambiar } from '@/lib/calendario/actividad'
import {
  datosDelOriginal, fechaDelEnvio, nombreDeFase, nuevoIdDeVersion, prepararImagen, type DetalleEntregas, type ImagenLista,
} from '@/lib/calendario/entregas'
import { faltanEnLaEntrega, type Medidas, type Pieza } from '@/lib/calendario/piezas'
import { CLASES, claseParaNombre, revisarEnvio, type ArchivoParaNombrar } from '@/lib/calendario/nombres'
import { revisarConNomenclatura } from '@/lib/calendario/nomenclatura'
import { useNomenclatura } from '@/store/nomenclatura'
import { estadoDeHallazgo, listaParaQuienManda, piezasDelEnvio, type Hallazgo } from '@/lib/calendario/para-revisar'
import {
  abrirEntrada, avisoZipSinGuardar, detalleDelZip, leerEntrada, leerIndiceZip, nombreCorto, pesoDelFormulario,
  tipoDeImagen, zipSumaImagenes, zipYaResueltas, ZipRaro, type EntradaZip, type EstadoDelZip,
} from '@/lib/calendario/zip'
import { useBorradorDeEntrega } from './borradores'
import { avisoDeOriginales, originalesQueViajan } from '@/lib/calendario/aprobados'
import { ComoSeVanALlamar, type FilaDeNombre } from './ComoSeVanALlamar'
import { ResumenDeLaRevision } from './PorImagen'
import { ReemplazosDelEnvio, reemplazosDelEnvio } from './ReemplazosDelEnvio'
import { loQueQuedoDeLaRevision, paraVolverAMandar } from '@/lib/calendario/veredictos'
import { PiezasQueNoVinieron } from './ParaRevisar'
import {
  Aviso, Boton, CAJA, CAMPO, Descargo, LINEA, ListaDeControl, LoQueTePidieronCambiar, RenglonDeControl, Seccion, TEXTO,
  TEXTO_SUAVE,
} from './ui'

function detalleDeError(e: unknown): string | null {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : null
}

const mb = (n: number) => `${(n / 1024 / 1024).toFixed(1).replace('.', ',')} MB`

/** Una imagen del envío; `deZip`: su lugar en el índice del ZIP, si salió de
 *  ahí. De una suelta, además, el SKU escrito y la pieza elegida en «¿Qué
 *  pieza es?» (02/12/2026; las del ZIP los guardan por su lugar en el índice). */
type Imagen = ImagenLista & { deZip?: number; sku?: string; pieza?: string | null }

/** El ZIP elegido: su índice (null si no se pudo leer acá), las imágenes de
 *  adentro que la persona sacó del envío (el servidor no las vuelve a poner)
 *  y el tamaño original de cada imagen por su lugar en el índice (null en una
 *  que no se pudo medir; null entero si no se leyó el índice), para ver qué
 *  piezas del pedido van y cómo se llama cada una; `tipos`: su tipo real. */
type ZipElegido = {
  archivo: File; entradas: EntradaZip[] | null; sacadas: number[]
  medidas: Map<number, Medidas | null> | null; tipos: Map<number, string>
}

/** Lo escrito para un archivo del ZIP: el SKU y la pieza elegida. */
type DatosDeArchivo = { sku?: string; pieza?: string | null }

/** Lo que se avisa antes de mandar: los renglones que piden que los mire (lo
 *  mismo que va a ver quien aprueba) y lo que encontró la IA, para la
 *  miniatura y qué es cada cosa. */
type Avisos = { filas: Hallazgo[]; observaciones: ObservacionDelControl[] }

/**
 * Mandar a aprobar: los archivos (las imágenes de la cámara o de la galería,
 * el ZIP y el link al original), una nota y «Mandar a aprobar». Las imágenes
 * se achican acá antes de subir.
 *
 * Desde el 26/11/2026, sin números ni alarmas (Ivan: "eliminar «entrega 1,
 * entrega 2, entrega 3…»"; «la forma real de trabajar: primero un key visual
 * o una placa genérica para probar; aprobada, las adaptaciones; después
 * otras piezas»). Mandar una parte es lo normal: lo que no va en este envío
 * se dice abajo de los archivos, como un dato, mientras se arma, y no frena
 * nada. Lo que quiera contar quien manda va en la nota (hasta ese día había
 * además un «¿Por qué no va todo?» aparte).
 *
 * Antes, en un envío que volvía, arriba de las imágenes iba "¿Qué
 * corregiste? Tildá cada marca". Se sacó (Ivan, 19/11/2026: "se supone que la
 * agencia ya leyó los cambios, y una vez que cargan la imagen, vos vas a
 * verificar si esos cambios están hechos"). Lo que pidieron cambiar se ve
 * arriba (H-037). Al servidor se le sigue mandando la lista de marcas
 * corregidas, vacía, para no cambiarle el pedido.
 *
 * La carpeta comprimida (19/11/2026, Ivan: "nos pasan link de WeTransfer o
 * link de Smash o una carpeta comprimida directamente"): al elegir el ZIP se
 * sacan acá las primeras imágenes de adentro y quedan como las imágenes del
 * envío, para que quien aprueba las vea y las marque. El ZIP viaja siempre:
 * el servidor lo guarda tal cual, como el original, y con los lugares de
 * imagen que queden pasa al envío lo que acá no se pudo mostrar, como las
 * páginas de un PDF (lib/calendario/zip.ts).
 *
 * Antes de mandar, la IA (20/11/2026, Ivan: "que a la agencia, cuando va a
 * subir los archivos, la IA le diga 'che, pará, acá faltan estas cositas de
 * los cambios'"): con imágenes, «Mandar a aprobar» las manda primero al
 * control previo, con lo que no va en este envío (`faltan`: la IA mira lo que
 * llegó y no marca lo demás). Mientras mira (hasta un minuto) se puede
 * «Mandar sin esperar». Si ve algo para mirar, lo muestra con los mismos
 * renglones que va a ver quien aprueba, con «Corregir» o «Mandar igual»; si
 * no, manda solo. Si la IA no está o falla, manda igual: nunca traba
 * (lib/calendario/control-previo.ts).
 *
 * Los nombres (02/12/2026, Ivan: «los nombres de los archivos deben ser
 * descriptivos realmente de lo que son esos banners (…) Hartos de que nos
 * manden con cualquier nombre»): debajo de los archivos, «Cómo se van a
 * llamar» (ComoSeVanALlamar): la pieza y la medida de cada imagen, suelta o
 * del ZIP, y «¿Qué pieza es?» si mide lo que miden varias. En las tarjetas
 * que piden el SKU (Destacados), un campo por archivo: sin el SKU de cada uno
 * el botón queda apagado con el motivo, antes de gastar la IA. Viajan
 * `archivos` (lo que sabe la pantalla de cada uno) y `cabeceras` (el principio
 * del original de cada suelta): el servidor vuelve a medir y manda él
 * (lib/calendario/nombres.ts).
 *
 * La nomenclatura (31/12/2026, Ivan: «el nombre de cada banner tendría que ser
 * slider / la acción / 2026 octubre (…) así la plataforma puede medir si están
 * bien los tamaños, los pesos, los formatos»): con la tabla del servidor
 * (useNomenclatura) y lo que la tarjeta le pone al nombre
 * (tarea.nomenclatura), cada archivo dice si su nombre la sigue, si mide lo
 * que dice y si va en su formato. El que no dice qué pieza es no se manda así:
 * se elige en «¿Qué pieza es?» y la plataforma le pone el nombre
 * (lib/calendario/nomenclatura.ts). Hasta 10 imágenes sueltas; con más, se
 * pide el ZIP (no se corta en silencio). El link queda, pero abajo y diciendo
 * por qué es mejor el ZIP.
 */
export function FormularioEntrega({ detalle, onListo, onCancelar }: {
  detalle: DetalleEntregas
  onListo: () => void
  onCancelar: () => void
}) {
  const { resumen, limites } = detalle
  // Volvió con cambios (cambia el título y el ejemplo de la nota).
  const volvio = resumen.momento === 'cambios'
  const faseDetalle = detalle.fases.find(f => f.id === resumen.faseActual)
  const deFase = nombreDeFase(faseDetalle, detalle.fases)
  // Ir y venir (25/11/2026): lo que espera revisión queda reemplazado por esto.
  const queEspera = resumen.momento === 'revision' ? faseDetalle?.versiones[faseDetalle.versiones.length - 1] ?? null : null
  // Lo que pidieron cambiar en el envío que volvió (H-037 de la auditoría del
  // 25/11/2026: el formulario solo decía «Subí la pieza» y las marcas
  // quedaban dos pantallas más abajo): a la vista mientras se manda.
  const pidieronCambiar = loQueTePidieronCambiar(detalle)
  // Imagen por imagen (31/12/2026): cómo quedó lo que mandó, qué ya está
  // aprobado (no se manda de nuevo) y qué reemplaza cada archivo nuevo.
  const quedo = loQueQuedoDeLaRevision(detalle)
  const deAntes = paraVolverAMandar(detalle)
  const [reemplazosElegidos, setReemplazosElegidos] = useState<Record<string, string>>({})

  // El id se arma una vez: si la subida se corta y se reintenta, el
  // servidor reconoce que es la misma y no la duplica. Vuelve con lo
  // guardado en el navegador (ver useBorradorDeEntrega).
  const [versionId, setVersionId] = useState(nuevoIdDeVersion)
  const [imagenes, setImagenes] = useState<Imagen[]>([])
  const [preparando, setPreparando] = useState(0)
  const [comentario, setComentario] = useState('')
  const [link, setLink] = useState('')
  const [subiendo, setSubiendo] = useState<number | null>(null)
  const [zip, setZip] = useState<ZipElegido | null>(null)
  // El SKU y la pieza elegida de cada archivo del ZIP, por su lugar en el índice.
  const [delZip, setDelZip] = useState<Record<number, DatosDeArchivo>>({})
  const [leyendoZip, setLeyendoZip] = useState(false)
  // Se eligieron más imágenes de las que entran sueltas (31/12/2026): no se
  // corta en silencio, se pide el ZIP. Cuántas se eligieron y cuántas entraban.
  const [demasiadas, setDemasiadas] = useState<{ m: number; lugar: number } | null>(null)
  // El control de la IA antes de mandar: mientras mira, y lo que encontró.
  const [controlando, setControlando] = useState<AbortController | null>(null)
  const [avisos, setAvisos] = useState<Avisos | null>(null)
  // Las imágenes que ya miró: si se vuelve a mandar sin cambiarlas, se manda.
  const yaControladas = useRef<Blob[] | null>(null)
  const ocupado = subiendo !== null || controlando !== null
  // Lo que va sin el original (01/01/2027): se dice antes de mandar. Lo que
  // pesa el envío sin los originales, como lo cuenta `enviar`.
  const pesoSinOriginales = imagenes.reduce((n, im) => n + im.grande.size + im.mini.size + (im.cabecera?.size ?? 0), 0)
    + (zip?.archivo.size ?? 0)
  const avisoSinOriginal = avisoDeOriginales(imagenes, originalesQueViajan(imagenes, pesoSinOriginales))
  // Si hay algo cargado: «atrás», recargar o cerrar la pestaña preguntan
  // antes de perderlo (H-039 de la auditoría del 25/11/2026: lo cargado se
  // perdía sin preguntar; con Escape ya estaba protegido).
  const hayAlgo = imagenes.length > 0 || zip !== null || comentario.trim() !== '' || link.trim() !== ''
  const hayAlgoRef = useRef(false)
  // Y si igual se sale (recargar sin querer, el iPhone, que no pregunta, la
  // sesión que venció), lo cargado queda guardado en este navegador y vuelve
  // al mandar de nuevo esta tarjeta (H-039; lib/calendario/borrador.ts).
  const { t } = useTranslation()
  const { user } = useCurrentUser()
  const olvidarBorrador = useBorradorDeEntrega({
    clave: user ? claveDeBorrador(user.id, detalle.tarea.id) : null,
    entrega: {
      fase: resumen.faseActual, ronda: resumen.ronda,
      versiones: detalle.fases.flatMap(f => f.versiones.map(v => v.id)),
    },
    // `porQue` ya no se escribe aparte (26/11/2026): va en la nota.
    cargado: { versionId, comentario, link, porQue: '', imagenes, zip: zip?.archivo.name ?? null },
    quieto: preparando === 0 && !leyendoZip && subiendo === null,
    alRecuperar: b => {
      // Si ya se empezó a cargar otra cosa, manda lo nuevo.
      if (hayAlgoRef.current) return
      setVersionId(b.versionId)
      // Lo guardado antes del 26/11/2026 puede traer un porqué aparte: a la nota.
      setComentario([b.comentario, b.porQue].map(x => x.trim()).filter(Boolean).join('\n'))
      setLink(b.link)
      setImagenes(b.imagenes.map(im => ({ ...im, vista: URL.createObjectURL(im.mini) })))
      toast.success(b.zip ? t('calendario.entrega.recuperadoSinZip', { zip: b.zip }) : t('calendario.entrega.recuperado'), {
        duration: 10_000,
        action: { label: t('calendario.entrega.descartar'), onClick: empezarDeCero },
      })
    },
  })
  /** «Descartar» lo recuperado: el formulario, vacío. */
  function empezarDeCero() {
    olvidarBorrador()
    setImagenes(prev => {
      prev.forEach(im => URL.revokeObjectURL(im.vista))
      return []
    })
    setZip(null)
    setDelZip({})
    setComentario('')
    setLink('')
  }
  const cancelarRef = useRef(onCancelar)
  useEffect(() => {
    hayAlgoRef.current = hayAlgo && subiendo === null
    // Salir con «atrás» descarta lo cargado, como Cancelar: no queda guardado.
    cancelarRef.current = () => {
      olvidarBorrador()
      onCancelar()
    }
  }, [hayAlgo, subiendo, onCancelar, olvidarBorrador])
  useEffect(() => {
    const alSalir = (e: BeforeUnloadEvent) => {
      if (!hayAlgoRef.current) return
      e.preventDefault()
      e.returnValue = ''
    }
    // «Atrás»: se deja un paso en la historia con la misma dirección; si se
    // vuelve con algo cargado, se pregunta. Si se confirma, se sale.
    // El paso lleva una marca: al cerrar el formulario de forma normal, si
    // sigue arriba de todo, se saca (así «atrás» después no queda muerto).
    const marcar = () => window.history.pushState({ ...(window.history.state ?? {}), formEntrega: true }, '', window.location.href)
    marcar()
    let saliendo = false
    let preguntando = false
    const alVolver = async () => {
      if (saliendo) return
      // Otro «atrás» mientras pregunta: el paso se vuelve a poner y la
      // pregunta sigue (no se sale de la pantalla sin contestar).
      if (preguntando) { marcar(); return }
      if (!hayAlgoRef.current) {
        saliendo = true
        cancelarRef.current()
        return
      }
      // Se pregunta adentro de la pantalla (ya no con la ventanita del
      // navegador, que frenaba todo): mientras tanto el paso queda puesto.
      marcar()
      preguntando = true
      const salir = await preguntar({
        texto: '¿Salir sin mandar?',
        detalle: 'Se pierde lo que cargaste.',
        si: 'Salir sin mandar',
        no: 'Seguir cargando',
        peligro: true,
      })
      preguntando = false
      if (!salir) return
      saliendo = true
      window.history.back() // saca el paso que se volvió a poner
      cancelarRef.current()
    }
    window.addEventListener('beforeunload', alSalir)
    window.addEventListener('popstate', alVolver)
    return () => {
      window.removeEventListener('beforeunload', alSalir)
      window.removeEventListener('popstate', alVolver)
      if (!saliendo && window.history.state?.formEntrega) window.history.back()
    }
  }, [])

  async function cancelar() {
    if (hayAlgo && !(await preguntar({ texto: '¿Descartar lo que cargaste?', si: 'Descartar', no: 'Seguir cargando', peligro: true }))) return
    olvidarBorrador()
    onCancelar()
  }
  const camaraRef = useRef<HTMLInputElement>(null)
  const galeriaRef = useRef<HTMLInputElement>(null)
  const zipRef = useRef<HTMLInputElement>(null)
  const topeZip = limites.bytesZip ?? 40 * 1024 * 1024
  // Las imágenes del envío que salieron del ZIP (su lugar en el índice).
  const deZip = imagenes.flatMap(im => (im.deZip != null ? [im.deZip] : []))
  const estadoZip: EstadoDelZip | null = zip ? { entradas: zip.entradas, tomadas: deZip, sacadas: zip.sacadas } : null

  // La última fase es la que sale publicada: ahí el original importa más.
  const esLaUltima = resumen.fases.length > 0 && resumen.fases[resumen.fases.length - 1].id === resumen.faseActual
  const linkMalo = link.trim() !== '' && !/^https?:\/\//i.test(link.trim())
  const lugar = limites.imagenes - imagenes.length - preparando
  // Si al mandar el servidor saca del ZIP alguna imagen más para el envío
  // (las páginas de un PDF, 19/11/2026).
  const zipDaImagenes = !!estadoZip && zipSumaImagenes(estadoZip, lugar)
  // Los materiales son las imágenes y/o el link (16/11/2026): con uno alcanza.
  // Un ZIP solo, si de adentro sale alguna imagen para ver.
  const hayMateriales = imagenes.length > 0 || (link.trim() !== '' && !linkMalo) || zipDaImagenes

  // Cómo se va a llamar cada archivo y lo que no deja mandar (02/12/2026, Ivan:
  // «los nombres de los archivos deben ser descriptivos realmente de lo que son
  // esos banners»; ver ComoSeVanALlamar). Primero las sueltas, en su orden;
  // después lo del ZIP que se nombra (imágenes, PDF y videos), por su lugar en
  // el índice. Un servidor de antes no manda la base: no se nombra nada.
  const pideSku = !!detalle.pideSku
  const nombreBase = detalle.tarea.nombreBase
  const delZipANombrar = zip?.entradas?.filter(e => CLASES.includes(claseParaNombre(e.nombre))) ?? []
  const paraNombrar: (ArchivoParaNombrar & { clave: string })[] = [
    ...imagenes.filter(im => im.deZip == null).map(im => ({
      clave: im.vista, origen: 'suelta' as const, nombre: im.nombre,
      medidas: im.ancho > 0 && im.alto > 0 ? { ancho: im.ancho, alto: im.alto } : null,
      ext: im.ext ?? null, sku: im.sku ?? '', pieza: im.pieza ?? null, peso: im.peso ?? null,
    })),
    ...delZipANombrar.map(e => ({
      clave: `z${e.indice}`, origen: 'zip' as const, nombre: e.nombre, medidas: zip?.medidas?.get(e.indice) ?? null,
      ext: zip?.tipos.get(e.indice) ?? null, sku: delZip[e.indice]?.sku ?? '', pieza: delZip[e.indice]?.pieza ?? null,
      // Lo que pesa adentro del ZIP (descomprimido): para el aviso de peso.
      peso: e.tamano,
    })),
  ]
  // Lo del ZIP que no se nombra (las fuentes, un .psd) queda como vino.
  const quedanComoVinieron = zip?.entradas?.filter(e => !CLASES.includes(claseParaNombre(e.nombre))).map(e => e.nombre) ?? []
  // Con la nomenclatura (31/12/2026), si el servidor la manda; si la tabla no
  // llegó (falla la red), como antes, y el servidor igual controla al mandar.
  const contextoNom = detalle.tarea.nomenclatura ?? null
  const { tabla: tablaNom, error: errorNom } = useNomenclatura()
  const revisionNom = contextoNom && tablaNom && nombreBase != null
    ? revisarConNomenclatura(paraNombrar, detalle.tarea.piezas ?? [], nombreBase, pideSku, tablaNom, contextoNom,
      quedanComoVinieron)
    : null
  const esperandoNom = !!contextoNom && !tablaNom && !errorNom
  const revision = !revisionNom && nombreBase != null
    ? revisarEnvio(paraNombrar, detalle.tarea.piezas ?? [], nombreBase, pideSku, quedanComoVinieron)
    : null
  const nombrados = revisionNom?.nombrados ?? revision?.nombrados ?? null
  const contados = revisionNom ?? revision
  // Qué reemplaza cada archivo nuevo (31/12/2026): por la pieza que le tocó
  // (o la elegida), como lo empareja el servidor; lo elegido manda.
  const nuevosParaReemplazar = paraNombrar.map((p, k) => ({
    clave: p.clave, nombre: nombrados?.[k]?.nombre ?? p.nombre, pieza: nombrados?.[k]?.pieza ?? p.pieza ?? null,
    sku: p.sku, ancho: p.medidas?.ancho ?? null, alto: p.medidas?.alto ?? null,
  }))
  const reemplazos = deAntes ? reemplazosDelEnvio(nuevosParaReemplazar, deAntes, reemplazosElegidos) : {}
  const filasDeNombres: FilaDeNombre[] = nombrados
    ? paraNombrar.map((a, k) => ({
      clave: a.clave, original: a.nombre, nombrado: nombrados[k], sku: a.sku ?? '', pieza: a.pieza ?? null,
      candidatas: revision?.candidatas[k] ?? [],
    }))
    : []
  const nombreDe = new Map(filasDeNombres.map(f => [f.clave, f.nombrado.nombre]))
  // Un ZIP que acá no se lee (ZIP64) o con contraseña en algo que lleva SKU
  // (una imagen, un PDF, un video): no se le pueden pedir los SKU. Una fuente
  // o un .psd con contraseña no lleva SKU (el servidor tampoco se lo pide).
  const zipSinSku = !!zip && (zip.entradas == null
    || zip.entradas.some(e => e.cifrado && CLASES.includes(claseParaNombre(e.nombre))))
  // Por qué no se puede mandar todavía (con el botón apagado, a la vista).
  // Antes que la IA: no se gasta en un envío que no sale.
  const motivo: string | null =
    pideSku && imagenes.length === 0 && !zip && link.trim() !== '' ? t('calendario.entrega.skuSoloLink')
      : pideSku && zipSinSku ? t('calendario.entrega.zipSinSku')
        : contados && contados.skuMalos > 0
          ? (contados.skuMalos === 1 ? t('calendario.entrega.skuMaloUno') : t('calendario.entrega.skuMaloVarios', { n: contados.skuMalos }))
          : contados && contados.faltanSku > 0
            ? (contados.faltanSku === 1 ? t('calendario.entrega.faltaSkuUno') : t('calendario.entrega.faltaSkuVarios', { n: contados.faltanSku }))
            : revisionNom && revisionNom.faltanPieza > 0
              ? (revisionNom.faltanPieza === 1 ? t('calendario.entrega.faltaPiezaUno')
                : t('calendario.entrega.faltaPiezaVarios', { n: revisionNom.faltanPieza }))
              : esperandoNom && paraNombrar.length > 0 ? t('calendario.entrega.revisandoNombres')
                : revision && revision.sinElegir.length > 0 ? t('calendario.entrega.elegiPieza', { medidas: revision.sinElegir.join(', ') })
                  : null

  function ponerSku(clave: string, sku: string) {
    if (clave.startsWith('z')) {
      const indice = Number(clave.slice(1))
      setDelZip(prev => ({ ...prev, [indice]: { ...prev[indice], sku } }))
    } else {
      setImagenes(prev => prev.map(im => (im.vista === clave ? { ...im, sku } : im)))
    }
  }

  function ponerPieza(clave: string, pieza: string | null) {
    if (clave.startsWith('z')) {
      const indice = Number(clave.slice(1))
      setDelZip(prev => ({ ...prev, [indice]: { ...prev[indice], pieza } }))
    } else {
      setImagenes(prev => prev.map(im => (im.vista === clave ? { ...im, pieza } : im)))
    }
  }

  /** Las piezas del pedido que no van en lo que se manda: las imágenes
   *  sueltas y todas las del ZIP, con su tamaño original. Null si no se
   *  puede saber (solo un link, algo del ZIP sin medir). Desde el 02/12/2026,
   *  con lo elegido en «¿Qué pieza es?»: la que no le tocó a ninguna imagen,
   *  igual que en los nombres. */
  function loQueFalta(): Pieza[] | null {
    const sueltas = imagenes
      .filter(im => im.deZip == null)
      .map(im => (im.ancho > 0 && im.alto > 0 ? { ancho: im.ancho, alto: im.alto } : null))
    // Las que salieron del ZIP ya están en sus medidas: no se cuentan dos veces.
    const todas = zip ? (zip.medidas ? [...sueltas, ...zip.medidas.values()] : null) : sueltas
    // Lo que ya quedó aprobado (31/12/2026) no falta: pasa solo al envío.
    const aprobadas = new Set((deAntes?.aprobados ?? []).map(a => a.pieza).filter(Boolean))
    const faltan = faltanEnLaEntrega(detalle.tarea.piezas, todas)?.filter(p => !aprobadas.has(p.nombre)) ?? null
    if (!faltan || !nombrados) return faltan
    const cubiertas = new Set(nombrados.map(n => n.pieza))
    return (detalle.tarea.piezas ?? []).filter(p => !cubiertas.has(p.nombre) && !aprobadas.has(p.nombre))
  }
  // Lo que no va en este envío, mientras se arma: un dato, no un error.
  const faltanAhora = hayMateriales && preparando === 0 && !leyendoZip ? loQueFalta() : null
  const piezasDeEsteEnvio = faltanAhora
    ? piezasDelEnvio(faltanAhora.map(p => p.nombre), null, detalle.tarea.piezas?.length ?? 0)
    : null
  const esUnaParte = !!piezasDeEsteEnvio && !piezasDeEsteEnvio.todas

  async function agregar(archivos: FileList | null) {
    if (!archivos || archivos.length === 0) return
    const lista = Array.from(archivos)
    if (lista.length > lugar) {
      // Más de las que entran sueltas: no se toma ninguna y se pide el ZIP
      // (31/12/2026, Ivan: «más de 10, una carpeta comprimida»).
      setDemasiadas({ m: lista.length, lugar: Math.max(0, lugar) })
      return
    }
    setDemasiadas(null)
    const tomadas = lista
    setPreparando(n => n + tomadas.length)
    // De a una: varias fotos de 8 MB a la vez se comen la memoria de un teléfono.
    for (const archivo of tomadas) {
      try {
        const preparada = await prepararImagen(archivo)
        setImagenes(prev => [...prev, preparada])
      } catch (e) {
        toast.error(e instanceof Error ? e.message : `No se pudo preparar «${archivo.name}»`)
      } finally {
        setPreparando(n => n - 1)
      }
    }
  }

  function sacar(i: number) {
    // Una del ZIP que se saca a propósito no la vuelve a poner el servidor.
    const delZip = imagenes[i]?.deZip
    if (delZip != null) setZip(z => (z ? { ...z, sacadas: [...z.sacadas, delZip] } : z))
    setImagenes(prev => {
      URL.revokeObjectURL(prev[i].vista)
      return prev.filter((_, j) => j !== i)
    })
  }

  /** Saca el ZIP y las imágenes que salieron de él. */
  function sacarZip() {
    setImagenes(prev => {
      prev.forEach(im => { if (im.deZip != null) URL.revokeObjectURL(im.vista) })
      return prev.filter(im => im.deZip == null)
    })
    setZip(null)
    setDelZip({})
  }

  async function elegirZip(lista: FileList | null) {
    const archivo = lista?.[0]
    if (!archivo) return
    setDemasiadas(null)
    if (archivo.size > topeZip) {
      toast.error(`«${archivo.name}» pesa ${mb(archivo.size)}: el máximo es ${mb(topeZip)}. Si es más grande, pegá el link de WeTransfer.`)
      return
    }
    setLeyendoZip(true)
    try {
      const buf = await archivo.arrayBuffer()
      let entradas: EntradaZip[] | null
      try {
        entradas = leerIndiceZip(buf)
      } catch (e) {
        // Un ZIP que acá no se puede leer (ZIP64) va igual: lo abre el servidor.
        if (!(e instanceof ZipRaro)) throw e
        entradas = null
      }
      const paraRevisar = entradas?.filter(e => e.clase !== 'otro') ?? null
      if (paraRevisar && paraRevisar.length === 0) {
        toast.error(`«${archivo.name}» no trae imágenes (JPG, PNG, WebP) ni PDF.`)
        return
      }
      // El tamaño original de todas las imágenes de adentro, también las que
      // no entran en el envío, leído del principio de cada una: para ver qué
      // piezas del pedido van (21/11/2026) y cómo se llama cada una
      // (02/12/2026, con su tipo real), por su lugar en el índice.
      let medidas: Map<number, Medidas | null> | null = null
      const tipos = new Map<number, string>()
      if (entradas) {
        medidas = new Map()
        for (const e of entradas) {
          if (e.clase !== 'imagen') continue
          const leida = await leerEntrada(buf, e)
          medidas.set(e.indice, leida.medidas)
          if (leida.ext) tipos.set(e.indice, leida.ext)
        }
      }
      // Un ZIP nuevo reemplaza al anterior, con sus imágenes.
      const propias = imagenes.filter(im => im.deZip == null).length
      sacarZip()
      setZip({ archivo, entradas, sacadas: [], medidas, tipos })
      const tomar = (paraRevisar ?? [])
        .filter(e => e.clase === 'imagen' && !e.cifrado)
        .slice(0, Math.max(0, limites.imagenes - propias - preparando))
      setPreparando(n => n + tomar.length)
      // De a una, como las de la galería: cuida la memoria del teléfono.
      for (const e of tomar) {
        try {
          const datos = await abrirEntrada(buf, e)
          const preparada = await prepararImagen(new File([datos], nombreCorto(e.nombre), { type: tipoDeImagen(e.nombre) }))
          setImagenes(prev => [...prev, { ...preparada, deZip: e.indice }])
        } catch {
          // Esa no se pudo sacar acá: queda adentro del ZIP, y al mandar la
          // saca el servidor si queda lugar.
        } finally {
          setPreparando(n => n - 1)
        }
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : `No se pudo abrir «${archivo.name}»`)
    } finally {
      setLeyendoZip(false)
    }
  }

  /** «Mandar a aprobar»: con imágenes, primero la IA, con lo que no va en
   *  este envío (`faltan`, 26/11/2026: así mira lo que llegó). Si ve algo
   *  para mirar, se avisa; si no, se manda. Mandar una parte no frena nada. */
  async function mandarAAprobar() {
    if (!hayMateriales || linkMalo || ocupado || motivo) return
    const grandes = imagenes.map(im => im.grande)
    if (!hayQueControlar(grandes.length)
      || (yaControladas.current && mismasImagenes(yaControladas.current, grandes))) {
      // Sin nada para la IA (o ya miró estas, y se tocó «Corregir»): se manda.
      await enviar()
      return
    }
    const form = new FormData()
    form.append('comentario', comentario.trim())
    // El mismo JSON que al mandar: si no se pudo medir, no va (no se sabe).
    const faltan = loQueFalta()
    if (faltan) form.append('faltan', JSON.stringify(faltan.map(p => p.nombre)))
    imagenes.forEach((im, i) => form.append('imagenes', im.grande, `imagen-${i + 1}.jpg`))
    const ac = new AbortController()
    setControlando(ac)
    let control: ControlPrevio | null = null
    try {
      control = (await entregasApi.controlPrevio(detalle.tarea.id, form, ac.signal)).data
    } catch {
      // Falló o tardó demasiado: se manda igual (nunca traba). Si fue
      // «Mandar sin esperar», ya se está mandando.
      control = null
    } finally {
      setControlando(c => (c === ac ? null : c))
    }
    if (ac.signal.aborted) return
    yaControladas.current = grandes
    const filas = listaParaQuienManda(control)
    if (filas.length > 0) {
      setAvisos({ filas, observaciones: control?.observaciones ?? [] })
      return
    }
    await enviar()
  }

  function mandarSinEsperar() {
    controlando?.abort()
    setControlando(null)
    void enviar()
  }

  async function enviar() {
    if (!hayMateriales || linkMalo || subiendo !== null || motivo) return
    const form = new FormData()
    form.append('versionId', versionId)
    form.append('comentario', comentario.trim())
    form.append('link', link.trim())
    // Ya no se tilda qué se corrigió (ver arriba): va la lista vacía.
    form.append('corregidas', '[]')
    // Lo que no va en este envío (21/11/2026): lo ve quien aprueba al
    // revisar, como un dato, y la IA no lo marca. Se vuelve a mirar acá por
    // si sacó o sumó algo. Si se pudo medir, la lista va siempre, también
    // vacía: así quien revisa sabe que va todo. Si no se pudo, no va, y nadie
    // dice que va todo (H-035 de la auditoría del 25/11/2026).
    const faltan = loQueFalta()
    if (faltan) form.append('faltan', JSON.stringify(faltan.map(p => p.nombre)))
    imagenes.forEach((im, i) => {
      form.append('imagenes', im.grande, `imagen-${i + 1}.jpg`)
      form.append('miniaturas', im.mini, `miniatura-${i + 1}.jpg`)
      // El principio del original de cada suelta (02/12/2026): el servidor mide
      // con esto (no recibe el original). Vacía en las que salieron del ZIP:
      // esas las mide él del ZIP.
      const cabecera = im.deZip == null ? im.cabecera : null
      form.append('cabeceras', cabecera ?? new Blob([]), cabecera ? `cabecera-${i + 1}` : `sin-cabecera-${i + 1}`)
    })
    // Lo que sabe la pantalla de cada archivo (02/12/2026): cómo se llamaba,
    // cuánto mide, el SKU y la pieza elegida. Uno por cada imagen que viaja
    // (`parte`) y por cada imagen, PDF o video del ZIP (`indice`).
    const datosDe = (indice: number) => ({
      sku: delZip[indice]?.sku || undefined, pieza: delZip[indice]?.pieza || undefined,
      // Qué archivo de antes reemplaza (31/12/2026, ver ReemplazosDelEnvio).
      reemplaza: reemplazos[`z${indice}`] || undefined,
    })
    form.append('archivos', JSON.stringify([
      ...imagenes.map((im, i) => (im.deZip != null
        ? { parte: i, indice: im.deZip, ...datosDe(im.deZip) }
        : {
          parte: i, nombre: im.nombre.slice(0, 255), ...(im.ancho > 0 && im.alto > 0 ? { ancho: im.ancho, alto: im.alto } : {}),
          sku: im.sku || undefined, pieza: im.pieza || undefined,
          // La ficha (31/12/2026): lo que pesa el original y su tipo.
          ...datosDelOriginal(im),
          reemplaza: reemplazos[im.vista] || undefined,
        })),
      ...delZipANombrar.filter(e => !imagenes.some(im => im.deZip === e.indice)).map(e => ({ indice: e.indice, ...datosDe(e.indice) })),
    ]))
    if (zip && estadoZip) {
      // Siempre: el servidor lo guarda tal cual, como el original.
      form.append('zip', zip.archivo, zip.archivo.name)
      // Las que ya van como imágenes, y las que la persona sacó, no se vuelven
      // a poner ni se revisan dos veces.
      form.append('zipYaSubidas', JSON.stringify(zipYaResueltas(estadoZip)))
    }
    // El original de cada suelta (01/01/2027, lo aprobado al Drive): uno por
    // imagen, en su orden; vacío en las del ZIP y en lo que no entra.
    const viajan = originalesQueViajan(imagenes, pesoDelFormulario(form))
    imagenes.forEach((im, i) => {
      const original = viajan[i] ? im.original : null
      form.append('originales', original ?? new Blob([]), original ? `original-${i + 1}` : `sin-original-${i + 1}`)
    })
    setSubiendo(0)
    try {
      const { data } = await entregasApi.entregar(detalle.tarea.id, form, f => setSubiendo(f))
      imagenes.forEach(im => URL.revokeObjectURL(im.vista))
      hayAlgoRef.current = false
      olvidarBorrador()
      if (data.zip && !data.zip.guardado) {
        // Mandado igual; el ZIP no entró en la base (no se borra nada para hacerle lugar).
        toast.warning(t('calendario.entrega.listoSinZip', { aviso: avisoZipSinGuardar(link.trim() !== '', true) }))
      } else {
        toast.success(t('calendario.entrega.listo'))
      }
      onListo()
    } catch (e) {
      toast.error(detalleDeError(e) ?? 'No se pudo mandar. Revisá la conexión y probá de nuevo: no se pierde nada.')
      setSubiendo(null)
    }
  }

  const titulo = volvio ? t('calendario.entrega.volverAMandar') : t('calendario.entrega.mandarAAprobar')

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* La caja es ancha (19/11/2026, ver VistaEntregas): el formulario va al
          medio, con aire a los costados, para que los campos no se estiren.
          Si hay algo que mirar antes de mandar, el aviso ocupa su lugar
          (21/11/2026): hace scroll y los botones quedan abajo, a la vista. */}
      <div className="flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-6">
      {avisos ? (
        <AvisoAntesDeMandar
          filas={avisos.filas} observaciones={avisos.observaciones} piezas={piezasDeEsteEnvio}
          fotos={imagenes.map(im => im.vista)}
        />
      ) : (
      <div className="mx-auto w-full max-w-3xl space-y-6">
        <div>
          <h3 className={`text-lg font-semibold leading-snug ${TEXTO}`}>{deFase ? `${titulo} · ${deFase}` : titulo}</h3>
          <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>{t('calendario.entrega.bajada', { n: limites.imagenes })}</p>
        </div>

        {/* Ir y venir (25/11/2026): sin esperar respuesta. */}
        {queEspera && (
          <Aviso>{t('calendario.entrega.reemplaza', { fecha: fechaDelEnvio(queEspera.fecha) })}</Aviso>
        )}

        {/* Lo que pidieron cambiar en el envío que volvió, a la vista (H-037):
            lo escrito y las marcas, con su número rojo como en la imagen. */}
        {quedo ? <ResumenDeLaRevision quedo={quedo} /> : pidieronCambiar && <LoQueTePidieronCambiar pedido={pidieronCambiar} />}

        {/* Reabierta después de aprobada (17/11/2026): lo que se pidió,
            arriba de todo, para mandar sabiendo qué cambiar. */}
        {faseDetalle?.motivo && (
          <Aviso tono="peligro" titulo={t('calendario.entrega.alReabrir')}>
            <p className="whitespace-pre-line">{faseDetalle.motivo}</p>
          </Aviso>
        )}

        {/* Una sola zona de archivos: las imágenes, el ZIP y el link al original. */}
        <Seccion id="los-archivos" nivel={4} titulo={t('calendario.entrega.archivos')} cuenta={`${imagenes.length} de ${limites.imagenes}`}>
          {/* Destacados (02/12/2026): cada archivo lleva el SKU del producto. */}
          {pideSku && <Aviso tono="atencion" className="mb-3">{t('calendario.entrega.conSku')}</Aviso>}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {imagenes.map((im, i) => {
              // El nombre que va a llevar (02/12/2026), abajo de la miniatura.
              const nombre = nombreDe.get(im.deZip != null ? `z${im.deZip}` : im.vista)
              return (
                <div key={im.vista} className="min-w-0">
                  <div className={`relative aspect-square overflow-hidden bg-slate-50 dark:bg-slate-800 ${CAJA}`}>
                    {/* eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:) */}
                    <img src={im.vista} alt={`Imagen ${i + 1}: ${nombre ?? im.nombre}`} className="h-full w-full object-contain" />
                    <span className="absolute left-1.5 top-1.5 rounded-sm bg-black/70 px-1.5 text-xs font-semibold tabular-nums text-white">{i + 1}</span>
                    <button
                      type="button"
                      onClick={() => sacar(i)}
                      disabled={ocupado}
                      aria-label={`Sacar la imagen ${i + 1}`}
                      className="absolute right-1.5 top-1.5 flex h-8 w-8 items-center justify-center rounded-sm bg-black/70 text-white transition-colors hover:bg-black/90"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                  {nombre && <p className={`mt-1 truncate text-xs ${TEXTO_SUAVE}`} title={nombre}>{nombre}</p>}
                </div>
              )
            })}
            {Array.from({ length: preparando }).map((_, i) => (
              <div key={`p${i}`} className="skeleton flex aspect-square items-center justify-center rounded-sm">
                <Loader2 className="h-5 w-5 animate-spin text-slate-500" />
              </div>
            ))}
          </div>
          {lugar > 0 && (
            <div className="mt-2 flex flex-wrap gap-2">
              {/* Sumar: el mismo botón secundario, con el borde punteado de «acá va algo». */}
              <Boton
                onClick={() => camaraRef.current?.click()}
                disabled={ocupado}
                icono={<Camera className="h-4 w-4" aria-hidden />}
                className="flex-1 border-dashed sm:hidden"
              >
                Sacar foto
              </Boton>
              <Boton
                onClick={() => galeriaRef.current?.click()}
                disabled={ocupado}
                icono={<ImagePlus className="h-4 w-4" aria-hidden />}
                className="flex-1 border-dashed"
              >
                {imagenes.length === 0 ? 'Elegir imágenes' : 'Agregar más'}
              </Boton>
              <input ref={camaraRef} type="file" accept="image/*" capture="environment" className="hidden"
                onChange={e => { void agregar(e.target.files); e.target.value = '' }} />
              <input ref={galeriaRef} type="file" accept="image/jpeg,image/png,image/webp,image/*" multiple className="hidden"
                data-testid="elegir-imagenes"
                onChange={e => { void agregar(e.target.files); e.target.value = '' }} />
            </div>
          )}

          {/* Más de las que entran sueltas (31/12/2026): se pide el ZIP, a la
              vista y con el botón para subirlo (antes se cortaba con un aviso
              que se iba solo). */}
          {demasiadas && (
            <Aviso tono="atencion" className="mt-2" role="alert">
              <p>
                {demasiadas.lugar >= limites.imagenes
                  ? t('calendario.entrega.masDeDiez', { m: demasiadas.m, n: limites.imagenes })
                  : t('calendario.entrega.masDeDiezLugar', { m: demasiadas.m, lugar: demasiadas.lugar, n: limites.imagenes })}
              </p>
              {!zip && (
                <Boton onClick={() => zipRef.current?.click()} disabled={ocupado || leyendoZip} className="mt-2"
                  icono={<FileArchive className="h-4 w-4" aria-hidden />}>
                  {t('calendario.entrega.subirZip')}
                </Boton>
              )}
            </Aviso>
          )}

          {/* La carpeta comprimida: se toman las imágenes de adentro. */}
          <div className="mt-2">
            {zip ? (
              <div className={`flex items-center gap-2.5 px-3 py-2 ${CAJA}`}>
                <FileArchive className="h-5 w-5 shrink-0 text-slate-600 dark:text-slate-300" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{zip.archivo.name}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-400">
                    {estadoZip && detalleDelZip(estadoZip, zip.archivo.size, leyendoZip, lugar)}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={sacarZip}
                  disabled={ocupado || leyendoZip}
                  aria-label={`Sacar «${zip.archivo.name}» y sus imágenes`}
                  title="Sacar el ZIP"
                  className="boton-icono rounded"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            ) : (
              <Boton
                onClick={() => zipRef.current?.click()}
                disabled={ocupado || leyendoZip}
                cargando={leyendoZip}
                icono={<FileArchive className="h-4 w-4" aria-hidden />}
                className="w-full"
              >
                {leyendoZip ? 'Abriendo el ZIP…' : t('calendario.entrega.zipRecomendado', { n: limites.imagenes, mb: mb(topeZip) })}
              </Boton>
            )}
            <input ref={zipRef} type="file" accept=".zip,application/zip,application/x-zip-compressed" className="hidden"
              data-testid="elegir-zip"
              onChange={e => { void elegirZip(e.target.files); e.target.value = '' }} />
            {/* Solo si de verdad no hay nada para ver: un PDF ya no cuenta
                como "nada" (sus páginas las saca el servidor al mandar). */}
            {zip && !leyendoZip && preparando === 0 && imagenes.length === 0 && !link.trim() && !zipDaImagenes && (
              <Aviso tono="atencion" className="mt-2">
                Del ZIP no sale ninguna imagen para mostrar: subí una o pegá el link, así quien aprueba ve la pieza.
              </Aviso>
            )}
            {/* Un ZIP que acá no se lee (ZIP64): los nombres los controla el servidor al mandar. */}
            {zip && zip.entradas == null && contextoNom && !leyendoZip && (
              <Aviso className="mt-2">{t('calendario.entrega.zipNoLeido')}</Aviso>
            )}
          </div>

          {/* El link queda (WeTransfer, Smash), pero abajo del ZIP y diciendo
              por qué es mejor el ZIP (31/12/2026). */}
          <label className="mt-3 block">
            <span className="etiqueta-campo">{t('calendario.entrega.linkSecundario', { mb: mb(topeZip) })}</span>
            <input
              type="url"
              value={link}
              onChange={e => setLink(e.target.value)}
              placeholder="https://we.tl/…"
              maxLength={1000}
              aria-invalid={linkMalo}
              className={CAMPO}
            />
            {linkMalo
              ? <span className="mt-1 block text-xs text-red-700 dark:text-red-400">Tiene que empezar con http:// o https://</span>
              : <span className={`mt-1 block text-xs ${TEXTO_SUAVE}`}>{t('calendario.entrega.linkPorQue')}</span>}
          </label>

          {/* Las imágenes se achican antes de subir (la base es chica): sirven
              para revisar, no para publicar. El original es el ZIP, que se
              guarda tal cual (19/11/2026), o el link. En la última fase se
              destaca si no hay ninguno de los dos: es lo que el equipo va a
              bajar. Sin amarillo y diciendo que no es obligatorio (H-128,
              27/11/2026: el cartel de advertencia no decía si sin el
              original se podía mandar, y sí se puede). */}
          {esLaUltima && !link.trim() && !zip ? (
            <Aviso className="mt-2">
              Las imágenes se achican para revisar (1600 px, JPEG). Podés mandar igual; si ya tenés el archivo final,
              subí el ZIP o pegá el link al original, así el equipo lo baja de acá.
            </Aviso>
          ) : (
            <p className={`mt-2 text-xs ${TEXTO_SUAVE}`}>
              {zip
                ? 'Se achican para revisar (1600 px, JPEG). El ZIP se guarda tal cual: es el original que baja el equipo.'
                : 'Se achican para revisar (1600 px, JPEG). El original no es obligatorio: si lo tenés, subí el ZIP o pegá el link, así el equipo baja el archivo final.'}
            </p>
          )}

          {/* Cómo se va a llamar cada archivo (02/12/2026): con el SKU, si la
              tarjeta lo pide, y «¿Qué pieza es?» si mide lo que miden varias. */}
          <ComoSeVanALlamar
            filas={filasDeNombres} pideSku={pideSku} ocupado={ocupado} onSku={ponerSku} onPieza={ponerPieza}
            opciones={revisionNom?.opciones}
          />

          {/* Después de una revisión imagen por imagen (31/12/2026): lo aprobado
              ya queda y qué reemplaza a cada uno que tenía cambios. */}
          {deAntes && (deAntes.esperan.length > 0 || deAntes.aprobados.length > 0) && (
            <div className={`mt-3 border-t pt-3 ${LINEA}`}>
              <ReemplazosDelEnvio deAntes={deAntes} nuevos={nuevosParaReemplazar} elegidos={reemplazosElegidos} onElegir={setReemplazosElegidos} />
            </div>
          )}

          {/* Lo que no va en este envío, mientras se arma: un dato, no un
              error (mandar por partes es lo normal). */}
          {piezasDeEsteEnvio && (
            <div className={`mt-3 border-t pt-3 ${LINEA}`}>
              <PiezasQueNoVinieron piezas={piezasDeEsteEnvio} enEsteEnvio={false} />
              {esUnaParte && <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>{t('calendario.entrega.porPartes')}</p>}
            </div>
          )}
        </Seccion>

        <label className="block">
          <span className="etiqueta-campo">{t('calendario.entrega.nota')}</span>
          <textarea
            value={comentario}
            onChange={e => setComentario(e.target.value)}
            rows={3}
            maxLength={5000}
            placeholder={volvio ? 'Ej: Agrandé el precio y saqué el fondo azul.'
              : esUnaParte ? t('calendario.entrega.notaDeUnaParte')
                : queEspera ? 'Ej: faltaba el formato historia, o el ajuste pedido por WhatsApp'
                  : 'Algo que tengan que saber al revisarlo'}
            className={`${CAMPO} !h-auto py-2`}
          />
        </label>
      </div>
      )}
      </div>

      <div className="shrink-0 border-t border-slate-300 bg-white px-4 py-3 pb-[max(.75rem,env(safe-area-inset-bottom))] dark:border-slate-700 dark:bg-slate-900 sm:px-6">
      {controlando ? (
        // La IA está mirando las imágenes (hasta un minuto).
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-2 sm:flex-row sm:items-center" role="status" aria-live="polite">
          <p className="flex flex-1 items-start gap-2 text-sm text-slate-700 dark:text-slate-200">
            <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-slate-500 dark:text-slate-400" aria-hidden />
            <span>
              {t('calendario.entrega.iaMirando')}{' '}
              <span className="text-slate-500 dark:text-slate-400">Puede tardar un minuto.</span>
            </span>
          </p>
          <Boton onClick={mandarSinEsperar}>Mandar sin esperar</Boton>
        </div>
      ) : avisos ? (
        // El aviso está arriba, donde estaba el formulario: acá, sus botones.
        <div className="mx-auto flex w-full max-w-3xl items-center gap-2">
          <Boton onClick={() => setAvisos(null)}>Corregir</Boton>
          <Boton variante="primario" onClick={() => { setAvisos(null); void enviar() }} className="ml-auto flex-1 sm:flex-none">
            Mandar igual
          </Boton>
        </div>
      ) : (
      <div className="mx-auto w-full max-w-3xl">
        {/* Por qué no se puede mandar todavía (el SKU, la pieza de una imagen). */}
        {motivo && hayMateriales && preparando === 0 && !leyendoZip && (
          <p role="status" className="mb-2 text-sm font-medium text-amber-800 dark:text-amber-300">{motivo}</p>
        )}
        {/* Lo que va sin el original (pesa más de 25 MB): si se aprueba, Tienda lo pide (01/01/2027). */}
        {avisoSinOriginal && preparando === 0 && (
          <p className={`mb-2 text-sm ${TEXTO_SUAVE}`}>{avisoSinOriginal}</p>
        )}
        {/* Por qué el botón está apagado sin nada cargado (H-128, 01/12/2026:
            la agencia traía solo un link y el campo quedaba abajo de todo). */}
        {!hayMateriales && !linkMalo && preparando === 0 && !leyendoZip && (
          <p className={`mb-2 text-sm ${TEXTO_SUAVE}`}>
            Para mandar alcanza con una imagen (suelta o en un ZIP) o con el link (WeTransfer, Smash).
          </p>
        )}
        <div className="flex items-center gap-2">
          <Boton onClick={cancelar} disabled={ocupado}>Cancelar</Boton>
          <Boton
            variante="primario"
            onClick={() => void mandarAAprobar()}
            disabled={!hayMateriales || preparando > 0 || leyendoZip || linkMalo || ocupado || !!motivo}
            cargando={subiendo !== null}
            className="ml-auto flex-1 sm:flex-none"
          >
            {subiendo !== null ? `Subiendo… ${Math.round(subiendo * 100)}%` : t('calendario.entrega.mandarAAprobar')}
          </Boton>
        </div>
      </div>
      )}
      </div>
    </div>
  )
}

const TIPOS = TIPO_OBSERVACION as Record<string, string>

/**
 * Antes de mandar (21/11/2026; Ivan: "las correcciones de la IA están súper
 * mezcladas, no tiene un formato bonito de ver ni nada"). Ocupa el lugar del
 * formulario, que hace scroll, y los botones («Corregir» o «Mandar igual»)
 * quedan abajo, a la vista. Desde el 26/11/2026 son los mismos renglones que
 * va a ver quien aprueba (RenglonDeControl; ver para-revisar.ts), en el mismo
 * orden: lo que se pidió, con su estado («Falta», «Revisar»), y lo que
 * encontró la IA en la pieza, con la miniatura de su imagen y un aro donde lo
 * vio. Solo lo que pide que lo mires: lo que está bien no frena nada. Lo que
 * no va en este envío va abajo, como un dato y no como un error (hasta ese
 * día era una tabla «Piezas que faltan 10» arriba de todo, y un KV salía con
 * alarma). El descargo de la IA, una vez, al pie.
 */
function AvisoAntesDeMandar({ filas, observaciones, piezas, fotos }: {
  filas: Hallazgo[]
  /** Lo que encontró la IA, tal cual vino del control: qué es cada cosa. */
  observaciones: ObservacionDelControl[]
  piezas: ReturnType<typeof piezasDelEnvio>
  /** Las imágenes que se van a mandar (blob:), en su orden: para las miniaturas. */
  fotos: string[]
}) {
  const { t } = useTranslation()
  const titulo = useRef<HTMLHeadingElement>(null)
  // Al aparecer, el título con el foco (y a la vista): es lo que sigue leer.
  useEffect(() => { titulo.current?.focus() }, [])
  const tipoDe = (h: Hallazgo) => {
    const o = observaciones.find(x => x.id != null && x.id === h.observacionId)
    return o ? TIPOS[o.tipo] ?? 'Otro' : null
  }
  // Lo mismo en varias imágenes, una sola vez (25/11/2026: "¿se repiten?").
  const grupos = agruparIguales(
    filas.map(h => ({ h, tipo: h.de === 'ia' ? tipoDe(h) ?? 'ia' : `${h.de}:${h.id}`, gravedad: h.nivel ?? '', texto: h.texto })),
    x => x.h.de === 'ia',
  ).map(g => g.map(x => x.h))
  return (
    <section aria-labelledby="antes-de-mandar" className="mx-auto w-full max-w-3xl space-y-5">
      <div>
        <h3
          id="antes-de-mandar"
          ref={titulo}
          tabIndex={-1}
          className={`text-lg font-semibold leading-snug outline-none ${TEXTO}`}
        >
          {t('calendario.entrega.antesDeMandar')}
        </h3>
        <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>{t('calendario.entrega.antesDeMandarBajada')}</p>
      </div>

      <ListaDeControl className={`border-y ${LINEA}`}>
        {grupos.map(g => {
          const h = g[0]
          const enImagenes = g.map(x => x.imagen).filter((n): n is number => n != null)
          const esIA = h.de === 'ia'
          return (
            <RenglonDeControl
              key={g.map(x => x.id).join('+')}
              antes={esIA ? <MiniaturaConAro hallazgo={h} fotos={fotos} /> : undefined}
              etiqueta={estadoDeHallazgo(h)}
              prefijo={esIA ? tipoDe(h) ?? 'Otro' : null}
              texto={esIA ? h.texto : <span className="font-semibold">{h.texto}</span>}
              nota={esIA
                ? (new Set(enImagenes).size > 1
                  ? t('calendario.entrega.estaEnImagenes', { imagenes: textoDeImagenes(enImagenes) })
                  : h.imagen != null && fotos[h.imagen - 1] ? t('calendario.entrega.enLaImagen', { n: h.imagen }) : t('calendario.entrega.enLaPieza'))
                : h.nota}
            />
          )
        })}
      </ListaDeControl>

      {/* Lo que no va en este envío: un dato, no un error. */}
      <PiezasQueNoVinieron piezas={piezas} enEsteEnvio={false} />

      {/* El único descargo de la IA, al pie (26/11/2026). */}
      <Descargo />
    </section>
  )
}

/** La miniatura de la imagen donde la IA vio algo, con un aro donde lo vio
 *  (si lo ubicó): lo mismo que ve quien aprueba, antes de mandar. */
function MiniaturaConAro({ hallazgo: h, fotos }: { hallazgo: Hallazgo; fotos: string[] }) {
  const vista = h.imagen != null ? fotos[h.imagen - 1] : undefined
  if (!vista) return null
  const punto = conLugar({ id: h.id, tipo: '', texto: h.texto, gravedad: 'a_revisar', imagen: h.imagen, x: h.x, y: h.y }, fotos.length)
  return (
    // La miniatura del tamaño de la imagen (sin bandas), así el aro cae donde lo vio.
    <span className={`flex h-16 w-16 items-center justify-center bg-white ${CAJA}`}>
      <span className="relative inline-block">
        {/* eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:) */}
        <img src={vista} alt={`Imagen ${h.imagen}`} className="block max-h-[3.75rem] max-w-[3.75rem]" />
        {punto && (
          <span
            aria-hidden
            style={{ left: `${(h.x as number) * 100}%`, top: `${(h.y as number) * 100}%` }}
            className="absolute h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-red-600 ring-2 ring-white"
          />
        )}
      </span>
    </span>
  )
}
