'use client'

import { useEffect, useId, useImperativeHandle, useRef, useState, useSyncExternalStore, type Ref } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, ChevronDown, ExternalLink, ListChecks, Lock, PenLine, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { entregasApi } from '@/lib/api'
import { conQueComparar, mismaMedida, type Eleccion } from '@/lib/calendario/comparar'
import {
  avanzarSinDecirQueFalta, botonGrandeAlRevisar, diaDelEnvio, enviosParaComparar, faltanAlAprobar, fechaDelEnvio,
  nombreDeFase, preguntarSinAbrir, textoAlPedirCambios, textoDeAprobar, versionConLoPedido,
  type DetalleEntregas, type Marca, type TipoDecision, type Version,
} from '@/lib/calendario/entregas'
import {
  faltanEnLaFase, fueraDeMedida, listaParaElRevisor, piezasDelEnvio, rotuloDeMiniatura, type Hallazgo,
} from '@/lib/calendario/para-revisar'
import {
  claveDeRevision, leerBorradorDeRevision, resumenDeLoGuardado, revisionParaElEnvio, type RevisionRecuperada,
} from '@/lib/calendario/borrador-revision'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { borrarBorrador, guardarRevision, leerBorradorDeRevisionGuardado } from './borradores'
import { rotuloDeArchivo } from '@/lib/calendario/nombres'
import {
  marcaDesdeObservacion, textoConArchivo, tieneLugar, type ObservacionIA, type RevisionIA,
} from '@/lib/calendario/revision-ia'
import {
  archivosConHistoria, comoQueda, conCambiosSinDecirQue, conjuntoDelEnvio, cuentas, decisionDelEnvio, estadosConLoGuardado,
  estadosIniciales, marcasPorArchivo, preguntarPorSinRevisar, textoAlMandarPorImagen, textoDeLaCuenta, veredictosParaElBorrador,
  veredictosParaMandar,
  type ArchivoDelConjunto, type Estados,
} from '@/lib/calendario/veredictos'
import type { Veredicto } from '@/lib/calendario/entregas'
import { BotonCompararCon, ListaParaComparar, type PartesDelEnvio } from './CompararCon'
import { FichaDeArchivo } from './FichaDeArchivo'
import { HistorialDePieza } from './HistorialDePieza'
import { BotonesDeVeredicto, EstadoDeImagen, ListaPorImagen, nombreDeArchivo } from './PorImagen'
import { ImagenConMarcas, Miniatura, type Pin } from './ImagenConMarcas'
import { ParaRevisar, PiezasQueNoVinieron, cuantasParaRevisar, type FilaParaRevisar } from './ParaRevisar'
import {
  Aviso, Boton, CAJA, CAMPO, LINEA, ListaDeControl, NumeroDeMarca, PANEL, RenglonDeControl, Seccion, TEXTO, TEXTO_SUAVE,
  VISOR, claseDeBoton,
} from './ui'

/** Cómo se sale de la revisión desde afuera: la ✕ de arriba de la tarjeta y
 *  el Esc (31/12/2026, Ivan: «Agregá una crucecita arriba a la derecha para
 *  cerrarlo. Dejalo con el botón de cancelar»). Hace lo mismo que «Cancelar»:
 *  si hay marcas o un comentario sin mandar, pregunta antes («¿Salir
 *  igual?»), y nunca sale sin esa respuesta. `conEsc`: el Esc además cierra
 *  primero lo que esté abierto encima (la pregunta, «Comparar con»). */
export type SalidaDelRevisor = { salir: (conEsc: boolean) => void }

/** Una marca que se está poniendo. `observacionIA`: si salió de lo que vio la
 *  IA (va al servidor con la decisión). `desde`: el renglón de «Para revisar»
 *  del que salió (solo en la pantalla, para decir «Es tu marca 3»). */
type Nueva = { clave: string; imagenId: string; x: number; y: number; texto: string; observacionIA?: string; desde?: string }

// Mientras la IA mira la pieza, se vuelve a preguntar cada tanto: una
// revisión tarda entre unos segundos y un par de minutos. Después de eso, si
// sigue "pendiente", se deja de preguntar (el servidor la da por perdida a
// los 10 minutos y no muestra nada).
const CADA_MS = 5_000
const MAX_VUELTAS = 36

// La notebook (lg de Tailwind): la imagen a la izquierda, con su propio
// desplazamiento, y todo lo demás a la derecha. En el teléfono, una columna
// sola con la imagen fija arriba.
const NOTEBOOK = '(min-width: 1024px)'

// Comparando, cada imagen toma en la notebook todo el alto que le deja su
// columna (la columna es una pila flexible: ver la pieza, abajo) y en el
// teléfono un tercio de la pantalla. Hasta el 26/11/2026 era un alto fijo
// según la pantalla, y en una de 768 px un triple quedaba cortado abajo.
const COMPARANDO = 'max-h-[30vh] lg:max-h-full'
function useEsNotebook(): boolean {
  return useSyncExternalStore(
    avisar => {
      const m = window.matchMedia(NOTEBOOK)
      m.addEventListener('change', avisar)
      return () => m.removeEventListener('change', avisar)
    },
    () => window.matchMedia(NOTEBOOK).matches,
    () => false,
  )
}

/** La clave de una marca nueva (solo en la pantalla). */
function nuevaClave(): string {
  return `n${Date.now()}${Math.random().toString(36).slice(2, 6)}`
}

function detalleDeError(e: unknown): string | null {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : null
}

/** Los pins que ya tiene un envío (de otros aprobadores, o pedidos en el anterior). */
function pinesDe(marcas: Marca[], imagenId: string): Pin[] {
  return marcas.filter(m => m.imagenId === imagenId).map(m => ({
    clave: m.id, numero: m.numero, x: m.x, y: m.y, texto: m.texto,
    tono: m.corregida ? 'corregida' : 'cambio',
  }))
}

/** La observación de la IA de un renglón: la que mandó el servidor o, si no
 *  está (no debería pasar), una armada con el renglón, para poder marcarla. */
function observacionDe(h: Hallazgo, revision: RevisionIA | null): ObservacionIA {
  return revision?.observaciones.find(o => o.id === h.observacionId) ?? {
    id: h.observacionId ?? h.id, tipo: 'otro', texto: h.texto, gravedad: h.nivel === 'corregir' ? 'importante' : 'a_revisar',
    imagenId: h.imagenId, x: h.x, y: h.y, estado: h.estado ?? 'nueva', numero: h.numero, por: null, porNombre: null,
  }
}

/**
 * Revisar lo que mandaron: la imagen grande a la izquierda (tocarla pone una
 * marca numerada con su texto) y, a la derecha, todo lo demás en este orden:
 *
 *  1. «Para revisar»: UNA lista con lo que pidió el equipo, lo del pedido y
 *     lo que encontró la IA, cada renglón con «Marcar» y «Descartar» (ver
 *     ParaRevisar). Antes del 26/11/2026 eran cuatro bloques, cada uno con su
 *     título y su paleta, en una caja que se ponía con borde rojo apenas
 *     faltaba una pieza (lo normal: primero el key visual).
 *  2. Lo que no vino en este envío, como un dato, no como una alarma.
 *  3. Tus marcas, el comentario para la agencia (uno solo) y la nota interna,
 *     plegada (la ve solo el equipo).
 *
 * Abajo, siempre a la vista, «Pedir cambios» (el único botón rojo: pone las
 * marcas, que son rojas) y «Avanzar» o «Aprobar y terminar» en el azul de lo
 * que sigue, con la otra salida chica al lado (ver botonGrandeAlRevisar).
 *
 * Ivan, 25-26/11/2026: la corrección estaba «fea y entreverada, con estilos
 * distintos, muy inteligencia artificial, con emojis de advertencia»;
 * «reorganizá también la pantalla de aprobación o de revisión»; «una visión
 * minimalista que no parezca IA». Y sin números: el envío se nombra por su
 * fecha («Envío del 26/11, 14:32») y quien lo mandó («Revisar lo que mandó
 * Publicis»).
 *
 * Se puede comparar con lo de antes: lado a lado en la notebook, con
 * pestañas en el teléfono; cada columna con su tira de miniaturas. De
 * entrada, cada imagen va con la anterior de su misma medida (un triple con
 * el triple) y, si no hay, con el envío anterior; «Comparar con» deja elegir
 * cualquier imagen de cualquier envío anterior (lib/calendario/comparar.ts).
 */
