'use client'

import { useState } from 'react'
import { Loader2, Plus, Sparkles, UserRound, X } from 'lucide-react'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import Dialogo from '@/components/mi-competencia/Dialogo'
import { miCompetenciaApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import {
  buscarSecciones, seccionDicha, sumar, type OpcionesDeMiCompetencia, type PerfilComercial,
} from '@/lib/mi-competencia'

const MAX_QUIEN_SOY = 4000

function Chip({ texto, onSacar, etiqueta }: { texto: string; onSacar: () => void; etiqueta: string }) {
  return (
    <li className="inline-flex items-center gap-1 rounded-full bg-brand-50 py-0.5 pl-2.5 pr-1 text-xs font-medium text-brand-800 dark:bg-brand-500/15 dark:text-brand-100">
      {texto}
      <button type="button" onClick={onSacar} aria-label={etiqueta}
        className="flex h-6 w-6 items-center justify-center rounded-full hover:bg-brand-100 dark:hover:bg-brand-500/25">
        <X size={12} aria-hidden />
      </button>
    </li>
  )
}

/**
 * Lo que sigue el comercial y lo que le cuenta al Escuadrón (Ivan: «que el
 * comercial pueda describir frente al escuadrón lechuza quién es, qué hace,
 * qué le interesa»). Con «Sugerir» lo que escribió se vuelve secciones,
 * cadenas y marcas que la persona revisa antes de guardar (no se guarda solo).
 */
export default function EditorDePerfil({ perfil, opciones, onCerrar, onGuardado }: {
  perfil: PerfilComercial
  opciones: OpcionesDeMiCompetencia | null
  onCerrar: () => void
  onGuardado: (p: PerfilComercial) => void
}) {
  const { t } = useTranslation()
  const [quienSoy, setQuienSoy] = useState(perfil.quien_soy)
  const [secciones, setSecciones] = useState<string[]>(perfil.secciones)
  const [cadenas, setCadenas] = useState<string[]>(perfil.cadenas)
  const [marcas, setMarcas] = useState<string[]>(perfil.marcas)
  const [buscar, setBuscar] = useState('')
  const [marca, setMarca] = useState('')
  const [sugiriendo, setSugiriendo] = useState(false)
  const [guardando, setGuardando] = useState(false)

  const encontradas = buscarSecciones(opciones?.subsecciones ?? [], buscar, secciones)
  const alternar = (lista: string[], v: string) => (lista.includes(v) ? lista.filter(x => x !== v) : [...lista, v])

  async function sugerir() {
    if (quienSoy.trim().length < 3 || sugiriendo) return
    setSugiriendo(true)
    try {
      const { data } = await miCompetenciaApi.sugerir(quienSoy.trim())
      const antes = secciones.length + cadenas.length + marcas.length
      const s = sumar(secciones, data.secciones)
      const c = sumar(cadenas, data.cadenas)
      const m = sumar(marcas, data.marcas)
      setSecciones(s); setCadenas(c); setMarcas(m)
      const nuevas = s.length + c.length + m.length - antes
      toast.success(nuevas
        ? t('miCompetencia.sugeridas', 'Te sumé {{n}} cosas de lo que contaste. Revisalas y guardá.', { n: nuevas })
        : t('miCompetencia.nadaNuevo', 'No encontré nada nuevo en lo que contaste.'))
    } catch (e) {
      toast.error(extractErrorDetail(e, t('miCompetencia.noSePudoSugerir', 'No pude leer lo que contaste. Probá de nuevo.')))
    } finally {
      setSugiriendo(false)
    }
  }

  function agregarMarca() {
    const nuevas = marca.split(',').map(x => x.trim()).filter(Boolean)
    if (!nuevas.length) return
    setMarcas(m => sumar(m, nuevas))
    setMarca('')
  }

  async function guardar() {
    if (guardando) return
    setGuardando(true)
    try {
      const { data } = await miCompetenciaApi.guardarPerfil({ quien_soy: quienSoy.trim(), secciones, cadenas, marcas })
      toast.success(t('miCompetencia.perfilGuardado', 'Listo: guardé tu perfil.'))
      onGuardado(data)
    } catch (e) {
      toast.error(extractErrorDetail(e, t('miCompetencia.noSeGuardo', 'No se pudo guardar. Probá de nuevo.')))
    } finally {
      setGuardando(false)
    }
  }

  const etiqueta = 'mb-1.5 block text-sm font-semibold text-slate-900 dark:text-slate-100'
  const ayuda = 'mb-2 text-xs text-slate-600 dark:text-slate-400'
  const toggle = (activo: boolean) => `inline-flex min-h-[36px] items-center rounded-full border px-3 text-xs font-medium transition ${
    activo
      ? 'border-brand-500 bg-brand-600 text-white dark:border-brand-400 dark:bg-brand-500'
      : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800'
  }`

  return (
    <Dialogo id="editor-de-perfil" titulo={t('miCompetencia.tuPerfil', 'Tu perfil')}
      bajada={t('miCompetencia.tuPerfilBajada', 'Lo que seguís arma lo que ves; lo que contás lo lee el Escuadrón Lechuza.')}
      icono={<UserRound size={20} aria-hidden />} onCerrar={onCerrar}
      pie={(
        <>
          <button type="button" onClick={onCerrar} className="btn-secondary min-h-[40px]">{t('common.cancel', 'Cancelar')}</button>
          <button type="button" onClick={guardar} disabled={guardando} aria-busy={guardando} className="btn-primary min-h-[40px] disabled:opacity-70">
            {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}
            {guardando ? t('miCompetencia.guardando', 'Guardando…') : t('miCompetencia.guardar', 'Guardar')}
          </button>
        </>
      )}>
      <section>
        <label htmlFor="quien-soy" className={etiqueta}>{t('miCompetencia.contale', 'Contale al Escuadrón quién sos')}</label>
        <p className={ayuda}>
          {t('miCompetencia.contaleAyuda', 'Qué hacés, qué categorías y marcas negociás, qué te preocupa de la competencia, qué te sirve recibir. Lo leen los agentes para trabajar para vos.')}
        </p>
        <textarea id="quien-soy" value={quienSoy} maxLength={MAX_QUIEN_SOY} rows={5}
          onChange={e => setQuienSoy(e.target.value)} className="input w-full text-sm"
          placeholder={t('miCompetencia.contalePista', 'Ej.: Soy comercial de Bebidas. Negocio con Coca-Cola, Pepsi y las cerveceras. Me importa saber cuándo Disco o Ta-Ta hacen 2x1 en refrescos…')} />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px] text-slate-500 dark:text-slate-400">{quienSoy.length}/{MAX_QUIEN_SOY}</span>
          <button type="button" onClick={sugerir} disabled={sugiriendo || quienSoy.trim().length < 3} aria-busy={sugiriendo}
            className="btn-secondary min-h-[40px] text-sm disabled:opacity-60">
            {sugiriendo ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Sparkles size={14} aria-hidden />}
            {t('miCompetencia.sugerir', 'Sugerir lo que sigo')}
          </button>
        </div>
      </section>

      <section>
        <p className={etiqueta}>{t('miCompetencia.seccionesQueSigo', 'Las secciones que seguís')}</p>
        <p className={ayuda}>{t('miCompetencia.seccionesAyuda', 'Una sección entera o una parte (por ejemplo, Copetín dentro de Almacén).')}</p>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={t('miCompetencia.seccionesQueSigo', 'Las secciones que seguís')}>
          {(opciones?.secciones ?? []).map(s => (
            <button key={s} type="button" aria-pressed={secciones.includes(s)} onClick={() => setSecciones(l => alternar(l, s))} className={toggle(secciones.includes(s))}>
              {s}
            </button>
          ))}
        </div>
        <div className="relative mt-2">
          <input value={buscar} onChange={e => setBuscar(e.target.value)} className="input w-full text-sm"
            aria-label={t('miCompetencia.buscarSubseccion', 'Buscar una parte de una sección')}
            placeholder={t('miCompetencia.buscarSubseccionPista', 'Buscar una parte: copetín, cervezas, lácteos…')} />
          {encontradas.length > 0 && (
            <ul className="mt-1 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-900">
              {encontradas.map(s => (
                <li key={s}>
                  <button type="button" onClick={() => { setSecciones(l => sumar(l, [s])); setBuscar('') }}
                    className="flex min-h-[40px] w-full items-center gap-2 px-3 text-left text-sm text-slate-800 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800">
                    <Plus size={14} aria-hidden className="text-brand-600" /> {seccionDicha(s)}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        {secciones.some(s => s.includes(' > ')) && (
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {secciones.filter(s => s.includes(' > ')).map(s => (
              <Chip key={s} texto={seccionDicha(s)} etiqueta={t('miCompetencia.sacar', 'Sacar {{x}}', { x: seccionDicha(s) })}
                onSacar={() => setSecciones(l => l.filter(x => x !== s))} />
            ))}
          </ul>
        )}
      </section>

      <section>
        <p className={etiqueta}>{t('miCompetencia.cadenasQueSigo', 'Las cadenas')}</p>
        <p className={ayuda}>{t('miCompetencia.cadenasAyuda', 'Si no elegís ninguna, ves todas.')}</p>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={t('miCompetencia.cadenasQueSigo', 'Las cadenas')}>
          {(opciones?.cadenas ?? []).map(c => (
            <button key={c} type="button" aria-pressed={cadenas.includes(c)} onClick={() => setCadenas(l => alternar(l, c))} className={toggle(cadenas.includes(c))}>
              {c}
            </button>
          ))}
        </div>
      </section>

      <section>
        <label htmlFor="marca-nueva" className={etiqueta}>{t('miCompetencia.marcasQueSigo', 'Las marcas')}</label>
        <p className={ayuda}>{t('miCompetencia.marcasAyuda', 'Las que negociás o te importan: aparecen las campañas que las nombran o tienen productos de ellas.')}</p>
        <div className="flex gap-2">
          <input id="marca-nueva" value={marca} onChange={e => setMarca(e.target.value)} className="input min-w-0 flex-1 text-sm"
            onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); agregarMarca() } }}
            placeholder={t('miCompetencia.marcaPista', 'Ej.: Salus, Conaprole')} />
          <button type="button" onClick={agregarMarca} disabled={!marca.trim()} className="btn-secondary min-h-[40px] shrink-0 disabled:opacity-60">
            <Plus size={14} aria-hidden /> {t('miCompetencia.agregar', 'Agregar')}
          </button>
        </div>
        {marcas.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {marcas.map(m => (
              <Chip key={m} texto={m} etiqueta={t('miCompetencia.sacar', 'Sacar {{x}}', { x: m })} onSacar={() => setMarcas(l => l.filter(x => x !== m))} />
            ))}
          </ul>
        )}
      </section>
    </Dialogo>
  )
}
