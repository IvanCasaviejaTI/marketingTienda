'use client'

import { useEffect, useRef, useState } from 'react'
import { BookOpen, Loader2, X } from 'lucide-react'
import { useNomenclatura } from '@/store/nomenclatura'
import {
  KV, formatosParaLeer, pesoLegible, type MaterialDeNomenclatura, type PiezaDeNomenclatura, type TablaDeNomenclatura,
} from '@/lib/calendario/nomenclatura'
import { Aviso, Boton, LINEA, TEXTO, TEXTO_SUAVE, claseDeBoton } from './ui'

/**
 * «Nomenclatura» (31/12/2026, Ivan: «como una pequeña biblia para la agencia
 * (…) que la sigan sí o sí»). Un botón en el tablero, para la agencia y el
 * equipo, y un link en el formulario de entrega: abre la guía de cómo se llama
 * cada archivo que se entrega. Todo lo que dice (los códigos, las medidas, los
 * formatos y los ejemplos) lo manda el servidor, armado del catálogo
 * (GET /calendario/nomenclatura): es la misma tabla con la que la plataforma
 * controla lo que se sube, así la guía nunca dice otra cosa.
 */
export function BotonNomenclatura({ como = 'boton', className = '' }: {
  /** 'boton' en el tablero; 'link' adentro del formulario. */
  como?: 'boton' | 'link'
  className?: string
}) {
  const [abierta, setAbierta] = useState(false)
  const boton = useRef<HTMLButtonElement>(null)
  function cerrar() {
    setAbierta(false)
    boton.current?.focus()
  }
  return (
    <>
      {como === 'boton' ? (
        <button
          ref={boton}
          type="button"
          onClick={() => setAbierta(true)}
          aria-haspopup="dialog"
          className={`btn-secondary inline-flex min-h-[44px] sm:min-h-[40px] ${className}`}
        >
          <BookOpen size={16} className="text-brand-600 dark:text-brand-300" aria-hidden />
          Nomenclatura
        </button>
      ) : (
        <button
          ref={boton}
          type="button"
          onClick={() => setAbierta(true)}
          aria-haspopup="dialog"
          className={claseDeBoton('link', `-ml-2 ${className}`)}
        >
          Cómo se nombran los archivos
        </button>
      )}
      {abierta && <VentanaNomenclatura onCerrar={cerrar} />}
    </>
  )
}

/** La guía en una ventana: Escape, la ✕ o tocar afuera la cierran. */
function VentanaNomenclatura({ onCerrar }: { onCerrar: () => void }) {
  const { tabla, error, reintentar } = useNomenclatura()
  const titulo = useRef<HTMLHeadingElement>(null)
  useEffect(() => { titulo.current?.focus() }, [])
  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 sm:items-center sm:p-4"
      onMouseDown={e => { if (e.target === e.currentTarget) { e.preventDefault(); onCerrar() } }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="nomenclatura-titulo"
        onKeyDown={e => { if (e.key === 'Escape') { e.stopPropagation(); onCerrar() } }}
        className="max-h-[92dvh] w-full animate-scale-in overflow-y-auto overscroll-contain rounded-t-2xl bg-white p-4 pb-[max(1rem,env(safe-area-inset-bottom))] shadow-xl dark:bg-slate-900 sm:max-w-3xl sm:rounded-2xl sm:p-6"
      >
        <div className="mb-4 flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <h2 id="nomenclatura-titulo" ref={titulo} tabIndex={-1} className={`text-lg font-bold outline-none ${TEXTO}`}>
              Nomenclatura
            </h2>
            <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>
              Cómo se llama cada archivo que se entrega. Con el nombre, la plataforma sabe qué pieza es y mira si mide
              lo que tiene que medir y si va en su formato.
            </p>
          </div>
          <button type="button" onClick={onCerrar} className="boton-icono -mr-2 -mt-1" aria-label="Cerrar la nomenclatura">
            <X className="h-5 w-5" />
          </button>
        </div>
        {tabla ? (
          <GuiaNomenclatura tabla={tabla} />
        ) : error ? (
          <Aviso tono="atencion" titulo="No se pudo traer la nomenclatura">
            <p>Revisá la conexión.</p>
            <Boton onClick={reintentar} className="mt-2">Probar de nuevo</Boton>
          </Aviso>
        ) : (
          <p role="status" className={`flex items-center gap-2 text-sm ${TEXTO_SUAVE}`}>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Trayendo la nomenclatura…
          </p>
        )}
      </div>
    </div>
  )
}

