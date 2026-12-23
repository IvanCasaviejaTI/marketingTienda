"use client";
// El marco de las herramientas de Clientes VIP (22/12/2026): lo que se ve igual en todas y se dibuja una sola vez,
// porque vive en el layout. El encabezado (el mes, «Descargar Excel» y «Cargar archivo»), la barra de las
// herramientas, el filtro general, el aviso de un mes viejo, la banda de calidad, el aviso de la etapa 2, los errores
// con «Reintentar» o «Sacar el filtro», las ventanas (comparar dos grupos, cargar el archivo, bajar el Excel,
// registrar una acción, la ficha de un cliente, el filtro y el menú de herramientas del celular) y Valentina, que al
// filtrar lleva a Clientes.
//
// La barra queda fija arriba al bajar (la <nav> misma es la que se pega: antes el div fijo estaba adentro de una <nav>
// de su mismo alto y se iba con el scroll). En la notebook, pestañas subrayadas con el grupo del filtro a la derecha y,
// en Análisis, sus tres partes. En el celular, una sola fila: la herramienta en la que se está (abre el menú con todas,
// sin nada cortado ni scroll de costado), «Filtrar» con el grupo y «Comparar». Al cambiar de herramienta en el celular
// la página arranca donde empieza la barra: lo de la herramienta se ve sin bajar.
//
// Con vida (22/12/2026, Ivan: «la vista de clientes VIP sigue siendo tara»): cada pestaña, el botón del celular y cada
// fila del menú llevan el ícono de su herramienta y el color de su familia (components/clientes-vip/aspecto.tsx): la
// activa, subrayada en ese color; el nombre, siempre en tinta. Con 7 o más herramientas el menú se agrupa por familia.
// Las pestañas que no entran en la fila (a 768 px con los íconos, o con las herramientas de las etapas 5 y 6) van a
// «Más», que abre el mismo menú con todas; la de ahora queda siempre a la vista (pestanasQueEntran).
//
// La etapa 5 (23/12/2026) suma dos herramientas (Días y canal, Oportunidades) y sus ventanas, una sola vez acá: el
// margen por artículo, el cierre del año, una categoría de Oportunidades y anular una carga de costos o del gasto total.
//
// Etapa 6 (22/12/2026): la barra suma Selección y Loyalty (las que no entran van a «Más») y las ventanas nuevas: «Cómo
// se compone» (desde Qué hacer), «Peso por categoría y sucursal» (desde Análisis) y «Regla de selección» (desde
// Selección). La carga se abre con su tipo. Los saltos a las partes de Selección y de Loyalty, solo a las que están
// dibujadas (partesQueSeVen): sin la venta de todos los clientes, «La regla · Hoy · La caída» no llevaban a ningún lado.
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown, Download, FileUp, Filter, GitCompareArrows, Loader2, Lock, Star } from "lucide-react";
import Ventana from "@/components/ui/Ventana";
import {
  DE_LA_GRILLA, HERRAMIENTAS, USAN_LA_EXPLICACION, gruposDeLaGrilla, lineasDeEstado, pestanasQueEntran, scrollAlCambiar,
  type Herramienta,
} from "@/lib/clientes-vip/herramientas";
import { ICONO, tono } from "./aspecto";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { partesQueSeVen } from "@/lib/clientes-vip/etapa6";
import CargarArchivo from "./CargarArchivo";
import CompararGrupos from "./CompararGrupos";
import DescargarExcel from "./DescargarExcel";
import FiltroGeneral from "./FiltroGeneral";
import { FichaCliente } from "./ListaClientes";
import RegistrarAccion from "./RegistrarAccion";
import ValentinaEnClientesVip from "./ValentinaEnClientesVip";
import { BandaDeCalidad } from "./Gestion";
import Composicion from "./Composicion";
import { PesoPorCategoria } from "./PesoEnLaTienda";
import { VentanaDeLaRegla } from "./Seleccion";
import { AvisoDeLaExplicacion } from "./Explicacion";
import { CAJA } from "./Piezas";
import EnlaceVip from "./EnlaceVip";
import { llevarA, porElHistorial, useVip } from "./ProveedorVip";
import { VentanaDelMargen } from "./MargenPorArticulo";
import { VentanaDelCierre } from "./CierreDelAnio";
import { VentanaDeLaCategoria } from "./Oportunidades";
import { AnularCarga } from "./CargasExternas";
import { AvisoDelTrabajo, useLineasE5 } from "./Etapa5Comun";

