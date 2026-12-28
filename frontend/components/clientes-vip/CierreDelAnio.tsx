"use client";
// Clientes VIP · Qué hacer › Predicción: el cierre del año de /escenarios (23/12/2026, etapa 5), en lugar del que
// calculaba el navegador (cierreDelAnio): sin acciones y con acciones, cada uno con su rango y la etiqueta
// «Estimación». Sin filtro se pide al abrir Qué hacer; con filtro, la tarjeta es la del grupo y va solo el link «Cierre
// del año de todos los VIP» (se pide recién al abrir la ventana). Sin acciones medidas: el cierre sin acciones y el
// aviso del servidor. Si /escenarios falla o el servidor es uno de antes, queda el cierre de antes (lo decide la
// página). «Ver mes a mes» abre la ventana: lo real y las dos proyecciones con su banda (se abre hacia fin de año), el
// control «Clientes por mes que reciben una acción» (cada valor queda guardado), el error según la distancia y la
// tendencia con y sin las acciones.
//
// Lo que encontró la prueba (23/12/2026): el cierre ya no es una cajita adentro de la tarjeta (va con una línea arriba)
// y lleva su «Cómo se calcula»; los plurales («1 mes»); en el celular la tabla entra en 390 px (lo real y lo proyectado
// van en una sola columna: nunca hay los dos en el mismo mes); y al «Aplicar» otro número de clientes, el formulario y
// el cierre de antes quedan a la vista mientras llega el nuevo (antes desaparecían y el foco se perdía).
import { useState } from "react";
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChevronRight, Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { serieDelCierre, type EscenariosVip } from "@/lib/clientes-vip/etapa5";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { ejeDePlata, mesCorto, numero, plata } from "@/lib/clientes-vip/tipos";
import Ventana from "@/components/ui/Ventana";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { LINK, NOTA, SegunElPedido, useClavesE5, useT } from "./Etapa5Comun";
import { Estimacion, useOscuro } from "./Gestion";

const AZUL = { claro: "#2a78d6", oscuro: "#3987e5" };
const AQUA = { claro: "#1baf7a", oscuro: "#199e70" };

/** El pedido de los escenarios (`alcance` null: el del servidor, el promedio de los últimos 6 meses). */
export function usePedidoEscenarios(alcance: number | null, activo = true) {
  const k = useClavesE5();
  const t = useT();
  return usePedidoE5<EscenariosVip>(activo ? k.escenarios(alcance) : null, () => clientesVipApi.escenarios(alcance),
    t("clientesVip.cierre.noSeTrajo"));
}

/** Lo que va en la tarjeta de la Predicción (sin filtro). */
export function ResumenDelCierre({ e }: { e: EscenariosVip }) {
  const t = useT();
  const { setVentanaCierre } = useVip();
  const s = e.sin_acciones;
  const c = e.con_acciones;
  return (
    <div className="mt-4 border-t border-slate-200 pt-3 dark:border-slate-700">
      <div className="flex items-start justify-between gap-3">
        <p className={`text-xs ${NOTA}`}>{t("clientesVip.cierre.titulo", { anio: e.anio })}</p>
        <Estimacion />
      </div>
      {s ? (
        <dl className="mt-1 grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <dt className={`text-xs ${NOTA}`}>{t("clientesVip.cierre.sinAcciones")}</dt>
            <dd className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(s.total)}</dd>
            <dd className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.etapa5.entre", { desde: plata(s.desde), hasta: plata(s.hasta) })}</dd>
          </div>
          {c && (
            <div>
              <dt className={`text-xs ${NOTA}`}>{t("clientesVip.cierre.conAcciones")}</dt>
              <dd className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(c.total)}</dd>
              <dd className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.etapa5.entre", { desde: plata(c.desde), hasta: plata(c.hasta) })}</dd>
            </div>
          )}
        </dl>
      ) : <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{e.aviso}</p>}
      {s && <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.cierre.realMas", { count: s.meses_proyectados, real: plata(s.real), n: s.meses_proyectados })}</p>}
      {!c && e.acciones?.aviso && <p className={`mt-1 text-xs ${NOTA}`}>{textoServidor(t, e.acciones.aviso, e.acciones.aviso_clave)}</p>}
      <button type="button" onClick={() => setVentanaCierre(true)} aria-haspopup="dialog"
              className={`mt-1 inline-flex min-h-[44px] items-center gap-1 text-sm md:min-h-[36px] ${LINK}`}>
        {t("clientesVip.cierre.verMesAMes")} <ChevronRight size={14} aria-hidden />
      </button>
      {/* «Estimación» con su regla al pie (antes estaba recién adentro de «Ver mes a mes»). */}
      <details className={`mt-1 text-xs leading-relaxed ${NOTA}`}>
        <summary className="cursor-pointer font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.comoSeCalcula")}</summary>
        <p className="mt-1">{textoServidor(t, e.reglas.sin_acciones, e.reglas_clave?.sin_acciones)}</p>
        {c && <p className="mt-1">{textoServidor(t, e.reglas.con_acciones, e.reglas_clave?.con_acciones)}</p>}
      </details>
    </div>
  );
}

