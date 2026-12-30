"use client";
// La lista de clientes VIP (filtro por segmento, búsqueda, orden y mes). Con un mes (pedido #7, 15/12/2026: «ver los
// datos de enero nomás»), solo los que compraron ese mes y lo que compraron.
//
// Un solo estado por cliente, con su motivo (30/12/2026): cada uno contra su propia historia. Reemplaza al segmento y al
// puntaje de riesgo de 0 a 100, que decían dos cosas distintas del mismo cliente y ninguna decía por qué. Arriba se
// puede elegir una alerta (o llegar acá tocando un número de «¿Qué podemos hacer?»); el orden de entrada es el de a
// quién llamar primero: el que más plata deja de gastar. La ficha está en FichaVip.tsx.
//
// Etapa 3 (21/12/2026): la lista sigue al filtro general de arriba (sucursal principal, canal, estado, quintil de gasto
// y tipo) y cada cliente muestra su quintil de gasto y su canal principal (Carolina). Se leen del perfil que arma el
// trabajo: no se recalculan acá.
//
// Las herramientas (22/12/2026): la lista es la herramienta Clientes. La búsqueda, el orden, la página y las respuestas
// viven en el proveedor (ProveedorVip): al ir a otra herramienta y volver se ve lo mismo sin pedir de nuevo, y
// Valentina deja ahí lo que pidió. La ficha va en el marco común de las ventanas (components/ui/Ventana.tsx).
import { useEffect, useState, type MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { Search, X } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { mesCorto, mesLargo, numero, plata, variacion, QUE_ES, type PerfilDelCliente } from "@/lib/clientes-vip/tipos";
import { ESTADOS, claveDelFiltro, esVacio, textoDelGrupo, type Filtro } from "@/lib/clientes-vip/filtro";
import { TIPOS_DE_ALERTA, nombreDeLoElegido, pesos } from "@/lib/clientes-vip/alertas";
import { claveDeLaLista } from "@/lib/clientes-vip/herramientas";
import { DatosHasta, EstadoYMotivo } from "./Alertas";
import { CAJA, Cambio, TITULO } from "./Piezas";
import { useVip, type RespuestaDeLista } from "./ProveedorVip";

const K = "clientesVip.alertas";
const ORDENES = ["alerta", "caida", "venta", "esperada", "cliente"] as const;
/** Lo que se puede elegir arriba de la lista; tocar una categoría o una sucursal agrega la suya. */
const ALERTAS = ["todas", ...TIPOS_DE_ALERTA, "entraron", "salieron", "recuperados", "est:su_pausa"];

/** El número de cliente es un botón: con el teclado se abre la ficha y, al cerrarla, el foco vuelve acá (la fila sola no
 *  recibía el foco: con Escape quedaba en el body, prueba del 22/12/2026). */
function NumeroDeCliente({ id, onAbrir }: { id: number; onAbrir: (id: number) => void }) {
  const { t } = useTranslation();
  return (
    <button type="button" data-ficha onClick={(e) => { e.stopPropagation(); onAbrir(id); }}
            aria-label={t("clientesVip.herramientas.clientes.abrirFicha", { id })}
            className="-mx-1 rounded px-1 text-left font-medium tabular-nums underline-offset-2 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]">
      {id}
    </button>
  );
}

/** Tocar la fila abre la ficha como si se tocara su número: el foco pasa a ese botón y vuelve ahí al cerrar. */
function abrirDesdeLaFila(e: MouseEvent<HTMLTableRowElement>, id: number, onAbrir: (id: number) => void) {
  e.currentTarget.querySelector<HTMLButtonElement>("button[data-ficha]")?.focus({ preventScroll: true });
  onAbrir(id);
}

/** «Q5» y el canal, chiquitos (debajo del número de cliente en el celular). */
function QuintilYCanal({ p }: { p: PerfilDelCliente | null | undefined }) {
  if (!p) return <>—</>;
  return <>{p.quintil ? `Q${p.quintil}` : "—"} · {p.canal ?? "—"}</>;
}

export default function ListaClientes({ filtro, onSacarFiltro, mes = null, onAbrir }: {
  /** El filtro general (etapa 3): la lista es solo de ese grupo. */
  filtro: Filtro; onSacarFiltro?: () => void
  /** El mes elegido arriba (AAAA-MM), o null: todos. */
  mes?: string | null
  /** Abre la ficha de un cliente (la ventana la pone el marco). */
  onAbrir: (id: number) => void
}) {
  const { t, lista, setLista, paginas: guardadas, guardarPagina, version, alertas, sucursalesDelMes } = useVip();
  const { buscar, alerta } = lista;
  // Lo de antes («riesgo») o lo que no existe: el orden de entrada.
  const orden = (ORDENES as readonly string[]).includes(lista.orden) ? lista.orden : "alerta";
  const [q, setQ] = useState(buscar);
  const clave = claveDelFiltro(filtro);
  // La página vale para un filtro: si cambia el filtro, se vuelve a la 1.
  const filtros = `${clave}|${buscar}|${orden}|${mes ?? ""}|${alerta ?? ""}`;
  const pagina = lista.pag.filtros === filtros ? lista.pag.n : 1;
  const setPagina = (n: number) => setLista((antes) => ({ ...antes, pag: { filtros, n } }));
  const setOrden = (o: string) => setLista((antes) => ({ ...antes, orden: o }));
  const setAlerta = (a: string | null) => setLista((antes) => ({ ...antes, alerta: a }));
  const pedido = claveDeLaLista({ filtro: clave, buscar, orden, mes, pagina, version, alerta, vuelta: alertas.vuelta });
  const guardada = guardadas.get(pedido);
  // Mientras llega otra página (u otro filtro), la de antes queda a la vista, más tenue (se guarda al leerla, durante
  // el render: el patrón de React para lo que sale de otra cosa).
  const [ultima, setUltima] = useState<RespuestaDeLista | null>(null);
  if (guardada && guardada !== ultima) setUltima(guardada);
  const r = guardada ?? ultima;
  const datos = r?.datos ?? null;
  const error = r?.error ?? null;
  const cargando = !guardada;

  // Lo que dejó Valentina (o la búsqueda de otra vez): el campo muestra lo que se busca.
  const [buscado, setBuscado] = useState(buscar);
  if (buscado !== buscar) { setBuscado(buscar); if (q.trim() !== buscar) setQ(buscar); }
  useEffect(() => {
    const t = setTimeout(() => { if (q.trim() !== buscar) setLista((antes) => ({ ...antes, buscar: q.trim() })); }, 300);
    return () => clearTimeout(t);
  }, [q, buscar, setLista]);
  useEffect(() => {
    // Ya guardada (y sin error): no se pide de nuevo.
    if (guardada && !guardada.error) return;
    let vigente = true;
    const conFiltro = !esVacio(filtro);
    // Un instante después, como en el proveedor: si el filtro cambia otra vez en el mismo paso, el del medio no sale.
    const pedir = setTimeout(() => clientesVipApi.clientes({ q: buscar || undefined, orden, mes: mes ?? undefined, pagina, alerta: alerta ?? undefined }, conFiltro ? filtro : null)
      .then(({ data }) => {
        // Un servidor de antes no conoce el filtro y manda a todos: no se muestran como si fueran del grupo.
        if (conFiltro && !data.filtro) {
          guardarPagina(pedido, { datos: null, error: "El filtro todavía no está en el servidor (se está publicando): probá en unos minutos o sacá el filtro." });
          return;
        }
        guardarPagina(pedido, { datos: data, error: null });
      })
      .catch((e) => { if (vigente) guardarPagina(pedido, { datos: null, error: extractErrorDetail(e, "No se pudo traer la lista de clientes.") }); }), 0);
    return () => { vigente = false; clearTimeout(pedir); };
    // El filtro entra por su clave (va en `pedido`); lo guardado se mira al abrir y al cambiar el pedido.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pedido]);

  const paginas = datos ? Math.max(1, Math.ceil(datos.total / datos.por_pagina)) : 1;
  const abrir = (e: MouseEvent<HTMLTableRowElement>, id: number) => abrirDesdeLaFila(e, id, onAbrir);
  const info = !cargando ? datos?.filtro ?? null : null;
  // Solo el estado (tocar un estado en Microsegmentos): qué quiere decir, como antes con el segmento.
  const queEs = filtro.estado && Object.entries(filtro).every(([k, v]) => k === "estado" || v === null)
    ? QUE_ES[ESTADOS[filtro.estado] as keyof typeof QUE_ES] ?? null : null;

  return (
    <div className={`${CAJA} p-5`}>
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="min-w-0">
          <h2 className={TITULO}>
            {alerta ? nombreDeLoElegido(t, alerta) : mes ? `Clientes que compraron en ${mesLargo(mes)}` : "Clientes"}{" "}
            {info ? <span className="font-normal text-slate-500">· {textoDelGrupo(t, info, sucursalesDelMes)}</span> : null}
          </h2>
          <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-slate-500 dark:text-slate-400">
            {(mes || alerta) && datos && !cargando && <span>{t(`${K}.nClientes`, { n: numero(datos.total) })}</span>}
            <DatosHasta />
            {alerta && (
              <button type="button" onClick={() => setAlerta(null)} className="inline-flex min-h-[44px] items-center gap-1 underline md:min-h-0">
                <X size={12} aria-hidden /> {t(`${K}.sacar`)}
              </button>
            )}
          </p>
          {info && (
            <p className="text-xs text-slate-500 mt-0.5">
              {queEs ? `${queEs}. ` : ""}{info.sobre}.{info.aviso ? ` ${info.aviso}` : ""}
              {onSacarFiltro && <> · <button className="underline" onClick={onSacarFiltro}>ver todos</button></>}
            </p>
          )}
        </div>
        <div className="flex gap-2 flex-wrap">
          <label className="relative">
            <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Número, sucursal o categoría"
                   className="min-h-[44px] w-56 max-w-full rounded-lg border border-slate-300 bg-white py-1.5 pl-8 pr-3 text-sm dark:border-slate-600 dark:bg-slate-900 md:min-h-[36px]" />
          </label>
          <select value={alerta ?? ""} onChange={(e) => setAlerta(e.target.value || null)} aria-label={t(`${K}.elegirAlerta`)}
                  className="min-h-[44px] max-w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900 md:min-h-[36px]">
            <option value="">{t(`${K}.todosLosClientes`)}</option>
            {[...ALERTAS, ...(alerta && !ALERTAS.includes(alerta) ? [alerta] : [])].map((a) => <option key={a} value={a}>{nombreDeLoElegido(t, a)}</option>)}
          </select>
          <select value={orden} onChange={(e) => setOrden(e.target.value)} aria-label="Ordenar"
                  className="min-h-[44px] max-w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-600 dark:bg-slate-900 md:min-h-[36px]">
            {ORDENES.map((o) => <option key={o} value={o}>{mes && !alerta && o === "venta" ? t(`${K}.orden.ventaDelMes`, { mes: mesCorto(mes) }) : t(`${K}.orden.${o}`)}</option>)}
          </select>
        </div>
      </div>

      {error && <p className="mt-4 text-sm text-red-700 dark:text-red-400">{error}</p>}

      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            {mes && !alerta ? (
            <tr className="text-left text-xs text-slate-400">
              <th className="py-2 font-normal">Cliente</th>
              <th className="py-2 font-normal">{t(`${K}.comoEsta`)}</th>
              <th className="py-2 font-normal hidden sm:table-cell" title="Quintil de gasto de 12 meses: Q5 es el 20% que más gasta">Quintil</th>
              <th className="py-2 font-normal hidden sm:table-cell">Canal</th>
              <th className="py-2 font-normal text-right">Compró en {mesCorto(mes)}</th>
              <th className="py-2 font-normal text-right">Margen</th>
              <th className="py-2 font-normal text-right">Compras</th>
              <th className="py-2 font-normal text-right hidden md:table-cell">Días</th>
              <th className="py-2 font-normal hidden lg:table-cell">Sucursal</th>
            </tr>
            ) : (
            <tr className="text-left text-xs text-slate-400">
              <th className="py-2 font-normal">Cliente</th>
              <th className="py-2 font-normal">{t(`${K}.comoEsta`)}</th>
              <th className="py-2 font-normal hidden sm:table-cell" title="Quintil de gasto de 12 meses: Q5 es el 20% que más gasta">Quintil</th>
              <th className="py-2 font-normal hidden sm:table-cell">Canal</th>
              <th className="py-2 pr-3 font-normal text-right">{t(`${K}.menosPorMes`)}</th>
              <th className="py-2 font-normal text-right">12 meses</th>
              <th className="py-2 font-normal text-right">Últimos 3 vs antes</th>
              <th className="py-2 font-normal text-right hidden md:table-cell">Esperado próximo mes</th>
              <th className="py-2 font-normal hidden lg:table-cell pl-4">Compra más</th>
              <th className="py-2 font-normal hidden lg:table-cell">Sucursal</th>
            </tr>
            )}
          </thead>
          <tbody className={`divide-y divide-slate-200 dark:divide-slate-700/80 ${cargando ? "opacity-60" : ""}`}>
            {datos?.filas.map((c) => c.mes ? (
              <tr key={c.id_cliente} onClick={(e) => abrir(e, c.id_cliente)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td className="py-2 pr-3 tabular-nums font-medium text-slate-800 dark:text-slate-200">
                  <NumeroDeCliente id={c.id_cliente} onAbrir={onAbrir} />
                  <span className="block whitespace-nowrap text-[11px] font-normal text-slate-500 sm:hidden"><QuintilYCanal p={c.perfil} /></span>
                </td>
                <td className="py-2 pr-3"><EstadoYMotivo a={c.alerta} /></td>
                <td className="py-2 pr-3 tabular-nums text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.quintil ? `Q${c.perfil.quintil}` : "—"}</td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.canal ?? "—"}</td>
                <td className="py-2 text-right whitespace-nowrap tabular-nums text-slate-700 dark:text-slate-300">{plata(c.mes.venta)}</td>
                <td className="py-2 text-right tabular-nums text-slate-500">{c.mes.venta ? `${numero((100 * c.mes.margen) / c.mes.venta, 1)}%` : "—"}</td>
                <td className="py-2 text-right tabular-nums text-slate-600 dark:text-slate-300">{numero(c.mes.tickets)}</td>
                <td className="py-2 text-right tabular-nums text-slate-500 hidden md:table-cell">{numero(c.mes.dias)}</td>
                <td className="py-2 text-slate-500 hidden lg:table-cell">{c.mes.sucursal ?? c.sucursal ?? "—"}</td>
              </tr>
            ) : (
              <tr key={c.id_cliente} onClick={(e) => abrir(e, c.id_cliente)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td className="py-2 pr-3 tabular-nums font-medium text-slate-800 dark:text-slate-200">
                  <NumeroDeCliente id={c.id_cliente} onAbrir={onAbrir} />
                  <span className="block whitespace-nowrap text-[11px] font-normal text-slate-500 sm:hidden"><QuintilYCanal p={c.perfil} /></span>
                </td>
                <td className="py-2 pr-3"><EstadoYMotivo a={c.alerta} /></td>
                <td className="py-2 pr-3 tabular-nums text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.quintil ? `Q${c.perfil.quintil}` : "—"}</td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.canal ?? "—"}</td>
                <td className="py-2 pr-3 text-right whitespace-nowrap font-medium tabular-nums text-slate-900 dark:text-slate-50">{c.alerta?.plata ? pesos(c.alerta.plata) : "—"}</td>
                <td className="py-2 text-right whitespace-nowrap tabular-nums text-slate-700 dark:text-slate-300">{plata(c.venta_12m)}</td>
                <td className="py-2 text-right whitespace-nowrap">
                  <span className="tabular-nums text-slate-600 dark:text-slate-300">{plata(c.venta_3m)}</span>{" "}
                  <Cambio v={variacion(c.venta_3m, c.venta_3m_antes)} />
                </td>
                <td className="py-2 text-right whitespace-nowrap tabular-nums text-slate-600 dark:text-slate-300 hidden md:table-cell">{plata(c.venta_esperada)}</td>
                <td className="py-2 pl-4 text-slate-500 hidden lg:table-cell">{c.categoria ?? "—"}</td>
                <td className="py-2 text-slate-500 hidden lg:table-cell">{c.sucursal ?? "—"}</td>
              </tr>
            ))}
            {datos && !datos.filas.length && (
              <tr><td colSpan={10} className="py-6 text-center text-slate-500">{alerta ? t(`${K}.nadieConEso`) : mes ? `Nadie con ese filtro compró en ${mesLargo(mes)}.` : "Ningún cliente con ese filtro."}</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {datos && datos.total > datos.por_pagina && (
        <div className="mt-3 flex items-center justify-between text-sm text-slate-600 dark:text-slate-300">
          <span>{numero(datos.total)} clientes</span>
          <div className="flex items-center gap-2">
            <button disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)} className="min-h-[44px] rounded-md border border-slate-300 bg-white px-3 py-1 text-sm font-medium text-slate-700 disabled:opacity-40 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 md:min-h-[32px]">Anterior</button>
            <span>{pagina} de {paginas}</span>
            <button disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)} className="min-h-[44px] rounded-md border border-slate-300 bg-white px-3 py-1 text-sm font-medium text-slate-700 disabled:opacity-40 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 md:min-h-[32px]">Siguiente</button>
          </div>
        </div>
      )}
    </div>
  );
}