/** «1920×416 px · JPG, PNG o WebP»: lo que se controla de una pieza. */
function queSeControla(p: PiezaDeNomenclatura): string {
  return [
    p.medida, p.formatos.length > 0 ? formatosParaLeer(p.formatos) : null,
    p.pesoAviso ? `menos de ${pesoLegible(p.pesoAviso)}` : null,
  ].filter(Boolean).join(' · ')
}

/** «un banner web, 500 KB; un banner mobile, 300 KB…»: desde cuánto avisa
 *  cada clase de pieza que pesa de más, sacado de la tabla (31/12/2026). */
function avisosDePeso(tabla: TablaDeNomenclatura): string[] {
  const vistos = new Map<string, number>()
  for (const p of tabla.piezas) {
    if (p.pesoAviso && p.pesoAvisoPara && !vistos.has(p.pesoAvisoPara)) vistos.set(p.pesoAvisoPara, p.pesoAviso)
  }
  return [...vistos].map(([para, umbral]) => `${para}, ${pesoLegible(umbral)}`)
}

/** El ejemplo del patrón, con cada parte de su color. */
function Patron() {
  return (
    <p className="break-all rounded bg-slate-100 px-3 py-2.5 font-mono text-[15px] leading-relaxed text-slate-900 dark:bg-slate-800 dark:text-slate-100">
      <span className="font-semibold text-brand-700 dark:text-brand-300">BANNER-HEADER-WEB</span>
      <span className="text-slate-500">_</span>
      <span className="font-semibold text-emerald-700 dark:text-emerald-400">Ciberlunes</span>
      <span className="text-slate-500">_</span>
      <span className="font-semibold text-amber-700 dark:text-amber-400">2026-11</span>
      <span className="text-slate-500 dark:text-slate-400">_SKU580735</span>
      <span className="text-slate-500">.jpg</span>
    </p>
  )
}

