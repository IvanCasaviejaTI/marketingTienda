'use client'

import { useEffect, useState } from 'react'
import { ExternalLink, FolderCheck } from 'lucide-react'
import { aprobadosApi } from '@/lib/api'
import { botonDeLoAprobado, sigueGuardando, type EstadoDeLoAprobado } from '@/lib/calendario/aprobados'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { esExterno } from '@/lib/externos'
import { claseDeBoton, TEXTO_SUAVE } from './entregas/ui'

/** Cada cuánto se vuelve a preguntar mientras algo se está guardando, y hasta cuántas veces. */
const OTRA_VEZ_MS = 15_000
const VECES = 20

/**
 * «Ver lo aprobado en el Drive» (0143, 01/01/2027). Ivan: «Cuando nosotros
 * aprobamos una imagen, que se guarde automáticamente en el Drive» y, sobre
 * quién lo ve, «ok con link»: abre la carpeta de la acción en «Materiales
 * aprobados» del Drive del Escuadrón (cualquiera con el link puede verla),
 * con cuántos archivos tiene, cuántos se están guardando y cuáles no tienen
 * el original. En la ficha de la acción (`accionId`) y en la tarjeta
 * (`tareaId`, con lo de ella). Solo el equipo: la agencia no lo ve (la
 * carpeta junta lo de todas las agencias de la acción; el servidor le da
 * 403). Sin nada aprobado todavía, no se muestra. `recarga`: cuando cambia
 * (la tarjeta se puso al día), se vuelve a preguntar.
 */
export function LoAprobadoEnElDrive({ accionId, tareaId, recarga, className = '' }: {
  accionId?: string
  tareaId?: string
  recarga?: string | number | null
  className?: string
}) {
  const { user } = useCurrentUser()
  const externo = !user || esExterno(user)
  const [estado, setEstado] = useState<EstadoDeLoAprobado | null>(null)
  const [vuelta, setVuelta] = useState(0)
  const deLaTarjeta = Boolean(tareaId)

  useEffect(() => {
    if (externo || (!accionId && !tareaId)) return
    let vivo = true
    const pedir = tareaId ? aprobadosApi.deLaTarjeta(tareaId) : aprobadosApi.deLaAccion(accionId as string)
    pedir.then(({ data }) => { if (vivo) setEstado(data) }).catch(() => { if (vivo) setEstado(null) })
    return () => { vivo = false }
  }, [externo, accionId, tareaId, recarga, vuelta])

  // Mientras algo se guarda, se vuelve a preguntar cada tanto (el Drive trabaja después de aprobar).
  useEffect(() => {
    if (!sigueGuardando(estado, deLaTarjeta) || vuelta >= VECES) return
    const reloj = setTimeout(() => setVuelta(v => v + 1), OTRA_VEZ_MS)
    return () => clearTimeout(reloj)
  }, [estado, deLaTarjeta, vuelta])

  const boton = externo ? null : botonDeLoAprobado(estado, deLaTarjeta)
  if (!boton) return null
  return (
    <div className={`flex flex-wrap items-center gap-x-3 gap-y-1.5 ${className}`}>
      {boton.link ? (
        <a
          href={boton.link}
          target="_blank"
          rel="noopener noreferrer"
          className={claseDeBoton('secundario', 'w-full sm:w-auto')}
          title={boton.carpeta ? `Abre «${boton.carpeta}» en el Drive, en otra pestaña` : 'Abre la carpeta en el Drive, en otra pestaña'}
        >
          <FolderCheck className="h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" aria-hidden />
          Ver lo aprobado en el Drive
          <ExternalLink className="h-3.5 w-3.5 shrink-0 opacity-70" aria-hidden />
        </a>
      ) : (
        <span className="inline-flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
          <FolderCheck className="h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" aria-hidden />
          Lo aprobado, al Drive
        </span>
      )}
      <p className={`min-w-0 text-sm leading-snug ${TEXTO_SUAVE}`} aria-live="polite">
        {boton.detalle.map((linea, i) => (
          <span key={linea} className={boton.atencion && /original|administra/.test(linea) ? 'text-amber-800 dark:text-amber-300' : ''}>
            {i > 0 && ' · '}{linea}
          </span>
        ))}
      </p>
    </div>
  )
}
