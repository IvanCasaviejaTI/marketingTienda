"use client";
// La ficha del cliente › «Qué ofrecerle» (23/12/2026, etapa 5): sus 2 ofertas (qué, el producto representativo, el
// valor por mes, «La compraría igual» o «Sin medir» y el porqué), lo de Valentina (la próxima categoría, su
// probabilidad y su potencial: la ficha ya no lo repite abajo), lo que compra de menos y el techo de sus parecidos
// («Estimación», con su regla detrás de ⓘ) y su billetera (con dato o con «Acá va»). Si no está entre los clientes con
// oportunidades: lo dice. Se pide al abrir la ficha, a la vez que el resto (GET /clientes/{id}/etapa5, queda en la
// auditoría); nunca otra ventana arriba.
//
// Lo que encontró la prueba (23/12/2026): sin cajas adentro de cajas (la parte va con una línea arriba, las ofertas
// separadas por una raya y lo de Valentina, si no hay, no ocupa lugar); el techo por debajo de lo que ya gasta se dice;
// el aviso de más de 100% de la billetera también acá.
//
// La ficha limpia (30/12/2026, Ivan: «mucho texto, mucha info, mucha cosa repetida»): va en la pestaña «Qué ofrecerle»
// de la ficha, debajo de lo que se le ofrece por cada alerta (un solo lugar); la regla y las aclaraciones, detrás de ⓘ;
// el gasto por mes no se repite si es el mismo número que el del encabezado; y el estado de la lista de cada mes (la
// tira de 13 meses) pasó al gráfico de lo que compró cada mes (MesesDelCliente.tsx), con su lista en «Ver los números».
import { useId, useState } from "react";
import { clientesVipApi } from "@/lib/api";
import { yaPasaElTecho, type ClienteEtapa5Vip } from "@/lib/clientes-vip/etapa5";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { mismaPlata } from "@/lib/clientes-vip/ficha";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { AcaVaE5, MontoOChico, NOTA, SegunElPedido, useClavesE5, useT } from "./Etapa5Comun";
import { Estimacion } from "./Gestion";
import { Confianza } from "./Oportunidades";
import { Animado, BotonDeAyuda } from "./Tablero";

/** El pedido de la etapa 5 de un cliente (sale junto con el de su ficha). */
export function usePedidoDelCliente(id: number) {
  const k = useClavesE5();
  const t = useT();
  return usePedidoE5<ClienteEtapa5Vip>(k.cliente(id), () => clientesVipApi.clienteEtapa5(id), t("clientesVip.ficha.noSeTrajo"));
}

