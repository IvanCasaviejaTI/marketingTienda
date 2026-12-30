"use client";
// La venta de cada mes con los años superpuestos (30/12/2026). Ivan: «la gráfica superpuesta… máximo tres años, siempre
// el más nuevo es el más oscuro, el más sólido», con un filtro de años. Lo usan la ficha de un cliente y el peso de los
// VIP en la tienda. Las barras de un mes van una adelante de la otra (la más nueva, la más angosta y oscura): se ve de un
// vistazo cuánto le falta para llegar a la de atrás. Los años salen de los datos: cuando entra uno nuevo, el más viejo
// deja de verse solo y queda para elegirlo en el filtro. Lo puro y probado, en lib/clientes-vip/alertas.ts.
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  MAX_ANIOS, alternarAnio, aniosALaVista, aniosDe, contraElAnioAnterior, nombreDelMes, pintaDelAnio, porAnio,
} from "@/lib/clientes-vip/alertas";
import { useOscuro } from "./Gestion";
import { Animado, ChipDeVariacion, NOTA, TINTA, VerMas } from "./Tablero";

const K = "clientesVip.alertas.anios";

export default function GraficoPorAnios({ meses, hasta, formato, eje, etiqueta, conCeros = true, alto = "h-56" }: {
  /** El valor de cada mes (AAAA-MM). */
  meses: { mes: string; valor: number | null }[]
  /** El último mes cargado: después no hay dato (no es cero). */
  hasta: string
  formato: (v: number) => string; eje: (v: number) => string; etiqueta: string
  /** Un mes del medio que falta es un mes sin compras. */
  conCeros?: boolean; alto?: string
}) {
  const { t, i18n } = useTranslation();
  const oscuro = useOscuro();
  const [elegidos, setElegidos] = useState<number[] | null>(null);
  const [verTabla, setVerTabla] = useState(false);
  const idTabla = useId();
  const hay = aniosDe(meses);
  const anios = aniosALaVista(hay, elegidos);
  const filas = porAnio(meses, anios, hasta, conCeros);
  const pinta = new Map(anios.map((a, i) => [a, pintaDelAnio(i, anios.length, oscuro)]));
  const nuevo = anios[anios.length - 1];
  const contra = anios.includes(nuevo - 1) ? contraElAnioAnterior(filas, nuevo) : null;
  const datos = filas.map((f) => ({ m: f.m, ...Object.fromEntries(anios.map((a) => [`a${a}`, f.valores[a]])) }));
  const nombre = (m: number, corto = false) => nombreDelMes(m, i18n.language, corto);
  if (!anios.length) return null;
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        {/* El filtro de años es también la leyenda: cada año con su color. */}
        <div role="group" aria-label={t(`${K}.elegir`, { n: MAX_ANIOS })} className="flex flex-wrap gap-1.5">
          {hay.map((a) => {
            const si = anios.includes(a);
            return (
              <button key={a} type="button" aria-pressed={si} onClick={() => setElegidos(alternarAnio(anios, a))}
                      className={`inline-flex min-h-[44px] items-center gap-2 rounded-lg border px-3 text-sm font-medium tabular-nums md:min-h-[32px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] ${si
                        ? "border-slate-400 bg-white text-slate-900 dark:border-slate-500 dark:bg-slate-900 dark:text-slate-50"
                        : "border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-400"}`}>
                <span aria-hidden className="h-3 w-3 rounded-sm border border-slate-300 dark:border-slate-600" style={si ? { background: pinta.get(a)?.color, borderColor: pinta.get(a)?.color } : undefined} />
                {a}
              </button>
            );
          })}
        </div>
        {contra && (
          <ChipDeVariacion v={contra.pct} contra={t(`${K}.contra`, { nuevo, antes: nuevo - 1, n: contra.meses })} />
        )}
      </div>
      {hay.length > MAX_ANIOS && <p className={`mt-1.5 text-xs ${NOTA}`}>{t(`${K}.hastaTres`, { n: MAX_ANIOS })}</p>}
      <div className={`mt-3 ${alto}`} role="img" aria-label={etiqueta}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={datos} margin={{ top: 6, right: 4, bottom: 0, left: 0 }} barCategoryGap="8%">
            <CartesianGrid vertical={false} stroke={oscuro ? "#1e293b" : "#e2e8f0"} />
            {/* Un eje por año: así las barras de un mes van en el mismo lugar, una adelante de la otra. */}
            {anios.map((a, i) => (
              <XAxis key={a} xAxisId={a} dataKey="m" hide={i > 0} tickFormatter={(m) => nombre(Number(m), true)} tickLine={false}
                     axisLine={{ stroke: oscuro ? "#334155" : "#cbd5e1" }} tick={{ fontSize: 11 }} interval={0} className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" />
            ))}
            <YAxis tickFormatter={eje} tickLine={false} axisLine={false} width={58} tick={{ fontSize: 11 }} domain={[0, "auto"]}
                   className="[&_text]:fill-slate-500 dark:[&_text]:fill-slate-400" />
            <Tooltip cursor={{ fill: oscuro ? "#1e293b" : "#f1f5f9" }}
                     content={({ active, label }) => {
                       const f = active ? filas[Number(label)] : null;
                       if (!f) return null;
                       const v = f.valores[nuevo]; const w = f.valores[nuevo - 1];
                       const cambio = v !== null && v !== undefined && w ? (100 * (v - w)) / w : null;
                       return (
                         <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-pop dark:border-slate-700 dark:bg-slate-900">
                           <p className={`mb-1 ${NOTA}`}>{nombre(f.m)}</p>
                           {[...anios].reverse().map((a) => (
                             <p key={a} className="flex items-center gap-2 tabular-nums">
                               <span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ background: pinta.get(a)?.color }} />
                               <span className={NOTA}>{a}</span>
                               <strong className={`font-semibold ${TINTA}`}>{f.valores[a] === null || f.valores[a] === undefined ? "—" : formato(f.valores[a] as number)}</strong>
                             </p>
                           ))}
                           {cambio !== null && <p className="mt-1"><ChipDeVariacion v={cambio} contra={`vs ${nuevo - 1}`} /></p>}
                         </div>
                       );
                     }} />
            {anios.map((a) => {
              const x = pinta.get(a)!;
              return (
                <Bar key={a} xAxisId={a} dataKey={`a${a}`} fill={x.color} isAnimationActive={false}
                     shape={(p: { x?: number; y?: number; width?: number; height?: number }) => {
                       const w = (p.width ?? 0) * x.ancho; const h = Math.max(0, p.height ?? 0);
                       const izq = (p.x ?? 0) + ((p.width ?? 0) - w) / 2; const r = Math.min(3, w / 2, h);
                       if (!h) return <g />;
                       const y = p.y ?? 0;
                       return <path fill={x.color} d={`M${izq},${y + h}V${y + r}Q${izq},${y} ${izq + r},${y}H${izq + w - r}Q${izq + w},${y} ${izq + w},${y + r}V${y + h}Z`} />;
                     }} />
              );
            })}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <VerMas className="mt-2" abierto={verTabla} onCambio={setVerTabla} controla={idTabla} abrir={t(`${K}.verNumeros`)} cerrar={t(`${K}.ocultarNumeros`)} />
      <Animado abierto={verTabla} id={idTabla}>
        <div className="overflow-x-auto pt-2">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className={NOTA}>
                <th className="py-1 text-left font-normal">{t(`${K}.mes`)}</th>
                {[...anios].reverse().map((a) => <th key={a} className="py-1 text-right font-normal">{a}</th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {filas.map((f) => (
                <tr key={f.m} className="text-slate-600 dark:text-slate-300">
                  <td className="py-1">{nombre(f.m)}</td>
                  {[...anios].reverse().map((a) => (
                    <td key={a} className="py-1 text-right">{f.valores[a] === null || f.valores[a] === undefined ? "—" : formato(f.valores[a] as number)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Animado>
    </div>
  );
}
