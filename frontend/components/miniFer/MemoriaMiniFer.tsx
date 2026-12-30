'use client'

import { useEffect, useState } from 'react'
import { Check, Loader2, PenLine, Plus, Trash2, X } from 'lucide-react'
import { toast } from 'sonner'
import { miniFerApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { TIPOS_DE_RECUERDO, type RecuerdoDeMiniFer } from '@/lib/miniFer'
import { preguntar } from '@/store/preguntas'

/**
 * «Qué recuerdo de vos»: lo que Mini Fer aprendió de ella (cómo le gusta que le escriba, con quién trabaja, lo que le
 * corrigió) y lo que ella le contó. Lo ve, lo corrige, lo borra o le cuenta algo nuevo. Se abre encima del chat, sin
 * salir de la página.
 */
export default function MemoriaMiniFer({ onCerrar }: { onCerrar: () => void }) {
  const [recuerdos, setRecuerdos] = useState<RecuerdoDeMiniFer[] | null>(null)
  const [error, setError] = useState(false)
  const [nuevo, setNuevo] = useState('')
  const [tipoNuevo, setTipoNuevo] = useState('dato')
  const [editando, setEditando] = useState<number | null>(null)
  const [textoEditado, setTextoEditado] = useState('')
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    miniFerApi.memoria().then(({ data }) => setRecuerdos(data.recuerdos)).catch(() => setError(true))
  }, [])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  async function hacer<T>(accion: () => Promise<T>): Promise<T | null> {
    setOcupado(true)
    try {
      return await accion()
    } catch (err) {
      toast.error(extractErrorDetail(err, 'No se pudo. Probá de nuevo.'))
      return null
    } finally {
      setOcupado(false)
    }
  }

  async function agregar() {
    const texto = nuevo.trim()
    if (!texto) return
    const r = await hacer(() => miniFerApi.contarle(tipoNuevo, texto))
    if (r) {
      setRecuerdos(prev => [...(prev ?? []).filter(x => x.id !== r.data.id), r.data])
      setNuevo('')
    }
  }

  async function guardar(id: number) {
    const r = await hacer(() => miniFerApi.corregir(id, { texto: textoEditado }))
    if (r) {
      setRecuerdos(prev => (prev ?? []).map(x => (x.id === id ? r.data : x)))
      setEditando(null)
    }
  }

  async function borrar(id: number) {
    const r = await hacer(() => miniFerApi.olvidar(id))
    if (r) setRecuerdos(prev => (prev ?? []).filter(x => x.id !== id))
  }

  async function borrarTodo() {
    if (!(await preguntar({ texto: '¿Borro todo lo que recuerdo de vos?', si: 'Borrar todo', peligro: true }))) return
    const r = await hacer(() => miniFerApi.olvidarTodo())
    if (r) setRecuerdos([])
  }

  const grupos = Object.keys(TIPOS_DE_RECUERDO)
    .map(tipo => ({ tipo, lista: (recuerdos ?? []).filter(r => r.tipo === tipo) }))
    .filter(g => g.lista.length > 0)
  const campo = 'w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-base text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100'

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 sm:items-center" onClick={onCerrar}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Qué recuerdo de vos"
        onClick={e => e.stopPropagation()}
        className="flex max-h-[90dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-2xl bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl dark:bg-slate-900 sm:rounded-2xl"
      >
        <div className="flex items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <h2 className="flex-1 text-base font-semibold text-slate-900 dark:text-slate-100">Qué recuerdo de vos</h2>
          <button type="button" onClick={onCerrar} className="boton-icono" aria-label="Cerrar"><X size={18} /></button>
        </div>
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-3">
          <p className="text-sm text-slate-600 dark:text-slate-300">
            Lo uso para ayudarte mejor. Lo que no esté bien, cambialo o borralo.
          </p>
          {error && <p className="text-sm text-red-700 dark:text-red-300">No pude traer lo que recuerdo. Probá de nuevo en un rato.</p>}
          {recuerdos === null && !error && <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Buscando…</p>}
          {recuerdos !== null && recuerdos.length === 0 && (
            <p className="text-sm text-slate-600 dark:text-slate-300">Todavía no recuerdo nada de vos. Voy aprendiendo mientras charlamos.</p>
          )}
          {grupos.map(g => (
            <section key={g.tipo}>
              <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{TIPOS_DE_RECUERDO[g.tipo]}</h3>
              <ul className="space-y-1.5">
                {g.lista.map(r => (
                  <li key={r.id} className="rounded-xl bg-slate-50 p-2.5 dark:bg-slate-800/60">
                    {editando === r.id ? (
                      <div className="space-y-2">
                        <textarea className={`${campo} min-h-[4.5rem]`} value={textoEditado} maxLength={400} onChange={e => setTextoEditado(e.target.value)} />
                        <div className="flex gap-2">
                          <button type="button" className="btn-primary" disabled={ocupado || !textoEditado.trim()} onClick={() => guardar(r.id)}><Check className="h-4 w-4" /> Guardar</button>
                          <button type="button" className="btn-secondary" onClick={() => setEditando(null)}>Cancelar</button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start gap-2">
                        <p className="min-w-0 flex-1 break-words text-[15px] text-slate-800 dark:text-slate-200">{r.texto}</p>
                        <button type="button" className="boton-icono" aria-label="Cambiar" disabled={ocupado}
                          onClick={() => { setEditando(r.id); setTextoEditado(r.texto) }}><PenLine size={16} /></button>
                        <button type="button" className="boton-icono" aria-label="Borrar" disabled={ocupado} onClick={() => borrar(r.id)}><Trash2 size={16} /></button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
        <div className="space-y-2 border-t border-slate-200 px-4 py-3 dark:border-slate-700">
          <label className="block text-sm font-medium text-slate-700 dark:text-slate-300" htmlFor="recuerdo-nuevo">Contame algo para que lo tenga en cuenta</label>
          <div className="flex gap-2">
            <select aria-label="De qué se trata" className={`${campo} w-auto shrink-0`} value={tipoNuevo} onChange={e => setTipoNuevo(e.target.value)}>
              {Object.entries(TIPOS_DE_RECUERDO).filter(([t]) => t !== 'correccion').map(([t, nombre]) => <option key={t} value={t}>{nombre}</option>)}
            </select>
            <input id="recuerdo-nuevo" className={campo} value={nuevo} maxLength={400} onChange={e => setNuevo(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); void agregar() } }} placeholder="Ej.: firmo «Abrazo, Fer»" />
            <button type="button" className="btn-primary px-3" aria-label="Agregar" disabled={ocupado || !nuevo.trim()} onClick={agregar}><Plus className="h-4 w-4" /></button>
          </div>
          {(recuerdos?.length ?? 0) > 0 && (
            <button type="button" className="text-sm font-medium text-red-700 hover:underline dark:text-red-300" onClick={borrarTodo}>Borrar todo lo que recuerdo</button>
          )}
        </div>
      </div>
    </div>
  )
}
