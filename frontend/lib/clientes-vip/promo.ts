// ---------------------------------------------------------------------------
// Clientes VIP: si el cliente compró con promoción y cuánto descuento usó (Ecosistema, etapa 4, 30/12/2026).
//
// La pizarra (tarjeta #60): «cuando llegue la promoción por línea del ticket (en el Excel de noviembre que manda
// Fidelidad y después en Marketing Cloud, pedido a Max), medir cliente por cliente si compró con la promo y cuánto
// descuento usó». El dato todavía no llegó: la ficha y el Resumen dicen «Acá va» (el texto del servidor), sin números
// inventados. Emilia pidió el 21/12/2026 dejar de lado por ahora el análisis de promociones: acá solo va lo de cada
// cliente (en la ficha, «Compras») y una línea con el total del mes (en el Resumen). La medida la hace el servidor
// (backend/app/services/clientes_vip_promo.py); acá solo se arma cómo se lee. Todo puro (promo.test.ts).
// ---------------------------------------------------------------------------
import { pesos } from './alertas'
import { mesEn, type Traducir } from './filtro'
import { textoServidor } from './textos'
import { numero, plata, type PromoDelClienteVip, type PromoDelMesVip } from './tipos'

const P = 'clientesVip.promo'

export type FilaDePromo = { clave: 'compro' | 'descuento' | 'parte'; etiqueta: string; valor: string; nota: string | null }

/** Lo que va en la ficha: el «Acá va», o los meses con el dato y tres renglones (si compró con promoción, el descuento
 *  que usó y qué parte de su compra fue con promoción) con cómo se calcula. */
export type PromoEnLaFicha =
  | { tipo: 'acaVa'; texto: string }
  | { tipo: 'datos'; periodo: string; filas: FilaDePromo[]; regla: string }

/** «noviembre 2026» o «agosto 2026 a noviembre 2026». Pura. */
function periodoEn(t: Traducir, idioma: string | undefined, desde: string, hasta: string): string {
  return desde === hasta ? mesEn(desde, idioma) : t(`${P}.periodo`, { desde: mesEn(desde, idioma), hasta: mesEn(hasta, idioma) })
}

/** La promoción en la ficha de un cliente. Null si el servidor no la manda (uno de antes): no va el bloque. Pura. */
export function promoEnLaFicha(t: Traducir, idioma: string | undefined, p: PromoDelClienteVip | null | undefined): PromoEnLaFicha | null {
  if (!p) return null
  if (p.hay === false) return { tipo: 'acaVa', texto: textoServidor(t, p.aca_va, p.aca_va_clave) }
  const descuento: FilaDePromo = p.descuento === null
    ? { clave: 'descuento', etiqueta: t(`${P}.descuento`), valor: '—', nota: t(`${P}.sinMonto`) }
    : { clave: 'descuento', etiqueta: t(`${P}.descuento`), valor: pesos(p.descuento),
        nota: p.meses_con_descuento < p.meses_con_dato ? t(`${P}.deMeses`, { n: p.meses_con_descuento }) : null }
  return {
    tipo: 'datos',
    periodo: periodoEn(t, idioma, p.desde, p.hasta),
    filas: [
      { clave: 'compro', etiqueta: t(`${P}.compro`), valor: t(p.compro_con_promo ? `${P}.si` : `${P}.no`),
        nota: p.meses_con_dato > 1 ? t(`${P}.enMeses`, { n: p.meses_con_promo, de: p.meses_con_dato }) : null },
      descuento,
      { clave: 'parte', etiqueta: t(`${P}.parte`),
        valor: p.parte_con_promo === null ? '—' : `${numero(p.parte_con_promo, 1)}%`,
        nota: t(`${P}.parteDe`, { con: pesos(p.venta_con_promo), total: pesos(p.venta) }) },
    ],
    regla: textoServidor(t, p.regla, p.regla_clave),
  }
}

/** Lo que va en el Resumen, en una línea: el «Acá va», o cuántos VIP compraron con promoción, qué parte de la venta y
 *  cuánto descuento (sin montos con menos de 10 clientes con promoción: el aviso). Con el filtro general puesto, dice
 *  que es de todos los VIP (no se filtra). */
export type PromoDelMesEnLinea =
  | { tipo: 'acaVa'; texto: string }
  | { tipo: 'datos'; mes: string; texto: string; notas: string[]; regla: string }

/** La línea del Resumen. Pura. */
export function promoDelMesEnLinea(t: Traducir, idioma: string | undefined, p: PromoDelMesVip, filtrado: boolean): PromoDelMesEnLinea {
  if (p.hay === false) return { tipo: 'acaVa', texto: textoServidor(t, p.aca_va, p.aca_va_clave) }
  const partes = [t(`${P}.clientes`, { con: numero(p.con_promo), de: numero(p.clientes), pct: numero(p.pct_clientes, 1) })]
  if (p.parte_con_promo !== undefined && p.parte_con_promo !== null) partes.push(t(`${P}.parteVenta`, { pct: numero(p.parte_con_promo, 1) }))
  if (p.descuento !== undefined && p.descuento !== null) partes.push(t(`${P}.descuentoMes`, { plata: plata(p.descuento) }))
  const notas: string[] = []
  if (p.aviso) notas.push(textoServidor(t, p.aviso, p.aviso_clave))
  if (filtrado) notas.push(t(`${P}.noSeFiltra`))
  return { tipo: 'datos', mes: mesEn(p.mes, idioma), texto: partes.join(' · '), notas, regla: textoServidor(t, p.regla, p.regla_clave) }
}
