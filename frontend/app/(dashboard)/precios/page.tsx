"use client";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import * as XLSX from "xlsx";
import { preciosApi, type CotizacionDolar, type EquivalenteTiResponse, type ConversacionDePrecios, type MismoProductoResponse, type NoRespondio, type ProductoVivo } from "@/lib/api";
import { fMoneyByCurrency } from "@/lib/format";
import { extractErrorDetail } from "@/lib/errors";
import { horaDeActualizado } from "@/lib/precios/productosTi";
import {
  candidatosDe, codigosDe, compararPorPrecio, diferenciaConTi, hayOtraMoneda, hayVariasMonedas, listaCorta, precioActualTi, resumenSolo,
  soloLasCoincidencias, textoDiferencia,
} from "@/lib/precios/soloEste";
import { Search, ExternalLink, Loader2, TrendingDown, Store, AlertTriangle, BarChart3, ArrowRight, ChevronDown, ChevronUp, SlidersHorizontal, Check, Download, X, Filter, Crosshair, Undo2, Scale, ImageOff, Info } from "lucide-react";
import { toast } from "sonner";
import ComparisonModal from "@/components/precios/ComparisonModal";
import TotalesPorMarcaModal from "@/components/precios/TotalesPorMarcaModal";
import { CADENA_CONFIG, CADENA_CATEGORIA, CadenaBadge } from "@/components/precios/cadenaConfig";
import ValentinaEnPrecios, { type EventoDelChat } from "@/components/precios/ValentinaEnPrecios";
import { conversacionDeLaDireccion, fraseDeLaQueNoRespondio, listaConY, separarNoRespondieron, sumarSinRepetir } from "@/lib/precios/soporte";
import ValentinaTrabajando from "@/components/ValentinaTrabajando";
import { EtiquetasDeLaBase, LoDeLaBase } from "@/components/precios/DeLaBase";
import { aplicarAlDia, sinLoQueVuelve } from "@/lib/precios/deLaBase";
import SeguirButton from "@/components/precios/SeguirButton";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import { WatchlistsProvider } from "@/components/precios/WatchlistsContext";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { agruparEnFilas, etiquetaDelTamano, masBarato } from "@/lib/precios/masBarato";
import { estadoDelFiltro, type EstadoDelFiltro } from "@/lib/precios/filtroDeValentina";

const CATEGORIA_KEYS: Record<string, string> = {
  "Supermercados": "precios.categorias.supermercados",
  "Farmacia":       "precios.categorias.farmacia",
  "Electrónica":    "precios.categorias.electronica",
  "Hogar":          "precios.categorias.hogar",
  "Otros":          "precios.categorias.otros",
};

// Cadenas consultadas por defecto — debe reflejar _CADENAS_DEFAULT en
// backend/app/services/scraper/live_search.py (lo controla
// backend/tests/test_electrohogar_desde_la_oficina.py). LOi queda fuera de esta lista
// a propósito (ver comentario junto a sourceCadenas en el componente). Super en
// Casa y, desde el 29/12/2026, Electrohogar tampoco: no dejan entrar al servidor
// y se bajan desde la oficina (CADENAS_DESDE_LA_OFICINA).
const CADENAS_DEFAULT = ["Ta-Ta", "ElDorado", "GDU", "FarmaShop", "Botiga", "Pigalle", "Fama", "Stienda", "CoverCompany", "DIMM", "Zona Tecno", "AMV", "Estación Hogar", "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino", "Sodimac"];
const CADENAS_TODAS    = [...CADENAS_DEFAULT, "LOi"];

// Una fila de la lista de resultados — puede representar varias sucursales
// de la misma cadena agrupadas por tener el mismo precio para el mismo
// producto (ver `visibleGrouped` más abajo). Mismo patrón que ChartBarData
// en ComparisonModal.tsx, aplicado acá a la lista en sí (no a un gráfico).
interface GroupedProducto extends ProductoVivo {
  _sucursales: ProductoVivo[];
}

// «Solo este producto» (Ivan, 03/12/2026): Valentina busca el producto
// elegido en todas las cadenas elegidas y la lista queda solo con ese.
// `anterior` es la lista de antes, para «Volver a todos» sin buscar de nuevo.
interface SoloEste {
  elegido: ProductoVivo;
  // Para cortar el pedido si se busca otra cosa o se vuelve a la lista.
  ctrl: AbortController;
  buscando: boolean;
  respuesta: MismoProductoResponse | null;
  anterior: {
    results: ProductoVivo[];
    filterCadenas: Set<string>;
    filterSucursal: string | null;
    filterNombres: Set<string>;
    sortMode: "relevancia" | "precio-asc" | "precio-desc";
  };
}

// «Comparar con Tienda Inglesa»: el mismo producto en nuestro catálogo.
interface ComparacionTi {
  ctrl: AbortController;
  estado: "buscando" | "listo" | "error";
  respuesta: EquivalenteTiResponse | null;
  // Lo que dijo el servidor cuando falló (el 503 dice por qué no hay catálogo, 01/01/2027).
  detalle?: string;
}

