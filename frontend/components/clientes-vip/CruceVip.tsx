"use client";
// Clientes VIP · El mes · «¿Qué movió la compra de los VIP?» (30/12/2026): la etapa 2 del «Ecosistema conectado».
// Ivan (28/12/2026): «…que al analizar Clientes VIP nos dé la respuesta: acá a los VIP les sirvió esa promo porque tenía
// descuento en productos que compran normalmente, o acá estuvo flojo contra el período anterior porque hubo tal
// acción». Va en «El mes», entre la línea de tiempo y la lista: las mismas acciones, cruzadas con lo que compraron los
// VIP (GET /ecosistema/cruce, backend/app/services/ecosistema_cruce.py).
//
//  - Arriba, la venta VIP del mes contra el mismo mes del año anterior y, en una línea, que es una aproximación (todavía
//    no hay promoción por línea del ticket: el cruce es por sección o producto y por mes).
//  - Nuestras acciones (Calendario y Clientes VIP) y las campañas de la competencia, cada una con su veredicto (la movió,
//    quedó abajo, no se nota), el número (puntos de más o de menos y los pesos, o la diferencia contra su grupo de
//    control) y de dónde sale, en una línea. Siguen a las tarjetas de «El mes»: si se oculta una fuente, sus filas no se
//    ven.
//  - Los productos de las listas con cambios de precio de la competencia, las acciones que no nombran una sección y lo
//    que no se cruza (con cuánto pesa). La regla, a un clic.
//
// Lo puro está en lib/clientes-vip/cruce.ts con sus pruebas; los textos, en clientesVip.elMes.cruce (es, en y pt).
import { useEffect, useState } from "react";
import { AlertTriangle, Info, Loader2 } from "lucide-react";
import { ecosistemaApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import { A_LA_VISTA, textoDeFechas } from "@/lib/clientes-vip/el-mes";
import {
  LADOS, conSigno, cuantasPorVeredicto, deDondeSale, enLista, filasALaVista, matizDelVeredicto, motivoSinCruce,
  notasDeLaFila, numeroDeLaFila, porLado, subtituloDeLaFila, totalDelMes, VEREDICTOS,
  type CruceVip as Cruce, type FilaDelCruce, type Lado, type ProductosDelCruce,
} from "@/lib/clientes-vip/cruce";
import { Chip, NOTA, TARJETA, TEXTO_2, TINTA, VerMas } from "./Tablero";

const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";
const BASE = "clientesVip.elMes.cruce";

/** El color de cada fuente (los mismos de «El mes», COLOR_DE_FUENTE de lib/clientes-vip/el-mes.ts). */
const PINTURA: Record<FilaDelCruce["fuente"], string> = {
  calendario: "bg-[#2a78d6] dark:bg-[#3987e5]",
  competencia: "bg-[#eb6834] dark:bg-[#d95926]",
  vip: "bg-[#eda100] dark:bg-[#c98500]",
};

/** Las fuentes de cada lado (para saber si la persona ve alguna y si están a la vista). */
const FUENTES_DEL_LADO: Record<Lado, readonly string[]> = { nuestras: ["calendario", "vip"], competencia: ["competencia"] };

// ---------------------------------------------------------------------------
// El pedido
// ---------------------------------------------------------------------------

type Pedido = { mes: string; datos: Cruce | null; error: string | null };

/** Lo que ya se trajo, por mes (como «El mes»): ir y volver entre herramientas no lo pide de nuevo enseguida. */
const GUARDADOS = new Map<string, { cuando: number; datos: Cruce }>();
const VIGENCIA_MS = 5 * 60_000;

function fresco(mes: string): Cruce | null {
  const g = GUARDADOS.get(mes);
  return g && Date.now() - g.cuando < VIGENCIA_MS ? g.datos : null;
}

/** El pedido del cruce de un mes, con lo ya traído (también lo usa «¿Qué lo explica?», AccionesDelMes.tsx). */
export function usePedidoDelCruce(mes: string, t: Traducir) {
  const [r, setR] = useState<Pedido | null>(null);
  const [vuelta, setVuelta] = useState(0);
  const guardado = vuelta === 0 ? fresco(mes) : null;
  useEffect(() => {
    if (vuelta === 0 && fresco(mes)) return;
    let vigente = true;
    ecosistemaApi.cruce(mes)
      .then((x) => {
        GUARDADOS.set(mes, { cuando: Date.now(), datos: x.data });
        if (vigente) setR({ mes, datos: x.data, error: null });
      })
      .catch((e) => { if (vigente) setR({ mes, datos: null, error: extractErrorDetail(e, t(`${BASE}.noSeTrajo`)) }); });
    return () => { vigente = false; };
  }, [mes, vuelta, t]);
  return {
    r: guardado ? { mes, datos: guardado, error: null } : r,
    reintentar: () => { GUARDADOS.delete(mes); setVuelta((v) => v + 1); },
  };
}

// ---------------------------------------------------------------------------
// La sección
// ---------------------------------------------------------------------------

export default function CruceVip({ mes, ocultas, t, idioma }: {
  mes: string; ocultas: ReadonlySet<string>; t: Traducir; idioma: string
}) {
  const { r, reintentar } = usePedidoDelCruce(mes, t);
  const d = r?.datos ?? null;
  const viejo = !!r && r.mes !== mes;
  const total = d?.disponible ? totalDelMes(d, t, idioma) : null;

  let cuerpo;
  if (!r) {
    cuerpo = (
      <p role="status" className={`flex items-center gap-2 px-4 py-5 text-sm ${NOTA}`}>
        <Loader2 className="animate-spin text-slate-400" size={18} aria-hidden /> {t(`${BASE}.cargando`)}
      </p>
    );
  } else if (!d) {
    cuerpo = (
      <div role="alert" className="flex flex-wrap items-center gap-3 px-4 py-4 text-sm text-red-700 dark:text-red-400">
        <AlertTriangle size={16} aria-hidden /> <span className="min-w-0 flex-1">{r.error}</span>
        <button type="button" onClick={reintentar} className={`btn-secondary min-h-[44px] px-4 text-sm md:min-h-[36px] ${FOCO}`}>
          {t("clientesVip.elMes.reintentar")}
        </button>
      </div>
    );
  } else if (!d.disponible) {
    cuerpo = <p className={`px-4 py-4 text-sm ${TEXTO_2}`}>{motivoSinCruce(d, t, idioma)}</p>;
  } else {
    const filas = filasALaVista(d.acciones, ocultas);
    const lados = porLado(filas);
    const ladosQueVe = LADOS.filter((l) => FUENTES_DEL_LADO[l].some((f) => d.fuentes.includes(f) && !ocultas.has(f)));
    const sinCategoria = filasALaVista(d.sin_categoria, ocultas);
    const productos = d.fuentes.includes("precios") && !ocultas.has("precios") ? d.productos ?? null : null;
    cuerpo = (
      <>
        {ladosQueVe.map((l) => <ListaDelLado key={l} lado={l} filas={lados[l]} d={d} t={t} idioma={idioma} />)}
        {productos && <Productos p={productos} t={t} idioma={idioma} anterior={d.anterior} />}
        {sinCategoria.length > 0 && <SinCategoria filas={sinCategoria} d={d} t={t} idioma={idioma} />}
        <Pie d={d} t={t} />
      </>
    );
  }

  return (
    <section aria-labelledby="el-mes-cruce" aria-busy={viejo}
             className={`${TARJETA} overflow-hidden transition-opacity ${viejo ? "opacity-60" : ""}`}>
      <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <h3 id="el-mes-cruce" className={`text-[0.95rem] font-semibold ${TINTA}`}>{t(`${BASE}.titulo`)}</h3>
        {total && <p className={`mt-0.5 text-sm ${TEXTO_2}`}>{total}</p>}
        <p className={`mt-1.5 flex items-start gap-1.5 text-xs leading-snug ${NOTA}`}>
          <Info size={13} aria-hidden className="mt-px shrink-0" /> {t(`${BASE}.aproximacion`)}
        </p>
      </div>
      {cuerpo}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Nuestras acciones y las de la competencia
// ---------------------------------------------------------------------------

function ListaDelLado({ lado, filas, d, t, idioma }: { lado: Lado; filas: FilaDelCruce[]; d: Cruce; t: Traducir; idioma: string }) {
  const [abierta, setAbierta] = useState(false);
  const cuantas = cuantasPorVeredicto(filas);
  const id = `el-mes-cruce-${lado}`;
  return (
    <div className="border-b border-slate-200 last:border-b-0 dark:border-slate-700">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 pb-2 pt-3">
        <h4 id={id} className={`text-sm font-semibold ${TINTA}`}>{t(`${BASE}.lado.${lado}`)}</h4>
        {filas.length > 0 && (
          <span className="flex flex-wrap gap-1.5">
            {VEREDICTOS.filter((v) => cuantas[v] > 0).map((v) => (
              <Chip key={v} m={matizDelVeredicto(v)}>{`${t(`${BASE}.veredicto.${lado}.${v}`)}: ${numero(cuantas[v])}`}</Chip>
            ))}
          </span>
        )}
      </div>
      {filas.length === 0 ? (
        <p className={`px-4 pb-4 text-sm ${TEXTO_2}`}>{t(`${BASE}.vacio.${lado}`)}</p>
      ) : (
        <ul aria-labelledby={id}>
          {filas.map((f, i) => (abierta || i < A_LA_VISTA) && (
            <FilaCruce key={f.id} f={f} par={i % 2 === 1} d={d} t={t} idioma={idioma} />
          ))}
        </ul>
      )}
      {filas.length > A_LA_VISTA && (
        <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-700">
          <VerMas abierto={abierta} onCambio={setAbierta} abrir={t("clientesVip.elMes.lista.verLos", { n: numero(filas.length) })}
                  cerrar={t("clientesVip.elMes.lista.verMenos")} />
        </div>
      )}
    </div>
  );
}

function FilaCruce({ f, par, d, t, idioma }: { f: FilaDelCruce; par: boolean; d: Cruce; t: Traducir; idioma: string }) {
  const n = numeroDeLaFila(f, t);
  const titulo = f.fuente === "competencia" ? t(`${BASE}.competenciaEn`, { seccion: f.titulo }) : f.titulo;
  const fondo = par ? "bg-slate-100/80 dark:bg-slate-800/60" : "bg-white dark:bg-slate-900";
  return (
    <li className={`grid gap-x-4 gap-y-1 border-t border-slate-200 px-4 py-3 transition-colors hover:bg-blue-50 dark:border-slate-700/70 dark:hover:bg-slate-700/60 md:grid-cols-[minmax(0,1fr)_auto] ${fondo}`}>
      <div className="min-w-0">
        <p className={`flex items-start gap-2 text-sm font-medium leading-snug ${TINTA}`}>
          <span aria-hidden className={`mt-1 inline-block h-2.5 w-2.5 shrink-0 rounded-[3px] ${PINTURA[f.fuente]}`} />
          <span className="min-w-0 break-words">{titulo}</span>
        </p>
        <p className={`mt-0.5 break-words text-xs leading-snug ${TEXTO_2}`}>
          {t(`clientesVip.elMes.fuente.${f.fuente}`)} · {textoDeFechas(f.desde, f.hasta, idioma)} · {subtituloDeLaFila(f, t)}
        </p>
        {f.fuente === "competencia" && !!f.muestra?.length && (
          <p className={`mt-0.5 break-words text-xs leading-snug ${NOTA}`}>
            {f.muestra.map((m) => (m.quien ? `${m.quien}: ${m.titulo}` : m.titulo)).join(" · ")}
          </p>
        )}
        {(f.fuente !== "competencia" && (f.secciones.length > 0 || f.descuento)) && (
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {f.secciones.map((s) => <Chip key={s} m="gris" punto={false}>{s}</Chip>)}
            {f.descuento && <Chip m="azul" punto={false} titulo={t("clientesVip.elMes.lista.descuento")}>{f.descuento}</Chip>}
          </div>
        )}
        <p className={`mt-1.5 break-words text-xs leading-snug ${TEXTO_2}`}>
          <span className="font-medium">{t(`${BASE}.deDondeSale`)}</span> {deDondeSale(f, d, t, idioma)}
        </p>
        {notasDeLaFila(f, t).map((x) => <p key={x} className={`mt-0.5 break-words text-xs leading-snug ${NOTA}`}>{x}</p>)}
      </div>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 md:flex-col md:items-end">
        <Chip m={matizDelVeredicto(f.veredicto)}>{t(`${BASE}.veredicto.${f.lado}.${f.veredicto}`)}</Chip>
        {n && <span className={`text-sm font-semibold tabular-nums ${TINTA}`}>{n.grande}</span>}
        {n?.chico && <span className={`text-xs tabular-nums ${NOTA}`}>{n.chico}</span>}
      </div>
    </li>
  );
}

// ---------------------------------------------------------------------------
// Los productos, las acciones sin sección y el pie
// ---------------------------------------------------------------------------

function Productos({ p, t, idioma, anterior }: { p: ProductosDelCruce; t: Traducir; idioma: string; anterior: string }) {
  return (
    <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-700">
      <h4 className={`text-sm font-semibold ${TINTA}`}>{t(`${BASE}.productos.titulo`)}</h4>
      {!p.disponible ? (
        <p className={`mt-1 text-sm ${TEXTO_2}`}>{t(`${BASE}.productos.motivo.${p.motivo}`)}</p>
      ) : (
        <>
          <p className={`mt-0.5 text-xs ${NOTA}`}>
            {t(`${BASE}.productos.contra`, { seguidos: numero(p.seguidos), sin: numero(p.sin_cambio) })}
          </p>
          <ul className="mt-2 space-y-2">
            {p.grupos.map((g) => {
              const x = g.comparacion;
              return (
                <li key={g.grupo} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-700">
                  <div className="min-w-0">
                    <p className={`text-sm font-medium ${TINTA}`}>{t(`${BASE}.productos.grupo.${g.grupo}`, { n: numero(g.con_cambio) })}</p>
                    <p className={`mt-0.5 text-xs leading-snug ${TEXTO_2}`}>
                      {x ? t(`${BASE}.productos.deDonde`, {
                        n: numero(x.con.n), con: conSigno(x.con.crecimiento), sin: conSigno(x.sin.crecimiento), anterior: mesEn(anterior, idioma),
                      }) : t(`${BASE}.productos.sinComprados`)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 md:flex-col md:items-end">
                    <Chip m={matizDelVeredicto(g.veredicto)}>{t(`${BASE}.veredicto.competencia.${g.veredicto}`)}</Chip>
                    {x && x.diferencia !== null && (
                      <span className={`text-sm font-semibold tabular-nums ${TINTA}`}>{t(`${BASE}.puntos`, { n: conSigno(x.diferencia) })}</span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

function SinCategoria({ filas, d, t, idioma }: { filas: FilaDelCruce[]; d: Cruce; t: Traducir; idioma: string }) {
  const [abierta, setAbierta] = useState(false);
  const nombres = filas.map((f) => f.titulo);
  return (
    <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-700">
      <h4 className={`text-sm font-semibold ${TINTA}`}>{t(`${BASE}.sinCategoria.titulo`, { n: numero(filas.length) })}</h4>
      <p className={`mt-0.5 text-xs leading-snug ${TEXTO_2}`}>
        {t(`${BASE}.sinCategoria.porQue`)}{d.total?.crecimiento !== null && d.total?.crecimiento !== undefined
          ? ` ${t(`${BASE}.sinCategoria.total`, { crecimiento: conSigno(d.total.crecimiento), anterior: mesEn(d.anterior, idioma) })}` : ""}
      </p>
      <p className={`mt-1 break-words text-xs leading-snug ${NOTA}`}>
        {(abierta ? nombres : nombres.slice(0, 6)).join(" · ")}
      </p>
      {nombres.length > 6 && (
        <VerMas abierto={abierta} onCambio={setAbierta} className="mt-1" abrir={t("clientesVip.elMes.lista.verLos", { n: numero(nombres.length) })}
                cerrar={t("clientesVip.elMes.lista.verMenos")} />
      )}
    </div>
  );
}

function Pie({ d, t }: { d: Cruce; t: Traducir }) {
  const [como, setComo] = useState(false);
  const fuera = d.fuera;
  return (
    <div className={`space-y-1.5 px-4 py-3 text-xs leading-snug ${NOTA}`}>
      {fuera && fuera.categorias.length > 0 && (
        <p>{t(`${BASE}.fuera`, { categorias: enLista(fuera.categorias, t(`${BASE}.y`)), parte: numero(fuera.parte ?? 0, 1) })}</p>
      )}
      {fuera && fuera.reclasificadas.length > 0 && (
        <p>{t(`${BASE}.reclasificadas`, { categorias: enLista(fuera.reclasificadas, t(`${BASE}.y`)), parte: numero(fuera.parte_reclasificadas ?? 0, 1) })}</p>
      )}
      {!!d.fuentes_con_error?.length && (
        <p className="text-amber-800 dark:text-amber-300">
          {t(`${BASE}.conError`, { fuentes: d.fuentes_con_error.map((f) => t(`clientesVip.elMes.fuente.${f}`)).join(", ") })}
        </p>
      )}
      <VerMas abierto={como} onCambio={setComo} abrir={t(`${BASE}.como`)} cerrar={t(`${BASE}.comoCerrar`)} />
      {como && <p className={TEXTO_2}>{t(`${BASE}.regla`)}</p>}
    </div>
  );
}