/** `gastoDeLaFicha`: lo que gasta por mes según el encabezado de la ficha (si es el mismo número, acá no se repite). */
export default function QueOfrecerle({ id, gastoDeLaFicha }: { id: number; gastoDeLaFicha?: number }) {
  const t = useT();
  const { idioma } = useVip();
  const p = usePedidoDelCliente(id);
  const [ayuda, setAyuda] = useState(false);
  const idAyuda = useId();
  return (
    <section className="mt-6 border-t border-slate-200 pt-5 first:mt-0 first:border-t-0 first:pt-0 dark:border-slate-700" aria-labelledby={`ofrecer-${id}`}>
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-0.5">
          <h3 id={`ofrecer-${id}`} className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.ficha.ofertas")}</h3>
          <BotonDeAyuda abierto={ayuda} onCambio={setAyuda} controla={idAyuda} etiqueta={t("clientesVip.etapa5.comoSeCalcula")} />
        </div>
        <Estimacion />
      </div>
      {/* Lo que explica las ofertas y el techo, a un toque (antes eran tres párrafos a la vista). */}
      <Animado abierto={ayuda} id={idAyuda}>
        <div className={`space-y-1.5 pt-1 text-xs leading-relaxed ${NOTA}`}>
          <p>{t("clientesVip.ficha.noEsPromocion")}</p>
          <p>{t("clientesVip.ficha.regla")}</p>
          <p>{t("clientesVip.oportunidades.techoNoEsAfuera")}</p>
        </div>
      </Animado>
      <SegunElPedido p={p} alto="py-6">
        {(d) => {
          const o = d.oportunidades;
          const pasa = !!o && o.en_la_lista && yaPasaElTecho(o.gasto_mensual, o.techo?.p75);
          const b = "disponible" in d.billetera && d.billetera.disponible === false ? null
            : d.billetera as Exclude<ClienteEtapa5Vip["billetera"], { disponible: false }>;
          return (
            <div className="mt-3 space-y-5">
              <div>
                {o && o.en_la_lista ? (
                  o.ofertas.length ? (
                    <ul className="divide-y divide-slate-200 dark:divide-slate-700/80">
                      {o.ofertas.map((x, i) => (
                        <li key={`${x.categoria.clave}|${i}`} className="py-2.5 text-sm first:pt-0">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <span className="font-medium text-slate-900 dark:text-slate-100">{x.categoria.nombre}
                              {x.subcategoria && <span className={`font-normal ${NOTA}`}> · {x.subcategoria.nombre}</span>}</span>
                            <Confianza nivel={x.nivel} sinMedir={!x.confianza.medida || x.nivel === null} />
                          </div>
                          {x.subcategoria?.producto && <p className={`mt-0.5 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.productoRepresentativo", { producto: x.subcategoria.producto.nombre })}</p>}
                          <p className="mt-1 text-xs text-slate-700 dark:text-slate-200">{x.por_que}</p>
                          <p className={`mt-0.5 text-xs tabular-nums ${NOTA}`}>
                            {t(`clientesVip.ofertas.tipo.${x.tipo}`)} · {t("clientesVip.ficha.valor")} <MontoOChico valor={x.valor} formato={(n) => `${plata(n)}${t("clientesVip.etapa5.porMes")}`} />
                            {x.confianza.medida && x.confianza.tasa !== null ? ` · ${t("clientesVip.ficha.confianza", { pct: numero(100 * x.confianza.tasa, 0) })}` : ""}
                            {x.confianza.usa_tipo ? ` · ${t("clientesVip.ofertas.usaTipo")}` : ""}
                          </p>
                        </li>
                      ))}
                    </ul>
                  ) : <p className={`text-sm ${NOTA}`}>{t("clientesVip.ficha.sinOfertas")}</p>
                ) : (
                  <p className="text-sm text-slate-600 dark:text-slate-300">
                    {o && !o.en_la_lista && o.mes ? t("clientesVip.ficha.noEsta", { mes: mesEn(o.mes, idioma) }) : d.aviso ?? t("clientesVip.ficha.noEstaSinMes")}
                  </p>
                )}
                {o && o.en_la_lista && o.aviso_sin_prueba && <p className={`mt-2 text-xs ${NOTA}`}>{o.aviso_sin_prueba}</p>}
                {/* Lo de Valentina, si lo publicó (si no, no ocupa lugar: antes era una caja que solo decía que no estaba). */}
                {d.valentina && (
                  <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">
                    <span className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.valentina")}: </span>
                    <span className="font-medium text-slate-900 dark:text-slate-100">{d.valentina.proxima_categoria}</span>
                    <span className={`text-xs tabular-nums ${NOTA}`}>
                      {d.valentina.probabilidad !== null ? ` · ${t("clientesVip.ficha.probabilidad", { pct: numero(100 * d.valentina.probabilidad, 0) })}` : ""}
                      {d.valentina.potencial_mensual !== null ? ` · ${t("clientesVip.ficha.potencial", { monto: plata(d.valentina.potencial_mensual) })}` : ""}
                    </span>
                  </p>
                )}
              </div>
              {o && o.en_la_lista && (
                <div>
                  <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                    {!mismaPlata(o.gasto_mensual, gastoDeLaFicha) && (
                      <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.gastoMensual")}</dt><dd className="tabular-nums text-slate-900 dark:text-slate-100">{plata(o.gasto_mensual)}</dd>
                        <dd className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.gastoMensualNota")}</dd></div>
                    )}
                    <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.compraDeMenos")}</dt><dd className="tabular-nums text-slate-900 dark:text-slate-100">{o.brecha ? `${plata(o.brecha)}${t("clientesVip.etapa5.porMes")}` : t("clientesVip.ficha.nada")}</dd>
                      {o.compra_de_menos.length > 0 && <dd className={`text-xs ${NOTA}`}>{o.compra_de_menos.map((c) => c.categoria).join(", ")}</dd>}</div>
                    <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.techo75")}</dt><dd className="tabular-nums text-slate-900 dark:text-slate-100">{o.techo ? plata(o.techo.p75) : "—"}</dd>
                      {o.techo?.podria_75 ? <dd className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.podria", { monto: plata(o.techo.podria_75) })}</dd> : null}</div>
                    <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.techo90")}</dt><dd className="tabular-nums text-slate-900 dark:text-slate-100">{o.techo ? plata(o.techo.p90) : "—"}</dd>
                      {o.techo?.podria_90 ? <dd className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.podria", { monto: plata(o.techo.podria_90) })}</dd> : null}</div>
                  </dl>
                  {pasa && <p className="mt-2 text-xs font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.ficha.techoDebajo")}</p>}
                </div>
              )}
              {!b ? (
                <AcaVaE5 a={d.billetera as Extract<ClienteEtapa5Vip["billetera"], { disponible: false }>} compacto />
              ) : (
                <div className="text-sm text-slate-700 dark:text-slate-200">
                  <p className={`text-xs ${NOTA}`}>{t("clientesVip.ficha.billetera")}</p>
                  <p className="tabular-nums">
                    {t("clientesVip.ficha.billeteraDato", { total: plata(b.gasto_total_mensual), sow: b.sow === null ? "—" : numero(b.sow, 1), afuera: plata(b.gasto_afuera) })}
                    <span className={`block text-xs ${NOTA}`}>{t("clientesVip.oportunidades.fuente", { fuente: b.fuente, periodo: mesEn(b.periodo, idioma) })}</span>
                  </p>
                  {b.aviso && <p className="mt-1 text-xs font-medium text-amber-800 dark:text-amber-300">{b.aviso}</p>}
                </div>
              )}
            </div>
          );
        }}
      </SegunElPedido>
    </section>
  );
}

/** Si lo de Valentina ya va en «Qué ofrecerle» (para no repetir la próxima categoría y el potencial más abajo). */
export function useValentinaEnOfrecer(id: number): boolean {
  const { e5 } = useVip();
  const k = useClavesE5();
  const r = e5.get(k.cliente(id)) as { datos: ClienteEtapa5Vip | null } | undefined;
  return !!r?.datos?.valentina;
}
