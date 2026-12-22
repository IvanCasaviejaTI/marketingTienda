"use client";
// La lista de clientes VIP (filtro por segmento, búsqueda, orden y mes) y la
// ficha de cada uno, mes a mes. Con un mes (pedido #7, 15/12/2026: «ver los
// datos de enero nomás»), solo los que compraron ese mes y lo que compraron.
// La ficha explica en una línea qué mide cada riesgo y los lee juntos
// (Carolina, 20/12/2026: un cliente «En riesgo» con 53/100 y 5% de
// probabilidad de abandono no se entendía).
//
// Etapa 3 (21/12/2026): la lista sigue al filtro general de arriba (sucursal
// principal, canal, estado, quintil de gasto y tipo) y cada cliente muestra su
// quintil de gasto y su canal principal, en la lista y en la ficha (Carolina).
// Se leen del perfil que arma el trabajo: no se recalculan acá.
//
// Etapa 4 (22/12/2026): la ficha dice en qué acciones de Fidelidad estuvo el cliente y de qué lado (recibió o
// control), en vez del «Acá va» del registro de acciones.
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Loader2, Search, X } from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis } from "recharts";
import { clientesVipApi } from "@/lib/api";
import { CAPA_DE_UNA_VENTANA } from "@/lib/chat/conversacion";
import { extractErrorDetail } from "@/lib/errors";
import type { ClienteVip, LoQueVeValentina, MesDeCliente, PerfilDelCliente } from "@/lib/clientes-vip/tipos";
import { QUE_MIDE_EL_ESTADO, QUE_MIDE_LA_PROBABILIDAD, lecturaDelRiesgo } from "@/lib/clientes-vip/gestion";
import { QUE_ES, mesCorto, mesLargo, mesesEntre, numero, plata, variacion } from "@/lib/clientes-vip/tipos";
import {
  ESTADOS, canalDeLaFicha, claveDelFiltro, esVacio, quintilEnPalabras, type Filtro, type InfoDelFiltro,
} from "@/lib/clientes-vip/filtro";
import { fechaCorta, type AccionDelCliente } from "@/lib/clientes-vip/acciones";
import type { Traducir } from "@/lib/clientes-vip/filtro";
import { AcaVaEnLinea, Estimacion } from "./Gestion";
import { CAJA, Cambio, PuntoSegmento, TITULO } from "./Piezas";

// El «riesgo» de la lista es el puntaje de la plataforma (0 a 100), no una probabilidad: se llama igual que en la
// ficha y en el glosario (revisión del 21/12/2026).
const ORDENES = [
  { clave: "riesgo", nombre: "Mayor puntaje de riesgo primero" },
  { clave: "caida", nombre: "Los que más bajaron" },
  { clave: "venta", nombre: "Los que más compran" },
  { clave: "esperada", nombre: "Los que más van a comprar" },
  { clave: "cliente", nombre: "Número de cliente" },
];

function Riesgo({ v }: { v: number }) {
  const color = v >= 70 ? "bg-red-600" : v >= 40 ? "bg-amber-500" : "bg-slate-300 dark:bg-slate-600";
  return (
    <span className="inline-flex items-center gap-2" title={`Puntaje de riesgo: ${v} de 100 (no es una probabilidad)`}>
      <span className="w-14 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
        <span className={`block h-full ${color}`} style={{ width: `${v}%` }} />
      </span>
      <span className="text-xs tabular-nums text-slate-500 w-6">{v}</span>
    </span>
  );
}

/** «Q5» y el canal, chiquitos (debajo del número de cliente en el celular). */
function QuintilYCanal({ p }: { p: PerfilDelCliente | null | undefined }) {
  if (!p) return <>—</>;
  return <>{p.quintil ? `Q${p.quintil}` : "—"} · {p.canal ?? "—"}</>;
}

