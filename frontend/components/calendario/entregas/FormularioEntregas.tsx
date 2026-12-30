'use client'

import { useState } from 'react'
import { ArrowDown, ArrowUp, Plus, X } from 'lucide-react'
import { CampoDetalle } from '../FormularioDeTarea'
import { ModalDeOpciones } from '../OpcionesDelTipo'
import { hayQueElegir, type PedidoEditable } from '@/lib/calendario/cambiar-pedido'
import { pedidoEnLista, type TipoDeTarea } from '@/lib/calendario/tipos-de-tarea'
import type { Persona } from '@/lib/calendario/tipos'

/**
 * «Cambiar el pedido, las fases o quiénes aprueban», desde la ficha de una
 * tarjeta: lo que se pidió, con los mismos campos y palabras del formulario
 * con el que se creó (FormularioDeTarea: ¿Qué se pide? con lo tildado y sus
 * datos, «Detalle (opcional)» y «Vence el (opcional)»), ya completos con lo
 * que tiene la tarjeta; y abajo, las fases y quiénes aprueban, en orden.
 *
 * Hasta el 30/12/2026 abría el formulario de antes, por tipo de pieza (H-054
 * del cuaderno): «Tipo de pieza: … Banner web…», «Medidas» y «Desde/Hasta»
 * vacías aunque la tarea vencía en una fecha, «Formato: Elegí…» aunque la
 * tarjeta decía 1:1 y el pedido mezclado con lo escrito en «Qué se necesita
 * (texto libre)». «Parece otro pedido; no se sabe qué vale.»
 *
 * Lo que cargó ese formulario de antes (medidas, fechas…) y no tiene lugar
 * acá se muestra tal cual en «Lo que se pidió», de solo lectura: no se pierde.
 * Qué se manda al guardar (solo lo que se tocó) lo arma
 * lib/calendario/cambiar-pedido.ts. Las fases que ya tienen versiones no se
 * pueden sacar ni mover: el servidor tampoco lo deja (ver plan_de_fases).
 */

function mover<T>(lista: T[], i: number, paso: number): T[] {
  const j = i + paso
  if (j < 0 || j >= lista.length) return lista
  const copia = [...lista]
  ;[copia[i], copia[j]] = [copia[j], copia[i]]
  return copia
}

const BOTON_CHICO =
  'flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 active:scale-95 disabled:pointer-events-none disabled:opacity-30 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'

