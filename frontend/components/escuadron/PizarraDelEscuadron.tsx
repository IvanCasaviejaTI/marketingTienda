'use client'

import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'
import { ArrowRight, Ban, CheckCircle2, ChevronDown, ChevronUp, ExternalLink, Library, Loader2, Timer, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type DecisionDeIvan, type EnLaPizarra, type LaPizarra } from '@/lib/api'
import { requisitoDe } from '@/lib/acceso'
import { enlaceSeguro } from '@/lib/escuadron/archivo'
import {
  avisoEnLaLectura, cajaDeDecision, decisionDemorada, enColumnas, enPartes, estadoDeLaTarjeta, estaTerminada, hayDecisionPendiente,
  leTocaAQuienMira, partesDelPlan, PARTES, pedidoParaMostrar, queSigueEnLaTarjeta, quienYDonde, seFueronALaBiblioteca, separarLoConstruye,
  separarLoPensaron, sinRenglonesEnBlanco, tituloSinPausa, type CajaDeDecision, type ComoTermino, type EstadoDeLaTarjeta, type ParteDeLaPizarra,
  type QueSigueEnLaTarjeta, type SeccionDelPlan, type SeFue,
} from '@/lib/escuadron/pizarra'
import { extractErrorDetail } from '@/lib/errors'

/**
 * El puntito del estado (de adorno: la palabra lleva el significado). Gris, lo anotado (hueco, lo que está en pausa);
 * ámbar, lo que espera a una persona; verde, lo que avanza. Lo que se está publicando lleva la ruedita en su lugar.
 */
const PUNTO: Record<EstadoDeLaTarjeta, string> = {
  anotado: 'bg-slate-400 dark:bg-slate-500',
  otro: 'bg-slate-400 dark:bg-slate-500',
  enPausa: 'border-[1.5px] border-slate-500 dark:border-slate-400',
  plan_listo: 'bg-amber-500',
  para_ivan: 'bg-amber-500',
  aprobado: 'bg-emerald-500',
  en_curso: 'bg-emerald-500',
  publicando: '',
  subiendoAPruebas: '',
  descartando: '',
  publicado: 'bg-emerald-500',
  hecho: 'bg-emerald-500',
  descartado: 'bg-slate-400 dark:bg-slate-500',
}

/** La línea de lo que pasó a la biblioteca: verde si se publicó o se hizo, gris si se descartó. */
const PASO: Record<ComoTermino, string> = {
  publicado: 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200',
  hecho: 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200',
  descartado: 'bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200',
}

/** Los botones de la tarjeta: 44 px de alto en el celular, 40 en la notebook. */
const BOTON = 'inline-flex min-h-[44px] items-center justify-center rounded-md px-3.5 text-sm font-semibold transition disabled:opacity-50 md:min-h-[40px]'
const BOTON_PRINCIPAL = `${BOTON} bg-brand-600 text-white hover:bg-brand-700`
const BOTON_SECUNDARIO = `${BOTON} border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800`
const BOTON_TENUE = `${BOTON} font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800`
/** Un link o un botón de texto adentro de la tarjeta («Ver todo», «Ver el cambio», «Cambiar mi decisión»). */
const ENLACE = 'inline-flex min-h-[40px] items-center gap-1 text-sm font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300 md:min-h-[32px]'

