"use client";
// Clientes VIP · Análisis › ¿Qué lo explica? › «Margen: ¿por qué cambió?» con el margen por artículo (23/12/2026,
// etapa 5): la cascada de precio, costo, volumen, mezcla, nuevos, dejados y sin unidades (suman la diferencia al
// peso), contra el año o el mes anterior. Se va el pie de «precio, costo y promociones» (no hay promociones). Se pide al
// abrir Análisis (un pedido más, GET /margen, ya armado en el servidor) y «Ver por artículo» abre su ventana con la
// misma respuesta: la cobertura, los 15 artículos que más movieron por precio y los 15 por costo, las categorías (tocar
// una es un paso adentro de la ventana, con «Volver a todas») y los saltos de precio. Sin margen por artículo, queda lo
// de la etapa 1 (por categoría) con su «Acá va»; si el mes se cargó antes de la etapa 5, «Volver a cargar el mismo
// archivo». Si /margen falla o el servidor es uno de antes, la tarjeta de la etapa 1, como estaba.
//
// Lo que encontró la prueba de Fidelidad (23/12/2026): con «Acá va» en una comparación, el selector igual se ve (la
// otra puede estar armada); el «Acá va» abre la carga que corresponde (el archivo del mes si hay que volver a cargarlo;
// si no, el costo por artículo); la tarjeta dice de dónde sale el margen (del archivo o de los costos cargados); en el
// celular las tablas de la ventana entran en 390 px; y al entrar o salir de una categoría el foco queda en la ventana.
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import {
  articulosDelMargen, cascada, esDeUnServidorViejo, type ComparacionDelMargen, type MargenVip,
} from "@/lib/clientes-vip/etapa5";
import { textoServidor } from "@/lib/clientes-vip/textos";
import type { Gestion } from "@/lib/clientes-vip/gestion";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import Ventana from "@/components/ui/Ventana";
import { usePedidoE5, useVip, type ContraDelMargen } from "./ProveedorVip";
import { AcaVaE5, Alternar, LINK, NOTA, SegunElPedido, useClavesE5, useT } from "./Etapa5Comun";
import { BarrasDeVariacion, MargenPorCategoria, Tarjeta } from "./Gestion";