const NOTA = "text-slate-500 dark:text-slate-400";
/** El foco con teclado: el azul de siempre (nunca el color de la familia). */
const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";
/** El ícono de una herramienta en el color de su familia (el del Resumen, en gris: es la entrada). */
const ICONO_EN_SU_COLOR = (h: Herramienta) => (h === "resumen" ? "text-slate-500 dark:text-slate-400" : "text-[color:var(--vip-acento)]");

/** El grupo del filtro, en la barra de la notebook: lleva a la fila del filtro (un botón, no un href="#…": esos pasos
 *  del historial quedaban sin el estado de Next y «atrás» desincronizaba la pantalla). */
function irAlFiltro() {
  llevarA("filtro-general");
  document.querySelector<HTMLElement>("#filtro-general select")?.focus({ preventScroll: true });
}

/** Las pestañas que entran en la fila de la notebook: mide cada una (en la regla, invisible) y el ancho de la fila,
 *  cada vez que cambian (la ventana, el menú del costado, el filtro, el idioma o la letra cuando termina de cargar).
 *  Antes de medir, todas. */
function usePestanasQueEntran(actual: number) {
  const fila = useRef<HTMLUListElement>(null);
  const regla = useRef<HTMLUListElement>(null);
  const [entran, setEntran] = useState<{ visibles: number[]; enMas: number } | null>(null);
  useLayoutEffect(() => {
    const lista = fila.current;
    const medidas = regla.current;
    if (!lista || !medidas || typeof ResizeObserver === "undefined") return;
    const medir = () => {
      const items = [...medidas.children] as HTMLElement[];
      const anchos = items.slice(0, HERRAMIENTAS.length).map((el) => el.getBoundingClientRect().width);
      const mas = items[HERRAMIENTAS.length]?.getBoundingClientRect().width ?? 0;
      const separacion = parseFloat(getComputedStyle(lista).columnGap) || 0;
      // Oculta (el celular), la fila mide 0: no hay nada que acomodar.
      if (!lista.clientWidth) return;
      const nuevo = pestanasQueEntran(anchos, lista.clientWidth - 1, mas, separacion, actual);
      setEntran((antes) => (antes && antes.enMas === nuevo.enMas && antes.visibles.join() === nuevo.visibles.join() ? antes : nuevo));
    };
    medir();
    const observador = new ResizeObserver(medir);
    observador.observe(lista);
    observador.observe(medidas);
    return () => observador.disconnect();
  }, [actual]);
  return { fila, regla, visibles: entran?.visibles ?? HERRAMIENTAS.map((_, i) => i), enMas: entran?.enMas ?? 0 };
}

