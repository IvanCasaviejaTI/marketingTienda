'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ArrowRight, Ban, CheckCircle2, ChevronDown, ChevronUp, CircleDashed, ClipboardList, ExternalLink, FlaskConical, Hammer, Handshake, Inbox, Library, Loader2, Map as MapaIcono, Presentation, Rocket, ThumbsUp, Timer, UserCheck, Users, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type DecisionDeIvan, type EnLaPizarra, type EstadoEnLaPizarra, type LaPizarra } from '@/lib/api'
import { fechaCorta } from '@/lib/escuadron/archivo'
import {
  aQuienSeLoPidieron, avisoEnLaLectura, cajaDeDecision, decisionDemorada, enPartes, estaTerminada, hayDecisionPendiente, leTocaAQuienMira,
  pedidoParaMostrar, queSigue, seFueronALaBiblioteca, separarLoConstruye, separarLoPensaron, sinRenglonesEnBlanco, type ClaveDeQueSigue, type ComoTermino,
  type ParteDeLaPizarra, type QueSigue, type SeFue,
} from '@/lib/escuadron/pizarra'
import { extractErrorDetail } from '@/lib/errors'

const CHIP: Record<EstadoEnLaPizarra, string> = {
  en_curso: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  anotado: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  plan_listo: 'bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200',
  aprobado: 'bg-indigo-100 text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-200',
  para_ivan: 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200',
  hecho: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  descartado: 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
}

const ICONO: Record<EstadoEnLaPizarra, typeof Timer> = {
  en_curso: Hammer, anotado: CircleDashed, plan_listo: ClipboardList, aprobado: ThumbsUp, para_ivan: UserCheck,
  hecho: CheckCircle2, descartado: Ban,
}

/** «Qué sigue»: resaltado cuando le toca a quien mira (aprobar el plan o decidir), neutro si no. */
const SIGUE_TE_TOCA = 'bg-brand-50 text-brand-900 ring-brand-300 dark:bg-brand-950/60 dark:text-brand-100 dark:ring-brand-700'
const SIGUE = 'bg-slate-50 text-slate-700 ring-slate-200 dark:bg-slate-800/60 dark:text-slate-200 dark:ring-slate-700'

/** El ícono de cada parte de la columna (los mismos que el estado de cada tarjeta). */
const ICONO_DE_PARTE: Record<ParteDeLaPizarra, typeof Timer> = { teToca: UserCheck, enCurso: Hammer, aDesarrollar: CircleDashed }

/** La línea de lo que pasó a la biblioteca: verde si se publicó o se hizo, gris si se descartó. */
const PASO: Record<ComoTermino, string> = {
  publicado: 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200',
  hecho: 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200',
  descartado: 'bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200',
}

/**
 * La pizarra de la oficina (Ivan, 15/12/2026: «La pizarra es un pizarrón que
 * yo te pido que armes dentro de la oficina del escuadrón lechuza»): se abre
 * al tocar el pizarrón (o con el botón «La pizarra»). Dos columnas: lo que nos
 * pidieron y el plan grande, cada cosa con cómo va. La escriben los agentes
 * (Valentina anota lo que le piden por mail); acá se lee.
 *
 * Solo lo abierto (Ivan, 21/12/2026: «deberían de estar como a futuro o a
 * desarrollar… todas las tareas completadas deberían estar archivadas en la
 * biblioteca»): cada columna en tres partes (Te toca a vos, En curso, A
 * desarrollar) y, al pie, cuántas terminadas hay en la biblioteca. Lo que Ivan
 * decidió sigue a la vista hasta que el publicador lo hace; ahí se va, con una
 * línea que lo dice.
 *
 * Es un diálogo: se cierra con la X, con Escape o tocando afuera, y el foco
 * vuelve a donde estaba (lo resuelve la página).
 *
 * «Tus pedidos» (`soloTuyos`, 21/12/2026): quien puede pedirle cambios al
 * Escuadrón y no entra a la oficina ve, en la página, solo lo que pidió, con
 * el plan, cómo va y «Me parece bien» / «Quiero cambiar algo» (el servidor le
 * trae solo los suyos: GET /escuadron/pizarra?mios=true). Lo abierto va en las
 * mismas tres partes; lo terminado, abajo, en «Pedidos terminados»: sin la
 * oficina no tiene la biblioteca.
 */
