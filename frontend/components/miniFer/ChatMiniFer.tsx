'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { BookHeart, Loader2, RefreshCw, Send, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import RetratoMiniFer from '@/components/miniFer/RetratoMiniFer'
import TarjetaBorrador from '@/components/miniFer/TarjetaBorrador'
import TarjetaResumen from '@/components/miniFer/TarjetaResumen'
import MemoriaMiniFer from '@/components/miniFer/MemoriaMiniFer'
import { RespuestaDelBot } from '@/components/chat/RespuestaDelBot'
import { miniFerApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import {
  FUERA_DE_HORARIO, LO_ESTA_VIENDO, avisoDeEspera, cadaCuantoRevisar, enHorario, horaCorta, itemsVisibles,
  saludoDeMiniFer, textoParaContestar, type BandejaDeMiniFer, type ItemDeMiniFer,
} from '@/lib/miniFer'
import { preguntar } from '@/store/preguntas'

const SUGERENCIAS = ['¿Qué tengo para hoy?', '¿Me llegó algo importante?', 'Ayudame a escribir un correo']
const MAX_MENSAJE = 4000

function Puntitos() {
  return (
    <span className="inline-flex items-center gap-1" aria-hidden>
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current [animation-delay:0ms]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current [animation-delay:150ms]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-current [animation-delay:300ms]" />
    </span>
  )
}

/** Lo que dice Mini Fer: su cara chiquita al lado, el texto (sin links que lleven a otro lado), de dónde lo sacó y la hora. */
function DeMiniFer({ texto, item }: { texto: string; item?: ItemDeMiniFer }) {
  return (
    <div className="flex items-start gap-2">
      <span className="mt-0.5 rounded-lg bg-amber-50 p-0.5 dark:bg-slate-800"><RetratoMiniFer tamano={28} /></span>
      <div className="min-w-0 max-w-[85%]">
        <div className="break-words rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-2.5 text-[15px] leading-relaxed text-slate-800 shadow-sm dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
          <RespuestaDelBot texto={texto} sinLinks />
          {item && item.fuentes.length > 0 && (
            <div className="mt-2 border-t border-slate-100 pt-2 text-sm dark:border-slate-700">
              <p className="font-semibold text-slate-600 dark:text-slate-400">De dónde lo saqué</p>
              <ul className="mt-1 space-y-1">
                {item.fuentes.map(f => (
                  <li key={f.url} className="break-words">
                    <a href={f.url} target="_blank" rel="noopener noreferrer nofollow"
                      className="font-medium text-brand-700 underline decoration-brand-300 underline-offset-2 dark:text-brand-300">
                      {f.titulo}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
        {item?.creado && <p className="mt-1 px-1 text-xs text-slate-500 dark:text-slate-400">{horaCorta(item.creado)}</p>}
      </div>
    </div>
  )
}

/**
 * El chat de Mini Fer, la página entera (/mini-fer): arriba Mini Fer en pixel art, en el medio la conversación con
 * los resúmenes del correo y los borradores («Mandar» o «Cambiar»), y la caja de escribir pegada abajo. Pensada
 * primero para el celular (alto completo, márgenes seguros); en la compu, la misma vista centrada. No lleva a ningún
 * otro lado de la plataforma (Ivan, 30/12/2026).
 *
 * Sin clave API: lo que escribe queda en la bandeja y la rutina de la nube contesta en unos minutos (de lunes a
 * viernes de 8 a 18). Mientras tanto dice «Mini Fer lo está viendo…» y revisa la bandeja cada 30 a 60 segundos.
 */
export default function ChatMiniFer({ nombreCompleto }: { nombreCompleto: string }) {
  const [bandeja, setBandeja] = useState<BandejaDeMiniFer | null>(null)
  const [error, setError] = useState(false)
  const [texto, setTexto] = useState('')
  const [mandando, setMandando] = useState(false)
  const [memoriaAbierta, setMemoriaAbierta] = useState(false)
  const [ahora, setAhora] = useState(() => new Date())
  const finRef = useRef<HTMLDivElement>(null)
  const campoRef = useRef<HTMLTextAreaElement>(null)
  const cuantos = useRef(0)

  const traer = useCallback(() => miniFerApi.bandeja()
    .then(({ data }) => { setBandeja(data); setError(false) })
    .catch(() => setError(true))
    .finally(() => setAhora(new Date())), [])

  useEffect(() => {
    miniFerApi.bandeja()
      .then(({ data }) => { setBandeja(data); setError(false) })
      .catch(() => setError(true))
  }, [])

  // Revisa la bandeja sola: cada 30 segundos si espera algo de la rutina, cada 60 si no; y al volver a la pestaña.
  const items = bandeja?.items ?? []
  const espera = cadaCuantoRevisar(items)
  useEffect(() => {
    const reloj = setInterval(() => { if (document.visibilityState === 'visible') void traer() }, espera)
    const alVolver = () => { if (document.visibilityState === 'visible') void traer() }
    document.addEventListener('visibilitychange', alVolver)
    return () => { clearInterval(reloj); document.removeEventListener('visibilitychange', alVolver) }
  }, [espera, traer])

  const visibles = itemsVisibles(items)
  useEffect(() => {
    if (visibles.length !== cuantos.current) {
      cuantos.current = visibles.length
      finRef.current?.scrollIntoView({ block: 'end' })
    }
  }, [visibles.length])

  function cambiarItem(nuevo: ItemDeMiniFer) {
    setBandeja(b => (b ? { ...b, items: b.items.map(i => (i.id === nuevo.id ? nuevo : i)) } : b))
  }

  async function mandar(mensaje: string) {
    const limpio = mensaje.trim()
    if (!limpio || mandando) return
    setMandando(true)
    try {
      const { data } = await miniFerApi.escribir(limpio.slice(0, MAX_MENSAJE))
      setBandeja(b => (b ? { ...b, items: [...b.items, data] } : b))
      setTexto('')
      setAhora(new Date())
    } catch (err) {
      toast.error(extractErrorDetail(err, 'No se pudo mandar. Probá de nuevo.'))
    } finally {
      setMandando(false)
    }
  }

  async function visto(item: ItemDeMiniFer) {
    try {
      const { data } = await miniFerApi.visto(item.id)
      cambiarItem(data)
    } catch (err) {
      toast.error(extractErrorDetail(err, 'No se pudo. Probá de nuevo.'))
    }
  }

  function contestar(item: ItemDeMiniFer) {
    setTexto(textoParaContestar(item))
    requestAnimationFrame(() => {
      const c = campoRef.current
      if (c) { c.focus(); c.setSelectionRange(c.value.length, c.value.length) }
    })
  }

  async function borrarConversacion() {
    if (!(await preguntar({ texto: '¿Borro la conversación?', detalle: 'Lo que ya aprobaste para mandar se manda igual. Lo que recuerdo de vos no se borra.', si: 'Borrar', peligro: true }))) return
    try {
      await miniFerApi.borrarConversacion()
      await traer()
    } catch (err) {
      toast.error(extractErrorDetail(err, 'No se pudo borrar. Probá de nuevo.'))
    }
  }

  const aviso = avisoDeEspera(items, ahora)
  const atiende = enHorario(ahora)

  return (
    <div className="flex h-[100dvh] flex-col overflow-hidden bg-slate-50 dark:bg-slate-950">
      <header className="shrink-0 border-b border-slate-200 bg-white px-4 pb-3 pt-[max(env(safe-area-inset-top),0.75rem)] dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex w-full max-w-2xl items-center gap-3">
          <div className="rounded-2xl bg-amber-50 px-2 pt-1 dark:bg-slate-800">
            <RetratoMiniFer cuerpo tamano={52} />
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="text-lg font-bold text-slate-900 dark:text-slate-50">Mini Fer</h1>
            <p className="text-sm text-slate-600 dark:text-slate-300">Tu asistente personal</p>
            <p className={`text-xs font-medium ${atiende ? 'text-emerald-700 dark:text-emerald-300' : 'text-slate-500 dark:text-slate-400'}`}>
              {atiende ? 'Mira tu bandeja cada 5 minutos' : FUERA_DE_HORARIO}
            </p>
          </div>
          <button type="button" onClick={() => setMemoriaAbierta(true)} className="boton-icono" aria-label="Qué recuerdo de vos" title="Qué recuerdo de vos">
            <BookHeart size={20} />
          </button>
          {visibles.length > 0 && (
            <button type="button" onClick={borrarConversacion} className="boton-icono" aria-label="Borrar la conversación" title="Borrar la conversación">
              <Trash2 size={18} />
            </button>
          )}
        </div>
      </header>

      <main className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4 py-4" aria-live="polite">
        <div className="mx-auto w-full max-w-2xl space-y-4">
          {bandeja && !bandeja.conCorreo && (
            <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-900/30 dark:text-amber-100">
              Estás probando Mini Fer: te contesta igual, pero el correo es solo de quien la tiene con su Outlook.
            </p>
          )}
          <DeMiniFer texto={saludoDeMiniFer(nombreCompleto)} />

          {!bandeja && !error && (
            <p className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400"><Loader2 className="h-4 w-4 animate-spin" /> Trayendo la conversación…</p>
          )}
          {error && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800 dark:bg-red-900/30 dark:text-red-200">
              No pude traer la conversación.
              <button type="button" onClick={() => void traer()} className="inline-flex items-center gap-1 font-semibold underline"><RefreshCw className="h-3.5 w-3.5" /> Probar de nuevo</button>
            </div>
          )}

          {bandeja && visibles.length === 0 && (
            <div className="flex flex-wrap gap-2 pl-9">
              {SUGERENCIAS.map(s => (
                <button key={s} type="button" onClick={() => void mandar(s)} disabled={mandando}
                  className="rounded-full border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 transition hover:border-brand-400 hover:text-brand-700 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200">
                  {s}
                </button>
              ))}
            </div>
          )}

          {visibles.map(item => {
            if (item.tipo === 'mensaje') {
              return (
                <div key={item.id} className="flex flex-col items-end">
                  <div className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-tr-sm bg-brand-600 px-4 py-2.5 text-[15px] leading-relaxed text-white">
                    {item.texto}
                  </div>
                  {item.creado && <p className="mt-1 px-1 text-xs text-slate-500 dark:text-slate-400">{horaCorta(item.creado)}</p>}
                </div>
              )
            }
            if (item.tipo === 'respuesta') return <DeMiniFer key={item.id} texto={item.texto} item={item} />
            if (item.tipo === 'resumen') return <TarjetaResumen key={item.id} item={item} onContestar={contestar} onVisto={visto} />
            return <TarjetaBorrador key={item.id} item={item} conCorreo={!!bandeja?.conCorreo} onCambio={cambiarItem} />
          })}

          {aviso && (
            <div className="flex items-center gap-2 pl-1 text-sm font-medium text-slate-600 dark:text-slate-300" role="status">
              <span className="rounded-lg bg-amber-50 p-0.5 dark:bg-slate-800"><RetratoMiniFer tamano={24} /></span>
              {aviso}
              {aviso === LO_ESTA_VIENDO && <Puntitos />}
            </div>
          )}
          <div ref={finRef} />
        </div>
      </main>

      <form
        onSubmit={e => { e.preventDefault(); void mandar(texto) }}
        className="shrink-0 border-t border-slate-200 bg-white px-3 pb-[max(env(safe-area-inset-bottom),0.75rem)] pt-2 dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="mx-auto flex w-full max-w-2xl items-end gap-2">
          <label htmlFor="mensaje-a-mini-fer" className="sr-only">Escribile a Mini Fer</label>
          <textarea
            id="mensaje-a-mini-fer"
            ref={campoRef}
            value={texto}
            rows={1}
            maxLength={MAX_MENSAJE}
            onChange={e => setTexto(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void mandar(texto) } }}
            placeholder="Escribile a Mini Fer…"
            className="max-h-40 min-h-[2.75rem] min-w-0 flex-1 resize-none rounded-xl border border-slate-300 bg-slate-50 px-4 py-2.5 text-base text-slate-900 placeholder:text-slate-500 focus:border-brand-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-400 dark:focus:bg-slate-900"
            style={{ fieldSizing: 'content' } as React.CSSProperties}
          />
          <button type="submit" disabled={!texto.trim() || mandando} aria-label="Mandar"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:opacity-40">
            {mandando ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
          </button>
        </div>
      </form>

      {memoriaAbierta && <MemoriaMiniFer onCerrar={() => setMemoriaAbierta(false)} />}
    </div>
  )
}
