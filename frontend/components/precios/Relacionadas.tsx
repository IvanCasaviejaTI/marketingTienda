"use client";
// La pestaña «Relacionadas» de Listas de monitoreo (productos relacionados,
// Ivan, 03/12/2026, pedido de Santiago de pricing): cada producto de Tienda
// Inglesa con su código (R-000123) y, al costado, el mismo producto en las
// otras cadenas: precio, si está de oferta, de cuánto a cuánto cambió, cuánto
// más caro o barato que Tienda, cuánto coincide y si Doña Tina vio que la
// foto es otra (para reclamarle al proveedor). Lo que la lista tiene sin
// producto de Tienda queda abajo, para relacionarlo.
//
// Cada producto es una tarjeta con su foto, una al lado de la otra (Ivan,
// 03/12/2026). En Disco, Devoto, Géant, Ta-Ta y El Dorado el precio guardado
// es el de UNA sucursal de referencia por cadena (la que sigue el chequeo
// diario): por defecto una de Montevideo, y la lista la puede cambiar en la
// barra de arriba («Sucursal de referencia»): todos los productos de esa
// cadena pasan a la nueva. Si el producto no está cargado ahí: «No está
// cargado en esta sucursal». El selector de cada tarjeta es para MIRAR otra
// sucursal, sin guardar: muestra solo las sucursales donde está cargado.
//
// Cada producto de Tienda tiene su campanita (Ivan, 08/12/2026): si a quien
// mira le avisamos cuando cambia su precio en otra cadena. Manda sobre la de
// la lista (ver lib/precios/avisos.ts); la guarda la página.
//
// Arriba, el filtro y el orden por coincidencia (Ivan, 08/12/2026: «revisar
// lo que sea con score alto y lo que sea con score bajo»): la de cada
// relación es la de su par más dudoso. «Bajar relaciones (Excel)», en el
// encabezado de la lista, baja lo mismo que se ve (relacionesALaVista).
//
// Arriba de todo, «¿Dónde conviene comprar esta lista?» (Ivan, 08/12/2026:
// «en qué lugar me conviene hacer el surtido y la explicación de por qué»):
// Valentina, la economista del equipo, dice dónde sale más barato el surtido
// entero (un solo lugar, sin dividir la compra) y por qué, y abajo cuánto
// sale en cada lugar. Cada producto de Tienda lleva su cantidad en su
// encabezado (la cambia el dueño, con la lista activa). La cuenta, en
// lib/precios/canasta.ts.
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown, ArrowLeftRight, ArrowUp, Camera, ChevronDown, ExternalLink, Loader2, RefreshCw, Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import {
  relacionadosApi, watchlistApi, type PrecioEnSucursal, type Relacion, type SucursalConPrecio, type WatchlistConItems,
  type WatchlistItem,
} from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import {
  agruparPorRelacion, alternarCadena, alternarRango, cadenasDeLaLista, cambio, estaDeOferta, ORDENES_DE_RELACIONES,
  RANGOS_DE_COINCIDENCIA, relacionesALaVista, vistaCambiada, vistaFiltra, VISTA_DE_SIEMPRE, type OrdenRelaciones,
  type VistaRelaciones,
} from "@/lib/precios/relacionados";
import { avisaElProducto, cambioAvisado } from "@/lib/precios/avisos";
import {
  cantidadDe, dondeConviene, explicar, leerCantidad, textoCantidad, textoPesos, TIENDA_INGLESA, type Veredicto,
} from "@/lib/precios/canasta";
import { diferenciaConTi, textoDiferencia } from "@/lib/precios/soloEste";
import { linkDeTienda } from "@/lib/precios/productosTi";
import { preguntar } from "@/store/preguntas";
import { CADENA_CONFIG, CadenaBadge } from "@/components/precios/cadenaConfig";
import FotoCadena from "@/components/precios/FotoCadena";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import CampanitaDeAvisos from "@/components/precios/CampanitaDeAvisos";
import { PildoraCoincidencia } from "@/components/precios/GemelosModal";

function fecha(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(locale, { day: "2-digit", month: "2-digit" });
}

