"use client";
// Lo de abajo de cada tarjeta de la grilla de herramientas de Clientes VIP (22/12/2026): el número que importa, su
// bajada y un mini gráfico armado con lo que el proveedor ya trajo (lib/clientes-vip/tarjetas.ts). Divs propios, sin
// recharts ni SVG: son marcas finas y no pesan.
//
// Las reglas de dataviz: lo elegido va en el color de la familia de la herramienta (var(--vip-acento)) y lo demás en un
// gris de 3:1 o más contra la tarjeta (var(--vip-resto), WCAG 1.4.11); el texto nunca va en ese color (los números en
// tinta, lo demás en texto-2); 2 px de separación entre marcas; la punta redondeada de 4 px, apoyada en la base. Cada
// columna dice su valor al pasar el mouse (title) y el lector de pantalla lee la serie entera (las marcas van con
// aria-hidden). El texto va en 14 px (text-sm: con la letra de la plataforma al 80% en la notebook, 11,2 px; con 12 px
// quedaba en 9,6) y a la izquierda: a la derecha, abajo, flota la burbuja de Valentina, y lo que importa no va ahí.
import { Fragment } from "react";
import { CircleCheck, RefreshCw, TriangleAlert } from "lucide-react";
import type { DatoDeTarjeta, Mini } from "@/lib/clientes-vip/tarjetas";
import { ESTADO_DE_ACCION } from "./aspecto";
import { useVip } from "./ProveedorVip";

/** El texto principal y el secundario (slate-600 / slate-300: 7,58 y 12,02:1). */
const TINTA = "text-slate-900 dark:text-slate-100";
const TEXTO_2 = "text-slate-600 dark:text-slate-300";
const ACENTO = "bg-[color:var(--vip-acento)]";
const RESTO = "bg-[color:var(--vip-resto)]";

function Columnas({ m }: { m: Extract<Mini, { tipo: "columnas" }> }) {
  const cada = m.eje === "cada";
  const separacion = cada ? "gap-1.5" : "gap-0.5";
  return (
    <span className="mt-3 block">
      {m.titulo && <span className="sr-only">{`${m.titulo}: ${m.nombres.map((n, i) => `${n} ${m.valores[i]}`).join(", ")}.`}</span>}
      <span aria-hidden className={`flex h-10 items-end border-b border-slate-200 dark:border-slate-700 sm:h-12 ${separacion}`}>
        {m.alturas.map((a, i) => (
          <span key={i} title={`${m.nombres[i]}: ${m.valores[i]}`}
                className={`min-w-0 flex-1 rounded-t-[4px] ${i === m.resaltada ? ACENTO : RESTO}`}
                style={{ height: `${a > 0 ? Math.max(4, a * 100) : 0}%` }} />
        ))}
      </span>
      {cada ? (
        <span aria-hidden className={`mt-1 flex text-sm ${separacion} ${TEXTO_2}`}>
          {m.etiquetas.map((e, i) => (
            <span key={e} className={`min-w-0 flex-1 text-center ${i === m.resaltada ? `font-semibold ${TINTA}` : ""}`}>{e}</span>
          ))}
        </span>
      ) : (
        m.periodo && <span aria-hidden className={`mt-1 block text-sm tabular-nums ${TEXTO_2}`}>{m.periodo}</span>
      )}
    </span>
  );
}

/** Cada grupo: el nombre y el monto arriba, juntos y a la izquierda; el riel con la barra abajo. Una serie, un color. */
function Ranking({ m }: { m: Extract<Mini, { tipo: "ranking" }> }) {
  return (
    <span className="mt-3 block space-y-2 text-sm">
      {m.filas.map((f) => (
        <span key={f.nombre} title={`${f.nombre}: ${f.monto}`} className="block">
          <span className="flex min-w-0 items-baseline gap-x-2">
            <span className="min-w-0 truncate text-slate-700 dark:text-slate-200">{f.nombre}</span>
            <span className={`shrink-0 font-semibold tabular-nums ${TINTA}`}>{f.monto}</span>
          </span>
          <span aria-hidden className="mt-1 block h-1.5 overflow-hidden rounded-r bg-slate-100 dark:bg-slate-800">
            <span className={`block h-full rounded-r ${ACENTO}`} style={{ width: `${Math.max(2, f.ancho * 100)}%` }} />
          </span>
        </span>
      ))}
      <span className={`block ${TEXTO_2}`}>{m.pie}</span>
    </span>
  );
}

