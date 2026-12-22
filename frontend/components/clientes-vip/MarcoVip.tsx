"use client";
// El marco de las herramientas de Clientes VIP (22/12/2026): lo que se ve igual en todas y se dibuja una sola vez,
// porque vive en el layout. El encabezado (el mes, «Descargar Excel» y «Cargar archivo»), la navegación entre
// herramientas, el filtro general (en la notebook, en línea; en el celular, una línea con «Filtrar», que lo abre en una
// hoja, y «Comparar»), el aviso de un mes viejo, la banda de calidad, los errores con «Reintentar» o «Sacar el filtro»,
// las ventanas (comparar dos grupos, cargar el archivo, bajar el Excel, registrar una acción, la ficha de un cliente) y
// Valentina, que al filtrar lleva a Clientes.
//
// La navegación: en la notebook, pestañas subrayadas fijas arriba (como la barra de antes), con el grupo del filtro a
// la derecha; en el celular, las siete a la vista en una grilla de 4 + 3, sin nada cortado ni scroll de costado.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Download, FileUp, Filter, GitCompareArrows, Loader2, Lock, Star } from "lucide-react";
import Ventana from "@/components/ui/Ventana";
import { HERRAMIENTAS, type Herramienta } from "@/lib/clientes-vip/herramientas";
import { mesLargo } from "@/lib/clientes-vip/tipos";
import { SIN_FILTRO } from "@/lib/clientes-vip/filtro";
import CargarArchivo from "./CargarArchivo";
import CompararGrupos from "./CompararGrupos";
import DescargarExcel from "./DescargarExcel";
import FiltroGeneral from "./FiltroGeneral";
import { FichaCliente } from "./ListaClientes";
import RegistrarAccion from "./RegistrarAccion";
import ValentinaEnClientesVip from "./ValentinaEnClientesVip";
import { BandaDeCalidad } from "./Gestion";
import { CAJA } from "./Piezas";
import EnlaceVip from "./EnlaceVip";
import { porElHistorial, useVip } from "./ProveedorVip";

const NOTA = "text-slate-500 dark:text-slate-400";
const ACTIVO = "border-[#2a78d6] dark:border-[#5ea2ee]";

