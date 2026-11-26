'use client'

import { Fragment, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { seAproboSinEllas, type DetalleEntregas, type Version } from '@/lib/calendario/entregas'
import { loQueFaltaba, primeras } from '@/lib/calendario/piezas'
import { Aviso, Seccion } from './ui'

/**
 * Las piezas del pedido que no venían en una ronda, y por qué (21/11/2026).
 * La ven quien aprueba (al revisar, en el costado) y la agencia (en la ficha
 * de la ronda). Lo que falta lo vio la plataforma por las medidas al
 * entregar, y el porqué lo escribió quien entregó (lib/calendario/piezas.ts).
 * Si no faltaba nada, no se muestra.
 *
 * Fue una línea en ámbar con todo seguido, que con muchas piezas se salía de
 * la pantalla (Ivan, 21/11/2026: "no tiene un formato bonito de ver ni
 * nada"), y después una caja roja con un triángulo y una pastilla por pieza
 * (24/11/2026). Ivan, el 26/11/2026, al abrir una tarjeta de verdad: ese
 * recuadro rojo «⚠ Faltan 6 piezas del pedido» no es para la tarjeta, y la
 * tarjeta estaba «tosca». Mandar una parte es lo normal (primero el key
 * visual, después las adaptaciones), así que ahora es un aviso tranquilo: la
 * raya ámbar a la izquierda (mirá esto), el título, las piezas en texto
 * corrido (las primeras y «Ver todas») y lo que dijo quien entregó. Sin rojo,
 * sin triángulo y sin pastillas. `enPanel`: adentro del panel del Revisor,
 * como una parte más, sin la raya.
 *
 * Si la versión se aprobó, ya no falta: se aprobó sin esas piezas, y se dice
 * así, con la raya gris («Se aprobó sin 1 pieza del pedido»). H-023 de la
 * auditoría del 25/11/2026: arriba decía «Finalizada: se aprobó la entrega»
 * y abajo, en rojo, «Falta 1 pieza del pedido».
 */
export function LoQueFalta({ detalle, version, className = '', enPanel = false }: {
  detalle: DetalleEntregas
  version: Version
  className?: string
  enPanel?: boolean
}) {
  const { t } = useTranslation()
  const [todas, setTodas] = useState(false)
  // Si la hace alguien de Tienda, lo dice esa persona; si no, la agencia.
  const hace = detalle.tarea.quienLaHace
  const deTienda = hace?.tipo === 'tienda' && version.subidaPor != null ? detalle.personas[String(version.subidaPor)] : null
  const falta = loQueFaltaba(version.faltan, version.porQueFaltan, deTienda || 'La agencia')
  if (!falta) return null
  const seAprobo = seAproboSinEllas(version.estado)
  const titulo = seAprobo ? t('calendario.revisar.seAproboSin', { count: falta.piezas.length }) : falta.titulo
  const { vistas, resto } = primeras(falta.piezas)
  const piezas = todas ? falta.piezas : vistas
  const cuerpo = (
    <>
      {/* Cada pieza entera en su renglón (se corta entre una y otra, no en
          «Slider fila / (normal)»), salvo un nombre larguísimo escrito a mano;
          el punto queda al final del renglón, nunca al principio. */}
      <p className="break-words text-sm leading-relaxed text-slate-700 dark:text-slate-300">
        {piezas.map((p, i) => (
          <Fragment key={`${i}-${p}`}>
            {i > 0 && <><span aria-hidden className="px-0.5 text-slate-400 dark:text-slate-500">{' ·'}</span>{' '}</>}
            <span className={p.length <= 40 ? 'whitespace-nowrap' : ''}>{p}</span>
          </Fragment>
        ))}
        {/* Sigue en el renglón: 32 px para tocar sin agrandar la línea (el
            margen negativo) y, si pasa abajo, arranca en el borde. */}
        {resto > 0 && (
          <>
            {' '}
            <button
              type="button"
              onClick={() => setTodas(v => !v)}
              aria-expanded={todas}
              className="-my-1.5 inline-flex min-h-[32px] items-center whitespace-nowrap font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300"
            >
              {todas ? 'Ver menos' : `Ver todas (${falta.piezas.length})`}
            </button>
          </>
        )}
      </p>
      {falta.porQue && (
        <p className="mt-1 break-words text-sm text-slate-700 dark:text-slate-300">
          <span className="font-semibold text-slate-900 dark:text-slate-100">{falta.quien} dice:</span> «{falta.porQue}»
        </p>
      )}
    </>
  )
  if (enPanel) {
    return <Seccion nivel={4} titulo={titulo} className={`min-w-0 ${className}`}>{cuerpo}</Seccion>
  }
  return (
    <Aviso tono={seAprobo ? 'neutro' : 'atencion'} titulo={titulo} className={`min-w-0 ${className}`}>
      {cuerpo}
    </Aviso>
  )
}
