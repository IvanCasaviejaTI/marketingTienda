"use client";
// Lo de abajo de cada tarjeta de la grilla de herramientas de Clientes VIP (22/12/2026): el número que importa, su
// bajada y un mini gráfico armado con lo que el proveedor ya trajo (lib/clientes-vip/tarjetas.ts). Divs propios, sin
// recharts ni SVG: son marcas finas y no pesan.
//
// Las reglas de dataviz: el color del mini gráfico es el de la familia de la herramienta (var(--vip-acento); lo que no
// es lo elegido, var(--vip-tenue)); el texto nunca va en ese color (los números en tinta, lo demás en texto-2); 2 px de
// separación entre marcas; la punta redondeada de 4 px, apoyada en la base. Las marcas van con aria-hidden: la tarjeta es
// un link y el número con su bajada ya dicen lo importante; el ranking y la leyenda se leen.
import { Fragment } from "react";
import { Ban, CircleCheck, Clock, TriangleAlert, type LucideIcon } from "lucide-react";
import type { DatoDeTarjeta, EstadoDeAccion, Mini } from "@/lib/clientes-vip/tarjetas";

/** El texto principal y el secundario (slate-600 / slate-300: 7,58 y 12,02:1; la plataforma se dibuja al 80% en la
 *  notebook de 1366 y 12 px quedan en 9,6). */
const TINTA = "text-slate-900 dark:text-slate-100";
const TEXTO_2 = "text-slate-600 dark:text-slate-300";
const ACENTO = "bg-[color:var(--vip-acento)]";
const TENUE = "bg-[color:var(--vip-tenue)]";

/** Los estados de una acción: siempre con ícono y palabra. «Medida» va en el teal de Accionar (la tarjeta de Acciones
 *  es de esa familia), como la pastilla de adentro de Acciones. */
const ESTADO: Record<EstadoDeAccion, { barra: string; texto: string; icono: LucideIcon }> = {
  esperando: { barra: "bg-[#d97706]", texto: "text-[#d97706]", icono: Clock },
  medida: { barra: ACENTO, texto: "text-[color:var(--vip-acento)]", icono: CircleCheck },
  anulada: { barra: "bg-[#64748b]", texto: "text-[#64748b]", icono: Ban },
};

function Columnas({ m }: { m: Extract<Mini, { tipo: "columnas" }> }) {
  const cada = m.eje === "cada";
  const separacion = cada ? "gap-1.5" : "gap-0.5";
  return (
    <span className="mt-3 block" aria-hidden>
      <span className={`flex h-10 items-end border-b border-slate-200 dark:border-slate-700 sm:h-12 ${separacion}`}>
        {m.alturas.map((a, i) => (
          <span key={i} className={`min-w-0 flex-1 rounded-t-[4px] ${i === m.resaltada ? ACENTO : TENUE}`}
                style={{ height: `${a > 0 ? Math.max(4, a * 100) : 0}%` }} />
        ))}
      </span>
      {cada ? (
        <span className={`mt-1 flex text-xs ${separacion} ${TEXTO_2}`}>
          {m.etiquetas.map((e, i) => (
            <span key={e} className={`min-w-0 flex-1 text-center ${i === m.resaltada ? `font-semibold ${TINTA}` : ""}`}>{e}</span>
          ))}
        </span>
      ) : (
        <span className={`mt-1 flex justify-between text-xs tabular-nums ${TEXTO_2}`}>
          <span>{m.etiquetas[0]}</span><span>{m.etiquetas[m.etiquetas.length - 1]}</span>
        </span>
      )}
    </span>
  );
}

/** Nombre, riel con la barra y monto (en el celular, el nombre y el monto arriba y el riel abajo). Una serie, un color.
 *  El monto, de ancho fijo en la notebook: así los rieles de todas las filas empiezan y terminan en el mismo lugar. */