export function Revisor({ detalle, version, anterior: loDeAntes, onListo, onCancelar, onTraerLoUltimo, salida }: {
  detalle: DetalleEntregas
  version: Version
  /** El envío anterior (versionAnterior): con él se compara si ninguna imagen de antes mide lo mismo. */
  anterior: Version | null
  onListo: () => void
  onCancelar: () => void
  /** La agencia volvió a mandar mientras se revisaba: traer la tarjeta de
   *  nuevo sin salir de revisar (H-095; lo marcado queda guardado). */
  onTraerLoUltimo?: () => void
  /** Por acá la ✕ de arriba y el Esc de la tarjeta salen como «Cancelar» (ver SalidaDelRevisor). */
  salida?: Ref<SalidaDelRevisor>
}) {
  const { t } = useTranslation()
  const nombre = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'Alguien'
  // Con qué se puede comparar: los envíos anteriores con imágenes, de todas
  // las fases (también las «Entrega 2» de antes), del más nuevo al más viejo.
  const candidatos = enviosParaComparar(detalle.fases, version)
  // Lo que eligió la persona en «Comparar con», para cada imagen de ahora:
  // al volver a esa imagen, sigue con lo que había elegido.
  const [elecciones, setElecciones] = useState<Record<string, Eleccion>>({})
  const [eligiendo, setEligiendo] = useState(false)
  const botonCompararCon = useRef<HTMLButtonElement>(null)
  const idListaComparar = useId()
  // Imagen por imagen (31/12/2026, Ivan: «aprobar por imagen y no tanto por
  // tarea entregada»): el conjunto del envío (lo que mandó y, al final, lo que
  // viene aprobado de antes, con las imágenes de su original) y lo que se va
  // diciendo de cada archivo. Un envío de antes (sin archivos anotados, o solo
  // un link) se revisa como siempre: sin esto.
  const conjunto = conjuntoDelEnvio(version)
  const imagenesDelEnvio = conjunto.imagenes
  const porImagen = conjunto.archivos.length > 0
  const [estados, setEstados] = useState<Estados>(() => estadosIniciales(conjunto.archivos))
  // Las que se revisaron a mano (para preguntar por las que no, antes de mandar).
  const [tocadas, setTocadas] = useState<string[]>([])
  const [historiaDe, setHistoriaDe] = useState<string | null>(null)
  const [preguntandoSinRevisar, setPreguntandoSinRevisar] = useState<TipoDecision | null>(null)
  const idPreguntaSinRevisar = useId()
  const versionDeLosEstados = useRef(version.id)
  useEffect(() => {
    if (versionDeLosEstados.current === version.id) return
    versionDeLosEstados.current = version.id
    setEstados(estadosIniciales(conjuntoDelEnvio(version).archivos))
    setTocadas([])
    setPreguntandoSinRevisar(null)
  }, [version])
  const [activa, setActiva] = useState(imagenesDelEnvio[0]?.id ?? '')
  const [nuevas, setNuevas] = useState<Nueva[]>([])
  const [elegido, setElegido] = useState<string | null>(null)
  const [comentario, setComentario] = useState('')
  const [notaInterna, setNotaInterna] = useState('')
  // La nota interna va plegada: se usa poco y es solo para el equipo.
  const [conNota, setConNota] = useState(false)
  const [comparar, setComparar] = useState(false)
  const [ladoMovil, setLadoMovil] = useState<'anterior' | 'nueva'>('nueva')
  const [enviando, setEnviando] = useState<TipoDecision | null>(null)
  const [confirmandoSalir, setConfirmandoSalir] = useState(false)
  // Aprobar con piezas del pedido que faltan: primero se pregunta (H-023).
  const [confirmandoAprobar, setConfirmandoAprobar] = useState(false)
  const idPregunta = useId()
  // H-135 (01/12/2026): una ronda que es solo un link se aprobaba sin que
  // nadie la abriera. Se anota si se abrió desde acá; si no, se pregunta.
  const [abrioMateriales, setAbrioMateriales] = useState(false)
  const [sinAbrirPara, setSinAbrirPara] = useState<TipoDecision | null>(null)
  const idPreguntaLink = useId()
  // Otro envío (la agencia volvió a mandar): se vuelve a preguntar.
  const versionDelLink = useRef(version.id)
  useEffect(() => {
    if (versionDelLink.current === version.id) return
    versionDelLink.current = version.id
    setAbrioMateriales(false)
    setSinAbrirPara(null)
  }, [version.id])
  // El comentario para la agencia: «Avanzar» con todo entregado lleva acá (H-036).
  const campoComentario = useRef<HTMLTextAreaElement>(null)
  // Lo que encontró la IA. Solo se pide si el servidor dice que esta persona
  // lo puede ver (aprobadores y quien gestiona; nunca quien entrega).
  const verIA = !!detalle.puedo.verRevisionIA
  const [revisionIA, setRevisionIA] = useState<RevisionIA | null>(null)
  const [obsElegida, setObsElegida] = useState<string | null>(null)
  // Lo que se pasó al comentario (un envío sin imágenes, o lo que no se pudo
  // abrir) y lo que se descartó mientras se revisa (lo que no es de la IA).
  const [pasadas, setPasadas] = useState<string[]>([])
  const [descartadas, setDescartadas] = useState<string[]>([])

  // Lo marcado y escrito sin mandar queda guardado en este navegador (H-095,
  // 26/11/2026; Martina, 22/12/2026: recargó con una marca y una nota y se
  // perdieron). Si al volver es el mismo envío, vuelve solo; si la agencia
  // mandó otro mientras tanto, se ofrece traerlo (`ofrecido`). Hasta saber
  // si había algo no se guarda nada (lo vacío del primer momento pisaría lo
  // que se quiere recuperar), y mientras se ofrece, tampoco.
  const { user } = useCurrentUser()
  const claveBorrador = user?.id != null ? claveDeRevision(user.id, detalle.tarea.id) : null
  const [buscado, setBuscado] = useState(false)
  const [ofrecido, setOfrecido] = useState<RevisionRecuperada | null>(null)
  const paraRecuperar = useRef({ version, envios: detalle.fases.flatMap(f => f.versiones) })
  useEffect(() => { paraRecuperar.current = { version, envios: detalle.fases.flatMap(f => f.versiones) } })
  useEffect(() => {
    if (!claveBorrador) return
    let vivo = true
    void leerBorradorDeRevisionGuardado(claveBorrador).then(crudo => {
      if (!vivo) return
      const { version: v, envios } = paraRecuperar.current
      const guardado = leerBorradorDeRevision(crudo)
      const recuperada = guardado ? revisionParaElEnvio(guardado, v, envios, Date.now()) : null
      if (recuperada && !recuperada.deOtroEnvio) {
        // Si en este ratito ya se empezó a marcar o escribir, manda lo nuevo.
        const marcas = recuperada.marcas.map((m, i) => ({ ...m, clave: `r${i}${Math.random().toString(36).slice(2, 6)}` }))
        setNuevas(prev => (prev.length > 0 ? prev : marcas))
        setComentario(prev => (prev.trim() ? prev : recuperada.comentario))
        setNotaInterna(prev => (prev.trim() ? prev : recuperada.notaInterna))
        // Imagen por imagen (31/12/2026): lo que se había dicho de cada una
        // (solo de los archivos que siguen en el envío).
        const guardados = recuperada.veredictos
        if (Object.keys(guardados).length > 0) {
          const archivos = conjuntoDelEnvio(v).archivos
          setEstados(prev => estadosConLoGuardado(prev, guardados, archivos).estados)
          const vuelven = estadosConLoGuardado({}, guardados, archivos).tocadas
          setTocadas(prev => [...new Set([...prev, ...vuelven])])
        }
        toast.success(`Volvió lo que tenías sin mandar: ${resumenDeLoGuardado(recuperada)}.`)
      } else if (recuperada) {
        setOfrecido(recuperada)
      } else if (crudo != null) {
        void borrarBorrador(claveBorrador)
      }
      setBuscado(true)
    })
    return () => { vivo = false }
  }, [claveBorrador])
  // Se guarda solo, un rato después del último cambio.
  // Imagen por imagen (31/12/2026), también lo dicho de cada una.
  useEffect(() => {
    if (!claveBorrador || !buscado || ofrecido) return
    const reloj = window.setTimeout(() => {
      void guardarRevision(claveBorrador, {
        versionId: version.id, marcas: nuevas, comentario, notaInterna, veredictos: veredictosParaElBorrador(estados, tocadas),
      })
    }, 400)
    return () => window.clearTimeout(reloj)
  }, [claveBorrador, buscado, ofrecido, version.id, nuevas, comentario, notaInterna, estados, tocadas])
  /** Guardar ya, sin esperar (antes de pedir que traiga lo último). */
  function guardarAhora() {
    if (!claveBorrador || ofrecido) return
    void guardarRevision(claveBorrador, {
      versionId: version.id, marcas: nuevas, comentario, notaInterna, veredictos: veredictosParaElBorrador(estados, tocadas),
    })
  }
  /** Lo que se había decidido no mandar, o ya se mandó: que no vuelva. */
  function olvidarLoGuardado() {
    if (claveBorrador) void borrarBorrador(claveBorrador)
  }

  useEffect(() => {
    if (!verIA) return
    let vivo = true
    let vueltas = 0
    let reloj: ReturnType<typeof setTimeout> | null = null
    const pedir = () => {
      entregasApi.revisionIA(version.id)
        .then(({ data }) => {
          if (!vivo) return
          setRevisionIA(data)
          if (data.estado === 'pendiente' && ++vueltas < MAX_VUELTAS) reloj = setTimeout(pedir, CADA_MS)
          else if (data.estado === 'pendiente') setRevisionIA({ ...data, estado: 'nada', observaciones: [] })
        })
        // Si no se puede traer, no se muestra nada: la revisión sigue como siempre.
        .catch(() => { if (vivo) setRevisionIA(null) })
    }
    pedir()
    return () => { vivo = false; if (reloj) clearTimeout(reloj) }
  }, [verIA, version.id])

  const esNotebook = useEsNotebook()

  // Ivan (25/11/2026): "a medida que se agregan comentarios, cuando excede el
  // límite de la pantalla nos baja hasta la parte de abajo; quizás debería
  // estar la imagen del lado izquierdo aislada del lado derecho". En la
  // notebook cada columna tiene su desplazamiento (ver el return); en el
  // teléfono la imagen queda fija arriba. Y la marca nueva se enfoca sin el
  // salto del autoFocus: se mueve solo lo justo para que se vea su campo.
  const porEnfocar = useRef<string | null>(null)
  const contenedor = useRef<HTMLDivElement>(null)
  const columnaImagen = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const clave = porEnfocar.current
    if (!clave) return
    porEnfocar.current = null
    const campo = document.querySelector<HTMLTextAreaElement>(`textarea[data-marca="${clave}"]`)
    if (!campo) return
    campo.focus({ preventScroll: true })
    campo.scrollIntoView({ block: 'nearest' })
  }, [nuevas])
  // En el teléfono la imagen queda fija arriba: lo que se enfoca o se lleva a
  // la vista no tiene que quedar tapado por ella.
  useEffect(() => {
    const caja = contenedor.current
    const fija = columnaImagen.current
    if (!caja || !fija) return
    if (esNotebook) { caja.style.scrollPaddingTop = ''; return }
    const medir = () => { caja.style.scrollPaddingTop = `${fija.offsetHeight + 12}px` }
    medir()
    const ro = new ResizeObserver(medir)
    ro.observe(fija)
    return () => ro.disconnect()
  }, [esNotebook])

  // Al tocar algo de la IA, que se vea dónde: si el aro quedó fuera de la
  // vista, se lleva al medio. Se busca unas veces porque si es de otra imagen,
  // aparece cuando carga.
  useEffect(() => {
    if (!obsElegida) return
    let intentos = 0
    let reloj: ReturnType<typeof setTimeout>
    const buscar = () => {
      const pin = document.querySelector(`[data-pin="ia-${obsElegida}"]`)
      if (!pin) { if (++intentos < 15) reloj = setTimeout(buscar, 100); return }
      const caja = pin.getBoundingClientRect()
      const vista = pin.closest('.overflow-y-auto')?.getBoundingClientRect()
      if (vista && (caja.top < vista.top || caja.bottom > vista.bottom)) {
        pin.scrollIntoView({ block: 'center', behavior: 'smooth' })
      }
    }
    reloj = setTimeout(buscar, 50)
    return () => clearTimeout(reloj)
  }, [obsElegida])

  // Qué se revisa: quién lo mandó (la agencia, o la persona de Tienda) y cuándo.
  const hace = detalle.tarea.quienLaHace
  const quienLoMando = hace && hace.tipo !== 'tienda' && hace.nombre ? hace.nombre : nombre(version.subidaPor)
  const fase = detalle.fases.find(f => f.id === version.faseId)
  const deFase = nombreDeFase(fase, detalle.fases)
  const fecha = fechaDelEnvio(version.fecha)
  const esteEnvio = `${deFase ? `${deFase} · ` : ''}${fecha ? t('calendario.revisar.envioDel', { fecha }) : t('calendario.revisar.envio')}`
  // Con qué se compara la imagen de ahora (26/11/2026): lo que eligió la
  // persona; si no, la anterior de su misma medida (un triple con el triple,
  // aunque después hayan llegado los genéricos); si no hay, el envío
  // anterior. Las medidas vienen con la tarjeta: no se pide nada.
  const actual = imagenesDelEnvio.find(i => i.id === activa) ?? null
  const comparacion = conQueComparar(activa, imagenesDelEnvio, candidatos, loDeAntes?.id ?? null, elecciones[activa] ?? null)
  const anterior: Version | null = candidatos.find(v => v.id === comparacion.envio) ?? null
  const imagenAnterior = comparacion.imagen
  const deLaMismaMedida = !!actual && !!anterior
    && mismaMedida(anterior.imagenes.find(i => i.id === imagenAnterior) ?? {}, actual)
  // Hay para elegir si antes llegó más de una imagen.
  const hayParaElegir = candidatos.reduce((n, v) => n + v.imagenes.filter(i => !i.purgada).length, 0) > 1
  function compararCon(envio: string, imagen: string) {
    setElecciones(prev => ({ ...prev, [activa]: { envio, imagen } }))
  }
  // Lo anterior, para comparar: del mismo trabajo, o de la fase de antes.
  // Del mismo día, con la hora: «Antes · 26/11» y «Ahora · 26/11» no dicen nada.
  const mismoDia = !!anterior && diaDelEnvio(anterior.fecha) === diaDelEnvio(version.fecha)
  const diaAnterior = anterior ? (mismoDia ? fechaDelEnvio(anterior.fecha) : diaDelEnvio(anterior.fecha)) : ''
  const diaDeAhora = mismoDia ? fechaDelEnvio(version.fecha) : diaDelEnvio(version.fecha)
  const faseAnterior = anterior && anterior.faseId !== version.faseId
    ? nombreDeFase(detalle.fases.find(f => f.id === anterior.faseId), detalle.fases) : null
  const loAnterior = faseAnterior
    ? `${faseAnterior}${diaAnterior ? ` (${diaAnterior})` : ''}`
    : diaAnterior ? t('calendario.revisar.loAnteriorDel', { dia: diaAnterior }) : t('calendario.revisar.loAnterior')
  /** Cada envío en «Comparar con»: su fecha (y su fase, si se nombran) y
   *  cómo quedó, para reconocerlo («Envío del 25/11, 18:29» · «con cambios»). */
  const partesDelEnvio = (v: Version): PartesDelEnvio => {
    const deSuFase = nombreDeFase(detalle.fases.find(f => f.id === v.faseId), detalle.fases)
    const cuando = fechaDelEnvio(v.fecha)
    const como = t(`calendario.revisar.comoQuedo.${v.estado}`, { defaultValue: '' })
    const envio = cuando ? t('calendario.revisar.envioDel', { fecha: cuando }) : t('calendario.revisar.envio')
    const deLaFase = deSuFase ? `${deSuFase} · ` : ''
    return { envio: `${deLaFase}${envio}`, corto: `${deLaFase}${cuando || envio}`, como: como || null }
  }

  const ordenActiva = actual?.orden ?? 0
  // De qué archivo es la imagen que se mira (02/12/2026): su nombre y su SKU,
  // «Header (mobile) 640x260 · SKU 580735». Los envíos de antes no tienen.
  const archivoActivo: ArchivoDelConjunto | null = actual?.archivo
    ? conjunto.archivos.find(a => a.id === actual.archivo) ?? null : null
  const rotulo = archivoActivo ? rotuloDeArchivo(archivoActivo.nombre, archivoActivo.sku) : null
  const numeroActiva = imagenesDelEnvio.findIndex(i => i.id === activa) + 1
  // Las imágenes entre las que se cambia: el lugar de la imagen toma el alto
  // de la más alta (25/11/2026). Comparando, las de los dos envíos, así las
  // dos columnas (o las dos pestañas, en el teléfono) quedan del mismo alto.
  const vivasDe = (v: Version | null) => (v?.imagenes ?? []).filter(i => !i.purgada).map(i => i.id)
  const vivasDelEnvio = imagenesDelEnvio.filter(i => !i.purgada).map(i => i.id)
  const ronda = comparar ? [...vivasDelEnvio, ...vivasDe(anterior)] : vivasDelEnvio
  const siguienteNumero = Math.max(0, ...version.marcas.map(m => m.numero)) + 1
  const numeroDe = (i: number) => siguienteNumero + i
  const pinesNuevos: Pin[] = nuevas.flatMap((n, i) => (n.imagenId === activa
    ? [{ clave: n.clave, numero: numeroDe(i), x: n.x, y: n.y, tono: 'nuevo' as const, texto: n.texto }]
    : []))
  // Lo que ya se hizo marca en esta revisión: renglón -> número de la marca.
  const hechas: Record<string, number> = Object.fromEntries(
    nuevas.flatMap((n, i) => (n.desde ? [[n.desde, numeroDe(i)]] : [])),
  )

  // Lo que se pidió en el envío anterior (sin contar los que la agencia
  // reemplazó antes de que los revisaran, 25/11/2026: sobre esos nadie pidió
  // nada): sus marcas y lo que se escribió al pedir los cambios.
  const conLoPedido = versionConLoPedido(detalle.fases, version)
  const pedidoAntes = conLoPedido?.marcas ?? []
  const comentariosAntes = (conLoPedido?.decisiones ?? [])
    .filter(d => d.decision === 'cambios' && d.comentario).map(d => d.comentario as string)
  // La lista única (26/11/2026): de `hallazgos`, o de las claves de antes, más
  // lo que se pidió en el envío anterior. Lo de la IA, con su observación.
  const filas: FilaParaRevisar[] = listaParaElRevisor(verIA ? revisionIA : null, { marcas: pedidoAntes, comentarios: comentariosAntes })
    .map(h => {
      if (h.de !== 'ia') return { h, o: null }
      const o = observacionDe(h, revisionIA)
      return { h: { ...h, estado: o.estado }, o }
    })
  // Cuántas quedan para mirar: el número al lado del título del panel.
  const abiertas = cuantasParaRevisar(filas, hechas, pasadas, descartadas)
  // Dónde vio la IA lo que se tocó en la lista: un aro hueco, como una marca
  // pero sin número. Si ya se hizo marca, se ve la marca y no hace falta.
  const elegidaFila = filas.find(f => f.o != null && f.o.id === obsElegida) ?? null
  const observacion = elegidaFila?.o ?? null
  const pinIA: Pin[] = observacion && elegidaFila && observacion.imagenId === activa && observacion.estado !== 'marca'
    && hechas[elegidaFila.h.id] == null && tieneLugar(observacion, version.imagenes)
    ? [{ clave: `ia-${observacion.id}`, numero: 0, x: observacion.x as number, y: observacion.y as number, tono: 'ia', texto: observacion.texto }]
    : []
  const pinesActuales = [...pinesDe(version.marcas, activa), ...pinesNuevos, ...pinIA]
  const hayMarcas = nuevas.length > 0
  // Imagen por imagen, también lo que se dijo de cada una (31/12/2026).
  const hayAlgo = hayMarcas || comentario.trim() !== '' || notaInterna.trim() !== '' || tocadas.length > 0
  // Para pedir cambios hace falta algo que quien la hace VEA: una marca o el
  // comentario. La nota interna no cuenta (el servidor la rechaza igual:
  // quien la hace no sabría qué cambiar).
  const hayParaQuienEntrega = hayMarcas || comentario.trim() !== ''
  const sinTexto = nuevas.findIndex(n => !n.texto.trim())
  const respaldoDe = detalle.puedo.comoRespaldo ? detalle.resumen.aprobadorDeTurno : null
  // Lo que no vino en este envío: un dato, no una alarma.
  const piezas = piezasDelEnvio(version.faltan, version.porQueFaltan, detalle.tarea.piezas?.length ?? 0)
  // Lo que falta mirando los envíos anteriores de la fase (H-142, 18/12/2026:
  // preguntaba por los Header que ya habían llegado en el envío de antes).
  const enLaFase = faltanEnLaFase(detalle.fases, version)
  // Lo que vino fuera de medida (H-163): el dato que la agencia ya veía.
  const fuera = fueraDeMedida(version.archivos, version.imagenes)
  // Lo que falta, para la pregunta antes de aprobar (H-023).
  const faltanSiAprueba = faltanAlAprobar('aprobada', enLaFase?.faltan)
  // El botón grande (25/11/2026): Avanzar, salvo que ya estén todas las piezas.
  // Lo arrastrado ya está: cuenta como pieza que vino (31/12/2026).
  const grande = botonGrandeAlRevisar(
    detalle.tarea.piezas?.length ?? 0, imagenesDelEnvio.length, version.faltan, detalle.limites.imagenes,
  )
  const esUltimaFase = detalle.fases[detalle.fases.length - 1]?.id === version.faseId
  const turno = detalle.resumen.aprobadorDeTurno
  const lugarEnLaCadena = turno != null ? detalle.aprobadores.indexOf(turno) : -1
  const textoAprobar = textoDeAprobar(
    esUltimaFase, lugarEnLaCadena === -1 ? 0 : detalle.aprobadores.length - lugarEnLaCadena - 1,
  )

  // Imagen por imagen: cuántas marcas tiene cada archivo, cómo va la cuenta y
  // qué manda el botón grande (con alguna con cambios, «Avanzar» = 'cambios').
  const marcasDeArchivo = marcasPorArchivo(nuevas, conjunto)
  const cuenta = cuentas(conjunto.archivos, estados, marcasDeArchivo)
  const decisionPrincipal = decisionDelEnvio(cuenta, grande)
  const conHistoria = archivosConHistoria(detalle.fases)
  const comoActivo = archivoActivo ? comoQueda(archivoActivo.id, estados, marcasDeArchivo) : null
  const bloqueadaActiva = !!(archivoActivo && estados[archivoActivo.id]?.bloqueada)
  /** Si la imagen es de algo que viene aprobado de antes (no se marca sin «Reabrir»). */
  function esBloqueada(imagenId: string): boolean {
    const archivo = imagenesDelEnvio.find(i => i.id === imagenId)?.archivo
    return !!(archivo && estados[archivo]?.bloqueada)
  }
  function avisarBloqueada() {
    toast.error('Viene aprobada de antes. Para marcar algo, «Reabrir».')
  }
  /** Lo que se dice de un archivo (null: sin revisar). Reabre lo bloqueado. */
  function decir(id: string, veredicto: Veredicto | null) {
    setEstados(prev => ({ ...prev, [id]: { comentario: prev[id]?.comentario ?? '', veredicto, bloqueada: false } }))
    setTocadas(prev => (prev.includes(id) ? prev : [...prev, id]))
  }
  function aprobarArchivo(id: string) {
    if (estados[id]?.bloqueada) return
    if ((marcasDeArchivo[id] ?? 0) > 0) { toast.error('Tiene marcas tuyas: borralas para aprobarla.'); return }
    decir(id, estados[id]?.veredicto === 'aprobada' ? null : 'aprobada')
  }
  const porEnfocarComentario = useRef<string | null>(null)
  function cambiosEnArchivo(id: string) {
    if (estados[id]?.bloqueada) return
    if (estados[id]?.veredicto === 'cambios' && !(marcasDeArchivo[id] ?? 0)) { decir(id, null); return }
    decir(id, 'cambios')
    // En la notebook, el cursor va a qué cambiar en ella (en el teléfono no:
    // se abriría el teclado y taparía la pieza; ahí se toca la imagen).
    if (esNotebook) porEnfocarComentario.current = id
  }
  function comentarArchivo(id: string, texto: string) {
    setEstados(prev => ({ ...prev, [id]: { veredicto: prev[id]?.veredicto ?? null, bloqueada: false, comentario: texto } }))
    setTocadas(prev => (prev.includes(id) ? prev : [...prev, id]))
  }
  function aprobarSinRevisar() {
    const sinRevisar = conjunto.archivos.filter(a => comoQueda(a.id, estados, marcasDeArchivo) === 'sin-revisar')
    setEstados(prev => {
      const nuevo = { ...prev }
      for (const a of sinRevisar) nuevo[a.id] = { comentario: prev[a.id]?.comentario ?? '', veredicto: 'aprobada', bloqueada: false }
      return nuevo
    })
    setTocadas(prev => [...new Set([...prev, ...sinRevisar.map(a => a.id)])])
  }
  function elegirArchivo(a: ArchivoDelConjunto) {
    const imagen = imagenesDelEnvio.find(i => i.archivo === a.id && !i.purgada)
    if (imagen) { setActiva(imagen.id); setLadoMovil('nueva') }
  }
  useEffect(() => {
    const id = porEnfocarComentario.current
    if (!id) return
    porEnfocarComentario.current = null
    const campo = document.querySelector<HTMLTextAreaElement>(`textarea[data-comentario-archivo="${id}"]`)
    if (!campo) return
    campo.focus({ preventScroll: true })
    campo.scrollIntoView({ block: 'nearest' })
  }, [estados])

  function hayLugarParaOtraMarca(): boolean {
    if (nuevas.length + version.marcas.length >= detalle.limites.marcas) {
      toast.error(t('calendario.revisar.demasiadasMarcas', { n: detalle.limites.marcas }))
      return false
    }
    return true
  }

  function poner(x: number, y: number) {
    if (porImagen && esBloqueada(activa)) { avisarBloqueada(); return }
    if (!hayLugarParaOtraMarca()) return
    if (archivoActivo) setTocadas(prev => (prev.includes(archivoActivo.id) ? prev : [...prev, archivoActivo.id]))
    const clave = nuevaClave()
    porEnfocar.current = clave
    setNuevas(prev => [...prev, { clave, imagenId: activa, x, y, texto: '' }])
    setElegido(clave)
  }

  /** Tocar algo de la IA: se va a su imagen y se ve dónde lo vio. */
  function elegirFila({ o }: FilaParaRevisar) {
    if (!o) return
    if (obsElegida === o.id) { setObsElegida(null); return }
    setObsElegida(o.id)
    if (o.imagenId && version.imagenes.some(i => i.id === o.imagenId)) setActiva(o.imagenId)
    // Comparando en el teléfono, la que tiene el aro es la de ahora.
    setLadoMovil('nueva')
    setElegido(`ia-${o.id}`)
  }

  /** La imagen de este envío en el lugar de la de una marca del anterior
   *  (la misma pieza corregida), o la que se está mirando. */
  function mismaImagenQue(m: Marca): string {
    const orden = conLoPedido?.imagenes.find(i => i.id === m.imagenId)?.orden
    return version.imagenes.find(i => i.orden === orden && !i.purgada)?.id ?? activa
  }

  /** «Marcar»: una marca tuya con el texto del renglón, que podés corregir
   *  antes de mandar. Lo de la IA va donde lo vio (y queda anotado que salió
   *  de ahí); lo que se pidió con una marca en el envío anterior, en el mismo
   *  lugar de la misma imagen; lo demás, en el medio de la que se está
   *  mirando (si no va ahí, se borra y se toca donde va). Sin imágenes, o lo
   *  que no se pudo abrir: al comentario, que quien la hace sí ve. */
  function marcarFila({ h, o }: FilaParaRevisar) {
    if (version.imagenes.length === 0 || h.de === 'archivo') {
      const texto = o ? textoConArchivo(o) : h.texto
      setComentario(prev => `${prev.trim() ? `${prev.trimEnd()}\n` : ''}- ${texto}`)
      setPasadas(prev => (prev.includes(h.id) ? prev : [...prev, h.id]))
      if (o && obsElegida === o.id) setObsElegida(null)
      return
    }
    if (!hayLugarParaOtraMarca()) return
    const clave = nuevaClave()
    if (o) {
      const m = marcaDesdeObservacion(o, version.imagenes, activa)
      setNuevas(prev => [...prev, { clave, ...m, observacionIA: o.id, desde: h.id }])
      setActiva(m.imagenId)
      setObsElegida(null)
    } else {
      const antes = pedidoAntes.find(m => m.id === h.id)
      const imagenId = antes ? mismaImagenQue(antes) : activa
      if (porImagen && esBloqueada(imagenId)) { avisarBloqueada(); return }
      setNuevas(prev => [...prev, { clave, imagenId, x: antes?.x ?? 0.5, y: antes?.y ?? 0.5, texto: h.texto, desde: h.id }])
      setActiva(imagenId)
    }
    setElegido(clave)
  }

  function deshacerFila({ h }: FilaParaRevisar) {
    setNuevas(prev => prev.filter(n => n.desde !== h.id))
  }

  /** «Traerlo a este envío» (H-095): las marcas del envío anterior, cada una
   *  en la imagen del mismo lugar (hasta el tope de marcas), y lo escrito
   *  abajo de lo que ya haya. */
  function traerLoGuardado() {
    if (!ofrecido) return
    const lugar = Math.max(0, detalle.limites.marcas - version.marcas.length - nuevas.length)
    const marcas = ofrecido.marcas.slice(0, lugar)
    const sumar = (prev: string, texto: string) => (!texto.trim() ? prev : prev.trim() ? `${prev.trimEnd()}\n${texto}` : texto)
    setNuevas(prev => [...prev, ...marcas.map((m, i) => ({ ...m, clave: `t${i}${Math.random().toString(36).slice(2, 6)}` }))])
    setComentario(prev => sumar(prev, ofrecido.comentario))
    setNotaInterna(prev => sumar(prev, ofrecido.notaInterna))
    if (marcas[0]) setActiva(marcas[0].imagenId)
    if (marcas.length < ofrecido.marcas.length) toast.error(t('calendario.revisar.demasiadasMarcas', { n: detalle.limites.marcas }))
    setOfrecido(null)
  }

  function descartarLoGuardado() {
    setOfrecido(null)
    olvidarLoGuardado()
  }

  /** «Descartar»: lo de la IA queda guardado ya (el siguiente de la cadena lo
   *  ve descartado); lo demás, solo mientras se revisa. */
  async function descartarFila({ h, o }: FilaParaRevisar, descartada: boolean) {
    if (o && revisionIA?.observaciones.some(x => x.id === o.id)) {
      try {
        const { data } = await entregasApi.descartarObservacionIA(version.id, o.id, descartada)
        setRevisionIA(prev => (prev ? { ...prev, observaciones: prev.observaciones.map(x => (x.id === o.id ? data : x)) } : prev))
        if (descartada && obsElegida === o.id) setObsElegida(null)
      } catch (e) {
        toast.error(detalleDeError(e) ?? 'No se pudo guardar. Probá de nuevo.')
      }
      return
    }
    setDescartadas(prev => (descartada ? (prev.includes(h.id) ? prev : [...prev, h.id]) : prev.filter(x => x !== h.id)))
  }

  async function decidir(decision: TipoDecision) {
    if (enviando) return
    if (sinTexto !== -1) {
      toast.error(`Escribí qué hay que cambiar en la marca ${numeroDe(sinTexto)}.`)
      return
    }
    setEnviando(decision)
    try {
      const { data } = await entregasApi.decidir(version.id, {
        decision,
        comentario: comentario.trim() || null,
        marcas: nuevas.map(n => ({
          imagenId: n.imagenId, x: n.x, y: n.y, texto: n.texto.trim(), observacionIA: n.observacionIA ?? null,
        })),
        notaInterna: notaInterna.trim() || null,
        // Imagen por imagen: uno por archivo (lo sin revisar va aprobado: se
        // preguntó antes, o no se tocó nada y mandar es aprobar todo).
        ...(porImagen ? { veredictos: veredictosParaMandar(conjunto.archivos, estados, marcasDeArchivo) } : {}),
      })
      // Lo que se mandó ya no es un borrador (H-095).
      olvidarLoGuardado()
      // Con marcas o solo con el comentario, y a quién vuelve (H-097: decía
      // «con tus marcas» aunque no hubiera ninguna).
      const texto = porImagen && decision === 'cambios'
        ? textoAlMandarPorImagen({ ...cuenta, aprobadas: cuenta.aprobadas + cuenta.sinRevisar, sinRevisar: 0 }, quienLoMando)
        : porImagen && decision === 'avanzar'
          ? 'Listo: quedaron aprobadas. La agencia sigue con lo que falta.'
          : decision === 'cambios'
        ? textoAlPedirCambios(nuevas.length, quienLoMando)
        : decision === 'avanzar'
          ? 'Listo: le diste el OK. Sigue con lo que falta.'
          : data.resultado === 'aprobada'
            ? (data.entrega?.momento === 'aprobada'
              ? t('calendario.revisar.quedoAprobada')
              : deFase ? t('calendario.revisar.aprobasteFase', { fase: deFase }) : t('calendario.revisar.aprobasteParte'))
            : 'Aprobaste tu parte: ahora la revisa el siguiente de la cadena.'
      toast.success(texto)
      onListo()
    } catch (e) {
      // La agencia volvió a mandar mientras se revisaba (o alguien ya lo
      // decidió): el servidor no deja decidir sobre lo viejo (409). Lo
      // marcado queda guardado y «Traer lo último» abre lo nuevo sin
      // perderlo (H-095: «recargá» borraba las marcas).
      const conflicto = (e as { response?: { status?: number } })?.response?.status === 409
      if (conflicto && onTraerLoUltimo) {
        guardarAhora()
        toast.error(detalleDeError(e) ?? 'Mientras revisabas cambió lo que está para revisar.', {
          description: 'Lo que marcaste y escribiste quedó guardado.',
          duration: 15_000,
          action: { label: 'Traer lo último', onClick: onTraerLoUltimo },
        })
      } else {
        toast.error(detalleDeError(e) ?? 'No se pudo guardar la decisión. Probá de nuevo.')
      }
      setEnviando(null)
    }
  }

  /** Los botones de decidir pasan por acá: aprobar con piezas del pedido que
   *  faltan primero pregunta (H-023 de la auditoría del 25/11/2026: aprobaba
   *  sin preguntar y la pieza no llegaba nunca); avanzar con todas las
   *  piezas pide decir qué falta (H-036: a la agencia le llegaba «entregá lo
   *  que falta» y no faltaba nada). */
  function elegir(decision: TipoDecision, yaPreguntoPorElLink = false) {
    if (enviando) return
    if (!yaPreguntoPorElLink && preguntarSinAbrir(decision, version.imagenes.length, version.link, abrioMateriales)) {
      setSinAbrirPara(decision)
      return
    }
    if (faltanAlAprobar(decision, enLaFase?.faltan)) {
      setConfirmandoAprobar(true)
      return
    }
    if (decision === 'avanzar' && avanzarSinDecirQueFalta(grande, comentario)) {
      toast.error(t('calendario.revisar.avanzarConTodo'))
      campoComentario.current?.focus()
      return
    }
    void decidir(decision)
  }

  /** El botón grande de la revisión imagen por imagen: antes de mandar, que
   *  cada una con cambios diga qué, y preguntar por las que quedaron sin
   *  revisar (si se revisó alguna a mano). */
  function mandar(decision: TipoDecision, yaPregunto = false) {
    if (enviando) return
    const sinDecir = conCambiosSinDecirQue(conjunto.archivos, estados, marcasDeArchivo, comentario)
    if (sinDecir.length > 0) {
      const a = conjunto.archivos.find(x => x.id === sinDecir[0])
      if (a) elegirArchivo(a)
      toast.error(`Decí qué cambiar en «${a ? nombreDeArchivo(a) : 'la imagen'}»: tocala donde va el cambio o escribilo.`)
      return
    }
    if (!yaPregunto && preguntarPorSinRevisar(cuenta, tocadas.length + nuevas.length)) {
      setPreguntandoSinRevisar(decision)
      return
    }
    elegir(decision)
  }

  // Teclas (imagen por imagen): A aprueba la que se mira, C le pide cambios,
  // H abre su historia, y las flechas pasan de una a otra. No mientras se
  // escribe, ni con algo abierto encima.
  const atajos = useRef({ aprobar: () => {}, cambios: () => {}, historia: () => {}, mover: (_paso: number) => {} })
  useEffect(() => {
    atajos.current = {
      aprobar: () => { if (archivoActivo) aprobarArchivo(archivoActivo.id) },
      cambios: () => { if (archivoActivo) cambiosEnArchivo(archivoActivo.id) },
      historia: () => { if (archivoActivo && conHistoria.has(archivoActivo.id)) setHistoriaDe(archivoActivo.id) },
      mover: (paso: number) => {
        const i = vivasDelEnvio.indexOf(activa)
        const siguiente = vivasDelEnvio[i + paso]
        if (siguiente) setActiva(siguiente)
      },
    }
  })
  useEffect(() => {
    if (!porImagen) return
    const tecla = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
      const donde = e.target as HTMLElement | null
      if (donde?.closest('input, textarea, select, [contenteditable="true"], [role="dialog"]')) return
      if (document.querySelector('[data-encima-de-la-tarjeta]')) return
      const k = e.key.toLowerCase()
      if (k === 'arrowright') atajos.current.mover(1)
      else if (k === 'arrowleft') atajos.current.mover(-1)
      else if (k === 'a') atajos.current.aprobar()
      else if (k === 'c') atajos.current.cambios()
      else if (k === 'h') atajos.current.historia()
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [porImagen])

  function cancelar() {
    if (hayAlgo && !confirmandoSalir) { setConfirmandoSalir(true); return }
    // Salir sin mandar es descartar lo de esta revisión. Lo que se ofrecía
    // del envío anterior y no se tocó sigue guardado para la próxima.
    if (!ofrecido) olvidarLoGuardado()
    onCancelar()
  }

  // La ✕ de arriba y el Esc (31/12/2026): lo mismo que «Cancelar», pero nunca
  // salen de un toque si hay algo sin mandar. Con la pregunta ya a la vista,
  // la ✕ lleva el foco a «Salir sin mandar» (la pregunta está abajo, lejos de
  // la ✕) y el Esc la cierra, como «Seguir revisando»: dos Esc seguidos no
  // tiran nada. El Esc cierra primero lo que esté abierto encima.
  const salirSinMandar = useRef<HTMLButtonElement>(null)
  function salirDesdeArriba(conEsc: boolean) {
    if (enviando) return
    if (conEsc) {
      // La lista de «Comparar con» se cierra sola con su propio Esc.
      if (eligiendo) return
      if (confirmandoSalir) { setConfirmandoSalir(false); return }
      if (confirmandoAprobar || sinAbrirPara || preguntandoSinRevisar) {
        setConfirmandoAprobar(false); setSinAbrirPara(null); setPreguntandoSinRevisar(null); return
      }
    }
    if (confirmandoSalir) { salirSinMandar.current?.focus(); return }
    cancelar()
  }
  useImperativeHandle(salida, () => ({ salir: salirDesdeArriba }))

  // Un envío puede venir solo con un link (16/11/2026: "imágenes y/o un
  // link"): no hay dónde marcar, se revisa en el link y se escribe qué cambiar.
  const sinImagenes = imagenesDelEnvio.length === 0
  const imagenNueva = sinImagenes ? (
    <div className={`flex flex-col items-center gap-3 border-dashed px-5 py-8 text-center ${CAJA}`}>
      <p className="max-w-sm text-sm text-slate-700 dark:text-slate-200">{t('calendario.revisar.soloLink')}</p>
      {version.link && (
        <a href={version.link} target="_blank" rel="noopener noreferrer" onClick={() => setAbrioMateriales(true)} className={claseDeBoton('primario')}>
          <ExternalLink className="h-4 w-4" aria-hidden /> Abrir los materiales
        </a>
      )}
    </div>
  ) : (
    <ImagenConMarcas
      imagenId={activa}
      pines={pinesActuales}
      onTocar={enviando ? undefined : poner}
      elegido={elegido}
      onElegirPin={clave => {
        setElegido(clave)
        // Tocar una marca no cambia la lista; tocar otra cosa que no sea el
        // aro de la IA deja de mostrarlo.
        if (!clave.startsWith('ia-')) setObsElegida(null)
      }}
      // La caja ocupa casi toda la pantalla (19/11/2026): la imagen, grande.
      // En el teléfono queda fija arriba mientras se escribe: más baja. En
      // la notebook, lo que deja la columna después de la tira y la ayuda:
      // entra todo sin desplazar (25/11/2026). Comparando, todo el alto que
      // le deja su columna (ver EnSuLugar).
      claseImagen={comparar ? COMPARANDO
        // Imagen por imagen, en el teléfono un poco más baja: arriba van los dos botones.
        : imagenesDelEnvio.length > 1
          ? `${porImagen ? 'max-h-[28vh]' : 'max-h-[34vh]'} lg:max-h-[calc(100%_-_7.5rem)]`
          : `${porImagen ? 'max-h-[28vh]' : 'max-h-[34vh]'} lg:max-h-[calc(100%_-_3rem)]`}
      etiqueta={`${t('calendario.revisar.imagenDe', { envio: esteEnvio, n: ordenActiva + 1 })}${rotulo ? `: ${rotulo}` : ''}`}
      ronda={ronda}
      sinFondo
    />
  )
  const imagenVieja = imagenAnterior && anterior ? (
    <ImagenConMarcas
      imagenId={imagenAnterior}
      pines={pinesDe(anterior.marcas, imagenAnterior)}
      claseImagen={COMPARANDO}
      etiqueta={t('calendario.revisar.imagenDe', { envio: loAnterior, n: comparacion.numero ?? 1 })}
      ronda={ronda}
      sinFondo
    />
  ) : null

  // La tira de miniaturas de este envío: cambia la imagen de ahora. Al
  // comparar va adentro de la columna «Ahora» (24/11/2026: abajo de las dos
  // parecía de lo anterior).
  const tiraNueva = imagenesDelEnvio.length > 1 ? (
    <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label={t('calendario.revisar.imagenesDe', { envio: esteEnvio })}>
      {imagenesDelEnvio.map((im, i) => {
        const cuantas = nuevas.filter(n => n.imagenId === im.id).length
        // Qué pieza es (H-114): al pasar el mouse y para el lector de
        // pantalla; la que se mira, además, arriba con su nombre.
        const que = rotuloDeMiniatura(im, conjunto.archivos)
        // Cómo va (31/12/2026): un tilde verde si está aprobada, el lápiz rojo
        // si tiene cambios sin marcas (con marcas, su número), siempre con la
        // palabra para el lector de pantalla.
        const como = im.archivo && porImagen ? comoQueda(im.archivo, estados, marcasDeArchivo) : null
        const bloqueada = !!(im.archivo && estados[im.archivo]?.bloqueada)
        const palabra = como === 'aprobada' ? (bloqueada ? 'aprobada antes' : 'aprobada') : como === 'cambios' ? 'con cambios' : como ? 'sin revisar' : null
        return (
          <button
            key={im.id}
            type="button"
            role="tab"
            aria-selected={im.id === activa}
            aria-label={`Imagen ${i + 1}${que ? `: ${que}` : ''}${palabra ? `, ${palabra}` : ''}`}
            title={que ? `${que}${palabra ? ` · ${palabra}` : ''}` : undefined}
            onClick={() => setActiva(im.id)}
            className={`relative shrink-0 rounded-sm p-0.5 transition ${im.id === activa ? 'ring-2 ring-brand-600 dark:ring-brand-400' : 'opacity-70 hover:opacity-100'}`}
          >
            <Miniatura imagenId={im.id} etiqueta={`Imagen ${i + 1}`} className={comparar ? 'h-12 w-12' : 'h-12 w-12 lg:h-16 lg:w-16'} />
            {cuantas > 0 ? (
              <NumeroDeMarca numero={cuantas} className="absolute -right-1.5 -top-1.5 !h-5 !min-w-[1.25rem] ring-2 ring-white dark:ring-neutral-800" />
            ) : como === 'cambios' ? (
              <span aria-hidden className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-sm bg-red-600 text-white ring-2 ring-neutral-800">
                <PenLine className="h-3 w-3" />
              </span>
            ) : null}
            {como === 'aprobada' && (
              <span aria-hidden className="absolute -bottom-1.5 -left-1.5 flex h-5 w-5 items-center justify-center rounded-sm bg-green-700 text-white ring-2 ring-neutral-800">
                {bloqueada ? <Lock className="h-3 w-3" /> : <Check className="h-3.5 w-3.5" strokeWidth={3} />}
              </span>
            )}
          </button>
        )
      })}
    </div>
  ) : null
  // La de lo anterior, si tenía varias: cambia solo la de «Antes» (queda
  // elegida para esta imagen de ahora, como en «Comparar con»). Las que borró
  // la purga de antes del 19/11/2026 no se ofrecen.
  const tiraAnterior = comparar && anterior && anterior.imagenes.filter(i => !i.purgada).length > 1 ? (
    <div className="flex gap-2 overflow-x-auto pb-1" role="tablist" aria-label={t('calendario.revisar.imagenesDe', { envio: loAnterior })}>
      {anterior.imagenes.map((im, i) => (im.purgada ? null : (
        <button
          key={im.id}
          type="button"
          role="tab"
          aria-selected={im.id === imagenAnterior}
          onClick={() => compararCon(anterior.id, im.id)}
          className={`relative shrink-0 rounded-sm p-0.5 transition ${im.id === imagenAnterior ? 'ring-2 ring-slate-500 dark:ring-slate-300' : 'opacity-70 hover:opacity-100'}`}
        >
          <Miniatura imagenId={im.id} etiqueta={`Imagen ${i + 1}`} className="h-12 w-12" />
        </button>
      )))}
    </div>
  ) : null
  // Comparando de verdad: hay con qué (si no, se ve la de ahora sola).
  const comparando = comparar && imagenVieja != null
  // Con algo escrito no se pliega: se manda con la decisión y tiene que verse.
  const notaAbierta = conNota || notaInterna.trim() !== ''
  const conMayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1)

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* Tres zonas que no se mezclan (Ivan, 26/11/2026: «no está diferenciada
          la parte de la inteligencia artificial del costado con la parte de la
          izquierda, que es donde están las imágenes»): el visor, oscuro y
          neutro, con la pieza; el panel gris «Para revisar», con su título
          fijo; y abajo, la barra con las acciones. En la notebook, el visor a
          la izquierda y el panel a la derecha, cada uno con su
          desplazamiento: agregar marcas mueve solo el panel, nunca la imagen
          (25/11/2026). En el teléfono, uno abajo del otro, con la imagen fija
          arriba: tocar algo de la lista muestra dónde está sin tener que
          subir. Por eso el visor son dos bloques hermanos del panel (la
          cabecera y la pieza): lo fijo tiene que estar al lado de lo que se
          desplaza. */}
      <div
        ref={contenedor}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain lg:grid lg:grid-cols-[minmax(0,1fr)_24rem] lg:grid-rows-[auto_minmax(0,1fr)] lg:overflow-hidden xl:grid-cols-[minmax(0,1fr)_26rem]"
      >
        {/* El visor, arriba: qué se revisa, quién lo mandó, cuándo y lo que dijo. */}
        <div className={`${VISOR} flex flex-wrap items-start justify-between gap-x-6 gap-y-3 px-4 pb-1 pt-4 sm:px-6 lg:col-start-1 lg:row-start-1`}>
          <div className="min-w-0 max-w-3xl">
            <h3 className={`text-lg font-semibold leading-snug ${TEXTO}`}>{t('calendario.revisar.titulo', { quien: quienLoMando })}</h3>
            <p className={`text-sm ${TEXTO_SUAVE}`}>
              {esteEnvio} · {t('calendario.revisar.loSubio', { nombre: nombre(version.subidaPor) })}
            </p>
            {/* La imagen que se mira, por su nombre (02/12/2026). */}
            {rotulo && (
              <p className={`break-words text-sm font-semibold ${TEXTO}`} title={archivoActivo?.original}>{rotulo}</p>
            )}
            {/* La ficha del original (31/12/2026, Ivan: «si es JPG, PNG, SVG,
                cuánto mide, cuánto pesa (…) muchas veces eso llega mal»):
                formato, medida y peso, y contra lo pedido («Pedido 1920×416 ·
                Llegó 1920×400»). Reemplaza al aviso de «No es de ninguna
                medida del pedido» (H-163), que ahora dice además cuánto. */}
            {archivoActivo && (
              <FichaDeArchivo archivo={archivoActivo} piezas={detalle.tarea.piezas} grande className="mt-1.5" />
            )}
            {(version.comentario || version.link) && (
              <p className="mt-1 whitespace-pre-line break-words text-sm text-slate-300">
                {version.comentario && (
                  <><span className={`font-semibold ${TEXTO}`}>{t('calendario.revisar.nota')}:</span> «{version.comentario}»</>
                )}
                {version.link && (
                  <a href={version.link} target="_blank" rel="noopener noreferrer" onClick={() => setAbrioMateriales(true)}
                    className={`${version.comentario ? 'ml-2' : ''} inline-flex items-center gap-1 font-semibold text-brand-300 underline underline-offset-2`}>
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden /> Abrir el original
                  </a>
                )}
              </p>
            )}
          </div>
          {anterior && (
            <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
              {/* Con qué se compara (Ivan, 26/11/2026: «deberíamos poder
                  elegir con qué entrega comparar ese material»): la miniatura
                  y el envío; al tocarlo, los envíos anteriores con sus
                  imágenes, para elegir cualquiera. */}
              {comparar && hayParaElegir && (
                <BotonCompararCon
                  ref={botonCompararCon}
                  imagen={imagenAnterior}
                  partes={partesDelEnvio(anterior)}
                  abierta={eligiendo}
                  idLista={idListaComparar}
                  onClick={() => setEligiendo(v => !v)}
                />
              )}
              {/* Apretado (comparando), en el azul de «estás acá». */}
              <Boton
                variante={comparar ? 'primario' : 'secundario'}
                onClick={() => { setComparar(v => !v); setEligiendo(false) }}
                aria-pressed={comparar}
              >
                {comparar ? t('calendario.revisar.dejarDeComparar') : t('calendario.revisar.compararCon', { anterior: loAnterior })}
              </Boton>
            </div>
          )}
          {/* La lista va en el lugar, a todo el ancho del visor: se elige y se cierra. */}
          {comparar && eligiendo && anterior && (
            <ListaParaComparar
              id={idListaComparar}
              envios={candidatos}
              partesDe={partesDelEnvio}
              actual={actual}
              elegida={imagenAnterior}
              onElegir={(envio, imagen) => {
                compararCon(envio, imagen)
                setEligiendo(false)
                botonCompararCon.current?.focus()
              }}
              onCerrar={() => { setEligiendo(false); botonCompararCon.current?.focus() }}
              className="mb-2 basis-full"
            />
          )}
        </div>

        {/* La pieza, grande. En el teléfono queda fija arriba mientras se
            baja por la lista. Comparando, en la notebook es una pila: el
            aviso, las dos columnas y lo que sobra de alto es de las
            imágenes, que entran enteras sin desplazar (26/11/2026). */}
        <div
          ref={columnaImagen}
          className={`${VISOR} space-y-3 px-4 pb-4 pt-3 sm:px-6 lg:col-start-1 lg:row-start-2 lg:min-h-0 lg:overflow-y-auto lg:overscroll-contain ${comparando ? 'lg:flex lg:flex-col' : ''} ${sinImagenes ? '' : 'sticky top-0 z-10 lg:static'}`}
        >
          {/* Imagen por imagen (31/12/2026): cómo va la que se mira y los dos
              botones, a mano en el teléfono (este bloque queda fijo arriba). */}
          {porImagen && archivoActivo && comoActivo && !sinImagenes && (
            <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2 lg:shrink-0">
              <p className="flex min-w-0 items-baseline gap-2 text-sm">
                <EstadoDeImagen como={comoActivo} bloqueada={bloqueadaActiva} className="text-sm" />
                {bloqueadaActiva && <span className={`hidden text-xs sm:inline ${TEXTO_SUAVE}`}>No se volvió a mandar</span>}
              </p>
              <BotonesDeVeredicto
                como={comoActivo}
                bloqueada={bloqueadaActiva}
                conMarcas={(marcasDeArchivo[archivoActivo.id] ?? 0) > 0}
                deshabilitado={!!enviando}
                conHistoria={conHistoria.has(archivoActivo.id)}
                onAprobar={() => aprobarArchivo(archivoActivo.id)}
                onCambios={() => cambiosEnArchivo(archivoActivo.id)}
                onReabrir={() => decir(archivoActivo.id, null)}
                onHistoria={() => setHistoriaDe(archivoActivo.id)}
              />
            </div>
          )}
          {comparando ? (
            <>
              {/* En el teléfono no entran dos lado a lado: pestañas. */}
              <div className="segmentado rounded sm:hidden" role="tablist" aria-label="Qué ver">
                <button type="button" role="tab" aria-selected={ladoMovil === 'anterior'} onClick={() => setLadoMovil('anterior')} className="segmento rounded-sm">
                  {t('calendario.revisar.antes', { cuando: diaAnterior || loAnterior })}
                </button>
                <button type="button" role="tab" aria-selected={ladoMovil === 'nueva'} onClick={() => setLadoMovil('nueva')} className="segmento rounded-sm">
                  {t('calendario.revisar.ahora', { cuando: diaDeAhora })}
                </button>
              </div>
              {/* Ninguna de antes mide como esta (lo primero de una pieza): se
                  ve la del envío anterior, y se dice. Va arriba de las dos
                  columnas: es de la comparación, y así las dos imágenes quedan
                  del mismo alto. */}
              {comparacion.sinMedidaIgual ? (
                <Aviso tono="atencion">{t('calendario.revisar.sinMedidaIgual')}</Aviso>
              ) : comparacion.por === 'primera' && (
                <Aviso tono="atencion">
                  {t('calendario.revisar.sinPareja', { anterior: conMayuscula(loAnterior), n: numeroActiva, m: comparacion.numero })}
                  {tiraAnterior ? ` ${t('calendario.revisar.elegiOtra')}` : ''}
                </Aviso>
              )}
              {/* Cada columna con lo suyo (24/11/2026): la imagen, su número y
                  su tira de miniaturas. Si una columna tiene tira y la otra no,
                  la otra deja el mismo lugar: las imágenes, del mismo alto. */}
              <div className="grid gap-3 sm:grid-cols-2 lg:min-h-0 lg:flex-1 lg:grid-rows-[minmax(0,1fr)]">
                <figure className={`space-y-2 lg:flex lg:min-h-0 lg:flex-col ${ladoMovil === 'anterior' ? '' : 'hidden sm:block'}`}>
                  <figcaption className="text-xs font-semibold text-slate-300">
                    {t('calendario.revisar.antes', { cuando: faseAnterior ? loAnterior : diaAnterior || loAnterior })}
                    {anterior && anterior.imagenes.length > 1 ? ` · ${t('calendario.revisar.imagenN', { n: comparacion.numero })}` : ''}
                    {/* Que es la misma pieza se ve; que mide lo mismo, se dice. */}
                    {deLaMismaMedida ? ` · ${t('calendario.revisar.mismaMedida')}` : ''}
                  </figcaption>
                  <div className="lg:min-h-0 lg:flex-1">{imagenVieja}</div>
                  {tiraAnterior ?? (tiraNueva && <div aria-hidden className="hidden h-14 shrink-0 lg:block" />)}
                </figure>
                <figure className={`space-y-2 lg:flex lg:min-h-0 lg:flex-col ${ladoMovil === 'nueva' ? '' : 'hidden sm:block'}`}>
                  <figcaption className="text-xs font-semibold text-brand-300">
                    {t('calendario.revisar.ahora', { cuando: diaDeAhora })}
                    {imagenesDelEnvio.length > 1 ? ` · ${t('calendario.revisar.imagenN', { n: numeroActiva })}` : ''}
                  </figcaption>
                  <div className="lg:min-h-0 lg:flex-1">{imagenNueva}</div>
                  {tiraNueva ?? (tiraAnterior && <div aria-hidden className="hidden h-14 shrink-0 lg:block" />)}
                </figure>
              </div>
            </>
          ) : (
            <>
              {imagenNueva}
              {tiraNueva}
            </>
          )}

          {/* Comparando, en la notebook lo dice la barra de abajo («¿Algo
              para cambiar? Tocá la imagen.») y el lugar es de las imágenes. */}
          {/* Imagen por imagen, en el teléfono no va: los botones de arriba ya
              lo dicen y el lugar fijo es poco (la lista tiene que verse). */}
          {!sinImagenes && (
            <p className={`text-sm ${TEXTO_SUAVE} ${comparando ? 'lg:hidden' : ''} ${porImagen ? 'hidden lg:block' : ''}`}>
              {porImagen && bloqueadaActiva
                ? 'Viene aprobada de antes: para marcar algo, «Reabrir».'
                : porImagen
                  ? 'Tocá la imagen donde hay que cambiar algo: queda una marca y la imagen pasa a «Con cambios».'
                  : 'Tocá la imagen donde hay que cambiar algo: queda una marca numerada.'}
            </p>
          )}
        </div>

        {/* El panel «Para revisar», aparte: su gris, su borde y su título
            fijo arriba. Primero la lista; abajo, lo que sale de esta
            revisión (tus marcas, el comentario, la nota interna). */}
        <section
          aria-labelledby="para-revisar"
          className={`${PANEL} ${LINEA} border-t lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:flex lg:min-h-0 lg:flex-col lg:border-l lg:border-t-0`}
        >
          <div className={`${LINEA} px-4 pt-4 sm:px-6 lg:shrink-0 lg:border-b lg:px-5 lg:pb-3`}>
            <div className="flex min-h-[32px] items-center gap-3">
              <ListChecks aria-hidden className="h-[18px] w-[18px] shrink-0 text-slate-700 dark:text-slate-300" />
              <h3 id="para-revisar" className={`text-base font-semibold leading-snug ${TEXTO}`}>
                {t('calendario.revisar.paraRevisar')}
                {abiertas > 0 && <>{' '}<span className="ml-1 font-normal tabular-nums text-slate-600 dark:text-slate-400">{abiertas}</span></>}
              </h3>
            </div>
            <p className={`mt-0.5 text-xs leading-snug ${TEXTO_SUAVE}`}>{t('calendario.revisar.loQueLlega')}</p>
          </div>

          <div className="space-y-5 px-4 pb-6 pt-3 sm:px-6 lg:min-h-0 lg:flex-1 lg:overflow-y-auto lg:overscroll-contain lg:px-5">
            {/* Lo que quedó sin mandar del envío anterior (H-095): la agencia
                volvió a mandar mientras se revisaba. */}
            {ofrecido && (
              <Aviso tono="atencion" titulo="Tenías una revisión sin mandar" role="status">
                <p>
                  Del envío anterior quedó {resumenDeLoGuardado(ofrecido)}.
                  {ofrecido.marcas.length > 0 && ' Cada marca va a la imagen del mismo lugar en este envío.'}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Boton variante="primario" onClick={traerLoGuardado} disabled={!!enviando}>Traerlo a este envío</Boton>
                  <Boton onClick={descartarLoGuardado} disabled={!!enviando}>Descartar</Boton>
                </div>
              </Aviso>
            )}
            {respaldoDe != null && (
              <Aviso>
                Le tocaba a {nombre(respaldoDe)}. Decidís vos como respaldo: queda anotado.
              </Aviso>
            )}

            {porImagen && (
              <ListaPorImagen
                conjunto={conjunto}
                estados={estados}
                marcas={marcasDeArchivo}
                activo={archivoActivo?.id ?? null}
                cuenta={cuenta}
                deshabilitado={!!enviando}
                conHistoria={a => conHistoria.has(a.id)}
                onElegir={elegirArchivo}
                onAprobar={aprobarArchivo}
                onCambios={cambiosEnArchivo}
                onReabrir={id => decir(id, null)}
                onComentario={comentarArchivo}
                onHistoria={setHistoriaDe}
                onAprobarSinRevisar={aprobarSinRevisar}
              />
            )}

            <ParaRevisar
              conTitulo={false}
              filas={filas}
              revision={verIA ? revisionIA : null}
              imagenes={version.imagenes}
              verIA={verIA}
              elegida={obsElegida}
              hechas={hechas}
              pasadas={pasadas}
              descartadas={descartadas}
              deshabilitado={!!enviando}
              onElegir={elegirFila}
              onMarcar={marcarFila}
              onDeshacer={deshacerFila}
              onDescartar={descartarFila}
            />

            {/* Lo que no vino en este envío: un dato, sin alarma. */}
            <PiezasQueNoVinieron piezas={piezas} quien={quienLoMando} vinieronAntes={enLaFase?.vinieronAntes} fueraDeMedida={fuera} />

            {/* Marcas que ya trae este mismo envío: solo pasa con envíos de
                antes del 19/11/2026, cuando un aprobador de la cadena podía
                «aprobar con cambios». Sin esta lista, sus pines quedaban sin
                texto. */}
            {version.marcas.length > 0 && (
              <Seccion nivel={4} titulo={t('calendario.revisar.yaMarcado')}>
                <ListaDeControl className="-my-2.5">
                  {version.marcas.map(m => (
                    <RenglonDeControl key={m.id} antes={<NumeroDeMarca numero={m.numero} />} texto={m.texto} />
                  ))}
                </ListaDeControl>
              </Seccion>
            )}

            {/* Tus marcas: las que se ponen tocando la imagen o con «Marcar». */}
            <Seccion
              nivel={4}
              linea
              titulo={t('calendario.revisar.tusMarcas')}
              cuenta={nuevas.length > 0 ? nuevas.length : null}
              className={nuevas.length === 0 ? 'hidden lg:block' : ''}
            >
              {nuevas.length === 0 ? (
                <p className={`border-dashed px-3 py-4 text-center text-sm ${TEXTO_SUAVE} ${CAJA}`}>
                  Tus marcas van a aparecer acá, para escribir qué hay que cambiar.
                </p>
              ) : (
                <ol className="space-y-2" aria-label={t('calendario.revisar.tusMarcas')}>
                  {nuevas.map((n, i) => (
                    <li key={n.clave} className={`flex items-start gap-2 rounded border bg-white p-2 transition-colors dark:bg-slate-900 ${elegido === n.clave ? 'border-brand-600 ring-1 ring-brand-600 dark:border-brand-400 dark:ring-brand-400' : 'border-slate-300 dark:border-slate-700'}`}>
                      <button
                        type="button"
                        onClick={() => { setActiva(n.imagenId); setElegido(n.clave) }}
                        className="mt-1.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-red-600 text-xs font-semibold tabular-nums text-white"
                        // Una marca hecha con lo que vio la IA es tuya: a la agencia le
                        // llega como una marca más. Se dice al pasar el mouse.
                        aria-label={`Ver la marca ${numeroDe(i)} en la imagen${n.observacionIA ? ' (la armaste con lo que vio la IA)' : ''}`}
                        title={n.observacionIA ? 'La armaste con lo que vio la IA: es tu marca, corregila si hace falta' : undefined}
                      >
                        {numeroDe(i)}
                      </button>
                      <textarea
                        // Se enfoca sola la que se pone tocando la imagen (ver
                        // porEnfocar); la que viene de un renglón ya trae texto:
                        // sin abrir el teclado.
                        data-marca={n.clave}
                        value={n.texto}
                        onFocus={() => setElegido(n.clave)}
                        onChange={e => setNuevas(prev => prev.map(x => (x.clave === n.clave ? { ...x, texto: e.target.value } : x)))}
                        placeholder="Qué hay que cambiar acá"
                        aria-label={`Qué hay que cambiar en la marca ${numeroDe(i)}`}
                        rows={2}
                        maxLength={1000}
                        className={`${CAMPO} !h-auto min-h-[44px] flex-1 py-2`}
                      />
                      <button
                        type="button"
                        onClick={() => setNuevas(prev => prev.filter(x => x.clave !== n.clave))}
                        className="boton-icono mt-1 rounded"
                        aria-label={`Borrar la marca ${numeroDe(i)}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </li>
                  ))}
                </ol>
              )}
            </Seccion>

            {/* Un solo comentario para la agencia. */}
            <label className="block">
              <span className="etiqueta-campo">{porImagen ? 'Comentario para todo el envío (opcional)' : 'Comentario para la agencia (opcional)'}</span>
              <textarea
                ref={campoComentario}
                value={comentario}
                onChange={e => setComentario(e.target.value)}
                rows={2}
                maxLength={5000}
                placeholder="Algo general, que no va en un punto de la imagen"
                className={`${CAMPO} !h-auto py-2`}
              />
            </label>

            {/* La nota interna (como los comentarios internos de Basecamp),
                plegada: la ve el equipo en la historia de la tarjeta; a la
                agencia el servidor no se la manda nunca. */}
            <div>
              <button
                type="button"
                onClick={() => setConNota(v => (notaInterna.trim() ? true : !v))}
                aria-expanded={notaAbierta}
                aria-controls="nota-interna"
                className="-ml-2 flex min-h-[44px] items-center gap-1.5 rounded px-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                <ChevronDown className={`h-4 w-4 transition-transform ${notaAbierta ? 'rotate-180' : ''}`} aria-hidden />
                {t('calendario.revisar.notaInterna')}
              </button>
              {notaAbierta && (
                <textarea
                  id="nota-interna"
                  value={notaInterna}
                  onChange={e => setNotaInterna(e.target.value)}
                  rows={2}
                  maxLength={5000}
                  autoFocus={conNota && !notaInterna}
                  aria-label={t('calendario.revisar.notaInterna')}
                  placeholder="Solo la ve el equipo"
                  className={`${CAMPO} mt-1 !h-auto py-2`}
                />
              )}
            </div>
          </div>
        </section>
      </div>

      {/* La barra con las acciones, siempre a la vista, sobre la superficie de siempre. */}
      <div className="shrink-0 border-t border-slate-300 bg-white px-4 pb-[max(.75rem,env(safe-area-inset-bottom))] pt-2.5 dark:border-slate-700 dark:bg-slate-900 sm:px-6">
        {confirmandoSalir ? (
          <div className="flex flex-wrap items-center gap-2 py-1">
            <p className="flex-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              Tenés {hayMarcas ? (nuevas.length === 1 ? '1 marca' : `${nuevas.length} marcas`)
                : comentario.trim() || notaInterna.trim() ? 'un comentario' : 'lo que revisaste imagen por imagen'} sin mandar. ¿Salir igual?
            </p>
            {/* Sin rojo (26/11/2026): el rojo es de las marcas y de «Pedir cambios». */}
            <Boton onClick={() => setConfirmandoSalir(false)}>Seguir revisando</Boton>
            <Boton ref={salirSinMandar} autoFocus onClick={cancelar}>Salir sin mandar</Boton>
          </div>
        ) : sinAbrirPara ? (
          // H-135: la ronda es solo un link y no se abrió desde acá. El foco va a
          // abrirlo: un Enter de más no la aprueba a ciegas.
          <div className="flex flex-wrap items-center gap-2 py-1">
            <p id={idPreguntaLink} className="flex-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              {t('calendario.revisar.linkSinAbrir')}
            </p>
            <a
              href={version.link ?? undefined}
              target="_blank"
              rel="noopener noreferrer"
              autoFocus
              aria-describedby={idPreguntaLink}
              onClick={() => { setAbrioMateriales(true); setSinAbrirPara(null) }}
              className={claseDeBoton('primario')}
            >
              <ExternalLink className="h-4 w-4" aria-hidden /> {t('calendario.revisar.abrirMateriales')}
            </a>
            <Boton
              aria-describedby={idPreguntaLink}
              // Como en la pregunta de las piezas: el segundo toque de un
              // doble clic no cuenta como respuesta.
              onMouseDown={e => { if (e.detail > 1) e.preventDefault() }}
              onClick={e => {
                if (e.detail > 1) return
                const decision = sinAbrirPara
                if (!decision) return
                setSinAbrirPara(null)
                elegir(decision, true)
              }}
            >
              {t(sinAbrirPara === 'avanzar' ? 'calendario.revisar.avanzarSinVer' : 'calendario.revisar.aprobarSinVer')}
            </Boton>
          </div>
        ) : preguntandoSinRevisar ? (
          // Imagen por imagen: quedaron algunas sin revisar. El foco va a
          // «Seguir revisando»: un Enter de más no aprueba nada.
          <div className="flex flex-wrap items-center gap-2 py-1">
            <p id={idPreguntaSinRevisar} className="flex-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              {cuenta.sinRevisar === 1 ? 'Queda 1 imagen sin revisar.' : `Quedan ${cuenta.sinRevisar} imágenes sin revisar.`}
              {' '}¿Las aprobás y mandás todo?
            </p>
            <Boton autoFocus aria-describedby={idPreguntaSinRevisar} onClick={() => setPreguntandoSinRevisar(null)}>
              {t('calendario.revisar.seguirRevisando')}
            </Boton>
            <Boton
              variante="primario"
              aria-describedby={idPreguntaSinRevisar}
              onMouseDown={e => { if (e.detail > 1) e.preventDefault() }}
              onClick={e => {
                if (e.detail > 1) return
                const decision = preguntandoSinRevisar
                setPreguntandoSinRevisar(null)
                aprobarSinRevisar()
                mandar(decision, true)
              }}
            >
              {cuenta.sinRevisar === 1 ? 'Aprobarla y mandar' : 'Aprobarlas y mandar'}
            </Boton>
          </div>
        ) : confirmandoAprobar && faltanSiAprueba && !hayMarcas ? (
          // Faltan piezas del pedido: antes de aprobar, se pregunta (H-023).
          // El foco va a «Seguir revisando»: un Enter de más no aprueba.
          <div className="flex flex-wrap items-center gap-2 py-1">
            <p id={idPregunta} className="flex-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              {t(faltanSiAprueba.otras > 0 ? 'calendario.revisar.faltanAlAprobarYOtras' : 'calendario.revisar.faltanAlAprobar',
                faltanSiAprueba)}
            </p>
            <Boton autoFocus aria-describedby={idPregunta} onClick={() => setConfirmandoAprobar(false)}>
              {t('calendario.revisar.seguirRevisando')}
            </Boton>
            <Boton
              variante="primario"
              aria-describedby={idPregunta}
              // Ese segundo toque tampoco se lleva el foco: si no, quedaba en
              // «Aprobar igual» y un Enter después aprobaba sin haber elegido.
              onMouseDown={e => { if (e.detail > 1) e.preventDefault() }}
              onClick={e => {
                // El segundo toque de un doble clic en «Aprobar y terminar»
                // cae acá, donde estaba ese botón: no cuenta como respuesta.
                if (e.detail > 1) return
                setConfirmandoAprobar(false)
                void decidir('aprobada')
              }}
            >
              {t('calendario.revisar.aprobarIgual')}
            </Boton>
          </div>
        ) : porImagen ? (
          // Imagen por imagen (31/12/2026): un solo botón manda todo junto.
          // Con alguna con cambios, «Avanzar» (la pieza vuelve a la agencia
          // con lo aprobado y lo que no); sin cambios, «Aprobar y terminar» si
          // ya vino todo y «Avanzar» si falta algo, con la otra salida chica.
          <>
            <div className="mb-2 flex items-start gap-2">
              <p className="flex-1 text-xs text-slate-600 dark:text-slate-400" aria-live="polite">
                <span className="font-semibold text-slate-800 dark:text-slate-100">{textoDeLaCuenta(cuenta)}.</span>{' '}
                {cuenta.cambios > 0
                  ? '«Avanzar» le manda a la agencia lo aprobado y lo que tiene que cambiar.'
                  : decisionPrincipal === 'aprobada'
                    ? 'Ya están todas las piezas del pedido. ¿Algo para cambiar? Pedí cambios en esa imagen.'
                    : '«Avanzar»: lo aprobado queda y la agencia sigue con lo que falta.'}
              </p>
              <Boton variante="sutil" onClick={cancelar} disabled={!!enviando} className="-my-2 shrink-0 sm:hidden">
                Cancelar
              </Boton>
            </div>
            <div className="flex items-start gap-2">
              <Boton onClick={cancelar} disabled={!!enviando} className="hidden sm:inline-flex">
                Cancelar
              </Boton>
              <div className="flex flex-1 flex-col gap-1 sm:ml-auto sm:flex-none">
                <Boton
                  variante="primario"
                  onClick={() => mandar(decisionPrincipal)}
                  cargando={enviando === decisionPrincipal}
                  disabled={!!enviando}
                  className="text-center"
                >
                  {decisionPrincipal === 'aprobada' ? textoAprobar : 'Avanzar'}
                </Boton>
                {cuenta.cambios === 0 && (
                  <Boton
                    variante="link"
                    onClick={() => mandar(decisionPrincipal === 'aprobada' ? 'avanzar' : 'aprobada')}
                    disabled={!!enviando}
                    cargando={!!enviando && enviando !== decisionPrincipal}
                    className="gap-1 self-end font-normal"
                  >
                    <span className="text-slate-600 dark:text-slate-400">{decisionPrincipal === 'aprobada' ? '¿Falta algo?' : '¿Ya está todo?'}</span>
                    <span className="font-semibold underline">{decisionPrincipal === 'aprobada' ? 'Avanzar' : textoAprobar}</span>
                  </Boton>
                )}
              </div>
            </div>
          </>
        ) : (
          <>
            <div className="mb-2 flex items-start gap-2">
              <p className="flex-1 text-xs text-slate-600 dark:text-slate-400">
                {hayMarcas
                  ? 'Con marcas, la pieza vuelve a la agencia: «Pedir cambios».'
                  : grande === 'avanzar'
                    ? `«Avanzar»: va bien y sigue con lo que falta. ¿Algo para cambiar? ${sinImagenes ? 'Escribilo en el comentario.' : 'Tocá la imagen.'}`
                    : `Ya están todas las piezas del pedido. ¿Algo para cambiar? ${sinImagenes ? 'Escribilo en el comentario.' : 'Tocá la imagen.'}`}
              </p>
              <Boton variante="sutil" onClick={cancelar} disabled={!!enviando} className="-my-2 shrink-0 sm:hidden">
                Cancelar
              </Boton>
            </div>
            {/* Arriba: «Cancelar» con borde queda del alto de los otros
                botones (estirado a toda la barra era una caja enorme). */}
            <div className="flex items-start gap-2">
              <Boton onClick={cancelar} disabled={!!enviando} className="hidden sm:inline-flex">
                Cancelar
              </Boton>
              <div className="flex flex-1 flex-col gap-1 sm:ml-auto sm:flex-none">
                {/* «Pedir cambios» es el único botón rojo: pone las marcas, que
                    son rojas. Avanzar y aprobar, en el azul de lo que sigue
                    (eran verdes: con el rojo al lado, un semáforo). */}
                <div className="grid grid-cols-2 gap-2 sm:flex">
                  <Boton
                    variante="peligro"
                    onClick={() => elegir('cambios')}
                    cargando={enviando === 'cambios'}
                    disabled={!!enviando || !hayParaQuienEntrega}
                    title={!hayParaQuienEntrega ? 'Primero marcá en la imagen o escribí en el comentario qué cambiar' : undefined}
                    className="text-center"
                  >
                    Pedir cambios
                  </Boton>
                  {grande === 'avanzar' ? (
                    <Boton
                      variante="primario"
                      onClick={() => elegir('avanzar')}
                      cargando={enviando === 'avanzar'}
                      disabled={!!enviando || hayMarcas}
                      title={hayMarcas ? 'Con marcas, la pieza vuelve a la agencia: «Pedir cambios»' : 'Va bien: la agencia sigue con lo que falta'}
                      className="text-center"
                    >
                      Avanzar
                    </Boton>
                  ) : (
                    <Boton
                      variante="primario"
                      onClick={() => elegir('aprobada')}
                      cargando={enviando === 'aprobada'}
                      disabled={!!enviando || hayMarcas}
                      title={hayMarcas ? 'Con marcas, la pieza vuelve a la agencia: «Pedir cambios»' : undefined}
                      className="text-center"
                    >
                      {textoAprobar}
                    </Boton>
                  )}
                </div>
                {/* La otra salida, chica (Ivan, 25/11/2026: «¿Ya está todo?
                    Aprobar y terminar»; si ya vino todo, al revés). */}
                <Boton
                  variante="link"
                  onClick={() => elegir(grande === 'avanzar' ? 'aprobada' : 'avanzar')}
                  disabled={!!enviando || hayMarcas}
                  cargando={!!enviando && enviando !== 'cambios' && enviando !== (grande === 'avanzar' ? 'avanzar' : 'aprobada')}
                  className="gap-1 self-end font-normal"
                >
                  <span className="text-slate-600 dark:text-slate-400">{grande === 'avanzar' ? '¿Ya está todo?' : '¿Falta algo?'}</span>
                  <span className="font-semibold underline">{grande === 'avanzar' ? textoAprobar : 'Avanzar'}</span>
                </Boton>
              </div>
            </div>
          </>
        )}
      </div>
      {historiaDe && <HistorialDePieza archivoId={historiaDe} onCerrar={() => setHistoriaDe(null)} />}
    </div>
  )
}
