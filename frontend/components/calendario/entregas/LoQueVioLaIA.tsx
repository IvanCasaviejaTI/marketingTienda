'use client'

import { ESTADO_DEL_VEREDICTO, type CambioControlado } from '@/lib/calendario/control-previo'
import { ListaDeControl, RenglonDeControl } from './ui'

/**
 * Lo que vio la IA de cada cosa que se pidió, renglón por renglón (21/11/2026,
 * Ivan: "las correcciones de la IA están súper mezcladas, no tiene un formato
 * bonito de ver ni nada"). Cada renglón: el estado adelante, lo pedido en
 * negrita y, abajo, en gris, lo que vio la IA.
 *
 * Desde el 26/11/2026 es el renglón común (RenglonDeControl, en ui.tsx) con
 * las tres palabras de siempre: «Falta» en rojo, «Revisar» en ámbar y «Bien»
 * en verde, sin pastilla. Hasta ese día tenía su propia paleta
 * (COLOR_DEL_VEREDICTO, pastillas de fondo lleno) y sus palabras («Hecho»,
 * «No se ve claro»), distintas de las del Revisor («IA: hecho», «IA:
 * dudoso»). El color sigue (24/11/2026: en gris, un «Falta» se leía como que
 * estaba todo bien).
 *
 * Lo usan el aviso antes de mandar (FormularioEntrega: la agencia) y el
 * Revisor (quien aprueba): los dos ven lo mismo, con el mismo diseño. Lo que
 * va alrededor (el título, el pie con el descargo) lo pone quien lo usa.
 */
export function LoQueVioLaIA({ cambios }: { cambios: CambioControlado[] }) {
  return (
    <ListaDeControl>
      {cambios.map(c => (
        <RenglonDeControl
          key={c.numero}
          etiqueta={ESTADO_DEL_VEREDICTO[c.veredicto] ?? null}
          texto={<span className="font-semibold">{c.texto}</span>}
          nota={c.nota || null}
        />
      ))}
    </ListaDeControl>
  )
}