const conSigno = (n: number) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${plata(Math.abs(n))}`;

/** El pedido del margen (contra el año o el mes anterior; con `categoria`, el de esa categoría). */
export function usePedidoMargen(contra: ContraDelMargen, categoria: string | null = null, activo = true) {
  const { mes } = useVip();
  const k = useClavesE5();
  const t = useT();
  return usePedidoE5<MargenVip>(activo ? k.margen(contra, categoria) : null, () => clientesVipApi.margen(mes, contra, categoria),
    t("clientesVip.margen.noSeTrajo"));
}

function SelectorContra({ contra, onCambio }: { contra: ContraDelMargen; onCambio: (c: ContraDelMargen) => void }) {
  const t = useT();
  return <Alternar opciones={["anio_anterior", "mes_anterior"] as const} valor={contra} onCambio={onCambio}
                   etiqueta={t("clientesVip.margen.contra")} texto={(c) => t(`clientesVip.margen.${c}`)} />;
}

/** De dónde sale el margen de cada mes (del archivo o de los costos cargados), a la vista en la tarjeta. */
function FuenteDelMargen({ c }: { c: ComparacionDelMargen }) {
  const t = useT();
  if (!c.fuente) return null;
  return (
    <p className={`mt-2 text-xs ${NOTA}`}>
      {t("clientesVip.margen.fuente", { mes: t(`clientesVip.margen.de.${c.fuente.mes ?? "nada"}`), comparacion: t(`clientesVip.margen.de.${c.fuente.comparacion ?? "nada"}`) })}
    </p>
  );
}

/** La cascada: cada efecto como barra (azul suma, rojo resta) y, al lado, en cuánto queda el margen. */
function Cascada({ c, idioma }: { c: ComparacionDelMargen; idioma: string }) {
  const t = useT();
  const escalones = cascada(c).filter((e) => e.tipo === "suma" || e.tipo === "resta");
  return (
    <div>
      <p className="text-sm text-slate-700 dark:text-slate-200">
        {t("clientesVip.margen.deA", { antes: plata(c.margen_antes), mesAntes: mesEn(c.mes, idioma), ahora: plata(c.margen), dif: conSigno(c.total) })}
      </p>
      <div className="mt-3">
        <BarrasDeVariacion etiqueta={t("clientesVip.margen.cascada")} grupos={[{
          filas: escalones.map((e) => ({
            clave: e.clave, nombre: t(`clientesVip.margen.efecto.${e.clave}`), valor: e.pesos, texto: conSigno(e.pesos),
            detalle: t("clientesVip.margen.quedaEn", { monto: plata(e.hasta) }),
            ayuda: [t(`clientesVip.margen.efecto.${e.clave}`), t(`clientesVip.margen.queEs.${e.clave}`), t("clientesVip.margen.quedaEn", { monto: plata(e.hasta) })],
          })),
        }]} />
      </div>
    </div>
  );
}

/** La tarjeta de Análisis. `g`: el informe del mes, para lo de la etapa 1 cuando no hay margen por artículo. */
export default function MargenPorArticulo({ g }: { g: Gestion }) {
  const t = useT();
  const { idioma, hay, contraMargen, setContraMargen, setVentanaMargen } = useVip();
  const p = usePedidoMargen(contraMargen);
  const m = p.r?.datos ?? null;
  // Falló o es un servidor de antes (sin la ruta): la tarjeta de la etapa 1, como estaba.
  if (p.r && !m && !p.r.espera && (!p.r.explicacion || esDeUnServidorViejo(p.r))) {
    return g.margen_por_categoria !== undefined ? <MargenPorCategoria g={g} /> : null;
  }
  const c = m?.comparacion;
  if (c && !c.disponible && c.aca_va) {
    const recargar = c.volver_a_cargar ?? [];
    // El selector va igual: la otra comparación puede estar armada (cada una se arma por separado).
    return (
      <div className="space-y-3">
        <SelectorContra contra={contraMargen} onCambio={setContraMargen} />
        {g.margen_por_categoria !== undefined && <MargenPorCategoria g={g} />}
        {/* Si hay que volver a cargar un mes, el archivo del mes; si falta el margen, el costo por artículo. */}
        <AcaVaE5 a={{ aca_va: c.aca_va, falta: c.falta ?? "", quien: c.quien ?? "", como: c.como }} modo={recargar.length ? "mes" : "costos"} compacto
                 boton={recargar.length ? t("clientesVip.margen.volverACargar", { mes: recargar.map((x) => mesEn(x, idioma)).join(", ") }) : t("clientesVip.externos.cargarCostos")} />
      </div>
    );
  }
  return (
    <Tarjeta titulo={t("clientesVip.margen.titulo")}
             sub={t("clientesVip.margen.sub")}
             pie={m ? <p>{textoServidor(t, m.regla, m.regla_clave)}</p> : undefined}>
      <div className="mb-3"><SelectorContra contra={contraMargen} onCambio={setContraMargen} /></div>
      {hay && m && <p className={`mb-3 text-xs ${NOTA}`}>{textoServidor(t, m.aviso, m.aviso_clave)}</p>}
      <SegunElPedido p={p}>
        {(d) => d.comparacion.disponible ? (
          <>
            <Cascada c={d.comparacion} idioma={idioma} />
            <FuenteDelMargen c={d.comparacion} />
            <button type="button" onClick={() => setVentanaMargen(true)} aria-haspopup="dialog"
                    className={`mt-3 inline-flex min-h-[44px] items-center gap-1 text-sm md:min-h-[36px] ${LINK}`}>
              {t("clientesVip.margen.verPorArticulo")} <ChevronRight size={14} aria-hidden />
            </button>
          </>
        ) : <p className="text-sm text-slate-600 dark:text-slate-300">{d.comparacion.motivo ?? t("clientesVip.margen.sinComparar")}</p>}
      </SegunElPedido>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// La ventana «Margen por artículo»
// ---------------------------------------------------------------------------

function TablaDeArticulos({ c, cual }: { c: ComparacionDelMargen; cual: "precio" | "costo" }) {
  const t = useT();
  const filas = articulosDelMargen(c.columnas_articulos, cual === "precio" ? c.por_precio : c.por_costo);
  if (!filas.length) return <p className={`text-sm ${NOTA}`}>{t("clientesVip.margen.sinArticulos")}</p>;
  const columna = t(cual === "precio" ? "clientesVip.margen.precioPorUnidad" : "clientesVip.margen.costoPorUnidad");
  // En el celular, el precio (o el costo) va abajo del artículo y la tabla queda en dos columnas: entra en 390 px con el
  // efecto a la vista (antes medía 416 px y se veía «+$» cortado, sin el título «Efecto»).
  return (
    <table className="w-full text-xs tabular-nums">
      <thead className={NOTA}>
        <tr>
          <th className="py-1 text-left font-normal">{t("clientesVip.margen.articulo")}</th>
          <th className="hidden py-1 text-right font-normal sm:table-cell">{columna}</th>
          <th className="py-1 text-right font-normal">{t("clientesVip.margen.efectoCol")}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
        {filas.map((a) => {
          const antes = cual === "precio" ? a.precioAntes : a.costoAntes;
          const ahora = cual === "precio" ? a.precio : a.costo;
          return (
            <tr key={a.sku}>
              <td className="py-1.5 pr-2">{a.producto || a.sku}<span className={`block ${NOTA}`}>{a.categoria}</span>
                <span className={`block sm:hidden ${NOTA}`}>{columna}: {plata(antes)} → {plata(ahora)}</span></td>
              <td className="hidden whitespace-nowrap py-1.5 text-right sm:table-cell">{plata(antes)} → {plata(ahora)}</td>
              <td className={`whitespace-nowrap py-1.5 text-right font-medium ${a.efecto < 0 ? "text-[#c23b3a] dark:text-[#e66767]" : ""}`}>{conSigno(a.efecto)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function DetalleDelMargen({ m, onCategoria }: { m: MargenVip; onCategoria?: (c: string) => void }) {
  const t = useT();
  const { idioma } = useVip();
  const c = m.comparacion;
  if (!c.disponible) return <p className="text-sm text-slate-600 dark:text-slate-300">{c.motivo ?? t("clientesVip.margen.sinComparar")}</p>;
  return (
    <div className="space-y-6">
      {c.aviso_categoria && <p className={`text-xs ${NOTA}`}>{c.aviso_categoria}</p>}
      <Cascada c={c} idioma={idioma} />
      {c.cobertura_pct !== undefined && (
        <p className={`text-xs ${c.cobertura_pct < 95 ? "font-medium text-amber-800 dark:text-amber-300" : NOTA}`}>
          {t(c.cobertura_pct < 95 ? "clientesVip.margen.coberturaBaja" : "clientesVip.margen.cobertura", { pct: numero(c.cobertura_pct, 1) })}
          {c.articulos ? ` ${t("clientesVip.margen.articulos", { emparejados: numero(c.articulos.emparejados), nuevos: numero(c.articulos.nuevos), dejados: numero(c.articulos.dejados), sinMargen: numero(c.articulos.sin_margen) })}` : ""}
        </p>
      )}
      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <h3 className="mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.margen.porPrecio")}</h3>
          <TablaDeArticulos c={c} cual="precio" />
        </div>
        <div>
          <h3 className="mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.margen.porCosto")}</h3>
          <TablaDeArticulos c={c} cual="costo" />
        </div>
      </div>
      {onCategoria && c.categorias.length > 1 && (
        <div>
          <h3 className="mb-1 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.margen.categorias")}</h3>
          <ul className="divide-y divide-slate-200 dark:divide-slate-700/80">
            {c.categorias.map((x) => (
              <li key={x.categoria}>
                <button type="button" onClick={() => onCategoria(x.categoria)}
                        className="flex min-h-[44px] w-full items-center gap-3 py-1.5 text-left text-sm hover:bg-slate-50 dark:hover:bg-slate-800/60">
                  <span className="min-w-0 flex-1 text-slate-800 dark:text-slate-100">{x.categoria}
                    {x.margen_pct !== null && x.margen_pct_antes !== null && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.margen.pctDeA", { antes: numero(x.margen_pct_antes, 1), ahora: numero(x.margen_pct, 1) })}</span>}</span>
                  <span className="shrink-0 tabular-nums text-slate-700 dark:text-slate-200">{conSigno(x.total)}</span>
                  <ChevronRight size={15} aria-hidden className="shrink-0 text-slate-400" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {c.saltos_de_precio && c.saltos_de_precio.cantidad > 0 && (
        <p className={`text-xs ${NOTA}`}>{t("clientesVip.margen.saltos", { n: numero(c.saltos_de_precio.cantidad), venta: plata(c.saltos_de_precio.venta) })}</p>
      )}
      <div className={`space-y-1 border-t border-slate-200 pt-3 text-xs leading-relaxed dark:border-slate-700 ${NOTA}`}>
        {c.fuente && <p>{t("clientesVip.margen.fuente", { mes: t(`clientesVip.margen.de.${c.fuente.mes ?? "nada"}`), comparacion: t(`clientesVip.margen.de.${c.fuente.comparacion ?? "nada"}`) })}</p>}
        <p><span className="font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.comoSeCalcula")}</span> {textoServidor(t, m.regla, m.regla_clave)}</p>
      </div>
    </div>
  );
}

export function VentanaDelMargen() {
  const t = useT();
  const { contraMargen, setContraMargen, setVentanaMargen, hay } = useVip();
  const [categoria, setCategoria] = useState<string | null>(null);
  const todas = usePedidoMargen(contraMargen);
  const una = usePedidoMargen(contraMargen, categoria, categoria !== null);
  // Al entrar a una categoría o volver a todas, el botón que se tocó desaparece: el foco va al principio de lo nuevo
  // (si no, quedaba en el body y el lector de pantalla no decía nada).
  const inicio = useRef<HTMLDivElement>(null);
  const primera = useRef(true);
  useEffect(() => {
    if (primera.current) { primera.current = false; return; }
    inicio.current?.focus();
  }, [categoria]);
  return (
    <Ventana titulo={categoria ?? t("clientesVip.margen.ventana")} bajada={t("clientesVip.margen.ventanaBajada")}
             onCerrar={() => setVentanaMargen(false)} ancho="grande">
      <div ref={inicio} tabIndex={-1} aria-live="polite" aria-label={categoria ?? t("clientesVip.margen.ventana")}
           className="mb-4 flex flex-wrap items-center justify-between gap-2 focus:outline-none">
        {categoria ? (
          <button type="button" onClick={() => setCategoria(null)} className={`inline-flex min-h-[44px] items-center gap-1 text-sm md:min-h-[36px] ${LINK}`}>
            <ChevronLeft size={15} aria-hidden /> {t("clientesVip.margen.volverATodas")}
          </button>
        ) : <span />}
        <SelectorContra contra={contraMargen} onCambio={setContraMargen} />
      </div>
      {hay && todas.r?.datos && <p className={`mb-3 text-xs ${NOTA}`}>{textoServidor(t, todas.r.datos.aviso, todas.r.datos.aviso_clave)}</p>}
      {categoria
        ? <SegunElPedido p={una}>{(m) => <DetalleDelMargen m={m} />}</SegunElPedido>
        : <SegunElPedido p={todas}>{(m) => <DetalleDelMargen m={m} onCategoria={setCategoria} />}</SegunElPedido>}
    </Ventana>
  );
}
