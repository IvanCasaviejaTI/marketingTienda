'use client'

import { useEffect, useRef, useState, type RefObject } from 'react'
import { Check, ChevronDown, Copy, ExternalLink, Mic, Send } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { bloquesDeTexto, sinMarkdown } from '@/lib/clara/frases'
import { MAX_MENSAJE, type FuenteClara, type MensajeClara } from '@/lib/clara/eventos'

/** Un bloque para copiar (una fórmula, un mail, una traducción): aparte, en letra fija y con «Copiar». */
function BloqueParaCopiar({ texto }: { texto: string }) {
  const { t } = useTranslation()
  const [copiado, setCopiado] = useState(false)
  const copiar = () => {
    navigator.clipboard?.writeText(texto)
      .then(() => {
        setCopiado(true)
        setTimeout(() => setCopiado(false), 2000)
      })
      .catch(() => {})
  }
  return (
    <div className="my-2 overflow-hidden rounded-xl border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-950">
      <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words px-3 py-2 font-mono text-[13px] text-slate-800 dark:text-slate-200">{texto}</pre>
      <div className="flex justify-end border-t border-slate-200 px-1 py-1 dark:border-slate-700">
        <button type="button" onClick={copiar} className="btn-ghost min-h-[36px] text-xs">
          {copiado ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
          {copiado ? t('clara.copiado', 'Copiado') : t('clara.copiar', 'Copiar')}
        </button>
      </div>
    </div>
  )
}

/** Las páginas que citó Clara cuando buscó en internet. */
function Fuentes({ fuentes }: { fuentes: FuenteClara[] }) {
  const { t } = useTranslation()
  return (
    <div className="mt-2 border-t border-slate-200 pt-2 text-xs dark:border-slate-700">
      <p className="font-semibold text-slate-600 dark:text-slate-400">{t('clara.fuentes', 'De dónde lo saqué')}</p>
      <ul className="mt-1 space-y-1">
        {fuentes.map(f => (
          <li key={f.url}>
            <a
              href={f.url}
              target="_blank"
              rel="noopener noreferrer nofollow"
              className="inline-flex items-start gap-1 text-brand-700 underline underline-offset-2 hover:text-brand-800 dark:text-brand-300"
            >
              <ExternalLink size={12} className="mt-0.5 shrink-0" aria-hidden />
              <span className="break-words">{f.titulo}</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  )
}

/**
 * La conversación con Clara, escrita, y el campo para escribirle. Todo lo que
 * dice Clara está acá (también el saludo y los errores), para quien no la
 * escucha o no oye bien: es un `role="log"` que el lector de pantalla lee de a
 * un mensaje entero (el que está llegando va con aria-busy hasta el final).
 *
 * En el celular la lista se pliega («Ver la conversación (N)») y queda a la
 * vista solo el campo. Plegada se oculta solo a la vista (sr-only), no con
 * display:none: así sigue en el árbol de accesibilidad y el lector de
 * pantalla anuncia cada respuesta también en el celular.
 */
export default function ConversacionDeClara({
  mensajes,
  onEnviar,
  puedeEnviar,
  vacia,
  nota,
  campoRef,
}: {
  mensajes: MensajeClara[]
  onEnviar: (texto: string) => void
  /** Si se puede mandar algo ahora (no mientras piensa, ni si está descansando). */
  puedeEnviar: boolean
  /** Lo que dice la conversación vacía (depende de lo que se puede hacer ahora). */
  vacia: string
  /** Una nota fija arriba (el entorno de pruebas). */
  nota?: string | null
  campoRef?: RefObject<HTMLInputElement>
}) {
  const { t } = useTranslation()
  const [texto, setTexto] = useState('')
  const [abierta, setAbierta] = useState(false)
  const finRef = useRef<HTMLLIElement>(null)

  useEffect(() => {
    // Plegada en el celular no se ve: no se mueve la página para mostrarla.
    if (!abierta && !window.matchMedia('(min-width: 768px)').matches) return
    finRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [mensajes, abierta])

  function mandar() {
    const limpio = texto.trim()
    if (!limpio || !puedeEnviar) return
    setTexto('')
    onEnviar(limpio)
  }

  return (
    <section
      aria-label={t('clara.conversacion', 'La conversación')}
      className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-white/10 dark:bg-navy-900 md:max-h-[min(78vh,44rem)]"
    >
      <div className="flex items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t('clara.conversacion', 'La conversación')}</h2>
        {/* En el celular, la lista se abre y se cierra. */}
        <button
          type="button"
          onClick={() => setAbierta(a => !a)}
          aria-expanded={abierta}
          className="btn-ghost min-h-[44px] md:hidden"
        >
          {abierta
            ? t('clara.ocultarConversacion', 'Ocultar')
            : t('clara.verConversacion', 'Ver la conversación ({{n}})', { n: mensajes.length })}
          <ChevronDown size={16} className={`transition-transform ${abierta ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </div>

      {nota && (
        <p className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-300">
          {nota}
        </p>
      )}

      <ol
        role="log"
        aria-live="polite"
        aria-label={t('clara.conversacion', 'La conversación')}
        className={`${abierta ? '' : 'max-md:sr-only max-md:min-h-0'} flex min-h-[8rem] flex-1 flex-col gap-3 overflow-y-auto bg-white px-4 py-4 dark:bg-navy-900`}
      >
        {mensajes.length === 0 && (
          <li className="text-sm text-slate-600 dark:text-slate-400">{vacia}</li>
        )}
        {mensajes.map(m => {
          const deClara = m.rol === 'clara'
          const llegando = m.estado === 'llegando'
          return (
            <li key={m.id} className={`flex ${deClara ? 'justify-start' : 'justify-end'}`}>
              <div className={`flex max-w-[85%] min-w-0 flex-col ${deClara ? 'items-start' : 'items-end'}`}>
                <p className="mb-0.5 px-1 text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                  {deClara ? 'Clara' : t('clara.vos', 'Vos')}
                  {!deClara && m.porVoz && (
                    <span className="ml-1 inline-flex items-center gap-0.5 font-normal">
                      <Mic size={11} aria-hidden /> {t('clara.dichoConLaVoz', 'con la voz')}
                    </span>
                  )}
                </p>
                <div
                  lang={deClara ? 'es' : undefined}
                  aria-busy={llegando || undefined}
                  className={`max-w-full whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                    deClara
                      ? 'rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                      : 'rounded-xl rounded-tr-sm bg-brand-600 text-white'
                  }`}
                >
                  {deClara
                    ? bloquesDeTexto(m.texto).map((b, i) => (b.tipo === 'codigo'
                      ? <BloqueParaCopiar key={i} texto={b.texto} />
                      : <span key={i}>{sinMarkdown(b.texto)}</span>))
                    : m.texto}
                  {llegando && !m.texto && (
                    <>
                      {/* Un aria-label en un span sin rol no lo lee nadie: va como texto. */}
                      <span className="sr-only">{t('clara.escribiendo', 'Clara está contestando')}</span>
                      <span aria-hidden className="inline-flex gap-1">
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 motion-reduce:animate-none" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:150ms] motion-reduce:animate-none" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:300ms] motion-reduce:animate-none" />
                      </span>
                    </>
                  )}
                  {m.estado === 'cortado' && (
                    <span className="ml-1 text-xs italic text-slate-500 dark:text-slate-400">
                      {t('clara.cortada', '(se cortó acá)')}
                    </span>
                  )}
                  {deClara && m.fuentes && m.fuentes.length > 0 && <Fuentes fuentes={m.fuentes} />}
                </div>
              </div>
            </li>
          )
        })}
        <li ref={finRef} aria-hidden className="h-px" />
      </ol>

      <form
        onSubmit={e => { e.preventDefault(); mandar() }}
        className="flex gap-2 border-t border-slate-200 px-3 py-3 dark:border-slate-700"
      >
        <input
          ref={campoRef}
          value={texto}
          onChange={e => setTexto(e.target.value)}
          maxLength={MAX_MENSAJE}
          placeholder={t('clara.escribile', 'Escribile a Clara…')}
          aria-label={t('clara.escribile', 'Escribile a Clara…')}
          className="campo min-w-0 flex-1"
        />
        <button
          type="submit"
          disabled={!texto.trim() || !puedeEnviar}
          aria-label={t('clara.enviar', 'Enviar')}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:opacity-40 sm:h-10 sm:w-10"
        >
          <Send size={16} aria-hidden />
        </button>
      </form>
    </section>
  )
}