/** Una barra partida por estado (2 px entre partes; «anulada», hueca: no cuenta) y abajo la leyenda: ícono y palabra. */
function Estados({ m }: { m: Extract<Mini, { tipo: "estados" }> }) {
  return (
    <span className="mt-3 block">
      <span aria-hidden className="flex h-2 gap-0.5">
        {m.partes.map((p) => (
          <span key={p.estado} className={`basis-0 first:rounded-l-sm last:rounded-r-sm ${ESTADO_DE_ACCION[p.estado].tramo}`} style={{ flexGrow: p.n }} />
        ))}
      </span>
      <span className={`mt-1.5 flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm tabular-nums ${TEXTO_2}`}>
        {m.partes.map((p, i) => {
          const Icono = ESTADO_DE_ACCION[p.estado].icono;
          return (
            <Fragment key={p.estado}>
              {i > 0 && <span aria-hidden>·</span>}
              <span className="inline-flex items-center gap-1">
                <Icono size={14} aria-hidden className={`shrink-0 ${ESTADO_DE_ACCION[p.estado].color}`} />{p.texto}
              </span>
            </Fragment>
          );
        })}
      </span>
    </span>
  );
}

/** Un segmento por mes: lleno si está cargado, punteado si falta (y lo dice en palabras). Abajo, el período y los que
 *  faltan, a la izquierda. */
function Meses({ m }: { m: Extract<Mini, { tipo: "meses" }> }) {
  const falta = "border border-dashed border-slate-400 dark:border-slate-500";
  return (
    <span className="mt-3 block">
      <span aria-hidden className="flex h-2.5 gap-0.5">
        {m.cargado.map((c, i) => <span key={i} className={`min-w-0 flex-1 rounded-[2px] ${c ? ACENTO : falta}`} />)}
      </span>
      <span className={`mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-sm tabular-nums ${TEXTO_2}`}>
        {m.periodo && <span>{m.periodo}</span>}
        {m.textoFaltan && (
          <>
            {m.periodo && <span aria-hidden>·</span>}
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden className={`inline-block h-2.5 w-2.5 rounded-[2px] ${falta}`} />{m.textoFaltan}
            </span>
          </>
        )}
      </span>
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
 *  Si sale del informe de antes (`d.viejo`: llega el del filtro o el mes nuevo), lo dice en palabras, sin apagar nada:
 *  el texto sigue en su contraste. */
export function DatoDeLaTarjeta({ d }: { d: DatoDeTarjeta }) {
  const { t } = useVip();
  const Estado = d.estado === "aviso" ? TriangleAlert : d.estado === "ok" ? CircleCheck : null;
  return (
    <span className="mt-auto block pt-4">
      {d.viejo && (
        <span className={`mb-1 flex items-center gap-1.5 text-sm ${TEXTO_2}`}>
          <RefreshCw size={14} aria-hidden className="shrink-0" />{t("clientesVip.herramientas.dato.actualizando")}
        </span>
      )}
      {d.numero && (
        <span className="flex flex-wrap items-baseline gap-x-1.5">
          {Estado && (
            <Estado size={20} aria-hidden
                    className={`shrink-0 self-center ${d.estado === "aviso" ? "text-amber-600 dark:text-amber-400" : "text-emerald-600 dark:text-emerald-400"}`} />
          )}
          <span className={`text-[22px] font-semibold leading-tight tabular-nums ${d.viejo ? TEXTO_2 : TINTA}`}>{d.numero}</span>
          {d.unidad && <span className={`text-sm ${TEXTO_2}`}>{d.unidad}</span>}
        </span>
      )}
      {d.bajada && <span className={`mt-0.5 block text-sm leading-snug tabular-nums ${TEXTO_2}`}>{d.bajada}</span>}
      {d.mini && <MiniGrafico m={d.mini} />}
    </span>
  );
}
