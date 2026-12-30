"use client";
// Lo que compró un cliente VIP cada mes, con el estado de cada mes en color (30/12/2026, la ficha limpia). Ivan: «el
// perfil de los clientes está feo, está como entreverado». Un solo gráfico chico en lugar de los cuadraditos de «Cómo
// estuvo cada mes», la tira de estados de «Qué ofrecerle» y el texto de «Su ritmo»:
//  - una barra por mes (los últimos 13: el mismo mes del año anterior queda a la vista), roja si ese mes estaba en
//    alerta, azul si no y gris si todavía no se guardaban las alertas (los colores de las barras de la sección, probados
//    para daltonismo en claro y en oscuro);
//  - la línea de su promedio en los 12 meses antes del mes de las alertas (con el que se compara; su número, en la
//    leyenda) y el número del último mes escrito arriba de su barra;
//  - al pasar el mouse (o tocar), el mes, lo que compró, sus alertas y el estado de la lista; todo eso también en «Ver
//    los números» (el gráfico no es la única forma de leerlo).
// Lo puro, en lib/clientes-vip/ficha.ts.
import { useId, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { pesos } from "@/lib/clientes-vip/alertas";
import { etiquetaEn, mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { mesDelEjeDeLaFicha, type EstadoDelMes, type MesDelGrafico } from "@/lib/clientes-vip/ficha";
import { Animado, NOTA, TEXTO_2, TINTA, VerMas } from "./Tablero";

const K = "clientesVip.alertas";
const F = `${K}.ficha`;
const ESTADOS: EstadoDelMes[] = ["alerta", "sin_alertas", "sin_medir"];
const COLOR: Record<EstadoDelMes, string> = {
  alerta: "bg-[#e34948] dark:bg-[#e66767]",
  sin_alertas: "bg-[#2a78d6] dark:bg-[#3987e5]",
  sin_medir: "bg-slate-300 dark:bg-slate-600",
};
/** El alto de las barras, en px. */
const ALTO = 104;

export default function MesesDelCliente({ meses, promedio, debajo }: {
  meses: MesDelGrafico[]
  /** Su promedio y los meses del gráfico que cubre (índices). */
  promedio: { valor: number; desde: number; hasta: number } | null
  /** Lo que va debajo del gráfico, en la misma fila que «Ver los números» (el ritmo). */
  debajo?: ReactNode
}) {
  const { t: tt, i18n } = useTranslation();
  const t = tt as unknown as Traducir;
  const idioma = i18n.language;
  const [encima, setEncima] = useState<number | null>(null);
  const [verTabla, setVerTabla] = useState(false);
  const idTabla = useId();
  const idTitulo = useId();
  if (!meses.length) return null;
  const n = meses.length;
  const tope = Math.max(1, ...meses.map((m) => m.venta), promedio?.valor ?? 0) * 1.12;
  const alto = (v: number) => `${(100 * Math.max(0, v)) / tope}%`;
  const hay = ESTADOS.filter((e) => meses.some((m) => m.estado === e));
  const haySegmento = meses.some((m) => m.segmento);
  const comoEstuvo = (m: MesDelGrafico) => (m.estado === "alerta" ? m.tipos.map((x) => t(`${K}.tipo.${x}`)).join(", ") : t(`${F}.leyenda.${m.estado}`));
  const ultimo = meses[n - 1];
  const enAlerta = meses.filter((m) => m.estado === "alerta").length;
  const resumen = t(`${F}.graficoEtiqueta`, { desde: mesEn(meses[0].mes, idioma), hasta: mesEn(ultimo.mes, idioma), n: enAlerta });
  const m = encima === null ? null : meses[encima];
  return (
    <section aria-labelledby={idTitulo}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h3 id={idTitulo} className={`text-sm font-semibold ${TINTA}`}>{t(`${F}.cadaMes`)}</h3>
        {/* La leyenda: cada color con su nombre (el color nunca va solo) y la línea del promedio. */}
        <ul className={`flex flex-wrap items-center gap-x-3 gap-y-1 text-xs ${NOTA}`}>
          {hay.map((e) => (
            <li key={e} className="inline-flex items-center gap-1.5"><span aria-hidden className={`h-2.5 w-2.5 rounded-[3px] ${COLOR[e]}`} />{t(`${F}.leyenda.${e}`)}</li>
          ))}
          {/* El número de su promedio va acá y no sobre el gráfico (ahí se encimaba con las barras altas). */}
          {promedio && <li className="inline-flex items-center gap-1.5 tabular-nums"><span aria-hidden className="h-0.5 w-3.5 rounded-full bg-slate-500 dark:bg-slate-400" />{t(`${F}.promedio`, { plata: pesos(promedio.valor) })}</li>}
        </ul>
      </div>
      <div className="relative mt-2 pt-5" role="img" aria-label={resumen}>
        <div className="relative flex items-end gap-0.5 border-b border-slate-300 dark:border-slate-600" style={{ height: ALTO }}
             onMouseLeave={() => setEncima(null)}>
          {meses.map((x, i) => (
            <div key={x.mes} className="relative flex h-full min-w-0 flex-1 items-end justify-center"
                 onMouseEnter={() => setEncima(i)} onClick={() => setEncima(encima === i ? null : i)}>
              <span className={`block w-[min(24px,64%)] rounded-t-[4px] transition-opacity duration-150 motion-reduce:transition-none ${COLOR[x.estado]} ${encima !== null && encima !== i ? "opacity-55" : ""}`}
                    style={{ height: alto(x.venta), minHeight: x.venta > 0 ? 2 : 0 }} />
              {/* El número del último mes, arriba de su barra (el resto, al pasar el mouse y en «Ver los números»). */}
              {i === n - 1 && (
                <span className={`pointer-events-none absolute right-0 whitespace-nowrap text-xs font-semibold tabular-nums ${TINTA}`} style={{ bottom: `calc(${alto(x.venta)} + 3px)` }}>
                  {pesos(x.venta)}
                </span>
              )}
            </div>
          ))}
          {promedio && (
            <span aria-hidden className="pointer-events-none absolute h-0.5 rounded-full bg-slate-500 dark:bg-slate-400"
                  style={{ left: `${(100 * promedio.desde) / n}%`, width: `${(100 * (promedio.hasta - promedio.desde + 1)) / n}%`, bottom: alto(promedio.valor) }} />
          )}
          {m && encima !== null && (
            <div className={`pointer-events-none absolute top-0 z-10 w-max max-w-[16rem] rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-pop dark:border-slate-700 dark:bg-slate-900 ${encima < n / 2 ? "" : "-translate-x-full"}`}
                 style={{ left: `${(100 * (encima + (encima < n / 2 ? 0 : 1))) / n}%` }}>
              <p className={NOTA}>{mesEn(m.mes, idioma)}</p>
              <p className={`text-sm font-semibold tabular-nums ${TINTA}`}>{pesos(m.venta)}</p>
              <p className={`mt-0.5 flex items-start gap-1.5 ${TEXTO_2}`}><span aria-hidden className={`mt-1 h-2 w-2 shrink-0 rounded-[2px] ${COLOR[m.estado]}`} />{comoEstuvo(m)}</p>
              {m.segmento && <p className={NOTA}>{t(`${F}.columnas.estado`)}: {etiquetaEn(t, m.segmento)}</p>}
            </div>
          )}
        </div>
        <div aria-hidden className="mt-1 flex gap-0.5">
          {meses.map((x, i) => {
            const e = mesDelEjeDeLaFicha(x.mes, i, idioma);
            return (
              <span key={x.mes} className={`min-w-0 flex-1 text-center text-xs leading-tight ${encima === i ? TINTA : NOTA}`}>
                {e.mes}{e.anio && <span className="block">{e.anio}</span>}
              </span>
            );
          })}
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1">{debajo}</div>
        <VerMas abierto={verTabla} onCambio={setVerTabla} controla={idTabla} abrir={t(`${K}.anios.verNumeros`)} cerrar={t(`${K}.anios.ocultarNumeros`)} />
      </div>
      <Animado abierto={verTabla} id={idTabla}>
        <div className="overflow-x-auto pt-2">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className={NOTA}>
                <th className="py-1 text-left font-normal">{t(`${F}.columnas.mes`)}</th>
                <th className="py-1 text-right font-normal">{t(`${F}.columnas.compro`)}</th>
                <th className="py-1 pl-4 text-left font-normal">{t(`${F}.columnas.como`)}</th>
                {haySegmento && <th className="py-1 pl-4 text-left font-normal">{t(`${F}.columnas.estado`)}</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {meses.map((x) => (
                <tr key={x.mes} className={TEXTO_2}>
                  <td className="py-1">{mesEn(x.mes, idioma)}</td>
                  <td className="py-1 text-right">{pesos(x.venta)}</td>
                  <td className="py-1 pl-4">
                    <span className="inline-flex items-start gap-1.5"><span aria-hidden className={`mt-1 h-2 w-2 shrink-0 rounded-[2px] ${COLOR[x.estado]}`} />{comoEstuvo(x)}</span>
                  </td>
                  {haySegmento && <td className="py-1 pl-4">{x.segmento ? etiquetaEn(t, x.segmento) : t("clientesVip.ficha.fuera")}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Animado>
    </section>
  );
}
