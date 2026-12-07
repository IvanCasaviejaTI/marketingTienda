'use client'

import { ShoppingBag } from 'lucide-react'
import { CabeceraDias, EtiquetaBanda, FilaRejilla, Renglones, useAnchoTotal, useZoomParaNombres, ESTILO_ETIQUETA } from './Rejilla'
import { MarcoScroll } from './MarcoScroll'
import { Seccion } from './Seccion'
import { diaDeHoy, isoDe } from '@/lib/calendario/fechas'
import { renglonesVisibles } from '@/lib/calendario/rejilla'
import { useCalendario, useMesActivo } from '@/lib/calendario/store'
import { REGLAS_HEADER, type Banda } from '@/lib/calendario/tipos'
import { usePermisosCalendario } from '@/lib/calendario/permisos'

export function CalendarioRetail() {
  const mes = useMesActivo()
  const abrirEditor = useCalendario(s => s.abrirEditor)
  // Los días miden lo que pide el nombre más apretado (ver useZoomParaNombres).
  const zoom = useZoomParaNombres(mes.retail.flatMap(b => b.filas.flat()))
  const ancho = useAnchoTotal(mes.dias, zoom)
  const hoy = diaDeHoy(mes.clave)
  const { editable } = usePermisosCalendario()

  // Agrupar bandas por eComm / Express conservando el orden del Excel
  const grupos: { nombre: string; bandas: Banda[] }[] = []
  for (const b of mes.retail) {
    const g = b.grupo ?? 'eComm'
    if (!grupos.length || grupos[grupos.length - 1].nombre !== g) grupos.push({ nombre: g, bandas: [] })
    grupos[grupos.length - 1].bandas.push(b)
  }

  const campanas = mes.retail.reduce((n, b) => n + b.filas.reduce((m, f) => m + f.length, 0), 0)

  return (
    <Seccion
      icono={<ShoppingBag className="h-4 w-4" />}
      titulo="Calendario Retail Media"
      bajada="Los espacios digitales vendidos a marcas. Lo que se venda como HOME SLIDER baja solo al calendario de headers."
      contador={`${campanas} campañas`}
    >
      <MarcoScroll ancho={ancho} zoom={zoom}>
          <CabeceraDias mes={mes} hoy={hoy} titulo="Formato" />

          {grupos.map(grupo => (
            <div key={grupo.nombre}>
              <div className="flex border-b border-slate-300 dark:border-slate-700 bg-slate-100 dark:bg-slate-800">
                <div
                  className="sticky left-0 z-20 shrink-0 bg-slate-100 dark:bg-slate-800 px-3 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400"
                  style={{ width: ESTILO_ETIQUETA }}
                >
                  {grupo.nombre}
                </div>
                <div className="flex-1 bg-slate-100 dark:bg-slate-800" />
              </div>

              {grupo.bandas.map(banda => {
                const esHeader = banda.nombre === REGLAS_HEADER.formatoHeader
                const renglones = renglonesVisibles(banda.filas)
                const clave = `retail:${banda.id}`
                return (
                  <div key={banda.id} className="flex">
                    <EtiquetaBanda
                      clave={clave}
                      filas={renglones.length}
                      tono={esHeader ? 'rm' : 'normal'}
                      extra={esHeader
                        ? <span className="text-[10px] font-semibold uppercase leading-none tracking-wide text-violet-600 dark:text-violet-300">
                            baja al header
                          </span>
                        : undefined}
                      onAgregar={editable
                        ? () => abrirEditor({ seccion: 'retail', banda: banda.id, carril: 0, barra: null, fechaInicial: isoDe(mes.clave, hoy ?? 1) })
                        : undefined}
                      tituloAgregar={`Nueva campaña en ${banda.nombre}`}
                    >
                      {banda.nombre}
                    </EtiquetaBanda>
                    <Renglones clave={clave}>
                      {renglones.map(({ fila, carril }, i) => (
                        <FilaRejilla
                          key={carril}
                          interna={i < renglones.length - 1}
                          mes={mes}
                          fila={fila}
                          hoy={hoy}
                          editable={editable}
                          onBarra={b => {
                            const guardada = useCalendario.getState().barras[b.id]
                            if (guardada) abrirEditor({ seccion: 'retail', banda: banda.id, carril: guardada.carril, barra: guardada })
                          }}
                          onDiaVacio={d => abrirEditor({ seccion: 'retail', banda: banda.id, carril, barra: null, fechaInicial: isoDe(mes.clave, d) })}
                        />
                      ))}
                    </Renglones>
                  </div>
                )
              })}
            </div>
          ))}
      </MarcoScroll>
    </Seccion>
  )
}