/** Un material con sus piezas: el código, la pieza y lo que se controla. */
function Material({ material, piezas, abierto }: {
  material: MaterialDeNomenclatura
  piezas: PiezaDeNomenclatura[]
  abierto: boolean
}) {
  return (
    <details open={abierto} className={`group border-b ${LINEA} py-2`}>
      <summary className="flex min-h-[44px] cursor-pointer list-none items-center gap-2 sm:min-h-[36px]">
        <span aria-hidden className="text-slate-500 transition-transform group-open:rotate-90">›</span>
        <code className={`font-mono text-sm font-bold ${TEXTO}`}>{material.codigo}</code>
        <span className={`text-sm ${TEXTO_SUAVE}`}>
          {material.nombre}
          {material.mundos?.length ? ' · solo Redexpres' : ''}
        </span>
      </summary>
      <ul className="mt-1 grid gap-x-6 gap-y-2 pb-1 pl-5 sm:grid-cols-2">
        {piezas.map(p => (
          <li key={p.codigo} className="min-w-0">
            <code className={`break-all font-mono text-[13px] font-semibold ${TEXTO}`}>{p.codigo}</code>
            <p className={`text-xs leading-snug ${TEXTO_SUAVE}`}>
              {p.nombre}
              {queSeControla(p) ? ` · ${queSeControla(p)}` : ''}
            </p>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** Lo de adentro de la guía (sin la ventana): se arma con la tabla del servidor. */
export function GuiaNomenclatura({ tabla }: { tabla: TablaDeNomenclatura }) {
  const piezasDe = (codigo: string) => tabla.piezas.filter(p => p.material === codigo)
  const materiales = tabla.materiales.filter(m => m.codigo !== KV)
  const kv = tabla.piezas.find(p => p.codigo === KV)
  return (
    <div className="space-y-6">
      <section aria-labelledby="nom-patron" className="space-y-2">
        <h3 id="nom-patron" className={`text-base font-semibold ${TEXTO}`}>El nombre, en cuatro partes</h3>
        <Patron />
        <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-800 dark:text-slate-200">
          <li>
            <span className="font-semibold text-brand-700 dark:text-brand-300">Material y pieza</span>, con WEB o MOBILE
            si la pieza tiene las dos medidas. Los códigos están abajo.
          </li>
          <li><span className="font-semibold text-emerald-700 dark:text-emerald-400">La acción</span>, como se llama en el calendario.</li>
          <li><span className="font-semibold text-amber-700 dark:text-amber-400">El año y el mes</span> de la acción: 2026-11.</li>
          <li>
            Si la tarjeta lo pide, <span className="font-semibold">el SKU</span> del producto. Si van varias de la misma
            pieza, un detalle corto al final: _tapa, _opcion-B.
          </li>
        </ol>
        <p className={`text-sm ${TEXTO_SUAVE}`}>
          Las partes van separadas con guion bajo (_) y, adentro de cada una, con guiones (-). Las mayúsculas, las
          tildes y los espacios no importan: la plataforma lo entiende igual y lo deja prolijo, con la acción y el mes
          de la tarjeta.
        </p>
      </section>

      {tabla.ejemplos && tabla.ejemplos.length > 0 && (
        <section aria-labelledby="nom-ejemplos" className="space-y-2">
          <h3 id="nom-ejemplos" className={`text-base font-semibold ${TEXTO}`}>Ejemplos</h3>
          <ul className="space-y-2">
            {tabla.ejemplos.map(e => (
              <li key={e.nombre} className="min-w-0">
                <code className={`break-all font-mono text-sm font-semibold ${TEXTO}`}>{e.nombre}</code>
                <p className={`text-xs leading-snug ${TEXTO_SUAVE}`}>{e.explica}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="nom-mal" className="space-y-2">
        <h3 id="nom-mal" className={`text-base font-semibold ${TEXTO}`}>Si un nombre está mal</h3>
        <Aviso tono="atencion" titulo="Si no dice qué pieza es, no se puede mandar así">
          Elegís la pieza en «¿Qué pieza es?», abajo de los archivos, y la plataforma le pone el nombre.
        </Aviso>
        <Aviso titulo="Si mide distinto de lo que dice, o va en otro formato">
          La plataforma te avisa antes de mandar. Se puede mandar igual (un boceto, una parte) y queda anotado para
          quien revisa.
        </Aviso>
        {avisosDePeso(tabla).length > 0 && (
          <Aviso titulo="Si pesa mucho">
            Te avisa y se puede mandar igual. Lo recomendable es menos de: {avisosDePeso(tabla).join('; ')}. Lo
            impreso (cenefas, POP) no tiene tope.
          </Aviso>
        )}
      </section>

      <section aria-labelledby="nom-codigos">
        <h3 id="nom-codigos" className={`text-base font-semibold ${TEXTO}`}>Los códigos</h3>
        <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>Cada material con sus piezas, la medida y el formato en que va.</p>
        <div className={`mt-2 border-t ${LINEA}`}>
          {materiales.map((m, i) => (
            <Material key={m.codigo} material={m} piezas={piezasDe(m.codigo)} abierto={i === 0} />
          ))}
        </div>
        {kv && (
          <p className="mt-3 text-sm text-slate-800 dark:text-slate-200">
            <code className="font-mono font-semibold">{kv.codigo}</code>
            <span className={TEXTO_SUAVE}> · {kv.nombre}, en cualquier tarjeta: el primer envío de una acción.</span>
          </p>
        )}
        <p className={`mt-3 break-all font-mono text-xs ${TEXTO_SUAVE}`}>{tabla.patron}</p>
      </section>
    </div>
  )
}
