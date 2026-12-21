"use client";
// El informe del mes de Clientes VIP para la gerencia (etapa 1, 20/12/2026).
// Emilia (dueña de Clientes VIP): «corto, al grano», en tres preguntas —
// ¿Cómo nos fue? ¿Qué lo explica? ¿Qué podemos hacer? — y lo demás en el
// Detalle. Carolina: el glosario, el panel de calidad de los datos y el riesgo
// explicado en la ficha. Lo que la base no tiene va en un recuadro «Acá va»
// que dice qué falta y quién lo pasa, sin inventar números. Lo estimado lleva
// la etiqueta «Estimación».
//
// Los gráficos siguen el método de dataviz: un solo eje, colores en orden fijo
// y validados en claro y oscuro (azul este año y naranja el anterior; azul lo
// que suma y rojo lo que resta), leyenda, tooltip, y cada valor también
// escrito en la tarjeta o en su tabla.
import { useEffect, useState, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, Download, Loader2, TriangleAlert } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import type { Aporte, Expuesto, Factor, Gestion, Grupo, PuntoAnual } from "@/lib/clientes-vip/gestion";
import {
  NOMBRE_DEL_FACTOR, barrasDivergentes, comoNosFue, errorPromedio, fraseComoNosFue, fraseQueHacemos, fraseQueLoExplica,
  lasQueMasMovieron, margenPct, plataConSigno, porcentaje, puntos, queHacemos, queLoExplica, seccionDelInforme, serieAnual,
  titular,
} from "@/lib/clientes-vip/gestion";
import type { Prediccion } from "@/lib/clientes-vip/tipos";
import { ejeDePlata, mesCorto, mesLargo, numero, plata, variacion } from "@/lib/clientes-vip/tipos";
import { CAJA, Cambio, TITULO } from "./Piezas";

// Los colores de los datos (paleta de dataviz, validada contra el blanco y el slate-900 de las tarjetas).
const COLOR = {
  este: { claro: "#2a78d6", oscuro: "#3987e5" },
  anterior: { claro: "#eb6834", oscuro: "#d95926" },
};
const SUMA = "bg-[#2a78d6] dark:bg-[#3987e5]";
const RESTA = "bg-[#e34948] dark:bg-[#e66767]";

/** Si la pantalla está en modo oscuro (la clase `dark` de <html>), para los colores de los gráficos. */
export function useOscuro(): boolean {
  const [oscuro, setOscuro] = useState(false);
  useEffect(() => {
    const html = document.documentElement;
    const mirar = () => setOscuro(html.classList.contains("dark"));
    mirar();
    const o = new MutationObserver(mirar);
    o.observe(html, { attributes: true, attributeFilter: ["class"] });
    return () => o.disconnect();
  }, []);
  return oscuro;
}

// ---------------------------------------------------------------------------
// Las piezas
// ---------------------------------------------------------------------------

/** Lo inferido o estimado: bien visible. */
export function Estimacion({ texto = "Estimación" }: { texto?: string }) {
  return (
    <span className="inline-flex shrink-0 items-center rounded-full border border-amber-300 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800 dark:border-amber-600/60 dark:bg-amber-900/30 dark:text-amber-300">
      {texto}
    </span>
  );
}

/** El lugar de un bloque que todavía no tiene datos: qué falta, quién lo pasa y cuándo llega. */
export function AcaVa({ titulo, falta, quien, etapa, children, compacto = false }: {
  titulo: string; falta: string; quien?: string; etapa?: string; children?: ReactNode; compacto?: boolean
}) {
  return (
    <div className={`rounded-2xl border-[1.5px] border-dashed border-slate-300 dark:border-slate-700 ${compacto ? "p-4" : "p-5"} min-w-0`}>
      <span className="inline-block rounded-full border border-slate-300 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-600 dark:text-slate-400">
        Acá va
      </span>
      <h3 className={`${compacto ? "text-xs font-medium text-slate-600 dark:text-slate-300" : TITULO} mt-2`}>{titulo}</h3>
      {children && <div className="mt-1 text-sm text-slate-600 dark:text-slate-300">{children}</div>}
      <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        Falta {falta}.{quien ? ` Lo tiene que pasar ${quien}.` : ""}{etapa ? ` ${etapa}` : ""}
      </p>
    </div>
  );
}

export function Tarjeta({ titulo, sub, estimacion = false, children, className = "", id, pie }: {
  titulo: string; sub?: ReactNode; estimacion?: boolean; children: ReactNode; className?: string; id?: string
  /** Una línea al pie, siempre abajo de todo (así las tarjetas de una fila quedan parejas). */
  pie?: ReactNode
}) {
  return (
    <section id={id} className={`${CAJA} flex min-w-0 flex-col p-5 ${className}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className={TITULO}>{titulo}</h3>
          {sub && <p className="mt-0.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">{sub}</p>}
        </div>
        {estimacion && <Estimacion />}
      </div>
      <div className="mt-4 flex-1">{children}</div>
      {pie && <div className="mt-4 border-t border-slate-100 pt-3 text-xs leading-relaxed text-slate-500 dark:border-slate-800 dark:text-slate-400">{pie}</div>}
    </section>
  );
}

export function Seccion({ id, titulo, frase, children }: { id: string; titulo: string; frase?: string | null; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-titulo`} className="scroll-mt-20 space-y-4">
      <div>
        <h2 id={`${id}-titulo`} className="text-lg font-semibold text-slate-900 dark:text-slate-100">{titulo}</h2>
        {frase && <p className="mt-1 max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">{frase}</p>}
      </div>
      {children}
    </section>
  );
}