export function FormularioEntregas({
  valor, onCambiar, nombreDelPedido, otraCosa, tipo, pedidoDelServidor, catalogo, deAntes,
  personas, responsableId, usuarioId, idDetalle, skuFijo = false,
}: {
  valor: PedidoEditable
  onCambiar: (c: PedidoEditable) => void
  /** Cómo se llama lo que se pidió: «Banners», «Redes sociales», «Otra cosa». */
  nombreDelPedido: string
  /** Se pidió «Otra cosa»: sin tipo, lo que se pide va en el detalle. */
  otraCosa: boolean
  /** El tipo de tarea con que se pidió, del catálogo (null: «Otra cosa», o
   *  el catálogo todavía no llegó, falló o ya no tiene ese tipo). */
  tipo: TipoDeTarea | null
  /** Sin ese tipo a mano (el catálogo falló): lo pedido como lo escribió el
   *  servidor («Banners: Header (web 1920×416…)»), para leer. */
  pedidoDelServidor: string | null
  /** Cómo viene el catálogo de tipos, si la tarjeta tiene un tipo. */
  catalogo: { cargando: boolean; error: boolean; reintentar: () => void }
  /** Lo que se cargó con el formulario de antes (o con un tipo que ya no
   *  está en el catálogo): se muestra tal cual, de solo lectura. */
  deAntes: { nombre: string; valor: string }[]
  personas: Persona[]
  responsableId: number | null
  usuarioId: number | null
  idDetalle: string
  /** El SKU lo pide el tipo de tarea (Destacados): el casillero va tildado y
   *  no se puede destildar. */
  skuFijo?: boolean
}) {
  const set = (cambios: Partial<PedidoEditable>) => onCambiar({ ...valor, ...cambios })
  const nombreDe = (id: number) => personas.find(p => p.id === id)?.nombre ?? 'Alguien que ya no ve este calendario'
  // Una cuenta externa (la agencia) entrega, no aprueba: no se ofrece.
  const disponibles = personas.filter(p => !p.externo && !valor.aprobadores.includes(p.id) && p.id !== responsableId)

  return (
    <div className="space-y-5">
      <div className="space-y-3">
        <QueSePidio
          nombre={nombreDelPedido}
          otraCosa={otraCosa}
          tipo={tipo}
          pedidoDelServidor={pedidoDelServidor}
          catalogo={catalogo}
          opciones={valor.opciones}
          detalles={valor.detalles}
          onCambiar={cambios => set(cambios)}
        />

        {deAntes.length > 0 && (
          // H-054: lo de antes no se pierde ni se cambia sin querer.
          <div className="rounded-xl border border-slate-300 bg-slate-50 px-3 py-2.5 dark:border-slate-700 dark:bg-slate-800/50">
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Lo que se pidió</p>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Se cargó antes y queda como está. Si hay que cambiar algo, escribilo en el detalle.
            </p>
            {/* En el teléfono, el nombre arriba del valor: en dos columnas un
                link largo se cortaba letra por letra. */}
            <dl className="mt-2 space-y-1.5 text-sm leading-snug sm:grid sm:grid-cols-[minmax(0,8rem)_minmax(0,1fr)] sm:gap-x-3 sm:gap-y-1 sm:space-y-0">
              {deAntes.map((f, i) => (
                <div key={`${i}-${f.nombre}`} className="sm:contents">
                  <dt className="text-xs text-slate-600 dark:text-slate-400 sm:text-sm">{f.nombre}</dt>
                  <dd className="min-w-0 whitespace-pre-line break-words text-slate-900 dark:text-slate-100">{f.valor}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        <CampoDetalle id={idDetalle} valor={valor.detalle} onCambiar={v => set({ detalle: v })} />

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="etiqueta-campo">Vence el (opcional)</span>
            <input
              type="date"
              min="2000-01-01"
              max="2100-12-31"
              value={valor.vence}
              onChange={e => set({ vence: e.target.value })}
              className="campo"
            />
          </label>
        </div>
      </div>

      {/* El SKU de cada archivo (02/12/2026, Ivan: «si son una tarea de
          destacados, OBLIGADAMENTE DEBEN PONER EL SKU del producto»). En
          Destacados lo pide el tipo: tildado y gris. */}
      {valor.pideSku !== undefined && (
        <label className={`flex items-start gap-2.5 ${skuFijo ? 'cursor-default' : 'cursor-pointer'}`}>
          <input
            type="checkbox"
            checked={skuFijo || valor.pideSku}
            disabled={skuFijo}
            onChange={e => set({ pideSku: e.target.checked })}
            className="mt-0.5 h-5 w-5 shrink-0 accent-brand-600 disabled:opacity-60"
          />
          <span className="min-w-0">
            <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">
              Cada archivo lleva el SKU del producto
            </span>
            <span className="block text-xs text-slate-500 dark:text-slate-400">
              {skuFijo ? 'Siempre en Destacados.' : 'La agencia no puede mandar sin el SKU de cada archivo.'}
            </span>
          </span>
        </label>
      )}

      <fieldset>
        <legend className="mb-1 text-sm font-bold text-slate-900 dark:text-slate-100">Fases</legend>
        <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">
          Se trabajan en orden: la siguiente arranca cuando se aprueba la anterior.
        </p>
        <ol className="space-y-1.5">
          {valor.fases.map((f, i) => (
            <li key={f.id ?? `nueva-${i}`} className="flex items-center gap-1.5">
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-xs font-bold text-slate-600 dark:bg-slate-800 dark:text-slate-300">{i + 1}</span>
              <input
                value={f.nombre}
                onChange={e => set({ fases: valor.fases.map((x, j) => (j === i ? { ...x, nombre: e.target.value } : x)) })}
                aria-label={`Nombre de la fase ${i + 1}`}
                maxLength={80}
                className="campo min-w-0 flex-1"
              />
              <button type="button" className={BOTON_CHICO} aria-label={`Subir la fase ${i + 1}`} title="Subir"
                disabled={i === 0 || f.bloqueada || valor.fases[i - 1]?.bloqueada}
                onClick={() => set({ fases: mover(valor.fases, i, -1) })}>
                <ArrowUp className="h-4 w-4" />
              </button>
              <button type="button" className={BOTON_CHICO} aria-label={`Bajar la fase ${i + 1}`} title="Bajar"
                disabled={i === valor.fases.length - 1 || f.bloqueada}
                onClick={() => set({ fases: mover(valor.fases, i, 1) })}>
                <ArrowDown className="h-4 w-4" />
              </button>
              <button type="button" className={`${BOTON_CHICO} hover:!bg-rose-50 hover:!text-rose-600 dark:hover:!bg-rose-500/10`}
                aria-label={`Sacar la fase ${f.nombre || i + 1}`}
                title={f.bloqueada ? 'Ya tiene versiones entregadas: no se puede sacar' : 'Sacar la fase'}
                disabled={f.bloqueada || valor.fases.length === 1}
                onClick={() => set({ fases: valor.fases.filter((_, j) => j !== i) })}>
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ol>
        {valor.fases.length < 8 && (
          <button
            type="button"
            onClick={() => set({ fases: [...valor.fases, { nombre: '' }] })}
            className="mt-2 flex min-h-[40px] items-center gap-1.5 rounded-xl px-2 text-sm font-semibold text-brand-700 transition hover:bg-brand-50 dark:text-brand-200 dark:hover:bg-brand-500/10"
          >
            <Plus className="h-4 w-4" /> Agregar fase
          </button>
        )}
      </fieldset>

      <fieldset>
        <legend className="mb-1 text-sm font-bold text-slate-900 dark:text-slate-100">Quiénes aprueban, en orden</legend>
        <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">
          Cada versión la revisa primero el 1, después el 2… Si cualquiera pide cambios, vuelve a quien entrega.
        </p>
        {valor.aprobadores.length > 0 && (
          <ol className="mb-2 space-y-1.5">
            {valor.aprobadores.map((id, i) => (
              <li key={id} className="flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white py-1 pl-2.5 pr-1 dark:border-slate-700 dark:bg-slate-900">
                <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-100 text-xs font-bold text-brand-700 dark:bg-brand-500/20 dark:text-brand-200">{i + 1}</span>
                <span className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-800 dark:text-slate-100">
                  {nombreDe(id)}{id === usuarioId ? ' (vos)' : ''}
                </span>
                <button type="button" className={BOTON_CHICO} aria-label={`Subir a ${nombreDe(id)}`} title="Antes"
                  disabled={i === 0} onClick={() => set({ aprobadores: mover(valor.aprobadores, i, -1) })}>
                  <ArrowUp className="h-4 w-4" />
                </button>
                <button type="button" className={BOTON_CHICO} aria-label={`Bajar a ${nombreDe(id)}`} title="Después"
                  disabled={i === valor.aprobadores.length - 1} onClick={() => set({ aprobadores: mover(valor.aprobadores, i, 1) })}>
                  <ArrowDown className="h-4 w-4" />
                </button>
                <button type="button" className={`${BOTON_CHICO} hover:!bg-rose-50 hover:!text-rose-600 dark:hover:!bg-rose-500/10`}
                  aria-label={`Sacar a ${nombreDe(id)} de la cadena`} title="Sacar"
                  onClick={() => set({ aprobadores: valor.aprobadores.filter(x => x !== id) })}>
                  <X className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ol>
        )}
        {valor.aprobadores.length < 6 && (
          <select
            value=""
            onChange={e => { if (e.target.value) set({ aprobadores: [...valor.aprobadores, Number(e.target.value)] }) }}
            aria-label="Agregar a alguien que aprueba"
            className="campo"
          >
            <option value="">{valor.aprobadores.length === 0 ? 'Elegí quién aprueba primero…' : 'Agregar a alguien más…'}</option>
            {disponibles.map(p => <option key={p.id} value={p.id}>{p.nombre}{p.id === usuarioId ? ' (vos)' : ''}</option>)}
          </select>
        )}
      </fieldset>
    </div>
  )
}

/**
 * ¿Qué se pide?, como quedó al crear la tarjeta: el tipo que se eligió (solo
 * ese: no se ofrecen otros, que serían otro pedido) con cada pieza tildada y
 * su medida, y sus datos (el CTA…). «Cambiar» abre el mismo cuadro que al
 * crearla, con lo tildado ya tildado.
 */
function QueSePidio({ nombre, otraCosa, tipo, pedidoDelServidor, catalogo, opciones, detalles, onCambiar }: {
  nombre: string
  otraCosa: boolean
  tipo: TipoDeTarea | null
  pedidoDelServidor: string | null
  catalogo: { cargando: boolean; error: boolean; reintentar: () => void }
  opciones: string[]
  detalles: Record<string, string>
  onCambiar: (cambios: Pick<PedidoEditable, 'opciones'> | Pick<PedidoEditable, 'detalles'>) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const lista = tipo ? pedidoEnLista(tipo, opciones, detalles) : null
  const elegible = hayQueElegir(tipo)
  return (
    // min-w-0: un <fieldset> no se achica por debajo de su contenido.
    <fieldset className="min-w-0">
      <legend className="etiqueta-campo">¿Qué se pide?</legend>
      <div className="flex items-start gap-2 rounded-xl border border-brand-200 bg-white px-3 py-2 dark:border-brand-500/30 dark:bg-slate-900">
        <div className="min-w-0 flex-1 text-sm">
          <p className="font-semibold text-slate-900 dark:text-slate-100">{nombre}</p>
          {otraCosa ? (
            // Antes que el tipo: la «Otra cosa» de una tarjeta sin acción se
            // guarda como «Otro», que está en el catálogo.
            <p className="text-xs text-slate-600 dark:text-slate-400">Lo que se pide va en el detalle.</p>
          ) : catalogo.cargando ? (
            <div className="skeleton mt-1 h-4 w-40 rounded" />
          ) : lista ? (
            <>
              {/* Cada pieza con su medida abajo, en gris (como en «Lo que se
                  pidió» de la tarjeta): al lado no entraba en el teléfono y
                  la medida se cortaba a la mitad. Desde 640 px, en dos columnas. */}
              {lista.items.length > 0 && (
                <ul className="mt-1 grid gap-x-6 gap-y-1.5 text-slate-800 dark:text-slate-200 sm:grid-cols-2">
                  {lista.items.map(p => (
                    <li key={p.nombre} className="min-w-0 leading-snug">
                      <span className="block break-words">{p.nombre}</span>
                      {p.medida && <span className="block text-xs tabular-nums text-slate-500 dark:text-slate-400">{p.medida}</span>}
                    </li>
                  ))}
                </ul>
              )}
              {lista.datos.length > 0 && (
                <ul className="mt-1.5 space-y-0.5 text-slate-800 dark:text-slate-200">
                  {lista.datos.map(d => (
                    <li key={d.nombre} className="break-words">
                      <span className="text-slate-500 dark:text-slate-400">{d.nombre}:</span> {d.valor}
                    </li>
                  ))}
                </ul>
              )}
            </>
          ) : tipo ? (
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {tipo.opciones.length > 0 ? 'Todavía no elegiste nada' : 'Sin datos de más'}
            </p>
          ) : pedidoDelServidor ? (
            <p className="mt-0.5 whitespace-pre-line break-words text-slate-700 dark:text-slate-300">{pedidoDelServidor}</p>
          ) : null}
        </div>
        {elegible && (
          <button
            type="button"
            onClick={() => setAbierto(true)}
            className="min-h-[36px] shrink-0 rounded-lg px-2 text-xs font-semibold text-brand-700 hover:bg-brand-50 dark:text-brand-200 dark:hover:bg-brand-500/10"
          >
            Cambiar
          </button>
        )}
      </div>
      {catalogo.error && !tipo && (
        <button type="button" onClick={catalogo.reintentar} className="mt-1 text-sm font-semibold text-brand-700 underline dark:text-brand-200">
          No se pudieron traer los tipos. Probar de nuevo
        </button>
      )}
      {abierto && tipo && (
        <ModalDeOpciones
          tipo={tipo}
          opciones={opciones}
          detalles={detalles}
          onAlternar={o => onCambiar({ opciones: opciones.includes(o) ? opciones.filter(x => x !== o) : [...opciones, o] })}
          onAgregarOtra={texto => {
            const o = texto.trim()
            if (o && !opciones.some(x => x.toLocaleLowerCase('es') === o.toLocaleLowerCase('es'))) onCambiar({ opciones: [...opciones, o] })
          }}
          onDetalle={(k, v) => onCambiar({ detalles: { ...detalles, [k]: v } })}
          onCerrar={() => setAbierto(false)}
        />
      )}
    </fieldset>
  )
}
