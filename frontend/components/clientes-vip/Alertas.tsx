"use client";
// Las alertas de los clientes VIP, de lo chico a lo grande (30/12/2026). Ivan: «de lo micro a lo macro» y «yo quiero que
// toda la plataforma esté viva». Cada número sale de sumar las fichas (una por cliente) y tocarlo lleva a sus clientes.
//   PanoramaDeAlertas · cuántos hay en alerta y cuánta plata es, quién entró, salió y volvió, y dónde se pierde más
//   AQuienLlamar      · los primeros por la plata que dejan de gastar, cada uno con su motivo
//   EstadoYMotivo     · el estado de un cliente en una fila de la lista
// Todo lo calcula el servidor con cada carga (backend/app/services/clientes_vip_alertas.py). Estar en alerta no saca a
// nadie de VIP, y la pantalla lo dice.
import { useEffect, useState } from "react";
import { ArrowRight, Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  MATIZ_DEL_CLIENTE, MATIZ_DE_LA_ALERTA, TIPOS_DE_ALERTA, enTitulo, motivoEn, pesos, plataDe, type AlertaDeLaFila, type FilaQuePierde,
} from "@/lib/clientes-vip/alertas";
import { mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { numero, plata, type ClienteVip } from "@/lib/clientes-vip/tipos";
import { Estimacion } from "./Gestion";
import { CAJA } from "./Piezas";
import { useVip } from "./ProveedorVip";
import { Chip, EncabezadoDeSeccion, Indicador, NOTA, TARJETA, TEXTO_2, TINTA, matiz } from "./Tablero";

const K = "clientesVip.alertas";

/** «Con los datos hasta noviembre 2026» y, mientras el servidor vuelve a calcular, que se están actualizando. */
export function DatosHasta() {
  const { t, idioma, alertas } = useVip();
  const d = alertas.datos;
  if (!d?.mes) return null;
  // El último cálculo no terminó: lo que se ve es el anterior, y se dice.
  if (d.calculo.estado === "fallo") {
    return <span role="status" className="text-xs text-red-700 dark:text-red-400">{t(`${K}.falloConLoAnterior`, { mes: mesEn(d.ultimo ?? d.mes, idioma) })}</span>;
  }
  return (
    <span role="status" className={`inline-flex items-center gap-1.5 text-xs ${NOTA}`}>
      {alertas.calculando && <Loader2 size={12} className="animate-spin" aria-hidden />}
      {alertas.calculando ? t(`${K}.actualizando`) : t(d.mes_abierto ? `${K}.datosHastaHoy` : `${K}.datosHasta`, { mes: mesEn(d.mes_abierto ?? d.ultimo ?? d.mes, idioma) })}
    </span>
  );
}

/** Lo que se ve cuando todavía no hay alertas (o no se pudieron traer). */
export function SinAlertas() {
  const { t, alertas } = useVip();
  const d = alertas.datos;
  if (!d) {
    return alertas.error ? <p className="text-sm text-red-700 dark:text-red-400">{alertas.error}</p>
      : <p role="status" className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden />{t("clientesVip.etapa6.trayendo")}</p>;
  }
  if (d.calculo.estado === "fallo") return <p className="text-sm text-red-700 dark:text-red-400">{t(`${K}.fallo`)}</p>;
  return <p className={`text-sm leading-relaxed ${TEXTO_2}`}>{textoServidor(t, d.aca_va ?? "", d.aca_va_clave)}</p>;
}

/** Cómo se calcula cada alerta, qué es la plata y qué tan bien anduvo con los meses que ya pasaron. */
export function ComoSeArman({ t }: { t: Traducir }) {
  const { alertas, idioma } = useVip();
  const p = alertas.datos?.prueba;
  return (
    <div className="space-y-2">
      <p>{t(`${K}.como`)}</p>
      <ul className="list-disc space-y-1 pl-5">
        {TIPOS_DE_ALERTA.map((x) => <li key={x}><strong className="font-semibold">{t(`${K}.tipo.${x}`)}.</strong> {t(`${K}.regla.${x}`)}</li>)}
      </ul>
      <p>{t(`${K}.queEsLaPlata`)}</p>
      {p?.grupos.todos?.pct !== null && p?.grupos.alerta && (
        <p>{t(`${K}.prueba`, {
          desde: mesEn(p.desde, idioma), hasta: mesEn(p.hasta, idioma), alerta: p.grupos.alerta.pct ?? 0, todos: p.grupos.todos?.pct ?? 0,
          detalle: TIPOS_DE_ALERTA.filter((x) => p.grupos[x]?.pct !== null && p.grupos[x]).map((x) => `${t(`${K}.corto.${x}`)} ${p.grupos[x].pct}%`).join(", ") })}</p>
      )}
    </div>
  );
}

/** Dónde se pierde más: las categorías o las sucursales, de la que más plata pierde a la que menos. */
function DondeSePierde({ titulo, filas, prefijo }: { titulo: string; filas: FilaQuePierde[]; prefijo: "cat:" | "suc:" }) {
  const { t, verAlerta } = useVip();
  const primeras = filas.slice(0, 6);
  if (!primeras.length) return null;
  const tope = Math.max(1, ...primeras.map((f) => f.plata ?? 0));
  return (
    <section className={`${CAJA} min-w-0 p-5`} aria-label={titulo}>
      <h3 className={`text-sm font-semibold ${TINTA}`}>{titulo}</h3>
      <ul className="mt-3 space-y-1">
        {primeras.map((f) => (
          <li key={f.nombre} {...matiz(prefijo === "cat:" ? "violeta" : "naranja")}>
            <button type="button" onClick={() => verAlerta(prefijo + f.nombre)} title={t(`${K}.verClientes`, { n: numero(f.clientes) })}
                    className="group block w-full rounded-lg px-2 py-1.5 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:hover:bg-slate-800/50">
              <span className="flex items-baseline justify-between gap-3 text-sm">
                <span className={`min-w-0 truncate ${TINTA}`}>{prefijo === "cat:" ? enTitulo(f.nombre) : f.nombre}</span>
                <span className={`shrink-0 font-semibold tabular-nums ${TINTA}`}>{plataDe(f)}</span>
              </span>
              <span aria-hidden className="mt-1 block h-1.5 rounded-full bg-slate-100 dark:bg-slate-800">
                <span className="block h-full rounded-full bg-[color:var(--m-marca)]" style={{ width: `${Math.max(2, (100 * (f.plata ?? 0)) / tope)}%` }} />
              </span>
              <span className={`mt-0.5 block text-xs ${NOTA}`}>{f.de ? t(`${K}.clientesDe`, { n: numero(f.clientes), de: numero(f.de) }) : t(`${K}.nClientes`, { n: numero(f.clientes) })}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Cómo viene la cantidad de clientes en alerta, mes a mes (una barra por mes guardado). */
function MesAMes() {
  const { t, idioma, alertas, setMes } = useVip();
  const h = (alertas.datos?.historia ?? []).slice(-12);
  if (h.length < 3) return null;
  const tope = Math.max(...h.map((m) => m.alerta.clientes), 1);
  return (
    <section className={`${CAJA} min-w-0 p-5`} aria-label={t(`${K}.mesAMes`)}>
      <h3 className={`text-sm font-semibold ${TINTA}`}>{t(`${K}.mesAMes`)}</h3>
      <ul className="mt-3 flex h-40 items-end gap-1.5">
        {h.map((m) => {
          const este = m.mes === alertas.datos?.mes;
          return (
            <li key={m.mes} {...matiz("rojo")} className="flex h-full min-w-0 flex-1 flex-col justify-end">
              <button type="button" onClick={() => setMes(m.mes === alertas.datos?.ultimo ? null : m.mes)} aria-pressed={este}
                      title={`${mesEn(m.mes, idioma)}: ${t(`${K}.nClientes`, { n: numero(m.alerta.clientes) })} · ${plataDe(m.alerta)}`}
                      className="flex h-full w-full flex-col items-center justify-end gap-1 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6]">
                <span className={`text-[11px] tabular-nums ${este ? `font-semibold ${TINTA}` : NOTA}`}>{numero(m.alerta.clientes)}</span>
                <span aria-hidden className={`w-full rounded-t bg-[color:var(--m-marca)] ${este ? "" : "opacity-40"}`} style={{ height: `${Math.max(3, (70 * m.alerta.clientes) / tope)}%` }} />
                <span className={`max-w-full truncate text-[10px] ${NOTA}`}>{mesEn(m.mes, idioma).slice(0, 3)}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

/** Lo grande: cuántos en alerta y cuánta plata, qué cambió contra el mes anterior y dónde se pierde más. Va arriba de
 *  los grupos para accionar. */
export function PanoramaDeAlertas() {
  const { t: t0, idioma, alertas, verAlerta } = useVip();
  const t = t0;
  const d = alertas.datos;
  const x = d?.totales;
  const m = x?.movimiento;
  return (
    <section aria-labelledby="alertas-titulo" className="space-y-3">
      <EncabezadoDeSeccion id="alertas-titulo" titulo={d?.mes ? t(`${K}.tituloDe`, { mes: mesEn(d.mes, idioma) }) : t(`${K}.titulo`)}
                           sub={<ComoSeArman t={t} />} etiquetaDeAyuda={t(`${K}.comoSeCalcula`)} derecha={<DatosHasta />} />
      {!x ? <div className={`${CAJA} p-5`}><SinAlertas /></div> : (
        <>
          <div className={`grid gap-3 sm:grid-cols-2 ${m ? "lg:grid-cols-5" : ""}`}>
            <Indicador acento="rojo" etiqueta={t(`${K}.enAlerta`)} valor={numero(x.alerta.clientes)} onClick={() => verAlerta("todas")}
                       contexto={t(`${K}.deTantos`, { de: numero(x.clientes), pct: numero((100 * x.alerta.clientes) / Math.max(1, x.clientes), 1) })} />
            <Indicador acento="naranja" etiqueta={t(`${K}.dejanDeGastar`)} valor={plataDe(x.alerta)} contexto={t(`${K}.porMesEstimado`)} derecha={<Estimacion />} />
            {m && <>
              <Indicador acento="ambar" etiqueta={t(`${K}.entraron`)} valor={numero(m.entraron.clientes)} contexto={t(`${K}.plataPorMes`, { plata: plataDe(m.entraron) })} onClick={() => verAlerta("entraron")} />
              <Indicador acento="gris" etiqueta={t(`${K}.salieron`)} valor={numero(m.salieron.clientes)} contexto={t(`${K}.contraElMesAnterior`)} onClick={() => verAlerta("salieron")} />
              <Indicador acento="verde" etiqueta={t(`${K}.volvieron`)} valor={numero(m.recuperados.clientes)} contexto={t(`${K}.volvieronNota`, { plata: plataDe(m.recuperados) })} onClick={() => verAlerta("recuperados")} />
            </>}
          </div>
          <p className={`text-xs ${NOTA}`}>{t(`${K}.sigueSiendoVip`)}{d?.no_vinieron?.length ? ` ${t(`${K}.noVinieron`, { lista: d.no_vinieron.map(enTitulo).join(", ") })}` : ""}</p>
        </>
      )}
    </section>
  );
}

/** Dónde se pierde y cómo viene mes a mes: debajo de los grupos. */
export function DetalleDeAlertas() {
  const { t, alertas } = useVip();
  const d = alertas.datos;
  if (!d?.totales || !(d.categorias?.length || d.sucursales?.length || (d.historia?.length ?? 0) >= 3)) return null;
  return (
    <section aria-labelledby="alertas-donde" className="space-y-3">
      <EncabezadoDeSeccion id="alertas-donde" titulo={t(`${K}.dondeSePierde`)} derecha={<Estimacion />} sub={t(`${K}.dondeSePierdeNota`)} />
      <div className="grid gap-3 lg:grid-cols-3">
        {!!d.categorias?.length && <DondeSePierde titulo={t(`${K}.categorias`)} filas={d.categorias} prefijo="cat:" />}
        {!!d.sucursales?.length && <DondeSePierde titulo={t(`${K}.sucursales`)} filas={d.sucursales} prefijo="suc:" />}
        <MesAMes />
      </div>
    </section>
  );
}

/** El estado de un cliente en una fila de la lista: su chip y, si está en alerta, el motivo. */
export function EstadoYMotivo({ a, conMotivo = true }: { a: AlertaDeLaFila | null | undefined; conMotivo?: boolean }) {
  const { t, idioma } = useVip();
  if (!a) return <span className={NOTA}>—</span>;
  const tipo = a.tipos[0];
  const mas = a.tipos.length - 1;
  return (
    <span className="block min-w-0">
      <Chip m={tipo ? MATIZ_DE_LA_ALERTA[tipo] : MATIZ_DEL_CLIENTE[a.estado]}>
        {tipo ? t(`${K}.corto.${tipo}`) : t(`${K}.estado.${a.estado}`)}{mas > 0 ? ` +${mas}` : ""}
      </Chip>
      {conMotivo && tipo && <span className={`mt-0.5 block max-w-md whitespace-normal text-xs leading-snug ${TEXTO_2}`}>{motivoEn(t, idioma, tipo, a.datos, a.motivo)}</span>}
    </span>
  );
}

const PRIMEROS = 9;

/** A quién llamar primero: los que más plata dejan de gastar, cada uno con su motivo. Tocar uno abre su ficha. */
export function AQuienLlamar() {
  const { t, idioma, mes, filtro, claveA, hay, alertas, version, setFicha, verAlerta } = useVip();
  const d = alertas.datos;
  const hayAlertas = !!d?.totales?.alerta.clientes;
  const clave = `${mes ?? ""}|${version}|${claveA}|${alertas.vuelta}`;
  const [r, setR] = useState<{ clave: string; filas: ClienteVip[]; error: string | null } | null>(null);
  useEffect(() => {
    if (!hayAlertas) return;
    let vigente = true;
    const pedir = setTimeout(() => clientesVipApi.clientes({ alerta: "todas", orden: "alerta", mes: mes ?? undefined, por_pagina: 10 }, hay ? filtro : null)
      .then(({ data }) => { if (vigente) setR({ clave, filas: data.filas, error: null }); })
      .catch((e) => { if (vigente) setR({ clave, filas: [], error: extractErrorDetail(e, "No se pudo traer la lista de clientes.") }); }), 0);
    return () => { vigente = false; clearTimeout(pedir); };
    // El filtro entra por su clave.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, hayAlertas]);
  if (!d?.totales) return <div className={`${CAJA} p-5`}><SinAlertas /></div>;
  if (!hayAlertas) return <p className={`${CAJA} p-5 text-sm ${TEXTO_2}`}>{t(`${K}.nadie`)}</p>;
  if (r?.error) return <p className="text-sm text-red-700 dark:text-red-400">{r.error}</p>;
  if (!r) return <div className="flex justify-center py-8"><Loader2 className="animate-spin text-slate-400" size={20} /></div>;
  return (
    <div className={r.clave === clave ? "" : "opacity-60"}>
      <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {r.filas.slice(0, PRIMEROS).map((c, i) => {
          const a = c.alerta;
          const tipo = a?.tipos[0];
          if (!a || !tipo) return null;
          return (
            <li key={c.id_cliente} className="min-w-0">
              <button type="button" onClick={() => setFicha(c.id_cliente)} {...matiz(MATIZ_DE_LA_ALERTA[tipo])}
                      aria-label={t("clientesVip.herramientas.clientes.abrirFicha", { id: c.id_cliente })}
                      className={`${TARJETA} relative flex h-full w-full min-w-0 flex-col overflow-hidden py-3 pl-4 pr-3 text-left transition-shadow hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] motion-reduce:transition-none`}>
                <span aria-hidden className="absolute inset-y-0 left-0 w-1 bg-[color:var(--m-marca)]" />
                <span className="flex items-center justify-between gap-2">
                  <span className={`text-sm font-semibold tabular-nums ${TINTA}`}><span className={`mr-1.5 text-xs font-medium ${NOTA}`}>{i + 1}.</span>{c.id_cliente}</span>
                  <Chip m={MATIZ_DE_LA_ALERTA[tipo]}>{t(`${K}.corto.${tipo}`)}{a.tipos.length > 1 ? ` +${a.tipos.length - 1}` : ""}</Chip>
                </span>
                <span className={`mt-2 block text-xl font-semibold leading-none ${TINTA}`}>{pesos(a.plata ?? 0)}</span>
                <span className={`mt-1 block text-xs ${NOTA}`}>{t(`${K}.menosPorMes`)}{c.sucursal ? ` · ${c.sucursal}` : ""}</span>
                <span className={`mt-2 block text-sm leading-snug ${TEXTO_2}`}>{motivoEn(t, idioma, tipo, a.datos, a.motivo)}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <button type="button" onClick={() => verAlerta("todas")}
              className="mt-3 inline-flex min-h-[44px] items-center gap-1.5 text-sm font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee] md:min-h-0">
        {t(`${K}.verTodos`, { n: numero(d.totales.alerta.clientes) })} <ArrowRight size={14} aria-hidden />
      </button>
    </div>
  );
}
