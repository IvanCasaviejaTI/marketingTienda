"use client";
// La pestaña «Relacionadas» de Listas de monitoreo (productos relacionados,
// Ivan, 03/12/2026, pedido de Santiago de pricing): cada producto de Tienda
// Inglesa con su código (R-000123) y, al costado, el mismo producto en las
// otras cadenas: precio, si está de oferta, de cuánto a cuánto cambió, cuánto
// más caro o barato que Tienda, cuánto coincide y si Valentina vio que la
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
// encabezado de la lista, baja lo mismo que se ve (se lo pide al servidor por partes). Los
// filtros arrancan cerrados detrás de «Filtrar» (Ivan, 09/12/2026: «abrirlos
// cuando yo quiera filtrar»), que dice cuántos hay puestos; abierto o cerrado
// se recuerda por lista en este navegador.
//
// Arriba de todo, en su lista «Mi surtido» (solo ahí: Ivan, 09/12/2026),
// «¿Dónde conviene comprar esta lista?» (Ivan, 08/12/2026: «en qué lugar me
// conviene hacer el surtido y la explicación de por qué»): Valentina, la
// economista del equipo, dice dónde sale más barato el surtido entero (un
// solo lugar, sin dividir la compra) y por qué, y abajo cuánto sale en cada
// lugar, con lo que le falta a cada uno por su nombre. Se elige la zona
// (Centro, Carrasco o las sucursales de la lista): Disco, Devoto y Géant van
// con su sucursal cercana, que trae el servidor de una vez. Cada producto de
// Tienda lleva su cantidad en su encabezado (la cambia el dueño, con la lista
// activa). La cuenta, en lib/precios/canasta.ts.
//
// La lista se mira por páginas (Ivan, 09/12/2026: abrir «Piloto relacionados»,
// de 32.740 productos, entera tiró la API): los productos de Tienda de la
// página, con sus pares, y lo que cuenta la pantalla (cuántos se ven, las
// cadenas) se le piden al servidor, que busca, filtra y ordena (ver
// lib/precios/paginas.ts). «Mi surtido» se pide además entera, para el panel.
//
// Debajo de los pares de cada producto, lo que propone la base viva de productos (Ivan, 31/12/2026: «una
// plataforma viva e interconectada»): lo que Valentina encontró en Buscar precios para ese SKU (o confirmó una
// persona), con de dónde salió, la foto, el precio, si está disponible y desde cuándo no cambia. Entra a la lista
// solo si el dueño dice «Es el mismo»; «No es» no se vuelve a proponer (lib/precios/sugerencias.ts).
// Un par «para revisar» que ya está en la lista lleva «Es el mismo» al lado del tachito (02/01/2027): queda
// confirmado por la persona (en la lista, la ficha de cadenas y la base viva).
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown, ArrowLeftRight, ArrowUp, Camera, Check, ChevronDown, ExternalLink, Loader2, RefreshCw, RotateCcw, Search,
  SlidersHorizontal, Trash2, X,
} from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import {
  relacionadosApi, watchlistApi, type ListaLiviana, type PaginaDeLaLista, type PrecioEnSucursal, type ProductosDeLista,
  type Relacion, type SucursalConPrecio, type WatchlistConItems, type WatchlistItem,
} from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import {
  agruparPorRelacion, alternarCadena, alternarRango, cambio, estaDeOferta, filtrosActivos, ORDENES_DE_RELACIONES,
  RANGOS_DE_COINCIDENCIA, vistaCambiada, vistaFiltra, VISTA_DE_SIEMPRE, type OrdenRelaciones, type VistaRelaciones,
} from "@/lib/precios/relacionados";
import {
  cadenasDeLaBarra, claveDeLaVista, paginasDe, pedidoDe, pedidoDeLaVista, POR_PAGINA, POR_PEDIDO, TOPE_SURTIDO_ENTERO,
  type CadenaDeLaLista,
} from "@/lib/precios/paginas";
import { avisaElProducto, cambioAvisado } from "@/lib/precios/avisos";
import {
  avisosDelLugar, cantidadDe, dondeConviene, esMiSurtido, explicar, itemsEnLaZona, leerCantidad, porMedidaDelPar,
  textoCantidad, textoKm, textoPesos, textoPorMedida, TIENDA_INGLESA, ZONAS, zonaGuardada, type Lugar,
  type SurtidoEnLaZona, type Traducir, type ZonaElegida,
} from "@/lib/precios/canasta";
import { diferenciaConTi, textoDiferencia } from "@/lib/precios/soloEste";
import { linkDeTienda } from "@/lib/precios/productosTi";
import {
  conLasQueLlegaron, diaCompleto, origen, paraGuardar, relacionesParaPedir, sinSugerencia, type SugerenciaDeLaBase,
  type SugerenciasPorRelacion,
} from "@/lib/precios/sugerencias";
import { preguntar } from "@/store/preguntas";
import { CADENA_CONFIG, CadenaBadge, seBajaDesdeLaOficina } from "@/components/precios/cadenaConfig";
import FotoCadena from "@/components/precios/FotoCadena";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import BuscarParecido from "@/components/precios/BuscarParecido";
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

// Cuántos productos de Tienda por página: POR_PAGINA (Ivan, 03/12/2026:
// «mostrame de a 10 y si son más, paginación»; nada de una lista infinita
// para abajo). Se le piden al servidor de a POR_PEDIDO.

/** Lo que se espera después de la última letra del buscador antes de pedírselo al servidor. */
const ESPERA_AL_ESCRIBIR = 250;
/** Pedidos al servidor que se guardan mientras la lista está abierta (para volver a una página sin esperar). */
const BLOQUES_GUARDADOS = 20;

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

/** Lo que se recuerda en este navegador, por lista: la zona del panel y si
 *  los filtros están abiertos. Sin lugar (o en una ventana privada), se
 *  olvida al recargar. */
const claveZona = (listaId: number) => `core-tienda-surtido-zona-${listaId}`;
const claveFiltros = (listaId: number) => `core-tienda-filtros-${listaId}`;

