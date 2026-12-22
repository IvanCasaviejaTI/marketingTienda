"use client";
// Clientes VIP (25/11/2026). Ivan: "dashboard con un agente que analice…
// prever el comportamiento futuro de los clientes VIP… tengo acceso yo y Emi
// Perdomo… que tenga permiso para ver la sección así se le da a un usuario".
// Ver: clientes_vip.view. Cargar: clientes_vip.cargar. El servidor:
// backend/app/services/clientes_vip.py.
//
// Desde el 20/12/2026 es el informe del mes para la gerencia (Emilia, con el OK
// de Ivan): un resumen y tres preguntas — ¿Cómo nos fue? ¿Qué lo explica? ¿Qué
// podemos hacer? — y todo lo demás cerrado en el Detalle (la lista y la ficha
// de cada cliente, el informe completo de Valentina, las definiciones y la
// calidad de los datos, que además avisa arriba de todo). Los números del
// informe: /clientes-vip/gestion (backend/app/services/clientes_vip_gestion.py).
//
// Desde el 21/12/2026, la etapa 2 (productos y subcategorías): se pide a la vez,
// ya armada por el servidor (/clientes-vip/gestion/explicacion), y se reparte en
// «¿Qué lo explica?», «¿Qué podemos hacer?» y el Detalle. Mientras se arma, lo
// de la etapa 1 se ve igual y arriba se avisa. Ver components/clientes-vip/Explicacion.tsx.
//
// La etapa 3 (21/12/2026, Carolina y Emilia): el filtro general, arriba, que
// aplica a todo el tablero a la vez (sucursal principal, canal, estado, quintil
// de gasto y tipo; sexo y edad con «Acá va»). El mes y el filtro viven en la URL
// (?mes=2026-11&canal=ecommerce&quintil=5), así el link se comparte. Lo que no
// se puede filtrar lo dice en su lugar (no se muestra sin filtrar). Y dos
// partes nuevas: «Comparar» dos grupos lado a lado y el «Perfil». Ver
// lib/clientes-vip/filtro.ts y components/clientes-vip/FiltroGeneral.tsx.
//
// La etapa 4 (22/12/2026, Carolina y Emilia): «Acciones», después de «¿Qué podemos hacer?». Cada acción que hace
// Fidelidad a un grupo queda registrada con su grupo de control (desde «Grupos para accionar» o las predicciones de
// un grupo del filtro) y se mide sola al cargar el mes siguiente a su fin. Se pide a la vez que el informe y se vuelve
// a pedir después de registrar. Ver components/clientes-vip/Acciones.tsx y lib/clientes-vip/acciones.ts.
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { Download, FileUp, Filter, Loader2, Lock, Star } from "lucide-react";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { Tablero } from "@/lib/clientes-vip/tipos";
import { claveDelInforme, informeAMostrar, type Gestion } from "@/lib/clientes-vip/gestion";
import {
  ESTADOS, SIN_FILTRO, aParametros, avisosDelGrupo, claveDelFiltro, corto, esServidorViejo, estadoDelError, esVacio,
  filtroDeValentina, filtroDelInforme, grupoBPorDefecto, hayGrupoB, ignoradosDelLink, indicadoresDeLaSerie, leerFiltro,
  mesDelLink, nuevaBusqueda, resumenDeClientes, sobreEn, textoDelFiltroEn, textoDelGrupo, type Filtro, type PerfilVip,
  type Traducir,
} from "@/lib/clientes-vip/filtro";
import { mesLargo, mesesHasta, numero } from "@/lib/clientes-vip/tipos";
import CargarArchivo from "@/components/clientes-vip/CargarArchivo";
import CompararGrupos from "@/components/clientes-vip/CompararGrupos";
import DescargarExcel from "@/components/clientes-vip/DescargarExcel";
import FiltroGeneral from "@/components/clientes-vip/FiltroGeneral";
import ListaClientes, { FichaCliente } from "@/components/clientes-vip/ListaClientes";
import Perfil from "@/components/clientes-vip/Perfil";
import ValentinaEnClientesVip from "@/components/clientes-vip/ValentinaEnClientesVip";
import type { FiltroDeValentina } from "@/lib/api";
import type { AccionesVip } from "@/lib/clientes-vip/acciones";
import Acciones from "@/components/clientes-vip/Acciones";
import RegistrarAccion, { type GrupoParaRegistrar } from "@/components/clientes-vip/RegistrarAccion";
import {
  CAJA, Cargas, Dimensiones, Indicadores, InformeDelMes, MemoriaDeValentina, Segmentos,
} from "@/components/clientes-vip/Piezas";
import {
  AcaVa, BandaDeCalidad, ComoNosFue, Desplegable, Estimacion, Glosario, NoSeFiltra, PanelDeCalidad, QueHacemos, QueLoExplica,
  Resumen, Seccion, SucursalPrincipal, TablaDeExpuestos, TodasLasSucursales,
} from "@/components/clientes-vip/Gestion";
import {
  AvisoDeLaExplicacion, BloquesQueHacemos, BloquesQueLoExplica, CalidadEtapa2, DefinicionesEtapa2, MicrosegmentosPorTipo,
  SubcategoriasDeDonde, TiposPorLoQueCompran, useExplicacion,
} from "@/components/clientes-vip/Explicacion";

