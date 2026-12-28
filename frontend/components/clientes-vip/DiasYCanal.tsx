"use client";
// Clientes VIP · Días y canal (23/12/2026, etapa 5): qué días y por qué canal compran. Cuatro partes, con salto desde la
// barra: el día de la semana (7 índices con su rango, el mes o los 12 meses, y el año anterior solo en los meses que
// tienen pareja), el día del mes (los tramos), cada canal (su peso contra el año anterior y su índice por día de la
// semana) y cada día (barras, la base como línea y los días con un evento marcados; tocar un día dice sus eventos y
// cuánto vendió contra la base). La medición de cada evento no se repite: está en Análisis › ¿Qué lo explica? ›
// Eventos comerciales (el mismo cálculo), con link de ida y vuelta. No se filtra (la venta por día viene sin
// clientes): con filtro, el aviso arriba. Sin datos, cada cuadro con su «Acá va» y, para quien carga, el botón.
// Un solo pedido al abrirse (GET /dias), guardado por mes y vuelta. Los gráficos siguen el método de dataviz (azul de
// la paleta validada, la base en gris, un solo eje y la tabla al lado de cada uno).
//
// Lo que encontró la prueba (23/12/2026): la plata de las tablas va entera, toda en la misma unidad (antes «$ 1 M» al
// lado de «$ 995.457»); el día elegido y el del gráfico dicen el día de la semana («jueves 5 de noviembre»); «Del 26 a
// fin de mes» entra en una línea; y las dos cajas de Canal no se estiran (el «Cómo se calcula» queda abajo de su tabla).
import { useState } from "react";
import { Bar, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { clientesVipApi } from "@/lib/api";
import { diaCorto, fechaConDia, plataEntera, serieDiaria, type DiasVip, type FilaDeSemana, type Semana } from "@/lib/clientes-vip/etapa5";
import { ejeDePlata, numero, plata } from "@/lib/clientes-vip/tipos";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { AcaVaE5, Alternar, Caja, LINK, NOTA, SegunElPedido, SinFiltrar, useClavesE5, useT } from "./Etapa5Comun";
import { Seccion, useOscuro } from "./Gestion";
import EnlaceVip from "./EnlaceVip";

const AZUL = { claro: "#2a78d6", oscuro: "#3987e5" };
const NARANJA = { claro: "#eb6834", oscuro: "#d95926" };

/** El pedido de Días y canal (uno solo al abrirse). */
export function usePedidoDias() {
  const { mes } = useVip();
  const k = useClavesE5();
  const t = useT();
  return usePedidoE5<DiasVip>(k.dias, () => clientesVipApi.dias(mes), t("clientesVip.dias.noSeTrajo"));
}

export default function DiasYCanal() {
  const { hay } = useVip();
  const t = useT();
  const p = usePedidoDias();
  return (
    <SegunElPedido p={p}>
      {(d) => (
        <div className="space-y-10">
          {hay && <SinFiltrar aviso={d.aviso} clave={d.aviso_clave} />}
          <Seccion id="dia-de-la-semana" titulo={t("clientesVip.dias.semana.titulo")} frase={t("clientesVip.dias.semana.frase")}>
            {d.semana.disponible ? <DiaDeLaSemana s={d.semana} regla={d.reglas.semana} reglaClave={d.reglas_clave?.semana} /> : <AcaVaE5 a={d.semana} modo="mes" />}
          </Seccion>
          <Seccion id="dia-del-mes" titulo={t("clientesVip.dias.delMes.titulo")} frase={t("clientesVip.dias.delMes.frase")}>
            {d.dia_del_mes.disponible ? <DiaDelMesCuadro d={d} /> : <AcaVaE5 a={d.dia_del_mes} modo="mes" />}
          </Seccion>
          <Seccion id="canal" titulo={t("clientesVip.dias.canal.titulo")} frase={t("clientesVip.dias.canal.frase")}>
            <Canal d={d} />
          </Seccion>
          <Seccion id="cada-dia" titulo={t("clientesVip.dias.diaria.titulo")} frase={t("clientesVip.dias.diaria.frase")}>
            {d.diaria.disponible ? <CadaDia d={d} /> : <AcaVaE5 a={d.diaria} modo="mes" />}
          </Seccion>
        </div>
      )}
    </SegunElPedido>
  );
}

// ---------------------------------------------------------------------------
// Día de la semana
// ---------------------------------------------------------------------------

/** Una barra de índice alrededor del 100 (un día promedio): azul si vende más, rojo si menos, con su rango. Desde el
 *  100 y no desde el 0: con todo entre 90 y 110, las barras desde el 0 se veían iguales. `ext`: cuánto se aleja del 100
 *  el extremo de la escala (la misma para todas las filas). */
export function BarraAlrededorDe100({ indice, desde, hasta, ext, etiqueta }: {
  indice: number; desde: number | null; hasta: number | null; ext: number; etiqueta: string
}) {
  const pos = (v: number) => `${Math.max(0, Math.min(100, 50 + (50 * (v - 100)) / ext))}%`;
  const arriba = indice >= 100;
  return (
    <div className="relative h-5 min-w-0 flex-1" role="img" aria-label={etiqueta}>
      <div className="absolute inset-y-0 left-1/2 w-px bg-slate-400 dark:bg-slate-500" />
      <div className={`absolute inset-y-1 ${arriba ? "rounded-r-[4px] bg-[#2a78d6] dark:bg-[#3987e5]" : "rounded-l-[4px] bg-[#e34948] dark:bg-[#e66767]"}`}
           style={arriba ? { left: "50%", width: `calc(${pos(indice)} - 50%)` } : { left: pos(indice), width: `calc(50% - ${pos(indice)})` }} />
      {desde !== null && hasta !== null && (
        <div className="absolute top-1/2 h-px -translate-y-1/2 bg-slate-900/70 dark:bg-slate-100/80" style={{ left: pos(desde), width: `calc(${pos(hasta)} - ${pos(desde)})` }} />
      )}
    </div>
  );
}

/** Cuánto se aleja del 100 el extremo de la escala, con un poco de aire. */
function extremo(filas: { indice: number; desde?: number | null; hasta?: number | null }[]): number {
  return Math.max(10, ...filas.flatMap((f) => [f.indice, f.desde ?? f.indice, f.hasta ?? f.indice].map((v) => Math.abs(v - 100)))) * 1.1;
}

function DiaDeLaSemana({ s, regla, reglaClave }: { s: Semana; regla: string; reglaClave?: string }) {
  const t = useT();
  const { idioma } = useVip();
  const [cual, setCual] = useState<"mes" | "doce">("mes");
  const b = cual === "mes" ? s.mes : s.doce_meses;
  const conAnterior = cual === "mes" ? s.anio_anterior.mes : s.anio_anterior.doce_meses > 0;
  const ext = extremo(b.filas.map((f) => ({ indice: f.indice, desde: f.indice_desde, hasta: f.indice_hasta })));
  const mejor = b.filas.reduce<FilaDeSemana | null>((m, f) => (!m || f.indice > m.indice ? f : m), null);
  return (
    <Caja titulo={t("clientesVip.dias.semana.caja")} regla={regla} reglaClave={reglaClave}
          sub={cual === "mes" ? t("clientesVip.dias.semana.subMes", { dias: b.dias, venta: plata(b.venta_por_dia) })
            : t("clientesVip.dias.semana.subDoce", { meses: s.meses_en_doce, dias: numero(b.dias), venta: plata(b.venta_por_dia) })}>
      <div className="mb-3">
        <Alternar opciones={["mes", "doce"] as const} valor={cual} onCambio={setCual} etiqueta={t("clientesVip.dias.semana.caja")}
                  texto={(k) => t(k === "mes" ? "clientesVip.dias.semana.elMes" : "clientesVip.dias.semana.doceMeses")} />
      </div>
      {mejor && <p className="mb-3 text-sm text-slate-700 dark:text-slate-200">{t("clientesVip.dias.semana.mejor", { dia: mejor.nombre, indice: numero(mejor.indice) })}</p>}
      <ul className="space-y-2">
        {b.filas.map((f) => (
          <li key={f.dia} className="grid grid-cols-[5.5rem_1fr] items-center gap-x-3 gap-y-0.5 sm:grid-cols-[6rem_1fr_13rem]">
            <span className="text-sm text-slate-700 dark:text-slate-200">{f.nombre}</span>
            <BarraAlrededorDe100 indice={f.indice} desde={f.indice_desde} hasta={f.indice_hasta} ext={ext}
                           etiqueta={t("clientesVip.dias.semana.indiceDe", { dia: f.nombre, indice: numero(f.indice) })} />
            <span className={`col-start-2 text-xs tabular-nums sm:col-start-3 sm:text-right ${NOTA}`}>
              <span className="font-medium text-slate-800 dark:text-slate-100">{numero(f.indice)}</span>
              {f.indice_desde !== null && f.indice_hasta !== null ? ` (${numero(f.indice_desde)}–${numero(f.indice_hasta)})` : ""}
              {" · "}{plataEntera(f.venta)}
              {conAnterior && f.variacion !== null && f.variacion !== undefined ? ` · ${f.variacion > 0 ? "+" : ""}${numero(f.variacion, 1)}%` : ""}
            </span>
          </li>
        ))}
      </ul>
      <p className={`mt-3 text-xs ${NOTA}`}>
        {t("clientesVip.dias.semana.leer")}{" "}
        {cual === "mes"
          ? (s.anio_anterior.mes ? t("clientesVip.dias.semana.contraAnterior") : t("clientesVip.dias.semana.sinAnteriorMes"))
          : s.anio_anterior.doce_meses > 0
            ? t("clientesVip.dias.semana.contraAnteriorDoce", { n: s.anio_anterior.doce_meses, meses: s.anio_anterior.meses_comparados.map((m) => mesEn(m, idioma)).join(", ") })
            : t("clientesVip.dias.semana.sinAnteriorDoce")}
      </p>
      {s.aviso && <p className={`mt-1 text-xs ${NOTA}`}>{s.aviso}</p>}
    </Caja>
  );
}

// ---------------------------------------------------------------------------
// Día del mes
// ---------------------------------------------------------------------------

function DiaDelMesCuadro({ d }: { d: DiasVip }) {
  const t = useT();
  if (!d.dia_del_mes.disponible) return null;
  const x = d.dia_del_mes;
  const ext = extremo(x.tramos);
  return (
    <Caja titulo={t("clientesVip.dias.delMes.caja")} sub={t("clientesVip.dias.delMes.sub", { count: x.meses, meses: x.meses })} regla={d.reglas.dia_del_mes} reglaClave={d.reglas_clave?.dia_del_mes}>
      <ul className="space-y-2.5">
        {x.tramos.map((tr) => {
          return (
            <li key={tr.nombre} className="grid grid-cols-[minmax(5.5rem,auto)_1fr_auto] items-center gap-3">
              <span className="whitespace-nowrap text-sm text-slate-700 dark:text-slate-200">{tr.nombre}</span>
              <BarraAlrededorDe100 indice={tr.indice} desde={tr.desde} hasta={tr.hasta} ext={ext}
                                   etiqueta={t("clientesVip.dias.delMes.tramo", { tramo: tr.nombre, indice: numero(tr.indice) })} />
              <span className="whitespace-nowrap text-right text-xs tabular-nums text-slate-700 dark:text-slate-200">
                {numero(tr.indice)}{tr.desde !== null && tr.hasta !== null ? <span className={NOTA}> ({numero(tr.desde)}–{numero(tr.hasta)})</span> : null}
              </span>
            </li>
          );
        })}
      </ul>
      <p className={`mt-3 text-xs ${NOTA}`}>{t("clientesVip.dias.delMes.leer")}</p>
    </Caja>
  );
}

// ---------------------------------------------------------------------------
// Canal
// ---------------------------------------------------------------------------

function Canal({ d }: { d: DiasVip }) {
  const t = useT();
  const { idioma } = useVip();
  const cm = d.canal.mes;
  const cs = d.canal.semana;
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      {cm.disponible ? (
        <Caja titulo={t("clientesVip.dias.canal.peso")} regla={d.reglas.canal} reglaClave={d.reglas_clave?.canal}
              sub={t("clientesVip.dias.canal.pesoSub", { mes: mesEn(d.mes, idioma), anterior: mesEn(cm.anio_anterior, idioma) })}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[20rem] text-sm tabular-nums">
              <thead>
                <tr className={`text-xs ${NOTA}`}>
                  <th className="py-1 text-left font-normal">{t("clientesVip.dias.canal.canal")}</th>
                  <th className="py-1 text-right font-normal">{t("clientesVip.dias.canal.venta")}</th>
                  <th className="py-1 text-right font-normal">{t("clientesVip.dias.canal.pesoCol")}</th>
                  <th className="py-1 text-right font-normal">{t("clientesVip.dias.canal.antes")}</th>
                  <th className="py-1 text-right font-normal">{t("clientesVip.dias.canal.variacion")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
                {cm.filas.map((f) => (
                  <tr key={f.canal} className="text-slate-700 dark:text-slate-200">
                    <td className="py-1.5">{f.canal}</td>
                    <td className="py-1.5 text-right">{plataEntera(f.venta)}</td>
                    <td className="py-1.5 text-right font-medium">{numero(f.peso, 1)}%</td>
                    <td className={`py-1.5 text-right ${NOTA}`}>{f.peso_anio_anterior === null ? "—" : `${numero(f.peso_anio_anterior, 1)}%`}</td>
                    <td className="py-1.5 text-right">{f.variacion === null ? "—" : `${f.variacion > 0 ? "+" : ""}${numero(f.variacion, 1)}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {cm.venta_anio_anterior === null && <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.dias.canal.sinAnterior", { mes: mesEn(cm.anio_anterior, idioma) })}</p>}
        </Caja>
      ) : <AcaVaE5 a={cm} modo="mes" />}
      {cs.disponible ? (
        <Caja titulo={t("clientesVip.dias.canal.porDia")} sub={t("clientesVip.dias.canal.porDiaSub", { meses: cs.meses })}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[18rem] text-sm tabular-nums">
              <thead>
                <tr className={`text-xs ${NOTA}`}>
                  <th className="py-1 text-left font-normal">{t("clientesVip.dias.canal.dia")}</th>
                  {Object.keys(cs.canales).map((c) => <th key={c} className="py-1 text-right font-normal">{c}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
                {(Object.values(cs.canales)[0] ?? []).map((f, i) => (
                  <tr key={f.dia} className="text-slate-700 dark:text-slate-200">
                    <td className="py-1.5">{f.nombre}</td>
                    {Object.entries(cs.canales).map(([c, filas]) => {
                      const v = filas[i]?.indice;
                      return <td key={c} className={`py-1.5 text-right ${v !== undefined && v >= 110 ? "font-semibold" : ""}`}>{v === undefined ? "—" : numero(v)}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.dias.canal.porDiaLeer")}</p>
          {cs.faltan.length > 0 && <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.dias.canal.faltan", { meses: cs.faltan.map((m) => mesEn(m, idioma)).join(", ") })}</p>}
        </Caja>
      ) : <AcaVaE5 a={cs} modo="mes" />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Cada día
// ---------------------------------------------------------------------------

function CadaDia({ d }: { d: DiasVip }) {
  const t = useT();
  const oscuro = useOscuro();
  const { idioma, irAHerramienta } = useVip();
  const serie = serieDiaria(d.diaria.disponible ? d.diaria : null);
  const [elegido, setElegido] = useState<string | null>(null);
  const dia = serie.find((x) => x.fecha === elegido) ?? null;
  const color = oscuro ? AZUL.oscuro : AZUL.claro;
  const conEvento = oscuro ? NARANJA.oscuro : NARANJA.claro;
  const max = Math.max(1, ...serie.map((x) => Math.max(x.venta, x.base ?? 0)));
  const eje = ejeDePlata(max);
  const medidos = (d.eventos?.grupos ?? []).flatMap((g) => g.eventos);
  return (
    <Caja titulo={t("clientesVip.dias.diaria.caja", { mes: mesEn(d.mes, idioma) })} estimacion regla={d.reglas.diaria} reglaClave={d.reglas_clave?.diaria}
          sub={t("clientesVip.dias.diaria.sub")}>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-300" aria-hidden>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: color }} />{t("clientesVip.dias.diaria.venta")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: conEvento }} />{t("clientesVip.dias.diaria.conEvento")}</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-4 bg-slate-500 dark:bg-slate-400" />{t("clientesVip.dias.diaria.base")}</span>
      </div>
      <div className="mt-2 h-56" role="img" aria-label={t("clientesVip.dias.diaria.caja", { mes: mesEn(d.mes, idioma) })}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={serie} margin={{ top: 6, right: 4, bottom: 0, left: 0 }} barCategoryGap={2}
                         onClick={(e) => { const f = (e as { activeLabel?: string } | null)?.activeLabel; if (f) setElegido(String(f)); }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-slate-200 dark:stroke-slate-800" />
            <XAxis dataKey="fecha" tickFormatter={(f: string) => String(Number(f.slice(8, 10)))} tickLine={false} axisLine={false}
                   tick={{ fontSize: 10 }} className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={8} />
            <YAxis tickFormatter={eje} width={60} tickLine={false} axisLine={false} tick={{ fontSize: 10 }} className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" />
            <Tooltip cursor={{ className: "fill-slate-100 dark:fill-slate-800" }}
                     contentStyle={{ fontSize: 12 }}
                     formatter={(v, n) => [plataEntera(Number(v)), n === "base" ? t("clientesVip.dias.diaria.base") : t("clientesVip.dias.diaria.venta")]}
                     labelFormatter={(f) => fechaConDia(String(f), idioma)} />
            <Bar dataKey="venta" radius={[4, 4, 0, 0]} isAnimationActive={false} cursor="pointer">
              {serie.map((x) => <Cell key={x.fecha} fill={x.eventos.length ? conEvento : color} fillOpacity={elegido && elegido !== x.fecha ? 0.55 : 1} />)}
            </Bar>
            <Line dataKey="base" type="stepAfter" dot={false} strokeWidth={2} isAnimationActive={false} stroke={oscuro ? "#94a3b8" : "#64748b"} connectNulls />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <label className="mt-3 flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
        <span>{t("clientesVip.dias.diaria.elegir")}</span>
        <select value={elegido ?? ""} onChange={(e) => setElegido(e.target.value || null)} className="campo w-auto">
          <option value="">—</option>
          {serie.map((x) => <option key={x.fecha} value={x.fecha}>{diaCorto(x.fecha, idioma)}{x.eventos.length ? ` · ${t("clientesVip.dias.diaria.conEvento").toLowerCase()}` : ""}</option>)}
        </select>
      </label>
      {dia && (
        <div role="status" className="mt-3 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-700">
          <p className="font-medium text-slate-900 dark:text-slate-100">{fechaConDia(dia.fecha, idioma).replace(/^./, (c) => c.toUpperCase())}</p>
          <p className="mt-0.5 tabular-nums text-slate-700 dark:text-slate-200">
            {t("clientesVip.dias.diaria.vendio", { venta: plataEntera(dia.venta) })}
            {dia.base !== null ? ` · ${t("clientesVip.dias.diaria.contraBase", { base: plataEntera(dia.base), pct: dia.contraBase === null ? "—" : `${dia.contraBase > 0 ? "+" : ""}${numero(dia.contraBase, 1)}` })}` : ""}
          </p>
          {dia.eventos.length ? (
            <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.dias.diaria.eventosDelDia", { eventos: dia.eventos.join(", ") })}</p>
          ) : <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.dias.diaria.sinEventos")}</p>}
        </div>
      )}
      <p className={`mt-3 text-xs ${NOTA}`}>
        {t(medidos.length ? "clientesVip.dias.diaria.medicionEn" : "clientesVip.dias.diaria.medicionEnSin", { n: medidos.length })}{" "}
        <button type="button" onClick={() => irAHerramienta("analisis", { ancla: "eventos-comerciales" })} className={LINK}>
          {t("clientesVip.dias.diaria.irAEventos")}
        </button>
      </p>
      <details className="mt-3">
        <summary className={`cursor-pointer text-xs ${LINK}`}>{t("clientesVip.dias.diaria.tabla")}</summary>
        <div className="mt-2 max-h-72 overflow-auto">
          <table className="w-full text-xs tabular-nums">
            <thead className={NOTA}>
              <tr><th className="py-1 text-left font-normal">{t("clientesVip.dias.diaria.dia")}</th><th className="py-1 text-right font-normal">{t("clientesVip.dias.diaria.venta")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.dias.diaria.base")}</th><th className="py-1 text-right font-normal">%</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
              {serie.map((x) => (
                <tr key={x.fecha}>
                  <td className="whitespace-nowrap py-1">{diaCorto(x.fecha, idioma)}{x.eventos.length ? " ●" : ""}</td>
                  <td className="py-1 text-right">{plataEntera(x.venta)}</td>
                  <td className="py-1 text-right">{plataEntera(x.base)}</td>
                  <td className="py-1 text-right">{x.contraBase === null ? "—" : numero(x.contraBase, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Caja>
  );
}

/** El link de vuelta desde Análisis › Eventos comerciales. */
export function LinkADiasYCanal() {
  const t = useT();
  return (
    <EnlaceVip a="dias" ancla="cada-dia" className={`text-xs ${LINK}`}>{t("clientesVip.dias.irADias")}</EnlaceVip>
  );
}
