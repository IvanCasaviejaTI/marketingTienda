'use client'

import { useState } from 'react'
import { Check, Copy, Loader2, Paperclip, PenLine, Send } from 'lucide-react'
import { toast } from 'sonner'
import { miniFerApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { correoValido, estadoDelBorrador, seDecide, separarCorreos, type ItemDeMiniFer } from '@/lib/miniFer'

const TONOS = {
  espera: 'text-amber-800 bg-amber-50 dark:text-amber-200 dark:bg-amber-900/30',
  listo: 'text-emerald-800 bg-emerald-50 dark:text-emerald-200 dark:bg-emerald-900/30',
  error: 'text-red-800 bg-red-50 dark:text-red-200 dark:bg-red-900/30',
  neutro: 'text-slate-700 bg-slate-100 dark:text-slate-200 dark:bg-slate-800',
} as const

/**
 * Un borrador que preparó Mini Fer, adentro del chat: a quién, el asunto y el texto, con «Mandar» o «Cambiar». Nada
 * sale sin su OK: «Mandar» pide confirmarlo ahí mismo (y ofrece dejarlo en sus Borradores de Outlook). La rutina lo
 * manda en su próxima vuelta y la tarjeta pasa a «Mandado» con la hora. Si no se pudo, el texto queda para copiar.
 */
export default function TarjetaBorrador({ item, conCorreo, onCambio }: {
  item: ItemDeMiniFer
  conCorreo: boolean
  onCambio: (nuevo: ItemDeMiniFer) => void
}) {
  const [confirmando, setConfirmando] = useState(false)
  const [editando, setEditando] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [para, setPara] = useState(item.para.join(', '))
  const [cc, setCc] = useState(item.cc.join(', '))
  const [asunto, setAsunto] = useState(item.asunto)
  const [texto, setTexto] = useState(item.texto)
  const [copiado, setCopiado] = useState(false)
  const estado = estadoDelBorrador(item)
  const decide = seDecide(item)

  async function hacer(accion: () => Promise<{ data: ItemDeMiniFer }>, ok?: string) {
    setOcupado(true)
    try {
      const { data } = await accion()
      onCambio(data)
      if (ok) toast.success(ok)
      return true
    } catch (err) {
      toast.error(extractErrorDetail(err, 'No se pudo. Probá de nuevo.'))
      return false
    } finally {
      setOcupado(false)
    }
  }

  async function guardar() {
    const listaPara = separarCorreos(para)
    const listaCc = separarCorreos(cc)
    const mala = [...listaPara, ...listaCc].find(c => !correoValido(c))
    if (mala) {
      toast.error(`«${mala}» no es una dirección de correo.`)
      return
    }
    if (!texto.trim()) {
      toast.error('El borrador quedó vacío.')
      return
    }
    const listo = await hacer(() => miniFerApi.cambiar(item.id, { para: listaPara, cc: listaCc, asunto, texto }), 'Borrador cambiado')
    if (listo) setEditando(false)
  }

  async function copiar() {
    try {
      await navigator.clipboard.writeText(item.texto)
      setCopiado(true)
      setTimeout(() => setCopiado(false), 2000)
    } catch {
      toast.error('No se pudo copiar. Seleccioná el texto y copialo a mano.')
    }
  }

  const campo = 'w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-base text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100'

  return (
    <article className="w-full rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-700 dark:bg-slate-900" aria-label="Borrador de correo">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">Borrador de correo</span>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${TONOS[estado.tono]}`}>{estado.texto}</span>
      </div>

      {editando ? (
        <div className="space-y-2">
          <label className="block text-sm text-slate-700 dark:text-slate-300">Para
            <input className={campo} value={para} onChange={e => setPara(e.target.value)} inputMode="email" autoComplete="off" />
          </label>
          <label className="block text-sm text-slate-700 dark:text-slate-300">CC
            <input className={campo} value={cc} onChange={e => setCc(e.target.value)} inputMode="email" autoComplete="off" />
          </label>
          <label className="block text-sm text-slate-700 dark:text-slate-300">Asunto
            <input className={campo} value={asunto} onChange={e => setAsunto(e.target.value)} />
          </label>
          <label className="block text-sm text-slate-700 dark:text-slate-300">Texto
            <textarea className={`${campo} min-h-[9rem]`} value={texto} onChange={e => setTexto(e.target.value)} />
          </label>
          <div className="flex flex-wrap gap-2 pt-1">
            <button type="button" className="btn-primary" disabled={ocupado} onClick={guardar}>
              {ocupado ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />} Guardar
            </button>
            <button type="button" className="btn-secondary" disabled={ocupado} onClick={() => setEditando(false)}>Cancelar</button>
          </div>
        </div>
      ) : (
        <>
          <dl className="space-y-0.5 text-sm text-slate-700 dark:text-slate-300">
            {item.para.length > 0 && <div className="break-words"><dt className="inline font-medium">Para: </dt><dd className="inline">{item.para.join(', ')}</dd></div>}
            {item.para.length === 0 && item.correoId && <div><dt className="inline font-medium">Para: </dt><dd className="inline">responde en el mismo hilo{item.aTodos ? ', a todos' : ''}</dd></div>}
            {item.cc.length > 0 && <div className="break-words"><dt className="inline font-medium">CC: </dt><dd className="inline">{item.cc.join(', ')}</dd></div>}
            {item.asunto && <div className="break-words"><dt className="inline font-medium">Asunto: </dt><dd className="inline">{item.asunto}</dd></div>}
            {item.aTodos && item.para.length > 0 && <div className="text-xs text-slate-500 dark:text-slate-400">Responde a todos los del hilo.</div>}
          </dl>
          {item.texto && (
            <p className="mt-2 whitespace-pre-wrap break-words rounded-xl bg-slate-50 p-3 text-[15px] leading-relaxed text-slate-800 dark:bg-slate-800/60 dark:text-slate-200">
              {item.texto}
            </p>
          )}
          {item.adjuntos && (
            <p className="mt-2 flex items-start gap-1.5 text-sm text-slate-700 dark:text-slate-300">
              <Paperclip className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> Lleva adjunto: {item.adjuntos}. Te lo dejo en tus Borradores para que lo adjuntes.
            </p>
          )}

          {decide && conCorreo && !confirmando && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className="btn-primary" disabled={ocupado} onClick={() => setConfirmando(true)}>
                <Send className="h-4 w-4" /> Mandar
              </button>
              <button type="button" className="btn-secondary" disabled={ocupado} onClick={() => setEditando(true)}>
                <PenLine className="h-4 w-4" /> Cambiar
              </button>
              <button type="button" className="px-2 text-sm font-medium text-slate-600 underline-offset-2 hover:underline dark:text-slate-300"
                disabled={ocupado} onClick={() => hacer(() => miniFerApi.decidir(item.id, 'descartar'), 'Borrador descartado')}>
                Descartar
              </button>
            </div>
          )}

          {decide && conCorreo && confirmando && (
            <div className="mt-3 rounded-xl border border-brand-200 bg-brand-50 p-3 dark:border-brand-500/40 dark:bg-brand-900/20">
              <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                ¿Lo mando desde tu Outlook{item.para.length ? ` a ${item.para.join(', ')}` : ''}?
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button type="button" className="btn-primary" disabled={ocupado}
                  onClick={() => hacer(() => miniFerApi.decidir(item.id, 'mandar', true), 'Listo: Mini Fer lo manda en unos minutos').then(() => setConfirmando(false))}>
                  {ocupado ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Sí, mandar
                </button>
                <button type="button" className="btn-secondary" disabled={ocupado}
                  onClick={() => hacer(() => miniFerApi.decidir(item.id, 'borrador'), 'Lo deja en tus Borradores de Outlook').then(() => setConfirmando(false))}>
                  Mejor dejalo en Borradores
                </button>
                <button type="button" className="px-2 text-sm font-medium text-slate-600 dark:text-slate-300" disabled={ocupado} onClick={() => setConfirmando(false)}>
                  Cancelar
                </button>
              </div>
            </div>
          )}

          {item.estado === 'fallo' && item.texto && (
            <button type="button" onClick={copiar} className="mt-2 flex items-center gap-1.5 text-sm font-medium text-slate-700 hover:underline dark:text-slate-200">
              {copiado ? <Check className="h-4 w-4 text-emerald-600" /> : <Copy className="h-4 w-4" />} {copiado ? 'Copiado' : 'Copiar el texto'}
            </button>
          )}
        </>
      )}
    </article>
  )
}
