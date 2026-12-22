'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowRight, CalendarClock, ExternalLink, History, Loader2, RefreshCw, UserCheck, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { proyectosApi, type CambioDeEtapa, type CambioDeLaEtapa, type EstadoDeEtapaDelProyecto, type EtapaConSuHistorial } from '@/lib/api'
import { fechaCorta, horaCorta } from '@/lib/escuadron/archivo'
import { ddmm, nombreDeEtapa, valorDelHistorial } from '@/lib/escuadron/proyectos'
import { extractErrorDetail } from '@/lib/errors'
import { FichaDeEstado, MarcaDeAtraso, MarcasDeLaEtapa, useTextosDeEtapa } from './LineaDeTiempo'

const ESTADOS: EstadoDeEtapaDelProyecto[] = ['en_fila', 'en_curso', 'para_ivan', 'publicada', 'frenada', 'en_pausa']
const CAMPO = 'mt-1 block w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100'

/**
 * El detalle de una etapa (al tocarla en la línea de tiempo o en la lista): estado, porcentaje y peso, lo estimado
 * contra lo real, el atraso, qué espera, sus tarjetas de la pizarra, sus PR y el historial (cuándo arrancó, cuándo se
 * publicó, cada reprogramación con su motivo y si lo hizo la pizarra, una persona o una rutina). A quien puede editar
 * (Ivan, un admin), un formulario chico: estado, fechas estimadas, porcentaje y el motivo, obligatorio al reprogramar.
 * Al costado en la notebook, como una hoja que sube en el celular. Lo cierra quien lo abre (la X o Escape).
 */