export default function ListaClientes({ filtro, onSacarFiltro, ultimoMes, inicial, mes = null, queMideElRiesgo }: {
  /** El filtro general de arriba (etapa 3): la lista es solo de ese grupo. */
  filtro: Filtro; onSacarFiltro?: () => void; ultimoMes: string
  /** Qué mide el puntaje de riesgo, como lo dice el servidor (para la ficha). */
  queMideElRiesgo?: string
  /** Lo que dejó Valentina a la vista (la página la vuelve a armar con esto: ver ValentinaEnClientesVip). */
  inicial?: { buscar: string; orden: string }
  /** El mes elegido arriba (AAAA-MM), o null: todos. */
  mes?: string | null
}) {
  const [q, setQ] = useState(inicial?.buscar ?? "");
  const [buscar, setBuscar] = useState(inicial?.buscar ?? "");
  const [orden, setOrden] = useState(inicial?.orden ?? "riesgo");
  const clave = claveDelFiltro(filtro);
  // La página vale para un filtro: si cambia el filtro, se vuelve a la 1.
  const filtros = `${clave}|${buscar}|${orden}|${mes ?? ""}`;
  const [pag, setPag] = useState({ filtros, n: 1 });
  const pagina = pag.filtros === filtros ? pag.n : 1;
  const setPagina = (n: number) => setPag({ filtros, n });
  const pedido = `${filtros}|${pagina}`;
  const [datos, setDatos] = useState<{ total: number; por_pagina: number; filas: ClienteVip[]; filtro?: InfoDelFiltro | null } | null>(null);
  const [listo, setListo] = useState<string | null>(null);
  const cargando = listo !== pedido;
  const [error, setError] = useState<string | null>(null);
  const [abierto, setAbierto] = useState<number | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setBuscar(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    let vigente = true;
    const conFiltro = !esVacio(filtro);
    clientesVipApi.clientes({ q: buscar || undefined, orden, mes: mes ?? undefined, pagina }, conFiltro ? filtro : null)
      .then(({ data }) => {
        if (!vigente) return;
        // Un servidor de antes no conoce el filtro y manda a todos: no se muestran como si fueran del grupo.
        if (conFiltro && !data.filtro) {
          setDatos(null);
          setError("El filtro todavía no está en el servidor (se está publicando): probá en unos minutos o sacá el filtro.");
          return;
        }
        setDatos(data);
        setError(null);
      })
      .catch((e) => { if (vigente) setError(extractErrorDetail(e, "No se pudo traer la lista de clientes.")); })
      .finally(() => { if (vigente) setListo(pedido); });
    return () => { vigente = false; };
    // El filtro entra por su clave (va en `pedido`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [buscar, orden, mes, pagina, pedido]);

  const paginas = datos ? Math.max(1, Math.ceil(datos.total / datos.por_pagina)) : 1;
  const info = !cargando ? datos?.filtro ?? null : null;
  // Solo el estado (tocar un estado en Microsegmentos): qué quiere decir, como antes con el segmento.
  const queEs = filtro.estado && Object.entries(filtro).every(([k, v]) => k === "estado" || v === null)
    ? QUE_ES[ESTADOS[filtro.estado] as keyof typeof QUE_ES] ?? null : null;

  return (
    <div className={`${CAJA} p-5`}>
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="min-w-0">
          <h2 className={TITULO}>
            {mes ? `Clientes que compraron en ${mesLargo(mes)}` : "Clientes"}{" "}
            {info ? <span className="font-normal text-slate-500">· {info.texto}</span> : null}
          </h2>
          {mes && datos && !cargando && <p className="text-xs text-slate-500 mt-0.5">{numero(datos.total)} {datos.total === 1 ? "cliente" : "clientes"} · el segmento y el puntaje de riesgo son los de hoy</p>}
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
                   className="pl-8 pr-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent text-sm w-56" />
          </label>
          <select value={orden} onChange={(e) => setOrden(e.target.value)} aria-label="Ordenar"
                  className="px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent text-sm">
            {ORDENES.map((o) => <option key={o.clave} value={o.clave}>{mes && o.clave === "venta" ? `Los que más compraron en ${mesCorto(mes)}` : o.nombre}</option>)}
          </select>
        </div>
      </div>

      {error && <p className="mt-4 text-sm text-red-700 dark:text-red-400">{error}</p>}

      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            {mes ? (
            <tr className="text-left text-xs text-slate-400">
              <th className="py-2 font-normal">Cliente</th>
              <th className="py-2 font-normal">Segmento</th>
              <th className="py-2 font-normal hidden sm:table-cell" title="Quintil de gasto de 12 meses: Q5 es el 20% que más gasta">Quintil</th>
              <th className="py-2 font-normal hidden sm:table-cell">Canal</th>
              <th className="py-2 font-normal text-right">Compró en {mesCorto(mes)}</th>
              <th className="py-2 font-normal text-right">Margen</th>
              <th className="py-2 font-normal text-right">Compras</th>
              <th className="py-2 font-normal text-right hidden md:table-cell">Días</th>
              <th className="py-2 font-normal hidden md:table-cell pl-4">Puntaje de riesgo hoy</th>
              <th className="py-2 font-normal hidden lg:table-cell">Sucursal</th>
            </tr>
            ) : (
            <tr className="text-left text-xs text-slate-400">
              <th className="py-2 font-normal">Cliente</th>
              <th className="py-2 font-normal">Segmento</th>
              <th className="py-2 font-normal hidden sm:table-cell" title="Quintil de gasto de 12 meses: Q5 es el 20% que más gasta">Quintil</th>
              <th className="py-2 font-normal hidden sm:table-cell">Canal</th>
              <th className="py-2 font-normal">Puntaje de riesgo</th>
              <th className="py-2 font-normal text-right">12 meses</th>
              <th className="py-2 font-normal text-right">Últimos 3 vs antes</th>
              <th className="py-2 font-normal text-right hidden md:table-cell">Esperado próximo mes</th>
              <th className="py-2 font-normal hidden lg:table-cell pl-4">Compra más</th>
              <th className="py-2 font-normal hidden lg:table-cell">Sucursal</th>
            </tr>
            )}
          </thead>
          <tbody className={`divide-y divide-slate-100 dark:divide-slate-800 ${cargando ? "opacity-60" : ""}`}>
            {datos?.filas.map((c) => c.mes ? (
              <tr key={c.id_cliente} onClick={() => setAbierto(c.id_cliente)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td className="py-2 pr-3 tabular-nums font-medium text-slate-800 dark:text-slate-200">
                  {c.id_cliente}
                  <span className="block whitespace-nowrap text-[11px] font-normal text-slate-500 sm:hidden"><QuintilYCanal p={c.perfil} /></span>
                </td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300">{c.segmento ? <><PuntoSegmento s={c.segmento} /> {c.segmento}</> : "—"}</td>
                <td className="py-2 pr-3 tabular-nums text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.quintil ? `Q${c.perfil.quintil}` : "—"}</td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.canal ?? "—"}</td>
                <td className="py-2 text-right whitespace-nowrap tabular-nums text-slate-700 dark:text-slate-300">{plata(c.mes.venta)}</td>
                <td className="py-2 text-right tabular-nums text-slate-500">{c.mes.venta ? `${numero((100 * c.mes.margen) / c.mes.venta, 1)}%` : "—"}</td>
                <td className="py-2 text-right tabular-nums text-slate-600 dark:text-slate-300">{numero(c.mes.tickets)}</td>
                <td className="py-2 text-right tabular-nums text-slate-500 hidden md:table-cell">{numero(c.mes.dias)}</td>
                <td className="py-2 pl-4 hidden md:table-cell">{c.riesgo === null || c.riesgo === undefined ? "—" : <Riesgo v={c.riesgo} />}</td>
                <td className="py-2 text-slate-500 hidden lg:table-cell">{c.mes.sucursal ?? c.sucursal ?? "—"}</td>
              </tr>
            ) : (
              <tr key={c.id_cliente} onClick={() => setAbierto(c.id_cliente)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50">
                <td className="py-2 pr-3 tabular-nums font-medium text-slate-800 dark:text-slate-200">
                  {c.id_cliente}
                  <span className="block whitespace-nowrap text-[11px] font-normal text-slate-500 sm:hidden"><QuintilYCanal p={c.perfil} /></span>
                </td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300"><PuntoSegmento s={c.segmento} /> {c.segmento}</td>
                <td className="py-2 pr-3 tabular-nums text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.quintil ? `Q${c.perfil.quintil}` : "—"}</td>
                <td className="py-2 pr-3 whitespace-nowrap text-slate-600 dark:text-slate-300 hidden sm:table-cell">{c.perfil?.canal ?? "—"}</td>
                <td className="py-2 pr-3"><Riesgo v={c.riesgo} /></td>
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
              <tr><td colSpan={10} className="py-6 text-center text-slate-500">{mes ? `Nadie con ese filtro compró en ${mesLargo(mes)}.` : "Ningún cliente con ese filtro."}</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {datos && datos.total > datos.por_pagina && (
        <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
          <span>{numero(datos.total)} clientes</span>
          <div className="flex items-center gap-2">
            <button disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40">Anterior</button>
            <span>{pagina} de {paginas}</span>
            <button disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 disabled:opacity-40">Siguiente</button>
          </div>
        </div>
      )}

      {abierto !== null && <FichaCliente id={abierto} ultimoMes={ultimoMes} queMideElRiesgo={queMideElRiesgo} onCerrar={() => setAbierto(null)} />}
    </div>
  );
}

export function FichaCliente({ id, ultimoMes, onCerrar, queMideElRiesgo }: {
  id: number; ultimoMes: string; onCerrar: () => void; queMideElRiesgo?: string
}) {
  const [datos, setDatos] = useState<{
    cliente: ClienteVip | null; perfil?: PerfilDelCliente | null; valentina: LoQueVeValentina | null; meses: MesDeCliente[]
    acciones?: AccionDelCliente[]
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    clientesVipApi.cliente(id).then(({ data }) => setDatos(data))
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el cliente.")));
  }, [id]);
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") onCerrar(); };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [onCerrar]);

  const c = datos?.cliente;
  const p = datos?.perfil ?? null;
  const ult12 = (datos?.meses ?? []).slice(-12);
  const categorias = new Map<string, number>();
  for (const m of ult12) for (const k of m.categorias) categorias.set(k.nombre, (categorias.get(k.nombre) ?? 0) + k.venta);
  const top = [...categorias.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5);
  // Los meses sin compras van en cero: si no, el gráfico parece terminar en su última compra.
  const porMes = new Map((datos?.meses ?? []).map((m) => [m.mes, m.venta]));
  const serie = datos?.meses.length
    ? mesesEntre(datos.meses[0].mes, ultimoMes).map((mes) => ({ mes, venta: porMes.get(mes) ?? 0 }))
    : [];

  return (
    // Arriba del botón de Valentina (en el celular tapaba el final de la ficha).
    <div className={`fixed inset-0 ${CAPA_DE_UNA_VENTANA} flex items-center justify-center p-4 bg-slate-900/30`} onClick={onCerrar}>
      <div role="dialog" aria-modal="true" aria-label={`Cliente ${id}`} onClick={(e) => e.stopPropagation()}
           className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-lg font-semibold text-slate-900 dark:text-slate-100">Cliente {id}</h3>
            {c && <p className="text-sm text-slate-500 mt-0.5"><PuntoSegmento s={c.segmento} /> {c.segmento} · {QUE_ES[c.segmento]}</p>}
          </div>
          <button onClick={onCerrar} className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Cerrar"><X size={16} /></button>
        </div>
        {error && <p className="mt-4 text-sm text-red-700">{error}</p>}
        {!datos && !error && <div className="py-10 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={20} /></div>}
        {datos && (
          <>
            {c && (
              <dl className="mt-5 grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
                <div><dt className="text-xs text-slate-500">12 meses</dt><dd className="font-medium tabular-nums">{plata(c.venta_12m)}</dd></div>
                <div><dt className="text-xs text-slate-500">Margen</dt><dd className="font-medium tabular-nums">{c.venta_12m ? `${numero((100 * c.margen_12m) / c.venta_12m, 1)}%` : "—"}</dd></div>
                <div><dt className="text-xs text-slate-500">Puntaje de riesgo</dt><dd className="font-medium tabular-nums">{c.riesgo} de 100</dd></div>
                <div>
                  <dt className="text-xs text-slate-500">Esperado próximo mes</dt>
                  <dd className="font-medium tabular-nums">{plata(c.venta_esperada)}</dd>
                  <dd className="mt-0.5"><Estimacion /></dd>
                </div>
                <div><dt className="text-xs text-slate-500">Compras en 12 meses</dt><dd className="font-medium tabular-nums">{numero(c.tickets_12m)}</dd></div>
                <div><dt className="text-xs text-slate-500">Meses con compra</dt><dd className="font-medium tabular-nums">{c.meses_con_compra} de 12</dd></div>
                <div><dt className="text-xs text-slate-500">Última compra</dt><dd className="font-medium">{c.ultimo_mes ? mesLargo(c.ultimo_mes) : "—"}</dd></div>
                {/* Etapa 3 (Carolina): quintil de gasto, canal principal y tipo, del perfil del último mes. */}
                <div>
                  <dt className="text-xs text-slate-500">Quintil de gasto</dt>
                  <dd className="font-medium">{p?.quintil ? quintilEnPalabras(p.quintil) : p ? "Sin compras en 12 meses" : "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500">Canal principal</dt>
                  <dd className="font-medium">
                    {/* Sin el canal en el archivo, «Acá va»; sin compras en 15 meses, eso (antes, «0% online», que se lee como Salón). */}
                    {canalDeLaFicha(p, c.parte_ecommerce)}
                  </dd>
                </div>
                <div><dt className="text-xs text-slate-500">Tipo de cliente</dt><dd className="font-medium">{p?.tipo ?? "—"}</dd></div>
                <div className="col-span-2 sm:col-span-4"><dt className="text-xs text-slate-500">Sucursal principal</dt><dd className="font-medium">{p?.sucursal ?? c.sucursal ?? "—"}</dd></div>
              </dl>
            )}
            {c && p && (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                Quintil, canal, tipo y sucursal principal: como estaba en {mesLargo(p.mes)}, con sus compras de los 12 meses hasta ese mes. Q5 es el 20% que más gasta; Ecommerce, más de la mitad online.
              </p>
            )}
            {c && <ComoLeerElRiesgo c={c} v={datos.valentina} queMideElRiesgo={queMideElRiesgo} />}
            <div className="h-40 mt-6" role="img" aria-label="Venta del cliente por mes">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={serie} margin={{ top: 4, right: 0, bottom: 0, left: 0 }} barCategoryGap="20%">
                  <XAxis dataKey="mes" tickFormatter={mesCorto} tickLine={false} axisLine={false} tick={{ fontSize: 10 }}
                         className="[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={6} />
                  <Tooltip cursor={{ className: "fill-slate-100 dark:fill-slate-800" }}
                           formatter={(v) => [plata(Number(v)), "Venta"]} labelFormatter={(m) => mesLargo(String(m))} />
                  <Bar dataKey="venta" radius={[4, 4, 0, 0]} isAnimationActive={false} fill="#2a78d6" className="fill-[#2a78d6] dark:fill-[#3987e5]" />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {datos.valentina && <LoQueVe v={datos.valentina} />}
            {top.length > 0 && (
              <div className="mt-5">
                <p className="text-xs text-slate-500 mb-2">Lo que más compra (12 meses, de sus 3 categorías principales de cada mes)</p>
                <ul className="text-sm space-y-1">
                  {top.map(([n, v]) => (
                    <li key={n} className="flex justify-between gap-3"><span className="text-slate-700 dark:text-slate-300">{n}</span><span className="tabular-nums text-slate-500">{plata(v)}</span></li>
                  ))}
                </ul>
              </div>
            )}
            {/* Un servidor de antes no manda las acciones: entonces no va el bloque. */}
            {datos.acciones && <AccionesDelCliente acciones={datos.acciones} />}
            <p className="mt-5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
              <AcaVaEnLinea />los 10 artículos que más compra (llegan con el detalle de productos que ya se carga) y su sexo y edad
              (falta el sexo y la fecha de nacimiento; los sube Fidelidad, tarjeta #14).
            </p>
          </>
        )}
      </div>
    </div>
  );
}


/** Las acciones de Fidelidad en las que estuvo (etapa 4): cuál, cuándo y de qué lado. */
function AccionesDelCliente({ acciones }: { acciones: AccionDelCliente[] }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <div className="mt-5">
      <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.acciones.ficha.titulo")}</p>
      {acciones.length ? (
        <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
          {acciones.map((a) => (
            <li key={a.id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 py-1.5">
              <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">
                {a.nombre}
                <span className="text-xs text-slate-500 dark:text-slate-400"> · {t(`clientesVip.acciones.canal.${a.canal}`)} · {t("clientesVip.acciones.fechas", { desde: fechaCorta(a.desde), hasta: fechaCorta(a.hasta) })}</span>
              </span>
              <span className={`whitespace-nowrap text-xs ${a.control ? "text-slate-500 dark:text-slate-400" : "font-medium text-slate-800 dark:text-slate-100"}`}>
                {t(a.control ? "clientesVip.acciones.ficha.control" : "clientesVip.acciones.ficha.recibio")}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-slate-500 dark:text-slate-400">{t("clientesVip.acciones.ficha.ninguna")}</p>
      )}
    </div>
  );
}

/** El estado, el puntaje y la probabilidad: qué mide cada uno, en una línea, y leídos juntos. */
function ComoLeerElRiesgo({ c, v, queMideElRiesgo }: { c: ClienteVip; v: LoQueVeValentina | null; queMideElRiesgo?: string }) {
  const prob = v?.riesgo_abandono ?? null;
  return (
    <div className="mt-5 rounded-xl bg-slate-50 p-4 text-sm dark:bg-slate-800/60">
      <p className="font-medium text-slate-900 dark:text-slate-100">{lecturaDelRiesgo(c.segmento, c.riesgo, prob)}</p>
      <ul className="mt-2 space-y-1 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
        <li><strong className="font-semibold">Estado «{c.segmento}».</strong> {QUE_ES[c.segmento]}. {QUE_MIDE_EL_ESTADO}</li>
        <li><strong className="font-semibold">Puntaje {c.riesgo} de 100.</strong> {queMideElRiesgo ?? "Lo arma la plataforma con cuánto hace que no compra y cuánto bajaron su gasto y sus compras. No es una probabilidad."}</li>
        <li><strong className="font-semibold">Probabilidad de abandono {prob === null ? "(sin dato)" : `${Math.round(prob * 100)}%`}.</strong> {QUE_MIDE_LA_PROBABILIDAD}</li>
      </ul>
    </div>
  );
}

/** Lo que Valentina (Escuadrón Lechuza) ve y predice de este cliente. */
function LoQueVe({ v }: { v: LoQueVeValentina }) {
  const pct = (x: number | null) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
  const filas: [string, string | null][] = [
    ["Probabilidad de abandono", v.riesgo_abandono === null ? null : pct(v.riesgo_abandono)],
    ["Próxima categoría", v.proxima_categoria ? `${v.proxima_categoria}${v.probabilidad_proxima !== null ? ` (${pct(v.probabilidad_proxima)})` : ""}` : null],
    ["Potencial por mes", v.potencial_mensual !== null ? plata(v.potencial_mensual) : null],
    ["Descubrió", v.descubrio],
    ["Dejó", v.dejo],
    ["Frecuencia", v.frecuencia],
    ["Mix", v.mix],
  ];
  return (
    <div className="mt-6 rounded-xl border border-slate-200 dark:border-slate-700 p-4">
      <p className="text-xs text-slate-500">Lo que ve Valentina · análisis de {mesLargo(v.mes)}</p>
      <dl className="mt-2 grid sm:grid-cols-2 gap-x-6 gap-y-2 text-sm">
        {filas.filter(([, x]) => x).map(([k, x]) => (
          <div key={k}><dt className="text-xs text-slate-500">{k}</dt><dd className="text-slate-800 dark:text-slate-200">{x}</dd></div>
        ))}
      </dl>
      {v.accion && <p className="mt-3 text-sm text-slate-800 dark:text-slate-200"><span className="text-xs text-slate-500">Qué haría: </span>{v.accion}</p>}
    </div>
  );
}
