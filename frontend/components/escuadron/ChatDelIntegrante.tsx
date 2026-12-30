'use client'

import { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { AlertTriangle, BookOpen, Check, Copy, ExternalLink, FolderOpen, Send, Square, Trash2, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import RetratoPixel from '@/components/escuadron/RetratoPixel'
import type { IntegranteEnLaOficina } from '@/lib/api'
import { abreLaBiblioteca, abreLaSalud, enlaceInterno, horaCorta } from '@/lib/escuadron/archivo'
import { MAX_MENSAJE, bloquesDeTexto, sinMarkdown, type Fuente, type Mensaje } from '@/lib/escuadron/chat'

/** Un bloque para copiar (una fórmula, un mail armado): aparte, en letra fija y con «Copiar». */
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
    <div className="my-2 overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-950">
      <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words px-3 py-2 font-mono text-[13px] text-slate-800 dark:text-slate-200">{texto}</pre>
      <div className="flex justify-end border-t border-slate-200 px-1 py-1 dark:border-slate-700">
        <button type="button" onClick={copiar} className="btn-ghost min-h-[36px] text-xs">
          {copiado ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
          {copiado ? t('escuadron.copiado', 'Copiado') : t('escuadron.copiar', 'Copiar')}
        </button>
      </div>
    </div>
  )
}

/** Las páginas que citó cuando buscó en internet. */
function Fuentes({ fuentes }: { fuentes: Fuente[] }) {
  const { t } = useTranslation()
  return (
    <div className="mt-2 border-t border-slate-200 pt-2 text-xs dark:border-slate-700">
      <p className="font-semibold text-slate-600 dark:text-slate-400">{t('escuadron.fuentes', 'De dónde lo saqué')}</p>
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
 * La ventana de la conversación con un integrante (14/12/2026): en la
 * notebook, abajo a la derecha; en el teléfono, una hoja casi de pantalla
 * entera (como la de Don Tino). Se cierra con la X o con Escape y el foco
 * vuelve a donde estaba (lo resuelve la página).
 *
 * Todo lo que dice está acá, también el saludo y los errores: es un
 * `role="log"` que el lector de pantalla lee de a un mensaje entero (el que
 * está llegando va con aria-busy hasta el final).
 */
export default function ChatDelIntegrante({
  integrante,
  mensajes,
  enviando,
  puedeEnviar,
  aviso,
  nota,
  onEnviar,
  onParar,
  onBorrar,
  onCerrar,
  onCartelLeido,
  onAbrirSalud,
  onAbrirBiblioteca,
}: {
  integrante: IntegranteEnLaOficina
  mensajes: Mensaje[]
  /** Hay una respuesta llegando de este integrante. */
  enviando: boolean
  /** Si se le puede escribir ahora (el chat prendido y nada en curso con otro). */
  puedeEnviar: boolean
  /** Por qué no se le puede escribir (el chat apagado), si es el caso. */
  aviso?: string | null
  /** Una nota fija arriba (el entorno de pruebas). */
  nota?: string | null
  onEnviar: (texto: string) => void
  onParar: () => void
  onBorrar: () => void
  onCerrar: () => void
  /** «Ya lo leí» del cartel rojo (29/12/2026): solo si quien mira lo puede sacar (puedeSacarElCartel). */
  onCartelLeido?: () => Promise<void>
  /** Si lo que dejó es la salud de la plataforma (/escuadron#salud), la abre en su ventana, arriba del chat. */
  onAbrirSalud?: () => void
  /** Su biblioteca (30/12/2026, «El Escuadrón que aprende»): lo que estudió, con de dónde salió. También la abre
   *  «Estudié: …» en su escritorio (/escuadron?biblioteca=<clave>). */
  onAbrirBiblioteca?: () => void
}) {
  const { t } = useTranslation()
  const [texto, setTexto] = useState('')
  const [sacando, setSacando] = useState(false)
  const campoRef = useRef<HTMLInputElement>(null)
  const finRef = useRef<HTMLLIElement>(null)

  // Al abrir (o al cambiar de integrante), el foco al campo.
  useEffect(() => {
    campoRef.current?.focus()
  }, [integrante.clave])

  useEffect(() => {
    finRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [mensajes])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCerrar()
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  function mandar() {
    const limpio = texto.trim()
    if (!limpio || !puedeEnviar) return
    setTexto('')
    onEnviar(limpio)
  }

  const nombre = integrante.nombre
  const estadoDicho = {
    trabajando: t('escuadron.trabajando', 'Trabajando'),
    buscando: t('escuadron.buscando', 'Investigando por su cuenta'),
    atento: t('escuadron.atento', 'Pendiente del correo'),
    descansando: t('escuadron.descansando', 'Descansando'),
  }[integrante.estado] ?? t('escuadron.descansando', 'Descansando')

  return (
    <div
      role="dialog"
      aria-modal="false"
      aria-label={t('escuadron.chatCon', 'Conversación con {{nombre}}', { nombre })}
      className="fixed inset-x-0 bottom-0 top-[6vh] z-[36] flex flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl animate-fade-in dark:border-slate-700 dark:bg-slate-900 md:inset-x-auto md:bottom-5 md:right-5 md:top-auto md:h-[min(38rem,calc(100vh-7rem))] md:w-[26rem] md:rounded-2xl md:pb-0"
    >
      <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <RetratoPixel clave={integrante.clave} tamano={40} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{nombre}</p>
          <p className="truncate text-xs text-slate-600 dark:text-slate-400">
            {integrante.oficio} · {estadoDicho}
          </p>
        </div>
        {onAbrirBiblioteca && (
          <button
            type="button"
            onClick={onAbrirBiblioteca}
            aria-haspopup="dialog"
            aria-label={t('escuadron.loQueEstudio', 'Lo que estudió {{nombre}}', { nombre })}
            title={t('escuadron.loQueEstudio', 'Lo que estudió {{nombre}}', { nombre })}
            className="boton-icono"
          >
            <BookOpen size={16} aria-hidden />
          </button>
        )}
        <button
          type="button"
          onClick={onBorrar}
          disabled={!mensajes.some(m => m.rol === 'persona')}
          aria-label={t('escuadron.borrar', 'Borrar la conversación')}
          title={t('escuadron.borrar', 'Borrar la conversación')}
          className="boton-icono disabled:opacity-40"
        >
          <Trash2 size={16} aria-hidden />
        </button>
        <button type="button" onClick={onCerrar} aria-label={t('escuadron.cerrar', 'Cerrar la conversación')} className="boton-icono">
          <X size={18} aria-hidden />
        </button>
      </div>

      {nota && (
        <p className="shrink-0 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-800 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-300">
          {nota}
        </p>
      )}

      {/* Lo que le salió mal y lo que dejó hoy en su escritorio (el cartel y la carpeta del dibujo). */}
      {integrante.alerta && (
        <div className="flex shrink-0 items-start gap-2 border-b border-red-200 bg-red-50 px-4 py-2 text-xs font-medium text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
          <AlertTriangle size={14} className="mt-px shrink-0" aria-hidden />
          <span className="min-w-0 flex-1">{integrante.alerta.texto}</span>
          {/* Ivan, 29/12/2026: «ya entendí, una vez lo leo, basta». */}
          {onCartelLeido && (
            <button
              type="button"
              onClick={() => {
                setSacando(true)
                onCartelLeido().finally(() => setSacando(false))
              }}
              disabled={sacando}
              className="shrink-0 rounded-lg border border-red-300 bg-white px-2 py-1 text-xs font-semibold text-red-800 hover:bg-red-100 disabled:opacity-60 dark:border-red-800 dark:bg-red-950 dark:text-red-200 dark:hover:bg-red-900/60"
            >
              {t('escuadron.yaLoLei', 'Ya lo leí')}
            </button>
          )}
        </div>
      )}
      {integrante.entrega && (() => {
        const enlace = enlaceInterno(integrante.entrega.enlace)
        const clases = 'flex shrink-0 items-start gap-2 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs font-medium text-amber-900 dark:border-amber-900/50 dark:bg-amber-900/30 dark:text-amber-200'
        const contenido = (
          <>
            <FolderOpen size={14} className="mt-px shrink-0" aria-hidden />
            <span>
              {t('escuadron.dejoHoy', 'Dejó hoy: {{titulo}}', { titulo: integrante.entrega.titulo })}
              {integrante.entrega.en ? ` · ${horaCorta(integrante.entrega.en)}` : ''}
              {enlace && <span className="ml-1 underline underline-offset-2">{t('escuadron.verlo', 'Verlo')}</span>}
            </span>
          </>
        )
        // La biblioteca de quien estudió («Estudié: …», 30/12/2026): se abre ahí mismo, en sus lecciones.
        if (enlace && onAbrirBiblioteca && abreLaBiblioteca(enlace)) {
          return (
            <button type="button" onClick={onAbrirBiblioteca} aria-haspopup="dialog"
              className={`${clases} w-full text-left transition hover:bg-amber-100 dark:hover:bg-amber-900/50`}>
              {contenido}
            </button>
          )
        }
        // La salud se abre en su ventana (30/12/2026): el link ya no tiene a dónde bajar.
        if (enlace && onAbrirSalud && abreLaSalud(enlace)) {
          return (
            <button type="button" onClick={onAbrirSalud} aria-haspopup="dialog"
              className={`${clases} w-full text-left transition hover:bg-amber-100 dark:hover:bg-amber-900/50`}>
              {contenido}
            </button>
          )
        }
        return enlace ? (
          <Link href={enlace} className={`${clases} transition hover:bg-amber-100 dark:hover:bg-amber-900/50`}>{contenido}</Link>
        ) : (
          <p className={clases}>{contenido}</p>
        )
      })()}

      <ol
        role="log"
        aria-live="polite"
        aria-label={t('escuadron.conversacion', 'La conversación')}
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 py-4"
      >
        {mensajes.map(m => {
          const suyo = m.rol === 'integrante'
          const llegando = m.estado === 'llegando'
          return (
            <li key={m.id} className={`flex ${suyo ? 'justify-start' : 'justify-end'}`}>
              <div className={`flex max-w-[85%] min-w-0 flex-col ${suyo ? 'items-start' : 'items-end'}`}>
                <p className="mb-0.5 px-1 text-[11px] font-semibold text-slate-600 dark:text-slate-400">
                  {suyo ? nombre : t('escuadron.vos', 'Vos')}
                </p>
                <div
                  lang={suyo ? 'es' : undefined}
                  aria-busy={llegando || undefined}
                  className={`max-w-full whitespace-pre-wrap break-words px-4 py-2.5 text-sm leading-relaxed ${
                    suyo
                      ? 'rounded-xl rounded-tl-sm border border-slate-200 bg-slate-50 text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                      : 'rounded-xl rounded-tr-sm bg-brand-600 text-white'
                  }`}
                >
                  {suyo
                    ? bloquesDeTexto(m.texto).map((b, i) => (b.tipo === 'codigo'
                      ? <BloqueParaCopiar key={i} texto={b.texto} />
                      : <span key={i}>{sinMarkdown(b.texto)}</span>))
                    : m.texto}
                  {llegando && !m.texto && (
                    <>
                      <span className="sr-only">{t('escuadron.contestando', '{{nombre}} está contestando', { nombre })}</span>
                      <span aria-hidden className="inline-flex gap-1">
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 motion-reduce:animate-none" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:150ms] motion-reduce:animate-none" />
                        <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:300ms] motion-reduce:animate-none" />
                      </span>
                    </>
                  )}
                  {m.estado === 'cortado' && (
                    <span className="ml-1 text-xs italic text-slate-500 dark:text-slate-400">
                      {t('escuadron.cortada', '(se cortó acá)')}
                    </span>
                  )}
                  {suyo && m.fuentes && m.fuentes.length > 0 && <Fuentes fuentes={m.fuentes} />}
                </div>
              </div>
            </li>
          )
        })}
        <li ref={finRef} aria-hidden className="h-px" />
      </ol>

      {aviso && (
        <p className="shrink-0 border-t border-slate-200 px-4 py-2 text-xs text-slate-700 dark:border-slate-700 dark:text-slate-300">{aviso}</p>
      )}

      <form
        onSubmit={e => { e.preventDefault(); mandar() }}
        className="flex shrink-0 gap-2 border-t border-slate-200 px-3 py-3 dark:border-slate-700"
      >
        <input
          ref={campoRef}
          value={texto}
          onChange={e => setTexto(e.target.value)}
          maxLength={MAX_MENSAJE}
          placeholder={t('escuadron.escribile', 'Escribile a {{nombre}}…', { nombre })}
          aria-label={t('escuadron.escribile', 'Escribile a {{nombre}}…', { nombre })}
          className="campo min-w-0 flex-1"
        />
        {enviando ? (
          <button
            type="button"
            onClick={onParar}
            aria-label={t('escuadron.parar', 'Parar la respuesta')}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-300 bg-white text-slate-700 transition hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200 sm:h-10 sm:w-10"
          >
            <Square size={14} aria-hidden />
          </button>
        ) : (
          <button
            type="submit"
            disabled={!texto.trim() || !puedeEnviar}
            aria-label={t('escuadron.enviar', 'Enviar')}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white transition hover:bg-brand-700 disabled:opacity-40 sm:h-10 sm:w-10"
          >
            <Send size={16} aria-hidden />
          </button>
        )}
      </form>
    </div>
  )
}
