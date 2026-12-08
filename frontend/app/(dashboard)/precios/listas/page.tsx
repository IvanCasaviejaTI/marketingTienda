"use client";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import * as XLSX from "xlsx";
import { relacionadosApi, watchlistApi, type Relacion, type WatchlistConItems } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import { hasPermission } from "@/lib/permissions";
import { alReactivar, diaCorto, diaDelLink, primero } from "@/lib/precios/cambios";
import {
  avisaElProducto, avisaLaLista, cambioAvisado, conAvisosDeLaLista, conAvisosDelProducto, distintosDeLaLista,
} from "@/lib/precios/avisos";
import { abrir, alternar, estaAbierta, listaDelLink, pestanaDe, type Elegidas, type Pestana } from "@/lib/precios/plegadas";
import {
  agruparPorRelacion, cambio, coincideLaLista, filasDeRelaciones, relacionesALaVista, VISTA_DE_SIEMPRE, vistaFiltra, type VistaRelaciones,
} from "@/lib/precios/relacionados";
import { linkDeTienda } from "@/lib/precios/productosTi";
import { CadenaBadge } from "@/components/precios/cadenaConfig";
import CompartirListaModal from "@/components/precios/CompartirListaModal";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import CampanitaDeAvisos from "@/components/precios/CampanitaDeAvisos";
import Relacionadas from "@/components/precios/Relacionadas";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import {
  Loader2, Star, Trash2, ExternalLink, ClipboardList, Share2, CalendarClock, ChevronRight,
  CheckCircle2, LogOut, Download, Pencil, X, Check, Link2, Search, Sparkles, Upload, ArrowDown, ArrowUp, ArrowDownUp, ArrowLeftRight, RotateCcw,
} from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";

// «relacionadas» (03/12/2026): las listas de productos de Tienda Inglesa con
// sus pares de las otras cadenas (ver components/precios/Relacionadas.tsx).
type Tab = Pestana;

/** Lee `?cambios=2026-12-07` de la dirección (el botón del mail del resumen
 *  de precios y los avisos de la campanita): también cuando ya se estaba en
 *  la página y se toca otro aviso. */
function LeerCambios({ onDia }: { onDia: (dia: string | null) => void }) {
  const valor = useSearchParams().get("cambios");
  useEffect(() => { onDia(diaDelLink(valor)); }, [valor, onDia]);
  return null;
}

/** Lee `?lista=12` (un aviso que habla de una lista): llega abierta, también
 *  si ya se estaba en la página. */
function LeerLista({ onLista }: { onLista: (id: number | null) => void }) {
  const valor = useSearchParams().get("lista");
  useEffect(() => { onLista(listaDelLink(valor)); }, [valor, onLista]);
  return null;
}

function formatFecha(iso: string | null, locale: string, sinChequear: string): string {
  if (!iso) return sinChequear;
  const d = new Date(iso);
  return d.toLocaleDateString(locale, { day: "2-digit", month: "2-digit", year: "numeric" });
}