/** Con filtro: solo el link a la ventana (el cierre es de todos los VIP; se pide al abrirla). */
export function LinkAlCierre() {
  const t = useT();
  const { setVentanaCierre } = useVip();
  return (
    <button type="button" onClick={() => setVentanaCierre(true)} aria-haspopup="dialog"
            className={`mt-3 inline-flex min-h-[44px] items-center gap-1 text-sm md:min-h-[36px] ${LINK}`}>
      {t("clientesVip.cierre.deTodos")} <ChevronRight size={14} aria-hidden />
    </button>
  );
}

function Grafico({ e }: { e: EscenariosVip }) {
  const t = useT();
  const oscuro = useOscuro();
  const { idioma } = useVip();
  const datos = serieDelCierre(e);
  const azul = oscuro ? AZUL.oscuro : AZUL.claro;
  const aqua = oscuro ? AQUA.oscuro : AQUA.claro;
  const hayCon = datos.some((d) => d.con !== null);
  const max = Math.max(1, ...datos.flatMap((d) => [d.real ?? 0, d.banda?.[1] ?? 0, d.bandaCon?.[1] ?? 0]));
  const nombres: Record<string, string> = { real: t("clientesVip.cierre.real"), sin: t("clientesVip.cierre.sinAcciones"), con: t("clientesVip.cierre.conAcciones") };
  return (
    <div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600 dark:text-slate-300" aria-hidden>
        <span className="inline-flex items-center gap-1.5"><span className="h-0.5 w-4" style={{ background: azul }} />{nombres.real}</span>
        <span className="inline-flex items-center gap-1.5"><span className="h-0 w-4 border-t-2 border-dashed" style={{ borderColor: azul }} />{nombres.sin}</span>
        {hayCon && <span className="inline-flex items-center gap-1.5"><span className="h-0 w-4 border-t-2 border-dashed" style={{ borderColor: aqua }} />{nombres.con}</span>}
      </div>
      <div className="mt-2 h-64" role="img" aria-label={t("clientesVip.cierre.grafico", { anio: e.anio })}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={datos} margin={{ top: 6, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-slate-200 dark:stroke-slate-800" />
            <XAxis dataKey="mes" tickFormatter={(m: string) => mesCorto(m)} tickLine={false} axisLine={false} tick={{ fontSize: 10 }}
                   className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={10} />
            <YAxis tickFormatter={ejeDePlata(max)} width={52} tickLine={false} axisLine={false} tick={{ fontSize: 10 }}
                   className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" domain={[0, "auto"]} />
            <Tooltip contentStyle={{ fontSize: 12 }} labelFormatter={(m) => mesEn(String(m), idioma)}
                     formatter={(v, n) => {
                       if (Array.isArray(v)) return [`${plata(Number(v[0]))} – ${plata(Number(v[1]))}`, n === "bandaCon" ? t("clientesVip.cierre.rangoCon") : t("clientesVip.cierre.rangoSin")];
                       return [plata(Number(v)), nombres[String(n)] ?? String(n)];
                     }} />
            <Area dataKey="banda" stroke="none" fill={azul} fillOpacity={0.15} isAnimationActive={false} connectNulls />
            {hayCon && <Area dataKey="bandaCon" stroke="none" fill={aqua} fillOpacity={0.15} isAnimationActive={false} connectNulls />}
            <Line dataKey="real" stroke={azul} strokeWidth={2} dot={{ r: 3, fill: azul, strokeWidth: 0 }} isAnimationActive={false} connectNulls={false} />
            <Line dataKey="sin" stroke={azul} strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} connectNulls />
            {hayCon && <Line dataKey="con" stroke={aqua} strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} connectNulls />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function ElCierre({ e }: { e: EscenariosVip }) {
  const t = useT();
  const { idioma } = useVip();
  const a = e.acciones_en_la_tendencia;
  return (
    <div className="space-y-5">
      <ResumenSinBoton e={e} />
      <Grafico e={e} />
      {/* Lo real y lo proyectado en una sola columna (nunca hay los dos en el mismo mes): entra en 390 px. */}
      <table className="w-full text-xs tabular-nums">
        <thead className={NOTA}><tr>
          <th className="py-1 text-left font-normal">{t("clientesVip.cierre.mes")}</th>
          <th className="py-1 text-right font-normal">{t("clientesVip.cierre.venta")}<span className="block">{t("clientesVip.cierre.sinAcciones").toLowerCase()}</span></th>
          <th className="py-1 text-right font-normal">{t("clientesVip.cierre.error")}</th>
          {e.con_acciones && <th className="py-1 text-right font-normal">{t("clientesVip.cierre.conAcciones")}</th>}
        </tr></thead>
        <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
          {e.meses.map((m) => (
            <tr key={m.mes}>
              <td className="py-1">{mesEn(m.mes, idioma)}{m.real === null ? <span className={`block ${NOTA}`}>{t("clientesVip.cierre.proyectada")}</span> : null}</td>
              <td className="py-1 text-right">{m.real !== null ? plata(m.real) : <>{plata(m.sin_acciones)}{m.desde !== null && m.desde !== undefined && m.hasta !== null && m.hasta !== undefined ? <span className={`block ${NOTA}`}>{plata(m.desde)}–{plata(m.hasta)}</span> : null}</>}</td>
              <td className="py-1 text-right">{m.error_pct !== undefined ? `±${numero(m.error_pct, 1)}%` : ""}</td>
              {e.con_acciones && <td className="py-1 text-right">{m.con_acciones !== undefined && m.con_acciones !== null ? plata(m.con_acciones) : ""}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <div>
        <h3 className="mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.cierre.errorTitulo")}</h3>
        <p className={`text-xs ${NOTA}`}>
          {e.error_por_distancia.map((x) => t(x.medido ? "clientesVip.cierre.errorA" : "clientesVip.cierre.errorASinMedir", { count: x.meses, n: x.meses, pct: numero(x.error_pct, 1), probados: x.probados })).join(" · ")}
        </p>
      </div>
      <div>
        <h3 className="mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.cierre.tendenciaTitulo")}</h3>
        <p className="text-sm text-slate-700 dark:text-slate-200">
          {e.tendencia !== null ? t("clientesVip.cierre.tendencia", { pct: numero(100 * (e.tendencia - 1), 1) }) : t("clientesVip.cierre.sinTendencia")}
          {e.tendencia_con_acciones !== null && e.tendencia !== null && e.tendencia_con_acciones !== e.tendencia
            ? ` ${t("clientesVip.cierre.tendenciaCon", { pct: numero(100 * (e.tendencia_con_acciones - 1), 1) })}` : ""}
        </p>
        {a?.aviso && <p className={`mt-1 text-xs ${NOTA}`}>{textoServidor(t, a.aviso, a.aviso_clave)}</p>}
      </div>
      <div className={`space-y-1 border-t border-slate-200 pt-3 text-xs leading-relaxed dark:border-slate-700 ${NOTA}`}>
        <p>{textoServidor(t, e.reglas.sin_acciones, e.reglas_clave?.sin_acciones)}</p>
        <p>{textoServidor(t, e.reglas.con_acciones, e.reglas_clave?.con_acciones)}</p>
      </div>
    </div>
  );
}

function ResumenSinBoton({ e }: { e: EscenariosVip }) {
  const t = useT();
  const s = e.sin_acciones;
  const c = e.con_acciones;
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.cierre.sinAcciones")}</dt>
          <dd className="text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{s ? plata(s.total) : "—"}</dd>
          {s && <dd className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.etapa5.entre", { desde: plata(s.desde), hasta: plata(s.hasta) })}</dd>}
        </div>
        <div>
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.cierre.conAcciones")}</dt>
          {c ? (
            <>
              <dd className="text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(c.total)}</dd>
              <dd className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.etapa5.entre", { desde: plata(c.desde), hasta: plata(c.hasta) })}</dd>
            </>
          ) : <dd className="text-sm text-slate-600 dark:text-slate-300">{textoServidor(t, e.acciones?.aviso, e.acciones?.aviso_clave) ?? "—"}</dd>}
        </div>
      </dl>
      <Estimacion />
      {!s && e.aviso && <p className="w-full text-sm text-slate-600 dark:text-slate-300">{e.aviso}</p>}
    </div>
  );
}

export function VentanaDelCierre() {
  const t = useT();
  const { hay, setVentanaCierre } = useVip();
  const [alcance, setAlcance] = useState<number | null>(null);
  const [texto, setTexto] = useState("");
  const p = usePedidoEscenarios(alcance);
  // Mientras llega el de otro número de clientes, el de antes (el formulario no desaparece y el foco queda en él).
  const [anterior, setAnterior] = useState<EscenariosVip | null>(null);
  const llegado = p.r?.datos ?? null;
  // Se mira al dibujar (el patrón de React para guardar lo que llegó, sin un efecto).
  if (llegado && anterior !== llegado) setAnterior(llegado);
  const e = llegado ?? anterior;
  const aplicar = () => {
    const n = Number(texto.replace(/\./g, "").trim());
    setAlcance(texto.trim() === "" ? null : Number.isFinite(n) && n >= 0 ? Math.round(n) : alcance);
  };
  return (
    <Ventana titulo={t("clientesVip.cierre.ventana", { anio: e?.anio ?? "" })} bajada={hay ? t("clientesVip.cierre.deTodosBajada") : t("clientesVip.cierre.ventanaBajada")}
             onCerrar={() => setVentanaCierre(false)} ancho="grande">
      {e && e.acciones?.medidas ? (
        <form className="mb-4 flex flex-wrap items-end gap-2" onSubmit={(ev) => { ev.preventDefault(); aplicar(); }}>
          <label className="flex flex-col gap-1 text-sm text-slate-700 dark:text-slate-200">
            <span>{t("clientesVip.cierre.alcance")}</span>
            <input type="number" min={0} inputMode="numeric" value={texto} onChange={(ev) => setTexto(ev.target.value)}
                   placeholder={e.acciones.clientes_por_mes !== undefined ? numero(e.acciones.clientes_por_mes) : ""}
                   className="campo w-40 tabular-nums" />
          </label>
          <button type="submit" className="btn-secondary inline-flex min-h-[44px] items-center gap-2 text-sm md:min-h-[36px]">
            {p.cargando && <Loader2 size={14} className="animate-spin" aria-hidden />}{t("clientesVip.cierre.aplicar")}
          </button>
          <p className={`w-full text-xs ${NOTA}`}>{e.acciones.alcance_de ? t("clientesVip.cierre.alcanceDe", { de: e.acciones.alcance_de }) : ""}</p>
        </form>
      ) : null}
      {llegado || !anterior ? <SegunElPedido p={p}>{(x) => <ElCierre e={x} />}</SegunElPedido>
        : <div aria-busy className="opacity-60"><ElCierre e={anterior} /></div>}
    </Ventana>
  );
}
