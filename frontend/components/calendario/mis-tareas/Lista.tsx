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
 *
 * Lo fijo (03/12/2026): lo que se desplaza es el <main> del layout, que
 * tiene relleno arriba (pt-3, sm:pt-5, lg:pt-6), y `top-0` pegaba las bandas
 * al borde de ese relleno: por la franja de arriba se veían pasar las filas.
 * El pegado va corrido lo mismo que el relleno (si cambia el relleno del
 * <main>, cambia acá). Desde 1280 los títulos de columna también quedan
 * fijos, y las bandas se pegan abajo de ellos.
 */
const PEGADO_ARRIBA = '-top-3 sm:-top-5 lg:-top-6'
/** Abajo de los títulos de columna (h-9, 36 px), menos el relleno de 24 px
 *  del <main> y 1 px para que las dos líneas queden en una. */
const PEGADO_ABAJO_DE_LOS_TITULOS = 'xl:top-[11px]'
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
      {/* Para los lectores de pantalla, cada celda dice lo suyo («La hace: »). */}
      {conTitulos && (
        <div
          aria-hidden
          className={`sticky z-20 hidden h-9 items-center gap-x-3 rounded-t-[3px] border-b bg-white px-4 text-xs font-semibold dark:bg-slate-900 ${PEGADO_ARRIBA} ${LINEA} ${TEXTO_SUAVE} xl:grid ${COLUMNAS_DE_MIS_TAREAS}`}
        >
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
        <Grupo titulo="Te toca" cuenta={teToca.length} primera={primera === 'teToca' && !vacio ? redondeo : undefined} conTitulos={conTitulos}>
          {teToca.length > 0
            ? filas(teToca)
            // Para que se entienda que no se perdió: hoy no le toca nada.
            : <li className={`px-4 py-3 text-sm ${TEXTO_SUAVE}`}>Nada por ahora.</li>}
        </Grupo>
      )}
      {esperando.length > 0 && (
        <Grupo titulo="Esperando a otros" cuenta={esperando.length} conTitulos={conTitulos}>{filas(esperando)}</Grupo>
      )}
      {hechas.length > 0 && (
        <Grupo
          titulo={<>Hechas <span className={`font-normal ${TEXTO_SUAVE}`}>· últimos 30 días</span></>}
          cuenta={hechas.length}
          primera={primera === 'hechas' && !vacio ? redondeo : undefined}
          plegable={{ abierto: verHechas, onCambiar: onVerHechas }}
          conTitulos={conTitulos}
        >
          {filas(hechas)}
        </Grupo>
      )}
    </div>
  )
}

/** Un grupo: su banda gris (fija arriba al desplazarse) y sus filas. */
function Grupo({ titulo, cuenta, primera, plegable, conTitulos, children }: {
  titulo: ReactNode
  cuenta: number
  /** Es lo primero del recuadro: redondea arriba. 'celular': solo hasta 1280,
   *  donde arriba van los títulos de columna. */
  primera?: 'siempre' | 'celular'
  /** «Hechas»: la banda es un botón que abre y cierra. */
  plegable?: { abierto: boolean; onCambiar: (abierto: boolean) => void }
  /** Arriba están los títulos de columna (desde 1280): la banda se pega abajo de ellos. */
  conTitulos: boolean
  children: ReactNode
}) {
  const id = useId()
  const abierto = plegable ? plegable.abierto : true
  // -mt-px: la línea de arriba se apoya sobre la de lo anterior (una sola línea).
  const banda = `sticky z-10 -mt-px flex min-h-[40px] items-center border-y bg-slate-100 text-sm font-semibold dark:bg-slate-800 ${LINEA} ${TEXTO} `
    + `${PEGADO_ARRIBA} ${conTitulos ? PEGADO_ABAJO_DE_LOS_TITULOS : ''} `
    + `${primera === 'siempre' ? 'rounded-t-[3px]' : primera === 'celular' ? 'rounded-t-[3px] xl:rounded-t-none' : ''} `
    + `${plegable && !abierto ? 'rounded-b-[3px] border-b-0' : ''}`
  // El espacio antes de la cantidad, de verdad: si no, se anunciaba «Te toca6».
  const cantidad = <>{' '}<span className={`ml-1 font-normal tabular-nums ${TEXTO_SUAVE}`}>{cuenta}</span></>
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
            {/* El título y la cantidad en un mismo span: entre dos hijos de un
                flex el espacio no queda. */}
            <span>{titulo}{cantidad}</span>
          </button>
        ) : (
          <span className="px-4">{titulo}{cantidad}</span>
        )}
      </h2>
      {abierto && <ul>{children}</ul>}
    </section>
  )
}
