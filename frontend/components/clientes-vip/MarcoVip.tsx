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
//
// La página única (28/12/2026): la barra ya no lleva las pestañas de las herramientas sino los saltos a cada parte de la
// página (PARTES_DE_LA_PAGINA), como el 22/12. En la notebook, con el grupo del filtro a la derecha; en el celular,
// arriba «Filtrar» y «Comparar» y abajo los saltos (se corren de costado adentro de la barra, nunca la página).
import { useEffect, useRef, type ReactNode } from "react";
import { ChevronDown, Download, FileUp, Filter, GitCompareArrows, Loader2, Lock, Star } from "lucide-react";
import Ventana from "@/components/ui/Ventana";
import { PARTES_DE_LA_PAGINA, USAN_LA_EXPLICACION, scrollAlCambiar } from "@/lib/clientes-vip/herramientas";
import { mesEn } from "@/lib/clientes-vip/filtro";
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
import { llevarA, porElHistorial, useVip } from "./ProveedorVip";
import EnlaceVip from "./EnlaceVip";
import { VentanaDelMargen } from "./MargenPorArticulo";
import { VentanaDelCierre } from "./CierreDelAnio";
import { VentanaDeLaCategoria } from "./Oportunidades";
import { AnularCarga } from "./CargasExternas";
import { AvisoDelTrabajo } from "./Etapa5Comun";

const NOTA = "text-slate-500 dark:text-slate-400";
/** El foco con teclado: el azul de siempre (nunca el color de la familia). */
const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";

/** El grupo del filtro, en la barra de la notebook: lleva a la fila del filtro (un botón, no un href="#…": esos pasos
 *  del historial quedaban sin el estado de Next y «atrás» desincronizaba la pantalla). */
function irAlFiltro() {
  llevarA("filtro-general");
  document.querySelector<HTMLElement>("#filtro-general select")?.focus({ preventScroll: true });
}

/** La barra de la página única: los saltos a cada parte y el filtro. Se pega arriba al bajar. */
function Barra() {
  const { t, hay, textoDelFiltroActual, tablero, setHojaDelFiltro, abrirComparar, herramienta, irAHerramienta } = useVip();
  // Desde Acciones (su página), un salto vuelve al informe, a esa parte.
  const saltarA = (id: string) => (herramienta === "resumen" ? llevarA(id) : irAHerramienta("resumen", { ancla: id }));
  const botonCel = "flex min-h-[44px] items-center gap-2 rounded-md border bg-white text-sm dark:bg-slate-900";
  const salto = `inline-flex min-h-[44px] shrink-0 items-center whitespace-nowrap rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs md:min-h-0 text-slate-700 transition-colors duration-150 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 md:py-1 ${FOCO}`;
  // Se pega al borde de arriba de <main>: el top negativo es su relleno (pt-3, sm:pt-5, lg:pt-6), y los márgenes
  // negativos, el de los costados. Con top-0 quedaba a 19 px del borde y lo de abajo se veía pasar por esa franja.
  return (
    <nav data-vip-barra aria-label={t("clientesVip.pagina.partesDeLaPagina")}
         className="sticky -top-3 z-20 -mx-3 border-b border-slate-200 bg-slate-50 px-3 dark:border-slate-800 dark:bg-slate-950 sm:-top-5 sm:-mx-5 sm:px-5 lg:-top-6 lg:-mx-6 lg:px-6">
      {/* Celular: «Filtrar» (abre la hoja del filtro) y «Comparar». */}
      <div className="flex items-center gap-2 pt-2 md:hidden">
        <button type="button" onClick={() => setHojaDelFiltro(true)} aria-haspopup="dialog"
                aria-label={hay ? t("clientesVip.filtro.activo", { texto: textoDelFiltroActual }) : t("clientesVip.filtro.filtrar")}
                className={`${botonCel} min-w-0 flex-1 px-3 font-medium ${hay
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
      <div className="flex items-center justify-between gap-4 py-2">
        <ul className="-my-1 flex min-w-0 flex-1 gap-1.5 overflow-x-auto py-1 [scrollbar-width:thin]">
          {PARTES_DE_LA_PAGINA.map((id) => (
            <li key={id} className="shrink-0">
              <button type="button" onClick={() => saltarA(id)} className={salto}>{t(`clientesVip.pagina.partes.${id}`)}</button>
            </li>
          ))}
          {/* Acciones tiene su página: el registro de lo que se hizo (Ivan, 28/12/2026). */}
          <li className="shrink-0">
            <EnlaceVip a="acciones" actual={herramienta === "acciones"}
                       className={`${salto} ${herramienta === "acciones" ? "border-[#2a78d6] bg-[#2a78d6]/10 font-semibold text-slate-900 dark:border-[#5ea2ee] dark:text-slate-100" : "font-medium"}`}>
              {t("clientesVip.pagina.acciones")}
            </EnlaceVip>
          </li>
        </ul>
        {/* Notebook: con filtro, el grupo a la derecha (lleva a la fila del filtro). */}
        {hay && (
          <button type="button" onClick={irAlFiltro} title={t("clientesVip.herramientas.irAlFiltro")}
                  className="hidden min-w-0 max-w-[40%] shrink-0 items-center gap-1.5 rounded-md border border-[#2a78d6] bg-[#2a78d6]/10 px-2.5 py-1 text-xs font-medium text-slate-800 dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100 md:flex">
            <Filter size={12} aria-hidden className="shrink-0" />
            <span className="truncate">{t("clientesVip.filtro.activo", { texto: textoDelFiltroActual })}</span>
          </button>
        )}
      </div>
    </nav>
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
                         onComparar={tablero?.ultimo_mes ? v.abrirComparar : undefined}
                         onDocumento={tablero?.ultimo_mes ? v.setFicha : undefined} />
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
      {g && viendo && herramienta === "resumen" && (
        <BandaDeCalidad g={g} onVer={tablero ? () => v.abrir("detalle-calidad") : undefined} />
      )}
      {/* El aviso de la etapa 2 (se está armando, espera, falló, es de la versión anterior), en todas las herramientas
          que la usan: antes estaba solo en Análisis y en Qué hacer los bloques desaparecían sin decir por qué. En Datos,
          adentro del panel. */}
      {/* Los avisos, solo en el informe (Ivan, 28/12/2026: «deberían aparecer solo en el inicio»). */}
      {g && viendo && usaLaEtapa2 && herramienta === "resumen" && <AvisoDeLaExplicacion v={v.exp} puedeRearmar={carga} />}
      {/* La etapa 5, después de una carga: lo nuevo se está armando y se actualiza solo (antes no se decía nada). */}
      {herramienta === "resumen" && <AvisoDelTrabajo />}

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
                         cargando={hay && !v.gDelFiltro && !errorDelFiltroGestion} persona={v.personaDelFiltro}
                         onDocumento={tablero?.ultimo_mes ? (idCliente) => { v.setHojaDelFiltro(false); v.setFicha(idCliente); } : undefined} />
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