function Ranking({ m }: { m: Extract<Mini, { tipo: "ranking" }> }) {
  return (
    <span className="mt-3 block space-y-1.5 text-xs">
      {m.filas.map((f) => (
        <span key={f.nombre} title={f.nombre} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-2 gap-y-1 sm:grid-cols-[minmax(0,1fr)_32%_4.5rem]">
          <span className="col-start-1 row-start-1 truncate text-slate-700 dark:text-slate-200">{f.nombre}</span>
          <span aria-hidden className="col-span-2 col-start-1 row-start-2 block h-1.5 overflow-hidden rounded-r bg-slate-100 dark:bg-slate-800 sm:col-span-1 sm:col-start-2 sm:row-start-1">
            <span className={`block h-full rounded-r ${ACENTO}`} style={{ width: `${Math.max(2, f.ancho * 100)}%` }} />
          </span>
          <span className={`col-start-2 row-start-1 text-right tabular-nums sm:col-start-3 ${TINTA}`}>{f.monto}</span>
        </span>
      ))}
      <span className={`block pt-0.5 ${TEXTO_2}`}>{m.pie}</span>
    </span>
  );
}

/** Una barra partida por estado (2 px entre partes) y abajo la leyenda: ícono y palabra. */
function Estados({ m }: { m: Extract<Mini, { tipo: "estados" }> }) {
  return (
    <span className="mt-3 block">
      <span aria-hidden className="flex h-2 gap-0.5">
        {m.partes.map((p) => (
          <span key={p.estado} className={`basis-0 first:rounded-l-sm last:rounded-r-sm ${ESTADO[p.estado].barra}`} style={{ flexGrow: p.n }} />
        ))}
      </span>
      <span className={`mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs tabular-nums ${TEXTO_2}`}>
        {m.partes.map((p, i) => {
          const Icono = ESTADO[p.estado].icono;
          return (
            <Fragment key={p.estado}>
              {i > 0 && <span aria-hidden>·</span>}
              <span className="inline-flex items-center gap-1">
                <Icono size={14} aria-hidden className={`shrink-0 ${ESTADO[p.estado].texto}`} />{p.texto}
              </span>
            </Fragment>
          );
        })}
      </span>
    </span>
  );
}

/** Un segmento por mes: lleno si está cargado, punteado si falta (y lo dice en palabras). */
function Meses({ m }: { m: Extract<Mini, { tipo: "meses" }> }) {
  const falta = "border border-dashed border-slate-400 dark:border-slate-500";
  return (
    <span className="mt-3 block">
      <span aria-hidden className="flex h-2.5 gap-0.5">
        {m.cargado.map((c, i) => <span key={i} className={`min-w-0 flex-1 rounded-[2px] ${c ? ACENTO : falta}`} />)}
      </span>
      <span aria-hidden className={`mt-1 flex justify-between text-xs tabular-nums ${TEXTO_2}`}>
        <span>{m.desde}</span><span>{m.hasta}</span>
      </span>
      {m.textoFaltan && (
        <span className={`mt-1 inline-flex items-center gap-1.5 text-xs ${TEXTO_2}`}>
          <span aria-hidden className={`inline-block h-2.5 w-2.5 rounded-[2px] ${falta}`} />{m.textoFaltan}
        </span>
      )}
    </span>
  );
}

export function MiniGrafico({ m }: { m: Mini }) {
  if (m.tipo === "columnas") return <Columnas m={m} />;
  if (m.tipo === "ranking") return <Ranking m={m} />;
  if (m.tipo === "estados") return <Estados m={m} />;
  return <Meses m={m} />;
}

/** El número (o el estado, en Datos), su unidad, la bajada y el mini gráfico, alineados abajo en todas las tarjetas.
 *  `tenue`: el informe que se ve es el del pedido de antes (mientras llega el del filtro nuevo). */
export function DatoDeLaTarjeta({ d, tenue }: { d: DatoDeTarjeta; tenue: boolean }) {
  const Estado = d.estado === "aviso" ? TriangleAlert : d.estado === "ok" ? CircleCheck : null;
  return (
    <span className={`mt-auto block pt-4 transition-opacity ${tenue ? "opacity-60" : ""}`}>
      {d.numero && (
        <span className="flex flex-wrap items-baseline gap-x-1.5">
          {Estado && (
            <Estado size={20} aria-hidden
                    className={`shrink-0 self-center ${d.estado === "aviso" ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"}`} />
          )}
          <span className={`text-[22px] font-semibold leading-tight tabular-nums ${TINTA}`}>{d.numero}</span>
          {d.unidad && <span className={`text-sm ${TEXTO_2}`}>{d.unidad}</span>}
        </span>
      )}
      {d.bajada && <span className={`mt-0.5 block text-xs leading-snug tabular-nums ${TEXTO_2}`}>{d.bajada}</span>}
      {d.mini && <MiniGrafico m={d.mini} />}
    </span>
  );
}