export default function DetalleDeLaEtapa({ etapaId, onCerrar, onAbrirPedido, onCambio }: {
  etapaId: number
  onCerrar: () => void
  /** Abre la pizarra en esa tarjeta. */
  onAbrirPedido?: (tarjeta: number) => void
  /** Algo cambió (se guardó el formulario): se vuelve a leer el cronograma. */
  onCambio?: () => void
}) {
  const { t } = useTranslation()
  const textos = useTextosDeEtapa()
  const [datos, setDatos] = useState<EtapaConSuHistorial | null>(null)
  const [error, setError] = useState<string | null>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)

  useEffect(() => { cerrarRef.current?.focus() }, [etapaId])
  useEffect(() => {
    // Otra etapa es otro componente (la key es su id): arranca vacío, sin limpiar acá.
    let vale = true
    proyectosApi.etapa(etapaId)
      .then(({ data }) => { if (vale) setDatos(data) })
      .catch(e => { if (vale) setError(extractErrorDetail(e, t('proyectos.etapaNoSePudo', 'No pude leer la etapa. Probá de nuevo en un rato.'))) })
    return () => { vale = false }
  }, [etapaId, t])

  const etapa = datos?.etapa
  const estadoDeTarjeta = (estado: string): string => ({
    anotado: t('escuadron.pizarraAnotado', 'Anotado'),
    plan_listo: t('escuadron.pizarraPlanListo', 'Plan listo'),
    aprobado: t('escuadron.pizarraAprobado', 'Aprobado'),
    en_curso: t('escuadron.pizarraEnCurso', 'En curso'),
    para_ivan: t('escuadron.pizarraParaIvan', 'Para Ivan'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
    descartado: t('escuadron.pizarraDescartado', 'Descartado'),
  } as Record<string, string>)[estado] ?? estado
  const origen = (h: CambioDeLaEtapa) => ({
    pizarra: t('proyectos.origenPizarra', 'la pizarra'),
    persona: h.quien ?? t('proyectos.origenPersona', 'una persona'),
    rutina: h.quien ? t('proyectos.origenRutinaDe', 'una rutina ({{quien}})', { quien: h.quien }) : t('proyectos.origenRutina', 'una rutina'),
    precarga: t('proyectos.origenPrecarga', 'la carga inicial'),
  }[h.origen] ?? h.origen)

  const valor = (campo: string, v: string | null) => {
    const x = valorDelHistorial(campo, v)
    return x.tipo === 'estado' ? textos.estado(x.texto) : x.texto
  }

  /** Lo que pasó, en una frase. */
  const queCambio = (h: CambioDeLaEtapa) => {
    const antes = valor(h.campo, h.antes)
    const despues = valor(h.campo, h.despues)
    switch (h.campo) {
      case 'creada': return t('proyectos.hCreada', 'Se sumó la etapa al proyecto')
      case 'estado': return t('proyectos.hEstado', 'Pasó de «{{antes}}» a «{{despues}}»', { antes, despues })
      case 'inicio_real': return h.antes ? t('proyectos.hInicioRealCambio', 'Inicio real: {{antes}} → {{despues}}', { antes, despues })
        : t('proyectos.hArranco', 'Arrancó el {{fecha}}', { fecha: despues })
      case 'fin_real': return !h.despues ? t('proyectos.hFinRealBorrado', 'Se sacó la fecha de publicación ({{antes}})', { antes })
        : h.antes ? t('proyectos.hFinRealCambio', 'Fin real: {{antes}} → {{despues}}', { antes, despues })
          : t('proyectos.hPublicada', 'Se publicó el {{fecha}}', { fecha: despues })
      case 'inicio_estimado': return h.antes ? t('proyectos.hReprogramoInicio', 'Se reprogramó el inicio: {{antes}} → {{despues}}', { antes, despues })
        : t('proyectos.hEstimoInicio', 'Se estimó el inicio: {{fecha}}', { fecha: despues })
      case 'fin_estimado': return h.antes ? t('proyectos.hReprogramoFin', 'Se reprogramó el fin: {{antes}} → {{despues}}', { antes, despues })
        : t('proyectos.hEstimoFin', 'Se estimó el fin: {{fecha}}', { fecha: despues })
      case 'porcentaje': return t('proyectos.hPorcentaje', 'Avance: {{antes}} → {{despues}}', { antes, despues })
      case 'tarjetas': return h.despues === 'descartado'
        ? t('proyectos.hDescartada', 'La tarjeta #{{n}} quedó descartada', { n: h.tarjeta_id ?? '' })
        : t('proyectos.hTarjetas', 'Tarjetas de la pizarra: {{antes}} → {{despues}}', { antes, despues })
      case 'esperando_a': return h.despues
        ? t('proyectos.hEspera', 'Espera: {{despues}}', { despues })
        : t('proyectos.hYaNoEspera', 'Ya no espera: {{antes}}', { antes })
      case 'titulo': return t('proyectos.hTitulo', 'Cambió el título: {{despues}}', { despues })
      case 'nombre_corto': return t('proyectos.hNombreCorto', 'Nombre corto: {{antes}} → {{despues}}', { antes, despues })
      case 'detalle': return t('proyectos.hDetalle', 'Cambió el detalle: {{despues}}', { despues })
      case 'orden': return t('proyectos.hOrden', 'Cambió de lugar en el proyecto: {{antes}} → {{despues}}', { antes, despues })
      case 'pr': return h.despues
        ? t('proyectos.hPr', 'El cambio (PR): {{despues}}', { despues })
        : t('proyectos.hSinPr', 'Se sacó el PR ({{antes}})', { antes })
      case 'peso': return t('proyectos.hPeso', 'Peso: {{antes}} → {{despues}}', { antes, despues })
      default: return `${h.campo}: ${antes} → ${despues}`
    }
  }

  return (
    <div role="dialog" aria-modal="false" aria-labelledby="titulo-del-detalle"
      className="absolute inset-x-0 bottom-0 z-30 flex max-h-[85%] flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white shadow-2xl animate-fade-in motion-reduce:animate-none dark:border-slate-700 dark:bg-slate-900 md:inset-y-0 md:left-auto md:right-0 md:max-h-none md:w-[26rem] md:rounded-none md:border-y-0 md:border-r-0">
      <div className="flex shrink-0 items-start gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[11px] font-medium text-slate-500 dark:text-slate-400">{datos?.proyecto.titulo ?? ''}</p>
          <h3 id="titulo-del-detalle" className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {etapa ? nombreDeEtapa(etapa) : t('proyectos.cargandoEtapa', 'La etapa')}
          </h3>
          {etapa && etapa.nombre_corto && etapa.titulo !== etapa.nombre_corto && (
            <p className="text-xs text-slate-600 dark:text-slate-400">{etapa.titulo}</p>
          )}
        </div>
        <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label={t('proyectos.cerrarDetalle', 'Cerrar el detalle')}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
          <X size={18} aria-hidden />
        </button>
      </div>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3">
        {error && <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>}
        {!etapa && !error && (
          <p className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin motion-reduce:animate-none" aria-hidden /> {t('proyectos.cargando', 'Cargando…')}
          </p>
        )}
        {etapa && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <FichaDeEstado estado={etapa.estado} />
              <span className="text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{etapa.porcentaje}%</span>
              {etapa.peso > 1 && (
                <span className="text-xs text-slate-600 dark:text-slate-400">{t('proyectos.peso', 'pesa {{n}}', { n: etapa.peso })}</span>
              )}
              <MarcasDeLaEtapa etapa={etapa} />
              <MarcaDeAtraso atraso={etapa.atraso} />
            </div>
            {/* El enganche con la pizarra se perdió un cambio: lo dice (y cómo se arregla). */}
            {etapa.desfasada && (
              <p role="status" className="flex items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-2 text-xs text-amber-950 dark:bg-amber-950/40 dark:text-amber-100">
                <RefreshCw size={14} className="mt-px shrink-0" aria-hidden />
                <span>
                  {textos.desfase(etapa.desfasada)}.{' '}
                  {t('proyectos.desfasadaAyuda', 'Se pone al día sola con el próximo cambio de la tarjeta o al reiniciar el servidor; si apura, cambiá el estado acá.')}
                </span>
              </p>
            )}
            {etapa.partes_para_ivan > 0 && (
              <p className="flex items-start gap-1.5 rounded-lg bg-violet-50 px-2.5 py-2 text-xs text-violet-950 dark:bg-violet-950/40 dark:text-violet-100">
                <UserCheck size={14} className="mt-px shrink-0" aria-hidden />
                <span>{textos.partes(etapa.partes_para_ivan)}. {t('proyectos.partesAyuda', 'Las demás partes siguen en curso: abajo, cuál es.')}</span>
              </p>
            )}
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-sm">
              <dt className="text-slate-500 dark:text-slate-400">{t('proyectos.estimado', 'Estimado')}</dt>
              <dd className="tabular-nums text-slate-900 dark:text-slate-100">
                {rango(etapa.inicio_estimado, etapa.fin_estimado) || t('proyectos.sinFechaEstimada', 'Sin fecha estimada')}
                {etapa.sin_estimar && (
                  <span className="mt-0.5 flex items-start gap-1 text-xs text-slate-600 dark:text-slate-400">
                    <CalendarClock size={12} className="mt-0.5 shrink-0" aria-hidden />
                    {datos?.puede_editar
                      ? t('proyectos.estimalaAbajo', 'Sin ella no se ve si se atrasa: cargala abajo, en «Fin estimado».')
                      : t('proyectos.estimalaRutina', 'Sin ella no se ve si se atrasa: la carga la rutina de pedidos.')}
                  </span>
                )}
              </dd>
              <dt className="text-slate-500 dark:text-slate-400">{t('proyectos.real', 'Real')}</dt>
              <dd className="tabular-nums text-slate-900 dark:text-slate-100">
                {rango(etapa.inicio_real, etapa.fin_real, etapa.estado !== 'publicada' && !!etapa.inicio_real ? t('proyectos.hoyMinuscula', 'hoy') : '')
                  || t('proyectos.todaviaNo', 'Todavía no arrancó')}
              </dd>
              {etapa.atraso.tipo !== 'sin_fecha' && etapa.atraso.tipo !== 'en_pausa' && (
                <>
                  <dt className="text-slate-500 dark:text-slate-400">{t('proyectos.atraso', 'Atraso')}</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{textos.atraso(etapa.atraso)}</dd>
                </>
              )}
              {etapa.esperando_a && (
                <>
                  <dt className="text-slate-500 dark:text-slate-400">{t('proyectos.esperaA', 'Espera a')}</dt>
                  <dd className="text-slate-900 dark:text-slate-100">{etapa.esperando_a}</dd>
                </>
              )}
            </dl>
            {etapa.detalle && <p className="whitespace-pre-line text-xs leading-relaxed text-slate-600 dark:text-slate-400">{etapa.detalle}</p>}

            <section aria-labelledby="tarjetas-de-la-etapa">
              <h4 id="tarjetas-de-la-etapa" className="text-xs font-semibold text-slate-700 dark:text-slate-300">{t('proyectos.tarjetas', 'En la pizarra')}</h4>
              {etapa.tarjetas.length === 0 ? (
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                  {t('proyectos.sinTarjetas', 'No tiene tarjeta en la pizarra: se actualiza a mano.')}
                </p>
              ) : (
                <ul className="mt-1 space-y-1.5">
                  {etapa.tarjetas.map(tj => (
                    <li key={tj.id} className="rounded-lg border border-slate-200 px-2.5 py-2 text-xs dark:border-slate-700">
                      <p className="text-slate-900 dark:text-slate-100"><span className="font-semibold tabular-nums">#{tj.id}</span> {tj.titulo}</p>
                      <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-slate-600 dark:text-slate-400">
                        <span>{estadoDeTarjeta(tj.estado)}</span>
                        {onAbrirPedido && tj.estado !== 'hecho' && tj.estado !== 'descartado' && (
                          <button type="button" onClick={() => onAbrirPedido(tj.id)}
                            className="inline-flex min-h-[32px] items-center gap-1 font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
                            {t('proyectos.verEnLaPizarra', 'Ver en la pizarra')} <ArrowRight size={12} aria-hidden />
                          </button>
                        )}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {etapa.prs.length > 0 && (
              <section aria-labelledby="prs-de-la-etapa">
                <h4 id="prs-de-la-etapa" className="text-xs font-semibold text-slate-700 dark:text-slate-300">{t('proyectos.prs', 'Los cambios (PR)')}</h4>
                <ul className="mt-1 space-y-1">
                  {etapa.prs.map(pr => (
                    <li key={pr}>
                      <a href={pr} target="_blank" rel="noopener noreferrer"
                        className="inline-flex min-h-[32px] items-center gap-1 text-xs font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
                        {t('proyectos.prNumero', 'PR #{{n}}', { n: pr.split('/').pop() })} <ExternalLink size={12} aria-hidden />
                        <span className="sr-only">{t('proyectos.seAbreAparte', '(se abre aparte)')}</span>
                      </a>
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {/* Con la key, el formulario vuelve a arrancar de lo guardado cada vez que cambia algo. */}
            {datos?.puede_editar && (
              <Edicion key={`${etapa.id}-${datos.historial[0]?.id ?? 0}`} datos={datos} onGuardado={d => { setDatos(d); onCambio?.() }} />
            )}

            <section aria-labelledby="historial-de-la-etapa">
              <h4 id="historial-de-la-etapa" className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 dark:text-slate-300">
                <History size={14} aria-hidden /> {t('proyectos.historial', 'Lo que pasó')}
              </h4>
              {datos && datos.historial.length === 0 ? (
                <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{t('proyectos.sinHistorial', 'Todavía no hay cambios anotados.')}</p>
              ) : (
                <ol className="mt-1 space-y-2 border-l border-slate-200 pl-3 dark:border-slate-700">
                  {datos?.historial.map(h => (
                    <li key={h.id} className="text-xs">
                      <p className="text-slate-900 dark:text-slate-100">{queCambio(h)}</p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        {fechaCorta(h.cuando).slice(0, 5)} {horaCorta(h.cuando)} · {t('proyectos.loHizo', 'lo hizo {{quien}}', { quien: origen(h) })}
                      </p>
                      {h.motivo && h.campo !== 'creada' && (
                        <p className="mt-0.5 rounded bg-slate-50 px-2 py-1 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {t('proyectos.motivo', 'Por qué: {{motivo}}', { motivo: h.motivo })}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  )
}

function rango(desde: string | null, hasta: string | null, abierto = ''): string {
  if (desde && hasta) return `${ddmm(desde)} → ${ddmm(hasta)}`
  if (desde) return abierto ? `${ddmm(desde)} → ${abierto}` : ddmm(desde)
  if (hasta) return `→ ${ddmm(hasta)}`
  return ''
}

/** El formulario de quien puede editar: estado, fechas estimadas, porcentaje y, al reprogramar, el motivo. */
function Edicion({ datos, onGuardado }: { datos: EtapaConSuHistorial; onGuardado: (d: EtapaConSuHistorial) => void }) {
  const { t } = useTranslation()
  const { estado: estadoDicho } = useTextosDeEtapa()
  const e = datos.etapa
  const [estado, setEstado] = useState<EstadoDeEtapaDelProyecto>(e.estado)
  const [porcentaje, setPorcentaje] = useState(String(e.porcentaje))
  const [inicio, setInicio] = useState(e.inicio_estimado ?? '')
  const [fin, setFin] = useState(e.fin_estimado ?? '')
  const [espera, setEspera] = useState(e.esperando_a ?? '')
  const [motivo, setMotivo] = useState('')
  const [guardando, setGuardando] = useState(false)
  const [aviso, setAviso] = useState<{ ok: boolean; texto: string } | null>(null)

  const cambio: CambioDeEtapa = {}
  if (estado !== e.estado) cambio.estado = estado
  if (porcentaje !== String(e.porcentaje) && porcentaje !== '') cambio.porcentaje = Math.max(0, Math.min(100, Number(porcentaje) || 0))
  if (inicio !== (e.inicio_estimado ?? '')) cambio.inicio_estimado = inicio || null
  if (fin !== (e.fin_estimado ?? '')) cambio.fin_estimado = fin || null
  if (espera.trim() !== (e.esperando_a ?? '')) cambio.esperando_a = espera.trim() || null
  const reprograma = (cambio.inicio_estimado !== undefined && !!e.inicio_estimado) || (cambio.fin_estimado !== undefined && !!e.fin_estimado)
    || (cambio.estado !== undefined && e.estado === 'publicada')
  const hayCambios = Object.keys(cambio).length > 0
  const falta = reprograma && !motivo.trim()

  const guardar = (ev: React.FormEvent) => {
    ev.preventDefault()
    if (!hayCambios || falta) return
    setGuardando(true)
    setAviso(null)
    proyectosApi.cambiarEtapa(e.id, { ...cambio, ...(motivo.trim() ? { motivo: motivo.trim() } : {}) })
      .then(({ data }) => { onGuardado(data); setMotivo(''); setAviso({ ok: true, texto: t('proyectos.guardado', 'Listo: quedó en el historial.') }) })
      .catch(err => setAviso({ ok: false, texto: extractErrorDetail(err, t('proyectos.noSeGuardo', 'No pude guardarlo. Probá de nuevo.')) }))
      .finally(() => setGuardando(false))
  }

  return (
    <form onSubmit={guardar} aria-labelledby="editar-la-etapa" className="space-y-2 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
      <h4 id="editar-la-etapa" className="text-xs font-semibold text-slate-700 dark:text-slate-300">{t('proyectos.editar', 'Actualizar la etapa')}</h4>
      <div className="grid grid-cols-2 gap-2">
        <label className="col-span-2 text-xs text-slate-700 dark:text-slate-300 sm:col-span-1">
          {t('proyectos.campoEstado', 'Estado')}
          <select value={estado} onChange={ev => setEstado(ev.target.value as EstadoDeEtapaDelProyecto)} className={CAMPO}>
            {ESTADOS.map(x => <option key={x} value={x}>{estadoDicho(x)}</option>)}
          </select>
        </label>
        <label className="col-span-2 text-xs text-slate-700 dark:text-slate-300 sm:col-span-1">
          {t('proyectos.campoPorcentaje', 'Avance (%)')}
          <input type="number" min={0} max={100} inputMode="numeric" value={porcentaje} onChange={ev => setPorcentaje(ev.target.value)} className={CAMPO} />
        </label>
        <label className="text-xs text-slate-700 dark:text-slate-300">
          {t('proyectos.campoInicioEstimado', 'Inicio estimado')}
          <input type="date" value={inicio} onChange={ev => setInicio(ev.target.value)} className={CAMPO} />
        </label>
        <label className="text-xs text-slate-700 dark:text-slate-300">
          {t('proyectos.campoFinEstimado', 'Fin estimado')}
          <input type="date" value={fin} onChange={ev => setFin(ev.target.value)} className={CAMPO} />
        </label>
        {estado === 'frenada' && (
          <label className="col-span-2 text-xs text-slate-700 dark:text-slate-300">
            {t('proyectos.campoEspera', 'Qué espera (a quién o qué)')}
            <input type="text" maxLength={200} value={espera} onChange={ev => setEspera(ev.target.value)} className={CAMPO} />
          </label>
        )}
        <label className="col-span-2 text-xs text-slate-700 dark:text-slate-300">
          {reprograma ? t('proyectos.campoMotivoObligatorio', 'Por qué se reprograma (obligatorio)') : t('proyectos.campoMotivo', 'Por qué (opcional)')}
          <textarea rows={2} maxLength={300} value={motivo} onChange={ev => setMotivo(ev.target.value)} aria-invalid={falta || undefined}
            aria-describedby="motivo-ayuda" className={CAMPO} />
        </label>
      </div>
      <p id="motivo-ayuda" className="text-[11px] text-slate-600 dark:text-slate-400">
        {t('proyectos.ayudaMotivo', 'Cambiar una fecha que ya estaba pide el motivo: queda en el historial.')}
      </p>
      {aviso && (
        <p role={aviso.ok ? 'status' : 'alert'} className={`rounded-lg px-2.5 py-2 text-xs ${aviso.ok
          ? 'bg-emerald-50 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200'
          : 'bg-red-50 text-red-800 dark:bg-red-950/40 dark:text-red-300'}`}>{aviso.texto}</p>
      )}
      <button type="submit" disabled={!hayCambios || falta || guardando} className="btn-primary min-h-[40px] w-full justify-center">
        {guardando && <Loader2 size={14} className="animate-spin motion-reduce:animate-none" aria-hidden />}
        {t('proyectos.guardar', 'Guardar')}
      </button>
    </form>
  )
}