function Indicador({ titulo, valor, cambio, contra, nota }: {
  titulo: string; valor: string; cambio: number | null; contra: string; nota?: string
}) {
  return (
    <div className={`${CAJA} p-4 min-w-0`}>
      <p className="text-xs text-slate-500 dark:text-slate-400">{titulo}</p>
      <p className="mt-1 text-xl font-semibold text-slate-900 dark:text-slate-100 sm:text-2xl">{valor}</p>
      <p className="mt-1"><Cambio v={cambio} contra={contra} /></p>
      {nota && <p className="mt-1 text-[11px] leading-snug text-slate-400 dark:text-slate-500">{nota}</p>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Barras de variación: lo que suma (azul) y lo que resta (rojo), con el valor escrito
// ---------------------------------------------------------------------------

export type FilaDeBarra = { clave: string; nombre: ReactNode; valor: number; texto: string; detalle?: string; ayuda: string[] };

export function BarrasDeVariacion({ grupos, etiqueta }: {
  grupos: { titulo?: string; filas: FilaDeBarra[] }[]; etiqueta: string
}) {
  // Una sola escala para todos los grupos: así se comparan entre sí.
  const todas = grupos.flatMap((g) => g.filas);
  const { cero, barras } = barrasDivergentes(todas.map((f) => f.valor));
  let i = 0;
  return (
    <div className="space-y-4" role="list" aria-label={etiqueta}>
      {grupos.map((g, k) => (
        <div key={g.titulo ?? k} className="space-y-2">
          {g.titulo && <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{g.titulo}</p>}
          {g.filas.map((f) => {
            const b = barras[i++];
            return (
              <div key={f.clave} role="listitem" tabIndex={0} aria-label={f.ayuda.join(". ")}
                   className="group relative grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_auto] items-center gap-3 rounded-md text-sm outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto]">
                <span className="truncate text-slate-700 dark:text-slate-200">{f.nombre}</span>
                <span className="relative block h-3">
                  {cero > 0 && cero < 100 && (
                    <span aria-hidden className="absolute -inset-y-1 w-px bg-slate-300 dark:bg-slate-600" style={{ left: `${cero}%` }} />
                  )}
                  <span aria-hidden className={`absolute inset-y-0 ${b.negativa ? `rounded-l ${RESTA}` : `rounded-r ${SUMA}`} transition-opacity group-hover:opacity-75`}
                        style={{ left: `${b.inicio}%`, width: `${Math.max(b.ancho, b.ancho > 0 ? 0.8 : 0)}%` }} />
                </span>
                <span className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-200">
                  {f.texto}
                  {f.detalle && <span className="block text-[11px] text-slate-400 dark:text-slate-500">{f.detalle}</span>}
                </span>
                <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden w-max max-w-[16rem] -translate-x-1/2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600 shadow-pop group-hover:block group-focus-visible:block dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                  {f.ayuda.map((linea, j) => <span key={j} className={`block ${j === 0 ? "font-semibold text-slate-900 dark:text-slate-100" : ""}`}>{linea}</span>)}
                </span>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

function filaDeAporte(a: Aporte, mes: string, anterior: string): FilaDeBarra {
  return {
    clave: a.valor, nombre: a.valor, valor: a.diferencia ?? 0, texto: plataConSigno(a.diferencia),
    detalle: a.puntos === null ? undefined : puntos(a.puntos),
    ayuda: [a.valor, `${mesCorto(mes)}: ${plata(a.venta)} · ${mesCorto(anterior)}: ${plata(a.venta_antes)}`,
            `Diferencia ${plataConSigno(a.diferencia)} (${porcentaje(a.variacion)})`,
            `Aporte a la variación total: ${puntos(a.puntos, 2)}`],
  };
}

// ---------------------------------------------------------------------------
// Este año contra el anterior, mes a mes
// ---------------------------------------------------------------------------

function Leyenda({ items }: { items: { nombre: string; color: string }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
      {items.map((x) => (
        <span key={x.nombre} className="inline-flex items-center gap-1.5">
          <span aria-hidden className="inline-block h-0.5 w-4 rounded-full" style={{ background: x.color }} /> {x.nombre}
        </span>
      ))}
    </div>
  );
}

function GloboAnual({ active, payload, formato, anio, colores }: {
  active?: boolean; payload?: { payload: PuntoAnual }[]; formato: (v: number) => string; anio: number
  colores: { este: string; anterior: string }
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const filas: [string, number | null, string][] = [[String(anio), p.este, colores.este], [String(anio - 1), p.anterior, colores.anterior]];
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-pop dark:border-slate-700 dark:bg-slate-900">
      <p className="mb-1 text-slate-500 dark:text-slate-400">{p.nombre}</p>
      {filas.map(([n, v, c]) => (
        <p key={n} className="flex items-center gap-2 tabular-nums">
          <span aria-hidden className="inline-block h-0.5 w-3 rounded-full" style={{ background: c }} />
          <strong className="font-semibold text-slate-900 dark:text-slate-100">{v === null ? "—" : formato(v)}</strong>
          <span className="text-slate-500 dark:text-slate-400">{n}</span>
        </p>
      ))}
    </div>
  );
}

export function GraficoAnual({ puntos: datos, mes, formato, eje, desdeCero, etiqueta, columna }: {
  puntos: PuntoAnual[]; mes: string; formato: (v: number) => string; eje: (v: number) => string
  desdeCero: boolean; etiqueta: string; columna: string
}) {
  const oscuro = useOscuro();
  const anio = Number(mes.slice(0, 4));
  const colores = { este: oscuro ? COLOR.este.oscuro : COLOR.este.claro, anterior: oscuro ? COLOR.anterior.oscuro : COLOR.anterior.claro };
  const superficie = oscuro ? "#0f172a" : "#ffffff";
  // El mes elegido lleva su punto y su valor escrito (la etiqueta directa de la serie que importa).
  const elegido = datos.findIndex((p) => p.mes === mes);
  const [verTabla, setVerTabla] = useState(false);
  // Sin el cero (el margen), al menos dos puntos de alto: con un rango muy chico las rayas del eje repetían el número.
  const valores = datos.flatMap((p) => [p.este, p.anterior]).filter((v): v is number => v !== null);
  const dominio: [number | "auto", number | "auto"] = desdeCero ? [0, "auto"]
    : valores.length ? [Math.floor(Math.min(...valores) - 0.5), Math.ceil(Math.max(...valores) + 0.5)] : ["auto", "auto"];
  return (
    <div>
      <Leyenda items={[{ nombre: String(anio), color: colores.este }, { nombre: String(anio - 1), color: colores.anterior }]} />
      <div className="mt-2 h-56" role="img" aria-label={etiqueta}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={datos} margin={{ top: 22, right: 14, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={oscuro ? "#1e293b" : "#e2e8f0"} />
            <XAxis dataKey="nombre" tickLine={false} axisLine={{ stroke: oscuro ? "#334155" : "#cbd5e1" }} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={2} />
            <YAxis tickFormatter={eje} tickLine={false} axisLine={false} width={56} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" domain={dominio} />
            <Tooltip content={<GloboAnual formato={formato} anio={anio} colores={colores} />}
                     cursor={{ stroke: oscuro ? "#475569" : "#94a3b8", strokeWidth: 1 }} />
            <Line dataKey="anterior" stroke={colores.anterior} strokeWidth={2} dot={false} isAnimationActive={false}
                  activeDot={{ r: 4, stroke: superficie, strokeWidth: 2 }} strokeLinecap="round" strokeLinejoin="round" />
            <Line dataKey="este" stroke={colores.este} strokeWidth={2} isAnimationActive={false} strokeLinecap="round" strokeLinejoin="round"
                  activeDot={{ r: 4, stroke: superficie, strokeWidth: 2 }}
                  dot={(p: { cx?: number; cy?: number; index?: number }) => (
                    <circle key={`p${p.index}`} cx={p.cx} cy={p.cy} r={p.index === elegido ? 4 : 0} fill={colores.este} stroke={superficie} strokeWidth={2} />
                  )}
                  label={(p: { x?: number; y?: number; index?: number; value?: number }) => (
                    <text key={`e${p.index}`} x={p.x} y={(p.y ?? 0) - 10} textAnchor={p.index !== undefined && p.index > 8 ? "end" : "middle"}
                          stroke={superficie} strokeWidth={4} paintOrder="stroke" strokeLinejoin="round"
                          className="fill-slate-700 text-[11px] font-semibold dark:fill-slate-200">
                      {p.index === elegido && p.value !== undefined && p.value !== null ? formato(p.value) : ""}
                    </text>
                  )} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <button type="button" onClick={() => setVerTabla(!verTabla)} className="mt-2 text-xs text-slate-500 underline-offset-2 hover:underline dark:text-slate-400">
        {verTabla ? "Ocultar los números" : "Ver los números"}
      </button>
      {verTabla && (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className="text-slate-400"><th className="py-1 text-left font-normal">Mes</th><th className="py-1 text-right font-normal">{anio}</th>
                <th className="py-1 text-right font-normal">{anio - 1}</th><th className="py-1 text-right font-normal">{columna}</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {datos.filter((p) => p.este !== null || p.anterior !== null).map((p) => (
                <tr key={p.mes} className="text-slate-600 dark:text-slate-300">
                  <td className="py-1">{p.nombre}</td>
                  <td className="py-1 text-right">{p.este === null ? "—" : formato(p.este)}</td>
                  <td className="py-1 text-right">{p.anterior === null ? "—" : formato(p.anterior)}</td>
                  <td className="py-1 text-right">{p.este === null || p.anterior === null ? "—"
                    : desdeCero ? porcentaje(p.anterior ? 100 * (p.este / p.anterior - 1) : null) : puntos(p.este - p.anterior)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Resumen
// ---------------------------------------------------------------------------

function Respuesta({ n, pregunta, href, children }: { n: number; pregunta: string; href: string; children: ReactNode }) {
  return (
    <div className={`${CAJA} p-4 min-w-0 flex flex-col`}>
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{n}. {pregunta}</h3>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{children}</p>
      <a href={href} className="mt-auto pt-2 text-xs text-slate-500 underline-offset-2 hover:underline dark:text-slate-400">Ver el detalle</a>
    </div>
  );
}

export function Resumen({ g }: { g: Gestion }) {
  const r = g.resumen;
  const a = r.acumulado;
  const anio = Number(g.mes.slice(0, 4));
  const periodo = a.desde && a.desde !== a.hasta ? `${mesCorto(a.desde)} a ${mesCorto(a.hasta)}` : mesCorto(a.hasta);
  const notaAcum = a.variacion === null ? `${periodo}. Sin ${anio - 1} para comparar.`
    : a.meses_comparados < a.meses ? `${periodo}. La variación compara los ${a.meses_comparados} meses que hay de ${anio - 1}.`
    : `${periodo}, contra los mismos meses de ${anio - 1}${a.por_dia ? ", por día" : ""}.`;
  const pctMargen = a.venta > 0 ? (100 * a.margen) / a.venta : null;
  return (
    <Seccion id="resumen" titulo="Resumen">
      <p className="max-w-4xl text-lg leading-snug text-slate-900 dark:text-slate-100 sm:text-xl">{titular(g)}</p>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Indicador titulo={`Venta acumulada ${anio}`} valor={plata(a.venta)} cambio={a.variacion} contra={`vs ${anio - 1}`} nota={notaAcum} />
        <Indicador titulo={`Margen ${anio}, en pesos`} valor={plata(a.margen)} cambio={a.variacion_margen} contra={`vs ${anio - 1}`}
                   nota={pctMargen === null ? undefined : `${numero(pctMargen, 1)}% de la venta, sin IVA.`} />
        <AcaVa compacto titulo="Peso de los VIP en la venta de la tienda" falta="la venta total de la tienda por mes"
               quien="inteligencia comercial" />
        <Indicador titulo={`Clientes activos · ${mesCorto(g.mes)}`} valor={numero(r.clientes.ahora)} cambio={r.clientes.variacion}
                   contra={`vs ${mesCorto(g.anterior)}`} nota="Los VIP que compraron al menos una vez en el mes." />
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <Respuesta n={1} pregunta="¿Cómo nos fue?" href="#como-nos-fue">{comoNosFue(g)}</Respuesta>
        <Respuesta n={2} pregunta="¿Qué lo explica?" href="#que-lo-explica">{queLoExplica(g)}</Respuesta>
        <Respuesta n={3} pregunta="¿Qué podemos hacer?" href="#que-hacemos">{queHacemos(g)}</Respuesta>
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Cómo nos fue?
// ---------------------------------------------------------------------------

/** La marca «Acá va» adentro de una línea (para lo que falta en una tarjeta que sí tiene datos). */
export function AcaVaEnLinea() {
  return (
    <span className="mr-1.5 inline-block rounded-full border border-dashed border-slate-300 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-600 dark:text-slate-400">
      Acá va
    </span>
  );
}

export function ComoNosFue({ g, onVerSucursales }: { g: Gestion; onVerSucursales?: () => void }) {
  const v = g.resumen.venta;
  const anio = Number(g.mes.slice(0, 4));
  const venta = serieAnual(g.serie, g.mes, (m) => m.venta);
  const margen = serieAnual(g.serie, g.mes, margenPct);
  const m = g.resumen.margen;
  const sucursales = lasQueMasMovieron(g.sucursales, 5).restaron;
  const categorias = lasQueMasMovieron(g.categorias, 5);
  const ejeVenta = ejeDePlata(Math.max(0, ...g.serie.map((s) => s.venta)));
  const perdieron = g.sucursales.filter((s) => (s.diferencia ?? 0) < 0).length;
  const ganaron = g.sucursales.filter((s) => (s.diferencia ?? 0) > 0).length;
  const acum = g.resumen.acumulado;
  return (
    <Seccion id="como-nos-fue" titulo="¿Cómo nos fue?" frase={fraseComoNosFue(g)}>
      <div className="grid gap-4 lg:grid-cols-2">
        <Tarjeta titulo="Variación de la venta contra el año anterior"
                 sub={`${mesLargo(g.mes)} contra ${mesLargo(g.anterior)}, mismos clientes, sin IVA${g.por_dia ? ", por día" : ""}.`}
                 pie={acum.variacion === null ? undefined
                   : `En el año (${acum.meses_comparados} ${acum.meses_comparados === 1 ? "mes comparable" : "meses comparables"}): ${plata(acum.venta_comparable)} contra ${plata(acum.venta_antes)} (${porcentaje(acum.variacion)}).`}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-slate-400">
                  <th className="py-1.5 text-left font-normal" />
                  <th className="py-1.5 pl-2 text-right font-normal">{mesCorto(g.mes)}</th>
                  <th className="py-1.5 pl-2 text-right font-normal">{mesCorto(g.anterior)}</th>
                  <th className="py-1.5 pl-2 text-right font-normal">Variación</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                <tr>
                  <td className="py-2 pr-2 font-medium text-slate-800 dark:text-slate-200">Clientes VIP</td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(v.ahora)}</td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-500">{plata(v.antes)}</td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right"><Cambio v={v.variacion} /></td>
                </tr>
                {["Total de la tienda", "Resto (sin los VIP)"].map((n) => (
                  <tr key={n}>
                    <td className="py-2 pr-2 text-slate-600 dark:text-slate-300">{n}</td>
                    <td colSpan={3} className="py-2 pl-2 text-right text-xs text-slate-400"><AcaVaEnLinea />falta la venta total de la tienda</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Tarjeta>

        <AcaVa titulo="Peso de los VIP en la venta de la tienda" falta="la venta total de la tienda por mes (y por categoría, para ver el peso en cada una)"
               quien="inteligencia comercial (Power BI)">
          Con ese dato, acá va cuánto de lo que vende la tienda le venden a los VIP, mes a mes, contra el año anterior.
        </AcaVa>

        <Tarjeta titulo={`Venta VIP por mes, ${anio - 1} y ${anio}`} sub="Sin IVA. Pasá o tocá un mes para ver los dos años.">
          <GraficoAnual puntos={venta} mes={g.mes} formato={plata} eje={ejeVenta} desdeCero columna="Variación"
                        etiqueta={`Venta de los clientes VIP por mes, ${anio} contra ${anio - 1}`} />
        </Tarjeta>

        <Tarjeta titulo="Margen porcentual: cambio contra el año anterior"
                 sub={m.pct === null ? "Margen sobre la venta, sin IVA." : `En ${mesLargo(g.mes)} fue ${numero(m.pct, 1)}% de la venta${m.pct_antes === null ? "" : ` (${puntos(m.pct - m.pct_antes)} contra ${mesCorto(g.anterior)})`}.`}>
          <GraficoAnual puntos={margen} mes={g.mes} formato={(x) => `${numero(x, 1)}%`} eje={(x) => `${numero(x, 1)}%`} desdeCero={false}
                        columna="Cambio" etiqueta={`Margen sobre la venta por mes, ${anio} contra ${anio - 1}`} />
        </Tarjeta>

        <Tarjeta titulo="¿Dónde se perdió la venta? Por sucursal"
                 sub={`Las ${sucursales.length || 5} sucursales con más venta perdida contra ${mesLargo(g.anterior)}, en pesos y en puntos de la variación total.`}
                 pie={g.hay_anterior && g.sucursales.length ? (
                   <span>
                     De {g.sucursales.length} sucursales, {perdieron} vendieron menos y {ganaron} más.{" "}
                     {onVerSucursales && <button type="button" onClick={onVerSucursales} className="underline underline-offset-2">Ver todas</button>}
                   </span>
                 ) : undefined}>
          {sucursales.length ? (
            <BarrasDeVariacion etiqueta="Las sucursales que más venta perdieron"
                               grupos={[{ filas: sucursales.map((s) => filaDeAporte(s, g.mes, g.anterior)) }]} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "Ninguna sucursal perdió venta." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </Tarjeta>

        <Tarjeta titulo="¿Dónde se perdió la venta? Por categoría"
                 sub="Las 5 que más restaron y las 5 que más sumaron, en pesos y en puntos de la variación total."
                 pie={<span><AcaVaEnLinea />la variación de la tienda en cada categoría: falta la venta total por categoría.</span>}>
          {categorias.restaron.length || categorias.sumaron.length ? (
            <BarrasDeVariacion etiqueta="Las categorías que más restaron y más sumaron" grupos={[
              { titulo: "Restaron", filas: categorias.restaron.map((c) => filaDeAporte(c, g.mes, g.anterior)) },
              { titulo: "Sumaron", filas: categorias.sumaron.map((c) => filaDeAporte(c, g.mes, g.anterior)) },
            ].filter((x) => x.filas.length)} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "No hay categorías cargadas para este mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </Tarjeta>
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Qué lo explica?
// ---------------------------------------------------------------------------

function valorDelFactor(f: Factor, ahora: boolean) {
  const x = ahora ? f.ahora : f.antes;
  return f.factor === "gasto_por_compra" ? plata(x) : numero(x, f.factor === "compras_por_cliente" ? 2 : 0);
}

export function QueLoExplica({ g }: { g: Gestion }) {
  const d = g.descomposicion;
  const conVariacion = g.segmentos.filter((s) => s.diferencia !== null);
  return (
    <Seccion id="que-lo-explica" titulo="¿Qué lo explica?" frase={fraseQueLoExplica(g)}>
      <div className="grid gap-4 lg:grid-cols-2">
        <Tarjeta titulo="Descomposición de la variación de venta"
                 sub="Clientes activos × compras por cliente × gasto por compra, con el método LMDI: los tres efectos suman la variación total.">
          {d ? (
            <>
              <BarrasDeVariacion etiqueta="Lo que aportó cada factor a la variación" grupos={[{
                filas: d.factores.map((f) => ({
                  clave: f.factor, nombre: NOMBRE_DEL_FACTOR[f.factor], valor: f.efecto, texto: plataConSigno(f.efecto),
                  detalle: puntos(f.puntos),
                  ayuda: [NOMBRE_DEL_FACTOR[f.factor], `${mesCorto(g.mes)}: ${valorDelFactor(f, true)} · ${mesCorto(g.anterior)}: ${valorDelFactor(f, false)} (${porcentaje(f.variacion)})`,
                          `Efecto en la venta: ${plataConSigno(f.efecto)}`],
                })),
              }]} />
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-xs tabular-nums">
                  <thead>
                    <tr className="text-slate-400">
                      <th className="py-1 text-left font-normal">Factor</th>
                      <th className="py-1 text-right font-normal">{mesCorto(g.mes)}</th>
                      <th className="py-1 text-right font-normal">{mesCorto(g.anterior)}</th>
                      <th className="py-1 text-right font-normal">Cambio</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 text-slate-600 dark:divide-slate-800 dark:text-slate-300">
                    {d.factores.map((f) => (
                      <tr key={f.factor}>
                        <td className="py-1">{NOMBRE_DEL_FACTOR[f.factor]}</td>
                        <td className="py-1 text-right">{valorDelFactor(f, true)}</td>
                        <td className="py-1 text-right">{valorDelFactor(f, false)}</td>
                        <td className="py-1 text-right">{porcentaje(f.variacion)}</td>
                      </tr>
                    ))}
                    <tr className="font-medium text-slate-800 dark:text-slate-100">
                      <td className="py-1">Venta</td>
                      <td className="py-1 text-right">{plata(d.venta)}</td>
                      <td className="py-1 text-right">{plata(d.venta_antes)}</td>
                      <td className="py-1 text-right">{plataConSigno(d.total)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          ) : (
            <p className="text-sm text-slate-500">{queLoExplica(g)}</p>
          )}
        </Tarjeta>

        <Tarjeta titulo="Venta por tipo de cliente: quién explica la caída"
                 sub="Por el estado de cada cliente hoy (las reglas, en Definiciones). Diferencia contra el mismo mes del año anterior, en pesos y en puntos.">
          {conVariacion.length ? (
            <BarrasDeVariacion etiqueta="La diferencia de venta por estado del cliente" grupos={[{
              filas: conVariacion.map((s) => ({
                clave: s.segmento, nombre: s.segmento, valor: s.diferencia ?? 0, texto: plataConSigno(s.diferencia),
                detalle: s.puntos === null ? undefined : puntos(s.puntos),
                ayuda: [s.segmento, `${mesCorto(g.mes)}: ${plata(s.venta)} de ${numero(s.clientes)} clientes`,
                        `${mesCorto(g.anterior)}: ${plata(s.venta_antes)} de ${numero(s.clientes_antes)} clientes`],
              })),
            }]} />
          ) : (
            <p className="text-sm text-slate-500">Falta {mesLargo(g.anterior)} para comparar.</p>
          )}
          <p className="mt-4 text-xs text-slate-400 dark:text-slate-500">
            <span className="mr-1.5 rounded-full border border-dashed border-slate-300 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide dark:border-slate-600">Acá va</span>
            los tipos de cliente por lo que compran (frescos, rotisería, almacén y limpieza, electro, mixto): llegan en la etapa 2, con el detalle por categoría de cada cliente.
          </p>
        </Tarjeta>

        <AcaVa titulo="Eventos comerciales: ¿valieron la pena?"
               falta="la venta por día y el calendario promocional (cada promo con sus fechas, mecánica, descuento y lo que incluye)"
               quien="inteligencia comercial y el equipo de promociones">
          Con eso, para cada evento: la venta extra contra el ritmo del resto del mes y contra la misma semana del año anterior, el margen extra y lo que se adelantó de los días siguientes.
        </AcaVa>

        <AcaVa titulo="Qué productos y promociones explican la variación"
               falta="para las promociones, la marca de promo en cada línea del ticket y el calendario promocional"
               quien="inteligencia comercial" etapa="Los productos y las subcategorías que sumaron y restaron llegan en la etapa 2, con el detalle que ya se carga.">
          Los artículos que más sumaron y restaron, los que empezaron y dejaron de comprarse, y cuánto de la variación es efecto de una promo.
        </AcaVa>
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Qué podemos hacer?
// ---------------------------------------------------------------------------

export function TablaDeExpuestos({ filas: todas, onAbrir, compacta = false, primeros }: {
  filas: Expuesto[]; onAbrir: (id: number) => void; compacta?: boolean
  /** Cuántos se ven de entrada (el resto, con «Ver los N»). */
  primeros?: number
}) {
  const [todos, setTodos] = useState(false);
  const filas = primeros && !todos ? todas.slice(0, primeros) : todas;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-400">
            <th className="py-2 font-normal">Cliente</th>
            <th className="py-2 text-right font-normal">Venta expuesta</th>
            {!compacta && <th className="hidden py-2 text-right font-normal sm:table-cell">Compra por trimestre</th>}
            {!compacta && <th className="hidden py-2 text-right font-normal sm:table-cell">Prob. de abandono</th>}
            <th className="py-2 pl-4 font-normal">Acción</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {filas.map((e) => (
            <tr key={e.id_cliente}>
              <td className="py-2 pr-3">
                <button type="button" onClick={() => onAbrir(e.id_cliente)} className="tabular-nums font-medium text-slate-800 underline-offset-2 hover:underline dark:text-slate-200">
                  {e.id_cliente}
                </button>
              </td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(e.venta_expuesta)}</td>
              {!compacta && <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(e.venta_trimestral)}</td>}
              {!compacta && <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{Math.round(e.riesgo_abandono * 100)}%</td>}
              <td className="py-2 pl-4 text-slate-600 dark:text-slate-300">{e.accion || accionPorEstado(e.segmento)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {primeros && todas.length > primeros && (
        <button type="button" onClick={() => setTodos(!todos)} className="mt-2 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200">
          {todos ? "Ver menos" : `Ver los ${todas.length}`}
        </button>
      )}
    </div>
  );
}

function accionPorEstado(segmento: string): string {
  if (segmento === "Perdido") return "Una oferta para que vuelva.";
  if (segmento === "En riesgo" || segmento === "Bajando") return "Contacto personal o un beneficio en lo que más compra.";
  return "Un beneficio en lo que más compra.";
}

export function QueHacemos({ g, informe, prediccion, onAbrirCliente, grafico }: {
  g: Gestion
  informe: { mes: string; analisis: string } | null
  prediccion: { suya: Prediccion | null; rapida: Prediccion | null }
  onAbrirCliente: (id: number) => void
  grafico: ReactNode
}) {
  const queHaria = informe ? seccionDelInforme(informe.analisis, "Qué haría") : null;
  const p = prediccion.suya?.venta ? prediccion.suya : prediccion.rapida;
  const errorMedio = errorPromedio(g.aciertos);
  // La proyección es del mes que sigue al último cargado: se compara con ese.
  const ultimo = g.serie.find((s) => s.mes === g.ultimo_mes);
  return (
    <Seccion id="que-hacemos" titulo="¿Qué podemos hacer para revertirlo?" frase={fraseQueHacemos(g)}>
      <div className="grid gap-4 lg:grid-cols-2">
        <Tarjeta titulo="Qué haría" estimacion
                 sub="Los clientes con más venta expuesta: lo que compran por trimestre × su probabilidad de abandono (de Valentina).">
          {queHaria && (
            <div className="mb-4 rounded-xl bg-slate-50 p-3 text-sm leading-relaxed text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1 [&_strong]:text-slate-900 dark:[&_strong]:text-slate-100 [&_ul]:list-disc [&_ul]:pl-5">
              <p className="mb-1 text-xs text-slate-500 dark:text-slate-400">Valentina, en su informe de {mesLargo(informe!.mes)}:</p>
              <ReactMarkdown>{queHaria}</ReactMarkdown>
            </div>
          )}
          {g.expuestos.length ? (
            <>
              <TablaDeExpuestos filas={g.expuestos.slice(0, 5)} onAbrir={onAbrirCliente} compacta />
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Entre los {g.expuestos.length}: {plata(g.expuestos.reduce((s, e) => s + e.venta_expuesta, 0))} por trimestre expuestos. La lista entera, en el Detalle.
              </p>
            </>
          ) : (
            <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente (lo hace con su análisis del mes).</p>
          )}
        </Tarjeta>

        <Tarjeta titulo="Predicción" estimacion
                 sub={prediccion.suya?.venta ? "De Valentina, con su margen de error." : "Cálculo rápido de la plataforma: Valentina todavía no analizó este mes."}>
          {p?.venta ? (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className="text-xs text-slate-500">Venta esperada de {mesLargo(p.mes)}</p>
                  <p className="text-2xl font-semibold text-slate-900 dark:text-slate-100">{plata(p.venta)}</p>
                  {p.desde && p.hasta ? <p className="text-xs tabular-nums text-slate-500">entre {plata(p.desde)} y {plata(p.hasta)}</p> : null}
                </div>
                <div className="flex flex-col items-end gap-0.5">
                  {ultimo && <Cambio v={variacion(p.venta, ultimo.venta)} contra={`vs ${mesCorto(ultimo.mes)}`} />}
                  {p.contra_anio_anterior !== undefined && <Cambio v={p.contra_anio_anterior ?? null} contra="vs el mismo mes del año pasado" />}
                </div>
              </div>
              {p.como && (
                <p className="mt-2 text-xs text-slate-400 dark:text-slate-500">
                  Cómo: {p.como}.{p.margen_error ? ` Se equivoca en promedio un ${numero(p.margen_error, 1)}%.` : ""}
                </p>
              )}
            </>
          ) : (
            <p className="text-sm text-slate-500">Hace falta al menos un mes cargado.</p>
          )}
          <dl className="mt-4 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className="text-xs text-slate-500">Clientes en riesgo de abandono</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {g.valentina.con_probabilidad ? numero(g.valentina.riesgo_alto.clientes) : "—"}
              </dd>
              <dd className="text-xs text-slate-500">
                {g.valentina.con_probabilidad
                  ? `${Math.round(100 * g.definiciones.riesgo_alto)}% o más de probabilidad · ${plata(g.valentina.riesgo_alto.venta_3m)} en los últimos 3 meses`
                  : "Valentina todavía no la publicó"}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className="text-xs text-slate-500">Cuánto acertó</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {errorMedio === null ? "—" : `se equivocó ${numero(errorMedio, 1)}% en promedio`}
              </dd>
              <dd className="text-xs text-slate-500">
                {g.aciertos.length ? g.aciertos.slice(-3).map((a) => `${mesCorto(a.mes)}: ${porcentaje(a.error)}`).join(" · ") : "Todavía no hay predicciones cumplidas para comparar"}
              </dd>
            </div>
          </dl>
          {g.valentina.proxima.length > 0 && (
            <div className="mt-4">
              <p className="text-xs text-slate-500">Próxima categoría que van a comprar (según Valentina)</p>
              <ul className="mt-1.5 divide-y divide-slate-100 text-sm dark:divide-slate-800">
                {g.valentina.proxima.slice(0, 4).map((x) => (
                  <li key={x.categoria} className="flex justify-between gap-3 py-1.5">
                    <span className="truncate text-slate-700 dark:text-slate-300">{x.categoria}</span>
                    <span className="whitespace-nowrap tabular-nums text-slate-500">{numero(x.clientes)} clientes · {plata(x.potencial_mensual)}/mes</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Tarjeta>

        <div className="lg:col-span-2">{grafico}</div>

        <GruposParaAccionar g={g} />

        <Tarjeta className="lg:col-span-2" titulo="Oportunidades de crecimiento y recuperación" estimacion
                 sub="Con lo que hay hoy: lo que Valentina ve que cada cliente podría sumar y lo que bajaron los que compran menos.">
          <dl className="grid grid-cols-1 gap-3 text-sm md:grid-cols-3">
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className="text-xs text-slate-500">Para crecer, por mes</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{g.valentina.potencial.clientes ? plata(g.valentina.potencial.mensual) : "—"}</dd>
              <dd className="text-xs text-slate-500">
                {g.valentina.potencial.clientes ? `${numero(g.valentina.potencial.clientes)} clientes que podrían comprar más (la brecha contra clientes parecidos)` : "Valentina todavía no publicó el potencial de cada cliente"}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className="text-xs text-slate-500">Para recuperar, por trimestre</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{plata(g.recuperar.venta)}</dd>
              <dd className="text-xs text-slate-500">{numero(g.recuperar.clientes)} clientes «Bajando» o «En riesgo»: lo que compraban de más en los 3 meses anteriores</dd>
            </div>
            <div className="rounded-xl border-[1.5px] border-dashed border-slate-300 p-3 text-xs leading-relaxed text-slate-500 dark:border-slate-700 dark:text-slate-400">
              <AcaVaEnLinea />
              cuánto dejamos sobre la mesa (gasto estimado fuera de la tienda), las categorías que compran de menos contra clientes parecidos, la primera compra y los productos puente.
              Llegan con los productos y subcategorías (etapa 2) y un supuesto del gasto del hogar, con su fuente.
            </div>
          </dl>
        </Tarjeta>
      </div>
    </Seccion>
  );
}

function GruposParaAccionar({ g }: { g: Gestion }) {
  const [todos, setTodos] = useState(false);
  const [bajando, setBajando] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fijos = g.grupos.filter((x) => !x.clave.startsWith("dejaron:"));
  const dejaron = g.grupos.filter((x) => x.clave.startsWith("dejaron:"));
  const visibles = [...fijos, ...(todos ? dejaron : dejaron.slice(0, 4))];

  async function bajar(gr: Grupo) {
    setBajando(gr.clave);
    setError(null);
    try {
      const r = await clientesVipApi.grupo(gr.clave, g.mes);
      if (!r.ok) throw new Error(String(r.status));
      const blob = await r.blob();
      const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? "vip_grupo.csv";
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = nombre;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch {
      setError(`No se pudo bajar la lista de «${gr.nombre}». Probá de nuevo.`);
    } finally {
      setBajando(null);
    }
  }

  return (
    <Tarjeta className="lg:col-span-2" titulo="Grupos para accionar" estimacion
             sub="Con reglas simples. La venta en juego es una estimación. Un cliente puede estar en más de un grupo.">
      {/* En la notebook, una tabla; en el celular, cada grupo en su bloque (los montos no se parten). */}
      <div role="table" aria-label="Grupos para accionar" className="text-sm">
        <div role="row" className="hidden grid-cols-[minmax(0,1.3fr)_5.5rem_7.5rem_minmax(0,1fr)_7.5rem] gap-4 pb-2 text-xs text-slate-400 md:grid">
          <span role="columnheader">Grupo</span>
          <span role="columnheader" className="text-right">Clientes</span>
          <span role="columnheader" className="text-right">Venta en juego</span>
          <span role="columnheader">Acción posible</span>
          <span role="columnheader" className="sr-only">Lista</span>
        </div>
        <div className="divide-y divide-slate-100 border-t border-slate-100 dark:divide-slate-800 dark:border-slate-800 md:border-t-0">
          {visibles.map((gr) => (
            <div key={gr.clave} role="row"
                 className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 py-3 md:grid-cols-[minmax(0,1.3fr)_5.5rem_7.5rem_minmax(0,1fr)_7.5rem] md:items-start">
              <div role="cell" className="min-w-0">
                <p className="font-medium text-slate-800 dark:text-slate-200">{gr.nombre}</p>
                {(gr.falta || !gr.clave.startsWith("dejaron:")) && (
                  <p className="mt-0.5 text-xs leading-snug text-slate-500 dark:text-slate-400">{gr.falta ?? gr.regla}</p>
                )}
              </div>
              <div className="flex flex-col items-end gap-0.5 md:contents">
                <div role="cell" className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-300">
                  <span className="text-xs text-slate-400 md:hidden">Clientes </span>{gr.clientes === null ? "—" : numero(gr.clientes)}
                </div>
                <div role="cell" className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-300">
                  <span className="text-xs text-slate-400 md:hidden">En juego </span>{gr.venta_en_juego === null ? "—" : plata(gr.venta_en_juego)}
                </div>
              </div>
              <p role="cell" className="col-span-2 text-xs leading-snug text-slate-600 dark:text-slate-300 md:col-span-1 md:text-sm">
                {gr.accion}
              </p>
              <div role="cell" className="col-span-2 md:col-span-1 md:text-right">
                {gr.clientes ? (
                  <button type="button" onClick={() => bajar(gr)} disabled={bajando !== null} title="Bajar la lista para Salesforce"
                          aria-label={`Bajar la lista de ${gr.nombre}`}
                          className="inline-flex items-center whitespace-nowrap gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
                    {bajando === gr.clave ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                    Bajar lista
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      </div>
      {dejaron.length > 4 && (
        <button type="button" onClick={() => setTodos(!todos)} className="mt-2 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200">
          {todos ? "Ver menos" : `Ver los ${dejaron.length} grupos de categorías dejadas`}
        </button>
      )}
      {error && <p className="mt-2 text-sm text-red-700 dark:text-red-400">{error}</p>}
      {dejaron.some((x) => !x.falta) && (
        <p className="mt-3 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
          <strong className="font-semibold text-slate-700 dark:text-slate-200">Dejaron una categoría:</strong> {dejaron.find((x) => !x.falta)?.regla}
        </p>
      )}
      <p className="mt-2 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        Cada lista trae el id de cliente, el grupo y la columna «control»: 1 para la mitad que no recibe la acción (elegida siempre igual, por un sorteo fijo), 0 para el resto.
        Al mes siguiente se compara cuánto compraron unos y otros: así se sabe si la acción rindió. Queda anotado quién bajó cada lista.
      </p>
      <p className="mt-2 text-xs leading-relaxed text-slate-400 dark:text-slate-500">
        <AcaVaEnLinea />el resultado de cada acción contra su grupo de control: falta el registro de acciones de Salesforce (a quién se le mandó qué y cuándo).
      </p>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// El Detalle
// ---------------------------------------------------------------------------

/** Un bloque del Detalle: cerrado de entrada; la página puede abrirlo (Valentina, un segmento, la calidad). */
export function Desplegable({ id, titulo, resumen, abierto, onCambio, children }: {
  id: string; titulo: string; resumen?: string; abierto: boolean; onCambio: (abierto: boolean) => void; children: ReactNode
}) {
  return (
    <details id={id} open={abierto} onToggle={(e) => { if (e.currentTarget.open !== abierto) onCambio(e.currentTarget.open); }}
             className="scroll-mt-20 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <summary className="cursor-pointer px-5 py-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {titulo}{resumen ? <span className="font-normal text-slate-400"> · {resumen}</span> : null}
      </summary>
      {abierto && (
        <div className="space-y-4 border-t border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/40 sm:p-4">{children}</div>
      )}
    </details>
  );
}

export function TodasLasSucursales({ g }: { g: Gestion }) {
  const filas = [...g.sucursales].sort((a, b) => (a.diferencia ?? 0) - (b.diferencia ?? 0));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-400">
            <th className="py-2 font-normal">Sucursal</th>
            <th className="py-2 text-right font-normal">{mesCorto(g.mes)}</th>
            <th className="hidden py-2 text-right font-normal sm:table-cell">{mesCorto(g.anterior)}</th>
            <th className="py-2 text-right font-normal">Diferencia</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Variación</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Puntos</th>
            <th className="hidden py-2 text-right font-normal lg:table-cell">Clientes</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {filas.map((s) => (
            <tr key={s.valor}>
              <td className="py-2 pr-3 text-slate-800 dark:text-slate-200">{s.valor}</td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(s.venta_antes)}</td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plataConSigno(s.diferencia)}</td>
              <td className="hidden py-2 text-right md:table-cell"><Cambio v={s.variacion} /></td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{s.puntos === null ? "—" : numero(s.puntos, 2)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 lg:table-cell">{numero(s.clientes)}</td>
            </tr>
          ))}
          {!filas.length && <tr><td colSpan={7} className="py-6 text-center text-slate-500">No hay sucursales cargadas para este mes.</td></tr>}
        </tbody>
      </table>
    </div>
  );
}

export function SucursalPrincipal({ g }: { g: Gestion }) {
  const total = g.sucursal_principal.reduce((s, x) => s + x.clientes, 0) || 1;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-slate-400">
            <th className="py-2 font-normal">Sucursal principal</th>
            <th className="py-2 text-right font-normal">Clientes</th>
            <th className="hidden py-2 text-right font-normal sm:table-cell">Parte</th>
            <th className="py-2 text-right font-normal">Venta 12 meses</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Bajando, en riesgo o perdidos</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {g.sucursal_principal.map((s) => (
            <tr key={s.sucursal ?? "—"}>
              <td className="py-2 pr-3 text-slate-800 dark:text-slate-200">{s.sucursal ?? "Sin dato"}</td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{numero(s.clientes)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{numero((100 * s.clientes) / total, 1)}%</td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta_12m)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{numero(s.bajando)} ({numero((100 * s.bajando) / (s.clientes || 1), 0)}%)</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Glosario({ g }: { g: Gestion }) {
  const d = g.definiciones;
  const terminos: [string, string][] = [
    ["Clientes VIP", "Los 10.000 clientes con más venta del año anterior (sin cuentas atípicas). Siempre se comparan los mismos clientes."],
    ["Venta y margen", "Sin IVA, como vienen en el archivo. El margen en % es margen sobre venta."],
    ["Contra el año anterior", "El mismo mes del año anterior. Si los meses tienen distinta cantidad de días (un febrero bisiesto), se compara la venta por día."],
    ["Clientes activos", "Los VIP que compraron al menos una vez en el mes."],
    ["Compras por cliente y gasto por compra", "Compras (tickets) del mes sobre clientes activos, y venta sobre compras."],
    ["Descomposición (LMDI)", "Reparte la variación de la venta en clientes activos, compras por cliente y gasto por compra; los tres efectos suman exactamente la variación total."],
    ["Puntos de la variación", "La diferencia de una sucursal, categoría o factor sobre la venta del año anterior × 100: los puntos de todas suman la variación total en %."],
    ["Puntaje de riesgo (0 a 100)", d.riesgo],
    ["Probabilidad de abandono", "La estima el modelo de Valentina para cada cliente: qué tan probable es que deje de comprar en los próximos meses. No es lo mismo que el puntaje ni que el estado."],
    ["Venta expuesta", "Lo que el cliente compra por trimestre (el mayor de los últimos 3 meses y los 3 anteriores) × su probabilidad de abandono. Es una estimación."],
    ["Alto riesgo de abandono", `Probabilidad de abandono de ${Math.round(100 * d.riesgo_alto)}% o más.`],
    ["Bajaron la frecuencia", `Vienen ${d.menos_dias_por_mes} días o más por mes menos que hace un año, en promedio de los últimos ${d.meses_frecuencia} meses contra los mismos del año anterior.`],
    ["Categoría dejada", "Según el análisis de Valentina: la compraba seguido y hace 3 meses que no la compra. La venta en juego es lo que compraba de ella por trimestre (de sus 3 categorías principales de cada mes: es un piso)."],
    ["Categoría descubierta", "Según el análisis de Valentina: la compra desde hace poco y antes no la compraba."],
    ["Grupo de control", "La mitad de cada lista, elegida siempre igual, que no recibe la acción: sirve para medir si la acción rindió."],
    ["Estimación", "Lo que no es un dato del archivo sino un cálculo o un modelo (la proyección, la venta expuesta, la venta en juego, el potencial)."],
  ];
  return (
    <div className="space-y-5 text-sm">
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Estado del cliente (microsegmento): se mira en este orden y la primera regla que se cumple decide</p>
        <dl className="mt-2 divide-y divide-slate-100 dark:divide-slate-800">
          {d.segmentos.map((s) => (
            <div key={s.segmento} className="grid gap-1 py-2 sm:grid-cols-[9rem_1fr]">
              <dt className="font-medium text-slate-800 dark:text-slate-200">{s.segmento}</dt>
              <dd className="text-slate-600 dark:text-slate-300">{s.regla}</dd>
            </div>
          ))}
        </dl>
      </div>
      <dl className="divide-y divide-slate-100 dark:divide-slate-800">
        {terminos.map(([t, x]) => (
          <div key={t} className="grid gap-1 py-2 sm:grid-cols-[13rem_1fr]">
            <dt className="font-medium text-slate-800 dark:text-slate-200">{t}</dt>
            <dd className="text-slate-600 dark:text-slate-300">{x}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** La banda de arriba (siempre a la vista): hasta cuándo hay datos y si algo vino mal. */
export function BandaDeCalidad({ g, onVer }: { g: Gestion; onVer: () => void }) {
  const avisos = g.calidad.avisos;
  const carga = g.calidad.ultima_carga;
  const fecha = carga?.fecha ? new Date(carga.fecha).toLocaleDateString("es-UY", { day: "numeric", month: "numeric", year: "numeric" }) : null;
  const hay = avisos.length > 0;
  return (
    <div role="status" className={`rounded-2xl border px-4 py-3 text-sm ${hay
      ? "border-amber-300 bg-amber-50/70 dark:border-amber-700/60 dark:bg-amber-900/20"
      : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 text-slate-700 dark:text-slate-200">
          {hay ? <TriangleAlert size={16} className="shrink-0 text-amber-600 dark:text-amber-400" /> : <CheckCircle2 size={16} className="shrink-0 text-emerald-600 dark:text-emerald-400" />}
          <span>
            <strong className="font-semibold">Calidad de los datos:</strong>{" "}
            {hay ? `${avisos.length} ${avisos.length === 1 ? "aviso" : "avisos"}` : "sin avisos"} · datos hasta {mesLargo(g.ultimo_mes)}
            {fecha ? ` · última carga ${fecha}` : ""}
          </span>
        </p>
        <button type="button" onClick={onVer} className="text-xs text-slate-600 underline underline-offset-2 dark:text-slate-300">Ver el panel</button>
      </div>
      {hay && (
        <ul className="mt-2 space-y-1 pl-6 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
          {avisos.slice(0, 3).map((a, i) => <li key={i} className="list-disc">{a.texto}</li>)}
          {avisos.length > 3 && <li className="list-none text-slate-500">y {avisos.length - 3} más en el panel.</li>}
        </ul>
      )}
    </div>
  );
}

export function PanelDeCalidad({ g, informe }: { g: Gestion; informe: { mes: string; analisis: string } | null }) {
  const noSe = informe ? seccionDelInforme(informe.analisis, "Lo que no sé todavía") : null;
  const carga = g.calidad.ultima_carga;
  return (
    <div className="space-y-5 text-sm">
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Avisos de {mesLargo(g.mes)}</p>
        {g.calidad.avisos.length ? (
          <ul className="mt-2 space-y-1.5">
            {g.calidad.avisos.map((a, i) => (
              <li key={i} className="flex gap-2 text-slate-700 dark:text-slate-300">
                <TriangleAlert size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" /> <span>{a.texto}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 flex items-center gap-2 text-slate-600 dark:text-slate-300"><CheckCircle2 size={14} className="text-emerald-600 dark:text-emerald-400" /> Nada raro: están las categorías y sucursales de siempre, ningún campo vino vacío y no hay saltos.</p>
        )}
      </div>
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Cobertura de cada dato en {mesLargo(g.mes)}</p>
        <table className="mt-2 w-full text-sm">
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {g.calidad.cobertura.map((c) => (
              <tr key={c.campo}>
                <td className="py-1.5 pr-3 text-slate-700 dark:text-slate-300">{c.campo}</td>
                <td className="py-1.5 text-right tabular-nums text-slate-500">
                  {c.con_dato === null ? "no viene en el archivo" : `${numero(c.con_dato)} de ${numero(c.total)} (${c.total ? numero((100 * c.con_dato) / c.total, 0) : 0}%)`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">
        {carga ? `Última carga: ${carga.archivo}${carga.fecha ? `, el ${new Date(carga.fecha).toLocaleDateString("es-UY")}` : ""}. ` : ""}
        Datos de {mesLargo(g.primer_mes)} a {mesLargo(g.ultimo_mes)}.
        {g.calidad.cargas_cortadas ? ` ${g.calidad.cargas_cortadas} ${g.calidad.cargas_cortadas === 1 ? "carga quedó cortada" : "cargas quedaron cortadas"} a la mitad (ver Archivos cargados).` : ""}
      </p>
      {noSe && (
        <div className="rounded-xl bg-slate-50 p-3 text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-0.5 [&_p]:my-1 [&_ul]:list-disc [&_ul]:pl-5">
          <p className="mb-1 text-xs text-slate-500 dark:text-slate-400">Lo que Valentina dice que todavía no sabe ({mesLargo(informe!.mes)}):</p>
          <ReactMarkdown>{noSe}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}