function leerGuardado(clave: string): string | null {
  try {
    return typeof window === "undefined" ? null : localStorage.getItem(clave);
  } catch {
    return null;
  }
}

function guardarEnElNavegador(clave: string, valor: string) {
  try {
    localStorage.setItem(clave, valor);
  } catch {
    // sin lugar: se olvida al recargar
  }
}

const DE_GDU = new Set(["Disco", "Devoto", "Geant"]);
const ZONAS_DEL_SELECTOR: ZonaElegida[] = [...ZONAS, "lista"];

/** «Zona: Centro · Carrasco · Las de la lista» (Ivan, 09/12/2026). */
function SelectorDeZona({ zona, onZona }: { zona: ZonaElegida; onZona: (z: ZonaElegida) => void }) {
  const { t } = useTranslation();
  return (
    <div role="group" aria-label={t("precios.relacionados.conviene.zona")} className="mt-2 flex items-center gap-1.5 flex-wrap">
      <span className="text-[11px] font-semibold text-slate-600 dark:text-slate-300" title={t("precios.relacionados.conviene.zonaAyuda")}>
        {t("precios.relacionados.conviene.zona")}
      </span>
      {ZONAS_DEL_SELECTOR.map((z) => (
        <button
          key={z}
          type="button"
          aria-pressed={zona === z}
          onClick={() => onZona(z)}
          className={`text-[11px] font-medium px-2 py-1 rounded-lg border transition-colors ${
            zona === z
              ? "border-emerald-600 bg-emerald-600 text-white dark:border-emerald-500 dark:bg-emerald-600"
              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          }`}
        >
          {t(`precios.relacionados.conviene.zonas.${z}.nombre`)}
        </button>
      ))}
    </div>
  );
}

/** «Buscar parecido en Disco» (Ivan, 09/12/2026): al lado de lo que le falta a una cadena. */
function BotonParecido({ tienda, corto = false, onBuscar }: { tienda: string; corto?: boolean; onBuscar: () => void }) {
  const { t } = useTranslation();
  const cadena = etiquetaDe(tienda);
  return (
    <button
      type="button"
      onClick={onBuscar}
      title={t("precios.relacionados.parecido.ayudaBoton", { cadena })}
      aria-label={t("precios.relacionados.parecido.boton", { cadena })}
      className="inline-flex items-center gap-1 text-[10.5px] font-semibold px-1.5 py-0.5 rounded-md text-brand-700 hover:bg-brand-50 dark:text-brand-300 dark:hover:bg-brand-500/10"
    >
      <Search size={11} aria-hidden />
      {corto ? t("precios.relacionados.parecido.botonCorto") : t("precios.relacionados.parecido.boton", { cadena })}
    </button>
  );
}

/** Un lugar del ranking: la cadena, su sucursal (con una zona, a cuántos
 *  km), lo que sale y, abajo, lo que le falta por su nombre y lo que está en
 *  dólares. Al tocarlo se abre el detalle: las listas enteras y lo que se
 *  cuenta por kilo o por litro porque el envase es otro. Con `onParecido`
 *  (quien es dueño de la lista), al lado de lo que le falta a una cadena,
 *  «Buscar parecido». */