export default function ListasMonitoreoPage() {
  const { t, i18n } = useTranslation();
  const { user: currentUser } = useCurrentUser();
  const currentUserId = currentUser?.id ?? null;
  const [listas, setListas] = useState<WatchlistConItems[] | null>(null);
  const [tab, setTab] = useState<Tab>("mias");
  const [borrando, setBorrando] = useState<number | null>(null);
  const [compartiendoLista, setCompartiendoLista] = useState<WatchlistConItems | null>(null);
  const [editandoFechaId, setEditandoFechaId] = useState<number | null>(null);
  const [fechaEditada, setFechaEditada] = useState("");
  const [guardandoFecha, setGuardandoFecha] = useState(false);
  const [finalizando, setFinalizando] = useState<number | null>(null);
  const [saliendoDe, setSaliendoDe] = useState<number | null>(null);
  const [exportando, setExportando] = useState<number | null>(null);
  const [filtro, setFiltro] = useState("");
  const [relacionando, setRelacionando] = useState<number | null>(null);
  const puedeIA = hasPermission(currentUser, "ai.dona_tina");
  // «Cargar relaciones (archivo)», solo administradores: las propuestas de la
  // corrida masiva (backend/scripts/relacionar_todo.py) entran a una lista.
  const esAdmin = hasPermission(currentUser, "platform.admin");
  const [listaDelArchivo, setListaDelArchivo] = useState("Piloto relacionados");
  const [cargandoArchivo, setCargandoArchivo] = useState(false);
  const archivoRef = useRef<HTMLInputElement>(null);
  const barraDeTabs = useRef<HTMLDivElement>(null);
  // Los productos que cambiaron de precio desde este día van primero y
  // marcados (Ivan, 07/12/2026), en la pestaña que los tiene.
  const [cambiosDesde, setCambiosDesde] = useState<string | null>(null);
  const [pestanaElegidaPara, setPestanaElegidaPara] = useState<string | null>(null);
  // Las listas arrancan plegadas (Ivan, 08/12/2026): se abren al tocar su
  // encabezado o con el link que apunta a ellas (lib/precios/plegadas.ts).
  const [abiertas, setAbiertas] = useState<Elegidas>({});
  const [listaPedida, setListaPedida] = useState<number | null>(null);
  // La campanita que se está guardando (de la lista o de un producto de Tienda).
  const [cambiandoAvisos, setCambiandoAvisos] = useState<{ lista: number; relacion: number | null } | null>(null);
  // El filtro y el orden por coincidencia de cada lista relacionada (Ivan,
  // 08/12/2026): se eligen adentro de la lista y el Excel baja lo mismo.
  const [vistas, setVistas] = useState<Record<number, VistaRelaciones>>({});
  const vistaDe = (id: number) => vistas[id] ?? VISTA_DE_SIEMPRE;
  // En Relacionadas, las que tienen lo que se busca se abren solas (también
  // con el link de un producto, ?codigo=R-000123).
  const buscadas = useMemo(() => new Set(
    (listas ?? []).filter((l) => l.tipo === "relacionada" && coincideLaLista(filtro, l.relaciones ?? [], l.items)).map((l) => l.id),
  ), [listas, filtro]);

  // En el celular no entran las cuatro pestañas: la elegida se corre a la
  // vista (solo de costado, sin mover la página).
  useEffect(() => {
    const barra = barraDeTabs.current;
    const activa = barra?.querySelector<HTMLElement>('[data-activa="true"]');
    if (!barra || !activa) return;
    if (activa.offsetLeft + activa.offsetWidth > barra.scrollLeft + barra.clientWidth || activa.offsetLeft < barra.scrollLeft) {
      barra.scrollLeft = activa.offsetLeft - 8;
    }
  }, [tab, listas]); // mientras carga, la barra no está

  useEffect(() => {
    cargar();
    // Desde el aviso de «Buscar gemelos»: /precios/listas?tab=relacionadas&codigo=R-000123
    const params = new URLSearchParams(window.location.search);
    if (params.get("tab") === "relacionadas") setTab("relacionadas");
    if (params.get("codigo")) setFiltro(params.get("codigo") ?? "");
  }, []);

  // Con el link de los cambios, se abre la pestaña que los tiene: primero
  // las relacionadas (Ivan: «todas las listas relacionadas que tienen
  // productos que cambiaron de precio las muestro arriba del todo»), y se
  // abren las listas con cambios. Solo lo que se avisó: lo que la persona
  // apagó no está en el mail ni se destaca acá. Una vez por link: después la
  // persona cambia de pestaña y las abre y cierra como quiera.
  if (listas && cambiosDesde && pestanaElegidaPara !== cambiosDesde) {
    setPestanaElegidaPara(cambiosDesde);
    const conCambios = listas.filter((l) => l.estado === "activa" && l.items.some((it) => cambioAvisado(l, it, cambiosDesde)));
    if (conCambios.some((l) => l.tipo === "relacionada")) setTab("relacionadas");
    else if (conCambios.some((l) => l.es_propia)) setTab("mias");
    else if (conCambios.length) setTab("compartidas");
    setAbiertas((prev) => abrir(prev, conCambios.map((l) => l.id)));
  }
  if (listas && listaPedida !== null) {
    setListaPedida(null);
    const pedida = listas.find((l) => l.id === listaPedida);
    if (pedida) {
      setTab(pestanaDe(pedida));
      setAbiertas((prev) => abrir(prev, [pedida.id]));
    }
  }

  /** Tocar el encabezado de una lista: se abre o se cierra. */
  function plegar(id: number, seVeiaAbierta: boolean) {
    setAbiertas((prev) => alternar(prev, id, seVeiaAbierta));
  }

  /** La campanita de una lista o, en una relacionada, la de un producto de
   *  Tienda (Ivan, 08/12/2026). Cambia al toque; si el servidor no la
   *  guarda, vuelve como estaba. */
  async function cambiarAvisos(lista: WatchlistConItems, rel: Relacion | null = null) {
    const antes = rel ? avisaElProducto(lista, rel.id) : avisaLaLista(lista);
    const ahora = !antes;
    const poner = (l: WatchlistConItems, valor: boolean) =>
      rel ? conAvisosDelProducto(l, rel.id, valor) : conAvisosDeLaLista(l, valor);
    const cual = { lista: lista.id, relacion: rel?.id ?? null };
    setCambiandoAvisos(cual);
    setListas((prev) => prev?.map((l) => (l.id === lista.id ? poner(l, ahora) : l)) ?? null);
    try {
      const { data } = rel ? await relacionadosApi.avisos(rel.id, ahora) : await watchlistApi.avisos(lista.id, ahora);
      setListas((prev) => prev?.map((l) => (
        l.id === lista.id ? { ...l, avisos: data.avisos, avisos_relaciones: data.avisos_relaciones } : l
      )) ?? null);
      toast.success(rel
        ? t(ahora ? "precios.avisos.productoPrendido" : "precios.avisos.productoApagado", { codigo: rel.codigo })
        : t(ahora ? "precios.avisos.listaPrendida" : "precios.avisos.listaApagada", { lista: lista.nombre }));
    } catch (e) {
      setListas((prev) => prev?.map((l) => (l.id === lista.id ? poner(l, antes) : l)) ?? null);
      toast.error(extractErrorDetail(e, t("precios.avisos.error")));
    } finally {
      setCambiandoAvisos((c) => (c === cual ? null : c));
    }
  }

  function quitarCambios() {
    setCambiosDesde(null);
    setPestanaElegidaPara(null);
    window.history.replaceState(null, "", window.location.pathname);
  }

  async function cargar() {
    try {
      const { data } = await watchlistApi.listar();
      setListas(data);
    } catch {
      toast.error(t("precios.listas.loadError"));
      setListas([]);
    }
  }

  async function cargarArchivo(archivo: File) {
    setCargandoArchivo(true);
    try {
      const { data } = await relacionadosApi.cargarArchivo(archivo, listaDelArchivo.trim() || "Piloto relacionados");
      toast.success(t("precios.relacionados.archivoCargado", { relaciones: data.relaciones, lista: data.lista_nombre }));
      if (data.quitados) toast.info(t("precios.relacionados.archivoQuitados", { count: data.quitados }));
      if (data.para_revisar) toast.warning(t("precios.relacionados.archivoParaRevisar", { count: data.para_revisar }));
      if (data.cantidad_no_estan || data.invalidas) {
        toast.info(t("precios.relacionados.archivoSaltados", { no_estan: data.cantidad_no_estan, invalidas: data.invalidas }));
      }
      await cargar();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorArchivo")));
    } finally {
      setCargandoArchivo(false);
      if (archivoRef.current) archivoRef.current.value = "";
    }
  }

  function cambiarLista(nueva: WatchlistConItems) {
    setListas((prev) => prev?.map((l) => (l.id === nueva.id ? nueva : l)) ?? null);
  }

  // «Doña Tina, relacioná esta lista con los productos de Tienda» (Ivan, 03/12/2026).
  async function relacionarLista(lista: WatchlistConItems) {
    setRelacionando(lista.id);
    try {
      const { data } = await relacionadosApi.relacionarLista(lista.id);
      await cargar();
      if (data.relacionados > 0) {
        toast.success(t("precios.relacionados.listaRelacionada", { count: data.relacionados, relaciones: data.relaciones.length }));
        setTab("relacionadas");
        setAbiertas((prev) => abrir(prev, [lista.id]));
      } else {
        toast.info(t("precios.relacionados.listaSinPares"));
      }
      if (data.cantidad_sin_par > 0 && data.relacionados > 0) {
        toast.info(t("precios.relacionados.quedaronSinPar", { count: data.cantidad_sin_par }));
      }
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorLista")));
    } finally {
      setRelacionando(null);
    }
  }

  async function eliminarLista(id: number) {
    setBorrando(id);
    try {
      await watchlistApi.eliminar(id);
      setListas((prev) => prev?.filter((l) => l.id !== id) ?? null);
      toast.success(t("precios.listas.listDeleted"));
    } catch {
      toast.error(t("precios.listas.listDeleteError"));
    } finally {
      setBorrando(null);
    }
  }

  async function eliminarItem(watchlistId: number, itemId: number) {
    try {
      await watchlistApi.eliminarItem(itemId);
      setListas((prev) =>
        prev?.map((l) =>
          l.id === watchlistId ? { ...l, items: l.items.filter((it) => it.id !== itemId) } : l
        ) ?? null
      );
    } catch {
      toast.error(t("precios.listas.itemDeleteError"));
    }
  }

  async function finalizarAhora(id: number) {
    setFinalizando(id);
    try {
      await watchlistApi.actualizar(id, { estado: "finalizada" });
      setListas((prev) => prev?.map((l) => (l.id === id ? { ...l, estado: "finalizada" } : l)) ?? null);
      toast.success(t("precios.listas.finalized"));
    } catch {
      toast.error(t("precios.listas.finalizeError"));
    } finally {
      setFinalizando(null);
    }
  }

  /** Volver a activar una lista finalizada (Ivan, 08/12/2026: la finalizó sin querer). */
  async function reactivar(lista: WatchlistConItems) {
    setFinalizando(lista.id);
    try {
      const { data } = await watchlistApi.actualizar(lista.id, alReactivar(lista.fecha_fin));
      setListas((prev) => prev?.map((l) => (l.id === lista.id ? { ...l, estado: data.estado, fecha_fin: data.fecha_fin } : l)) ?? null);
      toast.success(t("precios.listas.reactivada"));
    } catch {
      toast.error(t("precios.listas.reactivarError"));
    } finally {
      setFinalizando(null);
    }
  }

  async function salirDeCompartida(id: number) {
    if (currentUserId === null) return;
    setSaliendoDe(id);
    try {
      await watchlistApi.dejarDeCompartir(id, currentUserId);
      setListas((prev) => prev?.filter((l) => l.id !== id) ?? null);
    } catch {
      toast.error(t("precios.listas.compartir.removeError"));
    } finally {
      setSaliendoDe(null);
    }
  }

  function abrirEdicionFecha(lista: WatchlistConItems) {
    setEditandoFechaId(lista.id);
    setFechaEditada(lista.fecha_fin ?? "");
  }

  async function guardarFecha(id: number) {
    setGuardandoFecha(true);
    try {
      await watchlistApi.actualizar(id, { fecha_fin: fechaEditada || null });
      setListas((prev) => prev?.map((l) => (l.id === id ? { ...l, fecha_fin: fechaEditada || null } : l)) ?? null);
      setEditandoFechaId(null);
      toast.success(t("precios.listas.durationSaved"));
    } catch {
      toast.error(t("precios.listas.durationSaveError"));
    } finally {
      setGuardandoFecha(false);
    }
  }

  async function exportarHistorial(lista: WatchlistConItems) {
    setExportando(lista.id);
    try {
      const { data } = await watchlistApi.historial(lista.id);
      const rows = data.map((h) => ({
        [t("precios.listas.historialCols.producto")]: h.producto,
        [t("precios.listas.historialCols.tienda")]: h.tienda,
        [t("precios.listas.historialCols.precio")]: h.precio,
        [t("precios.listas.historialCols.moneda")]: h.moneda,
        [t("precios.listas.historialCols.fecha")]: formatFecha(h.checked_at, i18n.language, ""),
      }));
      const ws = XLSX.utils.json_to_sheet(rows);
      ws["!cols"] = [{ wch: 32 }, { wch: 14 }, { wch: 12 }, { wch: 10 }, { wch: 14 }];
      const wb = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(wb, ws, "Historial");
      const nombreArchivo = lista.nombre.trim().replace(/[^a-zA-Z0-9]+/g, "_").slice(0, 40) || "lista";
      XLSX.writeFile(wb, `historial_${nombreArchivo}.xlsx`);
    } catch {
      toast.error(t("precios.listas.exportError"));
    } finally {
      setExportando(null);
    }
  }

  /** Las relaciones de la lista como se ven en Relacionadas: el buscador, el
   *  filtro y el orden por coincidencia y, con el link de los cambios,
   *  primero las que cambiaron (lo mismo que dibuja Relacionadas). */
  function relacionesQueSeVen(lista: WatchlistConItems) {
    return relacionesALaVista(lista.relaciones ?? [], agruparPorRelacion(lista.items), filtro, vistaDe(lista.id),
      cambiosDesde ? (pares) => pares.some((it) => cambioAvisado(lista, it, cambiosDesde)) : undefined);
  }

  /** Las relaciones de la lista en un Excel, una fila por par, para revisarlas
   *  (Ivan, 08/12/2026). Baja lo que se ve: con la búsqueda, el filtro y el
   *  orden por coincidencia («descargar en un Excel también las cosas con
   *  score bajo o las cosas con score alto»); sin nada de eso, todas. */
  function bajarRelaciones(lista: WatchlistConItems) {
    const lasQueSeVen = relacionesQueSeVen(lista);
    if (lasQueSeVen.length === 0) {
      toast.info(t("precios.relacionados.bajarNada"));
      return;
    }
    const filas = filasDeRelaciones(lasQueSeVen, lista.items, linkDeTienda);
    const ws = XLSX.utils.json_to_sheet(filas);
    ws["!cols"] = [{ wch: 10 }, { wch: 10 }, { wch: 40 }, { wch: 10 }, { wch: 8 }, { wch: 16 }, { wch: 36 },
      { wch: 12 }, { wch: 14 }, { wch: 40 }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Relaciones");
    const nombreArchivo = lista.nombre.trim().replace(/[^a-zA-Z0-9]+/g, "_").slice(0, 40) || "lista";
    const { rangos, cadenas = [] } = vistaDe(lista.id);
    const sufijo = (rangos.length ? `_coincidencia_${rangos.join("_")}` : "") + (cadenas.length ? `_${cadenas.join("_")}` : "");
    XLSX.writeFile(wb, `relaciones_${nombreArchivo}${sufijo.replace(/[^a-zA-Z0-9_-]+/g, "")}.xlsx`);
  }

  if (listas === null) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 size={22} className="animate-spin text-slate-400" />
      </div>
    );
  }

  const esRelacionada = (l: WatchlistConItems) => l.tipo === "relacionada";
  const mias = listas.filter((l) => l.es_propia && l.estado === "activa" && !esRelacionada(l));
  const compartidas = listas.filter((l) => !l.es_propia && l.estado === "activa" && !esRelacionada(l));
  const relacionadas = listas.filter((l) => l.estado === "activa" && esRelacionada(l));
  const finalizadas = listas
    .filter((l) => l.estado === "finalizada")
    .sort((a, b) => (b.fecha_fin ?? b.created_at ?? "").localeCompare(a.fecha_fin ?? a.created_at ?? ""));

  const deLaPestana = tab === "mias" ? mias : tab === "compartidas" ? compartidas : tab === "relacionadas" ? relacionadas : finalizadas;
  const cambiaron = (l: WatchlistConItems) =>
    cambiosDesde && l.estado === "activa" ? l.items.filter((it) => cambioAvisado(l, it, cambiosDesde)).length : 0;
  const visibles = cambiosDesde ? primero(deLaPestana, (l) => cambiaron(l) > 0) : deLaPestana;
  const cuantosCambiaron = visibles.reduce((n, l) => n + cambiaron(l), 0);

  const tabs: { id: Tab; label: string; count: number }[] = [
    { id: "mias", label: t("precios.listas.tabMine"), count: mias.length },
    { id: "compartidas", label: t("precios.listas.tabShared"), count: compartidas.length },
    { id: "relacionadas", label: t("precios.relacionados.tab"), count: relacionadas.length },
    { id: "finalizadas", label: t("precios.listas.tabFinished"), count: finalizadas.length },
  ];

  return (
    // Un solo ancho para las cuatro pestañas (Ivan, 03/12/2026): antes
    // «Relacionadas» abría a max-w-5xl y las otras a max-w-3xl, y la caja se
    // agrandaba y achicaba al cambiar de pestaña.
    <div className="max-w-5xl mx-auto space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{t("sidebar.listasMonitoreo")}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          {t("precios.listas.subtitle")}
        </p>
      </div>

      {/* Sin barra de desplazamiento propia (Ivan, 03/12/2026): las pestañas
          bajaban un píxel (-mb-px) para tapar el borde y eso, con
          overflow-x-auto, ponía un scroll al costado. Ahora la línea gris es
          una sombra de adentro, la pestaña elegida la tapa sin desbordar, y el
          contorno del teclado va por dentro para que no se corte. En el
          celular se sigue corriendo de costado con el dedo, sin barra. */}
      <div
        ref={barraDeTabs}
        className="relative flex items-center gap-1 overflow-x-auto overflow-y-hidden [scrollbar-width:none] [&::-webkit-scrollbar]:hidden shadow-[inset_0_-1px_0_theme(colors.slate.200)] dark:shadow-[inset_0_-1px_0_theme(colors.slate.800)]"
      >
        {tabs.map((tb) => (
          <button
            key={tb.id}
            onClick={() => setTab(tb.id)}
            data-activa={tab === tb.id}
            className={`px-3.5 py-2 text-sm font-medium border-b-2 transition-colors flex items-center gap-1.5 shrink-0 focus-visible:outline-offset-[-2px] ${
              tab === tb.id
                ? "border-brand-600 text-brand-600 dark:text-brand-400"
                : "border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
            }`}
          >
            {tb.label}
            {tb.count > 0 && (
              <span
                className={`text-[10.5px] px-1.5 py-0.5 rounded-full ${
                  tab === tb.id
                    ? "bg-brand-600/15 text-brand-600 dark:text-brand-400"
                    : "bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400"
                }`}
              >
                {tb.count}
              </span>
            )}
          </button>
        ))}
      </div>

      <Suspense fallback={null}><LeerCambios onDia={setCambiosDesde} /></Suspense>
      <Suspense fallback={null}><LeerLista onLista={setListaPedida} /></Suspense>

      {cambiosDesde && tab !== "finalizadas" && (
        <div role="status" className="card px-4 py-3 flex items-center gap-3 flex-wrap border-amber-300 bg-amber-50/70 dark:border-amber-800/60 dark:bg-amber-950/30">
          <ArrowDownUp size={16} className="text-amber-600 dark:text-amber-400 shrink-0" aria-hidden />
          <p className="text-sm text-slate-800 dark:text-slate-100 flex-1 min-w-[12rem]">
            {cuantosCambiaron > 0
              ? t("precios.cambios.banner", { count: cuantosCambiaron, dia: diaCorto(cambiosDesde) })
              : t("precios.cambios.ninguno", { dia: diaCorto(cambiosDesde) })}
          </p>
          <button
            onClick={quitarCambios}
            className="text-xs font-semibold px-2.5 py-1.5 rounded-lg text-amber-800 hover:bg-amber-100 dark:text-amber-300 dark:hover:bg-amber-900/40 transition-colors shrink-0"
          >
            {t("precios.cambios.quitar")}
          </button>
        </div>
      )}

      {visibles.length === 0 && tab === "mias" && (
        <div className="card p-10 flex flex-col items-center text-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-brand-600/10 flex items-center justify-center">
            <Star size={22} className="text-brand-600" />
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-sm">
            {t("precios.listas.emptyStart")}{" "}
            <a href="/precios" className="text-brand-600 hover:underline">{t("sidebar.buscarPrecios")}</a>
            {t("precios.listas.emptyEnd")}
          </p>
        </div>
      )}
      {visibles.length === 0 && tab === "compartidas" && (
        <div className="card p-10 flex flex-col items-center text-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-brand-600/10 flex items-center justify-center">
            <Share2 size={20} className="text-brand-600" />
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-sm">{t("precios.listas.emptyShared")}</p>
        </div>
      )}
      {tab === "relacionadas" && esAdmin && (
        <div className="card p-3 flex items-center gap-2 flex-wrap">
          <label htmlFor="lista-del-archivo" className="text-xs text-slate-500 dark:text-slate-400">
            {t("precios.relacionados.cargarArchivoLista")}
          </label>
          <input
            id="lista-del-archivo"
            value={listaDelArchivo}
            onChange={(e) => setListaDelArchivo(e.target.value)}
            maxLength={200}
            className="input text-sm py-1.5 flex-1 min-w-[10rem] max-w-xs"
          />
          <input
            ref={archivoRef}
            type="file"
            accept=".jsonl,.json,application/json,text/plain"
            className="hidden"
            onChange={(e) => { const f = e.target.files?.[0]; if (f) cargarArchivo(f); }}
          />
          <button
            onClick={() => archivoRef.current?.click()}
            disabled={cargandoArchivo}
            className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-brand-600/10 text-brand-700 dark:text-brand-300 hover:bg-brand-600/20 transition-colors shrink-0 disabled:opacity-40"
          >
            {cargandoArchivo ? <Loader2 size={13} className="animate-spin" /> : <Upload size={13} />}
            {cargandoArchivo ? t("precios.relacionados.cargandoArchivo") : t("precios.relacionados.cargarArchivo")}
          </button>
          <p className="w-full text-[11px] text-slate-400">{t("precios.relacionados.cargarArchivoAyuda")}</p>
        </div>
      )}
      {tab === "relacionadas" && relacionadas.length > 0 && (
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
            placeholder={t("precios.relacionados.filtro")}
            className="input text-sm w-full pl-9"
          />
        </div>
      )}
      {visibles.length === 0 && tab === "relacionadas" && (
        <div className="card p-10 flex flex-col items-center text-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-brand-600/10 flex items-center justify-center">
            <Link2 size={20} className="text-brand-600" />
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-md">{t("precios.relacionados.vacio")}</p>
        </div>
      )}
      {visibles.length === 0 && tab === "finalizadas" && (
        <div className="card p-10 flex flex-col items-center text-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-brand-600/10 flex items-center justify-center">
            <CheckCircle2 size={20} className="text-brand-600" />
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-sm">{t("precios.listas.emptyFinished")}</p>
        </div>
      )}

      {visibles.map((lista) => {
        // Plegada al entrar (Ivan, 08/12/2026): se ve el encabezado y al
        // tocarlo se abre. La abre sola el link que apunta a ella o, en
        // Relacionadas, que tenga lo que se busca.
        const abierta = estaAbierta(abiertas, lista.id, buscadas.has(lista.id));
        const contenido = `lista-${lista.id}`;
        const avisa = avisaLaLista(lista);
        const distintos = esRelacionada(lista) ? distintosDeLaLista(lista, lista.relaciones ?? []) : 0;
        // Con la búsqueda o el filtro por coincidencia o por cadena, el Excel dice cuántas baja.
        const filtrada = esRelacionada(lista) && (filtro.trim() !== "" || vistaFiltra(vistaDe(lista.id)));
        const cuantasSeVen = filtrada ? relacionesQueSeVen(lista).length : 0;
        return (
        <div key={lista.id} className="card overflow-hidden">
          <div className={`flex items-center gap-2.5 px-5 py-2.5 flex-wrap ${abierta ? "border-b border-slate-100 dark:border-slate-800" : ""}`}>
            {/* Todo el encabezado, menos sus botones, abre y cierra la lista. */}
            <button
              type="button"
              onClick={() => plegar(lista.id, abierta)}
              aria-expanded={abierta}
              aria-controls={contenido}
              className="flex items-center gap-2.5 flex-wrap flex-auto min-w-0 -ml-2 px-2 py-1.5 rounded-lg text-left hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
            >
              <ChevronRight size={16} aria-hidden className={`text-slate-400 shrink-0 transition-transform ${abierta ? "rotate-90" : ""}`} />
              {esRelacionada(lista) ? <Link2 size={15} className="text-brand-500 shrink-0" aria-hidden /> : <ClipboardList size={15} className="text-brand-500 shrink-0" aria-hidden />}
              <span className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate min-w-0">{lista.nombre}</span>
              <span className="text-xs text-slate-500 dark:text-slate-400 shrink-0">{t("precios.listas.productCount", { count: lista.items.length })}</span>
              {cambiaron(lista) > 0 && (
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 shrink-0">
                  {t("precios.cambios.enLaLista", { count: cambiaron(lista) })}
                </span>
              )}

              {!lista.es_propia && lista.compartida_por && (
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-violet-500/15 text-violet-600 dark:text-violet-300 shrink-0 flex items-center gap-1">
                  <Share2 size={10} aria-hidden />
                  {t("precios.listas.sharedBy", { name: lista.compartida_por })}
                </span>
              )}

              {lista.estado === "finalizada" && (
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-500/15 text-slate-600 dark:text-slate-300 shrink-0">
                  {t("precios.listas.finishedBadge")}
                </span>
              )}
            </button>

            {editandoFechaId === lista.id ? (
              <div className="flex items-center gap-1 shrink-0">
                <input
                  type="date"
                  value={fechaEditada}
                  onChange={(e) => setFechaEditada(e.target.value)}
                  className="input text-xs py-1 px-2"
                />
                <button
                  onClick={() => guardarFecha(lista.id)}
                  disabled={guardandoFecha}
                  className="text-emerald-500 hover:text-emerald-600 disabled:opacity-40"
                  title={t("precios.listas.saveDuration")}
                >
                  {guardandoFecha ? <Loader2 size={13} className="animate-spin" /> : <Check size={14} />}
                </button>
                <button onClick={() => setEditandoFechaId(null)} className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
                  <X size={14} />
                </button>
              </div>
            ) : (
              <button
                onClick={() => lista.es_propia && lista.estado === "activa" && abrirEdicionFecha(lista)}
                className={`text-[11px] px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-600 dark:text-sky-300 shrink-0 flex items-center gap-1 ${
                  lista.es_propia && lista.estado === "activa" ? "hover:bg-sky-500/25 cursor-pointer" : "cursor-default"
                }`}
                title={lista.es_propia && lista.estado === "activa" ? t("precios.listas.editDuration") : undefined}
              >
                <CalendarClock size={10} />
                {lista.fecha_fin
                  ? t("precios.listas.durationUntil", { date: formatFecha(lista.fecha_fin, i18n.language, "") })
                  : t("precios.listas.durationUnlimited")}
                {lista.es_propia && lista.estado === "activa" && <Pencil size={9} className="opacity-60" />}
              </button>
            )}

            {/* Sus avisos (Ivan, 08/12/2026): de cada persona, también en una
                compartida. Una finalizada no se chequea: no hay qué avisar. */}
            {lista.estado === "activa" && (
              <CampanitaDeAvisos
                prendida={avisa}
                guardando={cambiandoAvisos?.lista === lista.id && cambiandoAvisos.relacion === null}
                onCambiar={() => cambiarAvisos(lista)}
                ayuda={t(avisa ? "precios.avisos.listaAyudaPrendida" : "precios.avisos.listaAyudaApagada")}
              />
            )}
            {lista.estado === "activa" && distintos > 0 && (
              <span className="text-[11px] text-slate-500 dark:text-slate-400 shrink-0">
                {t(avisa ? "precios.avisos.productosSinAvisos" : "precios.avisos.productosConAvisos", { count: distintos })}
              </span>
            )}

            {lista.estado === "finalizada" && (
              <button
                onClick={() => exportarHistorial(lista)}
                disabled={exportando === lista.id}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 hover:bg-emerald-500/25 transition-colors shrink-0 disabled:opacity-40"
              >
                {exportando === lista.id ? <Loader2 size={13} className="animate-spin" /> : <Download size={13} />}
                {t("precios.downloadExcel")}
              </button>
            )}

            {(lista.relaciones?.length ?? 0) > 0 && (
              <button
                onClick={() => bajarRelaciones(lista)}
                title={t(filtrada ? "precios.relacionados.bajarLasQueSeVenAyuda" : "precios.relacionados.bajarRelacionesAyuda")}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 hover:bg-emerald-500/25 transition-colors shrink-0"
              >
                <Download size={13} />
                {filtrada ? t("precios.relacionados.bajarLasQueSeVen", { count: cuantasSeVen }) : t("precios.relacionados.bajarRelaciones")}
              </button>
            )}

            {lista.es_propia && lista.estado === "finalizada" && (
              <button
                onClick={() => reactivar(lista)}
                disabled={finalizando === lista.id}
                title={t("precios.listas.reactivarAyuda")}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-brand-600/10 text-brand-700 dark:text-brand-300 hover:bg-brand-600/20 transition-colors shrink-0 disabled:opacity-40"
              >
                {finalizando === lista.id ? <Loader2 size={13} className="animate-spin" /> : <RotateCcw size={13} />}
                {t("precios.listas.reactivar")}
              </button>
            )}

            {lista.es_propia && lista.estado === "activa" && lista.items.some((it) => !it.relacion_id) && (
              <button
                onClick={() => relacionarLista(lista)}
                disabled={relacionando === lista.id}
                className="flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-brand-600/10 text-brand-700 dark:text-brand-300 hover:bg-brand-600/20 transition-colors shrink-0 disabled:opacity-50"
                title={t("precios.relacionados.relacionarListaAyuda")}
              >
                {relacionando === lista.id ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
                {relacionando === lista.id ? t("precios.relacionados.relacionando") : t("precios.relacionados.relacionarLista")}
              </button>
            )}

            {lista.es_propia && lista.estado === "activa" && (
              <>
                <button
                  onClick={() => setCompartiendoLista(lista)}
                  className="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors shrink-0"
                  title={t("precios.listas.compartir.title")}
                >
                  <Share2 size={14} />
                </button>
                <button
                  onClick={() => finalizarAhora(lista.id)}
                  disabled={finalizando === lista.id}
                  className="text-slate-400 hover:text-amber-600 dark:hover:text-amber-400 transition-colors shrink-0 disabled:opacity-40"
                  title={t("precios.listas.finalizeNow")}
                >
                  {finalizando === lista.id ? <Loader2 size={14} className="animate-spin" /> : <CheckCircle2 size={14} />}
                </button>
              </>
            )}

            {!lista.es_propia && (
              <button
                onClick={() => salirDeCompartida(lista.id)}
                disabled={saliendoDe === lista.id}
                className="text-slate-400 hover:text-red-500 dark:hover:text-red-400 transition-colors shrink-0 disabled:opacity-40"
                title={t("precios.listas.leaveShared")}
              >
                {saliendoDe === lista.id ? <Loader2 size={14} className="animate-spin" /> : <LogOut size={14} />}
              </button>
            )}

            {lista.es_propia && (
              <button
                onClick={() => eliminarLista(lista.id)}
                disabled={borrando === lista.id}
                className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors shrink-0 disabled:opacity-40"
                title={t("precios.listas.deleteList")}
              >
                <Trash2 size={14} />
              </button>
            )}
          </div>

          {/* Cerrada no se dibuja nada adentro: ni sus productos ni sus fotos. */}
          <div id={contenido} hidden={!abierta}>
          {abierta && (esRelacionada(lista) ? (
            <Relacionadas
              lista={lista} filtro={filtro} puedeIA={puedeIA} onCambio={cambiarLista} onRecargar={cargar} cambiosDesde={cambiosDesde}
              onAvisos={(rel) => cambiarAvisos(lista, rel)}
              guardandoAvisos={cambiandoAvisos?.lista === lista.id ? cambiandoAvisos.relacion : null}
              vista={vistaDe(lista.id)}
              onVista={(v) => setVistas((prev) => ({ ...prev, [lista.id]: v }))}
            />
          ) : lista.items.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-6">{t("precios.listas.emptyList")}</p>
          ) : (
            <div className="divide-y divide-slate-50 dark:divide-slate-800">
              {(cambiosDesde ? primero(lista.items, (it) => cambioAvisado(lista, it, cambiosDesde)) : lista.items).map((item) => {
                const movio = cambiosDesde && cambioAvisado(lista, item, cambiosDesde) ? item.antes! : null;
                // 'moneda': pasó de pesos a dólares (o al revés), no subió ni bajó.
                const sentido = movio ? cambio({ precio_actual: item.precio_actual, moneda: item.moneda, antes: movio }) : null;
                return (
                <div key={item.id} className={`flex items-center gap-3 px-5 py-3 ${movio ? "bg-amber-50/70 dark:bg-amber-950/20 shadow-[inset_3px_0_0_theme(colors.amber.400)]" : ""}`}>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-slate-800 dark:text-slate-200 truncate">{item.nombre}</p>
                    <div className="flex items-center gap-2 mt-1 flex-wrap">
                      <CadenaBadge tienda={item.tienda} />
                      {item.sucursal_nombre && (
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">{item.sucursal_nombre}</span>
                      )}
                      <span className="text-[11px] text-slate-400">
                        {t("precios.listas.lastCheck")}: {formatFecha(item.ultimo_chequeo, i18n.language, t("precios.listas.neverChecked"))}
                      </span>
                    </div>
                  </div>
                  {lista.es_propia && lista.estado === "activa" && (
                    <BuscarGemelos
                      origen={{ tipo: "item", item }}
                      destino={{ watchlistId: lista.id, nombre: lista.nombre }}
                      onGuardado={(g) => { cargar(); setTab("relacionadas"); setAbiertas((prev) => abrir(prev, [g.watchlistId])); }}
                      compacto
                    />
                  )}
                  {movio && sentido && (
                    <span
                      className={`inline-flex items-center gap-0.5 text-[11px] shrink-0 ${sentido === "moneda" ? "text-slate-500 dark:text-slate-400" : sentido === "baja" ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}
                      title={t("precios.cambios.antes", { precio: fMoneyByCurrency(movio.precio, movio.moneda) })}
                    >
                      {sentido === "moneda" ? <ArrowLeftRight size={12} aria-hidden /> : sentido === "baja" ? <ArrowDown size={12} aria-hidden /> : <ArrowUp size={12} aria-hidden />}
                      <span className="line-through opacity-80">{fMoneyByCurrency(movio.precio, movio.moneda)}</span>
                      {sentido === "moneda" && <span>{t("precios.cambios.otraMoneda")}</span>}
                    </span>
                  )}
                  <span className="text-sm font-bold text-slate-900 dark:text-slate-100 shrink-0">
                    {item.precio_actual === null
                      ? <span className="text-xs font-normal text-slate-400">{t("precios.relacionados.noEnSucursal")}</span>
                      : fMoneyByCurrency(item.precio_actual, item.moneda)}
                  </span>
                  <a
                    // Solo links web: un "javascript:" guardado en una lista compartida se ejecutaría al tocarlo.
                    href={/^https?:\/\//i.test(item.url ?? "") ? item.url : undefined}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 transition-colors shrink-0"
                    title={t("precios.viewInStore")}
                  >
                    <ExternalLink size={14} />
                  </a>
                  {lista.es_propia && (
                    <button
                      onClick={() => eliminarItem(lista.id, item.id)}
                      className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors shrink-0"
                      title={t("precios.listas.unfollow")}
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
                );
              })}
            </div>
          ))}
          </div>
        </div>
        );
      })}

      {compartiendoLista && (
        <CompartirListaModal
          watchlistId={compartiendoLista.id}
          nombre={compartiendoLista.nombre}
          onClose={() => setCompartiendoLista(null)}
        />
      )}
    </div>
  );
}