function Navegacion() {
  const { herramienta, t, hay, textoDelFiltroActual } = useVip();
  const nombre = (h: Herramienta) => t(`clientesVip.herramientas.nombre.${h}`);
  return (
    <nav aria-label={t("clientesVip.herramientas.navegacion")}>
      {/* Notebook: pestañas subrayadas, fijas arriba al bajar. */}
      <div className="sticky top-0 z-20 -mx-3 hidden items-end justify-between gap-4 border-b border-slate-200 bg-slate-50 px-3 dark:border-slate-800 dark:bg-slate-950 sm:-mx-5 sm:px-5 md:flex lg:-mx-6 lg:px-6">
        <ul className="flex min-w-0 items-end gap-1">
          {HERRAMIENTAS.map((h) => {
            const actual = h === herramienta;
            return (
              <li key={h}>
                <EnlaceVip a={h} actual={actual} className={`-mb-px flex h-11 items-center whitespace-nowrap border-b-2 px-3 text-sm transition-colors ${actual
                  ? `${ACTIVO} font-semibold text-slate-900 dark:text-slate-100`
                  : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900 dark:text-slate-300 dark:hover:border-slate-600 dark:hover:text-slate-100"}`}>
                  {nombre(h)}
                </EnlaceVip>
              </li>
            );
          })}
        </ul>
        {/* Con el filtro, siempre a la vista qué grupo se está mirando (lleva a la fila del filtro). */}
        {hay && (
          <a href="#filtro-general" className="mb-2 flex min-w-0 max-w-[40%] items-center gap-1.5 rounded-md border border-[#2a78d6] bg-[#2a78d6]/10 px-2.5 py-1 text-xs font-medium text-slate-800 dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100">
            <Filter size={12} aria-hidden className="shrink-0" />
            <span className="truncate">{t("clientesVip.filtro.activo", { texto: textoDelFiltroActual })}</span>
          </a>
        )}
      </div>
      {/* Celular: las siete a la vista, 4 + 3, de 44 px; el nombre entero (si no entra, en dos renglones). */}
      <ul className="grid grid-cols-4 gap-1.5 md:hidden">
        {HERRAMIENTAS.map((h) => {
          const actual = h === herramienta;
          return (
            <li key={h} className="min-w-0">
              <EnlaceVip a={h} actual={actual} className={`flex h-full min-h-[44px] items-center justify-center rounded-md border px-1 py-1 text-center text-[13px] leading-tight ${actual
                ? `${ACTIVO} bg-[#2a78d6]/10 font-semibold text-slate-900 dark:bg-[#3987e5]/15 dark:text-slate-100`
                : "border-slate-200 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"}`}>
                <span className="break-words">{nombre(h)}</span>
              </EnlaceVip>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** El filtro en el celular: una línea con el grupo y sobre cuántos, «Filtrar» (abre la hoja) y «Comparar». */
function FiltroEnUnaLinea() {
  const { t, hay, textoDelFiltroActual, sobre, ignorados, setHojaDelFiltro, abrirComparar, tablero } = useVip();
  const boton = "flex min-h-[44px] items-center justify-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200";
  return (
    <section aria-label={t("clientesVip.filtro.etiqueta")} className="md:hidden">
      <div className={`rounded-md border bg-white px-3 py-2.5 dark:bg-slate-900 ${hay ? "border-[#2a78d6] dark:border-[#5ea2ee]" : "border-slate-200 dark:border-slate-800"}`}>
        <p className="text-sm leading-snug text-slate-800 dark:text-slate-100">
          <span className="font-medium">{t("clientesVip.filtro.enLinea", { grupo: hay ? textoDelFiltroActual : t("clientesVip.filtro.todos") })}</span>
          <span role="status" aria-live="polite" className={`block text-xs ${NOTA}`}>{sobre ?? t("clientesVip.filtro.calculando")}</span>
        </p>
        <div className={`mt-2 grid gap-2 ${tablero?.ultimo_mes ? "grid-cols-2" : "grid-cols-1"}`}>
          <button type="button" onClick={() => setHojaDelFiltro(true)} className={boton}>
            <Filter size={15} aria-hidden /> {t("clientesVip.filtro.filtrar")}
          </button>
          {tablero?.ultimo_mes && (
            <button type="button" onClick={abrirComparar} className={boton} aria-label={t("clientesVip.comparar.abrir")}>
              <GitCompareArrows size={15} aria-hidden /> {t("clientesVip.comparar.corto")}
            </button>
          )}
        </div>
      </div>
      {ignorados.length > 0 && (
        <p role="alert" className="mt-1.5 text-xs text-amber-800 dark:text-amber-300">
          {t(ignorados.length === 1 ? "clientesVip.filtro.ignorado" : "clientesVip.filtro.ignorados", { cuales: ignorados.join(", ") })}
        </p>
      )}
    </section>
  );
}

/** El scroll: al cambiar de herramienta, arriba; al volver con «atrás», donde estaba. (El que hace scroll es <main>.) */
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
    requestAnimationFrame(() => { main.scrollTop = volver ?? 0; });
  }, [herramienta]);
}

export default function MarcoVip({ children }: { children: ReactNode }) {
  const v = useVip();
  const {
    user, ve, carga, t, herramienta, mes, filtro, hay, filtroB, bElegido, comparar, tablero, errorTablero, g, viendo,
    errorGestion, errorDelFiltroGestion, valorQueNoExiste, perfil, version, ultimoMes, sobre, aviso, ignorados,
  } = v;
  const [cargaOcupada, setCargaOcupada] = useState(false);
  const [excelOcupado, setExcelOcupado] = useState(false);
  useScrollDeLasHerramientas();

  if (user && !ve) {
    return (
      <div className={`${CAJA} p-8 max-w-lg mx-auto mt-10 text-center`}>
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver Clientes VIP.</p>
        <p className="mt-1 text-xs text-slate-500">Si lo necesitás, pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  const botonReintentar = (
    <button type="button" onClick={v.reintentar} className="font-medium underline underline-offset-2">Reintentar</button>
  );
  const hayDatos = !!(tablero?.ultimo_mes || g || errorDelFiltroGestion);
  const sinDatos = !!tablero && !tablero.ultimo_mes;
  const conFiltro = !!(tablero?.ultimo_mes || g || hay);

  return (
    <div className="animate-fade-in w-full space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          <Star size={20} className="shrink-0 text-slate-400" aria-hidden />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Clientes VIP</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {ultimoMes
                ? `Informe de ${mesLargo(mes ?? ultimoMes)} para la gerencia${mes ? ` (hay datos hasta ${mesLargo(ultimoMes)})` : ""}. Confidencial.`
                : "Sus compras mes a mes. Confidencial."}
            </p>
          </div>
        </div>
        {/* En el celular: el mes a lo ancho y, abajo, los dos botones de a mitad (sin partir los textos). */}
        <div className="grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:flex-wrap sm:items-center">
          {tablero?.ultimo_mes && (
            <label className="col-span-2 flex min-w-0 items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <span>Mes</span>
              <select value={mes ?? ""} onChange={(e) => v.setMes(e.target.value || null)} aria-label="Elegir el mes del informe"
                      className={`min-h-[44px] min-w-0 flex-1 rounded-md border bg-transparent px-2 py-1.5 text-sm sm:min-h-[40px] sm:flex-none ${mes ? "border-[#2a78d6] text-slate-900 dark:text-slate-100" : "border-slate-200 dark:border-slate-700"}`}>
                {/* Vacío: el informe del último mes y la lista con todos los clientes; un mes: solo los que compraron ese mes. */}
                <option value="">Último mes (lista con todos los clientes)</option>
                {[...tablero.meses].reverse().map((m) => <option key={m.mes} value={m.mes}>{mesLargo(m.mes)}</option>)}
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
            <button type="button" onClick={() => v.setCargando(true)}
                    className={`btn-primary flex min-h-[44px] items-center gap-2 whitespace-nowrap px-3 text-sm sm:min-h-0 sm:px-5 ${tablero?.ultimo_mes ? "" : "col-span-2"}`}>
              <FileUp size={15} aria-hidden /> Cargar archivo
            </button>
          )}
        </div>
      </div>

      {hayDatos && <Navegacion />}

      {/* El filtro general: uno solo para todas las herramientas. */}
      {conFiltro && (
        <>
          <div className="hidden md:block">
            <FiltroGeneral filtro={filtro} onCambio={v.setFiltro} sucursales={perfil?.sucursales ?? null}
                           hayCanal={perfil?.hayCanal ?? true} sobre={sobre} aviso={aviso} ignorados={ignorados}
                           cargando={hay && !v.gDelFiltro && !errorDelFiltroGestion}
                           onComparar={tablero?.ultimo_mes ? v.abrirComparar : undefined} />
          </div>
          <FiltroEnUnaLinea />
        </>
      )}

      {tablero?.ultimo_mes && mes && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#2a78d6]/40 bg-[#2a78d6]/5 px-4 py-2.5 text-sm text-slate-700 dark:text-slate-200">
          <span>{t("clientesVip.herramientas.mesViejo", { mes: mesLargo(mes) })}</span>
          <button type="button" onClick={() => v.setMes(null)} className="text-sm underline text-slate-600 dark:text-slate-300">Volver al último</button>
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

      {errorGestion && (
        <div role="alert" className="rounded-md border border-red-200 bg-red-50/60 px-4 py-3 text-sm text-red-800 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300">
          {errorDelFiltroGestion ? (
            // Sin perfil del mes (se está armando, falló…) o un valor que ese mes no existe: por qué, y sacar el filtro.
            <>
              <p className="font-semibold">{t(valorQueNoExiste ? "clientesVip.filtro.noSePuedeTitulo" : "clientesVip.filtro.sinPerfilTitulo")}</p>
              <p className="mt-0.5">{errorGestion}</p>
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
          <p className="text-sm text-slate-700 dark:text-slate-200">Todavía no hay datos cargados.</p>
          <p className="mt-1 text-xs text-slate-500">
            {carga ? "Cargá el CSV (o el zip) de compras de los clientes VIP: se lee en tu computadora y se sube solo el resumen."
                   : "Cuando alguien cargue el archivo del mes, aparece acá."}
          </p>
          {carga && <button type="button" onClick={() => v.setCargando(true)} className="mt-4 btn-primary mx-auto text-sm">Cargar archivo</button>}
        </div>
      ) : (
        <div className="pt-2">{children}</div>
      )}

      {/* Las ventanas, una sola vez (también sobreviven al cambiar de herramienta: la carga sigue subiendo). */}
      {comparar && tablero?.ultimo_mes && (
        <Ventana titulo={t("clientesVip.comparar.titulo")} onCerrar={v.cerrarComparar} ancho="grande">
          <CompararGrupos mes={mes} a={filtro} b={filtroB} bElegido={bElegido} version={version}
                          onCambiarB={v.cambiarB} onVolverB={v.volverB}
                          onCompararCanales={() => v.setFiltro({ ...SIN_FILTRO, canal: "ecommerce" })}
                          sucursales={perfil?.sucursales ?? null} hayCanal={perfil?.hayCanal ?? true} />
        </Ventana>
      )}
      {v.cargando && (
        <Ventana titulo="Cargar el archivo del mes" onCerrar={() => v.setCargando(false)} ancho="grande"
                 bloqueada={cargaOcupada} avisoBloqueada={t("clientesVip.herramientas.esperarCarga")}>
          <CargarArchivo mesesCargados={tablero?.meses.map((m) => m.mes) ?? []} onCerrar={() => v.setCargando(false)}
                         onCargado={v.despuesDeCargar} onOcupado={setCargaOcupada} />
        </Ventana>
      )}
      {v.bajandoExcel && tablero?.ultimo_mes && (
        <Ventana titulo={t("clientesVip.excel.titulo")} onCerrar={() => v.setBajandoExcel(false)} ancho="chica"
                 bloqueada={excelOcupado} avisoBloqueada={t("clientesVip.herramientas.esperarExcel")}>
          <DescargarExcel meses={tablero.meses.map((m) => m.mes)} ultimoMes={tablero.ultimo_mes} elegido={mes} conFiltro={hay}
                          onOcupado={setExcelOcupado} />
        </Ventana>
      )}
      {v.hojaDelFiltro && (
        <Ventana titulo={t("clientesVip.filtro.etiqueta")} onCerrar={() => v.setHojaDelFiltro(false)}
                 pie={<button type="button" onClick={() => v.setHojaDelFiltro(false)} className="btn-primary w-full min-h-[44px] text-sm">{t("clientesVip.filtro.listo")}</button>}>
          <FiltroGeneral id="filtro-general-hoja" sinCaja filtro={filtro} onCambio={v.setFiltro} sucursales={perfil?.sucursales ?? null}
                         hayCanal={perfil?.hayCanal ?? true} sobre={sobre} aviso={aviso} ignorados={ignorados}
                         cargando={hay && !v.gDelFiltro && !errorDelFiltroGestion} />
        </Ventana>
      )}
      {v.registrando && (
        <RegistrarAccion grupo={v.registrando} onCerrar={() => v.setRegistrando(null)} onRegistrada={v.recargarAcciones}
                         onVerAcciones={herramienta === "acciones" ? undefined : () => v.irAHerramienta("acciones")} />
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