export default function PizarraDelEscuadron({ onCerrar, pedido, onAbrirTerminados, soloTuyos = false, recargar = 0 }: {
  /** Cierra el diálogo (en «Tus pedidos» no hay diálogo). */
  onCerrar?: () => void
  /** El pedido que se abre resaltado (el aviso de la campanita lleva a /escuadron?pedido=N). */
  pedido?: number | null
  /** Abre la biblioteca en «Pedidos terminados» (resaltando uno, si se dice cuál): la pizarra se cierra. */
  onAbrirTerminados?: (resaltar?: number) => void
  /** Solo los pedidos de quien mira, en la página y sin el plan grande. */
  soloTuyos?: boolean
  /** Cuando cambia, se vuelve a leer (en «Tus pedidos», después de que Clara contesta: puede haber anotado uno). */
  recargar?: number
}) {
  const { t } = useTranslation()
  const [pizarra, setPizarra] = useState<LaPizarra | null>(null)
  const [error, setError] = useState<string | null>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  // Responder un plan: «Me parece bien» o «Quiero cambiar algo» (con qué).
  const [cambiando, setCambiando] = useState<number | null>(null)
  const [comentario, setComentario] = useState('')
  const [respondiendo, setRespondiendo] = useState<number | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  // La decisión de Ivan (0117): primero elige y después confirma, ahí mismo (sin ventanitas del navegador).
  const [eligiendo, setEligiendo] = useState<{ id: number; decision: DecisionDeIvan } | null>(null)
  const [decidiendo, setDecidiendo] = useState<number | null>(null)
  // «Cambiar mi decisión»: la tarjeta en la que Ivan quiere volver a ver los tres botones (21/12/2026).
  const [cambiandoDecision, setCambiandoDecision] = useState<number | null>(null)
  // Las tarjetas que estaban «Publicando…» y el publicador ya marcó: pasaron a la biblioteca (21/12/2026).
  const [seFueron, setSeFueron] = useState<SeFue[]>([])
  // Lo último que se ve (con lo que cambió en la pantalla, como una decisión recién tomada): con eso se compara cada
  // lectura nueva para saber qué se fue.
  const vista = useRef<LaPizarra | null>(null)
  useEffect(() => { vista.current = pizarra }, [pizarra])

  const recibir = useCallback((data: LaPizarra) => {
    const antes = vista.current
    setPizarra(data)
    if (!antes) return
    const se = seFueronALaBiblioteca([...antes.pedido, ...antes.plan], [...data.pedido, ...data.plan], data.recien_terminados)
    if (se.length) {
      setSeFueron(se)
      // «Listo: se hace solo en unos 5 minutos…» ya pasó.
      setAviso(null)
    }
  }, [])

  const decisionDicha = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebas', 'A pruebas'),
    a_produccion: t('escuadron.aProduccion', 'A producción'),
    no: t('escuadron.no', 'No'),
  }[d])

  // Lo que se está haciendo con la decisión de Ivan: lo hace solo el publicador, cada 5 minutos (Ivan, 21/12/2026:
  // «doy OK a producción, confirmo y no se hace nada»). Si tarda más de lo normal, se dice (decisionDemorada).
  const enCamino = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.enCaminoPruebas', 'Subiendo a pruebas… se sube solo en unos 5 minutos.'),
    a_produccion: t('escuadron.enCaminoProduccion', 'Publicando… se publica solo en unos 5 minutos, si las pruebas están en verde.'),
    no: t('escuadron.enCaminoNo', 'Descartando… se cierra solo en unos 5 minutos.'),
  }[d])
  const demorada = () => t('escuadron.decisionDemorada', 'Está tardando más de lo normal (por ejemplo, las pruebas del cambio siguen corriendo). Si no se puede, acá se cuenta por qué.')

  const queHace = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebasQueHace', 'Lo suben al entorno de pruebas para que lo mires antes. Después decidís A producción o No.'),
    a_produccion: t('escuadron.aProduccionQueHace', 'Se publica en la plataforma para todos, si las pruebas están en verde.'),
    no: t('escuadron.noQueHace', 'Se descarta: el cambio no se publica.'),
  }[d])

  // Qué sigue con cada cosa y a quién le toca (Ivan, 20/12/2026: «la pizarra literal no se entiende»). Cuál frase va
  // lo decide lib/escuadron/pizarra.ts.
  const queSigueDicho = (q: QueSigue) => {
    const frases: Record<ClaveDeQueSigue, () => string> = {
      armaElPlan: () => t('escuadron.sigueArmaElPlan', 'El Escuadrón arma el plan (de lunes a viernes, en la próxima hora hábil).'),
      rehaceElPlan: () => t('escuadron.sigueRehaceElPlan', 'El Escuadrón rehace el plan con lo que se pidió cambiar (de lunes a viernes, en la próxima hora hábil).'),
      apruebaVos: () => t('escuadron.sigueApruebaVos', 'Te toca a vos: leé el plan y tocá «Me parece bien» o «Quiero cambiar algo», acá abajo.'),
      apruebaVosOMail: () => t('escuadron.sigueApruebaVosOMail', 'Te toca a vos: leé el plan y tocá «Me parece bien» o «Quiero cambiar algo», acá abajo, o respondé el mail del plan.'),
      apruebaQuienPidio: () => t('escuadron.sigueApruebaQuienPidio', 'Espera que lo apruebe quien lo pidió, acá en la pizarra.'),
      apruebaQuienPidioOMail: () => t('escuadron.sigueApruebaQuienPidioOMail', 'Espera que lo apruebe quien lo pidió, acá en la pizarra o respondiendo el mail del plan.'),
      loConstruyeElEscuadron: () => t('escuadron.sigueLoConstruyeElEscuadron', 'El Escuadrón lo construye (de día o a la noche) y después le llega a Ivan para que decida si se publica.'),
      loEstaConstruyendo: () => t('escuadron.sigueLoEstaConstruyendo', 'El Escuadrón lo está construyendo. Cuando esté listo, acá aparecen los botones para que Ivan decida si va a pruebas, a producción o no.'),
      loConstruyeAparte: () => t('escuadron.sigueLoConstruyeAparte', 'Lo construye {{quien}}, por etapas. Cuando esté listo, acá aparecen los botones para que Ivan decida si va a pruebas, a producción o no.', { quien: q.quien }),
      decidiVos: () => t('escuadron.sigueDecidiVos', 'Está listo y espera tu decisión. Decidí acá abajo si va a pruebas, a producción o no.'),
      decideIvan: () => t('escuadron.sigueDecideIvan', 'Está listo. Ivan decide si se publica.'),
      decisionPendiente: () => `${t('escuadron.ivanDecidio', 'Ivan decidió «{{decision}}».', { decision: q.decision ? decisionDicha(q.decision) : '' })} ${
        q.demorada || !q.decision ? demorada() : enCamino(q.decision)}`,
      publicado: () => t('escuadron.siguePublicado', 'Ya está publicado en la plataforma.'),
      descartado: () => t('escuadron.sigueDescartado', 'Quedó descartado: no se publica.'),
      simpleAnotado: () => t('escuadron.sigueSimpleAnotado', 'Está anotado para más adelante.'),
      simpleEnCurso: () => t('escuadron.sigueSimpleEnCurso', 'Se está haciendo ahora.'),
      simpleHecho: () => t('escuadron.sigueSimpleHecho', 'Ya está hecho.'),
      simpleDescartado: () => t('escuadron.sigueSimpleDescartado', 'Quedó descartado.'),
      sinNovedades: () => t('escuadron.sigueSinNovedades', 'Sin novedades desde el {{fecha}}.', { fecha: q.desde ?? '' }),
    }
    return frases[q.clave]()
  }

  const decidir = (c: EnLaPizarra, decision: DecisionDeIvan) => {
    setDecidiendo(c.id)
    setAviso(null)
    escuadronApi.decidir(c.id, decision)
      .then(({ data }) => {
        setPizarra(p => p && { ...p, pedido: p.pedido.map(x => (x.id === data.id ? data : x)) })
        setEligiendo(null)
        // La confirmación queda en la tarjeta («Decidiste…», cajaDeDecision); el aviso de arriba, por si no se ve.
        setCambiandoDecision(null)
        setAviso(t('escuadron.decisionAnotada', 'Listo: se hace solo en unos 5 minutos y te avisa en la campanita. La pizarra se actualiza sola.'))
      })
      .catch(e => setAviso(extractErrorDetail(e, t('escuadron.decisionNoSePudo', 'No pude guardar tu decisión. Probá de nuevo.'))))
      .finally(() => setDecidiendo(null))
  }

  const responder = (c: EnLaPizarra, ok: boolean) => {
    setRespondiendo(c.id)
    setAviso(null)
    escuadronApi.responderPlan(c.id, ok, ok ? '' : comentario.trim())
      .then(({ data }) => {
        setPizarra(p => p && { ...p, pedido: p.pedido.map(x => (x.id === data.id ? data : x)) })
        setCambiando(null)
        setComentario('')
        setAviso(ok
          ? t('escuadron.planAprobado', 'Listo: el Escuadrón lo construye y después Ivan decide si se publica.')
          : t('escuadron.planACambiar', 'Listo: el Escuadrón rehace el plan con lo que dijiste.'))
      })
      .catch(e => setAviso(extractErrorDetail(e, t('escuadron.planNoSePudo', 'No pude guardar tu respuesta. Probá de nuevo.'))))
      .finally(() => setRespondiendo(null))
  }

  // El pedido del aviso, a la vista desde arriba: se abre entero y puede ser más alto que la pantalla. Una sola vez:
  // la pizarra se vuelve a leer cada 30 segundos mientras hay una decisión sin hacer, y no tiene que mover la pantalla.
  const pedidoMostrado = useRef<number | null>(null)
  const cargada = pizarra !== null
  useEffect(() => {
    const mostrar = pedidoParaMostrar(pedido, cargada, pedidoMostrado.current)
    if (mostrar === null) return
    pedidoMostrado.current = mostrar
    document.getElementById(`pedido-${mostrar}`)?.scrollIntoView({ block: 'start' })
  }, [pedido, cargada])

  // El aviso de un pedido que ya terminó: no está en la pizarra, así que se abre la biblioteca resaltándolo. Se mira
  // solo con la primera lectura: si el pedido estaba y termina con la pizarra abierta, se queda la pizarra, con la
  // línea «Publicado: pasó a la biblioteca» (avisoEnLaLectura).
  const avisoAtendido = useRef(false)
  useEffect(() => {
    const lectura = pizarra ? [...pizarra.pedido, ...pizarra.plan] : null
    const { atendido, aLaBiblioteca } = avisoEnLaLectura(pedido, avisoAtendido.current, lectura)
    avisoAtendido.current = atendido
    if (aLaBiblioteca && pedido && onAbrirTerminados) onAbrirTerminados(pedido)
  }, [pedido, pizarra, onAbrirTerminados])

  useEffect(() => { if (!soloTuyos) cerrarRef.current?.focus() }, [soloTuyos])

  useEffect(() => {
    let vale = true
    escuadronApi.pizarra(soloTuyos)
      .then(({ data }) => { if (vale) { recibir(data); setError(null) } })
      .catch(e => {
        if (vale) setError(extractErrorDetail(e, soloTuyos
          ? t('escuadron.tusPedidosNoSePudo', 'No pude traer tus pedidos. Probá de nuevo en un rato.')
          : t('escuadron.pizarraNoSePudo', 'No pude leer la pizarra. Probá de nuevo en un rato.')))
      })
    return () => { vale = false }
  }, [t, recibir, soloTuyos, recargar])

  // Mientras una decisión de Ivan está sin hacer, la pizarra se vuelve a leer cada 30 segundos: así la tarjeta pasa sola
  // a la biblioteca (o vuelven los botones, con el porqué) apenas el publicador la marca, sin recargar la página.
  const esperandoAlPublicador = hayDecisionPendiente(pizarra?.pedido)
  useEffect(() => {
    if (!esperandoAlPublicador) return
    let vale = true
    const cada = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return
      escuadronApi.pizarra(soloTuyos).then(({ data }) => { if (vale) recibir(data) }).catch(() => { /* la próxima vez */ })
    }, 30_000)
    return () => { vale = false; window.clearInterval(cada) }
  }, [esperandoAlPublicador, recibir, soloTuyos])

  useEffect(() => {
    if (soloTuyos || !onCerrar) return
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar, soloTuyos])

  const estadoDicho = (estado: EstadoEnLaPizarra) => ({
    en_curso: t('escuadron.pizarraEnCurso', 'En curso'),
    anotado: t('escuadron.pizarraAnotado', 'Anotado'),
    plan_listo: t('escuadron.pizarraPlanListo', 'Plan listo'),
    aprobado: t('escuadron.pizarraAprobado', 'Aprobado'),
    para_ivan: t('escuadron.pizarraParaIvan', 'Para Ivan'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
    descartado: t('escuadron.pizarraDescartado', 'Descartado'),
  }[estado] ?? estado)

  // Una tarjeta (una función, no un componente adentro de otro: así no se vuelve a armar entera en cada cambio).
  const tarjeta = (c: EnLaPizarra) => {
    const IconoEstado = ICONO[c.estado] ?? CircleDashed
    // Qué sigue, con lo que pasó con la decisión de Ivan (cuando ya se hizo).
    const sigue = queSigue(c)
    const caja = cajaDeDecision(c, eligiendo?.id === c.id, cambiandoDecision === c.id)
    // Si la caja «Tu decisión» ya dice qué se está haciendo, «Qué sigue» no lo repite.
    const sigueRepite = c.puede_decidir && caja === 'decidida' && sigue?.clave === 'decisionPendiente'
    // El renglón técnico `lo_construye: Claude con Ivan` no se lee como texto: va como etiqueta y el plan, sin él.
    const sinLoConstruye = separarLoConstruye(c.plan)
    const loConstruye = sinLoConstruye.loConstruye
    // Y el renglón final «Lo pensaron: Sofía (…), Tomás (…)» va arriba del plan (21/12/2026).
    const { plan, loPensaron } = separarLoPensaron(sinLoConstruye.plan)
    // Con su nombre de verdad («Tomás», no «Tomas»): el que manda el servidor (agente_nombre).
    const seLoPidieronA = c.es_pedido_de_cambio ? aQuienSeLoPidieron(c) : null
    // Si no se sabe qué sigue (un estado nuevo), la nota igual se ve, como antes.
    const notaSuelta = !sigue && c.decision_nota && !c.decision_pendiente ? c.decision_nota : ''
    // El pedido del aviso se abre entero.
    const resaltado = c.lado === 'pedido' && c.id === pedido
    return (
      <li key={c.id} id={`${c.lado}-${c.id}`} className={`scroll-mt-3 rounded-xl border bg-white px-3 py-2.5 shadow-sm dark:bg-slate-900 ${
        resaltado ? 'border-brand-500 ring-2 ring-brand-500/30' : 'border-slate-200 dark:border-slate-700'
      }`}>
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm font-medium text-slate-900 dark:text-slate-100">{c.titulo}</p>
          <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${CHIP[c.estado] ?? CHIP.anotado}`}>
            <IconoEstado size={12} aria-hidden /> {estadoDicho(c.estado)}
          </span>
        </div>
        {loConstruye && (
          <p className="mt-1.5 inline-flex max-w-full items-center gap-1 rounded-full border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200">
            <Handshake size={12} className="shrink-0" aria-hidden />
            <span className="min-w-0 truncate">{t('escuadron.loConstruye', 'Lo construye {{quien}}', { quien: loConstruye })}</span>
          </p>
        )}
        {sigue && !sigueRepite ? (
          <div className={`mt-2 rounded-lg px-2.5 py-2 ring-1 ring-inset ${sigue.teToca ? SIGUE_TE_TOCA : SIGUE}`}>
            <p className="text-[11px] font-semibold">{sigue.termino ? t('escuadron.quePaso', 'Qué pasó') : t('escuadron.queSigue', 'Qué sigue')}</p>
            <p className={`mt-0.5 break-words text-xs leading-relaxed ${sigue.teToca ? 'font-semibold' : ''}`}>
              {sigue.soloLaNota ? sigue.nota : queSigueDicho(sigue)}
            </p>
            {sigue.nota && !sigue.soloLaNota && <p className="mt-1 break-words text-[11px] leading-relaxed">{sigue.nota}</p>}
          </div>
        ) : notaSuelta ? (
          <p className="mt-1.5 break-words text-[11px] text-slate-700 dark:text-slate-300">{notaSuelta}</p>
        ) : null}
        {c.detalle && (
          <TextoQueSeAbre id={`detalle-${c.lado}-${c.id}`} texto={c.detalle} renglones={3} abierto={resaltado}
            nombres={{ abrir: t('escuadron.verTodoElDetalle', 'Ver todo el detalle'), cerrar: t('escuadron.verMenosDelDetalle', 'Ver menos del detalle') }}
            className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-400" />
        )}
        {seLoPidieronA && (
          <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
            {t('escuadron.pedidoA', 'Se lo pidieron a {{agente}}', { agente: seLoPidieronA })}
            {c.pantalla ? ` · ${c.pantalla}` : ''}
          </p>
        )}
        {loPensaron && (
          <p className="mt-2 flex items-start gap-1.5 text-[11px] font-medium text-slate-700 dark:text-slate-300">
            <Users size={13} className="mt-px shrink-0 text-sky-700 dark:text-sky-300" aria-hidden />
            <span className="min-w-0 break-words">{t('escuadron.loPensaron', 'Lo pensaron: {{quienes}}', { quienes: loPensaron })}</span>
          </p>
        )}
        {plan && (
          <div className="mt-2 rounded-lg bg-sky-50 px-2.5 py-2 dark:bg-sky-950/30">
            <p className="text-[11px] font-semibold text-sky-900 dark:text-sky-200">{t('escuadron.elPlan', 'El plan del Escuadrón')}</p>
            <TextoQueSeAbre id={`plan-${c.lado}-${c.id}`} texto={plan} renglones={4} abierto={resaltado}
              nombres={{ abrir: t('escuadron.verTodoElPlan', 'Ver todo el plan'), cerrar: t('escuadron.verMenosDelPlan', 'Ver menos del plan') }}
              className="mt-0.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300" />
          </div>
        )}
        {c.respuesta && c.estado === 'anotado' && (
          <p className="mt-1.5 text-[11px] text-slate-600 dark:text-slate-400">
            {t('escuadron.pidioCambiar', 'Pidió cambiar: {{que}}', { que: c.respuesta })}
          </p>
        )}
        {c.pr && (
          <a href={c.pr} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
            {t('escuadron.verElCambio', 'Ver el cambio')} <ExternalLink size={12} aria-hidden />
          </a>
        )}
        {c.puede_decidir && (
          <div className="mt-2 rounded-lg border border-violet-200 bg-violet-50/70 px-2.5 py-2 dark:border-violet-900 dark:bg-violet-950/30">
            <p className="text-[11px] font-semibold text-violet-900 dark:text-violet-200">{t('escuadron.tuDecision', 'Tu decisión')}</p>
            {caja === 'decidida' && c.decision ? (
              <div className="mt-1.5 space-y-1.5" role="status">
                <p className="flex items-start gap-1.5 text-xs text-slate-800 dark:text-slate-100">
                  {decisionDemorada(c, new Date())
                    ? <Timer size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
                    : <Loader2 size={14} className="mt-0.5 shrink-0 animate-spin text-violet-700 motion-reduce:animate-none dark:text-violet-300" aria-hidden />}
                  <span>
                    <strong>{t('escuadron.decidiste', 'Decidiste «{{decision}}».', { decision: decisionDicha(c.decision) })}</strong>{' '}
                    {decisionDemorada(c, new Date()) ? demorada() : enCamino(c.decision)}{' '}
                    {t('escuadron.teAvisa', 'Te avisa en la campanita.')}
                  </span>
                </p>
                <button type="button" onClick={() => setCambiandoDecision(c.id)}
                  className="inline-flex min-h-[28px] items-center rounded-md px-1.5 text-[11px] font-medium text-violet-800 underline-offset-2 hover:underline dark:text-violet-300">
                  {t('escuadron.cambiarDecision', 'Cambiar mi decisión')}
                </button>
              </div>
            ) : eligiendo?.id === c.id ? (
              <div className="mt-1.5 space-y-2">
                <p className="text-xs text-slate-700 dark:text-slate-300">
                  <strong>{decisionDicha(eligiendo.decision)}</strong>: {queHace(eligiendo.decision)}
                </p>
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={decidiendo === c.id} onClick={() => decidir(c, eligiendo.decision)}
                    className="inline-flex min-h-[32px] items-center rounded-lg bg-violet-700 px-3 text-xs font-semibold text-white transition hover:bg-violet-800 disabled:opacity-50">
                    {t('escuadron.confirmarDecision', 'Confirmar «{{decision}}»', { decision: decisionDicha(eligiendo.decision) })}
                  </button>
                  <button type="button" onClick={() => setEligiendo(null)}
                    className="inline-flex min-h-[32px] items-center rounded-lg px-3 text-xs font-medium text-slate-700 hover:bg-white dark:text-slate-300 dark:hover:bg-slate-800">
                    {t('common.cancel', 'Cancelar')}
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-1.5 flex flex-wrap gap-2">
                {(['a_pruebas', 'a_produccion', 'no'] as const).map(d => {
                  const IconoDecision = d === 'a_pruebas' ? FlaskConical : d === 'a_produccion' ? Rocket : Ban
                  const elegida = c.decision === d && c.decision_pendiente
                  return (
                    <button key={d} type="button" aria-pressed={elegida} disabled={decidiendo === c.id} onClick={() => setEligiendo({ id: c.id, decision: d })}
                      className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition disabled:opacity-50 ${
                        d === 'a_produccion'
                          ? 'bg-violet-700 text-white hover:bg-violet-800'
                          : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800'
                      } ${elegida ? 'ring-2 ring-violet-500 ring-offset-1 dark:ring-offset-slate-900' : ''}`}>
                      <IconoDecision size={13} aria-hidden /> {decisionDicha(d)}
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        )}
        {c.puede_responder && (
          <div className="mt-2 space-y-2">
            {cambiando === c.id ? (
              <>
                <label className="sr-only" htmlFor={`cambiar-${c.id}`}>{t('escuadron.queCambiar', '¿Qué le cambiarías?')}</label>
                <textarea id={`cambiar-${c.id}`} value={comentario} onChange={e => setComentario(e.target.value)} rows={3} maxLength={1000}
                  placeholder={t('escuadron.queCambiar', '¿Qué le cambiarías?')}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100" />
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={respondiendo === c.id || comentario.trim().length < 3} onClick={() => responder(c, false)}
                    className="inline-flex min-h-[32px] items-center rounded-lg bg-slate-900 px-3 text-xs font-medium text-white transition hover:bg-slate-700 disabled:opacity-50 dark:bg-white dark:text-slate-900">
                    {t('escuadron.mandarCambio', 'Mandar al Escuadrón')}
                  </button>
                  <button type="button" onClick={() => { setCambiando(null); setComentario('') }}
                    className="inline-flex min-h-[32px] items-center rounded-lg px-3 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
                    {t('common.cancel', 'Cancelar')}
                  </button>
                </div>
              </>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={respondiendo === c.id} onClick={() => responder(c, true)}
                  className="inline-flex min-h-[32px] items-center gap-1.5 rounded-lg bg-brand-600 px-3 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50">
                  <ThumbsUp size={13} aria-hidden /> {t('escuadron.meParecebien', 'Me parece bien')}
                </button>
                <button type="button" disabled={respondiendo === c.id} onClick={() => setCambiando(c.id)}
                  className="inline-flex min-h-[32px] items-center rounded-lg border border-slate-300 px-3 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
                  {t('escuadron.quieroCambiar', 'Quiero cambiar algo')}
                </button>
              </div>
            )}
          </div>
        )}
        {/* En «Tus pedidos» los pidió quien mira: no se dice quién. */}
        {((c.quien && !soloTuyos) || c.actualizado) && (
          <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
            {c.quien && !soloTuyos ? t('escuadron.pizarraLoPidio', 'Lo pidió {{quien}}', { quien: c.quien }) : null}
            {c.quien && !soloTuyos && c.actualizado ? ' · ' : null}
            {c.actualizado ? fechaCorta(c.actualizado) : null}
          </p>
        )}
      </li>
    )
  }

  // «Te toca a vos» es de quien decide (Ivan) o aprueba un plan (quien lo pidió): los demás ven que espera a Ivan.
  const tituloDeParte = (parte: ParteDeLaPizarra, cosas: EnLaPizarra[]) => ({
    teToca: () => (cosas.some(leTocaAQuienMira)
      ? t('escuadron.parteTeToca', 'Te toca a vos')
      : t('escuadron.parteEsperaAIvan', 'Espera la decisión de Ivan')),
    enCurso: () => t('escuadron.parteEnCurso', 'En curso'),
    aDesarrollar: () => t('escuadron.parteADesarrollar', 'A desarrollar'),
  }[parte]())

  const pasoDicho = (como: ComoTermino) => ({
    publicado: t('escuadron.pasoPublicado', 'Publicado: pasó a la biblioteca.'),
    hecho: t('escuadron.pasoHecho', 'Hecho: pasó a la biblioteca.'),
    descartado: t('escuadron.pasoDescartado', 'Descartado: pasó a la biblioteca.'),
  }[como])

  // Cada columna, en tres partes (Te toca a vos, En curso, A desarrollar); la que no tiene nada no se muestra.
  const columna = (id: string, titulo: string, bajada: string, Icono: typeof Inbox, cosas: EnLaPizarra[] | undefined, vacio: string) => {
    const partes = enPartes(cosas)
    return (
      <section aria-labelledby={id} className="flex min-h-0 flex-col rounded-2xl border border-slate-200 bg-slate-50/60 dark:border-slate-700 dark:bg-slate-800/40">
        <header className="flex items-start gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <Icono size={18} className="mt-0.5 shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
          <div className="min-w-0">
            <h3 id={id} className="text-sm font-semibold text-slate-900 dark:text-slate-100">{titulo}</h3>
            <p className="text-xs text-slate-600 dark:text-slate-400">{bajada}</p>
          </div>
        </header>
        {!cosas ? (
          <div aria-hidden className="m-4 h-24 animate-pulse rounded-xl bg-slate-200/70 motion-reduce:animate-none dark:bg-slate-700/60" />
        ) : partes.length === 0 ? (
          <p className="px-4 py-6 text-center text-sm text-slate-600 dark:text-slate-400">{vacio}</p>
        ) : (
          <div className="space-y-4 overflow-y-auto p-3">
            {partes.map(({ parte, cosas: deLaParte }) => {
              const IconoDeParte = ICONO_DE_PARTE[parte]
              const teToca = parte === 'teToca' && deLaParte.some(leTocaAQuienMira)
              return (
                <section key={parte} aria-labelledby={`${id}-${parte}`}>
                  <h4 id={`${id}-${parte}`} className={`flex items-center gap-1.5 px-1 text-xs font-semibold ${
                    teToca ? 'text-brand-800 dark:text-brand-200' : 'text-slate-700 dark:text-slate-300'}`}>
                    <IconoDeParte size={14} className="shrink-0" aria-hidden />
                    {tituloDeParte(parte, deLaParte)}
                    <span className="rounded-full bg-slate-200/80 px-1.5 text-[11px] tabular-nums text-slate-700 dark:bg-slate-700 dark:text-slate-200">{deLaParte.length}</span>
                  </h4>
                  {parte === 'aDesarrollar' && (
                    <p className="mt-0.5 px-1 text-[11px] text-slate-500 dark:text-slate-400">
                      {t('escuadron.parteADesarrollarBajada', 'Lo anotado para más adelante y los planes que esperan aprobación.')}
                    </p>
                  )}
                  <ul className="mt-2 space-y-2">{deLaParte.map(tarjeta)}</ul>
                </section>
              )
            })}
          </div>
        )}
      </section>
    )
  }

  const terminados = pizarra?.terminados ?? 0

  // «Tus pedidos»: en la página, sin diálogo, una sola columna con lo suyo. Lo abierto, en las mismas tres partes; lo
  // terminado, abajo: sin la oficina no hay biblioteca, y el servidor lo trae con sus pedidos (`mios`).
  if (soloTuyos) {
    const terminadosTuyos = (pizarra?.pedido ?? []).filter(estaTerminada)
    return (
      <div className="space-y-3">
        {aviso && (
          <p role="status" className="rounded-xl bg-sky-50 px-3 py-2.5 text-sm text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">{aviso}</p>
        )}
        {error ? (
          <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
        ) : (
          <>
            {columna('tus-pedidos', t('escuadron.tusPedidos', 'Tus pedidos'),
              t('escuadron.tusPedidosBajada', 'Cada pedido con su plan. Cuando el plan está listo, lo aprobás acá o pedís cambiarle algo.'),
              Inbox, pizarra?.pedido,
              terminadosTuyos.length > 0
                ? t('escuadron.pizarraSinPedidos', 'No hay pedidos abiertos.')
                : t('escuadron.tusPedidosVacio', 'Todavía no le pediste nada al Escuadrón. Contáselo a Clara, acá arriba, en «Pedir un cambio»: queda acá, con su plan.'))}
            {terminadosTuyos.length > 0 && (
              <section aria-labelledby="tus-pedidos-terminados" className="rounded-2xl border border-slate-200 bg-slate-50/60 dark:border-slate-700 dark:bg-slate-800/40">
                <header className="flex items-center gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
                  <Library size={18} className="shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
                  <h3 id="tus-pedidos-terminados" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {t('escuadron.archivoTerminados', 'Pedidos terminados')}
                  </h3>
                  <span className="rounded-full bg-slate-200/80 px-1.5 text-[11px] tabular-nums text-slate-700 dark:bg-slate-700 dark:text-slate-200">{terminadosTuyos.length}</span>
                </header>
                <ul className="space-y-2 p-3">{terminadosTuyos.map(tarjeta)}</ul>
              </section>
            )}
          </>
        )}
      </div>
    )
  }

  // Directo en el body y sobre el menú (z-50): adentro de la página, el velo no tapaba el menú.
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/40 animate-fade-in md:items-center md:p-6" onMouseDown={e => { if (e.target === e.currentTarget) onCerrar?.() }}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-de-la-pizarra"
        className="flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl dark:border-slate-700 dark:bg-slate-900 md:max-h-[min(46rem,calc(100vh-3rem))] md:max-w-4xl md:rounded-2xl md:pb-0"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300">
            <Presentation size={20} aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="titulo-de-la-pizarra" className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t('escuadron.pizarraTitulo', 'La pizarra del Escuadrón')}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {t('escuadron.pizarraBajada', 'Lo que nos pidieron y el plan: qué te toca, qué está en curso y qué falta desarrollar. Lo terminado pasa a la biblioteca.')}
            </p>
          </div>
          <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
            <X size={20} aria-hidden />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {aviso && (
            <p role="status" className="mb-3 rounded-xl bg-sky-50 px-3 py-2.5 text-sm text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">{aviso}</p>
          )}
          {seFueron.map(s => (
            <p key={s.id} role="status" className={`mb-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl px-3 py-2.5 text-sm ${PASO[s.como]}`}>
              {s.como === 'descartado'
                ? <Ban size={16} className="shrink-0" aria-hidden />
                : <CheckCircle2 size={16} className="shrink-0" aria-hidden />}
              <span className="min-w-0 break-words"><strong>{pasoDicho(s.como)}</strong> «{s.titulo}»</span>
              {onAbrirTerminados && (
                <button type="button" onClick={() => onAbrirTerminados(s.id)}
                  className="inline-flex min-h-[32px] items-center gap-1 text-sm font-semibold underline underline-offset-2">
                  {t('escuadron.verEnLaBiblioteca', 'Verlo en la biblioteca')} <ArrowRight size={14} aria-hidden />
                </button>
              )}
            </p>
          ))}
          {error ? (
            <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {columna('pizarra-pedidos', t('escuadron.pizarraPedidos', 'Lo que nos pidieron'),
                t('escuadron.pizarraPedidosBajada', 'Los pedidos que llegan (por mail o a un agente en su chat), con su plan y cómo van.'),
                Inbox, pizarra?.pedido, t('escuadron.pizarraSinPedidos', 'No hay pedidos abiertos.'))}
              {columna('pizarra-plan', t('escuadron.pizarraPlan', 'El plan'),
                t('escuadron.pizarraPlanBajada', 'Lo grande que se viene armando, paso por paso.'),
                MapaIcono, pizarra?.plan, t('escuadron.pizarraSinPlan', 'No hay nada abierto en el plan.'))}
            </div>
          )}
        </div>
        {/* Lo terminado, en la biblioteca (Ivan, 21/12/2026: «ocupan espacio al pedo»). */}
        {onAbrirTerminados && terminados > 0 && (
          <div className="shrink-0 border-t border-slate-200 px-4 py-2 dark:border-slate-700">
            <button type="button" onClick={() => onAbrirTerminados()}
              className="inline-flex min-h-[40px] items-center gap-1.5 rounded-lg px-1 text-sm font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
              <Library size={16} className="shrink-0" aria-hidden />
              {t('escuadron.terminadosEnLaBiblioteca', '{{count}} terminados en la biblioteca', { count: terminados })}
              <ArrowRight size={14} className="shrink-0" aria-hidden />
            </button>
          </div>
        )}
      </div>
    </div>,
    document.body,
  )
}