/** Lo que se puede enfocar adentro del diálogo, para que Tab no se escape (trampa de foco). */
const ENFOCABLES = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * La pizarra de la oficina (Ivan, 15/12/2026: «La pizarra es un pizarrón que
 * yo te pido que armes dentro de la oficina del escuadrón lechuza»): se abre
 * al tocar el pizarrón (o con el botón «La pizarra»). La escriben los agentes
 * (Valentina anota lo que le piden por mail); acá se lee.
 *
 * Solo lo abierto (Ivan, 21/12/2026: «todas las tareas completadas deberían
 * estar archivadas en la biblioteca»): al pie, cuántas terminadas hay en la
 * biblioteca. Lo que Ivan decidió sigue a la vista hasta que el publicador lo
 * hace; ahí se va, con una línea que lo dice.
 *
 * Más grande y por estado (Ivan, 22/12/2026: «agrandá la pizarra… el diseño
 * de las tarjetas tiene que dejar de ser tan IA… ¿por qué está esta tarea en
 * la columna izquierda si está pendiente?»): casi de pantalla entera (en el
 * celular, entera), tres columnas por cómo van (Te toca a vos, En curso y A
 * desarrollar) con lo que nos pidieron y el plan juntos, y cada tarjeta dice
 * cada cosa una vez: título y estado, una línea de quién y dónde, qué se va a
 * hacer y, solo si es algo concreto, qué sigue. Sin cajas adentro de cajas.
 *
 * Es un diálogo: se cierra con la X, con Escape o tocando afuera, Tab no se
 * escapa y el foco vuelve a donde estaba (lo resuelve la página).
 *
 * «Tus pedidos» (`soloTuyos`, 21/12/2026): quien puede pedirle cambios al
 * Escuadrón y no entra a la oficina ve, en la página, solo lo que pidió, con
 * el plan, cómo va y «Me parece bien» / «Quiero cambiar algo» (el servidor le
 * trae solo los suyos: GET /escuadron/pizarra?mios=true). Lo abierto va en una
 * sola lista con las mismas tres partes; lo terminado, abajo, en «Pedidos
 * terminados»: sin la oficina no tiene la biblioteca.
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
  const dialogo = useRef<HTMLDivElement>(null)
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

  // A dónde va el foco después de un cambio: el botón tocado desaparece (la confirmación, o la tarjeta que se va a
  // otra columna al aprobar o decidir), así que el foco va a lo que lo reemplaza. Se mira después de cada render.
  const focoPendiente = useRef<{ id: string; mostrar: boolean } | null>(null)
  const pedirFoco = (id: string, mostrar = false) => { focoPendiente.current = { id, mostrar } }
  useEffect(() => {
    const pendiente = focoPendiente.current
    if (!pendiente) return
    const el = document.getElementById(pendiente.id)
    if (!el) return
    focoPendiente.current = null
    el.focus({ preventScroll: true })
    if (pendiente.mostrar) el.scrollIntoView({ block: 'nearest' })
  })

  const recibir = useCallback((data: LaPizarra) => {
    const antes = vista.current
    setPizarra(data)
    if (!antes) return
    const se = seFueronALaBiblioteca([...antes.pedido, ...antes.plan], [...data.pedido, ...data.plan], data.recien_terminados)
    if (se.length) {
      setSeFueron(se)
      // «Listo: pasó a «En curso»» ya pasó.
      setAviso(null)
    }
  }, [])

  const decisionDicha = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebas', 'A pruebas'),
    a_produccion: t('escuadron.aProduccion', 'A producción'),
    no: t('escuadron.no', 'No'),
  }[d])

  // Lo que se hace con la decisión de Ivan: lo hace solo el publicador, cada 5 minutos (Ivan, 21/12/2026: «doy OK a
  // producción, confirmo y no se hace nada»). Que se está haciendo lo dice el estado («Publicando»); acá, cuándo.
  const seHaceSolo = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.seSubeSolo', 'Se sube solo a pruebas en unos 5 minutos.'),
    a_produccion: t('escuadron.sePublicaSolo', 'Se publica solo en unos 5 minutos, si las pruebas están en verde.'),
    no: t('escuadron.seCierraSolo', 'Se cierra solo en unos 5 minutos.'),
  }[d])

  const queHace = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebasQueHace', 'Lo suben al entorno de pruebas para que lo mires antes. Después decidís A producción o No.'),
    a_produccion: t('escuadron.aProduccionQueHace', 'Se publica en la plataforma para todos, si las pruebas están en verde.'),
    no: t('escuadron.noQueHace', 'Se descarta: el cambio no se publica.'),
  }[d])

  const decidir = (c: EnLaPizarra, decision: DecisionDeIvan) => {
    setDecidiendo(c.id)
    setAviso(null)
    escuadronApi.decidir(c.id, decision)
      .then(({ data }) => {
        setPizarra(p => p && { ...p, pedido: p.pedido.map(x => (x.id === data.id ? data : x)) })
        setEligiendo(null)
        setCambiandoDecision(null)
        // La tarjeta pasa a «En curso» («Publicando»): el foco la sigue, y cuándo se hace lo dice ella.
        pedirFoco(`${data.lado}-${data.id}`, true)
        setAviso(t('escuadron.decisionAnotada', 'Listo: pasó a «En curso».'))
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
        // La tarjeta se va a otra columna (aprobado: «En curso»; a cambiar: «A desarrollar»): el foco la sigue.
        pedirFoco(`${data.lado}-${data.id}`, true)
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

  // Escape cierra; Tab y Shift+Tab dan la vuelta adentro del diálogo (no se van a la página de atrás).
  useEffect(() => {
    if (soloTuyos || !onCerrar) return
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { onCerrar(); return }
      const caja = dialogo.current
      if (e.key !== 'Tab' || !caja) return
      const enfocables = Array.from(caja.querySelectorAll<HTMLElement>(ENFOCABLES)).filter(el => el.getClientRects().length > 0)
      if (!enfocables.length) return
      const primero = enfocables[0]
      const ultimo = enfocables[enfocables.length - 1]
      const activo = document.activeElement
      const afuera = !caja.contains(activo)
      if (e.shiftKey && (activo === primero || afuera)) { e.preventDefault(); ultimo.focus() }
      else if (!e.shiftKey && (activo === ultimo || afuera)) { e.preventDefault(); primero.focus() }
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar, soloTuyos])

  // La de quien está mirando: cuando elige una decisión, el foco va a «Confirmar».
  const elegir = (c: EnLaPizarra, decision: DecisionDeIvan) => {
    setEligiendo({ id: c.id, decision })
    pedirFoco(`confirmar-${c.id}`)
  }

  const estadoDicho = (estado: EstadoDeLaTarjeta, delServidor: string) => ({
    anotado: t('escuadron.pizarraAnotado', 'Anotado'),
    enPausa: t('escuadron.estadoEnPausa', 'En pausa'),
    plan_listo: t('escuadron.pizarraPlanListo', 'Plan listo'),
    aprobado: t('escuadron.pizarraAprobado', 'Aprobado'),
    en_curso: t('escuadron.pizarraEnCurso', 'En curso'),
    para_ivan: t('escuadron.pizarraParaIvan', 'Para Ivan'),
    publicando: t('escuadron.estadoPublicando', 'Publicando'),
    subiendoAPruebas: t('escuadron.estadoSubiendoAPruebas', 'Subiendo a pruebas'),
    descartando: t('escuadron.estadoDescartando', 'Descartando'),
    publicado: t('escuadron.archivoPublicado', 'Publicado'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
    descartado: t('escuadron.pizarraDescartado', 'Descartado'),
    otro: delServidor,
  }[estado])

  // La línea de quién y dónde: «Emilia · Clientes VIP · 21/12 · lo construye Claude con Ivan» (cada dato una vez).
  const lineaDe = (c: EnLaPizarra) => {
    const q = quienYDonde(c, { soloTuyos, nombreDe: ruta => requisitoDe(ruta)?.nombre })
    return [
      q.delPlan ? t('escuadron.terminadoDelPlan', 'Del plan') : null,
      q.quien, q.donde, q.cuando || null,
      q.loConstruye ? t('escuadron.loConstruyeTramo', 'lo construye {{quien}}', { quien: q.loConstruye }) : null,
    ].filter(Boolean).join(' · ')
  }

  // Los tres botones de Ivan (y, eligiendo, la confirmación), en la misma tarjeta.
  const controlesDeDecision = (c: EnLaPizarra, pr: string | null) => {
    if (eligiendo?.id === c.id) {
      const elegida = eligiendo.decision
      return (
        <div className="space-y-2">
          <p className="text-sm text-slate-700 dark:text-slate-300">
            <strong className="font-semibold text-slate-900 dark:text-slate-100">{decisionDicha(elegida)}</strong>: {queHace(elegida)}
          </p>
          <div className="flex flex-wrap gap-2">
            <button id={`confirmar-${c.id}`} type="button" disabled={decidiendo === c.id} onClick={() => decidir(c, elegida)} className={BOTON_PRINCIPAL}>
              {t('escuadron.confirmarDecision', 'Confirmar «{{decision}}»', { decision: decisionDicha(elegida) })}
            </button>
            <button type="button" onClick={() => { setEligiendo(null); pedirFoco(`decidir-${c.id}-${elegida}`) }} className={BOTON_TENUE}>
              {t('common.cancel', 'Cancelar')}
            </button>
          </div>
        </div>
      )
    }
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div role="group" aria-label={t('escuadron.tuDecision', 'Tu decisión')} className="flex flex-wrap gap-2">
          {(['a_pruebas', 'a_produccion', 'no'] as const).map(d => {
            const elegida = c.decision === d && !!c.decision_pendiente
            return (
              <button key={d} id={`decidir-${c.id}-${d}`} type="button" aria-pressed={elegida} disabled={decidiendo === c.id}
                onClick={() => elegir(c, d)}
                className={`${d === 'a_produccion' ? BOTON_PRINCIPAL : BOTON_SECUNDARIO} ${
                  elegida ? 'ring-2 ring-brand-500 ring-offset-1 dark:ring-offset-slate-900' : ''}`}>
                {decisionDicha(d)}
              </button>
            )
          })}
        </div>
        {pr && (
          <a href={pr} target="_blank" rel="noopener noreferrer" className={ENLACE}>
            {t('escuadron.verElCambio', 'Ver el cambio')} <ExternalLink size={13} aria-hidden />
          </a>
        )}
      </div>
    )
  }

  // Qué sigue, abajo de la tarjeta y separado por una línea: solo lo concreto (queSigueEnLaTarjeta).
  const queSigueDicho = (c: EnLaPizarra, sigue: QueSigueEnLaTarjeta, caja: CajaDeDecision, pr: string | null) => {
    const texto = 'text-sm leading-relaxed text-slate-700 dark:text-slate-300'
    switch (sigue.tipo) {
      case 'decidir':
        return (
          <div className="space-y-2.5">
            {sigue.notas.map(n => <p key={n} className={`break-words ${texto}`}>{n}</p>)}
            {controlesDeDecision(c, pr)}
          </div>
        )
      case 'publicando':
        // «Cambiar mi decisión»: los botones otra vez.
        if (c.puede_decidir && caja !== 'decidida') return controlesDeDecision(c, pr)
        return (
          <div role="status" className="space-y-1">
            <p className={`break-words ${texto}`}>
              {sigue.decidioVos ? null : `${t('escuadron.loDecidioIvan', 'Lo decidió Ivan.')} `}
              {sigue.demorada
                ? t('escuadron.decisionDemorada', 'Está tardando más de lo normal (por ejemplo, las pruebas del cambio siguen corriendo). Si no se puede, acá se cuenta por qué.')
                : seHaceSolo(sigue.decision)}
              {sigue.decidioVos ? ` ${t('escuadron.teAvisa', 'Te avisa en la campanita.')}` : null}
            </p>
            {sigue.decidioVos && (
              <button type="button" onClick={() => { setCambiandoDecision(c.id); pedirFoco(`decidir-${c.id}-${sigue.decision}`) }} className={ENLACE}>
                {t('escuadron.cambiarDecision', 'Cambiar mi decisión')}
              </button>
            )}
          </div>
        )
      case 'aprobar':
        return (
          <div className="space-y-2">
            {cambiando === c.id ? (
              <>
                <label className="sr-only" htmlFor={`cambiar-${c.id}`}>{t('escuadron.queCambiar', '¿Qué le cambiarías?')}</label>
                <textarea id={`cambiar-${c.id}`} value={comentario} onChange={e => setComentario(e.target.value)} rows={3} maxLength={1000}
                  placeholder={t('escuadron.queCambiar', '¿Qué le cambiarías?')}
                  className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-base text-slate-800 placeholder:text-slate-500 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-400 md:text-sm" />
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={respondiendo === c.id || comentario.trim().length < 3} onClick={() => responder(c, false)} className={BOTON_PRINCIPAL}>
                    {t('escuadron.mandarCambio', 'Mandar al Escuadrón')}
                  </button>
                  <button type="button" onClick={() => { setCambiando(null); setComentario(''); pedirFoco(`quiero-cambiar-${c.id}`) }} className={BOTON_TENUE}>
                    {t('common.cancel', 'Cancelar')}
                  </button>
                </div>
              </>
            ) : (
              <div className="flex flex-wrap gap-2">
                <button type="button" disabled={respondiendo === c.id} onClick={() => responder(c, true)} className={BOTON_PRINCIPAL}>
                  {t('escuadron.meParecebien', 'Me parece bien')}
                </button>
                <button id={`quiero-cambiar-${c.id}`} type="button" disabled={respondiendo === c.id}
                  onClick={() => { setCambiando(c.id); pedirFoco(`cambiar-${c.id}`) }} className={BOTON_SECUNDARIO}>
                  {t('escuadron.quieroCambiar', 'Quiero cambiar algo')}
                </button>
              </div>
            )}
            {sigue.porMail && (
              <p className="text-xs text-slate-600 dark:text-slate-400">{t('escuadron.tambienPorMail', 'También podés responder el mail del plan.')}</p>
            )}
          </div>
        )
      case 'esperaAprobacion':
        return (
          <p className={texto}>
            {sigue.quien
              ? t('escuadron.esperaQueLoApruebe', 'Espera que lo apruebe {{quien}}.', { quien: sigue.quien })
              : t('escuadron.esperaQueLoApruebeQuienPidio', 'Espera que lo apruebe quien lo pidió.')}
          </p>
        )
      case 'pidioCambiar':
        return (
          <p className={`break-words ${texto}`}>
            {sigue.vos
              ? t('escuadron.pedisteCambiar', 'Pediste cambiar: {{que}}', { que: sigue.que })
              : t('escuadron.pidioCambiar', 'Pidió cambiar: {{que}}', { que: sigue.que })}
          </p>
        )
      case 'nota':
        return (
          <>
            <p className={`break-words ${texto}`}>{sigue.nota}</p>
            {sigue.desde && (
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                {t('escuadron.sigueSinNovedades', 'Sin novedades desde el {{fecha}}.', { fecha: sigue.desde })}
              </p>
            )}
          </>
        )
      case 'sinNovedades':
        return <p className={texto}>{t('escuadron.sigueSinNovedades', 'Sin novedades desde el {{fecha}}.', { fecha: sigue.desde })}</p>
      case 'armaElPlan':
        return <p className={texto}>{t('escuadron.armaElPlanTuyo', 'El plan llega en la próxima hora hábil (de lunes a viernes).')}</p>
    }
  }

  // Una tarjeta (una función, no un componente adentro de otro: así no se vuelve a armar entera en cada cambio). De
  // arriba abajo: título y estado; quién y dónde; qué se va a hacer (una vez); quiénes lo pensaron; qué sigue.
  const tarjeta = (c: EnLaPizarra) => {
    const ahora = new Date()
    const estado = estadoDeLaTarjeta(c)
    const titulo = estado === 'enPausa' ? tituloSinPausa(c.titulo) : c.titulo
    const sigue = queSigueEnLaTarjeta(c, { soloTuyos, ahora })
    const caja = cajaDeDecision(c, eligiendo?.id === c.id, cambiandoDecision === c.id)
    // El plan sin el renglón técnico `lo_construye` (va en la línea) y sin «Lo pensaron» (va al pie).
    const { plan, loPensaron } = separarLoPensaron(separarLoConstruye(c.plan).plan)
    const partes = partesDelPlan(plan)
    // Qué se va a hacer: el plan si lo hay; si no, el detalle del pedido. El detalle, con plan, va en «Ver todo» (si
    // el plan no lo cuenta ya en «Lo que entendimos»).
    const conPlan = !!partes.principal
    const principal = conPlan ? partes.principal : (c.detalle ?? '').trim()
    const loQueSePidio = conPlan && !partes.entendimos ? (c.detalle ?? '').trim() : ''
    const resaltado = c.lado === 'pedido' && c.id === pedido
    const linea = lineaDe(c)
    const pr = enlaceSeguro(c.pr)
    const conBotones = sigue?.tipo === 'decidir' || (sigue?.tipo === 'publicando' && !!c.puede_decidir && caja !== 'decidida')
    const idTitulo = `titulo-${c.lado}-${c.id}`
    const decidiendoAhora = estado === 'publicando' || estado === 'subiendoAPruebas' || estado === 'descartando'
    return (
      <li key={`${c.lado}-${c.id}`} id={`${c.lado}-${c.id}`} tabIndex={-1} className={`scroll-mt-14 rounded-md border bg-white p-3 dark:bg-slate-900 ${
        resaltado ? 'border-brand-500 ring-2 ring-brand-500/30' : 'border-slate-200 dark:border-slate-700'
      }`}>
        <article aria-labelledby={idTitulo}>
          <div className="flex items-start justify-between gap-3">
            <h4 id={idTitulo} className="min-w-0 break-words text-sm font-semibold leading-snug text-slate-900 dark:text-slate-100">{titulo}</h4>
            <p className="flex shrink-0 items-center gap-1.5 pt-px text-xs text-slate-600 dark:text-slate-400">
              {decidiendoAhora ? (
                decisionDemorada(c, ahora)
                  ? <Timer size={13} className="shrink-0 text-amber-700 dark:text-amber-400" aria-hidden />
                  : <Loader2 size={13} className="shrink-0 animate-spin text-brand-600 motion-reduce:animate-none dark:text-brand-300" aria-hidden />
              ) : (
                <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${PUNTO[estado]}`} />
              )}
              {estadoDicho(estado, c.estado)}
            </p>
          </div>
          {linea && <p className="mt-0.5 break-words text-xs text-slate-600 dark:text-slate-400">{linea}</p>}
          {principal && (
            <QueSeVaAHacer id={`plan-${c.lado}-${c.id}`} principal={principal} resto={conPlan ? partes.resto : []} loQueSePidio={loQueSePidio}
              abierto={resaltado || (c.estado === 'plan_listo' && leTocaAQuienMira(c))} describe={idTitulo} />
          )}
          {loPensaron && (
            <p className="mt-2 break-words text-xs text-slate-600 dark:text-slate-400">
              {t('escuadron.loPensaron', 'Lo pensaron: {{quienes}}', { quienes: loPensaron })}
            </p>
          )}
          {pr && !conBotones && (
            <p>
              <a href={pr} target="_blank" rel="noopener noreferrer" className={ENLACE}>
                {t('escuadron.verElCambio', 'Ver el cambio')} <ExternalLink size={13} aria-hidden />
              </a>
            </p>
          )}
          {sigue && (
            <div className="mt-3 border-t border-slate-200 pt-3 dark:border-slate-700">{queSigueDicho(c, sigue, caja, pr)}</div>
          )}
        </article>
      </li>
    )
  }

  // «Te toca a vos» es de quien decide (Ivan) o aprueba un plan (quien lo pidió): los demás ven que espera a Ivan.
  const tituloDeParte = (parte: ParteDeLaPizarra, cosas: EnLaPizarra[]) => ({
    teToca: () => (cosas.length === 0 || cosas.some(leTocaAQuienMira)
      ? t('escuadron.parteTeToca', 'Te toca a vos')
      : t('escuadron.parteEsperaAIvan', 'Espera la decisión de Ivan')),
    enCurso: () => t('escuadron.parteEnCurso', 'En curso'),
    aDesarrollar: () => t('escuadron.parteADesarrollar', 'A desarrollar'),
  }[parte]())

  const vacioDe = (parte: ParteDeLaPizarra) => ({
    teToca: t('escuadron.columnaVaciaTeToca', 'Nada para decidir ni aprobar'),
    enCurso: t('escuadron.columnaVaciaEnCurso', 'Nada en curso'),
    aDesarrollar: t('escuadron.columnaVaciaADesarrollar', 'Nada anotado'),
  }[parte])

  const cuantos = (n: number) => (
    <span className="ml-2 text-xs font-normal tabular-nums text-slate-600 dark:text-slate-400">{n}</span>
  )

  const pasoDicho = (como: ComoTermino) => ({
    publicado: t('escuadron.pasoPublicado', 'Publicado: pasó a la biblioteca.'),
    hecho: t('escuadron.pasoHecho', 'Hecho: pasó a la biblioteca.'),
    descartado: t('escuadron.pasoDescartado', 'Descartado: pasó a la biblioteca.'),
  }[como])

  const avisoArriba = aviso && (
    <p role="status" className="rounded-md bg-sky-50 px-3 py-2.5 text-sm text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">{aviso}</p>
  )
  const errorArriba = error && (
    <p role="alert" className="rounded-md bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
  )

  // «Tus pedidos»: en la página, sin diálogo, una sola lista con lo suyo en las mismas tres partes (sin las vacías: tiene
  // pocos pedidos); lo terminado, abajo: sin la oficina no hay biblioteca, y el servidor lo trae con sus pedidos (`mios`).
  if (soloTuyos) {
    const terminadosTuyos = (pizarra?.pedido ?? []).filter(estaTerminada)
    const partes = enPartes(pizarra?.pedido)
    return (
      <div className="space-y-5">
        {avisoArriba}
        {error ? errorArriba : (
          <>
            <section aria-labelledby="tus-pedidos" aria-busy={!pizarra}>
              <h2 id="tus-pedidos" className="text-base font-semibold text-slate-900 dark:text-slate-100">{t('escuadron.tusPedidos', 'Tus pedidos')}</h2>
              {!pizarra ? (
                <div aria-hidden className="mt-3 h-24 animate-pulse rounded-md bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
              ) : partes.length === 0 ? (
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                  {terminadosTuyos.length > 0
                    ? t('escuadron.pizarraSinPedidos', 'No hay pedidos abiertos.')
                    : t('escuadron.tusPedidosVacio', 'Todavía no le pediste nada al Escuadrón. Contáselo a Clara, acá arriba, en «Pedir un cambio»: queda acá, con su plan.')}
                </p>
              ) : partes.map(({ parte, cosas }) => (
                <section key={parte} aria-labelledby={`tus-pedidos-${parte}`} className="mt-4">
                  <h3 id={`tus-pedidos-${parte}`} className={`border-b border-slate-200 pb-2 text-sm font-semibold dark:border-slate-700 ${
                    parte === 'teToca' && cosas.some(leTocaAQuienMira) ? 'text-brand-700 dark:text-brand-300' : 'text-slate-900 dark:text-slate-100'}`}>
                    {tituloDeParte(parte, cosas)}{cuantos(cosas.length)}
                  </h3>
                  <ul className="mt-3 space-y-3">{cosas.map(tarjeta)}</ul>
                </section>
              ))}
            </section>
            {terminadosTuyos.length > 0 && (
              <section aria-labelledby="tus-pedidos-terminados">
                <h2 id="tus-pedidos-terminados" className="border-b border-slate-200 pb-2 text-base font-semibold text-slate-900 dark:border-slate-700 dark:text-slate-100">
                  {t('escuadron.archivoTerminados', 'Pedidos terminados')}{cuantos(terminadosTuyos.length)}
                </h2>
                <ul className="mt-3 space-y-3">{terminadosTuyos.map(tarjeta)}</ul>
              </section>
            )}
          </>
        )}
      </div>
    )
  }

  // Las tres columnas, por cómo va cada cosa (lo que nos pidieron y el plan, juntos). En la notebook, una al lado de la
  // otra: la vacía, angosta; las que tienen algo se reparten el resto. En el celular y la tableta, una abajo de la otra.
  const columnas = pizarra ? enColumnas(pizarra.pedido, pizarra.plan) : null
  const plantilla = columnas && columnas.some(col => col.cosas.length > 0)
    ? columnas.map(col => (col.cosas.length ? 'minmax(0,1fr)' : '13rem')).join(' ')
    : 'repeat(3,minmax(0,1fr))'
  const terminados = pizarra?.terminados ?? 0

  const columna = (parte: ParteDeLaPizarra, cosas: EnLaPizarra[] | null) => {
    const id = `pizarra-${parte}`
    const vacia = !!cosas && cosas.length === 0
    const teToca = parte === 'teToca' && !!cosas?.some(leTocaAQuienMira)
    return (
      <section key={parte} aria-labelledby={id} className="min-w-0 px-4 pb-5 lg:px-5">
        <div className="sticky top-0 z-10 -mx-4 flex flex-wrap items-baseline gap-x-2 border-b border-slate-200 bg-slate-50 px-4 py-3 dark:border-slate-800 dark:bg-slate-950 lg:-mx-5 lg:px-5">
          <h3 id={id} className={`text-sm font-semibold ${teToca ? 'text-brand-700 dark:text-brand-300' : 'text-slate-900 dark:text-slate-100'}`}>
            {tituloDeParte(parte, cosas ?? [])}{cosas && cosas.length > 0 ? cuantos(cosas.length) : null}
          </h3>
          {/* En el celular, la vacía queda en una línea: «Te toca a vos · Nada para decidir ni aprobar». */}
          {vacia && <p className="text-sm text-slate-600 dark:text-slate-400 lg:hidden"><span aria-hidden>· </span>{vacioDe(parte)}</p>}
        </div>
        {!cosas ? (
          <div aria-hidden className="mt-3 h-24 animate-pulse rounded-md bg-slate-200/70 motion-reduce:animate-none dark:bg-slate-800" />
        ) : vacia ? (
          <p className="mt-3 hidden text-sm text-slate-600 dark:text-slate-400 lg:block">{vacioDe(parte)}</p>
        ) : (
          <ul className="mt-3 space-y-3">{cosas.map(tarjeta)}</ul>
        )}
      </section>
    )
  }

  // Directo en el body y sobre el menú (z-50): adentro de la página, el velo no tapaba el menú. En el celular, a
  // pantalla entera; en la notebook, casi: el 90 % del alto y todo el ancho menos el margen, hasta 1400 px de pantalla.
  // El tope va en el estilo (no en una clase) porque la hoja de estilos pasa los px a rem y, con la letra al 80 % de
  // una notebook, 1400 px quedaban en 1120 (globals.css, «El tamaño de todo»).
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-900/40 animate-fade-in md:p-6" onMouseDown={e => { if (e.target === e.currentTarget) onCerrar?.() }}>
      <div
        ref={dialogo}
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-de-la-pizarra"
        style={{ maxWidth: 1400 }}
        className="absolute inset-0 flex flex-col overflow-hidden bg-white pb-[env(safe-area-inset-bottom)] pt-[env(safe-area-inset-top)] dark:bg-slate-900 md:relative md:inset-auto md:h-[90vh] md:w-[calc(100vw-48px)] md:rounded-lg md:border md:border-slate-200 md:pb-0 md:pt-0 md:shadow-xl md:dark:border-slate-700"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 py-1.5 pl-4 pr-2 dark:border-slate-700 lg:pl-5">
          <h2 id="titulo-de-la-pizarra" className="min-w-0 flex-1 text-base font-semibold text-slate-900 dark:text-slate-100">
            {t('escuadron.pizarraTitulo', 'La pizarra del Escuadrón')}
          </h2>
          <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 md:h-10 md:w-10">
            <X size={20} aria-hidden />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto bg-slate-50 dark:bg-slate-950" aria-busy={!pizarra && !error}>
          {(aviso || seFueron.length > 0) && (
            <div className="mx-auto space-y-2 px-4 pt-3 md:max-w-3xl lg:max-w-none lg:px-5">
              {avisoArriba}
              {seFueron.map(s => (
                <p key={s.id} role="status" className={`flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md px-3 py-2 text-sm ${PASO[s.como]}`}>
                  {s.como === 'descartado'
                    ? <Ban size={16} className="shrink-0" aria-hidden />
                    : <CheckCircle2 size={16} className="shrink-0" aria-hidden />}
                  <span className="min-w-0 break-words"><strong>{pasoDicho(s.como)}</strong> «{s.titulo}»</span>
                  {onAbrirTerminados && (
                    <button type="button" onClick={() => onAbrirTerminados(s.id)}
                      className="inline-flex min-h-[40px] items-center gap-1 text-sm font-semibold underline underline-offset-2 md:min-h-[32px]">
                      {t('escuadron.verEnLaBiblioteca', 'Verlo en la biblioteca')} <ArrowRight size={14} aria-hidden />
                    </button>
                  )}
                </p>
              ))}
            </div>
          )}
          {error ? (
            <div className="px-4 py-3 lg:px-5">{errorArriba}</div>
          ) : (
            <div style={{ '--columnas': plantilla } as CSSProperties}
              className="mx-auto md:max-w-3xl lg:grid lg:min-h-full lg:max-w-none lg:divide-x lg:divide-slate-200 lg:[grid-template-columns:var(--columnas)] lg:dark:divide-slate-800">
              {PARTES.map((parte, i) => columna(parte, columnas ? columnas[i].cosas : null))}
            </div>
          )}
        </div>
        {/* Lo terminado, en la biblioteca (Ivan, 21/12/2026: «ocupan espacio al pedo»). */}
        {onAbrirTerminados && terminados > 0 && (
          <div className="shrink-0 border-t border-slate-200 px-4 py-1.5 dark:border-slate-700 lg:px-5">
            <button type="button" onClick={() => onAbrirTerminados()}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-md px-1 text-sm font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300 md:min-h-[40px]">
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

/**
 * Qué se va a hacer, una sola vez: lo principal del plan (o el detalle, si no hay plan) cortado a 4 renglones, con «Ver
 * todo» para abrirlo entero con las demás partes del plan y lo que se pidió (Ivan, 22/12/2026: «prefiero que lo digas
 * solo una vez y que quede bien hecho»). El botón aparece si el texto no entra (depende del ancho: se vuelve a medir
 * cada vez que cambia el tamaño) o si hay algo más para mostrar.
 */
function QueSeVaAHacer({ id, principal, resto, loQueSePidio, abierto: abiertoAlEmpezar, describe }: {
  id: string
  principal: string
  /** Las demás partes del plan, en orden (con su título). */
  resto: SeccionDelPlan[]
  /** El detalle del pedido, cuando hay plan y el plan no lo cuenta. */
  loQueSePidio: string
  /** Si arranca abierto (el pedido del aviso, o el plan que te toca aprobar: hay que leerlo para aprobarlo). */
  abierto: boolean
  /** El id del título de la tarjeta: así cada «Ver todo» dice de qué tarjeta es (hay uno por tarjeta). */
  describe: string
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
      setNoEntra(p.scrollHeight > renglon * 4 + 1)
    }
    if (typeof ResizeObserver === 'undefined') {
      const cuadro = requestAnimationFrame(medir)
      return () => cancelAnimationFrame(cuadro)
    }
    // Mide al empezar y cuando cambia el tamaño: el ancho de la pantalla, o al abrirlo y cerrarlo.
    const mirando = new ResizeObserver(medir)
    mirando.observe(p)
    return () => mirando.disconnect()
  }, [principal])

  const hayMas = resto.length > 0 || !!loQueSePidio
  const subtitulo = 'mt-3 text-xs font-semibold text-slate-900 dark:text-slate-100'
  return (
    <>
      <div id={id} className="mt-2 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
        <p ref={ref} className={`whitespace-pre-line break-words ${abierto ? '' : 'line-clamp-4'}`}>
          {abierto ? principal : sinRenglonesEnBlanco(principal)}
        </p>
        {abierto && resto.map((s, i) => (
          <div key={`${s.titulo ?? ''}-${i}`}>
            {s.titulo && <h5 className={subtitulo}>{s.titulo}</h5>}
            {s.texto && <p className={`whitespace-pre-line break-words ${s.titulo ? '' : 'mt-3'}`}>{s.texto}</p>}
          </div>
        ))}
        {abierto && loQueSePidio && (
          <>
            <h5 className={subtitulo}>{t('escuadron.loQueSePidio', 'Lo que se pidió')}</h5>
            <p className="whitespace-pre-line break-words">{loQueSePidio}</p>
          </>
        )}
      </div>
      {(noEntra || hayMas) && (
        <button type="button" onClick={() => setAbierto(a => !a)} aria-expanded={abierto} aria-controls={id} aria-describedby={describe}
          className={ENLACE}>
          {abierto
            ? t('escuadron.verMenos', 'Ver menos')
            : resto.length > 0 ? t('escuadron.verTodoElPlan', 'Ver todo el plan') : t('escuadron.verTodo', 'Ver todo')}
          {abierto ? <ChevronUp size={14} aria-hidden /> : <ChevronDown size={14} aria-hidden />}
        </button>
      )}
    </>
  )
}