// Un solo nombre para cada parte (en la barra, en el Resumen y en la sección).
const PARTES = [
  ["resumen", "Resumen"], ["como-nos-fue", "¿Cómo nos fue?"], ["que-lo-explica", "¿Qué lo explica?"],
  ["que-hacemos", "¿Qué podemos hacer?"], ["acciones", "Acciones"], ["comparar", "Comparar"], ["perfil", "Perfil"],
  ["detalle", "Detalle"],
] as const;
// Las que salen del tablero o del perfil del mes (no del informe): sin el tablero no van.
const DEL_TABLERO = new Set(["comparar", "perfil", "detalle"]);

// «Dónde compran» del Detalle sale de los totales del mes, sin cliente.
const DONDE_NO_SE_FILTRA = "No se puede filtrar: «Dónde compran» sale de los totales del mes (por categoría, sucursal, canal y marca propia), que vienen sin cliente.";
const INFORME_NO_SE_FILTRA = "El informe de Valentina es de todos los VIP: no cambia con el filtro.";

/** useSearchParams va adentro de Suspense (si no, falla el build de Next): como en calendario/page.tsx. */
export default function ClientesVipPage() {
  return (
    <Suspense fallback={<div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}>
      <ClientesVip />
    </Suspense>
  );
}

function ClientesVip() {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const { user } = useCurrentUser();
  const ve = hasPermission(user, "clientes_vip.view");
  const carga = ve && hasPermission(user, "clientes_vip.cargar");
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  // «Descargar Excel» (09/12/2026): para quien ve la pantalla, cuando hay datos.
  const [bajandoExcel, setBajandoExcel] = useState(false);

  // El mes y el filtro general, de la URL (etapa 3: el link se comparte). El mes, pedido #7 (15/12/2026: «ver los
  // datos de enero nomás»); null = el último y todos los clientes.
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const mes = mesDelLink(params.get("mes"));
  // El filtro (A) y el grupo B de «Comparar», estables mientras no cambian (así no se vuelven a pedir).
  const textoA = new URLSearchParams(aParametros(leerFiltro(params))).toString();
  const filtro = useMemo(() => leerFiltro(new URLSearchParams(textoA)), [textoA]);
  const bElegido = hayGrupoB(params);
  const textoB = bElegido ? new URLSearchParams(aParametros(leerFiltro(params, "vs_"))).toString() : null;
  const claveA = claveDelFiltro(filtro);
  const hay = !esVacio(filtro);
  const irA = useCallback((cambios: { mes?: string | null; a?: Filtro; b?: Filtro | null }) => {
    const busqueda = nuevaBusqueda(window.location.search, cambios);
    router.replace(busqueda ? `${pathname}?${busqueda}` : pathname, { scroll: false });
  }, [router, pathname]);
  // Lo que el link trae y no existe (quintil=9, canal=telefono): se saca del link y se dice en la fila del filtro
  // (revisión del 22/12/2026: antes se ignoraba sin avisar y el link seguía diciéndolo).
  // Se guarda al leerlo (durante el render, el patrón de React para lo que sale de la URL) y el efecto limpia el link
  // con history.replaceState (Next lo sincroniza con useSearchParams): router.replace en el primer efecto, al abrir el
  // link, no lo cambiaba.
  const [ignorados, setIgnorados] = useState<string[]>([]);
  const textoIgnorados = [...ignoradosDelLink(params), ...ignoradosDelLink(params, "vs_")].join(" ");
  if (textoIgnorados && ignorados.join(" ") !== textoIgnorados) setIgnorados(textoIgnorados.split(" "));
  useEffect(() => {
    if (!textoIgnorados) return;
    const busqueda = nuevaBusqueda(window.location.search, {});
    window.history.replaceState(null, "", busqueda ? `${pathname}?${busqueda}` : pathname);
  }, [textoIgnorados, pathname]);
  const setMes = useCallback((m: string | null) => irA({ mes: m }), [irA]);
  const setFiltro = useCallback((f: Filtro) => { setIgnorados([]); irA({ a: f }); }, [irA]);

  const [delMes, setDelMes] = useState<{ mes: string; dimensiones: Tablero["dimensiones"] } | null>(null);
  // Lo que dejó Valentina a la vista: la lista se vuelve a armar con eso (n cambia cada vez).
  const [deValentina, setDeValentina] = useState<{ n: number; buscar: string; orden: string }>({ n: 0, buscar: "", orden: "riesgo" });
  const lista = useRef<HTMLDivElement>(null);
  // El informe del mes (20/12/2026). Se pide a la vez que el tablero, sin esperarlo (revisión del 21/12/2026: uno
  // detrás del otro, la pantalla tardaba los dos pedidos sumados). `version` sube con cada carga y con «Reintentar»,
  // para volver a pedirlo. Cada respuesta queda con el pedido que contesta (mes, vuelta y filtro); qué se muestra:
  // `informeAMostrar`.
  const [ok, setOk] = useState<{ clave: string; g: Gestion } | null>(null);
  const [fallo, setFallo] = useState<{ clave: string; texto: string; sinDatos: boolean; delFiltro: boolean; status: number | null } | null>(null);
  const [version, setVersion] = useState(0);
  const [abiertos, setAbiertos] = useState<Set<string>>(() => new Set());
  const [ficha, setFicha] = useState<number | null>(null);
  // Las acciones (etapa 4): se piden a la vez que el informe; `versionAcciones` sube al registrar, corregir o anular.
  const [acciones, setAcciones] = useState<{ datos: AccionesVip | null; error: string | null }>({ datos: null, error: null });
  const [versionAcciones, setVersionAcciones] = useState(0);
  const [registrando, setRegistrando] = useState<GrupoParaRegistrar | null>(null);
  const recargarAcciones = useCallback(() => setVersionAcciones((v) => v + 1), []);
  // El perfil del mes (etapa 3): las sucursales del filtro, sobre cuántos y la parte «Perfil».
  const [perfil, setPerfil] = useState<{
    pedido: string; datos: PerfilVip | null; sucursales: string[] | null; hayCanal: boolean; error: string | null
    /** 409: el perfil del mes todavía se arma (no es un error de nadie: se dice sin rojo). */
    espera: boolean
  } | null>(null);
  // El grupo B por defecto mira si el mes trae el canal (si no, un canal por defecto daba error sin que nadie eligiera).
  const hayCanalDelMes = perfil?.hayCanal ?? true;
  const filtroB = useMemo(
    () => (textoB !== null ? leerFiltro(new URLSearchParams(textoB)) : grupoBPorDefecto(filtro, hayCanalDelMes)),
    [textoB, filtro, hayCanalDelMes]);

  const traer = useCallback(() => {
    clientesVipApi.tablero()
      .then(({ data }) => { setTablero(data); setError(null); })
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el tablero.")));
  }, []);
  const despuesDeCargar = useCallback(() => { traer(); setVersion((v) => v + 1); }, [traer]);

  useEffect(() => { if (ve) traer(); }, [ve, traer]);

  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    const pedido = claveDelInforme(mes, version, claveA);
    const conFiltro = !esVacio(filtro);
    clientesVipApi.gestion(mes, conFiltro ? filtro : null)
      .then(({ data }) => {
        if (!vigente) return;
        // Un servidor de antes contesta sin filtrar: no se muestra como si fuera del grupo.
        if (conFiltro && !data.filtro) {
          setFallo({ clave: pedido, texto: t("clientesVip.filtro.servidorViejo"), sinDatos: false, delFiltro: true, status: null });
          return;
        }
        setOk({ clave: pedido, g: data });
        setFallo(null);
      })
      .catch((e) => {
        if (!vigente) return;
        const status = (e as { response?: { status?: number } } | null)?.response?.status;
        // Un 404 sin mes puede ser «no hay nada cargado» (eso lo dice el tablero) o no: lo decide `informeAMostrar`.
        const sinDatos = !mes && !conFiltro && status === 404;
        setFallo({ clave: pedido, texto: extractErrorDetail(e, "No se pudo armar el informe del mes."), sinDatos,
                   delFiltro: conFiltro && (status === 400 || status === 409), status: status ?? null });
      });
    return () => { vigente = false; };
    // `t` cambia con el idioma; el texto del servidor viejo se arma en el momento.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, mes, version, claveA, filtro]);

  // El perfil del mes (y del filtro): 12 ms en el servidor. Si el filtro tiene un valor que ese mes no existe (400),
  // las sucursales para elegir otra salen del perfil sin filtro.
  const pedidoPerfil = `${mes ?? ""}|${version}|${claveA}`;
  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    const pedido = pedidoPerfil;
    const conFiltro = !esVacio(filtro);
    clientesVipApi.perfil(mes, conFiltro ? filtro : null)
      .then(({ data }) => {
        if (vigente) setPerfil({ pedido, datos: data, sucursales: data.sucursales, hayCanal: data.hay_canal, error: null, espera: false });
      })
      .catch(async (e) => {
        if (!vigente) return;
        const status = estadoDelError(e);
        let sin: PerfilVip | null = null;
        if (status === 400 && conFiltro) {
          try { sin = (await clientesVipApi.perfil(mes, null)).data; } catch { /* queda sin la lista */ }
        }
        if (vigente) {
          // Un servidor de antes (sin la ruta): lo dice sin hablar del filtro si no hay ninguno puesto.
          const error = esServidorViejo(e)
            ? t(conFiltro ? "clientesVip.filtro.servidorViejo" : "clientesVip.filtro.servidorViejoSinFiltro")
            : extractErrorDetail(e, "No se pudo traer el perfil del mes.");
          setPerfil({ pedido, datos: null, sucursales: sin?.sucursales ?? null, hayCanal: sin?.hay_canal ?? true,
                      error, espera: status === 409 });
        }
      });
    return () => { vigente = false; };
    // El filtro entra por su clave (va en `pedidoPerfil`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, pedidoPerfil]);

  // Las acciones (etapa 4): lo guardado, en una consulta. Con cada carga (`version`) también, por si alguna se midió.
  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    clientesVipApi.acciones()
      .then(({ data }) => { if (vigente) setAcciones({ datos: data, error: null }); })
      .catch((e) => {
        if (!vigente) return;
        // Un servidor de antes (Vercel publica antes que Render): sin la ruta, lo dice sin «Not Found».
        setAcciones({ datos: null, error: esServidorViejo(e) ? t("clientesVip.acciones.servidorViejo")
          : extractErrorDetail(e, t("clientesVip.acciones.noSeTrajo")) });
      });
    return () => { vigente = false; };
    // `t` cambia con el idioma; el texto del error se arma en el momento.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, version, versionAcciones]);

  // Lo de cada categoría, sucursal… del mes elegido.
  useEffect(() => {
    if (!mes) return;
    let vigente = true;
    clientesVipApi.periodo(mes)
      .then(({ data }) => { if (vigente) setDelMes(data); })
      .catch((e) => { if (vigente) setError(extractErrorDetail(e, "No se pudo traer ese mes.")); });
    return () => { vigente = false; };
  }, [mes]);

  const cambiar = useCallback((id: string) => (abierto: boolean) => {
    setAbiertos((antes) => {
      const n = new Set(antes);
      if (abierto) n.add(id); else n.delete(id);
      return n;
    });
  }, []);
  // Abre un bloque del Detalle y lo lleva a la vista (o a lo de adentro que se pida).
  const abrir = useCallback((id: string, hasta?: () => HTMLElement | null) => {
    setAbiertos((antes) => new Set(antes).add(id));
    setTimeout(() => (hasta?.() ?? document.getElementById(id))?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }, []);

  // La etapa 2 (productos y subcategorías) del mes que se mira: el elegido o el último cargado; con el filtro, la del grupo.
  const exp = useExplicacion(ve ? (mes ?? tablero?.ultimo_mes ?? ok?.g.ultimo_mes ?? null) : null, version, hay ? filtro : null);

  if (user && !ve) {
    return (
      <div className={`${CAJA} p-8 max-w-lg mx-auto mt-10 text-center`}>
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver Clientes VIP.</p>
        <p className="mt-1 text-xs text-slate-500">Si lo necesitás, pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  // Tocar un estado en Microsegmentos pone el estado del filtro general (un solo concepto) y lleva a la lista.
  const elegirEstado = (s: string | null) => {
    setFiltro({ ...filtro, estado: s ? corto(s) : null });
    if (s) abrir("detalle-clientes", () => lista.current);
  };
  const sacarFiltro = () => setFiltro(SIN_FILTRO);
  // Mientras llega el informe de otro mes (o de otro filtro), el de antes queda a la vista, más tenue (`viendo`:
  // llegó el que se pidió). Si el que se pidió falló, solo el error. Sin el tablero (falló o tarda), el informe que
  // llegó se muestra igual.
  const { g, alDia: viendo, error: errorGestion } =
    informeAMostrar(claveDelInforme(mes, version, claveA), ok, fallo, tablero ? tablero.ultimo_mes : undefined);
  const errorDelFiltroGestion = !!errorGestion && !!fallo?.delFiltro;
  // 400: un valor que no existe ese mes (no es cuestión de esperar); 409: el perfil del mes todavía se arma.
  const valorQueNoExiste = errorDelFiltroGestion && fallo?.status === 400;
  const ultimoMes = tablero?.ultimo_mes ?? g?.ultimo_mes ?? null;
  // Vuelve a pedir lo que falta: el tablero si no llegó y el informe si falló o no llegó.
  const reintentar = () => {
    if (!tablero) {
      setError(null);
      traer();
    }
    if (errorGestion || !g) setVersion((v) => v + 1);
  };
  const botonReintentar = (
    <button type="button" onClick={reintentar} className="font-medium underline underline-offset-2">Reintentar</button>
  );
  const informe = tablero?.informe ?? null;
  const prediccion = { suya: tablero?.prediccion_valentina ?? null, rapida: tablero?.prediccion ?? null };
  // Lo del Detalle que sale del informe del mes, mientras llega o si no se pudo armar.
  const sinInforme = (
    <p className="text-sm text-slate-500 dark:text-slate-400">
      {errorGestion ? "Sale del informe del mes, que no se pudo armar." : "Armando el informe del mes…"}
    </p>
  );
  // El informe del grupo, si es el del filtro de ahora (si no, lo de abajo que sale de él espera).
  const gDelFiltro = g && viendo && g.filtro ? g : null;
  const perfilAlDia = perfil && perfil.pedido === pedidoPerfil ? perfil : null;
  // «Sobre cuántos», en el idioma de la pantalla: el del informe (o el del perfil, que llega antes); sin filtro, sobre
  // todos (el total del tablero solo para el último mes: el de un mes viejo es otro). Con un valor que no existe, por
  // qué no hay grupo (antes la línea quedaba vacía).
  const infoDelGrupo = gDelFiltro?.filtro ?? perfilAlDia?.datos?.filtro ?? null;
  const sobre = hay
    ? (infoDelGrupo ? sobreEn(t, idioma, infoDelGrupo, true)
      : valorQueNoExiste && errorGestion ? t("clientesVip.filtro.sinGrupo", { motivo: errorGestion })
      : errorDelFiltroGestion || perfilAlDia?.error ? "" : null)
    : (perfilAlDia?.datos ? sobreEn(t, idioma, perfilAlDia.datos.filtro, false)
      : tablero && !mes ? t("clientesVip.filtro.sobreTodos", { n: numero(tablero.clientes) }) : null);
  const aviso = hay ? avisosDelGrupo(t, idioma, infoDelGrupo) : null;
  const sucursalesDelMes = perfil?.sucursales ?? [];
  // El texto del grupo (el chip, el Perfil), en el idioma de la pantalla; sin respuesta, el del filtro de la URL.
  const textoDelFiltroActual = infoDelGrupo ? textoDelGrupo(t, infoDelGrupo, sucursalesDelMes) : textoDelFiltroEn(t, filtro, sucursalesDelMes);
  const soloEstado = hay && !!filtro.estado && Object.entries(filtro).every(([k, v]) => k === "estado" || v === null);

  return (
    <div className="animate-fade-in w-full space-y-5">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3 min-w-0">
          <Star size={20} className="shrink-0 text-slate-400" />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Clientes VIP</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {ultimoMes
                ? `Informe de ${mesLargo(mes ?? ultimoMes)} para la gerencia${mes ? ` (hay datos hasta ${mesLargo(ultimoMes)})` : ""}. Confidencial.`
                : "Sus compras mes a mes. Confidencial."}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {tablero?.ultimo_mes && (
            <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <span>Mes</span>
              <select value={mes ?? ""} onChange={(e) => setMes(e.target.value || null)} aria-label="Elegir el mes del informe"
                      className={`px-2 py-1.5 rounded-lg border bg-transparent text-sm ${mes ? "border-[#2a78d6] text-slate-900 dark:text-slate-100" : "border-slate-200 dark:border-slate-700"}`}>
                {/* Vacío: el informe del último mes y la lista con todos los clientes; un mes: solo los que compraron ese mes. */}
                <option value="">Último mes (lista con todos los clientes)</option>
                {[...tablero.meses].reverse().map((m) => <option key={m.mes} value={m.mes}>{mesLargo(m.mes)}</option>)}
              </select>
            </label>
          )}
          {tablero?.ultimo_mes && !bajandoExcel && (
            <button onClick={() => setBajandoExcel(true)} className="btn-secondary flex items-center gap-2 text-sm">
              <Download size={15} /> {t("clientesVip.excel.boton")}
            </button>
          )}
          {carga && !cargando && (
            <button onClick={() => setCargando(true)} className="btn-primary flex items-center gap-2 text-sm">
              <FileUp size={15} /> Cargar archivo
            </button>
          )}
        </div>
      </div>

      {bajandoExcel && tablero?.ultimo_mes && (
        <DescargarExcel
          meses={tablero.meses.map((m) => m.mes)}
          ultimoMes={tablero.ultimo_mes}
          elegido={mes}
          conFiltro={hay}
          onCerrar={() => setBajandoExcel(false)}
        />
      )}

      {cargando && (
        <CargarArchivo
          mesesCargados={tablero?.meses.map((m) => m.mes) ?? []}
          onCerrar={() => setCargando(false)}
          onCargado={despuesDeCargar}
        />
      )}

      {/* Si el tablero falla, el informe del mes que ya llegó se ve igual (revisión final del 21/12/2026: quedaba solo
          esta línea, sin forma de reintentar); lo que falta es el Detalle, que sale del tablero. */}
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
          {!tablero && g && " El informe del mes está abajo; el Detalle (la lista de clientes, la ficha de cada uno y las cargas) vuelve cuando se pueda traer."}
          {!tablero && <> {botonReintentar}</>}
        </p>
      )}
      {!tablero && !error && !g && <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

      {tablero && !tablero.ultimo_mes && !cargando && (
        <div className={`${CAJA} p-8 text-center`}>
          <p className="text-sm text-slate-700 dark:text-slate-200">Todavía no hay datos cargados.</p>
          <p className="mt-1 text-xs text-slate-500">
            {carga ? "Cargá el CSV (o el zip) de compras de los clientes VIP: se lee en tu computadora y se sube solo el resumen."
                   : "Cuando alguien cargue el archivo del mes, aparece acá."}
          </p>
          {carga && <button onClick={() => setCargando(true)} className="mt-4 btn-primary text-sm">Cargar archivo</button>}
        </div>
      )}

      {/* El filtro general (etapa 3): debajo del título y antes de la banda de calidad. */}
      {(tablero?.ultimo_mes || g || hay) && (
        <FiltroGeneral filtro={filtro} onCambio={setFiltro} sucursales={perfil?.sucursales ?? null}
                       hayCanal={perfil?.hayCanal ?? true} sobre={sobre} aviso={aviso} ignorados={ignorados}
                       cargando={hay && !gDelFiltro && !errorDelFiltroGestion} />
      )}

      {tablero?.ultimo_mes && mes && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#2a78d6]/40 bg-[#2a78d6]/5 px-4 py-2.5 text-sm text-slate-700 dark:text-slate-200">
          <span>Mirando el informe de <strong className="font-semibold">{mesLargo(mes)}</strong>; la lista del Detalle muestra los clientes que compraron ese mes.</span>
          <button onClick={() => setMes(null)} className="text-sm underline text-slate-600 dark:text-slate-300">Volver al último</button>
        </div>
      )}

      {(tablero?.ultimo_mes || g || errorDelFiltroGestion) && (
        <>
          {/* Solo la del mes que se mira: mientras llega otro, sus avisos se leerían como de ese. */}
          {g && viendo && <BandaDeCalidad g={g} onVer={tablero ? () => abrir("detalle-calidad") : undefined} />}
          {g && viendo && <AvisoDeLaExplicacion v={exp} puedeRearmar={carga} />}

          {(g || errorDelFiltroGestion) && (
            <nav aria-label="Partes del informe"
                 className="sticky top-0 z-20 -mx-3 flex gap-1.5 overflow-x-auto bg-slate-50/90 px-3 py-2 backdrop-blur dark:bg-slate-950/90 sm:-mx-5 sm:px-5 lg:-mx-6 lg:px-6">
              {/* Con el filtro, siempre a la vista qué grupo se está mirando (lleva a la fila del filtro). */}
              {hay && (
                <a href="#filtro-general"
                   className="flex shrink-0 items-center gap-1 rounded-full border border-[#2a78d6] bg-[#2a78d6]/10 px-3 py-1 text-xs font-medium text-slate-800 dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100">
                  <Filter size={12} aria-hidden /> {t("clientesVip.filtro.activo", { texto: textoDelFiltroActual })}
                </a>
              )}
              {PARTES.filter(([id]) => tablero || !DEL_TABLERO.has(id)).map(([id, nombre]) => (
                <a key={id} href={`#${id}`}
                   className="shrink-0 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800">
                  {nombre}
                </a>
              ))}
            </nav>
          )}

          {/* Si el informe del mes no llega (tarda o falla), el Detalle de abajo sigue: la lista, la ficha, el informe de Valentina y las cargas salen del tablero. */}
          {errorGestion && (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50/60 px-4 py-3 text-sm text-red-800 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300">
              {errorDelFiltroGestion ? (
                // Sin perfil del mes (se está armando, falló…) o un valor que ese mes no existe: por qué, y sacar el filtro.
                <>
                  <p className="font-semibold">{t(valorQueNoExiste ? "clientesVip.filtro.noSePuedeTitulo" : "clientesVip.filtro.sinPerfilTitulo")}</p>
                  <p className="mt-0.5">{errorGestion}</p>
                  <button type="button" onClick={sacarFiltro} className="mt-1.5 font-medium underline underline-offset-2">{t("clientesVip.filtro.sacar")}</button>
                </>
              ) : (
                <>{errorGestion}{tablero ? " El Detalle de abajo (la lista de clientes, la ficha de cada uno, el informe de Valentina y las cargas) sigue disponible." : ""} {botonReintentar}</>
              )}
            </div>
          )}
          {!g && !errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

          <div className="space-y-10">
            {g && (
              <div className={`space-y-10 transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
                <Resumen g={g} />
                {/* La venta esperada (el tramo punteado) es la de todos los VIP: con el filtro no va. */}
                <ComoNosFue g={g} onVerSucursales={tablero ? () => abrir("detalle-sucursales") : undefined}
                            esperada={g.filtro ? null : prediccion.suya?.venta ? prediccion.suya : prediccion.rapida} />
                <QueLoExplica g={g} etapa2={<BloquesQueLoExplica v={exp} />} porTipo={<TiposPorLoQueCompran v={exp} />} />
                {/* Las listas para Salesforce se bajan con el filtro del informe que se ve (el que mandó el servidor), no
                    con el de la URL: mientras llega el de otro filtro, el de antes queda a la vista. */}
                <QueHacemos g={g} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                            filtro={filtroDelInforme(g.filtro)} etapa2={<BloquesQueHacemos v={exp} />}
                            acciones={acciones.datos} sucursales={sucursalesDelMes}
                            onRegistrar={(grupo, f) => setRegistrando({ ...grupo, mes: g.mes, filtro: f })} />
              </div>
            )}

            {/* Etapa 4: las acciones con su grupo de control y su resultado (de todos los VIP: no se filtran). */}
            {(tablero?.ultimo_mes || g) && (
              <Acciones datos={acciones.datos} error={acciones.error} filtrado={hay} onRecargar={recargarAcciones} />
            )}

            {tablero?.ultimo_mes && (
              <CompararGrupos mes={mes} a={filtro} b={filtroB} bElegido={bElegido} version={version}
                              onCambiarB={(f) => irA({ b: f })} onVolverB={() => irA({ b: null })}
                              onCompararCanales={() => setFiltro({ ...SIN_FILTRO, canal: "ecommerce" })}
                              sucursales={perfil?.sucursales ?? null} hayCanal={perfil?.hayCanal ?? true} />
            )}

            {tablero?.ultimo_mes && (
              <Perfil datos={perfil?.datos ?? null} cargando={!perfilAlDia} error={perfilAlDia?.error ?? null} filtrado={hay}
                      espera={perfilAlDia?.espera ?? false} />
            )}

            {tablero?.ultimo_mes && (
              <Seccion id="detalle" titulo="Detalle" frase="Lo demás, cerrado: abrí lo que necesites.">
                <div className="space-y-3">
                  <Desplegable id="detalle-sucursales" titulo="Todas las sucursales" resumen={g ? (g.no_se_puede?.sucursales ? "no se filtran" : `${numero(g.sucursales.length)} sucursales`) : undefined}
                               abierto={abiertos.has("detalle-sucursales")} onCambio={cambiar("detalle-sucursales")}>
                    <div className={`${CAJA} p-5`}>{g ? <TodasLasSucursales g={g} /> : sinInforme}</div>
                  </Desplegable>

                  {/* Lo que antes estaba a la vista (pestañas Categorías, Sucursales, Canales y Marca propia), con su propio título. */}
                  <Desplegable id="detalle-donde" titulo="Dónde compran: categorías, sucursales, canales y marca propia"
                               resumen={hay ? "no se filtra" : mes ? `en ${mesLargo(mes)}` : "los últimos 3 meses contra los 3 de antes y el año anterior"}
                               abierto={abiertos.has("detalle-donde")} onCambio={cambiar("detalle-donde")}>
                    {hay ? <NoSeFiltra titulo="Dónde compran" motivo={DONDE_NO_SE_FILTRA} /> : (
                      <Dimensiones dims={mes && delMes?.mes === mes ? delMes.dimensiones : tablero.dimensiones} mes={mes}
                                   cargando={!!mes && delMes?.mes !== mes}
                                   subcategorias={(categoria) => <SubcategoriasDeDonde v={exp} categoria={categoria} />} />
                    )}
                  </Desplegable>

                  <Desplegable id="detalle-indicadores" titulo="Indicadores del mes" resumen="contra el mes anterior y el año anterior"
                               abierto={abiertos.has("detalle-indicadores")} onCambio={cambiar("detalle-indicadores")}>
                    {/* Con el filtro, de la serie del grupo (la del informe filtrado). */}
                    {!hay ? <Indicadores meses={mesesHasta(tablero.meses, mes)} totalClientes={tablero.clientes} />
                      : gDelFiltro?.filtro ? <Indicadores meses={mesesHasta(indicadoresDeLaSerie(gDelFiltro.serie), mes)} totalClientes={gDelFiltro.filtro.clientes} />
                      : <div className={`${CAJA} p-5`}>{sinInforme}</div>}
                  </Desplegable>

                  <Desplegable id="detalle-microsegmentos" titulo="Microsegmentos, tendencia, edad y sucursal principal"
                               resumen={resumenDeClientes(tablero.clientes, gDelFiltro?.filtro, hay)}
                               abierto={abiertos.has("detalle-microsegmentos")} onCambio={cambiar("detalle-microsegmentos")}>
                    {/* Los números de cada estado son de todos los VIP (la foto de hoy): con otro corte en el filtro no
                        serían del grupo, así que en su lugar va el aviso (el reparto del grupo está en el Perfil). */}
                    {!hay || soloEstado ? (
                      <div>
                        <Segmentos segmentos={tablero.segmentos} elegido={filtro.estado ? ESTADOS[filtro.estado] ?? null : null} onElegir={elegirEstado} />
                        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                          El estado de hoy de cada cliente y cómo vienen sus últimos 3 meses contra los 3 de antes. {t("clientesVip.filtro.soloEstadoHoy")}
                        </p>
                      </div>
                    ) : (
                      <div className={`${CAJA} p-5`}>
                        <NoSeFiltra enLinea motivo={t("clientesVip.filtro.estadosConFiltro")} />
                        <a href="#perfil" className="mt-2 inline-block text-xs font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.filtro.verPerfil")}</a>
                      </div>
                    )}
                    <div className={`${CAJA} p-5`}>{g ? <SucursalPrincipal g={g} /> : sinInforme}</div>
                    <div className={`${CAJA} p-5`}><MicrosegmentosPorTipo v={exp} /></div>
                    <AcaVa titulo="Edad y sexo" falta="el sexo y la fecha de nacimiento de cada cliente"
                           quien="Fidelidad (tarjeta #14 de la pizarra)"
                           cuando="Con eso llegan el perfil por edad y sexo y esos dos cortes en el filtro de arriba (el filtro, «Comparar» y el «Perfil» ya están)." />
                  </Desplegable>

                  <Desplegable id="detalle-clientes" titulo="Clientes con más venta expuesta"
                               resumen={g?.expuestos.length ? `los ${g.expuestos.length} primeros y la lista completa` : "la lista completa"}
                               abierto={abiertos.has("detalle-clientes")} onCambio={cambiar("detalle-clientes")}>
                    <div className={`${CAJA} p-5`}>
                      <div className="mb-3 flex items-start justify-between gap-3">
                        <p className="text-xs text-slate-500 dark:text-slate-400">Lo que compran por trimestre × su probabilidad de abandono. Tocá un número de cliente para ver su ficha.</p>
                        <Estimacion />
                      </div>
                      {!g ? sinInforme : g.expuestos.length
                        ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
                        : <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente.</p>}
                    </div>
                    <div ref={lista} className="scroll-mt-20">
                      <ListaClientes key={deValentina.n} inicial={deValentina} filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined}
                                     ultimoMes={tablero.ultimo_mes} mes={mes} queMideElRiesgo={g?.definiciones.riesgo} />
                    </div>
                  </Desplegable>

                  <Desplegable id="detalle-informe" titulo="El informe de Valentina"
                               resumen={informe ? `completo, de ${mesLargo(informe.mes)}${hay ? " (de todos los VIP)" : ""}` : "todavía no publicó"}
                               abierto={abiertos.has("detalle-informe")} onCambio={cambiar("detalle-informe")}>
                    {hay && <NoSeFiltra enLinea motivo={INFORME_NO_SE_FILTRA} />}
                    <InformeDelMes informe={tablero.informe} ultimoMes={tablero.ultimo_mes} />
                    <MemoriaDeValentina cuantas={tablero.memoria} />
                  </Desplegable>

                  <Desplegable id="detalle-definiciones" titulo="Definiciones" resumen="qué quiere decir cada cosa y cada regla"
                               abierto={abiertos.has("detalle-definiciones")} onCambio={cambiar("detalle-definiciones")}>
                    <div className={`${CAJA} p-5`}>{g ? <Glosario g={g} /> : sinInforme}</div>
                    {exp.informe && <div className={`${CAJA} p-5`}><DefinicionesEtapa2 v={exp} /></div>}
                  </Desplegable>

                  <Desplegable id="detalle-calidad" titulo="Calidad de los datos"
                               resumen={g ? (g.calidad.avisos.length ? `${g.calidad.avisos.length} ${g.calidad.avisos.length === 1 ? "aviso" : "avisos"}` : "sin avisos") : "las cargas"}
                               abierto={abiertos.has("detalle-calidad")} onCambio={cambiar("detalle-calidad")}>
                    <div className={`${CAJA} p-5`}>{g ? <PanelDeCalidad g={g} informe={informe} /> : sinInforme}</div>
                    <div className={`${CAJA} p-5`}><CalidadEtapa2 v={exp} puedeRearmar={carga} /></div>
                    <Cargas cargas={tablero.cargas} />
                  </Desplegable>
                </div>
              </Seccion>
            )}
          </div>
        </>
      )}

      {registrando && (
        <RegistrarAccion grupo={registrando} onCerrar={() => setRegistrando(null)} onRegistrada={recargarAcciones} />
      )}
      {ficha !== null && ultimoMes && (
        <FichaCliente id={ficha} ultimoMes={ultimoMes} queMideElRiesgo={g?.definiciones.riesgo} onCerrar={() => setFicha(null)} />
      )}
      {/* Valentina (15/12/2026: en vez de Don Tino): contesta sobre su informe y filtra. Desde la etapa 3, el filtro que
          deja (sucursal, canal, estado, quintil y tipo) va a la URL y a todo el tablero, no solo a la lista. */}
      {tablero?.ultimo_mes && (
        <ValentinaEnClientesVip onFiltro={(f: FiltroDeValentina) => {
          irA({ mes: f.mes ?? null, a: filtroDeValentina(f) });
          setDeValentina((v) => ({ n: v.n + 1, buscar: f.buscar, orden: f.orden }));
          abrir("detalle-clientes", () => lista.current);
        }} />
      )}
    </div>
  );
}
