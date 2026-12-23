"use client";
// El informe del mes de Clientes VIP para la gerencia (etapa 1, 20/12/2026).
// Emilia (dueña de Clientes VIP): «corto, al grano», en tres preguntas —
// ¿Cómo nos fue? ¿Qué lo explica? ¿Qué podemos hacer? — y lo demás en el
// Detalle. Carolina: el glosario, el panel de calidad de los datos y el riesgo
// explicado en la ficha. Lo que la base no tiene va en un recuadro «Acá va»
// que dice qué falta y quién lo pasa, sin inventar números (uno por dato que
// falta). Lo estimado lleva la etiqueta «Estimación».
//
// Etapa 4 (22/12/2026): cada grupo para accionar (y el grupo del filtro, en sus
// predicciones) tiene «Registrar acción», y la Predicción muestra el escenario
// con acción con lo que rindieron las acciones medidas (antes, dos «Acá va»).
//
// Las herramientas (22/12/2026): cada parte vive en su herramienta, así que los
// links de adentro (los «Ver el detalle» del Resumen, «Ver acciones», «La lista
// entera») llevan a la herramienta con el mes y el filtro (EnlaceVip), no a un
// ancla de la misma página.
//
// La etapa 5 (23/12/2026): «Margen: ¿por qué cambió?» pasa a ser el margen por artículo (MargenPorArticulo, que entra
// por `margen` en QueLoExplica; esta tarjeta queda para cuando no hay margen por artículo o el servidor es uno de
// antes, sin el pie de promociones), el cierre del año de la Predicción sale de /escenarios (CierreDelAnio, por
// `cierreDelServidor`) y la celda «Acá va» de las oportunidades pasa a ser el link a Oportunidades.
//
// Etapa 6 (22/12/2026): el cuarto indicador del Resumen y la tarjeta «Peso en la tienda» de ¿Cómo nos fue? los pone
// quien llama (PesoEnLaTienda.tsx, con el pedido guardado en el proveedor); cada grupo para accionar (y el grupo del
// filtro) suma «Cómo se compone», que abre su ventana.
//
// Los gráficos siguen el método de dataviz: un solo eje, colores en orden fijo
// y validados en claro y oscuro (azul este año y naranja el anterior; azul lo
// que suma y rojo lo que resta), leyenda, tooltip, y cada valor también
// escrito en la tarjeta o en su tabla. Las notas van en slate-500 (claro) y
// slate-400 (oscuro): con el gris más claro no llegaban a 4,5:1.
import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { CartesianGrid, ErrorBar, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, ChevronDown, ChevronUp, ClipboardPlus, Download, FilterX, Loader2, PieChart, TriangleAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { clientesVipApi } from "@/lib/api";
import type { Aporte, Efectos, Eventos, Expuesto, Factor, Gestion, Grupo, PrediccionesDelGrupo, PuntoAnual, Reparto } from "@/lib/clientes-vip/gestion";
import { claveDelFiltro, nombreDeLaLista, textoDelGrupo, type Filtro, type Traducir } from "@/lib/clientes-vip/filtro";
import {
  NOMBRE_DEL_FACTOR, ausentesEnPalabras, noSeFiltra, bandaPlegada, barrasDivergentes, cierreDelAnio, comoNosFue, conEsperada, dondeCambio, ejeRedondo,
  errorPromedio, fechasDelEvento, firmaDeAvisos, fraseComoNosFue, fraseDeEventos, fraseQueHacemos, fraseQueLoExplica, lasQueMasMovieron,
  fuenteDelMargen, margenPct, medicionEnPalabras, parteDeLaVariacion, periodoDePrueba, plataConSigno, porcentaje, puntos, puntosDelMargen, queHacemos,
  queLoExplica, resumenDelGrupo, seccionDelInforme, serieAnual, titular, variacionDelMes,
} from "@/lib/clientes-vip/gestion";
import type { Prediccion } from "@/lib/clientes-vip/tipos";
import { escenarioConAccion, escenarioEn, nombreDelSegmento, pesos, pesosConSigno, type AccionesVip } from "@/lib/clientes-vip/acciones";
import { ejeDePlata, mesCorto, mesLargo, numero, plata, variacion } from "@/lib/clientes-vip/tipos";
import { CAJA, Cambio, TITULO } from "./Piezas";
// Los botones de cada grupo, iguales a los de Selección (antes, más chicos y con otro radio).
import { BOTON_CHICO, ROTULO_ESTIMACION } from "./Etapa6Piezas";
import EnlaceVip from "./EnlaceVip";
import { ICONO } from "./aspecto";
import type { Herramienta } from "@/lib/clientes-vip/herramientas";

// Los colores de los datos (paleta de dataviz, validada contra el blanco y el slate-900 de las tarjetas).
const COLOR = {
  este: { claro: "#2a78d6", oscuro: "#3987e5" },
  anterior: { claro: "#eb6834", oscuro: "#d95926" },
};
const SUMA = "bg-[#2a78d6] dark:bg-[#3987e5]";
const RESTA = "bg-[#e34948] dark:bg-[#e66767]";
// Las notas con contenido (contra qué se compara, de dónde sale un número).
const NOTA = "text-slate-500 dark:text-slate-400";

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

/** Lo inferido o estimado: bien visible. Sin `texto`, «Estimación» en el idioma de la pantalla. El mismo rótulo que el
 *  de la etapa 6 (Etapa6Piezas, ROTULO_ESTIMACION): antes eran dos, la pastilla en mayúsculas espaciadas y el de borde. */
export function Estimacion({ texto }: { texto?: string }) {
  const { t } = useTranslation();
  return <span className={ROTULO_ESTIMACION}>{texto ?? t("clientesVip.estimacion")}</span>;
}

/** Para registrar una acción a un grupo (etapa 4): la clave y el nombre del grupo, cuántos son y el filtro con que se
 *  arma (el mismo que «Bajar lista»). */
export type GrupoAAccionar = { clave: string; nombre: string; clientes: number | null }
export type AlRegistrar = (grupo: GrupoAAccionar, filtro: Filtro | null) => void
/** Etapa 6: abrir «Cómo se compone» de un grupo (los mismos parámetros que «Bajar lista»). */
export type AlComponer = (grupo: GrupoAAccionar, filtro: Filtro | null) => void

/** El escenario «con acción» de la predicción (etapa 4): lo que sumaría mandarle a cada grupo una acción como las que
 *  ya se midieron y rindieron (al grupo entero, sin control), como techo. Si todavía no hay ninguna medida, si las
 *  medidas no mostraron efecto o si eran muy chicas, lo dice. Un segmento del filtro (`filtro`) usa solo lo de ese
 *  mismo segmento. */
export function EscenarioConAccion({ grupos, acciones }: {
  grupos: { clave: string; clientes: number | null; filtro?: string }[]; acciones: AccionesVip | null | undefined
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  if (!acciones || acciones.preparando) return null;
  const e = escenarioConAccion(grupos, acciones.rendimiento);
  return (
    <div className="mt-3 rounded-xl border border-slate-100 p-3 dark:border-slate-800">
      <div className="flex items-start justify-between gap-3">
        <p className={`text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.titulo")}</p>
        {e.estado === "listo" && <Estimacion />}
      </div>
      {e.estado === "listo" && (
        <p className="mt-0.5 text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{pesos(e.total)}</p>
      )}
      <p className={`mt-0.5 text-xs leading-relaxed ${NOTA}`}>{escenarioEn(t, e)}</p>
      {e.estado === "listo" && (
        <>
          <ul className={`mt-1 space-y-0.5 text-xs ${NOTA}`}>
            {e.porTipo.map((x) => (
              <li key={x.tipo}>{t("clientesVip.acciones.escenario.porTipo", {
                tipo: t(`clientesVip.acciones.tipo.${x.tipo}`), efecto: pesosConSigno(x.efecto), clientes: numero(x.clientes) })}</li>
            ))}
          </ul>
          {e.fuera.length > 0 && (
            <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.fuera", {
              tipos: e.fuera.map((x) => t(`clientesVip.acciones.tipo.${x}`)).join(", ") })}</p>
          )}
          <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.techo")}</p>
        </>
      )}
      {e.estado !== "listo" && acciones.acciones.length > 0 && (
        <EnlaceVip a="acciones" className="mt-1 inline-block text-xs font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">
          {t("clientesVip.acciones.verAcciones")}
        </EnlaceVip>
      )}
    </div>
  );
}

/** El botón «Registrar acción» de un grupo. */
function BotonRegistrar({ onClick, nombre }: { onClick: () => void; nombre: string }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <button type="button" onClick={onClick} title={t("clientesVip.acciones.registrar.botonTitulo")}
            aria-label={`${t("clientesVip.acciones.registrar.boton")}: ${nombre}`}
            className={BOTON_CHICO}>
      <ClipboardPlus size={14} aria-hidden />
      {t("clientesVip.acciones.registrar.boton")}
    </button>
  );
}

/** «Cómo se compone» de un grupo (etapa 6): abre la ventana con su sexo, edad, quintil, canal y tipo. */
function BotonComponer({ onClick, nombre }: { onClick: () => void; nombre: string }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <button type="button" onClick={onClick} aria-label={`${t("clientesVip.etapa6.composicion.boton")}: ${nombre}`}
            className={BOTON_CHICO}>
      <PieChart size={14} aria-hidden />
      {t("clientesVip.etapa6.composicion.boton")}
    </button>
  );
}

/** El lugar de un bloque que todavía no tiene datos: qué falta, quién lo pasa y qué llega con eso. */
export function AcaVa({ titulo, falta, quien, cuando, children, compacto = false, marca = "Acá va", pie, despues }: {
  titulo: string; falta?: string; quien?: string; cuando?: string; children?: ReactNode; compacto?: boolean
  /** La marca, traducida (la etapa 5 pasa la de su idioma). */
  marca?: string
  /** En lugar de «Falta… Lo tiene que pasar…» (la etapa 5: falta, quién y cómo, traducidos). */
  pie?: ReactNode
  /** Lo que va al final (el botón de carga). */
  despues?: ReactNode
}) {
  return (
    <div className={`rounded-2xl border-[1.5px] border-dashed border-slate-300 dark:border-slate-700 ${compacto ? "p-4" : "p-5"} min-w-0`}>
      <span className="inline-block rounded-full border border-slate-300 px-2 py-0.5 text-xs font-semibold text-slate-500 dark:border-slate-600 dark:text-slate-400">
        {marca}
      </span>
      <h3 className={`${compacto ? "text-sm font-medium text-slate-700 dark:text-slate-200" : TITULO} mt-2`}>{titulo}</h3>
      {children && <div className="mt-1 text-sm text-slate-600 dark:text-slate-300">{children}</div>}
      <p className={`mt-2 text-xs leading-relaxed ${NOTA}`}>
        {pie ?? <>Falta {falta}.{quien ? ` Lo tiene que pasar ${quien}.` : ""}{cuando ? ` ${cuando}` : ""}</>}
      </p>
      {despues}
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
          {sub && <p className={`mt-0.5 text-xs leading-relaxed ${NOTA}`}>{sub}</p>}
        </div>
        {estimacion && <Estimacion />}
      </div>
      <div className="mt-4 flex-1">{children}</div>
      {pie && <div className={`mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>{pie}</div>}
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
      {nota && <p className={`mt-1 text-[11px] leading-snug ${NOTA}`}>{nota}</p>}
    </div>
  );
}

/** La marca «Acá va» adentro de una línea (para lo que falta en una tarjeta que sí tiene datos). */
export function AcaVaEnLinea() {
  return (
    <span className="mr-1.5 inline-block rounded-full border border-dashed border-slate-300 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-600 dark:text-slate-400">
      Acá va
    </span>
  );
}

/** Un bloque que no se puede filtrar (etapa 3): en su lugar, el aviso con el motivo que manda el servidor. No se
 *  muestra lo de todos los VIP como si fuera del grupo. `enLinea`: una línea adentro de una tarjeta. */
export function NoSeFiltra({ titulo, motivo, className = "", enLinea = false }: {
  titulo?: string; motivo: string; className?: string; enLinea?: boolean
}) {
  if (enLinea) {
    return (
      <p className={`flex items-start gap-1.5 text-xs leading-relaxed ${NOTA} ${className}`}>
        <FilterX size={13} className="mt-0.5 shrink-0" aria-hidden /> <span>{motivo}</span>
      </p>
    );
  }
  return (
    <section className={`${CAJA} flex min-w-0 flex-col p-5 ${className}`}>
      {titulo && <h3 className={TITULO}>{titulo}</h3>}
      <p className={`flex items-start gap-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300 ${titulo ? "mt-2" : ""}`}>
        <FilterX size={15} className="mt-0.5 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden />
        <span>{motivo} Sacá el filtro para verlo.</span>
      </p>
    </section>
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
              // En el celular el nombre va en dos líneas (no se corta) y la ayuda se abre al tocar la fila.
              <div key={f.clave} role="listitem" tabIndex={0} aria-label={f.ayuda.join(". ")}
                   className="group relative grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_auto] items-center gap-3 rounded-md text-sm outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto]">
                <span className="line-clamp-2 break-words leading-snug text-slate-700 dark:text-slate-200 sm:line-clamp-1">{f.nombre}</span>
                <span className="relative block h-3">
                  {cero > 0 && cero < 100 && (
                    <span aria-hidden className="absolute -inset-y-1 w-px bg-slate-300 dark:bg-slate-600" style={{ left: `${cero}%` }} />
                  )}
                  <span aria-hidden className={`absolute inset-y-0 ${b.negativa ? `rounded-l ${RESTA}` : `rounded-r ${SUMA}`} transition-opacity group-hover:opacity-75`}
                        style={{ left: `${b.inicio}%`, width: `${Math.max(b.ancho, b.ancho > 0 ? 0.8 : 0)}%` }} />
                </span>
                <span className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-200">
                  {f.texto}
                  {f.detalle && <span className={`block text-[11px] ${NOTA}`}>{f.detalle}</span>}
                </span>
                <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden w-max max-w-[16rem] -translate-x-1/2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600 shadow-pop group-hover:block group-focus:block dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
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

function filaDeAporte(a: Aporte, g: Gestion): FilaDeBarra {
  // Las dos medidas: puntos de la variación (lo que se suma) y parte de la variación total (la de la especificación).
  const parte = parteDeLaVariacion(a.diferencia, g.resumen.venta.diferencia, g.resumen.venta.antes);
  return {
    clave: a.valor, nombre: a.valor, valor: a.diferencia ?? 0, texto: plataConSigno(a.diferencia),
    detalle: a.puntos === null ? undefined : puntos(a.puntos),
    ayuda: [a.valor, `${mesCorto(g.mes)}: ${plata(a.venta)} · ${mesCorto(g.anterior)}: ${plata(a.venta_antes)}`,
            `Diferencia ${plataConSigno(a.diferencia)} (${porcentaje(a.variacion)})`,
            `Aporte a la variación total: ${puntos(a.puntos, 2)}`, ...(parte ? [`${parte}.`] : [])],
  };
}

// ---------------------------------------------------------------------------
// Este año contra el anterior, mes a mes
// ---------------------------------------------------------------------------

function Leyenda({ items }: { items: { nombre: string; color: string; punteada?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
      {items.map((x) => (
        <span key={x.nombre} className="inline-flex items-center gap-1.5">
          <span aria-hidden className="inline-block h-0.5 w-4 rounded-full"
                style={x.punteada ? { backgroundImage: `linear-gradient(90deg, ${x.color} 60%, transparent 60%)`, backgroundSize: "6px 2px" } : { background: x.color }} />
          {x.nombre}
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
  const esperada = p.este === null && p.esperada !== null && p.esperada !== undefined ? p.esperada : null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-pop dark:border-slate-700 dark:bg-slate-900">
      <p className="mb-1 text-slate-500 dark:text-slate-400">{p.nombre}</p>
      {filas.filter(([n, v]) => !(esperada !== null && n === String(anio) && v === null)).map(([n, v, c]) => (
        <p key={n} className="flex items-center gap-2 tabular-nums">
          <span aria-hidden className="inline-block h-0.5 w-3 rounded-full" style={{ background: c }} />
          <strong className="font-semibold text-slate-900 dark:text-slate-100">{v === null ? "—" : formato(v)}</strong>
          <span className="text-slate-500 dark:text-slate-400">{n}</span>
        </p>
      ))}
      {esperada !== null && (
        <p className="tabular-nums text-slate-600 dark:text-slate-300">
          <strong className="font-semibold text-slate-900 dark:text-slate-100">{formato(esperada)}</strong> esperada (estimación)
          {p.rango ? <span className="block text-slate-500 dark:text-slate-400">entre {formato(esperada - p.rango[0])} y {formato(esperada + p.rango[1])}</span> : null}
        </p>
      )}
    </div>
  );
}

export function GraficoAnual({ puntos: datosReales, mes, formato, eje, desdeCero, etiqueta, columna, esperada, ultimoMes }: {
  puntos: PuntoAnual[]; mes: string; formato: (v: number) => string; eje: (v: number) => string
  desdeCero: boolean; etiqueta: string; columna: string
  /** La venta esperada del mes que viene (la predicción): va como un tramo punteado, con su rango. */
  esperada?: Prediccion | null; ultimoMes?: string
}) {
  const oscuro = useOscuro();
  const anio = Number(mes.slice(0, 4));
  const colores = { este: oscuro ? COLOR.este.oscuro : COLOR.este.claro, anterior: oscuro ? COLOR.anterior.oscuro : COLOR.anterior.claro };
  const superficie = oscuro ? "#0f172a" : "#ffffff";
  const datos = esperada && ultimoMes ? conEsperada(datosReales, esperada, ultimoMes) : datosReales;
  const hayEsperada = datos.some((p) => p.esperada !== undefined && p.esperada !== null);
  // El mes elegido lleva su punto y su valor escrito (la etiqueta directa de la serie que importa).
  const elegido = datos.findIndex((p) => p.mes === mes);
  const [verTabla, setVerTabla] = useState(false);
  // Sin el cero (el margen): rayas en números redondos (cada 0,5 o 1 punto), con el dominio justo en ellas.
  const valores = datos.flatMap((p) => [p.este, p.anterior]).filter((v): v is number => v !== null);
  const redondo = desdeCero ? null : ejeRedondo(valores);
  const dominio: [number | "auto", number | "auto"] = desdeCero ? [0, "auto"] : redondo ? redondo.dominio : ["auto", "auto"];
  const porDia = new Set<string>();
  return (
    <div>
      <Leyenda items={[{ nombre: String(anio), color: colores.este }, { nombre: String(anio - 1), color: colores.anterior },
                       ...(hayEsperada ? [{ nombre: "Esperada (estimación)", color: colores.este, punteada: true }] : [])]} />
      <div className="mt-2 h-56" role="img" aria-label={etiqueta}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={datos} margin={{ top: 22, right: 14, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={oscuro ? "#1e293b" : "#e2e8f0"} />
            <XAxis dataKey="nombre" tickLine={false} axisLine={{ stroke: oscuro ? "#334155" : "#cbd5e1" }} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={2} />
            <YAxis tickFormatter={eje} tickLine={false} axisLine={false} width={56} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" domain={dominio} ticks={redondo?.rayas} interval={redondo ? 0 : "preserveEnd"} />
            <Tooltip content={<GloboAnual formato={formato} anio={anio} colores={colores} />}
                     cursor={{ stroke: oscuro ? "#475569" : "#94a3b8", strokeWidth: 1 }} />
            <Line dataKey="anterior" stroke={colores.anterior} strokeWidth={2} dot={false} isAnimationActive={false}
                  activeDot={{ r: 4, stroke: superficie, strokeWidth: 2 }} strokeLinecap="round" strokeLinejoin="round" />
            {hayEsperada && (
              <Line dataKey="esperada" stroke={colores.este} strokeWidth={2} strokeDasharray="5 4" isAnimationActive={false}
                    connectNulls={false} activeDot={false}
                    dot={(p: { cx?: number; cy?: number; index?: number; payload?: PuntoAnual }) => (
                      <circle key={`x${p.index}`} cx={p.cx} cy={p.cy} r={p.payload?.este === null ? 3.5 : 0}
                              fill={superficie} stroke={colores.este} strokeWidth={2} />
                    )}>
                <ErrorBar dataKey="rango" width={6} strokeWidth={1.5} stroke={colores.este} direction="y" />
              </Line>
            )}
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
      <button type="button" onClick={() => setVerTabla(!verTabla)} className={`mt-2 text-xs underline-offset-2 hover:underline ${NOTA}`}>
        {verTabla ? "Ocultar los números" : "Ver los números"}
      </button>
      {verTabla && (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className={NOTA}><th className="py-1 text-left font-normal">Mes</th><th className="py-1 text-right font-normal">{anio}</th>
                <th className="py-1 text-right font-normal">{anio - 1}</th><th className="py-1 text-right font-normal">{columna}</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {datosReales.filter((p) => p.este !== null || p.anterior !== null).map((p) => {
                // La venta, como la tarjeta: por día si los meses tienen distinta cantidad de días (un febrero bisiesto).
                const v = desdeCero && p.este !== null && p.anterior !== null ? variacionDelMes(p.mes, p.este, p.anterior) : null;
                if (v?.porDia) porDia.add(p.nombre);
                return (
                  <tr key={p.mes} className="text-slate-600 dark:text-slate-300">
                    <td className="py-1">{p.nombre}</td>
                    <td className="py-1 text-right">{p.este === null ? "—" : formato(p.este)}</td>
                    <td className="py-1 text-right">{p.anterior === null ? "—" : formato(p.anterior)}</td>
                    <td className="py-1 text-right">{p.este === null || p.anterior === null ? "—"
                      : desdeCero ? `${porcentaje(v?.variacion)}${v?.porDia ? "*" : ""}` : puntos(p.este - p.anterior)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {porDia.size > 0 && (
            <p className={`mt-1 text-[11px] ${NOTA}`}>* {[...porDia].join(", ")}: por día (los dos años tienen distinta cantidad de días).</p>
          )}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Resumen
// ---------------------------------------------------------------------------

function Respuesta({ n, pregunta, a, ancla, children, estimacion = false }: {
  n: number; pregunta: string; children: ReactNode; estimacion?: boolean
  /** La herramienta (y la parte de adentro) donde está el detalle. */
  a: Herramienta; ancla?: string
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  // «Ver el detalle en [ícono] Análisis»: el ícono va pegado al nombre de la herramienta, donde sea que lo ponga cada
  // idioma (22/12/2026: une el Resumen con su herramienta, en el color de su familia).
  const MARCA = "@@herramienta@@";
  const [antes, despues = ""] = t("clientesVip.herramientas.verDetalleEn", { herramienta: MARCA }).split(MARCA);
  const Icono = ICONO[a];
  return (
    <div className={`${CAJA} p-4 min-w-0 flex flex-col`}>
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{n}. {pregunta}</h3>
        {estimacion && <Estimacion />}
      </div>
      <p className="mt-1.5 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{children}</p>
      <EnlaceVip a={a} ancla={ancla} tono
                 className="group mt-auto inline-flex flex-wrap items-center gap-x-1 self-start pt-2 text-xs text-slate-600 underline-offset-2 dark:text-slate-300">
        {antes.trim() && <span className="group-hover:underline">{antes.trim()}</span>}
        <Icono size={14} aria-hidden className="shrink-0 text-[color:var(--vip-acento)]" />
        <span className="group-hover:underline">{t(`clientesVip.herramientas.nombre.${a}`)}{despues.trimEnd()}</span>
      </EnlaceVip>
    </div>
  );
}

export function Resumen({ g, peso }: { g: Gestion
  /** Etapa 6: el cuarto indicador, el peso de los VIP en la tienda (sin él, el «Acá va» de antes). */
  peso?: ReactNode }) {
  const r = g.resumen;
  const a = r.acumulado;
  const anio = Number(g.mes.slice(0, 4));
  const periodo = a.desde && a.desde !== a.hasta ? `${mesCorto(a.desde)} a ${mesCorto(a.hasta)}` : mesCorto(a.hasta);
  const notaAcum = a.variacion === null ? `${periodo}. Sin ${anio - 1} para comparar.`
    : a.meses_comparados < a.meses ? `${periodo}. La variación compara los ${a.meses_comparados} meses que hay de ${anio - 1}.`
    : `${periodo}, contra los mismos meses de ${anio - 1}${a.por_dia ? ", por día" : ""}.`;
  const pctMargen = a.venta > 0 ? (100 * a.margen) / a.venta : null;
  // Etapa 5: si el margen del mes sale del costo por artículo cargado (el archivo no lo traía), se dice al lado.
  const deLosCostos = fuenteDelMargen(r.margen, g.mes, g.anterior);
  return (
    <Seccion id="resumen" titulo="Resumen">
      <p className="max-w-4xl text-lg leading-snug text-slate-900 dark:text-slate-100 sm:text-xl">{titular(g)}</p>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Indicador titulo={`Venta acumulada ${anio}`} valor={plata(a.venta)} cambio={a.variacion} contra={`vs ${anio - 1}`} nota={notaAcum} />
        <Indicador titulo={`Margen ${anio}, en pesos`} valor={plata(a.margen)} cambio={a.variacion_margen} contra={`vs ${anio - 1}`}
                   nota={pctMargen === null ? deLosCostos ?? undefined : `${numero(pctMargen, 1)}% de la venta, sin IVA.${deLosCostos ? ` ${deLosCostos}` : ""}`} />
        {/* Etapa 6: el peso de los VIP en la venta de la tienda (o el «Acá va» del servidor), con el link a Análisis. */}
        {peso ?? (
          <AcaVa compacto titulo="Peso de los VIP en la venta de la tienda" falta="la venta total de la tienda, por mes y por categoría"
                 quien="inteligencia comercial (Power BI)" />
        )}
        <Indicador titulo={`Clientes activos · ${mesCorto(g.mes)}`} valor={numero(r.clientes.ahora)} cambio={r.clientes.variacion}
                   contra={`vs ${mesCorto(g.anterior)}`} nota="Los VIP que compraron al menos una vez en el mes." />
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <Respuesta n={1} pregunta="¿Cómo nos fue?" a="analisis" ancla="como-nos-fue">{comoNosFue(g)}</Respuesta>
        <Respuesta n={2} pregunta="¿Qué lo explica?" a="analisis" ancla="que-lo-explica">{queLoExplica(g)}</Respuesta>
        {/* Sale del modelo de Valentina y de cuentas de la plataforma: es una estimación, y lo dice. */}
        <Respuesta n={3} pregunta="¿Qué podemos hacer?" a="que-hacer" estimacion>{queHacemos(g)}</Respuesta>
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Cómo nos fue?
// ---------------------------------------------------------------------------

function CanalYMarcaPropia({ g }: { g: Gestion }) {
  const bloques: [string, Reparto[]][] = [["Canal", g.canales ?? []], ["Marca", g.marca_propia ?? []]];
  const hay = bloques.some(([, filas]) => filas.length);
  return (
    <Tarjeta titulo="Canal y marca propia" sub={`${mesLargo(g.mes)} contra ${mesLargo(g.anterior)}${g.por_dia ? ", por día" : ""}: cuánto vendió cada uno, qué parte de la venta es y su margen.`}>
      {hay ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className={`text-xs ${NOTA}`}>
                <th className="py-1.5 text-left font-normal" />
                <th className="py-1.5 pl-2 text-right font-normal">{mesCorto(g.mes)}</th>
                <th className="py-1.5 pl-2 text-right font-normal">Variación</th>
                <th className="py-1.5 pl-2 text-right font-normal">Parte</th>
                <th className="hidden py-1.5 pl-2 text-right font-normal sm:table-cell">Margen</th>
              </tr>
            </thead>
            {bloques.filter(([, filas]) => filas.length).map(([titulo, filas]) => (
              <tbody key={titulo} className="divide-y divide-slate-100 dark:divide-slate-800">
                <tr><td colSpan={5} className="pt-3 pb-1 text-xs font-medium text-slate-500 dark:text-slate-400">{titulo}</td></tr>
                {filas.map((f) => (
                  <tr key={f.valor}>
                    <td className="py-2 pr-2 text-slate-700 dark:text-slate-200">{f.valor}</td>
                    <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(f.venta)}</td>
                    <td className="whitespace-nowrap py-2 pl-2 text-right"><Cambio v={f.variacion} /></td>
                    <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                      {f.peso === null ? "—" : `${numero(f.peso, 1)}%`}
                      {f.peso !== null && f.peso_antes !== null && <span className={`block text-[11px] ${NOTA}`}>{puntos(f.peso - f.peso_antes)}</span>}
                    </td>
                    <td className="hidden whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300 sm:table-cell">
                      {f.margen_pct === null ? "—" : `${numero(f.margen_pct, 1)}%`}
                      {f.margen_pct !== null && f.margen_pct_antes !== null && <span className={`block text-[11px] ${NOTA}`}>{puntos(f.margen_pct - f.margen_pct_antes)}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      ) : (
        <p className="text-sm text-slate-500">Los archivos de estos meses no traen el canal ni la marca propia de cada compra.</p>
      )}
      {/* Con el filtro (etapa 3): de dónde sale el canal y la marca propia del grupo, y por qué el margen va «—». */}
      {hay && g.notas && (
        <div className={`mt-3 space-y-1 text-xs leading-relaxed ${NOTA}`}>
          {g.notas.canales && <p>{g.notas.canales}</p>}
          {g.notas.marca_propia && <p>{g.notas.marca_propia}</p>}
        </div>
      )}
    </Tarjeta>
  );
}

export function ComoNosFue({ g, onVerSucursales, esperada, peso, tienda }: {
  g: Gestion; onVerSucursales?: () => void
  /** La venta esperada del mes que viene (la predicción), para el tramo punteado del gráfico. */
  esperada?: Prediccion | null
  /** Etapa 6: la tarjeta «Peso en la tienda» (va al lado de la venta contra el año anterior). */
  peso?: ReactNode
  /** Etapa 6: la venta de la tienda del mes y del mismo mes del año anterior, si está (la fila «Total de la tienda»).
   *  `sinComparar`: un año vino con IVA y el otro no (en lugar del año anterior y la variación, lo dice). */
  tienda?: { nombre: string; ahora: number; antes: number | null; variacion: number | null; sinComparar?: string | null } | null
}) {
  const v = g.resumen.venta;
  const anio = Number(g.mes.slice(0, 4));
  const venta = serieAnual(g.serie, g.mes, (m) => m.venta);
  const margen = serieAnual(g.serie, g.mes, margenPct);
  const m = g.resumen.margen;
  const cambioDelMargen = puntosDelMargen(m);
  const deLosCostos = fuenteDelMargen(m, g.mes, g.anterior);
  const total = v.diferencia ?? 0;
  const movieron = lasQueMasMovieron(g.sucursales, 5);
  const sucursales = total >= 0 && movieron.sumaron.length ? movieron.sumaron : movieron.restaron;
  const categorias = lasQueMasMovieron(g.categorias, 5);
  const ejeVenta = ejeDePlata(Math.max(0, ...g.serie.map((s) => s.venta), esperada?.hasta ?? 0));
  const perdieron = g.sucursales.filter((s) => (s.diferencia ?? 0) < 0).length;
  const ganaron = g.sucursales.filter((s) => (s.diferencia ?? 0) > 0).length;
  const acum = g.resumen.acumulado;
  const anteriorDeLaTabla = `${mesCorto(g.anterior)}${g.por_dia ? `, a ${g.dias.mes} días` : ""}`;
  const noVinoCategoria = ausentesEnPalabras(g, "categoria");
  const noVinoSucursal = ausentesEnPalabras(g, "sucursal");
  const fila = (nombre: string, ahora: number | null, antes: number | null, cambioV: number | null, formato: (x: number | null) => string) => (
    <tr key={nombre}>
      <td className="py-2 pr-2 font-medium text-slate-800 dark:text-slate-200">{nombre}</td>
      <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{formato(ahora)}</td>
      <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-500">{formato(antes)}</td>
      <td className="whitespace-nowrap py-2 pl-2 text-right"><Cambio v={cambioV} /></td>
    </tr>
  );
  return (
    <Seccion id="como-nos-fue" titulo="¿Cómo nos fue?" frase={fraseComoNosFue(g)}>
      <div className="grid gap-4 lg:grid-cols-2">
        <Tarjeta titulo="La venta contra el año anterior"
                 sub={`${mesLargo(g.mes)} contra ${mesLargo(g.anterior)}, mismos clientes, sin IVA${g.por_dia ? `; lo de ${mesLargo(g.anterior)}, llevado a los ${g.dias.mes} días de ahora` : ""}.`}
                 pie={acum.variacion === null ? undefined
                   : `En el año (${acum.meses_comparados} ${acum.meses_comparados === 1 ? "mes comparable" : "meses comparables"}): ${plata(acum.venta_comparable)} contra ${plata(acum.venta_antes)} (${porcentaje(acum.variacion)}).`}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className={`text-xs ${NOTA}`}>
                  <th className="py-1.5 text-left font-normal">Clientes VIP</th>
                  <th className="py-1.5 pl-2 text-right font-normal">{mesCorto(g.mes)}</th>
                  <th className="py-1.5 pl-2 text-right font-normal">{anteriorDeLaTabla}</th>
                  <th className="py-1.5 pl-2 text-right font-normal">Variación</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {fila("Venta", v.ahora, v.antes, v.variacion, plata)}
                {fila("Margen", m.ahora, m.antes, m.variacion, plata)}
                {fila("Clientes activos", g.resumen.clientes.ahora, g.resumen.clientes.antes, g.resumen.clientes.variacion, (x) => numero(x))}
                {tienda?.sinComparar ? (
                  <tr>
                    <td className="py-2 pr-2 font-medium text-slate-800 dark:text-slate-200">{tienda.nombre}</td>
                    <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(tienda.ahora)}</td>
                    <td colSpan={2} className={`py-2 pl-2 text-right text-xs ${NOTA}`}>{tienda.sinComparar}</td>
                  </tr>
                ) : tienda ? fila(tienda.nombre, tienda.ahora, tienda.antes, tienda.variacion, plata) : (
                  <tr>
                    <td className="py-2 pr-2 text-slate-500 dark:text-slate-400">Total de la tienda</td>
                    <td colSpan={3} className={`py-2 pl-2 text-right text-xs ${NOTA}`}>— (falta la venta de la tienda: ver el Resumen)</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Tarjeta>

        {peso}

        <Tarjeta titulo={`Venta VIP por mes, ${anio - 1} y ${anio}`} sub="Sin IVA. Pasá o tocá un mes para ver los dos años.">
          <GraficoAnual puntos={venta} mes={g.mes} formato={plata} eje={ejeVenta} desdeCero columna="Variación"
                        esperada={esperada} ultimoMes={g.ultimo_mes}
                        etiqueta={`Venta de los clientes VIP por mes, ${anio} contra ${anio - 1}`} />
        </Tarjeta>

        <Tarjeta titulo="Margen porcentual: cambio contra el año anterior"
                 sub={`${m.pct === null ? "Margen sobre la venta, sin IVA." : `En ${mesLargo(g.mes)} fue ${numero(m.pct, 1)}% de la venta${cambioDelMargen === null ? "" : ` (${puntos(cambioDelMargen)} contra ${mesCorto(g.anterior)})`}.`}${deLosCostos ? ` ${deLosCostos}` : ""}`}>
          <GraficoAnual puntos={margen} mes={g.mes} formato={(x) => `${numero(x, 1)}%`} eje={(x) => `${numero(x, 1)}%`} desdeCero={false}
                        columna="Cambio" etiqueta={`Margen sobre la venta por mes, ${anio} contra ${anio - 1}`} />
        </Tarjeta>

        {noSeFiltra(g, "sucursales") ? <NoSeFiltra titulo={`${dondeCambio(total)} Por sucursal`} motivo={noSeFiltra(g, "sucursales")!} /> : (
        <Tarjeta titulo={`${dondeCambio(total)} Por sucursal`}
                 sub={total >= 0 && movieron.sumaron.length
                   ? `Las ${sucursales.length} sucursales que más sumaron contra ${mesLargo(g.anterior)}, en pesos y en puntos de la variación total.`
                   : `Las ${sucursales.length || 5} sucursales con más venta perdida contra ${mesLargo(g.anterior)}, en pesos y en puntos de la variación total.`}
                 pie={g.hay_anterior && g.sucursales.length ? (
                   <>
                     <span className="block">
                       De {g.sucursales.length} sucursales, {perdieron} vendieron menos y {ganaron} más.{" "}
                       {onVerSucursales && <button type="button" onClick={onVerSucursales} className="underline underline-offset-2">Ver todas</button>}
                     </span>
                     {noVinoSucursal && <span className="block">{noVinoSucursal}</span>}
                     {g.cuadra && !g.cuadra.sucursal && <span className="block">Las sucursales no suman la venta del mes: los puntos de cada una no suman la variación total.</span>}
                   </>
                 ) : undefined}>
          {sucursales.length ? (
            <BarrasDeVariacion etiqueta={total >= 0 ? "Las sucursales que más venta sumaron" : "Las sucursales que más venta perdieron"}
                               grupos={[{ filas: sucursales.map((s) => filaDeAporte(s, g)) }]} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "Ninguna sucursal cambió su venta." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </Tarjeta>
        )}

        {noSeFiltra(g, "categorias") ? <NoSeFiltra titulo={`${dondeCambio(total)} Por categoría`} motivo={noSeFiltra(g, "categorias")!} /> : (
        <Tarjeta titulo={`${dondeCambio(total)} Por categoría`}
                 sub="Las 5 que más restaron y las 5 que más sumaron, en pesos y en puntos de la variación total."
                 pie={noVinoCategoria || (g.cuadra && !g.cuadra.categoria) || g.filtro ? (
                   <>
                     {g.filtro && g.definiciones.filtro?.categorias && <span className="block">{g.definiciones.filtro.categorias}</span>}
                     {noVinoCategoria && <span className="block">{noVinoCategoria}</span>}
                     {g.cuadra && !g.cuadra.categoria && <span className="block">Las categorías no suman la venta del mes: los puntos de cada una no suman la variación total.</span>}
                   </>
                 ) : undefined}>
          {categorias.restaron.length || categorias.sumaron.length ? (
            <BarrasDeVariacion etiqueta="Las categorías que más restaron y más sumaron" grupos={[
              { titulo: "Restaron", filas: categorias.restaron.map((c) => filaDeAporte(c, g)) },
              { titulo: "Sumaron", filas: categorias.sumaron.map((c) => filaDeAporte(c, g)) },
            ].filter((x) => x.filas.length)} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "No hay categorías cargadas para este mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </Tarjeta>
        )}

        {(g.canales || g.marca_propia) && <CanalYMarcaPropia g={g} />}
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

const NOMBRE_CORTO: Record<keyof Efectos, string> = { clientes: "Clientes", compras_por_cliente: "Compras", gasto_por_compra: "Gasto" };

/** La misma descomposición para las categorías que más se movieron: ¿la compran menos clientes, menos veces o gastan menos? */
function PorCategoria({ g }: { g: Gestion }) {
  const total = g.resumen.venta.diferencia ?? 0;
  const { restaron, sumaron } = lasQueMasMovieron(g.categorias.filter((c) => c.factores), 5);
  const filas = total >= 0 ? [...sumaron, ...restaron].slice(0, 6) : [...restaron, ...sumaron].slice(0, 6);
  const claves: (keyof Efectos)[] = ["clientes", "compras_por_cliente", "gasto_por_compra"];
  const columnas = "md:grid-cols-[minmax(0,1.4fr)_6rem_6rem_6rem_6rem]";
  return (
    <Tarjeta titulo="Por categoría: ¿menos clientes, menos compras o menos gasto?"
             sub="Las que más se movieron, con la misma descomposición: clientes que la compraron, cuántas veces la compró cada uno y cuánto gastó en ella cada vez. En negrita, lo que más pesó.">
      {filas.length ? (
        <div role="table" aria-label="La variación de cada categoría, repartida en clientes, compras y gasto" className="text-sm">
          <div role="row" className={`hidden gap-3 pb-1.5 text-xs md:grid ${columnas} ${NOTA}`}>
            <span role="columnheader">Categoría</span>
            <span role="columnheader" className="text-right">Diferencia</span>
            {claves.map((k) => <span key={k} role="columnheader" className="text-right">{NOMBRE_CORTO[k]}</span>)}
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {filas.map((c) => {
              const f = c.factores as Efectos;
              const mayor = claves.reduce((a, b) => (Math.abs(f[b]) > Math.abs(f[a]) ? b : a));
              return (
                <div key={c.valor} role="row" className={`grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-2 md:items-center ${columnas}`}>
                  <span role="cell" className="min-w-0 break-words text-slate-700 dark:text-slate-200">{c.valor}</span>
                  <span role="cell" className="whitespace-nowrap text-right tabular-nums font-medium text-slate-800 dark:text-slate-100">{plataConSigno(c.diferencia)}</span>
                  {/* En el celular, los tres efectos van en una línea abajo del nombre. */}
                  <span className={`col-span-2 flex flex-wrap gap-x-3 text-xs md:contents md:text-sm ${NOTA}`}>
                    {claves.map((k) => (
                      <span key={k} role="cell" className={`whitespace-nowrap tabular-nums md:text-right ${k === mayor ? "font-semibold text-slate-800 dark:text-slate-100" : ""}`}>
                        <span className="md:hidden">{NOMBRE_CORTO[k]} </span>{plataConSigno(f[k])}
                      </span>
                    ))}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <p className="text-sm text-slate-500">{g.hay_anterior ? "Faltan los clientes y las compras de cada categoría en los totales del mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
      )}
    </Tarjeta>
  );
}

const NOMBRE_DEL_EFECTO = { volumen: "Volumen de venta", mezcla: "Mezcla de categorías", tasa: "Margen de cada categoría" } as const;
const QUE_ES_EL_EFECTO = {
  volumen: "Se vendió más o menos, con el margen y la mezcla de antes.",
  mezcla: "Se vendió más de las categorías que dejan más margen, o de las que dejan menos.",
  tasa: "Cada categoría dejó más o menos margen por peso vendido.",
} as const;

/** Por qué cambió el margen en pesos, con lo que hay por categoría (precio y costo por separado necesitan el margen de
 *  cada artículo: eso es MargenPorArticulo, de la etapa 5). */
export function MargenPorCategoria({ g }: { g: Gestion }) {
  const mc = g.margen_por_categoria;
  const tasa = mc ? [...mc.categorias].filter((c) => c.margen_pct !== null && c.margen_pct_antes !== null && c.tasa)
    .sort((a, b) => Math.abs(b.tasa) - Math.abs(a.tasa)).slice(0, 3) : [];
  const parcial = mc && Math.abs(mc.venta - g.resumen.venta.ahora) > 0.01 * g.resumen.venta.ahora;
  return (
    <Tarjeta titulo="Margen: ¿por qué cambió?"
             sub={mc ? `El margen de las categorías pasó de ${numero(mc.pct_antes, 1)}% a ${numero(mc.pct, 1)}% de la venta (${plataConSigno(mc.total)}). Volumen, mezcla y el margen de cada categoría suman esa diferencia.`
               : "El margen en pesos, repartido en volumen, mezcla de categorías y el margen de cada una."}>
      {mc ? (
        <>
          <BarrasDeVariacion etiqueta="Lo que explica la diferencia del margen" grupos={[{
            filas: mc.efectos.map((e) => ({
              clave: e.efecto, nombre: NOMBRE_DEL_EFECTO[e.efecto], valor: e.pesos, texto: plataConSigno(e.pesos),
              ayuda: [NOMBRE_DEL_EFECTO[e.efecto], QUE_ES_EL_EFECTO[e.efecto], `Efecto en el margen: ${plataConSigno(e.pesos)}`],
            })),
          }]} />
          {tasa.length > 0 && (
            <div className="mt-4">
              <p className={`text-xs ${NOTA}`}>Donde más cambió el margen de la categoría</p>
              <ul className="mt-1.5 divide-y divide-slate-100 text-sm dark:divide-slate-800">
                {tasa.map((c) => (
                  <li key={c.valor} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                    <span className="text-slate-700 dark:text-slate-300">{c.valor}</span>
                    <span className="whitespace-nowrap tabular-nums text-slate-600 dark:text-slate-300">
                      de {numero(c.margen_pct_antes, 1)}% a {numero(c.margen_pct, 1)}% · {plataConSigno(c.tasa)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {parcial && (
            <p className={`mt-3 text-xs ${NOTA}`}>La cuenta es con lo que suman las categorías del archivo ({plata(mc.venta)} de {plata(g.resumen.venta.ahora)}; sin las que no vinieron).</p>
          )}
        </>
      ) : (
        <p className="text-sm text-slate-500">{g.hay_anterior ? "Faltan las categorías en los totales del mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
      )}
    </Tarjeta>
  );
}

/** Las acciones comerciales de Tienda Inglesa que el Calendario tiene en el mes (Ivan, 21/12/2026: «se supone que la
 *  aplicación debe conectarse con todo»), por tipo, con el descuento que dice cada nombre y, si se cargó la venta por
 *  día, lo que vendieron los VIP esos días contra lo esperado (una estimación, con la regla al pie). */
export function EventosComerciales({ e }: { e: Eventos }) {
  const { t } = useTranslation();
  const medidas = e.grupos.some((gr) => gr.eventos.some((ev) => ev.medicion));
  const cubre = e.venta_por_dia?.cubre;
  // Abiertos, los dos primeros tipos con acciones (los más grandes); los demás, a un clic.
  const abiertos = new Set(e.grupos.filter((gr) => gr.eventos.length > 0).slice(0, 2).map((gr) => gr.clave));
  return (
    <Tarjeta id="eventos-comerciales" titulo="Eventos comerciales: ¿valieron la pena?" className="lg:col-span-2" estimacion={medidas}
             sub={fraseDeEventos(e)}
             pie={e.falta ? <p><AcaVaEnLinea />{e.falta}</p> : (
               <>
                 <p><span className="font-medium text-slate-600 dark:text-slate-300">Cómo se estima.</span> {e.regla}</p>
                 <p>{e.regla_categoria}</p>
                 {cubre !== null && cubre !== undefined && cubre < 99 && (
                   <p>La venta por día suma el {numero(cubre, 1)}% de la venta VIP del mes: el resto son compras sin el día en la fecha.</p>
                 )}
                 {/* Etapa 5: cada día, con su base y sus eventos, está en Días y canal (el mismo cálculo). */}
                 <p><EnlaceVip a="dias" ancla="cada-dia" className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.dias.irADias")}</EnlaceVip></p>
               </>
             )}>
      {e.grupos.length ? (
        <div className="space-y-2">
          {e.grupos.map((gr) => {
            return (
              <details key={gr.clave} open={abiertos.has(gr.clave)} className="group rounded-xl border border-slate-200 dark:border-slate-800">
                <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm [&::-webkit-details-marker]:hidden">
                  <ChevronDown size={14} className="shrink-0 text-slate-500 transition group-open:rotate-180" aria-hidden />
                  <span className="min-w-0 flex-1 font-medium text-slate-800 dark:text-slate-100">{gr.banda}</span>
                  <span className={`shrink-0 text-right text-xs ${NOTA}`}>{resumenDelGrupo(gr, e.anterior.mes)}</span>
                </summary>
                {gr.eventos.length > 0 && (
                  <ul className="divide-y divide-slate-100 border-t border-slate-100 px-3 text-sm dark:divide-slate-800 dark:border-slate-800">
                    {gr.eventos.map((ev) => (
                      <li key={ev.nombre} className="py-2">
                        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                          <span className="min-w-0 break-words text-slate-800 dark:text-slate-100">
                            {ev.nombre}
                            {ev.categoria && <span className={`ml-2 text-xs ${NOTA}`}>→ {ev.categoria}</span>}
                          </span>
                          {ev.descuento && (
                            <span className="whitespace-nowrap rounded-md bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                              {ev.descuento}
                            </span>
                          )}
                        </div>
                        <p className={`mt-0.5 text-xs ${NOTA}`}>{fechasDelEvento(ev.tramos)}</p>
                        {ev.medicion && <p className="mt-1 text-xs text-slate-700 dark:text-slate-200">{medicionEnPalabras(ev.medicion, ev.categoria)}</p>}
                        {!ev.medicion && ev.sin_medir && <p className={`mt-1 text-xs ${NOTA}`}>{ev.sin_medir}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </details>
            );
          })}
        </div>
      ) : (
        <p className="text-sm text-slate-500">Cuando el Calendario tenga acciones comerciales en este mes, van acá.</p>
      )}
    </Tarjeta>
  );
}

export function QueLoExplica({ g, etapa2, porTipo, margen }: {
  g: Gestion
  /** La tarjeta del margen por artículo (etapa 5, MargenPorArticulo): en lugar de la de la etapa 1. */
  margen?: ReactNode
  /** La etapa 2 (productos y subcategorías, components/clientes-vip/Explicacion.tsx): la cascada, los artículos, el
   *  LMDI por categoría y los nuevos y dejados. */
  etapa2?: ReactNode
  /** La pestaña «Por lo que compran» de la venta por tipo de cliente (también de la etapa 2). */
  porTipo?: ReactNode
}) {
  const d = g.descomposicion;
  const conVariacion = g.segmentos.filter((s) => s.diferencia !== null);
  const [pestanaTipo, setPestanaTipo] = useState<"estado" | "compran">("estado");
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
                    <tr className={NOTA}>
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

        {/* Con un servidor de antes (durante un despliegue) estas dos no tienen datos: no se muestran. */}
        {noSeFiltra(g, "categorias")
          ? <NoSeFiltra titulo="Por categoría: ¿menos clientes, menos compras o menos gasto?" motivo={noSeFiltra(g, "categorias")!} />
          : g.categorias.some((c) => c.factores !== undefined) && <PorCategoria g={g} />}

        {margen ?? (noSeFiltra(g, "margen_por_categoria")
          ? <NoSeFiltra titulo="Margen: ¿por qué cambió?" motivo={noSeFiltra(g, "margen_por_categoria")!} />
          : g.margen_por_categoria !== undefined && <MargenPorCategoria g={g} />)}

        <Tarjeta titulo="Venta por tipo de cliente"
                 sub={pestanaTipo === "estado"
                   ? "Cada cliente con su estado de hoy (las reglas, en Definiciones). El estado sale de cómo viene comprando cada uno: muestra quién bajó, no por qué. Diferencia contra el mismo mes del año anterior, en pesos y en puntos."
                   : "Cada cliente según en qué gasta: frescos, rotisería, almacén y limpieza, electro y no alimentos, o mixto. Los mismos clientes, agrupados por su tipo de este mes."}>
          {porTipo && (
            <div className="mb-3 inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="tablist" aria-label="Venta por tipo de cliente">
              {([["estado", "Por estado"], ["compran", "Por lo que compran"]] as const).map(([k, n]) => (
                <button key={k} type="button" role="tab" aria-selected={pestanaTipo === k} onClick={() => setPestanaTipo(k)}
                        className={`rounded-md px-2.5 py-1 text-xs ${pestanaTipo === k ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>{n}</button>
              ))}
            </div>
          )}
          {porTipo && pestanaTipo === "compran" ? porTipo : conVariacion.length ? (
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
        </Tarjeta>

        {/* Con un servidor de antes (durante un despliegue), lo que faltaba. */}
        {noSeFiltra(g, "eventos") ? (
          <NoSeFiltra className="lg:col-span-2" titulo="Eventos comerciales: ¿valieron la pena?" motivo={noSeFiltra(g, "eventos")!} />
        ) : g.eventos ? <EventosComerciales e={g.eventos} /> : (
          <AcaVa titulo="Eventos comerciales: ¿valieron la pena?"
                 falta="la venta por día para medir cada acción del Calendario"
                 quien="la carga del archivo del mes" />
        )}

        {etapa2}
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
          <tr className={`text-left text-xs ${NOTA}`}>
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
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(e.venta_expuesta)}</td>
              {!compacta && <td className="hidden whitespace-nowrap py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(e.venta_trimestral)}</td>}
              {!compacta && <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{Math.round(e.riesgo_abandono * 100)}%</td>}
              <td className="py-2 pl-4 text-slate-600 dark:text-slate-300">{e.accion || accionPorEstado(e.segmento)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {primeros && todas.length > primeros && (
        <button type="button" onClick={() => setTodos(!todos)} className={`mt-2 text-xs hover:text-slate-800 dark:hover:text-slate-200 ${NOTA}`}>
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

export function QueHacemos({ g, informe, prediccion, onAbrirCliente, etapa2, filtro = null, acciones = null, onRegistrar,
                             onComponer, sucursales = [], cierreDelServidor }: {
  g: Gestion
  /** El cierre del año de /escenarios (etapa 5, CierreDelAnio): en lugar del que calculaba el navegador. Con filtro,
   *  el link a la ventana con el de todos los VIP. */
  cierreDelServidor?: ReactNode
  /** La etapa 2: lo que casi todos los VIP compran todos los meses y las categorías dejadas y descubiertas. */
  etapa2?: ReactNode
  informe: { mes: string; analisis: string } | null
  prediccion: { suya: Prediccion | null; rapida: Prediccion | null }
  onAbrirCliente: (id: number) => void
  /** El filtro general (etapa 3): las listas se bajan con él y la predicción es la del grupo. */
  filtro?: Filtro | null
  /** Las acciones (etapa 4): lo que rindieron las medidas arma el escenario «con acción» de la predicción. */
  acciones?: AccionesVip | null
  /** Registrar una acción a un grupo (etapa 4): abre el diálogo. */
  onRegistrar?: AlRegistrar
  /** Cómo se compone un grupo (etapa 6): abre su ventana. */
  onComponer?: AlComponer
  /** Las sucursales del mes (del perfil): el nombre de un segmento con una sucursal se escribe como el que guarda el
   *  servidor («Ciudad de la Costa», no la clave «ciudad de la costa»). */
  sucursales?: string[]
}) {
  const { t } = useTranslation();
  // Lo que escribió Valentina es de todos los VIP: con el filtro no va (no es del grupo).
  const queHaria = informe && !g.filtro ? seccionDelInforme(informe.analisis, "Qué haría") : null;
  const p = prediccion.suya?.venta ? prediccion.suya : prediccion.rapida;
  const errorMedio = errorPromedio(g.aciertos);
  const periodo = periodoDePrueba(g.aciertos);
  // La proyección es del mes que sigue al último cargado: se compara con ese.
  const ultimo = g.serie.find((s) => s.mes === g.ultimo_mes);
  const cierre = cierreDelAnio(g.serie, p, g.ultimo_mes);
  return (
    <Seccion id="que-hacemos" titulo="¿Qué podemos hacer?" frase={fraseQueHacemos(g)}>
      <div className="grid gap-4 lg:grid-cols-2">
        <Tarjeta titulo="Qué haría" estimacion
                 sub="Los clientes con más venta expuesta: lo que compran por trimestre × su probabilidad de abandono (de Valentina).">
          {g.filtro && informe && (
            <NoSeFiltra enLinea className="mb-3" motivo="Lo que Valentina escribió en su informe es de todos los VIP: no se filtra." />
          )}
          {queHaria && (
            <div className="mb-4 rounded-xl bg-slate-50 p-3 text-sm leading-relaxed text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1 [&_strong]:text-slate-900 dark:[&_strong]:text-slate-100 [&_ul]:list-disc [&_ul]:pl-5">
              <p className={`mb-1 text-xs ${NOTA}`}>Valentina, en su informe de {mesLargo(informe!.mes)}:</p>
              <ReactMarkdown>{queHaria}</ReactMarkdown>
            </div>
          )}
          {g.expuestos.length ? (
            <>
              <TablaDeExpuestos filas={g.expuestos.slice(0, 5)} onAbrir={onAbrirCliente} compacta />
              <p className={`mt-2 text-xs ${NOTA}`}>
                Entre los {g.expuestos.length}: {plata(g.expuestos.reduce((s, e) => s + e.venta_expuesta, 0))} por trimestre expuestos. La lista entera, en{" "}
                <EnlaceVip a="clientes" className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.herramientas.nombre.clientes")}</EnlaceVip>.
              </p>
            </>
          ) : (
            <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente (lo hace con su análisis del mes).</p>
          )}
        </Tarjeta>

        {g.predicciones ? <PrediccionesDelGrupoTarjeta g={g} p={g.predicciones} filtro={filtro} acciones={acciones} onRegistrar={onRegistrar} onComponer={onComponer}
                                                       sucursales={sucursales} extra={cierreDelServidor} /> : (
        <Tarjeta titulo="Predicción" estimacion
                 sub={prediccion.suya?.venta ? "De Valentina, con su margen de error. Sin acciones: la tendencia de hoy." : "Cálculo rápido de la plataforma: Valentina todavía no analizó este mes."}>
          {p?.venta ? (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className={`text-xs ${NOTA}`}>Venta esperada de {mesLargo(p.mes)}</p>
                  <p className="text-2xl font-semibold text-slate-900 dark:text-slate-100">{plata(p.venta)}</p>
                  {p.desde && p.hasta ? <p className={`text-xs tabular-nums ${NOTA}`}>entre {plata(p.desde)} y {plata(p.hasta)}</p> : null}
                </div>
                <div className="flex flex-col items-end gap-0.5">
                  {ultimo && <Cambio v={variacion(p.venta, ultimo.venta)} contra={`vs ${mesCorto(ultimo.mes)}`} />}
                  {p.contra_anio_anterior !== undefined && <Cambio v={p.contra_anio_anterior ?? null} contra="vs el mismo mes del año pasado" />}
                </div>
              </div>
              {(p.como || p.margen_error) && (
                <p className={`mt-2 text-xs ${NOTA}`}>
                  {p.como ? `Cómo: ${p.como}.` : ""}{p.margen_error ? ` Valentina estima que su método erra un ${numero(p.margen_error, 1)}% en promedio.` : ""}
                </p>
              )}
              {cierreDelServidor ?? (cierre && (
                <div className="mt-4 rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                  <p className={`text-xs ${NOTA}`}>Cierre de {cierre.anio}</p>
                  <p className="mt-0.5 flex flex-wrap items-baseline gap-x-2">
                    <span className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(cierre.total)}</span>
                    {cierre.variacion !== null && <Cambio v={Math.round(cierre.variacion * 10) / 10} contra={`vs ${cierre.anio - 1}`} />}
                  </p>
                  <p className={`text-xs leading-relaxed ${NOTA}`}>
                    {cierre.total_desde !== null && cierre.total_hasta !== null ? `Entre ${plata(cierre.total_desde)} y ${plata(cierre.total_hasta)}. ` : ""}
                    Lo vendido hasta {mesLargo(g.ultimo_mes)} ({plata(cierre.vendido)}) más {mesLargo(p.mes)} esperado
                    {cierre.con_tendencia.length ? ` y ${cierre.con_tendencia.length === 1 ? "el mes que falta" : `los ${cierre.con_tendencia.length} meses que faltan`}, con la tendencia del año` : ""}.
                    {cierre.anterior !== null ? ` ${cierre.anio - 1} cerró en ${plata(cierre.anterior)}.` : ""}
                  </p>
                </div>
              ))}
              {/* Etapa 4: el escenario con acción, con lo que rindieron las acciones medidas (antes, «Acá va»). */}
              <EscenarioConAccion grupos={g.grupos} acciones={acciones} />
            </>
          ) : (
            <p className="text-sm text-slate-500">Hace falta al menos un mes cargado.</p>
          )}
          <dl className="mt-4 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className={`text-xs ${NOTA}`}>Clientes en riesgo de abandono</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {g.valentina.con_probabilidad ? numero(g.valentina.riesgo_alto.clientes) : "—"}
              </dd>
              <dd className={`text-xs ${NOTA}`}>
                {g.valentina.con_probabilidad
                  ? `${Math.round(100 * g.definiciones.riesgo_alto)}% o más de probabilidad · ${plata(g.valentina.riesgo_alto.venta_3m)} en los últimos 3 meses`
                  : "Valentina todavía no la publicó"}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className={`text-xs ${NOTA}`}>Cuánto acertó (predicciones ya cumplidas)</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {errorMedio === null ? "—" : `erró ${numero(errorMedio, 1)}% en promedio`}
              </dd>
              <dd className={`text-xs ${NOTA}`}>
                {periodo ? `De ${periodo}. ${g.aciertos.slice(-3).map((a) => `${mesCorto(a.mes)}: ${porcentaje(a.error)}`).join(" · ")}`
                  : "Todavía no hay predicciones cumplidas para comparar"}
              </dd>
            </div>
          </dl>
          {g.valentina.proxima.length > 0 && (
            <div className="mt-4">
              <p className={`text-xs ${NOTA}`}>Próxima categoría que van a comprar (según Valentina)</p>
              <ul className="mt-1.5 divide-y divide-slate-100 text-sm dark:divide-slate-800">
                {g.valentina.proxima.slice(0, 4).map((x) => (
                  <li key={x.categoria} className="flex justify-between gap-3 py-1.5">
                    <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">{x.categoria}</span>
                    <span className="whitespace-nowrap tabular-nums text-slate-500">{numero(x.clientes)} clientes · {plata(x.potencial_mensual)}/mes</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Tarjeta>
        )}

        <GruposParaAccionar g={g} filtro={filtro} onRegistrar={onRegistrar} onComponer={onComponer} />

        {etapa2}

        <Tarjeta className="lg:col-span-2" titulo="Oportunidades de crecimiento y recuperación" estimacion
                 sub="Con lo que hay hoy: lo que Valentina ve que cada cliente podría sumar y lo que bajaron los que compran menos.">
          <dl className="grid grid-cols-1 gap-3 text-sm md:grid-cols-3">
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className={`text-xs ${NOTA}`}>Para crecer, por mes</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{g.valentina.potencial.clientes ? plata(g.valentina.potencial.mensual) : "—"}</dd>
              <dd className={`text-xs ${NOTA}`}>
                {g.valentina.potencial.clientes ? `${numero(g.valentina.potencial.clientes)} clientes que podrían comprar más (la brecha contra clientes parecidos)` : "Valentina todavía no publicó el potencial de cada cliente"}
              </dd>
            </div>
            <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
              <dt className={`text-xs ${NOTA}`}>Para recuperar, por trimestre</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{plata(g.recuperar.venta)}</dd>
              <dd className={`text-xs ${NOTA}`}>{numero(g.recuperar.clientes)} clientes «Bajando» o «En riesgo»: lo que compraban de más en los 3 meses anteriores</dd>
            </div>
            {/* Etapa 5: lo que compran de menos, el techo, la billetera, la primera compra y los puentes están en
                Oportunidades (sin números acá: no se pide /oportunidades). */}
            <div className="rounded-xl border border-slate-100 p-3 text-xs leading-relaxed dark:border-slate-800">
              <p className={NOTA}>{t("clientesVip.oportunidades.desdeQueHacer")}</p>
              <EnlaceVip a="oportunidades" className="mt-1 inline-flex min-h-[44px] items-center text-sm font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee] md:min-h-0">
                {t("clientesVip.oportunidades.verOportunidades")}
              </EnlaceVip>
            </div>
          </dl>
        </Tarjeta>
      </div>
    </Seccion>
  );
}

/** Las predicciones de un grupo del filtro general (etapa 3, Emilia): la probabilidad de abandono, la venta esperada
 *  y la próxima categoría, y la lista para Salesforce (con la columna del grupo de control). Todo es estimación. */
function PrediccionesDelGrupoTarjeta({ g, p, filtro, acciones, onRegistrar, onComponer, sucursales = [], extra }: {
  g: Gestion; p: PrediccionesDelGrupo; filtro: Filtro | null; acciones?: AccionesVip | null; onRegistrar?: AlRegistrar
  onComponer?: AlComponer; sucursales?: string[]
  /** Etapa 5: el link al cierre del año de todos los VIP (se pide recién al abrir su ventana). */
  extra?: ReactNode
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const [bajando, setBajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pct = (x: number | null) => (x === null ? "—" : `${numero(100 * x, 1)}%`);
  const conAnalisis = p.con_analisis > 0;
  async function bajar() {
    setBajando(true);
    setError(null);
    try {
      await bajarLista("segmento", g.mes, filtro);
    } catch {
      setError(t("clientesVip.filtro.predicciones.noSeBajo"));
    } finally {
      setBajando(false);
    }
  }
  return (
    <Tarjeta titulo={t("clientesVip.filtro.predicciones.titulo")} estimacion
             sub={t("clientesVip.filtro.predicciones.sub", { texto: textoDelGrupo(t, g.filtro, sucursales), n: numero(p.de) })}
             pie={<>
               {noSeFiltra(g, "aciertos") && <span className="block">{noSeFiltra(g, "aciertos")} {t("clientesVip.filtro.predicciones.totalAparte")}</span>}
               <span className="block">{t("clientesVip.filtro.predicciones.control")}</span>
             </>}>
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.probabilidad")}</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{conAnalisis ? pct(p.probabilidad_promedio) : "—"}</dd>
          <dd className={`text-xs ${NOTA}`}>
            {conAnalisis
              ? t("clientesVip.filtro.predicciones.conAnalisis", { n: numero(p.con_analisis), de: numero(p.de), mes: p.analisis ? mesLargo(p.analisis) : "—" })
              : t("clientesVip.filtro.predicciones.sinAnalisis")}
          </dd>
        </div>
        <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800">
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.alto", { umbral: numero(100 * p.umbral_alto) })}</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{conAnalisis ? numero(p.alto_riesgo) : "—"}</dd>
          {conAnalisis && (
            <dd className={`text-xs ${NOTA}`}>
              {t("clientesVip.filtro.predicciones.altoDe", { pct: numero((100 * p.alto_riesgo) / p.con_analisis, 1), n: numero(p.con_analisis) })}
            </dd>
          )}
        </div>
        <div className="rounded-xl border border-slate-100 p-3 dark:border-slate-800 sm:col-span-2">
          <dt className={`text-xs ${NOTA}`}>
            {p.venta_esperada ? t("clientesVip.filtro.predicciones.esperada", { mes: mesLargo(p.venta_esperada.mes) }) : t("clientesVip.filtro.predicciones.esperadaSinMes")}
          </dt>
          {p.venta_esperada ? (
            <>
              <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(p.venta_esperada.total)}</dd>
              <dd className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.esperadaDe", { n: numero(p.venta_esperada.clientes) })}</dd>
              {/* Los grupos no suman la «Predicción» de todos (se arma de otra forma): se dice acá. */}
              <dd className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.esperadaNoSuma")}</dd>
            </>
          ) : (
            <dd className={`mt-0.5 text-xs ${NOTA}`}>{p.venta_esperada_motivo ?? "—"}</dd>
          )}
        </div>
      </dl>
      {p.proximas.length > 0 && (
        <div className="mt-4">
          <p className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.proximas")}</p>
          <ul className="mt-1.5 divide-y divide-slate-100 text-sm dark:divide-slate-800">
            {p.proximas.slice(0, 4).map((x) => (
              <li key={x.categoria} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">{x.categoria}</span>
                <span className="whitespace-nowrap tabular-nums text-slate-500">
                  {t("clientesVip.filtro.predicciones.proxima", { n: numero(x.clientes), plata: plata(x.potencial_mensual) })}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2">
        <button type="button" onClick={bajar} disabled={bajando || !p.de}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
          {bajando ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Download size={14} aria-hidden />}
          {t("clientesVip.filtro.predicciones.bajar")}
        </button>
        {/* Sin el filtro (un servidor de antes no lo manda), el segmento no se puede armar: no va. */}
        {onRegistrar && p.de > 0 && filtro && (
          <BotonRegistrar nombre={textoDelGrupo(t, g.filtro, sucursales)}
                          onClick={() => onRegistrar({ clave: "segmento", nombre: nombreDelSegmento(t, g.filtro, sucursales), clientes: p.de }, filtro)} />
        )}
        {onComponer && p.de > 0 && filtro && (
          <BotonComponer nombre={textoDelGrupo(t, g.filtro, sucursales)}
                         onClick={() => onComponer({ clave: "segmento", nombre: nombreDelSegmento(t, g.filtro, sucursales), clientes: p.de }, filtro)} />
        )}
        <span className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.queTrae", { n: numero(p.de) })}</span>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-400">{error}</p>}
      {/* Etapa 4: si se le manda una acción al segmento entero, con lo que rindieron las acciones a ese mismo segmento
          (lo de otro segmento no dice nada de este). */}
      <EscenarioConAccion grupos={[{ clave: "segmento", clientes: p.de, filtro: filtro ? claveDelFiltro(filtro) : "" }]}
                          acciones={acciones} />
      {extra}
    </Tarjeta>
  );
}

const DE_CATEGORIA = (clave: string) => clave.startsWith("dejaron:") || clave.startsWith("descubrieron:");

function FilasDeGrupos({ grupos, bajando, onBajar, onRegistrar, onComponer }: {
  grupos: Grupo[]; bajando: string | null; onBajar: (gr: Grupo) => void; onRegistrar?: (gr: Grupo) => void
  onComponer?: (gr: Grupo) => void
}) {
  return (
    <>
      {grupos.map((gr) => (
        <div key={gr.clave} role="row"
             className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-2 py-3 md:grid-cols-[minmax(0,1.3fr)_5.5rem_7.5rem_minmax(0,1fr)_9rem] md:items-start">
          <div role="cell" className="min-w-0">
            <p className="font-medium text-slate-800 dark:text-slate-200">{gr.nombre}</p>
            {/* La regla, debajo de los grupos fijos; la de las categorías va una sola vez, al pie. */}
            {(gr.falta || !DE_CATEGORIA(gr.clave)) && (
              <p className={`mt-0.5 text-xs leading-snug ${NOTA}`}>{gr.falta ?? gr.regla}</p>
            )}
          </div>
          <div className="flex flex-col items-end gap-0.5 md:contents">
            <div role="cell" className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-300">
              <span className={`text-xs md:hidden ${NOTA}`}>Clientes </span>{gr.clientes === null ? "—" : numero(gr.clientes)}
            </div>
            <div role="cell" className="whitespace-nowrap text-right tabular-nums text-slate-700 dark:text-slate-300">
              <span className={`text-xs md:hidden ${NOTA}`}>{gr.clave.startsWith("descubrieron:") ? "Ganado " : "En juego "}</span>
              {gr.venta_en_juego === null ? (gr.clientes ? <span className={`text-xs ${NOTA}`}>sin dato</span> : "—") : plata(gr.venta_en_juego)}
            </div>
          </div>
          <p role="cell" className="col-span-2 text-xs leading-snug text-slate-600 dark:text-slate-300 md:col-span-1 md:text-sm">
            {gr.accion}
          </p>
          <div role="cell" className="col-span-2 flex flex-wrap gap-1.5 md:col-span-1 md:flex-col md:items-end">
            {gr.clientes ? (
              <button type="button" onClick={() => onBajar(gr)} disabled={bajando !== null} title="Bajar la lista para Salesforce"
                      aria-label={`Bajar lista: ${gr.nombre}`}
                      className={BOTON_CHICO}>
                {bajando === gr.clave ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
                Bajar lista
              </button>
            ) : null}
            {/* Etapa 4: registrar la acción que se le hace a este grupo, con su grupo de control. */}
            {gr.clientes && onRegistrar ? <BotonRegistrar nombre={gr.nombre} onClick={() => onRegistrar(gr)} /> : null}
            {/* Etapa 6: cómo se compone el grupo (sexo, edad, quintil, canal y tipo), en su ventana. */}
            {gr.clientes && onComponer ? <BotonComponer nombre={gr.nombre} onClick={() => onComponer(gr)} /> : null}
          </div>
        </div>
      ))}
    </>
  );
}

/** Baja la lista de un grupo (CSV para Salesforce) y la guarda con el nombre que manda el servidor (lo expone con
 *  Access-Control-Expose-Headers); si el navegador no lo deja leer, con uno que dice el grupo, el filtro y el mes
 *  (antes todas bajaban como «vip_grupo.csv»). */
async function bajarLista(clave: string, mes: string, filtro: Filtro | null): Promise<void> {
  const r = await clientesVipApi.grupo(clave, mes, filtro);
  if (!r.ok) throw new Error(String(r.status));
  const blob = await r.blob();
  const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? nombreDeLaLista(clave, mes, filtro);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function GruposParaAccionar({ g, filtro = null, onRegistrar, onComponer }: {
  g: Gestion; filtro?: Filtro | null; onRegistrar?: AlRegistrar; onComponer?: AlComponer
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const [todos, setTodos] = useState<{ dejaron: boolean; descubrieron: boolean }>({ dejaron: false, descubrieron: false });
  const [bajando, setBajando] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fijos = g.grupos.filter((x) => !DE_CATEGORIA(x.clave));
  const dejaron = g.grupos.filter((x) => x.clave.startsWith("dejaron:"));
  const descubrieron = g.grupos.filter((x) => x.clave.startsWith("descubrieron:"));
  const sinClasificar = g.valentina.dejaron?.sin_clasificar ?? 0;
  const sinClasificarDescubrieron = g.valentina.descubrieron?.sin_clasificar ?? 0;
  const deHoy = g.mes !== g.ultimo_mes;

  async function bajar(gr: Grupo) {
    setBajando(gr.clave);
    setError(null);
    try {
      // Con el filtro, la lista es solo de los del grupo (como estaban en el mes del informe).
      await bajarLista(gr.clave, g.mes, g.filtro ? filtro : null);
    } catch {
      setError(`No se pudo bajar la lista de «${gr.nombre}». Probá de nuevo.`);
    } finally {
      setBajando(null);
    }
  }

  // Registrar una acción a un grupo: con el filtro, la lista es la del grupo con el filtro (como «Bajar lista»).
  const registrar = onRegistrar
    ? (gr: Grupo) => onRegistrar({ clave: gr.clave, nombre: g.filtro ? `${gr.nombre} (${g.filtro.texto})` : gr.nombre, clientes: gr.clientes },
                                 g.filtro ? filtro : null)
    : undefined;
  // Cómo se compone: los mismos parámetros que «Bajar lista» (con el filtro, el grupo con el filtro).
  const componer = onComponer
    ? (gr: Grupo) => onComponer({ clave: gr.clave, nombre: g.filtro ? `${gr.nombre} (${g.filtro.texto})` : gr.nombre, clientes: gr.clientes },
                                g.filtro ? filtro : null)
    : undefined;

  // `relative`: el «Lista» solo para lectores de pantalla (sr-only) es absoluto; sin un padre posicionado se escapaba
  // del <main> que corre y estiraba la página entera (revisión final del 21/12/2026: la notebook se corría y quedaba
  // en blanco al bajar hasta el final).
  const encabezado = (titulo: string, juego: string) => (
    <div role="row" className={`relative hidden grid-cols-[minmax(0,1.3fr)_5.5rem_7.5rem_minmax(0,1fr)_9rem] gap-4 pb-2 pt-1 text-xs md:grid ${NOTA}`}>
      <span role="columnheader">{titulo}</span>
      <span role="columnheader" className="text-right">Clientes</span>
      <span role="columnheader" className="text-right">{juego}</span>
      <span role="columnheader">Acción posible</span>
      <span role="columnheader" className="sr-only">Lista</span>
    </div>
  );
  const verMas = (lista: Grupo[], clave: "dejaron" | "descubrieron", texto: string) => lista.length > 4 && (
    <button type="button" onClick={() => setTodos({ ...todos, [clave]: !todos[clave] })}
            className={`mt-1 text-xs hover:text-slate-800 dark:hover:text-slate-200 ${NOTA}`}>
      {todos[clave] ? "Ver menos" : `Ver los ${lista.length} grupos de ${texto}`}
    </button>
  );

  return (
    <Tarjeta className="lg:col-span-2" titulo="Grupos para accionar" estimacion
             sub={`Con reglas simples. La venta en juego es una estimación. Un cliente puede estar en más de un grupo.${g.filtro ? ` Solo los del grupo (${g.filtro.texto}): las listas se bajan con el filtro.` : ""}${deHoy ? ` Los grupos de Valentina son los de hoy (su análisis de ${g.valentina.mes ? mesLargo(g.valentina.mes) : "este mes"}); «Bajaron la frecuencia», de ${mesLargo(g.mes)}.` : ""}`}>
      {/* En la notebook, una tabla; en el celular, cada grupo en su bloque (los montos no se parten). */}
      <div role="table" aria-label="Grupos para accionar" className="text-sm">
        {encabezado("Grupo", "Venta en juego")}
        <div className="divide-y divide-slate-100 border-t border-slate-100 dark:divide-slate-800 dark:border-slate-800 md:border-t-0">
          <FilasDeGrupos grupos={[...fijos, ...(todos.dejaron ? dejaron : dejaron.slice(0, 4))]} bajando={bajando} onBajar={bajar}
                         onRegistrar={registrar} onComponer={componer} />
        </div>
      </div>
      {verMas(dejaron, "dejaron", "categorías dejadas")}
      {sinClasificar > 0 && (
        <p className={`mt-2 text-xs leading-relaxed ${NOTA}`}>
          Otros {numero(sinClasificar)} {sinClasificar === 1 ? "cliente tiene" : "clientes tienen"} en «dejó» algo que no es una categoría del archivo (una subcategoría, un producto): no arman grupo y se ven en la ficha de cada uno.
        </p>
      )}

      {descubrieron.length > 0 && (
        <div role="table" aria-label="Categorías que descubrieron" className="mt-5 text-sm">
          {encabezado("Categorías que descubrieron", "Venta ganada")}
          <div className="divide-y divide-slate-100 border-t border-slate-100 dark:divide-slate-800 dark:border-slate-800 md:border-t-0">
            <FilasDeGrupos grupos={todos.descubrieron ? descubrieron : descubrieron.slice(0, 4)} bajando={bajando} onBajar={bajar}
                           onRegistrar={registrar} onComponer={componer} />
          </div>
        </div>
      )}
      {verMas(descubrieron, "descubrieron", "categorías descubiertas")}
      {sinClasificarDescubrieron > 0 && (
        <p className={`mt-2 text-xs leading-relaxed ${NOTA}`}>
          Otros {numero(sinClasificarDescubrieron)} {sinClasificarDescubrieron === 1 ? "cliente tiene" : "clientes tienen"} en «descubrió» algo que no es una categoría del archivo: no arman grupo.
        </p>
      )}

      {error && <p className="mt-2 text-sm text-red-700 dark:text-red-400">{error}</p>}
      <div className={`mt-4 space-y-2 border-t border-slate-100 pt-3 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>
        {dejaron.some((x) => !x.falta) && (
          <p><strong className="font-semibold text-slate-700 dark:text-slate-200">Dejaron una categoría (según Valentina):</strong> {dejaron.find((x) => !x.falta)?.regla}</p>
        )}
        {descubrieron.some((x) => !x.falta) && (
          <p><strong className="font-semibold text-slate-700 dark:text-slate-200">Descubrieron una categoría (según Valentina):</strong> {descubrieron.find((x) => !x.falta)?.regla}</p>
        )}
        <p>
          Cada lista trae el id de cliente, el grupo y la columna «control»: 1 para los que no reciben la acción (más o menos la mitad, por un sorteo fijo con su número), 0 para el resto.
          Cada acción nueva a un grupo lleva su propio sorteo, así los dos lados arrancan parejos y no arrastra el efecto de la anterior: después de registrar una, «Bajar lista» trae el sorteo de la próxima, y la lista de una acción ya registrada se baja desde «Acciones».
          Al mes siguiente se compara cuánto compraron unos y otros: así se sabe si la acción rindió. Queda anotado quién bajó cada lista.
        </p>
        {/* Etapa 4: el resultado de cada acción ya está (antes, «Acá va»). */}
        <p>
          {t("clientesVip.acciones.enGrupos")}{" "}
          <EnlaceVip a="acciones" className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.acciones.verAcciones")}</EnlaceVip>
        </p>
      </div>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// El Detalle
// ---------------------------------------------------------------------------

/** Un bloque cerrado de entrada («Más del mes», en Análisis); la herramienta puede abrirlo (un link con su ancla). */
export function Desplegable({ id, titulo, resumen, abierto, onCambio, children }: {
  id: string; titulo: string; resumen?: string; abierto: boolean; onCambio: (abierto: boolean) => void; children: ReactNode
}) {
  return (
    <details id={id} open={abierto} onToggle={(e) => { if (e.currentTarget.open !== abierto) onCambio(e.currentTarget.open); }}
             className="scroll-mt-20 overflow-hidden rounded-2xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
      <summary className="cursor-pointer px-5 py-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {titulo}{resumen ? <span className={`font-normal ${NOTA}`}> · {resumen}</span> : null}
      </summary>
      {abierto && (
        <div className="space-y-4 border-t border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/40 sm:p-4">{children}</div>
      )}
    </details>
  );
}

export function TodasLasSucursales({ g }: { g: Gestion }) {
  const motivo = noSeFiltra(g, "sucursales");
  if (motivo) return <NoSeFiltra enLinea motivo={`${motivo} Sacá el filtro para verlas.`} />;
  const filas = [...g.sucursales].sort((a, b) => (a.diferencia ?? 0) - (b.diferencia ?? 0));
  const noVino = ausentesEnPalabras(g, "sucursal");
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className={`text-left text-xs ${NOTA}`}>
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
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta)}</td>
              <td className="hidden whitespace-nowrap py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(s.venta_antes)}</td>
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plataConSigno(s.diferencia)}</td>
              <td className="hidden py-2 text-right md:table-cell"><Cambio v={s.variacion} /></td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{s.puntos === null ? "—" : numero(s.puntos, 2)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 lg:table-cell">{numero(s.clientes)}</td>
            </tr>
          ))}
          {!filas.length && <tr><td colSpan={7} className="py-6 text-center text-slate-500">No hay sucursales cargadas para este mes.</td></tr>}
        </tbody>
      </table>
      {noVino && <p className={`mt-2 text-xs ${NOTA}`}>{noVino}</p>}
    </div>
  );
}

export function SucursalPrincipal({ g }: { g: Gestion }) {
  const total = g.sucursal_principal.reduce((s, x) => s + x.clientes, 0) || 1;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className={`text-left text-xs ${NOTA}`}>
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
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta_12m)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{numero(s.bajando)} ({numero((100 * s.bajando) / (s.clientes || 1), 0)}%)</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const NOMBRES_DEL_FILTRO: Record<string, string> = {
  como_se_lee: "Cómo se lee el filtro", quienes: "Quiénes entran", estado: "Un grupo por estado",
  sucursal: "Sucursal principal", canal: "Canal principal", quintil: "Quintil de gasto", tipo: "Tipo de cliente",
  esperada: "Venta esperada de un grupo", categorias: "Categorías con filtro", sexo_y_edad: "Sexo y edad",
};

export function Glosario({ g }: { g: Gestion }) {
  const d = g.definiciones;
  const pesoMinimo = d.peso_minimo ?? 0.005;
  const terminos: [string, string][] = [
    ["Clientes VIP", "Los 10.000 clientes con más venta del año anterior (sin cuentas atípicas). Se comparan los mismos clientes; si las cargas de cada año traen listas distintas, lo avisa la calidad de los datos."],
    ["Venta y margen", "Sin IVA, como vienen en el archivo. El margen en % es margen sobre venta."],
    ["Contra el año anterior", "El mismo mes del año anterior. Si los meses tienen distinta cantidad de días (un febrero bisiesto), se compara la venta por día."],
    ["Clientes activos", "Los VIP que compraron al menos una vez en el mes."],
    ["Compras por cliente y gasto por compra", "Compras (tickets) del mes sobre clientes activos, y venta sobre compras."],
    ["Descomposición (LMDI)", "Reparte la variación de la venta en clientes activos, compras por cliente y gasto por compra; los tres efectos suman exactamente la variación total. Para cada categoría, lo mismo con los clientes que la compraron, cuántas compras la incluyeron y cuánto se gastó en ella."],
    ["Puntos de la variación", "La diferencia de una sucursal, categoría o factor sobre la venta del año anterior × 100. Si las sucursales o las categorías suman la venta del mes, sus puntos suman la variación total en %; si no la suman (una que no vino en el archivo), la tarjeta lo avisa."],
    ["Parte de la variación", "La diferencia de una sucursal o categoría sobre la variación total (la medida de la especificación: «es el 145% de la caída»). Va en la ayuda de cada barra; no se muestra cuando la variación total es casi cero, porque ahí la cuenta explota."],
    ["No vino en el archivo", `Una categoría o sucursal que pesaba ${numero(100 * pesoMinimo, 1)}% o más de la venta VIP y este mes no tiene venta. No se cuenta como venta perdida: puede faltar en el archivo. Al revés, una categoría que pesa eso este mes y no vino en el archivo del mismo mes del año anterior no se cuenta como venta ganada (una sucursal nueva, sí).`],
    ["Margen: volumen, mezcla y margen de cada categoría", "Volumen: se vendió más o menos. Mezcla: se vendió más de las categorías que dejan más margen o de las que dejan menos. Margen de cada categoría: cada una dejó más o menos por peso vendido. Los tres suman la diferencia del margen."],
    ["Puntaje de riesgo (0 a 100)", d.riesgo],
    ["Probabilidad de abandono", "La estima el modelo de Valentina para cada cliente: qué tan probable es que deje de comprar en los próximos meses. No es lo mismo que el puntaje ni que el estado."],
    ["Venta expuesta", "Lo que el cliente compra por trimestre (el mayor de los últimos 3 meses y los 3 anteriores) × su probabilidad de abandono. Es una estimación."],
    ["Alto riesgo de abandono", `Probabilidad de abandono de ${Math.round(100 * d.riesgo_alto)}% o más.`],
    ["Bajaron la frecuencia", `Vienen ${d.menos_dias_por_mes} días o más por mes menos que hace un año, en promedio de los últimos ${d.meses_frecuencia} meses contra los mismos del año anterior. Necesita los ${2 * d.meses_frecuencia} meses cargados y un mes que ya terminó (el que está en curso trae menos días).`],
    ["Categoría dejada", "Según el último análisis de Valentina: la compraba seguido y hace 3 meses que no la compra. Cuenta solo si nombra una categoría del archivo (lo demás, como una subcategoría, se ve en la ficha). La venta en juego es lo que compraba de ella por trimestre (de sus 3 categorías principales de cada mes: es un piso)."],
    ["Categoría descubierta", "Según el último análisis de Valentina: la compra desde hace poco y antes no la compraba. Cuenta solo si nombra una categoría del archivo. La venta ganada es lo que compra de ella por trimestre (un piso)."],
    ["Grupo de control", "Más o menos la mitad de cada lista, que no recibe la acción: cada cliente cae siempre del mismo lado, por un sorteo fijo con su número (si la lista cambia, nadie cambia de lado). Sirve para medir si la acción rindió."],
    ["Estimación", "Lo que no es un dato del archivo sino un cálculo o un modelo (la proyección y el cierre del año, la venta expuesta, la venta en juego, el potencial)."],
  ];
  const delFiltro = d.filtro ? Object.entries(d.filtro) : [];
  return (
    <div className="space-y-5 text-sm">
      {delFiltro.length > 0 && (
        <div>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">El filtro general (arriba de todo): sucursal principal, canal, estado, quintil de gasto y tipo</p>
          <dl className="mt-2 divide-y divide-slate-100 dark:divide-slate-800">
            {delFiltro.map(([k, x]) => (
              <div key={k} className="grid gap-1 py-2 sm:grid-cols-[13rem_1fr]">
                <dt className="font-medium text-slate-800 dark:text-slate-200">{NOMBRES_DEL_FILTRO[k] ?? k}</dt>
                <dd className="text-slate-600 dark:text-slate-300">{x}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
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

/** Dónde se recuerda, en este navegador, que la banda de calidad quedó minimizada (con la firma de sus avisos). */
const BANDA_PLEGADA = "clientes-vip:banda-de-calidad-plegada";
// Si el navegador no deja guardar (modo privado, almacenamiento bloqueado), se recuerda mientras la página está abierta.
let bandaEnMemoria: string | null = null;
const oyentesDeLaBanda = new Set<() => void>();
function suscribirBanda(avisar: () => void) {
  oyentesDeLaBanda.add(avisar);
  return () => { oyentesDeLaBanda.delete(avisar); };
}
function leerBanda(): string | null {
  try { return localStorage.getItem(BANDA_PLEGADA); } catch { return bandaEnMemoria; }
}
function guardarBanda(firma: string | null) {
  bandaEnMemoria = firma;
  try {
    if (firma) localStorage.setItem(BANDA_PLEGADA, firma);
    else localStorage.removeItem(BANDA_PLEGADA);
  } catch { /* sin almacenamiento: queda en memoria */ }
  oyentesDeLaBanda.forEach((avisar) => avisar());
}

/** La banda de arriba (siempre a la vista): hasta cuándo hay datos y si algo vino mal. */
/** `onVer`: lleva al panel, en Datos; sin él (ya se está en Datos, o no llegó el tablero), no va el botón. */
export function BandaDeCalidad({ g, onVer }: { g: Gestion; onVer?: () => void }) {
  const avisos = g.calidad.avisos;
  const carga = g.calidad.ultima_carga;
  const fecha = carga?.fecha ? new Date(carga.fecha).toLocaleDateString("es-UY", { day: "numeric", month: "numeric", year: "numeric" }) : null;
  const hay = avisos.length > 0;
  // Minimizar la banda (Ivan, 21/12/2026). Se recuerda en este navegador con la firma de los avisos: si cambian, se
  // abre sola. Si el navegador no deja guardar, se pliega igual mientras se mira la página.
  const guardada = useSyncExternalStore(suscribirBanda, leerBanda, () => null);
  const plegada = bandaPlegada(guardada, g.mes, avisos);
  const plegar = (si: boolean) => guardarBanda(si ? firmaDeAvisos(g.mes, avisos) : null);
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
            {noSeFiltra(g, "calidad") ? " · del archivo entero (no cambia con el filtro)" : ""}
          </span>
        </p>
        <span className="flex items-center gap-3">
          {onVer && <button type="button" onClick={onVer} className="text-xs text-slate-600 underline underline-offset-2 dark:text-slate-300">Ver el panel</button>}
          {hay && (
            <button type="button" onClick={() => plegar(!plegada)} aria-expanded={!plegada} aria-controls="vip-avisos-de-calidad"
              className="inline-flex min-h-[28px] items-center gap-1 rounded-md px-1.5 text-xs font-medium text-slate-700 hover:bg-amber-100/70 dark:text-slate-200 dark:hover:bg-amber-900/40">
              {plegada ? <ChevronDown size={14} aria-hidden /> : <ChevronUp size={14} aria-hidden />}
              {plegada ? "Ver avisos" : "Minimizar"}
            </button>
          )}
        </span>
      </div>
      {hay && !plegada && (
        <ul id="vip-avisos-de-calidad" className="mt-2 space-y-1 pl-6 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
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
  const controles = g.calidad.controles ?? [];
  return (
    <div className="space-y-5 text-sm">
      {noSeFiltra(g, "calidad") && <NoSeFiltra enLinea motivo={noSeFiltra(g, "calidad")!} />}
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
          <p className="mt-2 flex items-center gap-2 text-slate-600 dark:text-slate-300"><CheckCircle2 size={14} className="text-emerald-600 dark:text-emerald-400" /> Nada raro: están las categorías y sucursales de siempre, el mes vino entero, ningún campo vino vacío y no hay saltos.</p>
        )}
      </div>
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Cobertura de cada dato en {mesLargo(g.mes)}: cuántos clientes lo traen</p>
        <table className="mt-2 w-full text-sm">
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {g.calidad.cobertura.map((c) => (
              <tr key={c.campo}>
                <td className="py-1.5 pr-3 text-slate-700 dark:text-slate-300">{c.campo}</td>
                <td className="py-1.5 text-right tabular-nums text-slate-500">
                  {c.con_dato === null ? (c.nota ?? "no viene en el archivo") : `${numero(c.con_dato)} de ${numero(c.total)} (${c.total ? numero((100 * c.con_dato) / c.total, 0) : 0}%)`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {controles.length > 0 && (
        <div>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Controles del mes: lo que hicieron los clientes (no es un dato que falte)</p>
          <table className="mt-2 w-full text-sm">
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {controles.map((c) => (
                <tr key={c.control}>
                  <td className="py-1.5 pr-3 text-slate-700 dark:text-slate-300">{c.control}</td>
                  <td className="py-1.5 text-right tabular-nums text-slate-500">{numero(c.clientes)} de {numero(c.de)} ({c.de ? numero((100 * c.clientes) / c.de, 0) : 0}%)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className={`text-xs leading-relaxed ${NOTA}`}>
        <AcaVaEnLinea />las cuentas excluidas (las atípicas) y las diferencias contra Power BI: faltan la lista de cuentas excluidas y el total de Power BI (inteligencia comercial).
        {g.eventos && !g.eventos.venta_por_dia && " Y la venta por día de este mes: la carga la guarda desde el 21/12/2026; hay que volver a cargar el archivo del mes."}
      </p>
      <p className={`text-xs ${NOTA}`}>
        {carga ? `Última carga: ${carga.archivo}${carga.fecha ? `, el ${new Date(carga.fecha).toLocaleDateString("es-UY")}` : ""}. ` : ""}
        Datos de {mesLargo(g.primer_mes)} a {mesLargo(g.ultimo_mes)}. Las cargas, abajo.
      </p>
      {noSe && (
        <div className="rounded-xl bg-slate-50 p-3 text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-0.5 [&_p]:my-1 [&_ul]:list-disc [&_ul]:pl-5">
          <p className={`mb-1 text-xs ${NOTA}`}>Lo que Valentina dice que todavía no sabe ({mesLargo(informe!.mes)}):</p>
          <ReactMarkdown>{noSe}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}