function LugarDelRanking({ lugar, puesto, onParecido }: {
  lugar: Lugar; puesto: number; onParecido?: (relacionId: number) => void;
}) {
  const { t } = useTranslation();
  const [abierto, setAbierto] = useState(false);
  const tr: Traducir = (clave, valores) => t(clave, valores);
  const avisos = avisosDelLugar(lugar, tr);
  const medidas = Object.values(lugar.porMedida);
  const conDetalle = avisos.length > 0 || medidas.length > 0;
  const km = lugar.km != null ? t("precios.relacionados.conviene.aKm", { km: textoKm(lugar.km) }) : null;
  const fila = (
    <>
      <span className="w-4 shrink-0 text-right text-[11px] tabular-nums text-slate-400">{puesto + 1}</span>
      {lugar.tienda === TIENDA_INGLESA ? <BadgeTiendaInglesa /> : <CadenaBadge tienda={lugar.tienda} />}
      {/* En el celular se corta el nombre de la sucursal, nunca los km. */}
      <span className="flex-1 min-w-0 flex items-baseline gap-1 text-[11px] text-slate-500 dark:text-slate-400"
        title={[lugar.sucursal, km].filter(Boolean).join(" · ") || undefined}>
        <span className="min-w-0 truncate">{lugar.sucursal}</span>
        {km && <span className="shrink-0 whitespace-nowrap">· {km}</span>}
      </span>
      <span className="shrink-0 whitespace-nowrap font-bold tabular-nums text-slate-900 dark:text-slate-100">{textoPesos(lugar.total)}</span>
      {conDetalle && <ChevronDown size={12} aria-hidden className={`shrink-0 text-slate-400 transition-transform ${abierto ? "rotate-180" : ""}`} />}
    </>
  );
  return (
    <li className={`rounded-lg text-xs ${puesto === 0 ? "bg-emerald-100/80 dark:bg-emerald-900/30" : ""}`}>
      {conDetalle ? (
        <button
          type="button"
          onClick={() => setAbierto(!abierto)}
          aria-expanded={abierto}
          title={t("precios.relacionados.conviene.detalle", { lugar: etiquetaDe(lugar.tienda) })}
          className="w-full flex items-center gap-2 rounded-lg px-1.5 py-1 text-left hover:bg-emerald-100/60 dark:hover:bg-emerald-900/40"
        >
          {fila}
        </button>
      ) : (
        <div className="flex items-center gap-2 px-1.5 py-1">{fila}</div>
      )}
      {avisos.length > 0 && (
        <p className="pl-8 pr-1.5 pb-1 -mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[10.5px] font-semibold">
          {avisos.map((a) => (
            <span key={a.cual} title={a.ayuda}
              className={a.cual === "faltan" ? "text-amber-700 dark:text-amber-400" : "text-slate-600 dark:text-slate-300"}>
              {a.texto}
            </span>
          ))}
          {/* Con uno solo que falta, el botón va al lado; con varios, en el detalle, uno por producto. */}
          {onParecido && lugar.faltantes.length === 1 && (
            <BotonParecido tienda={lugar.tienda} onBuscar={() => onParecido(lugar.faltantes[0].relacion_id)} />
          )}
        </p>
      )}
      {abierto && (
        <div className="ml-8 mr-1.5 mb-1.5 rounded-md bg-white/80 dark:bg-slate-900/60 px-2.5 py-2 space-y-1.5 text-[11px] text-slate-700 dark:text-slate-200">
          {lugar.faltantes.length > 0 && (
            <div>
              <p className="font-semibold text-amber-700 dark:text-amber-400">
                {t("precios.relacionados.conviene.detalleFaltan", { count: lugar.faltantes.length })}
              </p>
              <ul className="list-disc pl-4">
                {lugar.faltantes.map((p) => (
                  <li key={p.relacion_id}>
                    {p.nombre}
                    {onParecido && (
                      <span className="ml-1.5 inline-block">
                        <BotonParecido tienda={lugar.tienda} corto onBuscar={() => onParecido(p.relacion_id)} />
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {lugar.enDolares.length > 0 && (
            <div>
              <p className="font-semibold">{t("precios.relacionados.conviene.detalleDolares", { count: lugar.enDolares.length })}</p>
              <ul className="list-disc pl-4">{lugar.enDolares.map((p) => <li key={p.relacion_id}>{p.nombre}</li>)}</ul>
            </div>
          )}
          {medidas.length > 0 && (
            <div>
              <p className="font-semibold">{t("precios.relacionados.conviene.detallePorMedida")}</p>
              <ul className="list-disc pl-4">
                {medidas.map((m) => (
                  <li key={m.nombre}>
                    {m.nombre} · {fMoneyByCurrency(m.precio, "UYU")} · <span className="font-semibold">{textoPorMedida(m, tr)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

/** «¿Dónde conviene comprar esta lista?» (Ivan, 08/12/2026), solo en «Mi
 *  surtido» (09/12/2026): dónde sale más barato el surtido entero y por qué,
 *  dicho por Valentina; abajo, cuánto sale en cada lugar. Con «Centro» o
 *  «Carrasco», Disco, Devoto y Géant van con su sucursal cercana (un pedido
 *  al servidor por zona; la elección se recuerda por lista). Es de toda la
 *  lista: no cambia con el buscador ni con los filtros. A quien es dueño, al
 *  lado de lo que le falta a una cadena, «Buscar parecido» (BuscarParecido). */
function DondeConviene({ lista, onRecargar }: { lista: WatchlistConItems; onRecargar: () => void }) {
  const { t } = useTranslation();
  const relaciones = lista.relaciones;
  const puedeAgregar = lista.es_propia && lista.estado === "activa";
  const [parecido, setParecido] = useState<{ tienda: string; relacionId: number } | null>(null);
  const relacionDelParecido = parecido ? (relaciones ?? []).find((r) => r.id === parecido.relacionId) : undefined;
  const [zona, setZona] = useState<ZonaElegida>(() => zonaGuardada(leerGuardado(claveZona(lista.id))));
  // Los productos de Disco, Devoto y Géant: si cambian (otro par, otro producto), la zona se vuelve a pedir.
  const firma = useMemo(() => lista.items.filter((it) => it.relacion_id != null && DE_GDU.has(it.tienda))
    .map((it) => `${it.id}:${it.sku ?? ""}`).sort().join(","), [lista.items]);
  const [enZona, setEnZona] = useState<Record<string, SurtidoEnLaZona | "error">>({});
  const [intento, setIntento] = useState(0);
  const pedidas = useRef(new Set<string>());
  const clave = zona === "lista" ? null : `${zona}|${firma}`;
  const datos = clave ? enZona[clave] : undefined;

  useEffect(() => {
    if (zona === "lista" || !clave || pedidas.current.has(clave)) return;
    pedidas.current.add(clave);
    relacionadosApi.surtidoEnZona(lista.id, zona)
      .then(({ data }) => setEnZona((antes) => ({ ...antes, [clave]: data })))
      .catch(() => setEnZona((antes) => ({ ...antes, [clave]: "error" })));
  }, [clave, zona, lista.id, intento]);

  const deLaLista = useMemo(() => dondeConviene(relaciones ?? [], lista.items), [relaciones, lista.items]);
  const veredicto = useMemo(() => {
    if (zona === "lista") return deLaLista;
    return datos && datos !== "error" ? dondeConviene(relaciones ?? [], itemsEnLaZona(lista.items, datos)) : null;
  }, [zona, deLaLista, datos, relaciones, lista.items]);

  // Sin con qué comparar en la lista (un solo producto, ninguna cadena), no hay panel.
  if (!deLaLista) return null;

  function elegirZona(z: ZonaElegida) {
    setZona(z);
    guardarEnElNavegador(claveZona(lista.id), z);
  }

  function reintentar() {
    if (!clave) return;
    pedidas.current.delete(clave);
    setEnZona(({ [clave]: _fallida, ...resto }) => resto);
    setIntento((n) => n + 1);
  }

  const frases = veredicto ? explicar(veredicto, etiquetaDe, (c, v) => t(c, v), zona) : [];
  return (
    <section aria-label={t("precios.relacionados.conviene.titulo")} className="px-4 sm:px-5 py-3.5 bg-emerald-50/60 dark:bg-emerald-950/20">
      <div className="flex items-baseline justify-between gap-x-3 gap-y-0.5 flex-wrap">
        <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100" title={t("precios.relacionados.conviene.comoSeCalcula")}>
          {t("precios.relacionados.conviene.titulo")}
        </h3>
        <span className="text-[11px] text-slate-500 dark:text-slate-400">{t("precios.relacionados.conviene.firma")}</span>
      </div>
      {firma && <SelectorDeZona zona={zona} onZona={elegirZona} />}
      {zona !== "lista" && datos === undefined ? (
        <p role="status" className="mt-2.5 flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
          <Loader2 size={13} className="animate-spin" />
          {t("precios.relacionados.conviene.buscandoZona")}
        </p>
      ) : datos === "error" ? (
        <p role="alert" className="mt-2.5 flex items-center gap-2 flex-wrap text-xs text-rose-700 dark:text-rose-400">
          {t("precios.relacionados.conviene.errorZona")}
          <button type="button" onClick={reintentar} className="font-semibold underline underline-offset-2">
            {t("precios.relacionados.conviene.reintentar")}
          </button>
        </p>
      ) : !veredicto ? (
        <p className="mt-2.5 text-xs text-slate-600 dark:text-slate-300">{t("precios.relacionados.conviene.sinComparar")}</p>
      ) : (
        <>
          <p className="mt-2 text-[13px] leading-relaxed text-slate-700 dark:text-slate-200">{frases.join(" ")}</p>
          <ol aria-label={t("precios.relacionados.conviene.ranking")} className="mt-2.5 max-w-xl space-y-0.5">
            {veredicto.lugares.map((l, i) => (
              <LugarDelRanking
                key={l.tienda}
                lugar={l}
                puesto={i}
                onParecido={puedeAgregar && l.tienda !== TIENDA_INGLESA
                  ? (relacionId) => setParecido({ tienda: l.tienda, relacionId }) : undefined}
              />
            ))}
          </ol>
        </>
      )}
      {parecido && relacionDelParecido && (
        <BuscarParecido
          listaId={lista.id}
          relacion={relacionDelParecido}
          tienda={parecido.tienda}
          onGuardado={onRecargar}
          onClose={() => setParecido(null)}
        />
      )}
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
 *  dueño de la lista la cambia; los demás la ven. `deLaLista`: las cadenas de
 *  la lista con cuántos productos tiene en cada una (las cuenta el servidor). */
function BarraDeReferencia({ lista, deLaLista, onRecargar }: {
  lista: ListaLiviana; deLaLista: CadenaDeLaLista[]; onRecargar: () => void;
}) {
  const { t } = useTranslation();
  const cadenas = deLaLista.map((c) => c.tienda).filter((c) => CON_SUCURSAL.has(c)).sort();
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
      detalle: t("precios.relacionados.referenciaDetalle", { count: deLaLista.find((c) => c.tienda === tienda)?.items ?? 0 }),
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
 *  muestra solo los productos con par en esa cadena (combinables). Las cuenta
 *  el servidor, con la lista entera (no solo la página). */
function BarraDeCadenas({ deLaLista, vista, onVista }: {
  deLaLista: CadenaDeLaLista[]; vista: VistaRelaciones; onVista: (v: VistaRelaciones) => void;
}) {
  const { t } = useTranslation();
  const cadenas = useMemo(() => cadenasDeLaBarra(deLaLista), [deLaLista]);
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

function TarjetaPar({ it, rel, puedeBorrar, onBorrar, onConfirmar, marcada = false, surtido = false }: {
  it: WatchlistItem; rel: Relacion; puedeBorrar: boolean; onBorrar: () => void;
  /** «Es el mismo» en un par «para revisar» (02/01/2027), al lado del tachito: solo el dueño con la lista activa.
   *  Devuelve cuando terminó (mientras tanto, el botón espera). */
  onConfirmar?: () => Promise<void>;
  /** Cambió de precio desde el día del link del resumen: se marca. */
  marcada?: boolean;
  /** La lista es «Mi surtido»: si el envase es otro que el de Tienda, dice lo que sale el kilo o el litro. */
  surtido?: boolean;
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
  const [confirmando, setConfirmando] = useState(false);
  const selector = useRef<HTMLSelectElement>(null);
  const puedeConfirmar = !!onConfirmar && it.como === "revisar";

  async function confirmar() {
    if (!onConfirmar || confirmando) return;
    setConfirmando(true);
    try {
      await onConfirmar();
    } finally {
      setConfirmando(false);
    }
  }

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
  // «por kilo: $ 639» (Ivan, 09/12/2026): en «Mi surtido», si el envase es otro que el de Tienda.
  const medida = surtido ? porMedidaDelPar(rel.ti_nombre, it.nombre, it.tienda, precio, moneda) : null;

  return (
    <div className={`rounded-xl border bg-white dark:bg-slate-900 p-2.5 flex flex-col gap-1.5 min-w-0 ${
      marcada ? "border-amber-400 ring-2 ring-amber-300/70 dark:border-amber-500 dark:ring-amber-700/60" : "border-slate-200 dark:border-slate-800"
    }`}>
      <div className="flex items-center justify-between gap-1 flex-wrap">
        <CadenaBadge tienda={it.tienda} />
        {marcada && (
          <span className="text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
            {t("precios.cambios.marca")}
          </span>
        )}
        {(puedeConfirmar || puedeBorrar) && (
          <span className="flex items-center gap-1 ml-auto">
            {puedeConfirmar && (
              <button
                type="button"
                onClick={() => void confirmar()}
                disabled={confirmando}
                className="inline-flex items-center gap-0.5 text-[10.5px] font-semibold px-1.5 py-0.5 rounded-md text-emerald-700 hover:bg-emerald-50 dark:text-emerald-400 dark:hover:bg-emerald-950/50 disabled:opacity-60"
                title={t("precios.relacionados.esElMismoAyuda")}
              >
                {confirmando ? <Loader2 size={11} className="animate-spin" /> : <Check size={11} aria-hidden />}
                {t("precios.relacionados.base.esElMismo")}
              </button>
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
          </span>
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
      {medida && (
        <span className="text-[10.5px] font-semibold text-slate-600 dark:text-slate-300" title={t("precios.relacionados.conviene.porMedidaAyuda")}>
          {textoPorMedida(medida, (clave, valores) => t(clave, valores))}
        </span>
      )}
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
      {/* Electrohogar y Super en Casa no dejan entrar al servidor: el chequeo no los mira (29/12/2026). */}
      {!enVivo && seBajaDesdeLaOficina(it.tienda) && (
        <span className="text-[10px] text-amber-600 dark:text-amber-400" title={t("precios.listas.desdeLaOficinaAyuda")}>
          {t("precios.listas.desdeLaOficina", { cadena: CADENA_CONFIG[it.tienda]?.label ?? it.tienda })}
        </span>
      )}
    </div>
  );
}

/** Lo que la base viva de productos propone para una relación (Ivan, 31/12/2026: «una plataforma viva e
 *  interconectada»; ver lib/precios/sugerencias.ts): lo que una búsqueda de Valentina atada a este SKU, o una
 *  persona, dio por el mismo producto. Va aparte de los pares, con el borde punteado: no está en la lista hasta que
 *  la persona dice «Es el mismo» (se guarda como lo que elige en «Buscar gemelos»); «No es» queda en la base y no
 *  se vuelve a proponer. */
function SugerenciasDeLaBase({ sugerencias, ocupada, onEsElMismo, onNoEs }: {
  sugerencias: SugerenciaDeLaBase[];
  /** La sugerencia que se está guardando (mientras tanto, las otras esperan). */
  ocupada: string | null;
  onEsElMismo: (s: SugerenciaDeLaBase) => void;
  onNoEs: (s: SugerenciaDeLaBase) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="space-y-1.5">
      <p className="text-[11px] font-semibold text-slate-500 dark:text-slate-400" title={t("precios.relacionados.base.ayuda")}>
        {t("precios.relacionados.base.titulo", { count: sugerencias.length })}
      </p>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-2.5">
        {sugerencias.map((s) => {
          const de = origen(s);
          const desde = diaCompleto(s.precio_sin_cambios_desde);
          return (
            <div key={s.id} className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50/60 dark:bg-slate-900/60 p-2.5 flex flex-col gap-1.5 min-w-0">
              <CadenaBadge tienda={s.tienda} />
              <FotoCadena src={s.imagen} alt={s.nombre} className="w-full h-24" />
              <a
                href={/^https?:\/\//i.test(s.url) ? s.url : undefined}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs leading-snug text-slate-700 dark:text-slate-200 hover:text-brand-600 dark:hover:text-brand-400 line-clamp-2 min-h-[2rem]"
                title={s.nombre}
              >
                {s.nombre}
              </a>
              <div className="flex items-center gap-1 flex-wrap">
                {s.precio === null ? (
                  <span className="text-xs text-slate-400">{t("precios.relacionados.base.sinPrecio")}</span>
                ) : (
                  <span className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(s.precio, s.moneda)}</span>
                )}
                {s.disponible === "si" && (
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400">
                    {t("precios.relacionados.base.disponible")}
                  </span>
                )}
                {s.disponible === "no" && (
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-400">
                    {t("precios.relacionados.base.sinStock")}
                  </span>
                )}
              </div>
              {desde && (
                <span className="text-[10.5px] text-slate-500 dark:text-slate-400">{t("precios.relacionados.base.sinCambiosDesde", { fecha: desde })}</span>
              )}
              <span className="text-[10.5px] text-slate-500 dark:text-slate-400" title={s.por_que ?? undefined}>
                {t(de.clave, { fecha: de.fecha })}
              </span>
              <div className="flex items-center gap-1.5 mt-auto pt-0.5">
                <button
                  type="button"
                  onClick={() => onEsElMismo(s)}
                  disabled={!!ocupada}
                  className="flex-1 inline-flex items-center justify-center gap-1 text-[11px] font-semibold px-2 py-1 rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50"
                  title={t("precios.relacionados.base.esElMismoAyuda")}
                >
                  {ocupada === s.id ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} aria-hidden />}
                  {t("precios.relacionados.base.esElMismo")}
                </button>
                <button
                  type="button"
                  onClick={() => onNoEs(s)}
                  disabled={!!ocupada}
                  className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50"
                  title={t("precios.relacionados.base.noEsAyuda")}
                >
                  <X size={12} aria-hidden />
                  {t("precios.relacionados.base.noEs")}
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Lo que se le pidió al servidor: lo que contestó o que no pudo. */
type Bloque = PaginaDeLaLista | "error";

/** Los últimos `tope` (los más nuevos), para no guardar toda la lista de a poco. */
function recortar(bloques: Record<string, Bloque>, tope = BLOQUES_GUARDADOS): Record<string, Bloque> {
  const claves = Object.keys(bloques);
  return claves.length <= tope ? bloques : Object.fromEntries(claves.slice(-tope).map((k) => [k, bloques[k]]));
}

export default function Relacionadas({
  lista, filtro, puedeIA, onRecargar, version = 0, cambiosDesde = null, onAvisos, guardandoAvisos = null,
  vista = VISTA_DE_SIEMPRE, onVista, onTotal,
}: {
  /** La lista sin sus productos: los de cada página se le piden al servidor. */
  lista: ListaLiviana;
  filtro: string;
  /** Del link del resumen de precios («2026-12-07»): los productos con algún
   *  precio que cambió desde ese día van primero y marcados (Ivan, 07/12/2026). */
  cambiosDesde?: string | null;
  puedeIA: boolean;
  /** Volver a pedir las listas y lo que se ve de esta (después de guardar una
   *  relación, borrar algo o cambiar la sucursal de referencia). */
  onRecargar: () => void;
  /** Sube cada vez que la página volvió a pedir esta lista: lo que se ve se pide de nuevo. */
  version?: number;
  /** Tocar la campanita de un producto de Tienda (la guarda la página). */
  onAvisos?: (rel: Relacion) => void;
  /** La relación cuya campanita se está guardando. */
  guardandoAvisos?: number | null;
  /** El filtro y el orden por coincidencia (los guarda la página: el Excel baja lo que se ve). */
  vista?: VistaRelaciones;
  onVista?: (vista: VistaRelaciones) => void;
  /** Cuántos productos de Tienda se ven así (`clave`: claveDeLaVista), para el botón del Excel. */
  onTotal?: (clave: string, total: number) => void;
}) {
  const { t } = useTranslation();
  const [ocupada, setOcupada] = useState<{ id: number; que: "actualizar" | "fotos" | "borrar" } | null>(null);
  const activa = lista.estado === "activa";
  const propia = lista.es_propia;
  // «¿Dónde conviene comprar esta lista?», solo en «Mi surtido» (en las demás ni se calcula).
  const surtido = esMiSurtido(lista.nombre);
  // Los filtros, cerrados hasta que se abren (y así quedan en esta lista, en este navegador).
  const [filtrosAbiertos, setFiltrosAbiertos] = useState(() => leerGuardado(claveFiltros(lista.id)) === "1");
  const activos = filtrosActivos(vista);
  function alternarFiltros() {
    const abiertos = !filtrosAbiertos;
    setFiltrosAbiertos(abiertos);
    guardarEnElNavegador(claveFiltros(lista.id), abiertos ? "1" : "0");
  }

  // Lo buscado se le pide al servidor un ratito después de la última letra.
  const [buscado, setBuscado] = useState(filtro);
  useEffect(() => {
    if (filtro === buscado) return;
    const espera = setTimeout(() => setBuscado(filtro), ESPERA_AL_ESCRIBIR);
    return () => clearTimeout(espera);
  }, [filtro, buscado]);

  // De a POR_PAGINA productos de Tienda (Ivan, 03/12/2026: la pestaña con el
  // piloto de 416 productos dibujaba las 1.432 tarjetas y pedía todas sus
  // fotos juntas), pedidos al servidor de a POR_PEDIDO con la búsqueda, el
  // filtro y el orden. Al buscar o filtrar se vuelve a la primera página.
  const clave = claveDeLaVista(buscado, vista, cambiosDesde);
  const [pag, setPag] = useState({ clave, n: 1 });
  const paginaPedida = pag.clave === clave ? pag.n : 1;
  const { pedido, desde } = pedidoDe(paginaPedida);
  const claveDelPedido = `${clave}|${pedido}`;
  const [bloques, setBloques] = useState<Record<string, Bloque>>({});
  const bloque = bloques[claveDelPedido];
  const enViaje = useRef(new Set<string>());
  // Sube cuando la página vuelve a pedir la lista: lo que llegue de antes se descarta.
  const generacion = useRef(0);
  const pedidoDeVista = useMemo(() => pedidoDeLaVista(buscado, vista, cambiosDesde), [buscado, vista, cambiosDesde]);

  const traer = useCallback((claveB: string, numero: number, deNuevo: boolean) => {
    const gen = generacion.current;
    enViaje.current.add(claveB);
    watchlistApi.pagina(lista.id, { ...pedidoDeVista, pagina: numero, por_pagina: POR_PEDIDO })
      .then(({ data }) => {
        if (gen === generacion.current) setBloques((antes) => (deNuevo ? { [claveB]: data } : recortar({ ...antes, [claveB]: data })));
      })
      .catch(() => {
        // Si ya se veía (se estaba pidiendo de nuevo), queda lo que había.
        if (gen === generacion.current) {
          setBloques((antes) => (antes[claveB] && antes[claveB] !== "error" ? antes : recortar({ ...antes, [claveB]: "error" })));
        }
      })
      .finally(() => {
        if (gen === generacion.current) enViaje.current.delete(claveB);
      });
  }, [lista.id, pedidoDeVista]);

  // Lo que falta se pide (una vez).
  useEffect(() => {
    if (bloque || enViaje.current.has(claveDelPedido)) return;
    traer(claveDelPedido, pedido, false);
  }, [bloque, claveDelPedido, pedido, traer]);

  // La página volvió a pedir la lista (se guardó o se borró algo): lo que se
  // ve se pide de nuevo y, mientras llega, queda lo de antes.
  const versionPedida = useRef(version);
  useEffect(() => {
    if (version === versionPedida.current) return;
    versionPedida.current = version;
    generacion.current += 1;
    enViaje.current.clear();
    traer(claveDelPedido, pedido, true);
  }, [version, claveDelPedido, pedido, traer]);

  function reintentar() {
    setBloques(({ [claveDelPedido]: _fallido, ...resto }) => resto);
  }

  // Mientras llega una página nueva queda a la vista la de antes, un poco más
  // clara: la persona ve que tocó y que está cargando.
  const actual = bloque && bloque !== "error" ? bloque : null;
  const [mostrada, setMostrada] = useState<{ datos: PaginaDeLaLista; desde: number } | null>(null);
  if (actual && (mostrada?.datos !== actual || mostrada.desde !== desde)) setMostrada({ datos: actual, desde });
  const aLaVista = actual ? { datos: actual, desde } : mostrada;
  const cargando = !actual && bloque !== "error";
  const datos = aLaVista?.datos ?? null;
  const total = datos?.total ?? 0;
  const paginas = paginasDe(total);
  // Si la página ya no existe (se borraron productos mientras tanto), la última.
  if (actual && paginaPedida > paginasDe(actual.total)) setPag({ clave, n: paginasDe(actual.total) });
  useEffect(() => {
    if (actual) onTotal?.(clave, actual.total);
  }, [actual, clave, onTotal]);

  const relaciones = aLaVista ? aLaVista.datos.relaciones.slice(aLaVista.desde, aLaVista.desde + POR_PAGINA) : [];
  // Los productos de cada relación, agrupados una sola vez por pedido.
  const porRelacion = useMemo(() => agruparPorRelacion(datos?.items ?? []), [datos]);

  // Lo que propone la base viva de productos para las relaciones de la página (31/12/2026), solo a quien lo puede
  // sumar (el dueño, con la lista activa). Se pide aparte y después de la página: si tarda o falla, la lista se ve
  // igual y sin sugerencias. Lo de las páginas ya vistas queda (volver a una no espera).
  const conSugerencias = propia && activa;
  const [sugeridas, setSugeridas] = useState<SugerenciasPorRelacion>({});
  const [sugerenciaOcupada, setSugerenciaOcupada] = useState<string | null>(null);
  const relacionesDeLaBase = conSugerencias ? relacionesParaPedir(relaciones.map((r) => r.id)) : "";
  useEffect(() => {
    if (!relacionesDeLaBase) return;
    let vivo = true;
    relacionadosApi.sugerencias(lista.id, relacionesDeLaBase)
      .then(({ data }) => { if (vivo) setSugeridas((antes) => conLasQueLlegaron(antes, relacionesDeLaBase, data.sugerencias)); })
      .catch(() => { /* sin sugerencias: lo demás se ve igual */ });
    return () => { vivo = false; };
  }, [relacionesDeLaBase, lista.id, version]);
  const sueltos = datos?.sueltos ?? [];
  const deLaLista = datos?.cadenas ?? [];
  const cantidadRelaciones = datos?.cantidad_relaciones ?? lista.cantidad_relaciones;
  const conFiltros = (!!onVista && cantidadRelaciones > 0) || deLaLista.some((c) => CON_SUCURSAL.has(c.tienda));
  const arriba = useRef<HTMLDivElement>(null);
  function irA(n: number) {
    setPag({ clave, n: Math.min(Math.max(1, n), paginas) });
    arriba.current?.scrollIntoView({ block: "start" });
  }

  // «Mi surtido», entera, para «¿Dónde conviene comprar?» (es chica: hasta TOPE_SURTIDO_ENTERO).
  const surtidoEntero = surtido && lista.cantidad_items <= TOPE_SURTIDO_ENTERO;
  const [entera, setEntera] = useState<ProductosDeLista | null>(null);
  useEffect(() => {
    if (!surtidoEntero) return;
    let vivo = true;
    watchlistApi.lista(lista.id)
      .then(({ data }) => { if (vivo) setEntera({ items: data.items, relaciones: data.relaciones ?? [] }); })
      .catch(() => { /* sin el panel: lo demás se ve igual */ });
    return () => { vivo = false; };
  }, [surtidoEntero, lista.id, version]);

  /** Lo que se ve, cambiado (después de actualizar, revisar fotos, borrar o la cantidad), y lo mismo en «Mi surtido» entera. */
  function cambiarLoQueSeVe(enLaPagina: (b: PaginaDeLaLista) => PaginaDeLaLista, enLaEntera: (e: ProductosDeLista) => ProductosDeLista) {
    setBloques((antes) => {
      const b = antes[claveDelPedido];
      return b && b !== "error" ? { ...antes, [claveDelPedido]: enLaPagina(b) } : antes;
    });
    setEntera((e) => (e ? enLaEntera(e) : e));
  }

  function conRelacion(relacion: Relacion, items: WatchlistItem[]) {
    const poner = <T extends { relaciones: Relacion[]; items: WatchlistItem[] }>(x: T): T => ({
      ...x,
      relaciones: x.relaciones.map((r) => (r.id === relacion.id ? relacion : r)),
      items: [...x.items.filter((it) => it.relacion_id !== relacion.id), ...items],
    });
    cambiarLoQueSeVe(poner, poner);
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
    const cuantos = (porRelacion.get(rel.id) ?? []).length;
    if (!(await preguntar({
      texto: t("precios.relacionados.borrarPregunta", { codigo: rel.codigo }),
      detalle: t("precios.relacionados.borrarDetalle", { count: cuantos }),
      si: t("precios.relacionados.borrar"),
      peligro: true,
    }))) return;
    setOcupada({ id: rel.id, que: "borrar" });
    try {
      await relacionadosApi.borrar(rel.id);
      // Se va al toque; después se vuelve a pedir lo que se ve (con las cuentas al día).
      const sacar = <T extends { relaciones: Relacion[]; items: WatchlistItem[] }>(x: T): T => ({
        ...x, relaciones: x.relaciones.filter((r) => r.id !== rel.id), items: x.items.filter((it) => it.relacion_id !== rel.id),
      });
      cambiarLoQueSeVe(sacar, sacar);
      onRecargar();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorBorrar")));
    } finally {
      setOcupada(null);
    }
  }

  async function cambiarCantidad(rel: Relacion, cantidad: number): Promise<boolean> {
    try {
      const { data } = await relacionadosApi.cantidad(rel.id, cantidad);
      const poner = <T extends { relaciones: Relacion[] }>(x: T): T => ({
        ...x, relaciones: x.relaciones.map((r) => (r.id === rel.id ? { ...r, cantidad: data.cantidad } : r)),
      });
      cambiarLoQueSeVe(poner, poner);
      return true;
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.conviene.errorCantidad")));
      return false;
    }
  }

  async function sacarItem(itemId: number) {
    try {
      await watchlistApi.eliminarItem(itemId);
      const sacar = <T extends { items: WatchlistItem[] }>(x: T): T => ({ ...x, items: x.items.filter((it) => it.id !== itemId) });
      cambiarLoQueSeVe(sacar, sacar);
      onRecargar();
    } catch {
      toast.error(t("precios.listas.itemDeleteError"));
    }
  }

  // «Es el mismo» en un par «para revisar» (02/01/2027): queda confirmado por la persona (en la lista, la ficha y la
  // base viva). Se ve al toque con lo que contesta el servidor; las cuentas no cambian (sigue siendo un par).
  async function confirmarPar(it: WatchlistItem) {
    try {
      const { data } = await relacionadosApi.esElMismo(it.id);
      conRelacion(data.relacion, data.items);
      toast.success(t("precios.relacionados.confirmado"));
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorConfirmar")));
    }
  }

  // «Es el mismo»: se guarda como lo que se elige en «Buscar gemelos» (con el precio de la sucursal de referencia
  // de la lista) y se ve al toque; después se vuelve a pedir lo que se ve, con las cuentas al día.
  async function esElMismo(rel: Relacion, s: SugerenciaDeLaBase) {
    setSugerenciaOcupada(s.id);
    try {
      const { data } = await relacionadosApi.guardar({ ti_sku: rel.ti_sku, watchlist_id: lista.id, productos: [paraGuardar(s)] });
      conRelacion(data.relacion, data.items);
      setSugeridas((antes) => sinSugerencia(antes, rel.id, s.id));
      toast.success(t("precios.relacionados.base.sumada", { codigo: rel.codigo }));
      onRecargar();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.base.errorSumar")));
    } finally {
      setSugerenciaOcupada(null);
    }
  }

  // «No es»: queda en la base (no se vuelve a proponer y Buscar precios lo aprende).
  async function noEs(rel: Relacion, s: SugerenciaDeLaBase) {
    setSugerenciaOcupada(s.id);
    try {
      await relacionadosApi.noEs(rel.id, s.id);
      setSugeridas((antes) => sinSugerencia(antes, rel.id, s.id));
      toast.success(t("precios.relacionados.base.descartada"));
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.base.errorNoEs")));
    } finally {
      setSugerenciaOcupada(null);
    }
  }

  // La primera vez, hasta que llega: cargando o, si no se pudo, para probar de nuevo.
  if (!datos) {
    return bloque === "error" ? (
      <div className="py-6 flex flex-col items-center gap-2 text-center">
        <p className="text-xs text-slate-500 dark:text-slate-400">{t("precios.listas.errorProductos")}</p>
        <button
          onClick={reintentar}
          className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-brand-600/10 text-brand-700 dark:text-brand-300 hover:bg-brand-600/20 transition-colors"
        >
          <RotateCcw size={13} />
          {t("precios.listas.reintentarProductos")}
        </button>
      </div>
    ) : (
      <div role="status" className="py-6 flex items-center justify-center gap-2 text-xs text-slate-400">
        <Loader2 size={14} className="animate-spin" />
        {t("precios.listas.cargandoProductos")}
      </div>
    );
  }
  if (cantidadRelaciones === 0 && (datos.items_sin_relacion ?? sueltos.length) === 0) {
    return <p className="text-xs text-slate-400 text-center py-6">{t("precios.relacionados.vacia")}</p>;
  }

  const pagina = Math.min(paginaPedida, paginas);
  return (
    <div ref={arriba} aria-busy={cargando} className="divide-y divide-slate-100 dark:divide-slate-800 scroll-mt-4">
      {surtido && (surtidoEntero ? (
        entera && <DondeConviene lista={{ ...lista, ...entera }} onRecargar={onRecargar} />
      ) : (
        <p className="px-4 sm:px-5 py-3 text-xs text-slate-500 dark:text-slate-400">
          {t("precios.relacionados.conviene.muyGrande", { tope: TOPE_SURTIDO_ENTERO })}
        </p>
      ))}
      {conFiltros && (
        <div className="px-4 sm:px-5 py-2.5">
          <button
            type="button"
            onClick={alternarFiltros}
            aria-expanded={filtrosAbiertos}
            title={t("precios.relacionados.filtrarAyuda")}
            className={`inline-flex items-center gap-1.5 text-[11px] font-semibold px-2.5 py-1 rounded-lg border transition-colors ${
              activos > 0
                ? "border-brand-500 bg-brand-600/10 text-brand-700 dark:border-brand-400 dark:text-brand-300"
                : "border-slate-200 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            <SlidersHorizontal size={12} aria-hidden />
            {activos > 0 ? t("precios.relacionados.filtrarActivos", { n: activos }) : t("precios.relacionados.filtrar")}
            <ChevronDown size={12} aria-hidden className={`transition-transform ${filtrosAbiertos ? "rotate-180" : ""}`} />
          </button>
        </div>
      )}
      {filtrosAbiertos && (
        <>
          {onVista && cantidadRelaciones > 0 && <BarraDeCadenas deLaLista={deLaLista} vista={vista} onVista={onVista} />}
          <BarraDeReferencia lista={lista} deLaLista={deLaLista} onRecargar={onRecargar} />
          {onVista && cantidadRelaciones > 0 && <BarraDeCoincidencia vista={vista} onVista={onVista} />}
        </>
      )}
      <Paginas actual={pagina} total={paginas} cantidad={total} onIr={irA} />
      {(buscado.trim() || vistaFiltra(vista)) && total === 0 && !cargando && (
        <p className="text-xs text-slate-500 dark:text-slate-400 text-center py-5">
          {t(buscado.trim() ? "precios.relacionados.sinResultados" : "precios.relacionados.sinResultadosCoincidencia")}
        </p>
      )}
      {relaciones.map((rel) => {
        const pares = porRelacion.get(rel.id) ?? [];
        const ocupadaAca = ocupada?.id === rel.id ? ocupada.que : null;
        const ti = { sku: rel.ti_sku, nombre: rel.ti_nombre, moneda: rel.ti_moneda, precio: rel.ti_precio, oferta: rel.ti_oferta,
                     foto_chica: rel.ti_foto, foto_grande: null, gtin: rel.ti_gtin, marca: rel.ti_marca };
        const avisa = avisaElProducto(lista, rel.id);
        return (
          <div key={rel.id} className={`px-4 sm:px-5 py-4 space-y-2.5 transition-opacity ${cargando ? "opacity-60" : ""}`}>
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
                  onConfirmar={propia && activa ? () => confirmarPar(it) : undefined}
                  marcada={!!cambiosDesde && cambioAvisado(lista, it, cambiosDesde)} surtido={surtido} />
              ))}
            </div>
            {pares.length === 0 && <p className="text-xs text-slate-400">{t("precios.relacionados.sinPares")}</p>}
            {conSugerencias && (sugeridas[String(rel.id)]?.length ?? 0) > 0 && (
              <SugerenciasDeLaBase
                sugerencias={sugeridas[String(rel.id)]}
                ocupada={sugerenciaOcupada}
                onEsElMismo={(s) => esElMismo(rel, s)}
                onNoEs={(s) => noEs(rel, s)}
              />
            )}
          </div>
        );
      })}
      <Paginas actual={pagina} total={paginas} cantidad={total} onIr={irA} />

      {sueltos.length > 0 && !buscado.trim() && vista.rangos.length === 0 && (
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
          {/* El servidor manda los primeros (TOPE_SUELTOS): de los otros, cuántos son. */}
          {(datos.items_sin_relacion ?? 0) > sueltos.length && (
            <p className="text-xs text-slate-500 dark:text-slate-400 py-1.5">
              {t("precios.relacionados.sinTiendaMas", { count: (datos.items_sin_relacion ?? 0) - sueltos.length })}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
