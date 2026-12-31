'use client'

import { AlertTriangle, CheckCircle2, CircleHelp } from 'lucide-react'
import { fichaDeArchivo, type ArchivoParaFicha, type ContraLoPedido } from '@/lib/calendario/ficha'
import type { Pieza } from '@/lib/calendario/piezas'
import { TEXTO, TEXTO_SUAVE } from './ui'

/** El color de cada veredicto, siempre con su palabra al lado (no solo el
 *  color). «No coincide» en ámbar, como el aviso de siempre: el rojo es de las
 *  marcas y de «Pedir cambios». */
const TONO: Record<ContraLoPedido['estado'], string> = {
  bien: 'bg-emerald-50 text-emerald-900 dark:bg-emerald-500/15 dark:text-emerald-200',
  mal: 'bg-amber-100 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200',
  'sin-medir': 'bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-300',
}

const ICONO = { bien: CheckCircle2, mal: AlertTriangle, 'sin-medir': CircleHelp }

/**
 * La ficha de un archivo que mandó la agencia (31/12/2026, Ivan: «tenemos que
 * ver la información del archivo: si es JPG, PNG, SVG, cuánto mide, cuánto
 * pesa. Es información que precisamos sí o sí porque muchas veces eso llega
 * mal»): el formato, la medida y el peso del ORIGINAL, en una línea con sus
 * rótulos, y abajo cómo quedó contra lo pedido («Coincide · Pedido 1920×416 ·
 * Llegó 1920×416»). Lo que no se sabe (los archivos de antes), «—». La
 * lógica, en lib/calendario/ficha.ts.
 *
 * Va en la revisión, arriba de la pieza (sobre el visor oscuro: toma sus
 * colores del modo oscuro), y en la lista de archivos de cada envío de la
 * tarjeta, que ven igual el equipo y la agencia.
 */
export function FichaDeArchivo({ archivo, piezas, grande = false, className = '' }: {
  archivo: ArchivoParaFicha
  /** Lo pedido, una pieza por medida (`tarea.piezas` del detalle). */
  piezas?: readonly Pieza[]
  /** En la revisión, con la letra del resto del visor; en la lista de la tarjeta, chica. */
  grande?: boolean
  className?: string
}) {
  const ficha = fichaDeArchivo(archivo, piezas ?? [])
  const contra = ficha.contra
  const Icono = contra ? ICONO[contra.estado] : null
  const letra = grande ? 'text-sm' : 'text-xs'
  return (
    <div className={`space-y-1 ${className}`}>
      <dl className={`flex flex-wrap gap-x-4 gap-y-0.5 ${letra}`}>
        <Dato rotulo="Formato" valor={ficha.formato} />
        <Dato rotulo="Medida" valor={ficha.medida} />
        <Dato rotulo="Peso" valor={ficha.peso} />
      </dl>
      {ficha.extensionDistinta && (
        <p className={`${letra} font-medium text-amber-800 dark:text-amber-300`}>
          Es {ficha.formato}, aunque el nombre termina en «{ficha.extensionDistinta}».
        </p>
      )}
      {contra && Icono && (
        <p className={`inline-flex max-w-full flex-wrap items-center gap-x-1.5 gap-y-0.5 rounded px-2 py-0.5 ${letra} ${TONO[contra.estado]}`}>
          <Icono className={`${grande ? 'h-4 w-4' : 'h-3.5 w-3.5'} shrink-0`} aria-hidden />
          <span className="font-semibold">{contra.veredicto}</span>
          {contra.pedido && <><span aria-hidden>·</span><span className="tabular-nums">{contra.pedido}</span></>}
          {contra.llego && <><span aria-hidden>·</span><span className="tabular-nums">{contra.llego}</span></>}
        </p>
      )}
      {contra?.nota && <p className={`${letra} ${TEXTO_SUAVE}`}>{contra.nota}</p>}
      {/* Si el original pesa de más para su pieza (31/12/2026, la nomenclatura): avisa, no frena. */}
      {archivo.nomenclatura?.avisoDePeso && (
        <p className={`${letra} font-medium text-amber-800 dark:text-amber-300`}>{archivo.nomenclatura.avisoDePeso}</p>
      )}
    </div>
  )
}

function Dato({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div className="flex items-baseline gap-1">
      <dt className={TEXTO_SUAVE}>{rotulo}</dt>
      <dd className={`font-semibold tabular-nums ${TEXTO}`}>{valor}</dd>
    </div>
  )
}
