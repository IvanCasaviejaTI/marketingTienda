'use client'

import { useId, useState } from 'react'
import { Mic, MicOff, Settings2, ShieldQuestion, Square, Trash2, Volume2, VolumeX, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { EstadoClara } from '@/lib/clara/estado'
import type { VozDisponible } from './useVozDeClara'

/**
 * Los controles de Clara: el botón grande (hablarle, dejar de escuchar,
 * cancelar, callar), la voz sí o no, los ajustes y qué pasa con lo que se
 * dice. Botones de 44 px o más, con su nombre y el estado del micrófono dicho
 * con palabras (no solo con el color).
 *
 * El botón grande no es de alternancia (sin aria-pressed): su nombre dice lo
 * que hace ahora («Hablar con Clara», «Dejar de escuchar»…). Si cambiaran el
 * nombre y el estado a la vez, el lector de pantalla diría «Dejar de
 * escuchar, presionado», que se contradice. Si está escuchando lo dice el
 * estado de la página (role="status").
 */
export default function ControlesDeClara({
  estado,
  preparandoOido = false,
  vozApagada,
  vozDisponible,
  onAlternarVoz,
  onBotonGrande,
  bloqueada,
  onDesbloquear,
  escucharAlEntrar,
  onEscucharAlEntrar,
  voces,
  vozDelServidor = false,
  servicioDeVoz = false,
  quienEscucha = 'navegador',
  busquedaWeb = false,
  vozElegida,
  onElegirVoz,
  onProbarVoz,
  puedeProbarVoz,
  onBorrar,
}: {
  estado: EstadoClara
  /** Escuchando, pero el oído local todavía se prepara (baja el modelo): el micrófono no está prendido. */
  preparandoOido?: boolean
  vozApagada: boolean
  /** false si el navegador no tiene voces en castellano. */
  vozDisponible: boolean | null
  onAlternarVoz: () => void
  onBotonGrande: () => void
  bloqueada: boolean
  onDesbloquear: () => void
  escucharAlEntrar: boolean
  onEscucharAlEntrar: (si: boolean) => void
  voces: VozDisponible[]
  /** Habla con la voz realista del servidor (no se elige: es la de Clara). */
  vozDelServidor?: boolean
  /** Si el servidor tiene la voz de Azure (lo dice «¿Qué pasa con lo que digo?»). */
  servicioDeVoz?: boolean
  /**
   * Quién pasa a texto lo que se dice: el navegador (Chrome, Edge, Safari); en
   * Firefox o donde el del navegador no anda, el servidor (Azure) si lo tiene
   * y, si no, la misma computadora con Whisper (el oído local).
   */
  quienEscucha?: 'navegador' | 'servidor' | 'local'
  /** Si puede buscar en internet (lo dice el servidor). */
  busquedaWeb?: boolean
  vozElegida: VozDisponible | null
  onElegirVoz: (uri: string | null) => void
  onProbarVoz: () => void
  puedeProbarVoz: boolean
  onBorrar: () => void
}) {
  const { t } = useTranslation()
  const [verAjustes, setVerAjustes] = useState(false)
  const [verPrivacidad, setVerPrivacidad] = useState(false)
  const idAjustes = useId()
  const idPrivacidad = useId()
  const idVoz = useId()

  const boton = (() => {
    switch (estado) {
      case 'escuchando':
        return { texto: t('clara.dejarDeEscuchar', 'Dejar de escuchar'), Icono: MicOff }
      case 'pensando':
        return { texto: t('clara.cancelar', 'Cancelar'), Icono: X }
      case 'hablando':
        return { texto: t('clara.callar', 'Callar'), Icono: Square }
      default:
        return { texto: t('clara.hablar', 'Hablar con Clara'), Icono: Mic }
    }
  })()
  const sinBoton = estado === 'sin_oido'
  const descansando = estado === 'descansando'
  // El rojo y el anillo que late, solo con el micrófono prendido (no mientras se prepara el oído).
  const escuchando = estado === 'escuchando' && !preparandoOido

  return (
    <div className="flex w-full max-w-md flex-col items-center gap-3">
      {bloqueada && (
        <button type="button" onClick={onDesbloquear} className="btn-primary min-h-[44px]">
          <Volume2 size={16} aria-hidden /> {t('clara.tocaParaEscucharla', 'Tocá para escucharla')}
        </button>
      )}

      {!sinBoton && (
        <div className="flex flex-col items-center gap-1.5">
          <button
            type="button"
            onClick={onBotonGrande}
            disabled={descansando}
            aria-label={boton.texto}
            className={`relative flex h-16 w-16 items-center justify-center rounded-full text-white shadow-card transition active:scale-95 disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-500/40 ${
              escuchando ? 'bg-red-600 hover:bg-red-700' : 'bg-brand-600 hover:bg-brand-700'
            }`}
          >
            {/* El anillo que late mientras escucha (sin movimiento reducido). */}
            {escuchando && (
              <span aria-hidden className="absolute inset-0 rounded-full ring-4 ring-red-400/60 animate-ping motion-reduce:animate-none" />
            )}
            <boton.Icono size={26} aria-hidden />
          </button>
          <span aria-hidden className="text-sm font-semibold text-slate-800 dark:text-slate-100">{boton.texto}</span>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-center gap-2">
        {vozDisponible !== false && (
          <button
            type="button"
            onClick={onAlternarVoz}
            aria-pressed={!vozApagada}
            className="btn-secondary min-h-[44px]"
          >
            {vozApagada ? <VolumeX size={16} aria-hidden /> : <Volume2 size={16} aria-hidden />}
            {vozApagada ? t('clara.vozNo', 'Voz apagada') : t('clara.vozSi', 'Voz prendida')}
          </button>
        )}
        <button
          type="button"
          onClick={() => setVerAjustes(v => !v)}
          aria-expanded={verAjustes}
          aria-controls={idAjustes}
          className="btn-secondary min-h-[44px]"
        >
          <Settings2 size={16} aria-hidden /> {t('clara.ajustes', 'Ajustes')}
        </button>
        <button
          type="button"
          onClick={() => setVerPrivacidad(v => !v)}
          aria-expanded={verPrivacidad}
          aria-controls={idPrivacidad}
          className="btn-ghost min-h-[44px]"
        >
          <ShieldQuestion size={16} aria-hidden /> {t('clara.privacidadBoton', '¿Qué pasa con lo que digo?')}
        </button>
      </div>

      {verAjustes && (
        <div id={idAjustes} className="card w-full space-y-3 p-4 text-sm">
          <label className="flex min-h-[44px] cursor-pointer items-center gap-3">
            <input
              type="checkbox"
              checked={escucharAlEntrar}
              onChange={e => onEscucharAlEntrar(e.target.checked)}
              className="h-5 w-5 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
            />
            <span className="text-slate-800 dark:text-slate-200">{t('clara.escucharAlEntrar', 'Empezar a escuchar al entrar')}</span>
          </label>
          {vozDelServidor && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-slate-700 dark:text-slate-300">
                {t('clara.vozDelServidor', 'Voz: la de Clara, realista, de Uruguay.')}
              </p>
              <button type="button" onClick={onProbarVoz} disabled={!puedeProbarVoz} className="btn-secondary min-h-[44px] shrink-0">
                <Volume2 size={16} aria-hidden /> {t('clara.probarVoz', 'Probar la voz')}
              </button>
            </div>
          )}
          {!vozDelServidor && voces.length > 0 && (
            <div>
              <label htmlFor={idVoz} className="etiqueta-campo">{t('clara.voz', 'Voz')}</label>
              <div className="flex gap-2">
                <select
                  id={idVoz}
                  value={vozElegida?.uri ?? ''}
                  onChange={e => onElegirVoz(e.target.value || null)}
                  className="campo min-w-0 flex-1"
                >
                  {voces.map(v => (
                    <option key={v.uri} value={v.uri}>{v.nombre} ({v.idioma})</option>
                  ))}
                </select>
                <button type="button" onClick={onProbarVoz} disabled={!puedeProbarVoz} className="btn-secondary min-h-[44px] shrink-0">
                  <Volume2 size={16} aria-hidden /> {t('clara.probarVoz', 'Probar la voz')}
                </button>
              </div>
            </div>
          )}
          <button type="button" onClick={onBorrar} className="btn-ghost min-h-[44px] text-red-700 dark:text-red-400">
            <Trash2 size={16} aria-hidden /> {t('clara.borrar', 'Borrar la conversación')}
          </button>
        </div>
      )}

      {verPrivacidad && (
        <p id={idPrivacidad} className="card w-full p-4 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {t('clara.privacidadIa', 'Soy una inteligencia artificial: no una persona.')}{' '}
          {/* Quién pasa a texto lo que se dice: el servidor (y Azure), la computadora (el oído local) o el navegador. */}
          {quienEscucha === 'servidor'
            ? t('clara.privacidadOidoServidor', 'Te escucho solo con esta pantalla abierta y cuando ves el punto rojo. El audio de lo que decís va a Core Tienda, que se lo pasa al servicio de voz de Microsoft (Azure) para pasarlo a texto, y con ese texto te contesto con la misma IA que Don Tino. No guardamos el audio ni la conversación: se borra al cerrar la pestaña.')
            : quienEscucha === 'local'
              ? t('clara.privacidadOidoLocal', 'Te escucho solo con esta pantalla abierta y cuando ves el punto rojo. En este navegador tu voz se pasa a texto en tu propia computadora (con Whisper, un modelo abierto que bajé una sola vez) y el audio no sale de ella. A Core Tienda llega solo el texto, que usa la misma IA que Don Tino para contestarte. No guardamos la conversación: se borra al cerrar la pestaña.')
              : t('clara.privacidad', 'Te escucho solo con esta pantalla abierta y cuando ves el punto rojo. Lo que decís lo pasa a texto tu navegador (en Chrome lo procesa Google; en Edge, Microsoft; en Safari, Apple), y a Core Tienda llega solo el texto, que usa la misma IA que Don Tino para contestarte. No guardamos el audio ni la conversación: se borra al cerrar la pestaña.')}
          {servicioDeVoz && (
            <>{' '}{t('clara.privacidadServidor', 'Mi voz la arma el servicio de voz de Microsoft (Azure) con el texto de mi respuesta. Tampoco se guarda.')}</>
          )}
          {busquedaWeb && (
            <>{' '}{t('clara.privacidadBusqueda', 'Si hace falta un dato de hoy, lo busco en internet y te digo de dónde lo saqué.')}</>
          )}
        </p>
      )}
    </div>
  )
}
