'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { MessageSquarePlus, UserPlus } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type QuienesPuedenPedir as Lista } from '@/lib/api'

/**
 * Quiénes le pueden pedir cambios al Escuadrón (0119; Ivan, 20/12/2026: «Ahora
 * es Emi, o Carolina, o Lucía, o Santiago los que hablan con el team; mañana
 * serán otras personas… agregar el listado de personas habilitadas»): los
 * admins y quienes tienen el permiso «Pedirle cambios al Escuadrón Lechuza»
 * junto con el de entrar a la oficina, donde se aprueba el plan (backend:
 * escuadron_pizarra.puede_pedir_cambios; en Administración van juntas,
 * lib/admin/permisos.ts NECESITA). Los nombres los ve solo
 * el equipo de Tienda, como quién pidió cada cosa en la pizarra; a los demás,
 * cuántos son. A quien puede dar el permiso, cómo sumar a alguien.
 *
 * Si no se pudo traer, no se muestra: la oficina sigue igual.
 */
export default function QuienesPuedenPedir() {
  const { t } = useTranslation()
  const [lista, setLista] = useState<Lista | null>(null)

  useEffect(() => {
    let vale = true
    escuadronApi.puedenPedir()
      .then(({ data }) => { if (vale) setLista(data) })
      .catch(() => { /* sin la lista, la oficina sigue igual */ })
    return () => { vale = false }
  }, [])

  if (!lista) return null
  return (
    <section
      aria-labelledby="pueden-pedir"
      className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900"
    >
      <h2 id="pueden-pedir" className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
        <MessageSquarePlus size={16} className="shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
        {t('escuadron.puedenPedirTitulo', 'Quiénes le pueden pedir cambios')}
      </h2>
      <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
        {t('escuadron.puedenPedirComo', 'Se piden en el chat del agente de cada herramienta (abajo a la derecha) o respondiendo un mail del Escuadrón, y quedan en la pizarra. Lo que se publica lo decide Ivan.')}
      </p>
      {lista.nombres ? (
        lista.nombres.length > 0 ? (
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {lista.nombres.map(nombre => (
              <li
                key={nombre}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
              >
                {nombre}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">{t('escuadron.puedenPedirNadie', 'Por ahora, nadie.')}</p>
        )
      ) : (
        <p className="mt-3 text-xs font-medium text-slate-700 dark:text-slate-300">
          {lista.total === 1
            ? t('escuadron.puedenPedirUna', 'Hoy puede pedirlos 1 persona del equipo.')
            : t('escuadron.puedenPedirCuantas', 'Hoy pueden pedirlos {{n}} personas del equipo.', { n: lista.total })}
        </p>
      )}
      {lista.puede_sumar ? (
        <p className="mt-3 flex items-start gap-1.5 text-xs text-slate-600 dark:text-slate-400">
          <UserPlus size={14} className="mt-px shrink-0" aria-hidden />
          <span>
            {t('escuadron.puedenPedirSumar', 'Para sumar a alguien:')}{' '}
            <Link href="/admin" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              {t('escuadron.puedenPedirAdministracion', 'Administración')}
            </Link>
            {' '}
            {t('escuadron.puedenPedirComoSumar', '→ Usuarios → editá a la persona y, en Escuadrón Lechuza, tildá «Entrar a la oficina…» y «Pedirle cambios al Escuadrón Lechuza» (van juntas: el plan se aprueba acá).')}
          </span>
        </p>
      ) : !lista.puede_pedir ? (
        <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">
          {t('escuadron.puedenPedirSumarte', 'Si necesitás pedirle cambios, pedile a Ivan que te sume.')}
        </p>
      ) : null}
    </section>
  )
}
