'use client'

import { useRef, useState } from 'react'
import { CalendarRange, FileUp, Loader2, Plus, Sparkles, Trash2 } from 'lucide-react'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import Dialogo from '@/components/mi-competencia/Dialogo'
import { miCompetenciaApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { focoValido, seccionDicha, type FocoComercial, type OpcionesDeMiCompetencia, type PerfilComercial } from '@/lib/mi-competencia'

const MAX_PLANIFICACION = 8000
const MAX_FOCOS = 8

function enDias(hoy: string, dias: number): string {
  const d = new Date(`${hoy}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + dias)
  return d.toISOString().slice(0, 10)
}

/**
 * La planificación del comercial (lo que piensa hacer en las próximas
 * semanas): la pega o sube el Excel, se lee y queda en «focos» (qué sección,
 * desde y hasta cuándo), que se pueden corregir. Mientras un foco está
 * vigente, las campañas de esa sección suben arriba de todo.
 */
export default function EditorDePlanificacion({ perfil, opciones, hoy, onCerrar, onGuardado }: {
  perfil: PerfilComercial
  opciones: OpcionesDeMiCompetencia | null
  /** AAAA-MM-DD, para el foco nuevo. */
  hoy: string
  onCerrar: () => void
  onGuardado: (p: PerfilComercial) => void
}) {
  const { t } = useTranslation()
  const [texto, setTexto] = useState(perfil.planificacion)
  const [focos, setFocos] = useState<FocoComercial[]>(perfil.foco)
  const [leyendo, setLeyendo] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const [guardando, setGuardando] = useState(false)
  const archivo = useRef<HTMLInputElement>(null)
  const todas = [...(opciones?.secciones ?? []), ...(opciones?.subsecciones ?? [])]

  async function subir(f: File | undefined) {
    if (!f) return
    setSubiendo(true)
    try {
      const { data } = await miCompetenciaApi.planificacionArchivo(f)
      setTexto(data.texto)
      toast.success(t('miCompetencia.archivoLeido', 'Leí el archivo. Revisá el texto y tocá «Leer mi planificación».'))
    } catch (e) {
      toast.error(extractErrorDetail(e, t('miCompetencia.archivoNoLeido', 'No pude leer el archivo.')))
    } finally {
      setSubiendo(false)
      if (archivo.current) archivo.current.value = ''
    }
  }

  async function leer() {
    if (texto.trim().length < 3 || leyendo) return
    setLeyendo(true)
    try {
      const { data } = await miCompetenciaApi.planificacion(texto.trim())
      setFocos(data.foco)
      toast.success(data.foco.length
        ? t('miCompetencia.focosLeidos', 'Encontré {{n}} acciones. Revisalas: ya quedaron guardadas.', { n: data.foco.length })
        : t('miCompetencia.sinFocos', 'No encontré secciones en lo que escribiste: agregalas a mano abajo.'))
      onGuardado(data)
    } catch (e) {
      toast.error(extractErrorDetail(e, t('miCompetencia.noSePudoLeer', 'No pude leer la planificación. Probá de nuevo.')))
    } finally {
      setLeyendo(false)
    }
  }

  async function guardar() {
    if (guardando) return
    const malos = focos.filter(f => !focoValido(f))
    if (malos.length) {
      toast.error(t('miCompetencia.focoMal', 'Revisá las acciones: cada una lleva sección y fechas (hasta 120 días).'))
      return
    }
    setGuardando(true)
    try {
      const { data } = await miCompetenciaApi.guardarFoco(focos)
      toast.success(t('miCompetencia.focosGuardados', 'Listo: guardé tus acciones.'))
      onGuardado(data)
      onCerrar()
    } catch (e) {
      toast.error(extractErrorDetail(e, t('miCompetencia.noSeGuardo', 'No se pudo guardar. Probá de nuevo.')))
    } finally {
      setGuardando(false)
    }
  }

  const cambiar = (i: number, campo: keyof FocoComercial, valor: string) =>
    setFocos(l => l.map((f, j) => (j === i ? { ...f, [campo]: valor } : f)))

  return (
    <Dialogo id="editor-de-planificacion" titulo={t('miCompetencia.tuPlanificacion', 'Tu planificación')}
      bajada={t('miCompetencia.tuPlanificacionBajada', 'Mientras una acción está vigente, las campañas de esa sección te aparecen primero.')}
      icono={<CalendarRange size={20} aria-hidden />} onCerrar={onCerrar}
      pie={(
        <>
          <button type="button" onClick={onCerrar} className="btn-secondary min-h-[40px]">{t('common.cancel', 'Cancelar')}</button>
          <button type="button" onClick={guardar} disabled={guardando} aria-busy={guardando} className="btn-primary min-h-[40px] disabled:opacity-70">
            {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}
            {guardando ? t('miCompetencia.guardando', 'Guardando…') : t('miCompetencia.guardarAcciones', 'Guardar las acciones')}
          </button>
        </>
      )}>
      <section>
        <label htmlFor="planificacion" className="mb-1.5 block text-sm font-semibold text-slate-900 dark:text-slate-100">
          {t('miCompetencia.queVasAHacer', 'Qué vas a hacer en las próximas semanas')}
        </label>
        <p className="mb-2 text-xs text-slate-600 dark:text-slate-400">
          {t('miCompetencia.planificacionAyuda', 'Pegalo como lo tengas, o subí el Excel. Ej.: «Del 18 al 31/12, fiestas: espumantes y sidras. En enero, vuelta a clases: útiles y mochilas».')}
        </p>
        <textarea id="planificacion" value={texto} maxLength={MAX_PLANIFICACION} rows={6}
          onChange={e => setTexto(e.target.value)} className="input w-full text-sm" />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          <div>
            <input ref={archivo} type="file" accept=".xlsx,.csv,.txt" className="sr-only" id="archivo-planificacion"
              onChange={e => subir(e.target.files?.[0])} />
            <button type="button" onClick={() => archivo.current?.click()} disabled={subiendo} aria-busy={subiendo}
              className="btn-secondary min-h-[40px] text-sm disabled:opacity-60">
              {subiendo ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <FileUp size={14} aria-hidden />}
              {t('miCompetencia.subirArchivo', 'Subir Excel, CSV o TXT')}
            </button>
          </div>
          <button type="button" onClick={leer} disabled={leyendo || texto.trim().length < 3} aria-busy={leyendo}
            className="btn-secondary min-h-[40px] text-sm disabled:opacity-60">
            {leyendo ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Sparkles size={14} aria-hidden />}
            {t('miCompetencia.leerPlanificacion', 'Leer mi planificación')}
          </button>
        </div>
      </section>

      <section>
        <p className="mb-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100">{t('miCompetencia.tusAcciones', 'Tus acciones')}</p>
        <datalist id="secciones-de-tienda">
          {todas.map(s => <option key={s} value={s}>{seccionDicha(s)}</option>)}
        </datalist>
        {focos.length === 0 ? (
          <p className="rounded-xl bg-slate-50 px-3 py-3 text-sm text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            {t('miCompetencia.sinAcciones', 'Todavía no hay acciones. Leé tu planificación o agregá una.')}
          </p>
        ) : (
          <ul className="space-y-2">
            {focos.map((f, i) => (
              <li key={i} className="grid gap-2 rounded-xl border border-slate-200 p-3 dark:border-slate-700 sm:grid-cols-[1fr_auto_auto_auto]">
                <input list="secciones-de-tienda" value={f.seccion} onChange={e => cambiar(i, 'seccion', e.target.value)}
                  aria-label={t('miCompetencia.seccion', 'Sección')} placeholder={t('miCompetencia.seccion', 'Sección')} className="input text-sm" />
                <input type="date" value={f.desde} onChange={e => cambiar(i, 'desde', e.target.value)}
                  aria-label={t('miCompetencia.desde', 'Desde')} className="input text-sm" />
                <input type="date" value={f.hasta} onChange={e => cambiar(i, 'hasta', e.target.value)}
                  aria-label={t('miCompetencia.hastaCampo', 'Hasta')} className="input text-sm" />
                <button type="button" onClick={() => setFocos(l => l.filter((_, j) => j !== i))}
                  aria-label={t('miCompetencia.sacarAccion', 'Sacar esta acción')}
                  className="flex h-10 w-10 items-center justify-center justify-self-end rounded-xl text-slate-500 hover:bg-slate-100 hover:text-rose-700 dark:hover:bg-slate-800">
                  <Trash2 size={16} aria-hidden />
                </button>
                <input value={f.detalle} maxLength={160} onChange={e => cambiar(i, 'detalle', e.target.value)}
                  aria-label={t('miCompetencia.detalle', 'Qué es')} placeholder={t('miCompetencia.detallePista', 'Qué es (ej.: fiestas, espumantes)')}
                  className="input text-sm sm:col-span-4" />
              </li>
            ))}
          </ul>
        )}
        {focos.length < MAX_FOCOS && (
          <button type="button" onClick={() => setFocos(l => [...l, { seccion: '', desde: hoy, hasta: enDias(hoy, 14), detalle: '' }])}
            className="btn-secondary mt-2 min-h-[40px] text-sm">
            <Plus size={14} aria-hidden /> {t('miCompetencia.agregarAccion', 'Agregar una acción')}
          </button>
        )}
      </section>
    </Dialogo>
  )
}
