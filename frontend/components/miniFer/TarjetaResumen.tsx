'use client'

import { Check, Mail, Reply } from 'lucide-react'
import { horaCorta, nombreDe, type ItemDeMiniFer } from '@/lib/miniFer'

const IMPORTANCIA: Record<string, { texto: string; clase: string }> = {
  alta: { texto: 'Importante', clase: 'bg-red-50 text-red-800 dark:bg-red-900/30 dark:text-red-200' },
  media: { texto: 'Para mirar', clase: 'bg-amber-50 text-amber-800 dark:bg-amber-900/30 dark:text-amber-200' },
  baja: { texto: 'Sin apuro', clase: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200' },
}

/**
 * El resumen de un correo nuevo que le llegó, adentro del chat (lo deja la rutina de Mini Fer con el conector de
 * Microsoft 365): de quién, el asunto y qué pide. «Contestale» le deja escrito el pedido en la caja; «Listo» lo da por
 * leído. Es un resumen: el correo entero está en su Outlook.
 */
export default function TarjetaResumen({ item, onContestar, onVisto }: {
  item: ItemDeMiniFer
  onContestar: (item: ItemDeMiniFer) => void
  onVisto: (item: ItemDeMiniFer) => void
}) {
  const imp = IMPORTANCIA[item.importancia] ?? IMPORTANCIA.media
  const visto = item.estado === 'visto'
  return (
    <article className={`w-full rounded-2xl border p-4 shadow-sm ${visto
      ? 'border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-900/60'
      : 'border-brand-200 bg-white dark:border-brand-500/40 dark:bg-slate-900'}`} aria-label="Resumen de un correo">
      <div className="mb-1.5 flex flex-wrap items-center gap-2">
        <Mail className="h-4 w-4 text-brand-600 dark:text-brand-300" aria-hidden />
        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">Correo de {nombreDe(item.de) || 'alguien'}</span>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${imp.clase}`}>{imp.texto}</span>
        {item.recibido && <span className="text-xs text-slate-500 dark:text-slate-400">{horaCorta(item.recibido)}</span>}
      </div>
      {item.asunto && <p className="break-words text-sm font-medium text-slate-800 dark:text-slate-200">{item.asunto}</p>}
      <p className="mt-1 whitespace-pre-wrap break-words text-[15px] leading-relaxed text-slate-700 dark:text-slate-300">{item.texto}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="btn-secondary" onClick={() => onContestar(item)}>
          <Reply className="h-4 w-4" /> Contestale
        </button>
        {!visto && (
          <button type="button" className="px-2 text-sm font-medium text-slate-600 hover:underline dark:text-slate-300" onClick={() => onVisto(item)}>
            <span className="inline-flex items-center gap-1"><Check className="h-4 w-4" /> Listo</span>
          </button>
        )}
      </div>
    </article>
  )
}