// La foto de Tienda Inglesa viene directo de su servidor de fotos (como en
// «Productos Tienda Inglesa»); si no carga, un ícono en su lugar.
function FotoTi({ src, alt }: { src: string | null; alt: string }) {
  const [rota, setRota] = useState(false);
  if (!src || rota) {
    return (
      <div className="w-16 h-12 sm:w-20 sm:h-14 shrink-0 rounded-lg bg-white dark:bg-slate-800 flex items-center justify-center text-slate-300 dark:text-slate-600">
        <ImageOff size={18} aria-label="Sin foto" />
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- la foto viene directo del servidor de fotos de Tienda Inglesa
    <img src={src} alt={alt} loading="lazy" decoding="async" onError={() => setRota(true)}
      className="w-16 h-12 sm:w-20 sm:h-14 shrink-0 rounded-lg bg-white object-contain" />
  );
}

// ── Volver a una conversación con Valentina ──────────────────────────────────
// La campanita («Bruno, del Escuadrón, arregló FarmaShop: volvé a tu consulta») y el historial
// del chat llevan a /precios?conversacion=ID. Aparte y en un Suspense, como
// TarjetaEnLaDireccion en entregas: useSearchParams lo pide.
function ConversacionEnLaDireccion({ alVolver }: { alVolver: (id: number) => void }) {
  const id = conversacionDeLaDireccion(useSearchParams().get("conversacion"));
  useEffect(() => {
    if (id === null) return;
    // Se saca de la dirección: recargar después no repite la búsqueda vieja.
    window.history.replaceState(null, "", "/precios");
    alVolver(id);
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps -- una vez por conversación de la dirección
  return null;
}

// ── Skeleton ──────────────────────────────────────────────────────────────────

function SkeletonRow() {
  return (
    <div className="animate-pulse flex items-center gap-4 px-4 py-3 border-b border-slate-100 dark:border-slate-800 last:border-0">
      <div className="flex-1 space-y-1.5">
        <div className="h-3 bg-slate-100 dark:bg-slate-800 rounded w-1/2" />
        <div className="h-2.5 bg-slate-100 dark:bg-slate-800 rounded w-1/4" />
      </div>
      <div className="h-3 w-16 bg-slate-100 dark:bg-slate-800 rounded" />
      <div className="h-4 w-14 bg-slate-100 dark:bg-slate-800 rounded-full" />
      <div className="h-6 w-10 bg-slate-100 dark:bg-slate-800 rounded-lg" />
    </div>
  );
}

// ── Componente principal ──────────────────────────────────────────────────────

export default function PreciosPage() {
  const { t } = useTranslation();
  // Comparar con el producto de Tienda pide el permiso de los productos de
  // Tienda (Ivan, 14/12/2026: lo de Tienda no queda a la vista de cualquiera).
  const { user } = useCurrentUser();
  const puedeVerTi = hasPermission(user, "precios.productos_ti");
  // Valentina contesta con ai.precios (el que piden /precios/ia/…): sin él, su botón contestaba 403.
  const conValentina = hasPermission(user, "ai.precios");
  const [q,            setQ]            = useState("");
  const [loading,      setLoading]      = useState(false);
  const [streaming,    setStreaming]     = useState(false);
  const [results,      setResults]      = useState<ProductoVivo[] | null>(null);
  const [lastQuery,    setLastQuery]    = useState("");
  const [sortMode,       setSortMode]       = useState<"relevancia" | "precio-asc" | "precio-desc">("relevancia");
  const [filterCadenas,  setFilterCadenas]  = useState<Set<string>>(new Set());
  const [filterSucursal, setFilterSucursal] = useState<string | null>(null);
  // Filtro por nombre(s) exacto(s) de producto — multi-selección, alimentado
  // tanto por el modal de "índice de productos" (click manual) como por Don
  // Tino (onApplySeleccion, cuando el usuario le pide un filtro en lenguaje
  // natural). Independiente de filterCadenas/filterSucursal: se puede
  // combinar con ellos (ej. "este producto, pero solo en Ta-Ta"), los tres
  // entran en el mismo .filter() encadenado de `visible`.
  const [filterNombres,  setFilterNombres]  = useState<Set<string>>(new Set());
  const [showProductIndex, setShowProductIndex] = useState(false);
  const [panelFiltro,    setPanelFiltro]    = useState("");
  // Fila (agrupada) sobre la que se clickeó "×N sucursales" — abre el modal
  // que lista cada sucursal individual con su propio link y botón Seguir.
  const [sucursalesModalRow, setSucursalesModalRow] = useState<GroupedProducto | null>(null);
  const [cadenasDone,    setCadenasDone]    = useState<string[]>([]);
  const [cadenaErrors,   setCadenaErrors]   = useState<Record<string, string>>({});
  const [showChart,      setShowChart]      = useState(false);
  const [showDiagnostico, setShowDiagnostico] = useState(false);
  // Valentina revisa el conjunto completo de resultados una vez que todas las
  // cadenas terminaron (ver filtrar_relevancia_automatica en el backend) --
  // filtroListo solo pasa a true cuando el usuario confirma el modal de
  // totales, recién ahí se revela el listado real (ver render más abajo).
  const [filtroListo,    setFiltroListo]    = useState(false);
  const [conteoPorMarca, setConteoPorMarca] = useState<Record<string, number> | null>(null);
  // Si Valentina no pudo terminar de clasificar todo (falla de IA en alguna
  // tanda, o el filtro entero tiró excepción), items_filtrados trae eso sin
  // filtrar (fail-open, ver backend) y conteoPorMarca puede venir incompleto.
  // Cuántos precios (contando cada sucursal) se ven sin que Valentina los haya
  // revisado, y en qué quedó el filtro (lib/precios/filtroDeValentina.ts): con
  // «parcial» o «sin_filtrar» la lista lo dice con un cartel fijo, para no
  // presentar como filtrado lo que no lo está (Ivan, «aceite de girasol», 31/12).
  const [filtroSinRevisar, setFiltroSinRevisar] = useState(0);
  const [estadoFiltro, setEstadoFiltro] = useState<EstadoDelFiltro>("revisado");

  // Fuentes a consultar EN LA PRÓXIMA búsqueda (se elige antes de buscar, a
  // diferencia de filterCadenas que filtra resultados ya traídos). LOi queda
  // afuera por defecto: es un catálogo general sin relación con la mayoría de
  // los términos que se buscan acá, y consultarlo consume presupuesto de su
  // rate limit documentado (60 req/min) sin necesidad — que la persona lo
  // sume a propósito cuando de verdad busca algo que LOi podría vender.
  const [sourceCadenas, setSourceCadenas] = useState<Set<string>>(new Set(CADENAS_DEFAULT));
  const [queriedCadenas, setQueriedCadenas] = useState<string[]>(CADENAS_DEFAULT);
  const [showFuentes, setShowFuentes] = useState(false);

  const [solo, setSolo] = useState<SoloEste | null>(null);
  const [comparacionTi, setComparacionTi] = useState<ComparacionTi | null>(null);

  // Valentina como soporte (Ivan, 03/12/2026): las cadenas que no
  // respondieron en esta búsqueda (con el porqué), la conversación donde
  // quedó anotado y lo que se le manda al chat.
  const [noRespondieron, setNoRespondieron] = useState<NoRespondio[]>([]);
  const [conversacionId, setConversacionId] = useState<number | null>(null);
  const [eventoChat, setEventoChat] = useState<EventoDelChat | null>(null);
  const nEvento = useRef(0);
  const alChat = useCallback((e: { tipo: "reiniciar" } | { tipo: "valentina"; texto: string } | { tipo: "cargar"; conversacion: ConversacionDePrecios }) => {
    nEvento.current += 1;
    setEventoChat({ ...e, n: nEvento.current } as EventoDelChat);
  }, []);
  const [cotizacion, setCotizacion] = useState<CotizacionDolar | null>(null);
  // La base viva (Ivan, 31/12/2026): lo que ya se sabía que sirve para esta búsqueda se ve enseguida,
  // mientras Valentina busca en las cadenas, con el precio de ahora apenas llega (baseAlDia).
  const [deLaBase, setDeLaBase] = useState<ProductoVivo[]>([]);
  const [baseAlDia, setBaseAlDia] = useState(false);

  const inputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const fuentesRef = useRef<HTMLDivElement>(null);

  // `opciones.conversacion`: se repite la búsqueda de una conversación con
  // Valentina (al volver por la campanita o el historial): lo pendiente se completa
  // ahí. Sin ella, es una búsqueda nueva y el chat empieza de cero.
  const buscar = useCallback(async (term: string, opciones?: { cadenas?: string[]; conversacion?: number }) => {
    const termino = term.trim();
    if (termino.length < 2) return;

    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    // Una búsqueda nueva deja de lado «Solo este producto».
    solo?.ctrl.abort();
    comparacionTi?.ctrl.abort();
    setSolo(null);
    setComparacionTi(null);

    setLoading(true);
    setStreaming(false);
    setResults([]);
    setLastQuery(termino);
    setFilterCadenas(new Set());
    setFilterSucursal(null);
    setFilterNombres(new Set());
    setPanelFiltro("");
    setSortMode("relevancia");
    setCadenasDone([]);
    setCadenaErrors({});
    setFiltroListo(false);
    setConteoPorMarca(null);
    setFiltroSinRevisar(0);
    setEstadoFiltro("revisado");
    setNoRespondieron([]);
    const conversacion = opciones?.conversacion ?? null;
    setConversacionId(conversacion);
    if (conversacion === null) alChat({ tipo: "reiniciar" });

    const activas = opciones?.cadenas && opciones.cadenas.length > 0 ? opciones.cadenas : Array.from(sourceCadenas);
    setQueriedCadenas(activas);
    setDeLaBase([]);
    setBaseAlDia(false);

    try {
      const response = await preciosApi.buscarVivoStream(termino, ctrl.signal, activas, conversacion);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);

      const reader  = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer    = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop()!;

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const payload = line.slice(6).trim();
          if (!payload) continue;
          try {
            const data = JSON.parse(payload);
            if (data.done) {
              setLoading(false);
              setStreaming(false);
              // Valentina ya revisó el conjunto completo del lado del backend
              // (ver filtrar_relevancia_automatica) -- se reemplazan los
              // resultados acumulados por la lista ya filtrada y se muestra el
              // modal de totales antes de revelar el listado. Si por algún
              // motivo no vino la lista filtrada (ej. timeout), se pasa
              // directo sin modal en vez de dejar la pantalla de "trabajando"
              // colgada para siempre, pero diciendo que no se filtró.
              const sinRevisar = Number(data.sin_revisar) || 0;
              setFiltroSinRevisar(sinRevisar);
              setEstadoFiltro(estadoDelFiltro({
                itemsFiltrados: data.items_filtrados, falloParcial: !!data.fallo_parcial, sinRevisar,
                total: data.items_filtrados?.length ?? 0, error: data.error,
              }));
              if (data.items_filtrados) {
                setResults(data.items_filtrados as ProductoVivo[]);
                setConteoPorMarca(data.conteo_por_marca ?? {});
              } else {
                setFiltroListo(true);
              }
              // Las que no respondieron (no es lo mismo que «no lo tiene») y lo
              // que dice Valentina: qué trajo, qué falló y que quedó anotado.
              setNoRespondieron((data.no_respondieron ?? []) as NoRespondio[]);
              if (data.conversacion_id) setConversacionId(data.conversacion_id as number);
              // «mensaje_tina»: el nombre de antes de Valentina, en lo que manda el servidor.
              if (data.mensaje_tina) alChat({ tipo: "valentina", texto: data.mensaje_tina as string });
            } else if (data.base === true) {
              // Lo que ya se conocía (la base viva): llega antes que cualquier cadena.
              setDeLaBase((data.items ?? []) as ProductoVivo[]);
            } else if (data.base_al_dia) {
              // Sus precios, leídos recién yendo directo a cada producto; sin los que ya no están.
              setDeLaBase((prev) => aplicarAlDia(prev, (data.items ?? []) as ProductoVivo[], (data.muertos ?? []) as string[]));
              setBaseAlDia(true);
            } else if (data.cadena !== undefined) {
              setStreaming(true);
              setLoading(false);
              setCadenasDone((prev) => [...prev, data.cadena]);
              setResults((prev) => [...(prev ?? []), ...(data.items as ProductoVivo[])]);
              if (data.error) {
                // El porqué en palabras simples («no deja entrar al servidor de la plataforma»), no el error técnico.
                setCadenaErrors((prev) => ({ ...prev, [data.cadena]: data.falla?.motivo ?? data.error }));
              }
            }
          } catch { /* línea incompleta */ }
        }
      }
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      toast.error(t("precios.searchError"));
      setResults((prev) => prev ?? []);
      setEstadoFiltro("sin_filtrar"); // lo que llegó antes del error no pasó por Valentina
      setFiltroListo(true);
    } finally {
      setLoading(false);
      setStreaming(false);
    }
  }, [sourceCadenas, solo, comparacionTi, alChat]);

  useEffect(() => { inputRef.current?.focus(); }, []);

  // Volver a una conversación (campanita o historial): se carga lo que se
  // habló, se ponen la búsqueda y las fuentes de entonces y se repite, para
  // que Valentina complete lo que había quedado pendiente.
  const volverAConversacion = useCallback(async (id: number) => {
    try {
      const { data } = await preciosApi.conversacion(id);
      setQ(data.termino);
      if (data.cadenas.length > 0) setSourceCadenas(new Set(data.cadenas));
      alChat({ tipo: "cargar", conversacion: data });
      buscar(data.termino, { cadenas: data.cadenas, conversacion: data.id });
    } catch {
      toast.error(t("precios.soporte.conversacionNoEsta"));
    }
  }, [buscar, alChat, t]);

  // Lo que Valentina completó desde el chat (una cadena que volvió a andar). Con la base viva, lo
  // que se veía de esa cadena con su precio guardado se cambia por lo que trajo ahora (id_base).
  const sumarLoCompletado = useCallback((nuevos: ProductoVivo[], completadas: string[]) => {
    setResults((prev) => sumarSinRepetir(sinLoQueVuelve(prev ?? [], nuevos), nuevos));
    setNoRespondieron((prev) => prev.filter((c) => !completadas.includes(c.cadena)));
    setCadenaErrors((prev) => Object.fromEntries(Object.entries(prev).filter(([c]) => !completadas.includes(c))));
    setCadenasDone((prev) => Array.from(new Set([...prev, ...completadas])));
  }, []);

  // Pesos y dólares en la misma lista: para ordenar por precio sin mezclarlos
  // hace falta la cotización del BROU (la del gráfico). Si no llega, se
  // ordena primero en pesos y después en dólares (compararPorPrecio).
  const variasMonedas = !!results && hayVariasMonedas(results);
  useEffect(() => {
    if (!variasMonedas || cotizacion) return;
    preciosApi.cotizacionDolar()
      .then(({ data: c }) => setCotizacion(c))
      .catch(() => { /* sin cotización: primero pesos, después dólares */ });
  }, [variasMonedas, cotizacion]);

  // Cerrar el panel de fuentes al hacer clic afuera.
  useEffect(() => {
    if (!showFuentes) return;
    const onClick = (e: MouseEvent) => {
      if (fuentesRef.current && !fuentesRef.current.contains(e.target as Node)) {
        setShowFuentes(false);
      }
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [showFuentes]);

  function toggleFuente(c: string) {
    setSourceCadenas((prev) => {
      const next = new Set(prev);
      next.has(c) ? next.delete(c) : next.add(c);
      return next;
    });
  }

  // Multi-selección: los chips se van sumando entre sí — solo "Todas" los apaga
  // a todos de una. Vacío = mostrar todas las cadenas.
  function toggleCadena(c: string) {
    setFilterCadenas((prev) => {
      const next = new Set(prev);
      next.has(c) ? next.delete(c) : next.add(c);
      return next;
    });
    setFilterSucursal(null);
  }

  // Selección desde el modal de "índice de productos" (nombresUnicos más
  // abajo) — multi-selección, suma/saca nombres del filtro (mismo patrón que
  // toggleCadena). A propósito NO toca filterCadenas/filterSucursal:
  // combinarlos es válido ("estos productos puntuales, pero solo en Ta-Ta").
  function toggleNombre(nombre: string) {
    setFilterNombres((prev) => {
      const next = new Set(prev);
      next.has(nombre) ? next.delete(nombre) : next.add(nombre);
      return next;
    });
  }

  // ── «Solo este producto» (Ivan, 03/12/2026) ──────────────────────────────
  // Valentina busca el producto de esa fila en las cadenas elegidas en
  // «Fuentes» (primero por código de barras, sin IA; si no alcanza, comparando
  // marca, modelo y tamaño) y la lista queda solo con ese producto.
  // useCallback: se pasa a cada fila de la lista.
  const soloEsteProducto = useCallback(async (p: GroupedProducto) => {
    if (!results || !p.nombre || solo?.buscando) return;
    comparacionTi?.ctrl.abort();
    const ctrl = new AbortController();
    const anterior = { results, filterCadenas, filterSucursal, filterNombres, sortMode };
    // El código puede venir en otra sucursal de la misma fila.
    const elegido: ProductoVivo = { ...p, barcode: p._sucursales.find((s) => s.barcode)?.barcode ?? p.barcode };
    setComparacionTi(null);
    setSolo({ elegido, ctrl, buscando: true, respuesta: null, anterior });
    try {
      const { data } = await preciosApi.mismoProducto(
        { tienda: elegido.tienda, nombre: p.nombre, marca: elegido.marca, barcode: elegido.barcode },
        candidatosDe(results),
        Array.from(sourceCadenas),
        ctrl.signal,
      );
      if (ctrl.signal.aborted) return;
      const nuevos: ProductoVivo[] = data.nuevos;
      setResults(soloLasCoincidencias(results, data.coincidencias, nuevos));
      setFilterCadenas(new Set());
      setFilterSucursal(null);
      setFilterNombres(new Set());
      setSortMode("precio-asc");
      setSolo({ elegido, ctrl, buscando: false, respuesta: data, anterior });
    } catch {
      if (ctrl.signal.aborted) return;
      toast.error(t("precios.solo.error"));
      setSolo(null);
    }
  }, [results, solo, comparacionTi, filterCadenas, filterSucursal, filterNombres, sortMode, sourceCadenas, t]);

  // «Volver a todos»: la lista de antes, tal cual, sin buscar de nuevo.
  function volverATodos() {
    solo?.ctrl.abort();
    comparacionTi?.ctrl.abort();
    if (solo) {
      setResults(solo.anterior.results);
      setFilterCadenas(solo.anterior.filterCadenas);
      setFilterSucursal(solo.anterior.filterSucursal);
      setFilterNombres(solo.anterior.filterNombres);
      setSortMode(solo.anterior.sortMode);
    }
    setSolo(null);
    setComparacionTi(null);
  }

  // «Comparar con Tienda Inglesa»: el mismo producto en nuestro catálogo, por
  // los códigos de barras de lo encontrado o, si no, confirmado por Valentina.
  async function compararConTi() {
    if (!solo || solo.buscando || !results) return;
    comparacionTi?.ctrl.abort();
    const ctrl = new AbortController();
    setComparacionTi({ ctrl, estado: "buscando", respuesta: null });
    try {
      const marca = solo.elegido.marca ?? results.find((r) => r.marca)?.marca ?? null;
      const { data } = await preciosApi.equivalenteTi(solo.elegido.nombre ?? "", marca, codigosDe(results), ctrl.signal);
      if (ctrl.signal.aborted) return;
      setComparacionTi({ ctrl, estado: "listo", respuesta: data });
      // Para comparar precios en otra moneda hace falta la cotización del BROU.
      if (data.producto && !cotizacion && hayOtraMoneda(results, data.producto.moneda)) {
        preciosApi.cotizacionDolar()
          .then(({ data: c }) => setCotizacion(c))
          .catch(() => { /* sin cotización esas filas no muestran la diferencia */ });
      }
    } catch (err) {
      if (ctrl.signal.aborted) return;
      setComparacionTi({ ctrl, estado: "error", respuesta: null, detalle: extractErrorDetail(err, "") || undefined });
    }
  }

  const productoTi = comparacionTi?.respuesta?.producto ?? null;
  const precioTi = productoTi ? precioActualTi(productoTi) : null;
  const resumen = solo?.respuesta ? resumenSolo(solo.respuesta) : null;
  const etiquetas = (lista: string[]) => lista.map((c) => CADENA_CONFIG[c]?.label ?? c);
  // «FarmaShop, Botiga, Pigalle, Fama y 14 más»: con 19 cadenas la lista entera no entra.
  const nombresDeCadenas = (lista: string[]) => {
    const { visibles, resto } = listaCorta(etiquetas(lista));
    return visibles.join(", ") + (resto > 0 ? ` ${t("precios.solo.yMas", { count: resto })}` : "");
  };

  // Conteo por cadena una sola vez — se reusa para ordenar los chips (más
  // resultados primero, mucho más útil que orden alfabético con 13 cadenas) y
  // para pintar el número en cada chip sin recalcular un .filter() por chip.
  //
  // Cuenta filas como las de la lista (las sucursales con el mismo precio son
  // una), igual que «Todas (N)»: contaban sucursales sueltas y decían
  // «Devoto · 3313» con «Todas (524)» (H-168).
  const filasDeTodo = results ? agruparEnFilas(results) : [];
  const filasDeResultados = filasDeTodo.length;
  const cadenaCounts = results
    ? filasDeTodo.reduce<Record<string, number>>((acc, r) => {
        acc[r.tienda] = (acc[r.tienda] ?? 0) + 1;
        return acc;
      }, {})
    : {};
  const cadenas = results
    ? Object.keys(cadenaCounts).sort((a, b) => cadenaCounts[b] - cadenaCounts[a])
    : [];

  // Agrupadas por rubro — con 11-13 cadenas activas, un solo renglón sin
  // orden temático era imposible de escanear. Orden dentro de cada grupo se
  // mantiene por cantidad (heredado de `cadenas`).
  const CATEGORIA_ORDEN = ["Supermercados", "Farmacia", "Electrónica", "Hogar"];
  const cadenasPorCategoria = [...CATEGORIA_ORDEN, "Otros"]
    .map((categoria) => ({
      categoria,
      items: cadenas.filter((c) => (CADENA_CATEGORIA[c] ?? "Otros") === categoria),
    }))
    .filter((g) => g.items.length > 0);

  // Sucursales disponibles según las cadenas activas (solo las que tienen nombre).
  // Agrupadas por cadena — Ta-Ta y El Dorado usan nombres de departamento (ej.
  // "Montevideo", "Maldonado") que se repiten entre sí, así que la clave del filtro
  // es "cadena||nombre" y no el nombre solo, para no mezclar sucursales de cadenas distintas.
  const sucursalKey = (r: ProductoVivo) => `${r.tienda}||${r.sucursal_nombre}`;
  const sucursalesPorCadena = results
    ? (() => {
        const vistos = new Set<string>();
        const lista: { key: string; tienda: string; nombre: string }[] = [];
        for (const r of results) {
          if (!r.sucursal_nombre) continue;
          if (filterCadenas.size > 0 && !filterCadenas.has(r.tienda)) continue;
          const key = sucursalKey(r);
          if (vistos.has(key)) continue;
          vistos.add(key);
          lista.push({ key, tienda: r.tienda, nombre: r.sucursal_nombre });
        }
        lista.sort((a, b) =>
          (CADENA_CONFIG[a.tienda]?.label ?? a.tienda).localeCompare(CADENA_CONFIG[b.tienda]?.label ?? b.tienda) ||
          a.nombre.localeCompare(b.nombre)
        );
        return lista;
      })()
    : [];

  const sucursalGroups: { tienda: string; items: typeof sucursalesPorCadena }[] = [];
  for (const s of sucursalesPorCadena) {
    const grupo = sucursalGroups.find((g) => g.tienda === s.tienda);
    if (grupo) grupo.items.push(s);
    else sucursalGroups.push({ tienda: s.tienda, items: [s] });
  }

  const visible = results
    ? [...results]
        .filter((r) => filterCadenas.size === 0 || filterCadenas.has(r.tienda))
        .filter((r) => !filterSucursal || sucursalKey(r) === filterSucursal)
        .filter((r) => filterNombres.size === 0 || (!!r.nombre && filterNombres.has(r.nombre)))
        .sort((a, b) => {
          // Por precio sin mezclar monedas: U$S 539 no es más barato que $ 600.
          if (sortMode === "relevancia") {
            if (b.relevancia !== a.relevancia) return b.relevancia - a.relevancia;
            return compararPorPrecio(a, b, "asc", cotizacion);
          }
          return compararPorPrecio(a, b, sortMode === "precio-asc" ? "asc" : "desc", cotizacion);
        })
    : [];

  // Agrupa `visible` por (cadena, producto, precio, moneda) para pintar la
  // lista: varias sucursales de la misma cadena con el mismo precio para el
  // mismo producto comparten una sola fila (`_sucursales`), con un botón
  // "×N" que abre un modal listando cada sucursal — mismo patrón que
  // ComparisonModal.tsx aplica al gráfico comparativo, acá aplicado a la
  // lista de resultados en sí (no a un gráfico). Achica listas de cadenas
  // con muchas sucursales (Disco/Devoto/Géant, o cualquiera con datos por
  // sucursal) sin perder ningún dato — cada fila colapsada guarda el detalle
  // completo en `_sucursales` para el modal.
  //
  // Filas sin precio (precio === null) NUNCA se agrupan entre sí — "mismo
  // precio" no aplica ahí, agruparlas mezclaría productos sin relación.
  const visibleGrouped: GroupedProducto[] = agruparEnFilas(visible);

  // Índice de nombres de producto únicos, para el panel lateral — se arma
  // sobre `results` crudo (no `visible`) a propósito, así siempre muestra el
  // universo completo sin importar qué chips de cadena/sucursal estén
  // activos en ese momento. Clickear un nombre ahí filtra `visible` a ese
  // producto exacto en TODAS las cadenas donde aparezca (ver toggleNombre) —
  // pensado para acotar de "una cadena a la vez" a "este producto puntual,
  // dondequiera que esté". Ordenado por cantidad de cadenas distintas que lo
  // tienen — más cadenas primero, porque es la señal más fuerte de "esto es
  // el mismo producto en varios lados" (empate: alfabético).
  const nombresUnicos = results
    ? (() => {
        const conteo = new Map<string, { nombre: string; count: number; cadenas: Set<string> }>();
        for (const r of results) {
          if (!r.nombre) continue;
          const entry = conteo.get(r.nombre) ?? { nombre: r.nombre, count: 0, cadenas: new Set<string>() };
          entry.count++;
          entry.cadenas.add(r.tienda);
          conteo.set(r.nombre, entry);
        }
        return Array.from(conteo.values()).sort(
          (a, b) => b.cadenas.size - a.cadenas.size || a.nombre.localeCompare(b.nombre)
        );
      })()
    : [];

  // Exporta exactamente lo que se ve en pantalla (respeta filtros/orden activos).
  function handleExportExcel() {
    const rows = visible.map((r) => ({
      Cadena:    CADENA_CONFIG[r.tienda]?.label ?? r.tienda,
      Producto:  r.nombre ?? "—",
      Marca:     r.marca ?? "—",
      Precio:    r.precio ?? "",
      Moneda:    r.moneda ?? "UYU",
      "Precio lista": r.precio_lista ?? "",
      Sucursal:  r.sucursal_nombre ?? "—",
      Categoría: r.categoria ?? "—",
      SKU:       r.sku ?? "—",
      URL:       r.url,
    }));
    const ws = XLSX.utils.json_to_sheet(rows);
    ws["!cols"] = [
      { wch: 16 }, { wch: 40 }, { wch: 16 }, { wch: 10 }, { wch: 8 },
      { wch: 12 }, { wch: 24 }, { wch: 16 }, { wch: 16 }, { wch: 40 },
    ];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Precios");
    const fecha = new Date().toISOString().slice(0, 10);
    const nombreQuery = q.trim().replace(/[^a-zA-Z0-9]+/g, "_").slice(0, 40) || "busqueda";
    XLSX.writeFile(wb, `precios_${nombreQuery}_${fecha}.xlsx`);
  }

  // "Más barato": de lo que se ve, en la misma moneda que el más relevante y,
  // si la búsqueda dice un tamaño, de ese tamaño (H-168, ver lib/precios/masBarato.ts).
  // Con una parte sin revisar, «Más barato» podría ser justo lo que no se buscó
  // (en la prueba ganaba el aceite de soja): sin revisar todo, no se destaca nada.
  const cheapest = results && estadoFiltro === "revisado" ? masBarato(visible, lastQuery) : undefined;
  // Si se filtró por tamaño, el renglón lo dice: «Más barato en 1 kg».
  const tamanoDelMasBarato = etiquetaDelTamano(lastQuery);
  const hasResults = results !== null && results.length > 0;
  const hasSearched = results !== null; // true aunque haya 0 resultados
  const isActive   = hasSearched || loading || streaming;

  // Cadenas sin datos (0 resultados, sin respuesta, o error) — se agrupan
  // detrás de un toggle en vez de mezclarse con los chips de filtro reales,
  // que ya son 11-13 y no dan abasto visualmente si se suma todo junto.
  //
  // "GDU" es una fuente paraguas (el backend consulta Disco+Devoto+Géant de
  // una), pero cada producto vuelve etiquetado con su tienda real — "GDU"
  // como string nunca aparece en un resultado. Sin este caso especial, "GDU"
  // siempre se marcaba como "sin resultado" aunque Disco/Devoto/Géant sí
  // hubieran traído productos, porque la comparación literal contra "GDU"
  // nunca daba match.
  const GDU_MIEMBROS = ["Disco", "Devoto", "Geant"];
  const cadenasSinResultado = !streaming && hasSearched
    ? cadenasDone.filter((c) => {
        if (cadenaErrors[c]) return false;
        if (c === "GDU") return !GDU_MIEMBROS.some((m) => cadenas.includes(m));
        return !cadenas.includes(c);
      })
    : [];
  const cadenasSinRespuesta = !streaming && hasSearched
    ? queriedCadenas.filter((c) => !cadenasDone.includes(c) && !cadenaErrors[c])
    : [];
  const cadenasConError = !streaming && hasSearched ? Object.keys(cadenaErrors) : [];
  const totalDiagnostico = cadenasSinResultado.length + cadenasSinRespuesta.length + cadenasConError.length;

  return (
    /* h-full + flex-col hace que la página ocupe exactamente el viewport sin crecer */
    <WatchlistsProvider>
    <div className="h-full flex flex-col gap-3 max-w-4xl mx-auto">

      {/* ── Barra de búsqueda ──────────────────────────────────────────────── */}
      <div className={`shrink-0 transition-all duration-500 ${isActive ? "" : "mt-16"}`}>
        {!hasSearched && !loading && !streaming && (
          <div className="text-center mb-6">
            <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-brand-600/10 mb-3">
              <Search size={22} className="text-brand-600" />
            </div>
            <h1 className="text-3xl font-bold text-slate-900 dark:text-slate-100">{t("precios.title")}</h1>
            <p className="text-slate-500 dark:text-slate-400 mt-2 text-sm">
              {t("precios.subtitle")}
            </p>
          </div>
        )}
        {isActive && (
          <div className="flex items-center gap-3 mb-3">
            <Search size={16} className="text-brand-600 shrink-0" />
            <h1 className="text-lg font-bold text-slate-900 dark:text-slate-100">{t("precios.title")}</h1>
          </div>
        )}

        <form onSubmit={(e) => { e.preventDefault(); buscar(q); }} className="relative group">
          <Search size={17} className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400 group-focus-within:text-brand-500 transition-colors" />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t("precios.searchPlaceholder")}
            className="w-full pl-11 pr-32 py-3 text-sm rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500/40 focus:border-brand-500 shadow-sm transition-all"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || q.trim().length < 2}
            className="absolute right-2 top-1/2 -translate-y-1/2 px-4 py-1.5 rounded-lg bg-brand-600 text-white text-sm font-medium hover:bg-brand-700 disabled:opacity-40 disabled:cursor-not-allowed transition-all flex items-center gap-2"
          >
            {loading ? <Loader2 size={13} className="animate-spin" /> : <Search size={13} />}
            {loading ? t("precios.searching") : t("precios.search")}
          </button>
        </form>

        {/* Fuentes a consultar — elegido ANTES de buscar (a diferencia de los
            chips de filtro, que filtran resultados ya traídos). */}
        <div className="relative mt-2" ref={fuentesRef}>
          <button
            type="button"
            onClick={() => setShowFuentes((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700 hover:border-slate-300 dark:hover:border-slate-600 transition-colors"
          >
            <SlidersHorizontal size={12} />
            {t("precios.sources")} ({sourceCadenas.size}/{CADENAS_TODAS.length})
          </button>

          {showFuentes && (
            <div className="absolute z-20 mt-2 w-72 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wide">
                  {t("precios.sourcesTitle")}
                </span>
                <button
                  type="button"
                  onClick={() => setSourceCadenas(new Set(CADENAS_DEFAULT))}
                  className="text-[11px] text-brand-600 hover:underline"
                >
                  {t("precios.sourcesReset")}
                </button>
              </div>

              {[...CATEGORIA_ORDEN, "Otros"].map((categoria) => {
                const items = CADENAS_TODAS.filter((c) => (CADENA_CATEGORIA[c] ?? "Otros") === categoria);
                if (items.length === 0) return null;
                return (
                  <div key={categoria}>
                    <span className="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wide">
                      {CATEGORIA_KEYS[categoria] ? t(CATEGORIA_KEYS[categoria]) : categoria}
                    </span>
                    <div className="flex flex-wrap gap-1.5 mt-1">
                      {items.map((c) => {
                        const cfg = CADENA_CONFIG[c];
                        const active = sourceCadenas.has(c);
                        return (
                          <button
                            key={c}
                            type="button"
                            onClick={() => toggleFuente(c)}
                            className={`inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-full font-medium transition-all ${
                              active
                                ? `${cfg?.dot ?? "bg-slate-500"} text-white`
                                : "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400 hover:bg-slate-200 dark:hover:bg-slate-700"
                            }`}
                          >
                            {active && <Check size={10} />}
                            {cfg?.label ?? c}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}

              <p className="text-[10px] text-slate-400 dark:text-slate-500 pt-1.5 border-t border-slate-100 dark:border-slate-800">
                {t("precios.sourcesLoiNote")}
              </p>
            </div>
          )}
        </div>
      </div>

      {/* ── Estado inicial vacío (solo antes de la primera búsqueda) ────────── */}
      {!hasSearched && !loading && !streaming && (
        <div className="mt-10 text-center space-y-5">
          <div className="flex flex-wrap justify-center gap-2 max-w-2xl mx-auto">
            {Object.entries(CADENA_CONFIG).map(([key, cfg]) => (
              <div key={key} className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium whitespace-nowrap ${cfg.bg}`}>
                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${cfg.dot}`} />
                {cfg.label}
              </div>
            ))}
          </div>
          <p className="text-xs text-slate-400">{t("precios.chainsCoverage")}</p>
        </div>
      )}

      {/* ── Panel de resultados (ocupa el resto del viewport) ─────────────── */}
      {isActive && !filtroListo && !conteoPorMarca && (
        <div className="flex-1 min-h-0 flex flex-col items-center justify-center gap-4 py-10">
          <ValentinaTrabajando tamano={96} />
          <p className="text-sm font-medium text-slate-600 dark:text-slate-300 text-center">
            {t("precios.valentina.trabajando")}
          </p>
          {deLaBase.length > 0 && <LoDeLaBase items={deLaBase} alDia={baseAlDia} />}
        </div>
      )}

      {conteoPorMarca && !filtroListo && (
        <TotalesPorMarcaModal
          conteoPorMarca={conteoPorMarca}
          // Sucursales sueltas, como el número de cada marca que manda el
          // servidor (precios_ia.py cuenta por (cadena, nombre) cada sucursal):
          // con filas decía «524» al lado de «SAMAN 3000» (Valentina, 17/12).
          totalReal={results?.length ?? 0}
          filas={filasDeResultados}
          sinRevisar={filtroSinRevisar}
          estado={estadoFiltro}
          onContinuar={() => { setFiltroListo(true); setConteoPorMarca(null); }}
        />
      )}

      {isActive && filtroListo && (
        <div className="flex-1 min-h-0 flex flex-col gap-2">

          {/* «Solo este producto»: qué producto es, cómo se encontró y la
              vuelta a la lista completa. */}
          {solo && (
            <div className="shrink-0 rounded-xl border border-brand-200 dark:border-brand-800 bg-brand-50/70 dark:bg-brand-950/30 px-3.5 py-2.5 flex flex-wrap items-center gap-x-3 gap-y-2" aria-live="polite">
              {solo.buscando
                ? <Loader2 size={15} className="animate-spin text-brand-600 dark:text-brand-400 shrink-0" />
                : <Crosshair size={15} className="text-brand-600 dark:text-brand-400 shrink-0" />}
              <div className="min-w-0 flex-1 basis-56">
                <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 break-words">
                  {solo.buscando
                    ? t("precios.solo.buscando", { nombre: solo.elegido.nombre })
                    : t("precios.solo.titulo", { nombre: solo.elegido.nombre })}
                </p>
                {solo.respuesta && resumen && (
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                    {[
                      t("precios.solo.enCadenas", { count: cadenas.length }),
                      resumen.codigo > 0 && t("precios.solo.porCodigo", { count: resumen.codigo }),
                      resumen.ia > 0 && t("precios.solo.porIa", { count: resumen.ia }),
                      resumen.modelo > 0 && t("precios.solo.porModelo", { count: resumen.modelo }),
                      resumen.nuevos > 0 && t("precios.solo.nuevos", { count: resumen.nuevos }),
                    ].filter(Boolean).join(" · ")}
                  </p>
                )}
                {solo.respuesta && solo.respuesta.sin_encontrar.length > 0 && (
                  <p className="text-[11px] text-slate-500 dark:text-slate-400" title={etiquetas(solo.respuesta.sin_encontrar).join(", ")}>
                    {t("precios.solo.noEsta", { cadenas: nombresDeCadenas(solo.respuesta.sin_encontrar) })}
                  </p>
                )}
                {/* Cada una con su porqué: «Electrohogar no deja entrar al servidor de la plataforma» (29/12/2026). */}
                {solo.respuesta && (solo.respuesta.no_respondieron ?? []).length > 0 && (
                  <div className="text-[11px] text-amber-600 dark:text-amber-400">
                    {(solo.respuesta.no_respondieron ?? []).map((c) => (
                      <p key={c.cadena}>{fraseDeLaQueNoRespondio(c)}.</p>
                    ))}
                    {(solo.respuesta.no_respondieron ?? []).some((c) => !c.de_afuera) && <p>{t("precios.solo.anotado")}</p>}
                  </div>
                )}
                {solo.respuesta && solo.respuesta.sin_tiempo.length > 0 && (
                  <p className="text-[11px] text-amber-600 dark:text-amber-400" title={etiquetas(solo.respuesta.sin_tiempo).join(", ")}>
                    {t("precios.solo.sinTiempo", { cadenas: nombresDeCadenas(solo.respuesta.sin_tiempo) })}
                  </p>
                )}
                {solo.respuesta?.ia === "sin_permiso" && (
                  <p className="text-[11px] text-slate-400 dark:text-slate-500">{t("precios.solo.sinIa")}</p>
                )}
                {solo.respuesta?.ia === "fallo" && (
                  <p className="text-[11px] text-amber-600 dark:text-amber-400">{t("precios.solo.iaFallo")}</p>
                )}
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                {puedeVerTi && !solo.buscando && !comparacionTi && (
                  <button
                    onClick={compararConTi}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-brand-600 text-white hover:bg-brand-700 transition-colors"
                  >
                    <Scale size={13} />
                    {t("precios.solo.comparar")}
                  </button>
                )}
                <button
                  onClick={volverATodos}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 hover:border-brand-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
                >
                  <Undo2 size={13} />
                  {t("precios.solo.volver")}
                </button>
              </div>
            </div>
          )}

          {/* Las cadenas que no respondieron (Valentina como soporte, 03/12/2026):
              no es lo mismo que «no lo tiene». Qué pasó, que quedó anotado para
              el equipo técnico y que avisa en la campanita cuando ande. */}
          {!solo && !streaming && noRespondieron.length > 0 && (() => {
            const { delCodigo, deAfuera } = separarNoRespondieron(noRespondieron);
            return (
              <div className="shrink-0 rounded-xl border border-amber-200 dark:border-amber-800 bg-amber-50/80 dark:bg-amber-950/30 px-3.5 py-2.5 flex items-start gap-2.5" role="status" aria-live="polite">
                <AlertTriangle size={15} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                <div className="min-w-0 space-y-0.5">
                  {delCodigo.map((c) => (
                    <p key={c.cadena} className="text-xs text-slate-700 dark:text-slate-200">
                      {/* La frase del servidor («Electrohogar no deja entrar al servidor de la plataforma»). */}
                      {c.frase ? `${c.frase}.` : t("precios.soporte.noRespondio", { cadena: c.nombre, motivo: c.motivo })}
                    </p>
                  ))}
                  {delCodigo.length > 0 && (
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      {t("precios.soporte.anotado", { count: delCodigo.length, cadenas: listaConY(delCodigo.map((c) => c.nombre)) })}
                    </p>
                  )}
                  {deAfuera.map((c) => (
                    <p key={c.cadena} className="text-xs text-slate-600 dark:text-slate-300">
                      {t("precios.soporte.deAfuera", { cadena: c.nombre, motivo: c.motivo })}
                    </p>
                  ))}
                </div>
              </div>
            );
          })()}

          {/* «Comparar con Tienda Inglesa»: nuestro producto, arriba de la lista. */}
          {solo && comparacionTi && (
            <div className="shrink-0 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3.5 py-2.5 shadow-sm" aria-live="polite">
              {comparacionTi.estado === "buscando" && (
                <p className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                  <Loader2 size={13} className="animate-spin shrink-0" />
                  {t("precios.solo.ti.buscando")}
                </p>
              )}
              {comparacionTi.estado === "error" && (
                <p className="flex flex-wrap items-center gap-2 text-xs text-amber-600 dark:text-amber-400">
                  <AlertTriangle size={13} className="shrink-0" />
                  {comparacionTi.detalle || t("precios.solo.ti.error")}
                  <button onClick={compararConTi} className="font-semibold underline">{t("precios.solo.ti.reintentar")}</button>
                </p>
              )}
              {comparacionTi.estado === "listo" && !productoTi && (
                <div className="text-xs text-slate-500 dark:text-slate-400">
                  <p className="font-medium text-slate-700 dark:text-slate-200">{t("precios.solo.ti.noEsta")}</p>
                  {comparacionTi.respuesta?.ia === "sin_permiso" && <p className="mt-0.5">{t("precios.solo.ti.noEstaSinIa")}</p>}
                </div>
              )}
              {productoTi && (
                <div className="flex items-center gap-3">
                  <FotoTi src={productoTi.foto_chica} alt={productoTi.nombre} />
                  <div className="min-w-0 flex-1">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-brand-600 dark:text-brand-400">
                      Tienda Inglesa · {t("precios.solo.ti.sku", { sku: productoTi.sku })}
                    </p>
                    <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 leading-snug line-clamp-2">{productoTi.nombre}</p>
                    <p className="text-[11px] text-slate-400 dark:text-slate-500">
                      {comparacionTi.respuesta?.como === "codigo" && t("precios.solo.ti.porCodigo")}
                      {comparacionTi.respuesta?.como === "ia" && t("precios.solo.ti.porIa")}
                      {comparacionTi.respuesta?.como === "modelo" && t("precios.solo.ti.porModelo")}
                    </p>
                    {/* De dónde salió el precio de Tienda y de cuándo (01/01/2027): la copia, en ámbar. */}
                    {comparacionTi.respuesta?.actualizado && (
                      <p className={`text-[11px] ${comparacionTi.respuesta.origen === "copia" ? "text-amber-600 dark:text-amber-400" : "text-slate-400 dark:text-slate-500"}`}>
                        {t(comparacionTi.respuesta.origen === "copia" ? "precios.solo.ti.deCopia" : "precios.solo.ti.deFeed",
                          { fecha: horaDeActualizado(comparacionTi.respuesta.actualizado) })}
                      </p>
                    )}
                  </div>
                  <div className="text-right shrink-0">
                    {productoTi.oferta !== null && (
                      <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full">
                        {t("precios.solo.ti.oferta")}
                      </span>
                    )}
                    <p className="text-base font-bold text-slate-900 dark:text-slate-100 tabular-nums">
                      {precioTi !== null ? fMoneyByCurrency(precioTi, productoTi.moneda) : "—"}
                    </p>
                    {productoTi.oferta !== null && productoTi.precio !== null && (
                      <p className="text-[11px] text-slate-400 line-through tabular-nums">{fMoneyByCurrency(productoTi.precio, productoTi.moneda)}</p>
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* El filtro de Valentina no revisó todo: queda dicho arriba de la lista
              mientras se ve, no solo en el modal que se cierra con «Continuar».
              Gris con «i», como los avisos de la casa (ámbar es «esperando»). */}
          {estadoFiltro !== "revisado" && (results?.length ?? 0) > 0 && (
            <p role="status" className="shrink-0 flex items-start gap-2 text-xs text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 rounded-lg px-3 py-2">
              <Info size={14} className="shrink-0 mt-px text-slate-500 dark:text-slate-400" aria-hidden="true" />
              <span>
                {estadoFiltro === "parcial" && filtroSinRevisar > 0
                  ? t("precios.valentina.avisoLista", { sinRevisar: filtroSinRevisar, count: results?.length ?? 0 })
                  : t("precios.valentina.avisoListaSinFiltro")}
              </span>
            </p>
          )}

          {/* Barra de control — chips en su propia fila (necesitan todo el
              ancho para no amontonarse) y los controles debajo, separados. */}
          <div className="shrink-0 flex flex-col gap-2.5">
            <div className="flex items-start gap-x-4 gap-y-1.5 flex-wrap">
              <button
                onClick={() => { setFilterCadenas(new Set()); setFilterSucursal(null); setFilterNombres(new Set()); }}
                className={`text-xs px-3 py-1.5 rounded-full font-medium transition-all shrink-0 ${
                  filterCadenas.size === 0
                    ? "bg-slate-800 dark:bg-slate-200 text-white dark:text-slate-900"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-700"
                }`}
              >
                {t("precios.all")} {results && `(${filasDeResultados})`}
              </button>

              {cadenasPorCategoria.map(({ categoria, items: chips }) => (
                <div key={categoria} className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wide shrink-0">
                    {CATEGORIA_KEYS[categoria] ? t(CATEGORIA_KEYS[categoria]) : categoria}
                  </span>
                  {chips.map((c) => {
                    const cfg = CADENA_CONFIG[c];
                    return (
                      <button
                        key={c}
                        onClick={() => toggleCadena(c)}
                        className={`inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full font-medium transition-all ${
                          filterCadenas.has(c)
                            ? `${cfg?.dot ?? "bg-slate-500"} text-white`
                            : "bg-slate-100 dark:bg-slate-800 text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-700"
                        }`}
                      >
                        {cfg?.label ?? c} · {cadenaCounts[c]}
                      </button>
                    );
                  })}
                </div>
              ))}

              {/* Chips de progreso mientras streamea */}
              {streaming && queriedCadenas.filter(c => !cadenasDone.includes(c)).map(c => (
                <span key={c} className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-400">
                  <Loader2 size={9} className="animate-spin" />
                  {CADENA_CONFIG[c]?.label ?? c}
                </span>
              ))}

              {/* Diagnóstico (0 resultados / sin respuesta / error) — agrupado
                  detrás de un toggle para no competir visualmente con los chips
                  de filtro reales, que ya son bastantes. */}
              {totalDiagnostico > 0 && (
                <div className="w-full">
                  <button
                    onClick={() => setShowDiagnostico((v) => !v)}
                    className="flex items-center gap-1 text-[11px] text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition-colors mt-0.5"
                  >
                    {showDiagnostico ? <ChevronUp size={11} /> : <ChevronDown size={11} />}
                    {totalDiagnostico} {t("precios.chainNoData", { count: totalDiagnostico })}
                  </button>
                  {showDiagnostico && (
                    <div className="flex flex-wrap gap-1.5 mt-1.5">
                      {cadenasSinResultado.map((c) => (
                        <span key={c} title={t("precios.noResultsTooltip")} className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-400">
                          {CADENA_CONFIG[c]?.label ?? c} · 0
                        </span>
                      ))}
                      {cadenasSinRespuesta.map((c) => (
                        <span key={c} title={t("precios.noResponseTooltip")} className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-300 dark:text-slate-600 line-through cursor-help">
                          {CADENA_CONFIG[c]?.label ?? c}
                        </span>
                      ))}
                      {cadenasConError.map((c) => (
                        <span key={c} title={cadenaErrors[c]} className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-full bg-amber-50 dark:bg-amber-950/30 text-amber-600 dark:text-amber-400 cursor-help">
                          <AlertTriangle size={9} />
                          {CADENA_CONFIG[c]?.label ?? c}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Controles — sucursal, orden, gráfico. Fila propia para no
                competirle espacio a los chips de arriba. */}
            <div className="flex items-center gap-2 flex-wrap">
              {/* Filtro de sucursal — solo visible cuando hay sucursales disponibles.
                  Agrupado por cadena (optgroup) porque Ta-Ta y El Dorado nombran sus
                  sucursales por departamento y pueden coincidir (ej. "Montevideo" en ambas). */}
              {sucursalesPorCadena.length > 0 && (
                <select
                  value={filterSucursal ?? ""}
                  onChange={(e) => setFilterSucursal(e.target.value || null)}
                  className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:border-brand-500 transition-all max-w-[200px]"
                >
                  <option value="">{t("precios.allBranches")}</option>
                  {sucursalGroups.map(({ tienda, items }) => (
                    <optgroup key={tienda} label={CADENA_CONFIG[tienda]?.label ?? tienda}>
                      {items.map((s) => (
                        <option key={s.key} value={s.key}>{s.nombre}</option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              )}

              <button
                onClick={() => setSortMode(m =>
                  m === "relevancia" ? "precio-asc" : m === "precio-asc" ? "precio-desc" : "relevancia"
                )}
                className="flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-700 dark:hover:text-slate-200 transition-colors"
              >
                <TrendingDown size={13} className={sortMode === "precio-desc" ? "rotate-180 transition-transform" : "transition-transform"} />
                {sortMode === "relevancia" ? t("precios.sortRelevance") : sortMode === "precio-asc" ? t("precios.sortPriceAsc") : t("precios.sortPriceDesc")}
              </button>

              {hasResults && (
                <button
                  onClick={() => setShowProductIndex(true)}
                  className={`flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border transition-colors ${
                    filterNombres.size > 0
                      ? "border-brand-400 bg-brand-50 dark:bg-brand-950/30 text-brand-600 dark:text-brand-400"
                      : "border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-brand-400 hover:text-brand-600 dark:hover:text-brand-400"
                  }`}
                >
                  <Filter size={13} />
                  {t("precios.productIndexTitle")}
                  {filterNombres.size > 0 && (
                    <span className="ml-0.5 px-1.5 py-0.5 rounded-full bg-brand-600 text-white text-[10px] font-bold leading-none">
                      {filterNombres.size}
                    </span>
                  )}
                </button>
              )}

              {hasResults && (
                <div className="flex items-center gap-2 ml-auto">
                  <button
                    onClick={handleExportExcel}
                    className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-emerald-400 hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors"
                  >
                    <Download size={13} />
                    {t("precios.downloadExcel")}
                  </button>
                  <button
                    onClick={() => setShowChart(true)}
                    className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-brand-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors"
                  >
                    <BarChart3 size={13} />
                    {t("precios.viewChart")}
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Banner más barato */}
          {cheapest && (
            <div className="shrink-0 flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-100 dark:border-emerald-900 text-sm">
              <Store size={13} className="text-emerald-600 dark:text-emerald-400 shrink-0" />
              <span className="text-emerald-700 dark:text-emerald-400 text-xs">
                {tamanoDelMasBarato ? t("precios.cheapestMismoTamano", { tamano: tamanoDelMasBarato }) : t("precios.cheapest")}: <strong>{cheapest.nombre}</strong> {t("precios.at")}{" "}
                <strong>{CADENA_CONFIG[cheapest.tienda]?.label ?? cheapest.tienda}</strong>
                {cheapest.sucursal_nombre && ` (${cheapest.sucursal_nombre})`} —{" "}
                <strong>{fMoneyByCurrency(cheapest.precio!, cheapest.moneda)}</strong>
              </span>
            </div>
          )}

          {/* Contenedor scrolleable */}
          <div
            // Otra clave = otra lista: al entrar o salir de «Solo este
            // producto» arranca de arriba y no donde había quedado.
            key={solo?.respuesta ? "solo" : "todos"}
            aria-busy={!!solo?.buscando}
            // En el celular lo de arriba (filtros, el aviso de «Solo este
            // producto», la tarjeta de Tienda Inglesa) ya ocupa la pantalla:
            // sin un alto mínimo la lista quedaba en cero y no se veía nada.
            className={`flex-1 min-h-[65vh] sm:min-h-0 rounded-xl border border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden flex flex-col shadow-sm transition-opacity ${
              solo?.buscando ? "opacity-50 pointer-events-none" : ""
            }`}
          >

            {/* Skeleton */}
            {loading && (!results || results.length === 0) && (
              <div className="overflow-y-auto flex-1">
                {Array.from({ length: 12 }).map((_, i) => <SkeletonRow key={i} />)}
              </div>
            )}

            {/* Sin resultados */}
            {!loading && !streaming && results !== null && results.length === 0 && (
              <div className="flex-1 flex flex-col items-center justify-center gap-2 text-slate-400 py-16">
                <Search size={28} className="opacity-20" />
                <p className="text-sm">{t("precios.noResultsFor")} <em>&quot;{lastQuery}&quot;</em></p>
                {Object.keys(cadenaErrors).length > 0 && (
                  <div className="mt-2 space-y-1 max-w-sm text-left">
                    {Object.entries(cadenaErrors).map(([c, err]) => (
                      <p key={c} className="text-[11px] text-amber-500 flex items-start gap-1">
                        <AlertTriangle size={11} className="mt-0.5 shrink-0" />
                        <span><strong>{CADENA_CONFIG[c]?.label ?? c}</strong>: {err}</span>
                      </p>
                    ))}
                  </div>
                )}
                <p className="text-xs text-slate-300 dark:text-slate-600">
                  {t("precios.noResultsHint")}
                </p>
              </div>
            )}

            {/* Tabla con header sticky */}
            {hasResults && (
              <>
                {/* Header */}
                <div className="shrink-0 flex items-center px-4 py-2 bg-slate-50 dark:bg-slate-800/60 border-b border-slate-100 dark:border-slate-800 text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                  <div className="flex-1">{t("precios.tableHeaders.product")}</div>
                  <div className="w-28 text-right mr-3">{t("precios.tableHeaders.price")}</div>
                  <div className="w-14 text-center">{t("precios.tableHeaders.view")}</div>
                  <div className="w-5" />
                </div>

                {/* Filas */}
                <div className="flex-1 overflow-y-auto divide-y divide-slate-50 dark:divide-slate-800/50">
                  {visibleGrouped.length === 0 ? (
                    <div className="py-8 text-center text-sm text-slate-400">
                      {t("precios.noResultsFilteredFrom")}{" "}
                      <em>{[...filterCadenas].map((c) => CADENA_CONFIG[c]?.label ?? c).join(", ")}</em>
                      {" "}{t("precios.noResultsFilteredFor")}
                    </div>
                  ) : visibleGrouped.map((p, i) => {
                    const hasDesc = p.precio_lista !== null && p.precio_lista > (p.precio ?? 0);
                    const pct     = hasDesc ? Math.round((1 - (p.precio ?? 0) / p.precio_lista!) * 100) : 0;
                    // Se resalta también con filtro de cadena: `cheapest` sale de lo que
                    // se ve, así que la fila resaltada es la del renglón verde.
                    // `cheapest` es una sucursal de `visible` — con la agrupación, puede
                    // haber terminado adentro de cualquier fila (no necesariamente la
                    // primera _sucursal), por eso se busca con .includes() en vez de
                    // comparar referencia directa contra `p`.
                    const isCheap = !!cheapest && p._sucursales.includes(cheapest);
                    const borderCfg = CADENA_CONFIG[p.tienda];
                    const agrupada = p._sucursales.length > 1;
                    // Contra el precio actual de Tienda Inglesa, si se comparó.
                    const dif = productoTi && precioTi !== null
                      ? diferenciaConTi(p.precio, p.moneda, precioTi, productoTi.moneda, cotizacion)
                      : null;
                    const difRedonda = dif !== null ? Math.round(dif) : 0;

                    return (
                      <div
                        key={`${p.tienda}-${p.sku ?? "x"}-${p.precio ?? "np"}-${i}`}
                        className={`flex items-center gap-3 px-4 py-2.5 border-l-[3px] hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors group ${
                          borderCfg?.border ?? "border-l-slate-200"
                        } ${isCheap ? "bg-emerald-50/50 dark:bg-emerald-950/20" : ""}`}
                      >
                        {/* Nombre + cadena + sucursal(es) */}
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">
                              {p.nombre ?? "—"}
                            </span>
                            {isCheap && (
                              <span className="shrink-0 text-[9px] font-bold uppercase tracking-wide bg-emerald-500 text-white px-1.5 py-0.5 rounded-full">
                                {t("precios.bestPrice")}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center flex-wrap gap-x-1.5 gap-y-1 mt-0.5">
                            <CadenaBadge tienda={p.tienda} />
                            {agrupada ? (
                              <button
                                onClick={() => setSucursalesModalRow(p)}
                                className="text-[11px] font-semibold text-brand-600 dark:text-brand-400 hover:underline shrink-0"
                              >
                                ×{p._sucursales.length} {t("precios.branches")}
                              </button>
                            ) : p.sucursal_nombre ? (
                              <span className="text-[11px] text-slate-400 truncate">{p.sucursal_nombre}</span>
                            ) : null}
                            {p.tienda_real && p.tienda_real !== p.tienda && (
                              <span
                                title={t("precios.sharedCatalogTooltip", {
                                  chain1: CADENA_CONFIG[p.tienda]?.label ?? p.tienda,
                                  chain2: CADENA_CONFIG[p.tienda_real]?.label ?? p.tienda_real,
                                })}
                                className="inline-flex items-center gap-1 text-[10px] font-medium text-amber-600 dark:text-amber-400 shrink-0"
                              >
                                <ArrowRight size={10} />
                                {t("precios.actuallyFrom")} {CADENA_CONFIG[p.tienda_real]?.label ?? p.tienda_real}
                              </span>
                            )}
                            <EtiquetasDeLaBase producto={p} />
                            {!solo && p.nombre && (
                              <button
                                onClick={() => soloEsteProducto(p)}
                                title={t("precios.solo.ayuda")}
                                className="sm:ml-1 inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full text-slate-500 dark:text-slate-400 hover:bg-brand-50 dark:hover:bg-brand-950/40 hover:text-brand-600 dark:hover:text-brand-400 transition-colors shrink-0"
                              >
                                <Crosshair size={11} />
                                <span className="hidden sm:inline">{t("precios.solo.boton")}</span>
                                <span className="sm:hidden">{t("precios.solo.botonCorto")}</span>
                              </button>
                            )}
                            {!solo && p.nombre && p.precio !== null && (
                              <BuscarGemelos
                                compacto
                                origen={{ tipo: "competencia", producto: {
                                  tienda: p.tienda, nombre: p.nombre, precio: p.precio, precio_lista: p.precio_lista,
                                  moneda: p.moneda ?? "UYU", sku: p.sku, barcode: p.barcode, marca: p.marca, url: p.url,
                                  sucursal_id: p.sucursal_id, sucursal_nombre: p.sucursal_nombre, termino: lastQuery,
                                } }}
                              />
                            )}
                          </div>
                        </div>

                        {/* Precio */}
                        <div className="text-right shrink-0 w-28">
                          <div className="flex items-center gap-1.5 justify-end">
                            {hasDesc && (
                              <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full">
                                -{pct}%
                              </span>
                            )}
                            <span className="text-sm font-bold text-slate-900 dark:text-slate-100">
                              {p.precio !== null ? fMoneyByCurrency(p.precio, p.moneda) : "—"}
                            </span>
                          </div>
                          {hasDesc && (
                            <span className="text-[11px] text-slate-400 line-through">{fMoneyByCurrency(p.precio_lista!, p.moneda)}</span>
                          )}
                          {productoTi && precioTi !== null && p.precio !== null && (
                            dif !== null ? (
                              <span
                                title={difRedonda > 0
                                  ? t("precios.solo.ti.masCara", { pct: difRedonda })
                                  : difRedonda < 0
                                    ? t("precios.solo.ti.masBarata", { pct: Math.abs(difRedonda) })
                                    : t("precios.solo.ti.igual")}
                                className={`block w-fit ml-auto mt-0.5 text-[10px] font-bold px-1.5 py-0.5 rounded-full tabular-nums ${
                                  difRedonda > 0
                                    ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400"
                                    : difRedonda < 0
                                      ? "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-400"
                                      : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                                }`}
                              >
                                {textoDiferencia(dif)} <span className="font-medium opacity-70">{t("precios.solo.ti.vsTi")}</span>
                              </span>
                            ) : (
                              <span title={t("precios.solo.ti.sinCotizacion")} className="block mt-0.5 text-[10px] text-slate-400">
                                — {t("precios.solo.ti.vsTi")}
                              </span>
                            )
                          )}
                        </div>

                        {/* Link — con varias sucursales agrupadas no hay un solo link
                            posible (cada una tiene su propia URL), así que este botón
                            abre el mismo modal que el badge "×N" de arriba. */}
                        <div className="w-14 flex justify-center">
                          {agrupada ? (
                            <button
                              onClick={() => setSucursalesModalRow(p)}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-1 rounded-lg border border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-950/40 text-brand-600 dark:text-brand-400 hover:border-brand-500 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-all"
                              title={t("precios.viewBranches")}
                            >
                              <Store size={11} />
                              ×{p._sucursales.length}
                            </button>
                          ) : (
                            <a
                              href={p.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-1 rounded-lg border border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-950/40 text-brand-600 dark:text-brand-400 hover:border-brand-500 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-all"
                              title={t("precios.viewInStore")}
                            >
                              <ExternalLink size={11} />
                              {t("precios.tableHeaders.view")}
                            </a>
                          )}
                        </div>

                        {/* Seguir — solo tiene sentido para una sucursal puntual; en
                            filas agrupadas se elige cuál seguir desde el modal. */}
                        <div className="w-5 flex justify-center">
                          {!agrupada && p.precio !== null && (
                            <SeguirButton
                              producto={{
                                tienda: p.tienda,
                                sku: p.sku,
                                nombre: p.nombre ?? "—",
                                termino_busqueda: lastQuery,
                                url: p.url,
                                precio: p.precio,
                                moneda: p.moneda ?? "UYU",
                                sucursal_id: p.sucursal_id,
                                sucursal_nombre: p.sucursal_nombre,
                              }}
                            />
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Modal de sucursales — se abre al clickear el badge/botón "×N" de una
          fila agrupada. A diferencia del modal equivalente en
          ComparisonModal.tsx (que solo informa, es de solo lectura), acá cada
          sucursal tiene su propio link "Ver" y su propio botón "Seguir",
          porque cada una tiene su propia URL y puede seguirse por separado. */}
      {sucursalesModalRow && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center bg-black/40 backdrop-blur-sm p-4"
          onClick={() => setSucursalesModalRow(null)}
        >
          <div
            className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-md max-h-[70vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3 px-5 py-4 border-b border-slate-100 dark:border-slate-800">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{sucursalesModalRow.nombre ?? "—"}</p>
                <p className="text-xs text-slate-400 mt-0.5">
                  {CADENA_CONFIG[sucursalesModalRow.tienda]?.label ?? sucursalesModalRow.tienda}
                  {sucursalesModalRow.precio !== null && ` · ${fMoneyByCurrency(sucursalesModalRow.precio, sucursalesModalRow.moneda)}`}
                  {" · "}{sucursalesModalRow._sucursales.length} {t("precios.branches")}
                </p>
              </div>
              <button
                onClick={() => setSucursalesModalRow(null)}
                className="ml-auto shrink-0 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"
              >
                <X size={16} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-5 py-2">
              {sucursalesModalRow._sucursales.map((it, idx) => (
                <div
                  key={`${it.sucursal_id ?? idx}`}
                  className="flex items-center gap-2 py-2 border-b border-slate-50 dark:border-slate-800/60 last:border-0"
                >
                  <span className="flex-1 min-w-0 text-sm text-slate-600 dark:text-slate-300 truncate">
                    {it.sucursal_nombre ?? "—"}
                  </span>
                  <a
                    href={it.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="shrink-0 inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-1 rounded-lg border border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-950/40 text-brand-600 dark:text-brand-400 hover:border-brand-500 hover:bg-brand-100 dark:hover:bg-brand-900/50 transition-all"
                    title={t("precios.viewInStore")}
                  >
                    <ExternalLink size={10} />
                    {t("precios.tableHeaders.view")}
                  </a>
                  {it.precio !== null && (
                    <SeguirButton
                      producto={{
                        tienda: it.tienda,
                        sku: it.sku,
                        nombre: it.nombre ?? "—",
                        termino_busqueda: lastQuery,
                        url: it.url,
                        precio: it.precio,
                        moneda: it.moneda ?? "UYU",
                        sucursal_id: it.sucursal_id,
                        sucursal_nombre: it.sucursal_nombre,
                      }}
                    />
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Modal de índice de productos — reemplaza el panel lateral fijo de
          antes (los nombres largos quedaban cortados en 256px, y el panel
          competía mal con el resto en modo claro). Ahora es un botón en la
          barra de controles que abre esto: más ancho, nombres completos, y
          multi-selección (clickear varios nombres los suma al filtro, como
          los chips de cadena) — necesario porque Valentina también puede
          aplicar varios nombres de una via onApplySeleccion. Unifica por
          nombre EXACTO de producto entre TODAS las cadenas (no por precio ni
          por cadena, a diferencia de la agrupación de la lista de arriba). */}
      {showProductIndex && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4"
          onClick={() => setShowProductIndex(false)}
        >
          <div
            className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-lg max-h-[80vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3 px-5 py-4 border-b border-slate-100 dark:border-slate-800">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">{t("precios.productIndexTitle")}</p>
                <p className="text-xs text-slate-400 mt-0.5">{t("precios.productIndexHint")}</p>
              </div>
              <button
                onClick={() => setShowProductIndex(false)}
                className="ml-auto shrink-0 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"
              >
                <X size={18} />
              </button>
            </div>

            <div className="px-5 pt-3 pb-2 shrink-0 flex items-center gap-2">
              <input
                autoFocus
                value={panelFiltro}
                onChange={(e) => setPanelFiltro(e.target.value)}
                placeholder={t("precios.productIndexSearch")}
                className="flex-1 text-sm px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-2 focus:ring-brand-500/40 focus:border-brand-500"
              />
              {filterNombres.size > 0 && (
                <button
                  onClick={() => setFilterNombres(new Set())}
                  className="shrink-0 flex items-center gap-1 text-xs font-semibold text-brand-600 dark:text-brand-400 hover:underline whitespace-nowrap"
                >
                  <X size={12} /> {t("precios.productIndexClear")}
                </button>
              )}
            </div>

            <div className="flex-1 overflow-y-auto px-2 pb-2">
              {nombresUnicos
                .filter((n) => !panelFiltro.trim() || n.nombre.toLowerCase().includes(panelFiltro.trim().toLowerCase()))
                .map((n) => {
                  const activo = filterNombres.has(n.nombre);
                  return (
                    <button
                      key={n.nombre}
                      onClick={() => toggleNombre(n.nombre)}
                      className={`w-full flex items-start gap-2.5 text-left px-3 py-2.5 rounded-lg transition-colors ${
                        activo
                          ? "bg-brand-50 dark:bg-brand-950/40"
                          : "hover:bg-slate-50 dark:hover:bg-slate-800"
                      }`}
                    >
                      <span className={`mt-0.5 shrink-0 w-4 h-4 rounded border-2 flex items-center justify-center ${
                        activo ? "bg-brand-600 border-brand-600" : "border-slate-300 dark:border-slate-600"
                      }`}>
                        {activo && <Check size={11} className="text-white" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className={`block text-sm ${activo ? "text-brand-700 dark:text-brand-400 font-semibold" : "text-slate-700 dark:text-slate-300"}`}>
                          {n.nombre}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {n.cadenas.size === 1
                            ? t("precios.productIndexChain", { count: n.cadenas.size })
                            : t("precios.productIndexChains", { count: n.cadenas.size })}
                          {" · "}{n.count}
                        </span>
                      </span>
                    </button>
                  );
                })}
              {nombresUnicos.length === 0 && (
                <p className="text-xs text-slate-400 text-center py-8">—</p>
              )}
            </div>

            <div className="flex justify-end px-5 py-3 border-t border-slate-100 dark:border-slate-800">
              <button onClick={() => setShowProductIndex(false)} className="btn-primary text-sm px-4 py-2">
                {t("precios.productIndexApply")}{filterNombres.size > 0 ? ` (${filterNombres.size})` : ""}
              </button>
            </div>
          </div>
        </div>
      )}

      {showChart && (
        <ComparisonModal
          items={visible}
          conValentina={conValentina}
          onClose={() => setShowChart(false)}
          termino={lastQuery}
          // Con «Comparar con Tienda Inglesa», «Nuestro precio» ya viene puesto.
          nuestroPrecio={productoTi && precioTi !== null ? { precio: precioTi, moneda: productoTi.moneda, sku: productoTi.sku } : null}
        />
      )}

      {/* Con el gráfico abierto, ComparisonModal ya monta su propia mascota
          flotante (con onApplySeleccion conectado al checklist) en el mismo
          lugar de la pantalla — si esta también se mostrara, quedarían dos
          superpuestas y el usuario terminaría hablándole a la que NO puede
          tocar la selección (esta, la de /precios, no tiene esa conexión). */}
      {!showChart && conValentina && (
        <ValentinaEnPrecios
          context="precios"
          termino={lastQuery}
          items={visible
            .filter((r) => r.precio !== null)
            .map((r) => ({ id: r.nombre ?? "", tienda: r.tienda, nombre: r.nombre ?? "—", precio: r.precio!, moneda: r.moneda ?? "UYU" }))}
          // Reusa el mismo endpoint/mecanismo que ya usa ComparisonModal para
          // "tildar por pedido en lenguaje natural" — acá `id` es el propio
          // nombre del producto (no hay un id de fila estable en esta pantalla,
          // y filtrar por nombre es justo lo que ya hace filterNombres), así
          // que "mantener" se traduce directo a qué nombres dejar filtrados.
          onApplySeleccion={(ids) => setFilterNombres(new Set(ids.filter(Boolean)))}
          onOpenChart={() => setShowChart(true)}
          conversacionId={conversacionId}
          cadenas={queriedCadenas}
          evento={eventoChat}
          onConversacion={setConversacionId}
          onItemsNuevos={sumarLoCompletado}
        />
      )}
      <Suspense fallback={null}><ConversacionEnLaDireccion alVolver={volverAConversacion} /></Suspense>
    </div>
    </WatchlistsProvider>
  );
}