function Diferencia({ precio, moneda, rel }: { precio: number; moneda: string; rel: Relacion }) {
  const { t } = useTranslation();
  const precioTi = rel.ti_oferta ?? rel.ti_precio;
  const dif = diferenciaConTi(precio, moneda, precioTi, rel.ti_moneda, null);
  if (dif === null) return null;
  const r = Math.round(dif);
  return (
    <span
      title={r > 0 ? t("precios.solo.ti.masCara", { pct: r }) : r < 0 ? t("precios.solo.ti.masBarata", { pct: Math.abs(r) }) : t("precios.solo.ti.igual")}
      className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full tabular-nums ${
        r > 0
          ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400"
          : r < 0
            ? "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-400"
            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
      }`}
    >
      {textoDiferencia(dif)} <span className="font-medium opacity-70">{t("precios.solo.ti.vsTi")}</span>
    </span>
  );
}

// Cuántos productos de Tienda por página (Ivan, 03/12/2026: «mostrame de a
// 10 y si son más, paginación»; nada de una lista infinita para abajo).
const POR_PAGINA = 10;

/** Los números de página a mostrar: la primera, la última y las de al lado
 *  de la actual, con «…» en los saltos (1 … 4 5 6 … 42). */
function numerosDePagina(actual: number, total: number): (number | "…")[] {
  const set = new Set([1, total, actual - 1, actual, actual + 1].filter((n) => n >= 1 && n <= total));
  const orden = Array.from(set).sort((a, b) => a - b);
  const salida: (number | "…")[] = [];
  orden.forEach((n, i) => {
    if (i > 0 && n - orden[i - 1] > 1) salida.push("…");
    salida.push(n);
  });
  return salida;
}

function Paginas({ actual, total, cantidad, onIr }: { actual: number; total: number; cantidad: number; onIr: (n: number) => void }) {
  const { t } = useTranslation();
  if (total <= 1) return null;
  const desde = (actual - 1) * POR_PAGINA + 1;
  const hasta = Math.min(actual * POR_PAGINA, cantidad);
  const boton = "min-w-[2rem] h-8 px-2 rounded-lg text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-default";
  return (
    <nav className="px-4 sm:px-5 py-3 flex items-center justify-between gap-3 flex-wrap" aria-label={t("precios.relacionados.paginas")}>
      <span className="text-[11px] text-slate-400 tabular-nums">{t("precios.relacionados.mostrando", { desde, hasta, total: cantidad })}</span>
      <div className="flex items-center gap-1">
        <button type="button" onClick={() => onIr(actual - 1)} disabled={actual === 1} aria-label={t("precios.relacionados.anterior")}
          className={`${boton} text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800`}>‹</button>
        {numerosDePagina(actual, total).map((n, i) => n === "…" ? (
          <span key={`s${i}`} className="px-1 text-xs text-slate-400">…</span>
        ) : (
          <button key={n} type="button" onClick={() => onIr(n)} aria-current={n === actual ? "page" : undefined}
            className={`${boton} tabular-nums ${n === actual ? "bg-brand-600 text-white" : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"}`}>
            {n}
          </button>
        ))}
        <button type="button" onClick={() => onIr(actual + 1)} disabled={actual === total} aria-label={t("precios.relacionados.siguiente")}
          className={`${boton} text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800`}>›</button>
      </div>
    </nav>
  );
}

const CON_SUCURSAL = new Set(["Disco", "Devoto", "Geant", "Ta-Ta", "ElDorado"]);
const sucursalesPorCadena = new Map<string, Promise<{ id: string; nombre: string }[]>>();

/** Las sucursales de una cadena, pedidas una vez por pantalla. */
function sucursalesDe(tienda: string) {
  if (!sucursalesPorCadena.has(tienda)) {
    sucursalesPorCadena.set(tienda, relacionadosApi.sucursales(tienda).then((r) => r.data.sucursales).catch(() => {
      sucursalesPorCadena.delete(tienda);
      return [];
    }));
  }
  return sucursalesPorCadena.get(tienda)!;
}

/** El nombre de una cadena para mostrar («ElDorado» → «El Dorado»). */
const etiquetaDe = (tienda: string) => CADENA_CONFIG[tienda]?.label ?? tienda;

function BadgeTiendaInglesa() {
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1 rounded-full bg-brand-600/10 text-brand-700 dark:text-brand-300">
      <span className="w-1.5 h-1.5 rounded-full shrink-0 bg-brand-600" />
      {TIENDA_INGLESA}
    </span>
  );
}

/** «¿Dónde conviene comprar esta lista?» (Ivan, 08/12/2026): dónde sale más
 *  barato el surtido entero y por qué, dicho por Valentina; abajo, cuánto
 *  sale en cada lugar (con la sucursal de referencia de cada cadena y, si
 *  le falta algo, cuántos). Es de toda la lista: no cambia con el buscador
 *  ni con los filtros. */