function Barra() {
  const { herramienta, t, hay, textoDelFiltroActual, tablero, setHojaHerramientas, setHojaDelFiltro, abrirComparar, e6 } = useVip();
  const nombre = (h: Herramienta) => t(`clientesVip.herramientas.nombre.${h}`);
  const partes = herramienta ? partesQueSeVen(herramienta, { seleccion: e6.seleccion.datos, loyalty: e6.loyalty.datos }) : undefined;
  const actual = herramienta ?? "resumen";
  const IconoActual = ICONO[actual];
  const { fila, regla, visibles, enMas } = usePestanasQueEntran(HERRAMIENTAS.indexOf(actual));
  const botonCel = "flex min-h-[44px] items-center gap-2 rounded-md border bg-white text-sm dark:bg-slate-900";
  const pestana = "-mb-px flex h-11 items-center gap-1.5 whitespace-nowrap border-b-2 px-3 text-sm";
  // Se pega al borde de arriba de <main>: el top negativo es su relleno (pt-3, sm:pt-5, lg:pt-6), y los márgenes
  // negativos, el de los costados. Con top-0 quedaba a 19 px del borde y lo de abajo se veía pasar por esa franja.
  return (
    <nav data-vip-barra aria-label={t("clientesVip.herramientas.navegacion")}
         className="sticky -top-3 z-20 -mx-3 border-b border-slate-200 bg-slate-50 px-3 dark:border-slate-800 dark:bg-slate-950 sm:-top-5 sm:-mx-5 sm:px-5 lg:-top-6 lg:-mx-6 lg:px-6">
      {/* Notebook: las pestañas que entran (las demás, en «Más») y, con filtro, el grupo a la derecha. */}
      <div className="relative hidden md:block">
        {/* La regla: cada pestaña como se ve elegida (en negrita, la más ancha) y «Más», para medir lo que ocupan. */}
        <ul ref={regla} aria-hidden className="pointer-events-none invisible absolute left-0 top-0 flex h-0 w-max gap-1 overflow-hidden">
          {HERRAMIENTAS.map((h) => {
            const Icono = ICONO[h];
            return <li key={h} className={`${pestana} shrink-0 font-semibold`}><Icono size={16} className="shrink-0" />{nombre(h)}</li>;
          })}
          <li className={`${pestana} shrink-0`}>{t("clientesVip.herramientas.mas", { n: HERRAMIENTAS.length })}<ChevronDown size={16} className="shrink-0" /></li>
        </ul>
        <div className="flex items-end justify-between gap-4">
          <ul ref={fila} className="flex min-w-0 flex-1 items-end gap-1 overflow-x-clip">
            {visibles.map((i) => {
              const h = HERRAMIENTAS[i];
              const Icono = ICONO[h];
              const esta = h === herramienta;
              // El ícono: en el color de su familia si es la activa o al pasar el mouse; si no, gris.
              const colorDelIcono = esta ? "text-[color:var(--vip-acento)]" : "text-slate-500 group-hover:text-[color:var(--vip-acento)] dark:text-slate-400 dark:group-hover:text-[color:var(--vip-acento)]";
              return (
                <li key={h} className="shrink-0">
                  <EnlaceVip a={h} actual={esta} tono className={`group ${pestana} transition-colors duration-150 ${FOCO} ${esta
                    ? "border-[color:var(--vip-acento)] font-semibold text-slate-900 dark:text-slate-100"
                    : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900 dark:text-slate-300 dark:hover:border-slate-600 dark:hover:text-slate-100"}`}>
                    <Icono size={16} aria-hidden className={`shrink-0 transition-colors duration-150 ${colorDelIcono}`} />
                    {nombre(h)}
                  </EnlaceVip>
                </li>
              );
            })}
            {enMas > 0 && (
              <li className="shrink-0">
                <button type="button" onClick={() => setHojaHerramientas(true)} aria-haspopup="dialog"
                        aria-label={t("clientesVip.herramientas.masAria", { n: enMas })}
                        className={`${pestana} border-transparent text-slate-600 transition-colors duration-150 hover:border-slate-300 hover:text-slate-900 dark:text-slate-300 dark:hover:border-slate-600 dark:hover:text-slate-100 ${FOCO}`}>
                  {t("clientesVip.herramientas.mas", { n: enMas })}
                  <ChevronDown size={16} aria-hidden className="shrink-0" />
                </button>
              </li>
            )}
          </ul>
          {hay && (
            <button type="button" onClick={irAlFiltro} title={t("clientesVip.herramientas.irAlFiltro")}
                    className="mb-2 flex min-w-0 max-w-[40%] shrink-0 items-center gap-1.5 rounded-md border border-[#2a78d6] bg-[#2a78d6]/10 px-2.5 py-1 text-xs font-medium text-slate-800 dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100">
              <Filter size={12} aria-hidden className="shrink-0" />
              <span className="truncate">{t("clientesVip.filtro.activo", { texto: textoDelFiltroActual })}</span>
            </button>
          )}
        </div>
        {/* Las partes de una herramienta larga (Análisis): saltar a cada una sin bajar todo. */}
        {partes && (
          <ul aria-label={t("clientesVip.herramientas.partesDe", { herramienta: nombre(actual) })} className="flex flex-wrap gap-x-1 pb-1.5 pt-1">
            {partes.map((p) => (
              <li key={p}>
                <button type="button" onClick={() => llevarA(p)}
                        className="rounded px-2 py-1 text-xs text-slate-600 hover:bg-slate-200/70 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100">
                  {t(`clientesVip.herramientas.partes.${p}`)}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Celular: una fila. La herramienta de ahora abre el menú; «Filtrar» abre la hoja del filtro. */}
      <div className="flex items-center gap-2 py-2 md:hidden">
        <button type="button" onClick={() => setHojaHerramientas(true)} aria-haspopup="dialog" {...tono(actual)}
                aria-label={t("clientesVip.herramientas.abrirMenu", { actual: nombre(actual) })}
                className={`${botonCel} min-w-0 flex-1 border-slate-300 px-3 font-semibold text-slate-900 dark:border-slate-600 dark:text-slate-100`}>
          <IconoActual size={16} aria-hidden className={`shrink-0 ${ICONO_EN_SU_COLOR(actual)}`} />
          <span className="truncate">{nombre(actual)}</span>
          <ChevronDown size={16} aria-hidden className="ml-auto shrink-0 text-slate-500 dark:text-slate-400" />
        </button>
        <button type="button" onClick={() => setHojaDelFiltro(true)} aria-haspopup="dialog"
                aria-label={hay ? t("clientesVip.filtro.activo", { texto: textoDelFiltroActual }) : t("clientesVip.filtro.filtrar")}
                className={`${botonCel} max-w-[46%] px-3 font-medium ${hay
                  ? "border-[#2a78d6] bg-[#2a78d6]/10 text-slate-900 dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100"
                  : "border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200"}`}>
          <Filter size={15} aria-hidden className="shrink-0" />
          <span className="truncate">{hay ? textoDelFiltroActual : t("clientesVip.filtro.filtrar")}</span>
        </button>
        {tablero?.ultimo_mes && (
          <button type="button" onClick={abrirComparar} aria-label={t("clientesVip.comparar.abrir")} title={t("clientesVip.comparar.abrir")}
                  className={`${botonCel} w-11 shrink-0 justify-center border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200`}>
            <GitCompareArrows size={17} aria-hidden />
          </button>
        )}
      </div>
    </nav>
  );
}

/** El menú de las herramientas (celular): todas, con su ícono, para qué sirve cada una y lo que ya se sabe; la de
 *  ahora, marcada con la raya de su color. Las partes de Análisis llevan directo a cada una. Los links reemplazan el
 *  paso del menú en el historial. Con 7 o más herramientas, agrupadas por familia (como la grilla de la entrada). */
function MenuDeHerramientas() {
  const v = useVip();
  const { t, herramienta, idioma, setHojaHerramientas } = v;
  const etapa5 = useLineasE5();
  const lineas = lineasDeEstado(t, idioma, {
    gestion: v.g, acciones: v.acciones.datos, tablero: v.tablero, grupo: v.infoDelGrupo, hayFiltro: v.hay, etapa5,
    seleccion: v.e6.seleccion.datos, loyalty: v.e6.loyalty.datos,
  });
  const fila = `flex min-h-[44px] w-full flex-col items-start gap-0.5 py-3 pl-3 pr-2 text-left ${FOCO}`;
  const partesDe = (h: Herramienta) => partesQueSeVen(h, { seleccion: v.e6.seleccion.datos, loyalty: v.e6.loyalty.datos });
  const cerrarY = (id?: string) => { setHojaHerramientas(false); if (id) setTimeout(() => llevarA(id), 150); };
  const lista = "divide-y divide-slate-200 dark:divide-slate-800";
  const filas = (cuales: readonly Herramienta[]) => cuales.map((h) => {
    const esta = h === herramienta;
    const Icono = ICONO[h];
    const contenido = (
      <>
        <span className="flex items-center gap-2">
          <Icono size={18} aria-hidden className={`shrink-0 ${ICONO_EN_SU_COLOR(h)}`} />
          <span className="text-[15px] font-semibold text-slate-900 dark:text-slate-100">{t(`clientesVip.herramientas.nombre.${h}`)}</span>
        </span>
        <span className="text-sm leading-snug text-slate-600 dark:text-slate-300">{t(`clientesVip.herramientas.paraQue.${h}`)}</span>
        {h !== "resumen" && lineas[h] && <span className={`text-xs tabular-nums ${NOTA}`}>{lineas[h]}</span>}
      </>
    );
    const borde = `border-l-[3px] ${esta ? "border-[color:var(--vip-acento)]" : "border-transparent"}`;
    return (
      <li key={h} className="py-1">
        {esta ? (
          <button type="button" aria-current="page" onClick={() => cerrarY()} {...tono(h)} className={`${fila} ${borde}`}>{contenido}</button>
        ) : (
          <EnlaceVip a={h} reemplazar tono className={`${fila} ${borde} rounded-r-md hover:bg-slate-50 dark:hover:bg-slate-800/60`}>{contenido}</EnlaceVip>
        )}
        {partesDe(h) && (
          <ul aria-label={t("clientesVip.herramientas.partesDe", { herramienta: t(`clientesVip.herramientas.nombre.${h}`) })}
              className="mb-1 ml-3 flex flex-wrap gap-1.5 pl-2">
            {partesDe(h)!.map((p) => {
              const clase = "inline-flex min-h-[44px] items-center rounded-md border border-slate-200 px-3 text-sm text-slate-700 dark:border-slate-700 dark:text-slate-200";
              return (
                <li key={p}>
                  {esta
                    ? <button type="button" onClick={() => cerrarY(p)} className={clase}>{t(`clientesVip.herramientas.partes.${p}`)}</button>
                    : <EnlaceVip a={h} ancla={p} reemplazar className={clase}>{t(`clientesVip.herramientas.partes.${p}`)}</EnlaceVip>}
                </li>
              );
            })}
          </ul>
        )}
      </li>
    );
  });
  const grupos = gruposDeLaGrilla(DE_LA_GRILLA);
  if (grupos.length === 1 && grupos[0].familia === null) return <ul className={`-my-2 ${lista}`}>{filas(HERRAMIENTAS)}</ul>;
  return (
    <div className="-my-2">
      <ul className={lista}>{filas(["resumen"])}</ul>
      {grupos.map((g) => (
        <section key={g.familia} aria-label={t(`clientesVip.herramientas.familia.${g.familia}`)}>
          <h3 className="border-t border-slate-200 pb-1 pt-4 text-sm font-semibold text-slate-900 dark:border-slate-800 dark:text-slate-100">
            {t(`clientesVip.herramientas.familia.${g.familia}`)}
          </h3>
          <ul className={lista}>{filas(g.herramientas)}</ul>
        </section>
      ))}
    </div>
  );
}

/** El scroll al cambiar de herramienta (lo puro en scrollAlCambiar): con «atrás», donde estaba; en el celular, donde
 *  empieza la barra; en la notebook, arriba (o donde empieza la barra si se había bajado más). El que hace scroll es
 *  <main>. */
function useScrollDeLasHerramientas() {
  const { herramienta } = useVip();
  const posiciones = useRef(new Map<string, number>());
  const actual = useRef<string | null>(null);
  useEffect(() => {
    const main = document.querySelector("main");
    if (!main) return;
    const guardar = () => { if (actual.current) posiciones.current.set(actual.current, main.scrollTop); };
    main.addEventListener("scroll", guardar, { passive: true });
    return () => main.removeEventListener("scroll", guardar);
  }, []);
  useEffect(() => {
    const main = document.querySelector("main");
    const antes = actual.current;
    actual.current = herramienta;
    if (!main || !herramienta || antes === null || antes === herramienta) return;
    const volver = porElHistorial() ? posiciones.current.get(herramienta) : undefined;
    // Con un ancla (#como-nos-fue) la herramienta la lleva a la vista.
    if (volver === undefined && window.location.hash) return;
    requestAnimationFrame(() => {
      // Dónde empieza la barra sin pegarse: abajo del encabezado, más su margen.
      const encabezado = document.querySelector<HTMLElement>("[data-vip-encabezado]");
      const barra = document.querySelector<HTMLElement>("[data-vip-barra]");
      const arriba = main.getBoundingClientRect().top;
      const donde = encabezado && barra
        ? encabezado.getBoundingClientRect().bottom - arriba + main.scrollTop + parseFloat(getComputedStyle(barra).marginTop || "0")
        : 0;
      const celular = window.matchMedia("(max-width: 767px)").matches && herramienta !== "resumen";
      main.scrollTop = scrollAlCambiar({ celular, ahora: main.scrollTop, barra: donde, volver });
    });
  }, [herramienta]);
}

export default function MarcoVip({ children }: { children: ReactNode }) {
  const v = useVip();
  const {
    user, ve, carga, t, idioma, herramienta, mes, filtro, hay, filtroB, bElegido, comparar, tablero, errorTablero, g, viendo,
    errorGestion, errorDelFiltroGestion, valorQueNoExiste, perfil, version, ultimoMes, sobre, aviso, ignorados,
  } = v;
  useScrollDeLasHerramientas();

  if (user && !ve) {
    return (
      <div className={`${CAJA} p-8 max-w-lg mx-auto mt-10 text-center`}>
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">{t("clientesVip.herramientas.sinPermiso")}</p>
        <p className="mt-1 text-xs text-slate-500">{t("clientesVip.herramientas.sinPermisoAyuda")}</p>
      </div>
    );
  }

  const botonReintentar = (
    <button type="button" onClick={v.reintentar} className="font-medium underline underline-offset-2">{t("clientesVip.herramientas.encabezado.reintentar")}</button>
  );
  const hayDatos = !!(tablero?.ultimo_mes || g || errorDelFiltroGestion);
  const sinDatos = !!tablero && !tablero.ultimo_mes;
  const conFiltro = !!(tablero?.ultimo_mes || g || hay);
  const usaLaEtapa2 = !!herramienta && USAN_LA_EXPLICACION.has(herramienta) && herramienta !== "datos";
  const subtitulo = ultimoMes
    ? (mes ? t("clientesVip.herramientas.encabezado.informeConHasta", { mes: mesEn(mes, idioma), ultimo: mesEn(ultimoMes, idioma) })
      : t("clientesVip.herramientas.encabezado.informe", { mes: mesEn(ultimoMes, idioma) }))
    : t("clientesVip.herramientas.encabezado.sinDatos");

  return (
    <div className="animate-fade-in w-full space-y-4">
      <div data-vip-encabezado className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          <Star size={20} className="shrink-0 text-slate-400" aria-hidden />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Clientes VIP</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">{subtitulo}</p>
          </div>
        </div>
        {/* En el celular: el mes a lo ancho y, abajo, los dos botones de a mitad (sin partir los textos). */}
        <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-center">
          {tablero?.ultimo_mes && (
            <label className="col-span-2 flex min-w-0 items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <span>{t("clientesVip.herramientas.encabezado.mes")}</span>
              <select value={mes ?? ""} onChange={(e) => v.setMes(e.target.value || null)} aria-label={t("clientesVip.herramientas.encabezado.elegirMes")}
                      className={`min-h-[44px] min-w-0 flex-1 rounded-md border bg-transparent px-2 py-1.5 text-sm sm:min-h-[40px] sm:flex-none ${mes ? "border-[#2a78d6] text-slate-900 dark:text-slate-100" : "border-slate-200 dark:border-slate-700"}`}>
                {/* Vacío: el informe del último mes y la lista con todos los clientes; un mes: solo los que compraron ese mes. */}
                <option value="">{t("clientesVip.herramientas.encabezado.ultimoMes")}</option>
                {[...tablero.meses].reverse().map((m) => <option key={m.mes} value={m.mes}>{mesEn(m.mes, idioma)}</option>)}
              </select>
            </label>
          )}
          {tablero?.ultimo_mes && (
            <button type="button" onClick={() => v.setBajandoExcel(true)}
                    className={`btn-secondary flex min-h-[44px] items-center gap-2 whitespace-nowrap px-3 text-sm sm:min-h-0 sm:px-4 ${carga ? "" : "col-span-2"}`}>
              <Download size={15} aria-hidden /> {t("clientesVip.excel.boton")}
            </button>
          )}
          {carga && (
            <button type="button" onClick={() => v.abrirCarga()}
                    className={`btn-primary flex min-h-[44px] items-center gap-2 whitespace-nowrap px-3 text-sm sm:min-h-0 sm:px-5 ${tablero?.ultimo_mes ? "" : "col-span-2"}`}>
              <FileUp size={15} aria-hidden /> {t("clientesVip.herramientas.encabezado.cargar")}
            </button>
          )}
        </div>
      </div>

      {(hayDatos || hay) && <Barra />}

      {/* El filtro general: uno solo para todas las herramientas. En la notebook, en línea; en el celular, en la barra
          (abre la hoja). */}
      {conFiltro && (
        <div className="hidden md:block">
          <FiltroGeneral filtro={filtro} onCambio={v.setFiltro} sucursales={perfil?.sucursales ?? null}
                         hayCanal={perfil?.hayCanal ?? true} sobre={sobre} aviso={aviso} ignorados={ignorados}
                         cargando={hay && !v.gDelFiltro && !errorDelFiltroGestion} persona={v.personaDelFiltro}
                         onComparar={tablero?.ultimo_mes ? v.abrirComparar : undefined} />
        </div>
      )}
      {ignorados.length > 0 && (
        <p role="alert" className="text-xs text-amber-800 dark:text-amber-300 md:hidden">
          {t(ignorados.length === 1 ? "clientesVip.filtro.ignorado" : "clientesVip.filtro.ignorados", { cuales: ignorados.join(", ") })}
        </p>
      )}

      {tablero?.ultimo_mes && mes && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#2a78d6]/40 bg-[#2a78d6]/5 px-4 py-2.5 text-sm text-slate-700 dark:text-slate-200">
          <span>{t("clientesVip.herramientas.mesViejo", { mes: mesEn(mes, idioma) })}</span>
          <button type="button" onClick={() => v.setMes(null)} className="text-sm underline text-slate-600 dark:text-slate-300">{t("clientesVip.herramientas.encabezado.volverAlUltimo")}</button>
        </div>
      )}

      {/* Si el tablero falla, el informe del mes que ya llegó se ve igual; lo que falta sale del tablero. */}
      {errorTablero && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {errorTablero}
          {!tablero && g && ` ${t("clientesVip.herramientas.sinTablero")}`}
          {!tablero && <> {botonReintentar}</>}
        </p>
      )}

      {/* Solo la del mes que se mira: mientras llega otro, sus avisos se leerían como de ese. En Datos no va: ahí está
          el panel entero. */}
      {g && viendo && herramienta !== "datos" && (
        <BandaDeCalidad g={g} onVer={tablero ? () => v.irAHerramienta("datos", { ancla: "calidad" }) : undefined} />
      )}
      {/* El aviso de la etapa 2 (se está armando, espera, falló, es de la versión anterior), en todas las herramientas
          que la usan: antes estaba solo en Análisis y en Qué hacer los bloques desaparecían sin decir por qué. En Datos,
          adentro del panel. */}
      {g && viendo && usaLaEtapa2 && <AvisoDeLaExplicacion v={v.exp} puedeRearmar={carga} />}
      {/* La etapa 5, después de una carga: lo nuevo se está armando y se actualiza solo (antes no se decía nada). */}
      <AvisoDelTrabajo />

      {errorGestion && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50/60 px-4 py-3 text-sm text-red-800 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300">
          {errorDelFiltroGestion ? (
            // Sin perfil del mes (se está armando, falló…) o un valor que ese mes no existe: por qué, y sacar el filtro.
            <>
              <p className="font-semibold">{t(valorQueNoExiste ? "clientesVip.filtro.noSePuedeTitulo" : "clientesVip.filtro.sinPerfilTitulo")}</p>
              <p className="mt-0.5">{errorGestion}{v.reintentaSolo ? ` ${t("clientesVip.herramientas.reintentaSolo")}` : ""}</p>
              <button type="button" onClick={v.sacarFiltro} className="mt-1.5 font-medium underline underline-offset-2">{t("clientesVip.filtro.sacar")}</button>
            </>
          ) : (
            <>{errorGestion}{tablero ? ` ${t("clientesVip.herramientas.sinInforme")}` : ""} {botonReintentar}</>
          )}
        </div>
      )}

      {!tablero && !errorTablero && !g ? (
        <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>
      ) : sinDatos ? (
        <div className={`${CAJA} p-8 text-center`}>
          <p className="text-sm text-slate-700 dark:text-slate-200">{t("clientesVip.herramientas.vacio.titulo")}</p>
          <p className="mt-1 text-xs text-slate-500">{t(carga ? "clientesVip.herramientas.vacio.cargar" : "clientesVip.herramientas.vacio.esperar")}</p>
          {/* Sin meses cargados, el costo y el gasto total no sirven: directo al archivo del mes. */}
          {carga && <button type="button" onClick={() => v.abrirCarga("mes")} className="mt-4 btn-primary mx-auto text-sm">{t("clientesVip.herramientas.encabezado.cargar")}</button>}
        </div>
      ) : (
        // Abajo, el lugar del botón de Valentina (fijo): lo último de cada herramienta se puede subir por encima de él.
        <div className="pb-24 pt-2">{children}</div>
      )}

      {/* Las ventanas, una sola vez. «Atrás» las cierra (ProveedorVip); la carga sobrevive al cambio de herramienta. */}
      {comparar && tablero?.ultimo_mes && (
        <Ventana titulo={t("clientesVip.comparar.titulo")} onCerrar={v.cerrarComparar} ancho="grande">
          <CompararGrupos mes={mes} a={v.aComparar} b={filtroB} bElegido={bElegido} version={version}
                          onCambiarB={v.cambiarB} onVolverB={v.volverB} onCompararCanales={v.compararCanales}
                          aEsDeLaComparacion={v.aEsDeLaComparacion} onVolverAlFiltro={v.volverAlFiltroEnComparar}
                          sucursales={perfil?.sucursales ?? null} hayCanal={perfil?.hayCanal ?? true} persona={v.personaDelFiltro} />
        </Ventana>
      )}
      {v.cargando && (
        <Ventana titulo={t("clientesVip.herramientas.cargarTitulo")} onCerrar={() => v.setCargando(false)} ancho="grande"
                 bloqueada={v.cargaOcupada} avisoBloqueada={t("clientesVip.herramientas.esperarCarga")}
                 intentoDeCerrar={v.intentos.cargar ?? 0}>
          <CargarArchivo mesesCargados={tablero?.meses.map((m) => m.mes) ?? []} onCerrar={() => v.setCargando(false)}
                         onCargado={v.despuesDeCargar} onOcupado={v.setCargaOcupada} inicial={v.cargando}
                         onCargadoExterno={(tipo) => v.despuesDeExterno(tipo)} />
        </Ventana>
      )}
      {v.bajandoExcel && tablero?.ultimo_mes && (
        <Ventana titulo={t("clientesVip.excel.titulo")} onCerrar={() => v.setBajandoExcel(false)} ancho="chica"
                 bloqueada={v.excelOcupado} avisoBloqueada={t("clientesVip.herramientas.esperarExcel")}
                 intentoDeCerrar={v.intentos.excel ?? 0}>
          <DescargarExcel meses={tablero.meses.map((m) => m.mes)} ultimoMes={tablero.ultimo_mes} elegido={mes} conFiltro={hay}
                          onOcupado={v.setExcelOcupado} />
        </Ventana>
      )}
      {v.hojaDelFiltro && (
        <Ventana titulo={t("clientesVip.filtro.etiqueta")} onCerrar={() => v.setHojaDelFiltro(false)}
                 pie={<button type="button" onClick={() => v.setHojaDelFiltro(false)} className="btn-primary w-full min-h-[44px] text-sm">{t("clientesVip.filtro.listo")}</button>}>
          <FiltroGeneral id="filtro-general-hoja" sinCaja sinTitulo filtro={filtro} onCambio={v.setFiltro} sucursales={perfil?.sucursales ?? null}
                         hayCanal={perfil?.hayCanal ?? true} sobre={sobre} aviso={aviso} ignorados={ignorados}
                         cargando={hay && !v.gDelFiltro && !errorDelFiltroGestion} persona={v.personaDelFiltro} />
        </Ventana>
      )}
      {v.hojaHerramientas && (
        <Ventana titulo={t("clientesVip.herramientas.titulo")} onCerrar={() => v.setHojaHerramientas(false)}>
          <MenuDeHerramientas />
        </Ventana>
      )}
      {v.registrando && (
        <RegistrarAccion grupo={v.registrando} onCerrar={() => v.setRegistrando(null)} onRegistrada={v.recargarAcciones}
                         onVerAcciones={herramienta === "acciones" ? undefined : () => v.irAHerramienta("acciones")}
                         onOcupado={v.setRegistroOcupado} intentoDeCerrar={v.intentos.registrar ?? 0} />
      )}
      {/* La etapa 5: el margen por artículo, el cierre del año, una categoría y anular una carga externa. */}
      {v.ventanaMargen && <VentanaDelMargen />}
      {v.ventanaCierre && <VentanaDelCierre />}
      {v.categoriaAbierta !== null && <VentanaDeLaCategoria categoria={v.categoriaAbierta} />}
      {v.anulando && <AnularCarga carga={v.anulando} />}
      {/* Etapa 6: cómo se compone un grupo (Qué hacer), el peso por categoría y sucursal (Análisis) y la regla
          (Selección). Se cierran al cambiar de herramienta y con «atrás». */}
      {v.componiendo && (
        <Ventana titulo={t("clientesVip.etapa6.composicion.titulo")} onCerrar={() => v.setComponiendo(null)} ancho="media">
          <Composicion grupo={v.componiendo} />
        </Ventana>
      )}
      {v.viendoPeso && (
        <Ventana titulo={t("clientesVip.etapa6.peso.ventana.titulo")} onCerrar={() => v.setViendoPeso(false)} ancho="grande">
          <PesoPorCategoria />
        </Ventana>
      )}
      {v.editandoRegla && carga && (
        <VentanaDeLaRegla onCerrar={() => v.setEditandoRegla(false)} onOcupado={v.setReglaOcupada} intentoDeCerrar={v.intentos.regla ?? 0} />
      )}
      {v.ficha !== null && ultimoMes && (
        <FichaCliente id={v.ficha} ultimoMes={ultimoMes} queMideElRiesgo={g?.definiciones.riesgo} onCerrar={() => v.setFicha(null)} />
      )}
      {/* Valentina: contesta sobre su informe y filtra. El filtro que deja va a la URL (todas las herramientas) y lleva a
          Clientes con la búsqueda y el orden que pidió. */}
      {tablero?.ultimo_mes && <ValentinaEnClientesVip onFiltro={v.deValentina} />}
    </div>
  );
}