/** Cada corte, con la clase entera (así Tailwind la encuentra). */
const CORTE = { 3: 'line-clamp-3', 4: 'line-clamp-4' } as const

/**
 * Un texto largo de la tarjeta (el detalle, el plan) que se ve corto, con «Ver todo» para abrirlo entero y sin
 * perder los saltos de línea (Ivan, 20/12/2026: había tarjetas con un párrafo enorme y no se leían). El botón
 * aparece solo si el texto de verdad no entra, y eso depende del ancho (en el celular corta antes): se vuelve a
 * medir cada vez que cambia el tamaño.
 */
function TextoQueSeAbre({ id, texto, renglones, abierto: abiertoAlEmpezar, nombres, className }: {
  id: string
  texto: string
  renglones: keyof typeof CORTE
  /** Si arranca abierto (el pedido del aviso). */
  abierto: boolean
  /** Para el lector de pantalla, de qué es el botón: en una tarjeta puede haber dos (el detalle y el plan). */
  nombres: { abrir: string; cerrar: string }
  className: string
}) {
  const { t } = useTranslation()
  const [abierto, setAbierto] = useState(abiertoAlEmpezar)
  const [noEntra, setNoEntra] = useState(false)
  const ref = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    const p = ref.current
    if (!p) return
    const medir = () => {
      const estilo = getComputedStyle(p)
      const renglon = parseFloat(estilo.lineHeight) || parseFloat(estilo.fontSize) * 1.625
      // scrollHeight es lo que mide entero, aunque se vea cortado (un pixel de margen por el redondeo).
      setNoEntra(p.scrollHeight > renglon * renglones + 1)
    }
    if (typeof ResizeObserver === 'undefined') {
      const cuadro = requestAnimationFrame(medir)
      return () => cancelAnimationFrame(cuadro)
    }
    // Mide al empezar y cuando cambia el tamaño: el ancho de la pantalla, o al abrirlo y cerrarlo.
    const mirando = new ResizeObserver(medir)
    mirando.observe(p)
    return () => mirando.disconnect()
  }, [texto, renglones])

  return (
    <>
      <p ref={ref} id={id} className={`whitespace-pre-line break-words ${abierto ? '' : CORTE[renglones]} ${className}`}>
        {abierto ? texto : sinRenglonesEnBlanco(texto)}
      </p>
      {noEntra && (
        <button type="button" onClick={() => setAbierto(a => !a)} aria-expanded={abierto} aria-controls={id}
          aria-label={abierto ? nombres.cerrar : nombres.abrir}
          className="inline-flex min-h-[28px] items-center gap-1 text-xs font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
          {abierto ? t('escuadron.verMenos', 'Ver menos') : t('escuadron.verTodo', 'Ver todo')}
          {abierto ? <ChevronUp size={13} aria-hidden /> : <ChevronDown size={13} aria-hidden />}
        </button>
      )}
    </>
  )
}