function DondeConviene({ veredicto }: { veredicto: Veredicto }) {
  const { t } = useTranslation();
  const frases = explicar(veredicto, etiquetaDe, (clave, valores) => t(clave, valores));
  return (
    <section aria-label={t("precios.relacionados.conviene.titulo")} className="px-4 sm:px-5 py-3.5 bg-emerald-50/60 dark:bg-emerald-950/20">
      <div className="flex items-baseline justify-between gap-x-3 gap-y-0.5 flex-wrap">
        <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100" title={t("precios.relacionados.conviene.comoSeCalcula")}>
          {t("precios.relacionados.conviene.titulo")}
        </h3>
        <span className="text-[11px] text-slate-500 dark:text-slate-400">{t("precios.relacionados.conviene.firma")}</span>
      </div>
      <p className="mt-1.5 text-[13px] leading-relaxed text-slate-700 dark:text-slate-200">{frases.join(" ")}</p>
      <ol aria-label={t("precios.relacionados.conviene.ranking")} className="mt-2.5 max-w-xl space-y-0.5">
        {veredicto.lugares.map((l, i) => (
          <li key={l.tienda} className={`flex items-center gap-2 rounded-lg px-1.5 py-1 text-xs ${i === 0 ? "bg-emerald-100/80 dark:bg-emerald-900/30" : ""}`}>
            <span className="w-4 shrink-0 text-right text-[11px] tabular-nums text-slate-400">{i + 1}</span>
            {l.tienda === TIENDA_INGLESA ? <BadgeTiendaInglesa /> : <CadenaBadge tienda={l.tienda} />}
            <span className="flex-1 min-w-0 truncate text-[11px] text-slate-500 dark:text-slate-400" title={l.sucursal ?? undefined}>
              {l.sucursal}
            </span>
            {l.faltan > 0 && (
              <span className="shrink-0 whitespace-nowrap text-[10.5px] font-semibold text-amber-700 dark:text-amber-400"
                title={t("precios.relacionados.conviene.faltanAyuda", { count: l.faltan })}>
                {t("precios.relacionados.conviene.faltan", { count: l.faltan })}
              </span>
            )}
            <span className="shrink-0 whitespace-nowrap font-bold tabular-nums text-slate-900 dark:text-slate-100">{textoPesos(l.total)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Cuántas unidades de este producto lleva el surtido, en el encabezado del
 *  producto de Tienda. Se guarda al salir del cuadro o con Enter; Escape la
 *  deja como estaba. Si la lista no es propia (o está finalizada), solo se ve. */
function CantidadDelSurtido({ rel, editable, onGuardar }: {
  rel: Relacion;
  editable: boolean;
  /** Guarda la cantidad; false si no se pudo (el cuadro vuelve a la de antes). */
  onGuardar: (rel: Relacion, cantidad: number) => Promise<boolean>;
}) {
  const { t } = useTranslation();
  const guardada = cantidadDe(rel);
  const [texto, setTexto] = useState(() => textoCantidad(guardada));
  const [guardando, setGuardando] = useState(false);

  if (!editable) {
    return (
      <span className="text-[10.5px] text-slate-500 dark:text-slate-400 tabular-nums" title={t("precios.relacionados.conviene.cantidadAyuda")}>
        {t("precios.relacionados.conviene.cantidadVer", { cantidad: textoCantidad(guardada) })}
      </span>
    );
  }

  async function guardar() {
    const n = leerCantidad(texto);
    if (n === null || n === guardada) {
      if (n === null && texto.trim()) toast.error(t("precios.relacionados.conviene.cantidadInvalida"));
      setTexto(textoCantidad(guardada));
      return;
    }
    setGuardando(true);
    const ok = await onGuardar(rel, n);
    setGuardando(false);
    if (!ok) setTexto(textoCantidad(guardada));
  }

  return (
    <label className="inline-flex items-center gap-1 text-[10.5px] text-slate-500 dark:text-slate-400" title={t("precios.relacionados.conviene.cantidadAyuda")}>
      {t("precios.relacionados.conviene.cantidad")}
      <input
        type="text"
        inputMode="decimal"
        enterKeyHint="done"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        onBlur={() => void guardar()}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          else if (e.key === "Escape") setTexto(textoCantidad(guardada));
        }}
        disabled={guardando}
        aria-label={t("precios.relacionados.conviene.cantidadDe", { nombre: rel.ti_nombre })}
        className="w-12 rounded-md border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-1.5 py-0.5 text-right text-[11px] tabular-nums text-slate-800 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-brand-500/40 disabled:opacity-60"
      />
      {guardando && <Loader2 size={11} className="animate-spin" />}
    </label>
  );
}

/** Arriba de la lista: la sucursal de referencia de cada cadena con
 *  sucursales (Ivan, 03/12/2026). Al cambiarla, todos los productos de esa
 *  cadena pasan a la nueva con su precio, sin aviso ni «antes». Solo quien es
 *  dueño de la lista la cambia; los demás la ven. */
function BarraDeReferencia({ lista, onRecargar }: { lista: WatchlistConItems; onRecargar: () => void }) {
  const { t } = useTranslation();
  const cadenas = Array.from(new Set(lista.items.map((it) => it.tienda))).filter((c) => CON_SUCURSAL.has(c)).sort();
  const clave = cadenas.join("|");
  const [opciones, setOpciones] = useState<Record<string, { id: string; nombre: string }[]>>({});
  const [cambiando, setCambiando] = useState<string | null>(null);
  const puede = lista.es_propia && lista.estado === "activa";

  useEffect(() => {
    let vivo = true;
    Promise.all(clave.split("|").filter(Boolean).map((c) => sucursalesDe(c).then((s) => [c, s] as const)))
      .then((pares) => { if (vivo) setOpciones(Object.fromEntries(pares)); });
    return () => { vivo = false; };
  }, [clave]);

  if (cadenas.length === 0) return null;

  async function cambiar(tienda: string, id: string) {
    const sucursal = opciones[tienda]?.find((s) => s.id === id)?.nombre ?? id;
    const cadena = CADENA_CONFIG[tienda]?.label ?? tienda;
    if (!(await preguntar({
      texto: t("precios.relacionados.referenciaPregunta", { cadena, sucursal }),
      detalle: t("precios.relacionados.referenciaDetalle", { count: lista.items.filter((it) => it.tienda === tienda).length }),
      si: t("precios.relacionados.referenciaCambiar"),
    }))) return;
    setCambiando(tienda);
    try {
      const { data } = await relacionadosApi.cambiarSucursalReferencia(lista.id, tienda, id);
      toast.success(t("precios.relacionados.referenciaCambiada", { count: data.movidos, cadena, sucursal: data.sucursal_nombre }));
      if (data.sin_cargar) toast.warning(t("precios.relacionados.referenciaSinCargar", { count: data.sin_cargar }));
      onRecargar();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorReferencia")));
    } finally {
      setCambiando(null);
    }
  }

  return (
    <div className="px-4 sm:px-5 py-3 flex items-center gap-x-4 gap-y-2 flex-wrap bg-slate-50/70 dark:bg-slate-900/40">
      <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400" title={t("precios.relacionados.referenciaAyuda")}>
        {t("precios.relacionados.referencia")}
      </span>
      {cadenas.map((c) => {
        const actual = lista.sucursales_referencia?.[c] ?? "";
        const lasDeC = opciones[c] ?? [];
        return (
          <label key={c} className="inline-flex items-center gap-1.5">
            <CadenaBadge tienda={c} />
            <select
              value={actual}
              onChange={(e) => cambiar(c, e.target.value)}
              disabled={!puede || cambiando !== null}
              aria-label={t("precios.relacionados.referenciaDe", { cadena: CADENA_CONFIG[c]?.label ?? c })}
              className="text-[11px] max-w-[13rem] rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 px-1.5 py-1 disabled:opacity-70"
            >
              {!lasDeC.some((s) => s.id === actual) && <option value={actual}>{actual}</option>}
              {lasDeC.map((s) => <option key={s.id} value={s.id}>{s.nombre}</option>)}
            </select>
            {cambiando === c && <Loader2 size={13} className="animate-spin text-slate-400" />}
          </label>
        );
      })}
    </div>
  );
}

/** Todas las cadenas de la lista, con cuántos productos de Tienda tienen par
 *  en cada una (Ivan, 08/12/2026: «sigo sin ver las nuevas empresas»; la
 *  barra de sucursales muestra solo las que tienen sucursales). Tocar una
 *  muestra solo los productos con par en esa cadena (combinables). */
function BarraDeCadenas({ items, vista, onVista }: {
  items: WatchlistItem[]; vista: VistaRelaciones; onVista: (v: VistaRelaciones) => void;
}) {
  const { t } = useTranslation();
  const cadenas = useMemo(() => cadenasDeLaLista(items), [items]);
  if (cadenas.length === 0) return null;
  const tildadas = vista.cadenas ?? [];
  return (
    <div role="group" aria-label={t("precios.relacionados.cadenasFiltro")}
      className="px-4 sm:px-5 py-2.5 flex items-center gap-1.5 flex-wrap">
      <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mr-0.5" title={t("precios.relacionados.cadenasAyuda")}>
        {t("precios.relacionados.cadenasFiltro")}
      </span>
      {cadenas.map(({ tienda, productos }) => {
        const tildada = tildadas.includes(tienda);
        const nombre = CADENA_CONFIG[tienda]?.label ?? tienda;
        return (
          <button
            key={tienda}
            type="button"
            aria-pressed={tildada}
            onClick={() => onVista(alternarCadena(vista, tienda))}
            title={t(CON_SUCURSAL.has(tienda) ? "precios.relacionados.cadenaConSucursal" : "precios.relacionados.cadenaPrecioUnico",
              { cadena: nombre, count: productos })}
            className={`inline-flex items-center gap-1.5 text-[11px] font-medium pl-1 pr-2 py-0.5 rounded-lg border transition-colors ${
              tildada
                ? "border-brand-500 bg-brand-600/10 text-brand-700 dark:border-brand-400 dark:text-brand-300"
                : "border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            <CadenaBadge tienda={tienda} />
            <span className="tabular-nums">{productos.toLocaleString()}</span>
          </button>
        );
      })}
    </div>
  );
}

/** Filtrar por coincidencia (Baja, Media, Alta, combinables) y ordenar por
 *  ella. Al cambiar algo se vuelve a la primera página. */
function BarraDeCoincidencia({ vista, onVista }: { vista: VistaRelaciones; onVista: (v: VistaRelaciones) => void }) {
  const { t } = useTranslation();
  return (
    <div className="px-4 sm:px-5 py-2.5 flex items-center gap-x-4 gap-y-2 flex-wrap">
      <div role="group" aria-label={t("precios.relacionados.coincidenciaFiltro")} className="inline-flex items-center gap-1.5 flex-wrap">
        <span className="text-[11px] font-semibold text-slate-500 dark:text-slate-400" title={t("precios.relacionados.coincidenciaAyuda")}>
          {t("precios.relacionados.coincidenciaFiltro")}
        </span>
        {RANGOS_DE_COINCIDENCIA.map((r) => {
          const tildado = vista.rangos.includes(r);
          return (
            <button
              key={r}
              type="button"
              aria-pressed={tildado}
              onClick={() => onVista(alternarRango(vista, r))}
              className={`text-[11px] font-medium px-2 py-1 rounded-lg border transition-colors ${
                tildado
                  ? "border-brand-500 bg-brand-600/10 text-brand-700 dark:border-brand-400 dark:text-brand-300"
                  : "border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              {t(`precios.relacionados.rango.${r}`)}
            </button>
          );
        })}
      </div>
      <label className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
        {t("precios.relacionados.ordenar")}
        <select
          value={vista.orden}
          onChange={(e) => onVista({ ...vista, orden: e.target.value as OrdenRelaciones })}
          className="text-[11px] font-normal rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 px-1.5 py-1"
        >
          {ORDENES_DE_RELACIONES.map((o) => (
            <option key={o} value={o}>{t(`precios.relacionados.orden.${o}`)}</option>
          ))}
        </select>
      </label>
      {vistaCambiada(vista) && (
        <button
          type="button"
          onClick={() => onVista(VISTA_DE_SIEMPRE)}
          className="text-[11px] font-semibold px-2 py-1 rounded-lg text-brand-700 hover:bg-brand-50 dark:text-brand-300 dark:hover:bg-brand-500/10"
        >
          {t("precios.relacionados.verTodasComoSiempre")}
        </button>
      )}
    </div>
  );
}

function TarjetaPar({ it, rel, puedeBorrar, onBorrar, marcada = false }: {
  it: WatchlistItem; rel: Relacion; puedeBorrar: boolean; onBorrar: () => void;
  /** Cambió de precio desde el día del link del resumen: se marca. */
  marcada?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const conSucursal = CON_SUCURSAL.has(it.tienda) && !!it.sucursal_id;
  const [elegida, setElegida] = useState(it.sucursal_id ?? "");
  const [enVivo, setEnVivo] = useState<PrecioEnSucursal | null>(null);
  // Las sucursales donde está cargado, con su precio: se piden en vivo a la
  // cadena SOLO cuando la persona toca el botón de la sucursal (en GDU, un
  // pedido; en Ta-Ta y El Dorado, sus regiones). Antes se pedían al pasar el
  // mouse por arriba: recorrer una lista de 400 productos disparaba decenas
  // de pedidos en vivo, y mientras tanto el precio guardado se cambiaba por
  // una ruedita (Ivan, 03/12/2026: «paso el mouse y el precio se vuelve a
  // cargar»). El precio guardado no se toca mientras se buscan.
  const [disponibles, setDisponibles] = useState<SucursalConPrecio[] | null>(null);
  const [buscando, setBuscando] = useState(false);
  const selector = useRef<HTMLSelectElement>(null);

  async function verSucursales() {
    if (buscando) return;
    setBuscando(true);
    try {
      const { data } = await relacionadosApi.sucursalesDelItem(it.id);
      setDisponibles(data.sucursales);
    } catch (e) {
      // Un solo aviso aunque fallen varias tarjetas seguidas.
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorSucursal")), { id: "sucursales-del-producto" });
    } finally {
      setBuscando(false);
    }
  }

  // Cuando llegan, el selector se abre solo (si el navegador lo deja).
  useEffect(() => {
    const s = selector.current;
    if (disponibles === null || !s) return;
    s.focus();
    try {
      (s as HTMLSelectElement & { showPicker?: () => void }).showPicker?.();
    } catch {
      // Sin permiso para abrirlo solo: queda enfocado, a un clic.
    }
  }, [disponibles]);

  function elegir(id: string) {
    setElegida(id);
    const s = disponibles?.find((x) => x.id === id);
    if (id === it.sucursal_id || !s) {
      setElegida(it.sucursal_id ?? "");
      setEnVivo(null);
      return;
    }
    setEnVivo({ item_id: it.id, sucursal_id: s.id, sucursal_nombre: s.nombre, esta: true, precio: s.precio,
                precio_lista: s.precio_lista, moneda: s.moneda });
  }

  // Lo que se muestra: el de la sucursal de referencia o el que se pidió.
  const precio = enVivo ? (enVivo.esta ? enVivo.precio ?? null : null) : it.precio_actual;
  const precioLista = enVivo ? enVivo.precio_lista ?? null : it.precio_lista ?? null;
  const moneda = enVivo?.moneda ?? it.moneda;
  const oferta = precio !== null && estaDeOferta({ precio_actual: precio, precio_lista: precioLista });
  const movio = enVivo ? null : cambio({ precio_actual: it.precio_actual, moneda: it.moneda, antes: it.antes ?? null });
  const como = it.como ? t(`precios.relacionados.como.${it.como}`) : null;
  const otras = (disponibles ?? []).filter((s) => s.id !== it.sucursal_id);

  return (
    <div className={`rounded-xl border bg-white dark:bg-slate-900 p-2.5 flex flex-col gap-1.5 min-w-0 ${
      marcada ? "border-amber-400 ring-2 ring-amber-300/70 dark:border-amber-500 dark:ring-amber-700/60" : "border-slate-200 dark:border-slate-800"
    }`}>
      <div className="flex items-center justify-between gap-1">
        <CadenaBadge tienda={it.tienda} />
        {marcada && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
            {t("precios.cambios.marca")}
          </span>
        )}
        {puedeBorrar && (
          <button
            onClick={onBorrar}
            className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors"
            title={t("precios.listas.unfollow")}
          >
            <Trash2 size={13} />
          </button>
        )}
      </div>
      <FotoCadena src={it.imagen} alt={it.nombre} className="w-full h-24" />
      <a
        href={/^https?:\/\//i.test(it.url ?? "") ? it.url : undefined}
        target="_blank"
        rel="noopener noreferrer"
        className="text-xs leading-snug text-slate-700 dark:text-slate-200 hover:text-brand-600 dark:hover:text-brand-400 line-clamp-2 min-h-[2rem]"
        title={it.nombre}
      >
        {it.nombre}
      </a>
      <div className="flex items-center gap-1 flex-wrap">
        <PildoraCoincidencia pct={it.coincidencia} titulo={como ? t("precios.relacionados.coincideAyuda", { como }) : undefined} />
        {como && it.como !== "revisar" && <span className="text-[10.5px] text-slate-400">{como}</span>}
        {it.como === "revisar" && (
          <span className="text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400" title={t("precios.relacionados.paraRevisarAyuda")}>
            {como}
          </span>
        )}
        {it.foto_distinta === true && (
          <span className="inline-flex items-center gap-1 text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400" title={t("precios.relacionados.otraFotoAyuda")}>
            <Camera size={10} /> {t("precios.relacionados.otraFoto")}
          </span>
        )}
      </div>
      <div className="flex items-center gap-1 flex-wrap mt-auto">
        {precio === null ? (
          <span className="text-xs text-slate-400">{t("precios.relacionados.noEnSucursal")}</span>
        ) : (
          <>
            {movio && (
              // De pesos a dólares (o al revés) no sube ni baja: sin flecha ni color.
              <span
                className={`inline-flex items-center text-[10px] ${movio === "moneda" ? "gap-0.5 text-slate-500 dark:text-slate-400" : movio === "baja" ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}
                title={t("precios.relacionados.antes", { precio: fMoneyByCurrency(it.antes!.precio, it.antes!.moneda), fecha: fecha(it.antes!.desde, i18n.language) })}
              >
                {movio === "moneda" ? <ArrowLeftRight size={11} aria-hidden /> : movio === "baja" ? <ArrowDown size={11} /> : <ArrowUp size={11} />}
                <span className="line-through opacity-70">{fMoneyByCurrency(it.antes!.precio, it.antes!.moneda)}</span>
                {movio === "moneda" && <span>{t("precios.cambios.otraMoneda")}</span>}
              </span>
            )}
            <span className="text-base font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(precio, moneda)}</span>
            {oferta && (
              <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full" title={fMoneyByCurrency(precioLista!, moneda)}>
                {t("precios.relacionados.oferta")}
              </span>
            )}
            <Diferencia precio={precio} moneda={moneda} rel={rel} />
          </>
        )}
      </div>
      {conSucursal && disponibles === null ? (
        <button
          type="button"
          onClick={verSucursales}
          disabled={buscando}
          className="w-full flex items-center justify-between gap-1 text-left text-[11px] rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-1.5 py-1 hover:border-slate-300 dark:hover:border-slate-600 disabled:opacity-80"
          title={t("precios.relacionados.sucursalAyuda")}
        >
          <span className="truncate">
            {buscando
              ? t("precios.relacionados.buscandoSucursales")
              : `${it.sucursal_nombre || it.sucursal_id} · ${t("precios.relacionados.deReferencia")}`}
          </span>
          {buscando ? <Loader2 size={11} className="animate-spin shrink-0" /> : <ChevronDown size={11} className="shrink-0" />}
        </button>
      ) : conSucursal ? (
        <select
          ref={selector}
          value={elegida}
          onChange={(e) => elegir(e.target.value)}
          className="w-full text-[11px] rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-1.5 py-1"
          title={t("precios.relacionados.sucursalAyuda")}
        >
          <option value={it.sucursal_id ?? ""}>
            {it.sucursal_nombre || it.sucursal_id} · {t("precios.relacionados.deReferencia")}
          </option>
          {otras.map((s) => (
            <option key={s.id} value={s.id}>{s.nombre} · {fMoneyByCurrency(s.precio, s.moneda)}</option>
          ))}
          {otras.length === 0 && (
            <option disabled value="">{t("precios.relacionados.enNingunaOtra")}</option>
          )}
        </select>
      ) : (
        it.sucursal_nombre && <span className="text-[10.5px] text-slate-400 truncate">{it.sucursal_nombre}</span>
      )}
      <span className="text-[10px] text-slate-400">
        {enVivo
          ? t("precios.relacionados.enVivo")
          : it.ultimo_chequeo ? t("precios.relacionados.chequeado", { fecha: fecha(it.ultimo_chequeo, i18n.language) }) : t("precios.listas.neverChecked")}
      </span>
    </div>
  );
}

export default function Relacionadas({
  lista, filtro, puedeIA, onCambio, onRecargar, cambiosDesde = null, onAvisos, guardandoAvisos = null,
  vista = VISTA_DE_SIEMPRE, onVista,
}: {
  lista: WatchlistConItems;
  filtro: string;
  /** Del link del resumen de precios («2026-12-07»): los productos con algún
   *  precio que cambió desde ese día van primero y marcados (Ivan, 07/12/2026). */
  cambiosDesde?: string | null;
  puedeIA: boolean;
  /** La lista con lo nuevo (después de actualizar, revisar fotos o borrar). */
  onCambio: (lista: WatchlistConItems) => void;
  /** Volver a pedir las listas y los productos de esta (después de guardar
   *  una relación o de cambiar la sucursal de referencia). */
  onRecargar: () => void;
  /** Tocar la campanita de un producto de Tienda (la guarda la página). */
  onAvisos?: (rel: Relacion) => void;
  /** La relación cuya campanita se está guardando. */
  guardandoAvisos?: number | null;
  /** El filtro y el orden por coincidencia (los guarda la página: el Excel baja lo que se ve). */
  vista?: VistaRelaciones;
  onVista?: (vista: VistaRelaciones) => void;
}) {
  const { t } = useTranslation();
  const [ocupada, setOcupada] = useState<{ id: number; que: "actualizar" | "fotos" | "borrar" } | null>(null);
  const relaciones = lista.relaciones ?? [];
  const activa = lista.estado === "activa";
  const propia = lista.es_propia;
  // Los productos de cada relación, agrupados una sola vez (antes cada
  // relación recorría todos los ítems de la lista: con el piloto, 416 × 1.432
  // en cada dibujo y en cada letra del buscador).
  const porRelacion = useMemo(() => agruparPorRelacion(lista.items), [lista.items]);
  // «¿Dónde conviene comprar esta lista?»: con todo el surtido (null si no hay con qué comparar).
  const veredicto = useMemo(() => dondeConviene(lista.relaciones ?? [], lista.items), [lista.relaciones, lista.items]);
  // La lista de ahora: al volver el guardado de una cantidad no se pisa lo
  // que cambió mientras tanto (por ejemplo, otra cantidad).
  const listaAlDia = useRef(lista);
  useEffect(() => {
    listaAlDia.current = lista;
  }, [lista]);
  // Las del buscador, con el filtro y el orden por coincidencia y, con el
  // link de los cambios, primero las que cambiaron (y se avisaron).
  const visibles = relacionesALaVista(relaciones, porRelacion, filtro, vista,
    cambiosDesde ? (pares) => pares.some((it) => cambioAvisado(lista, it, cambiosDesde)) : undefined);
  const sueltos = lista.items.filter((it) => !it.relacion_id);
  // De a POR_PAGINA productos (Ivan, 03/12/2026: la pestaña con el piloto de
  // 416 productos dibujaba las 1.432 tarjetas y pedía todas sus fotos juntas).
  // Al buscar se vuelve a la primera página.
  const orden = `${filtro}|${cambiosDesde ?? ""}|${vista.orden}|${vista.rangos.join(",")}|${(vista.cadenas ?? []).join(",")}`;
  const [pag, setPag] = useState({ orden, n: 1 });
  const paginas = Math.max(1, Math.ceil(visibles.length / POR_PAGINA));
  const pagina = Math.min(pag.orden === orden ? pag.n : 1, paginas);
  const arriba = useRef<HTMLDivElement>(null);
  function irA(n: number) {
    setPag({ orden, n: Math.min(Math.max(1, n), paginas) });
    arriba.current?.scrollIntoView({ block: "start" });
  }

  function conRelacion(relacion: Relacion, items: WatchlistItem[]) {
    onCambio({
      ...lista,
      relaciones: relaciones.map((r) => (r.id === relacion.id ? relacion : r)),
      items: [...lista.items.filter((it) => it.relacion_id !== relacion.id), ...items],
    });
  }

  async function actualizar(rel: Relacion) {
    setOcupada({ id: rel.id, que: "actualizar" });
    try {
      const { data } = await relacionadosApi.actualizar(rel.id);
      conRelacion(data.relacion, data.items);
      toast.success(data.al_dia ? t("precios.relacionados.yaAlDia") : t("precios.relacionados.actualizada", { codigo: rel.codigo }));
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorActualizar")));
    } finally {
      setOcupada(null);
    }
  }

  async function revisarFotos(rel: Relacion) {
    setOcupada({ id: rel.id, que: "fotos" });
    try {
      const { data } = await relacionadosApi.revisarFotos(rel.id);
      conRelacion(data.relacion, data.items);
      if (data.ia === "fallo") toast.error(t("precios.relacionados.iaFallo"));
      else {
        const distintas = data.resultados.filter((r) => r.foto === "distinta").length;
        const noSon = data.resultados.filter((r) => !r.mismo).length;
        toast.success(t("precios.relacionados.fotosRevisadas", { count: distintas }));
        if (noSon) toast.warning(t("precios.relacionados.noSonTodos", { count: noSon }));
      }
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorFotos")));
    } finally {
      setOcupada(null);
    }
  }

  async function borrar(rel: Relacion) {
    const cuantos = lista.items.filter((it) => it.relacion_id === rel.id).length;
    if (!(await preguntar({
      texto: t("precios.relacionados.borrarPregunta", { codigo: rel.codigo }),
      detalle: t("precios.relacionados.borrarDetalle", { count: cuantos }),
      si: t("precios.relacionados.borrar"),
      peligro: true,
    }))) return;
    setOcupada({ id: rel.id, que: "borrar" });
    try {
      await relacionadosApi.borrar(rel.id);
      onCambio({
        ...lista,
        relaciones: relaciones.filter((r) => r.id !== rel.id),
        items: lista.items.filter((it) => it.relacion_id !== rel.id),
      });
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorBorrar")));
    } finally {
      setOcupada(null);
    }
  }

  async function cambiarCantidad(rel: Relacion, cantidad: number): Promise<boolean> {
    try {
      const { data } = await relacionadosApi.cantidad(rel.id, cantidad);
      const ahora = listaAlDia.current;
      onCambio({
        ...ahora,
        relaciones: (ahora.relaciones ?? []).map((r) => (r.id === rel.id ? { ...r, cantidad: data.cantidad } : r)),
      });
      return true;
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.conviene.errorCantidad")));
      return false;
    }
  }

  async function sacarItem(itemId: number) {
    try {
      await watchlistApi.eliminarItem(itemId);
      onCambio({ ...lista, items: lista.items.filter((it) => it.id !== itemId) });
    } catch {
      toast.error(t("precios.listas.itemDeleteError"));
    }
  }

  if (relaciones.length === 0 && sueltos.length === 0) {
    return <p className="text-xs text-slate-400 text-center py-6">{t("precios.relacionados.vacia")}</p>;
  }

  return (
    <div ref={arriba} className="divide-y divide-slate-100 dark:divide-slate-800 scroll-mt-4">
      {veredicto && <DondeConviene veredicto={veredicto} />}
      {onVista && relaciones.length > 0 && <BarraDeCadenas items={lista.items} vista={vista} onVista={onVista} />}
      <BarraDeReferencia lista={lista} onRecargar={onRecargar} />
      {onVista && relaciones.length > 0 && <BarraDeCoincidencia vista={vista} onVista={onVista} />}
      <Paginas actual={pagina} total={paginas} cantidad={visibles.length} onIr={irA} />
      {(filtro.trim() || vistaFiltra(vista)) && visibles.length === 0 && (
        <p className="text-xs text-slate-500 dark:text-slate-400 text-center py-5">
          {t(filtro.trim() ? "precios.relacionados.sinResultados" : "precios.relacionados.sinResultadosCoincidencia")}
        </p>
      )}
      {visibles.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA).map((rel) => {
        const pares = porRelacion.get(rel.id) ?? [];
        const ocupadaAca = ocupada?.id === rel.id ? ocupada.que : null;
        const ti = { sku: rel.ti_sku, nombre: rel.ti_nombre, moneda: rel.ti_moneda, precio: rel.ti_precio, oferta: rel.ti_oferta,
                     foto_chica: rel.ti_foto, foto_grande: null, gtin: rel.ti_gtin, marca: rel.ti_marca };
        const avisa = avisaElProducto(lista, rel.id);
        return (
          <div key={rel.id} className="px-4 sm:px-5 py-4 space-y-2.5">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="text-[10.5px] font-bold font-mono px-1.5 py-0.5 rounded bg-brand-600/10 text-brand-700 dark:text-brand-300" title={t("precios.relacionados.codigoAyuda")}>
                {rel.codigo}
              </span>
              <span className="text-[10.5px] text-slate-500 dark:text-slate-400 tabular-nums">SKU {rel.ti_sku}</span>
              {/* Con la cantidad en la key: guardada (o cambiada desde otro lado), el cuadro arranca de nuevo con ella. */}
              <CantidadDelSurtido key={`${rel.id}-${cantidadDe(rel)}`} rel={rel} editable={propia && activa} onGuardar={cambiarCantidad} />
              <span className="flex-1" />
              {activa && onAvisos && (
                <CampanitaDeAvisos
                  prendida={avisa}
                  guardando={guardandoAvisos === rel.id}
                  onCambiar={() => onAvisos(rel)}
                  ayuda={t(avisa ? "precios.avisos.productoAyudaPrendido" : "precios.avisos.productoAyudaApagado")}
                />
              )}
              {activa && (
                <button
                  onClick={() => actualizar(rel)}
                  disabled={!!ocupadaAca}
                  className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                  title={t("precios.relacionados.actualizarAyuda")}
                >
                  {ocupadaAca === "actualizar" ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                  {t("precios.relacionados.actualizar")}
                </button>
              )}
              {propia && activa && puedeIA && pares.length > 0 && (
                <button
                  onClick={() => revisarFotos(rel)}
                  disabled={!!ocupadaAca}
                  className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                  title={t("precios.relacionados.fotosAyuda")}
                >
                  {ocupadaAca === "fotos" ? <Loader2 size={12} className="animate-spin" /> : <Camera size={12} />}
                  {t("precios.relacionados.revisarFotos")}
                </button>
              )}
              {propia && activa && (
                <BuscarGemelos
                  origen={{ tipo: "ti", ti }}
                  destino={{ watchlistId: lista.id, nombre: lista.nombre }}
                  onGuardado={onRecargar}
                  className="!px-2 !py-1 !rounded-lg"
                />
              )}
              {propia && (
                <button
                  onClick={() => borrar(rel)}
                  disabled={!!ocupadaAca}
                  className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors px-1 disabled:opacity-40"
                  title={t("precios.relacionados.borrar")}
                >
                  {ocupadaAca === "borrar" ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-2.5">
              {/* Tienda Inglesa, primera y marcada */}
              <div className="rounded-xl border-2 border-brand-500/60 bg-brand-50/40 dark:bg-brand-950/20 p-2.5 flex flex-col gap-1.5 min-w-0">
                <span className="text-[10.5px] font-semibold text-brand-700 dark:text-brand-300">Tienda Inglesa</span>
                <FotoCadena src={rel.ti_foto} alt={rel.ti_nombre} className="w-full h-24" />
                {/* Como en las otras cadenas: el nombre lleva a la página del producto en la web de Tienda. */}
                <a
                  href={linkDeTienda(rel.ti_sku)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs font-semibold leading-snug text-slate-800 dark:text-slate-100 hover:text-brand-600 dark:hover:text-brand-400 line-clamp-2 min-h-[2rem]"
                  title={rel.ti_nombre}
                >
                  {rel.ti_nombre}
                </a>
                {rel.ti_precio !== null && (
                  <div className="flex items-baseline gap-1 flex-wrap mt-auto">
                    <span className="text-base font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(rel.ti_oferta ?? rel.ti_precio, rel.ti_moneda)}</span>
                    {rel.ti_oferta !== null && rel.ti_oferta < rel.ti_precio && (
                      <>
                        <span className="text-[11px] text-slate-400 line-through">{fMoneyByCurrency(rel.ti_precio, rel.ti_moneda)}</span>
                        <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full">{t("precios.relacionados.oferta")}</span>
                      </>
                    )}
                  </div>
                )}
              </div>
              {pares.map((it) => (
                // Con la sucursal en la key: si la lista la cambia, la tarjeta arranca de nuevo en la nueva.
                <TarjetaPar key={`${it.id}-${it.sucursal_id ?? ""}`} it={it} rel={rel} puedeBorrar={propia} onBorrar={() => sacarItem(it.id)}
                  marcada={!!cambiosDesde && cambioAvisado(lista, it, cambiosDesde)} />
              ))}
            </div>
            {pares.length === 0 && <p className="text-xs text-slate-400">{t("precios.relacionados.sinPares")}</p>}
          </div>
        );
      })}
      <Paginas actual={pagina} total={paginas} cantidad={visibles.length} onIr={irA} />

      {sueltos.length > 0 && !filtro.trim() && vista.rangos.length === 0 && (
        <div className="px-4 sm:px-5 py-4 space-y-1">
          <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wide">{t("precios.relacionados.sinTienda")}</p>
          {sueltos.map((it) => (
            <div key={it.id} className="flex items-center gap-2.5 py-1.5">
              <CadenaBadge tienda={it.tienda} />
              <span className="text-xs text-slate-700 dark:text-slate-200 truncate flex-1 min-w-0">{it.nombre}</span>
              <span className="text-xs font-bold text-slate-900 dark:text-slate-100 shrink-0">
                {it.precio_actual === null ? t("precios.relacionados.noEnSucursal") : fMoneyByCurrency(it.precio_actual, it.moneda)}
              </span>
              {propia && activa && (
                <BuscarGemelos origen={{ tipo: "item", item: it }} destino={{ watchlistId: lista.id, nombre: lista.nombre }} onGuardado={onRecargar} />
              )}
              <a
                href={/^https?:\/\//i.test(it.url ?? "") ? it.url : undefined}
                target="_blank"
                rel="noopener noreferrer"
                className="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 shrink-0"
                title={t("precios.viewInStore")}
              >
                <ExternalLink size={13} />
              </a>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
