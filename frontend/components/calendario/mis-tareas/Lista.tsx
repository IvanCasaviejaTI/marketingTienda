'use client'

import { useId, type ReactNode } from 'react'
import { ChevronRight } from 'lucide-react'
import { LINEA, RECUADRO, TEXTO, TEXTO_SUAVE } from '@/components/calendario/entregas/ui'
import type { FilaDeMisTareas, GruposDeMisTareas, TareaDeMisTareas } from '@/lib/calendario/mis-tareas'
import type { EstadoTarea } from '@/lib/calendario/tipos'
import { COLUMNAS_DE_MIS_TAREAS, Fila } from './Fila'

/**
 * La lista de Mis tareas (02/12/2026): un solo recuadro a todo el ancho, una
 * fila por tarea y bandas grises por grupo («Te toca», «Esperando a otros» y,
 * plegadas, «Hechas»), como «My issues» de Linear. Ivan: «toda esta vista no
 * aprovecha el tamaño total de la pantalla y además el diseño está super IA».
 *
 * Solo muestra: recibe los grupos y lo que hace cada botón (la página trae
 * los datos, tilda y cambia el estado). Sin overflow-hidden: rompería las
 * bandas fijas arriba al desplazarse.
 */
export function Lista({ grupos, hoy, nombreDeTipo, verHechas, onVerHechas, onTildar, onEstado, onAbrir, vacio }: {
  grupos: GruposDeMisTareas
  hoy: string
  nombreDeTipo: (clave: string | null) => string | null
  verHechas: boolean
  onVerHechas: (ver: boolean) => void
  onTildar: (t: TareaDeMisTareas) => void
  onEstado: (t: TareaDeMisTareas, estado: EstadoTarea) => void
  onAbrir: (tareaId: string) => void
  /** La frase de vacío, en el lugar de la lista. */
  vacio?: ReactNode
}) {
  const { teToca, esperando, hechas } = grupos
  const abiertas = teToca.length + esperando.length
  const filas = (lista: FilaDeMisTareas[]) => lista.map(f => (
    <Fila key={f.id} fila={f} hoy={hoy} nombreDeTipo={nombreDeTipo(f.tipo)} onTildar={onTildar} onEstado={onEstado} onAbrir={onAbrir} />
  ))
  // Los títulos de columna, solo si hay filas a la vista: con todo hecho y
  // plegado no hay columnas que nombrar.
  const conTitulos = abiertas > 0 || (hechas.length > 0 && verHechas)
  // La primera banda redondea arriba si no tiene los títulos de columna
  // encima, y la última abajo, cerrada: sin overflow-hidden, el gris taparía
  // la esquina.
  const primera: 'teToca' | 'esperando' | 'hechas' = abiertas > 0 ? 'teToca' : 'hechas'
  const redondeo = conTitulos ? 'celular' : 'siempre'

  return (
    <div className={RECUADRO}>
      {conTitulos && (
        <div aria-hidden className={`hidden gap-x-3 border-b px-4 py-2 text-xs font-semibold ${LINEA} ${TEXTO_SUAVE} xl:grid ${COLUMNAS_DE_MIS_TAREAS}`}>
          <span />
          <span>Tarea</span>
          <span className="hidden 2xl:block">Acción</span>
          <span>Qué sigue</span>
          <span>La hace</span>
          <span className="text-right">Vence</span>
        </div>
      )}

      {vacio}

      {abiertas > 0 && (
        <Grupo titulo="Te toca" cuenta={teToca.length} primera={primera === 'teToca' && !vacio ? redondeo : undefined}>
          {teToca.length > 0
            ? filas(teToca)
            // Para que se entienda que no se perdió: hoy no le toca nada.
            : <li className={`px-4 py-3 text-sm ${TEXTO_SUAVE}`}>Nada por ahora.</li>}
        </Grupo>
      )}
      {esperando.length > 0 && (
        <Grupo titulo="Esperando a otros" cuenta={esperando.length}>{filas(esperando)}</Grupo>
      )}
      {hechas.length > 0 && (
        <Grupo
          titulo={<>Hechas <span className={`font-normal ${TEXTO_SUAVE}`}>· últimos 30 días</span></>}
          cuenta={hechas.length}
          primera={primera === 'hechas' && !vacio ? redondeo : undefined}
          plegable={{ abierto: verHechas, onCambiar: onVerHechas }}
        >
          {filas(hechas)}
        </Grupo>
      )}
    </div>
  )
}

/** Un grupo: su banda gris (fija arriba al desplazarse) y sus filas. */
function Grupo({ titulo, cuenta, primera, plegable, children }: {
  titulo: ReactNode
  cuenta: number
  /** Es lo primero del recuadro: redondea arriba. 'celular': solo hasta 1280,
   *  donde arriba van los títulos de columna. */
  primera?: 'siempre' | 'celular'
  /** «Hechas»: la banda es un botón que abre y cierra. */
  plegable?: { abierto: boolean; onCambiar: (abierto: boolean) => void }
  children: ReactNode
}) {
  const id = useId()
  const abierto = plegable ? plegable.abierto : true
  // -mt-px: la línea de arriba se apoya sobre la de lo anterior (una sola línea).
  const banda = `sticky top-0 z-10 -mt-px flex min-h-[40px] items-center border-y bg-slate-100 text-sm font-semibold dark:bg-slate-800 ${LINEA} ${TEXTO} `
    + `${primera === 'siempre' ? 'rounded-t-[3px]' : primera === 'celular' ? 'rounded-t-[3px] xl:rounded-t-none' : ''} `
    + `${plegable && !abierto ? 'rounded-b-[3px] border-b-0' : ''}`
  const cantidad = <span className={`ml-2 font-normal tabular-nums ${TEXTO_SUAVE}`}>{cuenta}</span>
  return (
    <section aria-labelledby={id}>
      <h2 id={id} className={banda}>
        {plegable ? (
          <button
            type="button"
            onClick={() => plegable.onCambiar(!abierto)}
            aria-expanded={abierto}
            className="flex min-h-[44px] w-full items-center gap-1.5 px-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500 md:min-h-[40px]"
          >
            <ChevronRight className={`-ml-1 h-4 w-4 shrink-0 text-slate-600 transition-transform duration-150 dark:text-slate-400 ${abierto ? 'rotate-90' : ''}`} aria-hidden />
            <span>{titulo}</span>
            {cantidad}
          </button>
        ) : (
          <span className="px-4">{titulo}{cantidad}</span>
        )}
      </h2>
      {abierto && <ul>{children}</ul>}
    </section>
  )
}
