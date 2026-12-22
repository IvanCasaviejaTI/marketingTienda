"use client";
// Lo que comparten las herramientas de Clientes VIP (22/12/2026): la URL (el mes, el filtro general, el grupo B y la
// ventana de «Comparar»), lo que se pidió al servidor, las versiones, las ventanas abiertas y los permisos. Vive en el
// layout de /clientes-vip, que Next no vuelve a montar al pasar de una herramienta a otra: lo cargado sobrevive al ir
// y volver, y cada herramienta toma lo que necesita con useVip().
//
// Los pedidos son los mismos de la página de antes, con la misma lógica (cada respuesta queda con el pedido que
// contesta: mes, vuelta y filtro), con tres cambios para que separar en herramientas no pida de más:
//  - la etapa 2 (useExplicacion) se pide recién cuando se abre una herramienta que la usa (Análisis, Qué hacer, Perfil
//    o Datos) y queda: al volver no se pide de nuevo;
//  - el periodo de un mes viejo, recién al abrir «Dónde compran» (antes se pedía siempre que había un mes elegido);
//  - «Comparar» y la lista de clientes guardan sus respuestas por la clave del pedido (hasta 20).
// Ver lib/clientes-vip/herramientas.ts (lo puro y probado) y la página de cada herramienta.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { clientesVipApi, type FiltroDeValentina } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { ClienteVip, Tablero } from "@/lib/clientes-vip/tipos";
import { claveDelInforme, informeAMostrar, type Gestion } from "@/lib/clientes-vip/gestion";
import {
  SIN_FILTRO, aParametros, avisosDelGrupo, claveDelFiltro, corto, esServidorViejo, estadoDelError, esVacio,
  filtroDeValentina, grupoBPorDefecto, hayGrupoB, ignoradosDelLink, leerFiltro, mesDelLink, nuevaBusqueda, sobreEn,
  textoDelFiltroEn, textoDelGrupo, type ComparacionDeGrupos, type Filtro, type InfoDelFiltro, type PerfilVip, type Traducir,
} from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import type { AccionesVip } from "@/lib/clientes-vip/acciones";
import {
  USAN_LA_EXPLICACION, comparaAbierto, conComparar, guardarRespuesta, herramientaDeLaRuta, linkA, type Herramienta,
} from "@/lib/clientes-vip/herramientas";
import type { GrupoParaRegistrar } from "./RegistrarAccion";
import { useExplicacion, type VistaDeLaExplicacion } from "./Explicacion";

/** Lo que devuelve /clientes-vip/clientes (una página de la lista). */
export type PaginaDeClientes = { total: number; por_pagina: number; filas: ClienteVip[]; filtro?: InfoDelFiltro | null };
/** Una respuesta guardada de la lista o de «Comparar». */
export type RespuestaDeLista = { datos: PaginaDeClientes | null; error: string | null };
export type RespuestaDeComparar = { datos: ComparacionDeGrupos | null; error: string | null; espera: boolean };
/** La búsqueda, el orden y la página de la lista (la página vale para unos filtros: si cambian, vuelve a la 1). */
export type EstadoDeLaLista = { buscar: string; orden: string; pag: { filtros: string; n: number } };

type Perfil = {
  pedido: string; datos: PerfilVip | null; sucursales: string[] | null; hayCanal: boolean; error: string | null
  /** 409: el perfil del mes todavía se arma (no es un error de nadie: se dice sin rojo). */
  espera: boolean
};

export type Vip = {
  user: ReturnType<typeof useCurrentUser>["user"]
  ve: boolean
  carga: boolean
  t: Traducir
  idioma: string
  // La URL
  herramienta: Herramienta | null
  mes: string | null
  filtro: Filtro
  claveA: string
  hay: boolean
  filtroB: Filtro
  bElegido: boolean
  comparar: boolean
  ignorados: string[]
  setMes: (m: string | null) => void
  setFiltro: (f: Filtro) => void
  sacarFiltro: () => void
  cambiarB: (f: Filtro) => void
  volverB: () => void
  /** Cambia de herramienta con el mes y el filtro de ahora (y los cambios que se pidan) en un solo paso del historial. */
  irAHerramienta: (h: Herramienta, x?: { cambios?: { mes?: string | null; a?: Filtro }; ancla?: string | null }) => void
  abrirComparar: () => void
  cerrarComparar: () => void
  // Lo que se pidió
  tablero: Tablero | null
  errorTablero: string | null
  g: Gestion | null
  /** Si el informe que se ve es el del pedido de ahora (si no, el de antes, más tenue). */
  viendo: boolean
  errorGestion: string | null
  errorDelFiltroGestion: boolean
  valorQueNoExiste: boolean
  /** El informe del grupo, si es el del filtro de ahora. */
  gDelFiltro: Gestion | null
  perfil: Perfil | null
  perfilAlDia: Perfil | null
  acciones: { datos: AccionesVip | null; error: string | null }
  exp: VistaDeLaExplicacion
  delMes: { mes: string; dimensiones: Tablero["dimensiones"] } | null
  version: number
  reintentar: () => void
  despuesDeCargar: () => void
  recargarAcciones: () => void
  // Lo derivado (el mismo código que la página de antes)
  ultimoMes: string | null
  informe: Tablero["informe"] | null
  prediccion: { suya: Tablero["prediccion_valentina"] | null; rapida: Tablero["prediccion"] | null }
  infoDelGrupo: InfoDelFiltro | null
  sobre: string | null
  aviso: string | null
  sucursalesDelMes: string[]
  textoDelFiltroActual: string
  soloEstado: boolean
  /** Tocar un estado (Microsegmentos): lo pone en el filtro y lleva a Clientes. */
  elegirEstado: (s: string | null) => void
  // Los desplegables abiertos (de Análisis): quedan al ir y volver
  abiertos: Set<string>
  cambiarAbierto: (id: string) => (abierto: boolean) => void
  abrir: (id: string) => void
  // Lo guardado de «Comparar» y de la lista
  comparaciones: ReadonlyMap<string, RespuestaDeComparar>
  guardarComparacion: (clave: string, r: RespuestaDeComparar) => void
  lista: EstadoDeLaLista
  setLista: (cambio: (antes: EstadoDeLaLista) => EstadoDeLaLista) => void
  paginas: ReadonlyMap<string, RespuestaDeLista>
  guardarPagina: (clave: string, r: RespuestaDeLista) => void
  // Las ventanas
  ficha: number | null
  setFicha: (id: number | null) => void
  registrando: GrupoParaRegistrar | null
  setRegistrando: (g: GrupoParaRegistrar | null) => void
  cargando: boolean
  setCargando: (si: boolean) => void
  bajandoExcel: boolean
  setBajandoExcel: (si: boolean) => void
  hojaDelFiltro: boolean
  setHojaDelFiltro: (si: boolean) => void
  /** Valentina dejó un filtro (y una búsqueda y un orden): a Clientes, en un solo paso. */
  deValentina: (f: FiltroDeValentina) => void
};

const ContextoVip = createContext<Vip | null>(null);

// Si el último cambio de herramienta vino del historial («atrás» o «adelante»): ahí el marco vuelve a poner la página
// donde estaba (y no se salta al ancla del link); si no, arriba. Vale un momento después del popstate.
let ultimoPopstate = 0;
if (typeof window !== "undefined") window.addEventListener("popstate", () => { ultimoPopstate = Date.now(); });
export function porElHistorial(): boolean {
  return Date.now() - ultimoPopstate < 700;
}

/** Lleva a la vista la parte que pide el link (#como-nos-fue, #detalle-informe) cuando la herramienta ya la dibujó
 *  (`listo`, y se mira en cada dibujo hasta que aparece: lo de adentro llega en pedidos distintos); si es un
 *  desplegable, lo abre. Al volver con «atrás» no: ahí el marco pone la página donde estaba. */
export function useAncla(listo: boolean) {
  const { abrir } = useVip();
  const hecho = useRef(false);
  useEffect(() => {
    if (!listo || hecho.current) return;
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!id || porElHistorial()) { hecho.current = true; return; }
    const el = document.getElementById(id);
    if (!el) return;
    hecho.current = true;
    if (el.tagName === "DETAILS") abrir(id);
    else setTimeout(() => el.scrollIntoView({ block: "start" }), 80);
  });
}

export function useVip(): Vip {
  const v = useContext(ContextoVip);
  if (!v) throw new Error("useVip va adentro de ProveedorVip (el layout de /clientes-vip).");
  return v;
}

const LISTA_INICIAL: EstadoDeLaLista = { buscar: "", orden: "riesgo", pag: { filtros: "", n: 1 } };

export default function ProveedorVip({ children }: { children: ReactNode }) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const { user } = useCurrentUser();
  const ve = hasPermission(user, "clientes_vip.view");
  const carga = ve && hasPermission(user, "clientes_vip.cargar");

  // La URL manda: el mes, el filtro (A), el grupo B de «Comparar» y si su ventana está abierta.
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const herramienta = herramientaDeLaRuta(pathname);
  const mes = mesDelLink(params.get("mes"));
  const textoA = new URLSearchParams(aParametros(leerFiltro(params))).toString();
  const filtro = useMemo(() => leerFiltro(new URLSearchParams(textoA)), [textoA]);
  const bElegido = hayGrupoB(params);
  const textoB = bElegido ? new URLSearchParams(aParametros(leerFiltro(params, "vs_"))).toString() : null;
  const claveA = claveDelFiltro(filtro);
  const hay = !esVacio(filtro);
  const comparar = comparaAbierto(params);

  // Lo que cambia solo la búsqueda (el mes, el filtro, el grupo B, abrir o cerrar «Comparar») va por la historia del
  // navegador, que Next sincroniza con useSearchParams. Con router.replace/push, después de abrir un link que ya traía
  // la búsqueda (?canal=ecommerce), Next dejaba la URL como estaba y el filtro no cambiaba (pasaba también en la
  // página de antes; lo encontró la prueba en la plataforma del 22/12/2026).
  const reemplazar = useCallback((busqueda: string) => {
    window.history.replaceState(null, "", busqueda ? `${pathname}?${busqueda}` : pathname);
  }, [pathname]);
  // Cambiar el mes o el filtro: reemplaza la búsqueda, como antes (no llena el historial).
  const irA = useCallback((cambios: { mes?: string | null; a?: Filtro; b?: Filtro | null }) => {
    reemplazar(nuevaBusqueda(window.location.search, cambios));
  }, [reemplazar]);
  // Cambiar de herramienta es un paso del historial. A otra ruta, con el router; a la misma (Valentina estando en
  // Clientes), con la historia del navegador (por lo de arriba).
  const irAHerramienta = useCallback((h: Herramienta, x: { cambios?: { mes?: string | null; a?: Filtro }; ancla?: string | null } = {}) => {
    const destino = linkA(h, nuevaBusqueda(window.location.search, x.cambios ?? {}), x.ancla);
    if (destino.split(/[?#]/)[0] !== window.location.pathname) { router.push(destino, { scroll: false }); return; }
    window.history.pushState(null, "", destino);
    if (x.ancla) setTimeout(() => document.getElementById(x.ancla!)?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }, [router]);

  // Lo que el link trae y no existe (quintil=9, canal=telefono): se saca del link y se dice en la fila del filtro.
  // Se guarda al leerlo (durante el render, el patrón de React para lo que sale de la URL) y el efecto limpia el link
  // con history.replaceState (Next lo sincroniza con useSearchParams).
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
  const sacarFiltro = useCallback(() => setFiltro(SIN_FILTRO), [setFiltro]);
  const cambiarB = useCallback((f: Filtro) => irA({ b: f }), [irA]);
  const volverB = useCallback(() => irA({ b: null }), [irA]);

  // «Comparar» en la URL: abrirla es un paso del historial («atrás» la cierra y el link se comparte abierto). Al
  // cerrarla, si la abrimos nosotros, se vuelve atrás (y el grupo B elegido adentro queda en el link); si llegó por un
  // link, se saca con replace.
  const laAbrimos = useRef(false);
  const despuesDeVolver = useRef<string | null>(null);
  const abrirComparar = useCallback(() => {
    if (comparaAbierto(new URLSearchParams(window.location.search))) return;
    laAbrimos.current = true;
    window.history.pushState(null, "", `${pathname}?${conComparar(window.location.search, true)}`);
  }, [pathname]);
  const cerrarComparar = useCallback(() => {
    const sin = conComparar(window.location.search, false);
    if (laAbrimos.current) {
      laAbrimos.current = false;
      despuesDeVolver.current = sin;
      window.history.back();
    } else {
      reemplazar(sin);
    }
  }, [reemplazar]);
  const busquedaDeAhora = params.toString();
  useEffect(() => {
    if (comparar) return;
    laAbrimos.current = false;
    const pendiente = despuesDeVolver.current;
    despuesDeVolver.current = null;
    // El grupo B que se eligió adentro de la ventana (el paso de antes de abrirla no lo tenía).
    if (pendiente !== null && pendiente !== busquedaDeAhora) reemplazar(pendiente);
  }, [comparar, busquedaDeAhora, reemplazar]);

  // ── Lo que se pide al entrar, como antes: el tablero, el informe del mes, el perfil y las acciones ──────────────
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [errorTablero, setErrorTablero] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [ok, setOk] = useState<{ clave: string; g: Gestion } | null>(null);
  const [fallo, setFallo] = useState<{ clave: string; texto: string; sinDatos: boolean; delFiltro: boolean; status: number | null } | null>(null);
  const [acciones, setAcciones] = useState<{ datos: AccionesVip | null; error: string | null }>({ datos: null, error: null });
  const [versionAcciones, setVersionAcciones] = useState(0);
  const recargarAcciones = useCallback(() => setVersionAcciones((v) => v + 1), []);
  const [perfil, setPerfil] = useState<Perfil | null>(null);
  const hayCanalDelMes = perfil?.hayCanal ?? true;
  const filtroB = useMemo(
    () => (textoB !== null ? leerFiltro(new URLSearchParams(textoB)) : grupoBPorDefecto(filtro, hayCanalDelMes)),
    [textoB, filtro, hayCanalDelMes]);

  const traer = useCallback(() => {
    clientesVipApi.tablero()
      .then(({ data }) => { setTablero(data); setErrorTablero(null); })
      .catch((e) => setErrorTablero(extractErrorDetail(e, "No se pudo traer el tablero.")));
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
        const sinDatos = !mes && !conFiltro && status === 404;
        setFallo({ clave: pedido, texto: extractErrorDetail(e, "No se pudo armar el informe del mes."), sinDatos,
                   delFiltro: conFiltro && (status === 400 || status === 409), status: status ?? null });
      });
    return () => { vigente = false; };
    // `t` cambia con el idioma; el texto del servidor viejo se arma en el momento.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, mes, version, claveA, filtro]);

  // El perfil del mes (y del filtro). Si el filtro tiene un valor que ese mes no existe (400), las sucursales para
  // elegir otra salen del perfil sin filtro.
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

  // Las acciones (etapa 4): se piden al entrar (la entrada dice cuántas esperan) y con cada carga o cambio.
  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    clientesVipApi.acciones()
      .then(({ data }) => { if (vigente) setAcciones({ datos: data, error: null }); })
      .catch((e) => {
        if (!vigente) return;
        setAcciones({ datos: null, error: esServidorViejo(e) ? t("clientesVip.acciones.servidorViejo")
          : extractErrorDetail(e, t("clientesVip.acciones.noSeTrajo")) });
      });
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, version, versionAcciones]);

  // ── Los desplegables de Análisis (quedan abiertos al ir y volver) ────────────────────────────────────────────
  const [abiertos, setAbiertos] = useState<Set<string>>(() => new Set());
  const cambiarAbierto = useCallback((id: string) => (abierto: boolean) => {
    setAbiertos((antes) => {
      const n = new Set(antes);
      if (abierto) n.add(id); else n.delete(id);
      return n;
    });
  }, []);
  const abrir = useCallback((id: string) => {
    setAbiertos((antes) => (antes.has(id) ? antes : new Set(antes).add(id)));
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }, []);

  // El periodo de un mes viejo («Dónde compran»): recién cuando se abre ese desplegable (con filtro no se muestra).
  const [delMes, setDelMes] = useState<{ mes: string; dimensiones: Tablero["dimensiones"] } | null>(null);
  const quiereElPeriodo = ve && herramienta === "analisis" && abiertos.has("detalle-donde") && !!mes && !hay;
  useEffect(() => {
    if (!quiereElPeriodo || !mes || delMes?.mes === mes) return;
    let vigente = true;
    clientesVipApi.periodo(mes)
      .then(({ data }) => { if (vigente) setDelMes(data); })
      .catch((e) => { if (vigente) setErrorTablero(extractErrorDetail(e, "No se pudo traer ese mes.")); });
    return () => { vigente = false; };
  }, [quiereElPeriodo, mes, delMes?.mes]);

  // ── La etapa 2: recién cuando se abre una herramienta que la usa; después queda ────────────────────────────
  const usaExp = !!herramienta && USAN_LA_EXPLICACION.has(herramienta);
  const exp = useExplicacion(ve ? (mes ?? tablero?.ultimo_mes ?? ok?.g.ultimo_mes ?? null) : null, version, hay ? filtro : null, usaExp);

  // ── Lo guardado de «Comparar» y de la lista de clientes ────────────────────────────────────────────────────
  const [comparaciones, setComparaciones] = useState<ReadonlyMap<string, RespuestaDeComparar>>(() => new Map());
  const guardarComparacion = useCallback((clave: string, r: RespuestaDeComparar) => {
    setComparaciones((antes) => guardarRespuesta(antes, clave, r));
  }, []);
  const [lista, setListaEstado] = useState<EstadoDeLaLista>(LISTA_INICIAL);
  const setLista = useCallback((cambio: (antes: EstadoDeLaLista) => EstadoDeLaLista) => setListaEstado(cambio), []);
  const [paginas, setPaginas] = useState<ReadonlyMap<string, RespuestaDeLista>>(() => new Map());
  const guardarPagina = useCallback((clave: string, r: RespuestaDeLista) => {
    setPaginas((antes) => guardarRespuesta(antes, clave, r));
  }, []);

  // ── Las ventanas ─────────────────────────────────────────────────────────────────────────────────────────
  const [ficha, setFicha] = useState<number | null>(null);
  const [registrando, setRegistrando] = useState<GrupoParaRegistrar | null>(null);
  const [cargando, setCargando] = useState(false);
  const [bajandoExcel, setBajandoExcel] = useState(false);
  const [hojaDelFiltro, setHojaDelFiltro] = useState(false);
  // La ficha, registrar y el Excel se cierran si cambia la herramienta («atrás»); la carga no (sigue subiendo). Se mira
  // al dibujar (el patrón de React para lo que sale de la URL).
  const [rutaDeLasVentanas, setRutaDeLasVentanas] = useState(pathname);
  if (rutaDeLasVentanas !== pathname) {
    setRutaDeLasVentanas(pathname);
    setFicha(null);
    setRegistrando(null);
    setBajandoExcel(false);
    setHojaDelFiltro(false);
  }

  const deValentina = useCallback((f: FiltroDeValentina) => {
    setListaEstado((antes) => ({ ...antes, buscar: f.buscar, orden: f.orden }));
    setIgnorados([]);
    irAHerramienta("clientes", { cambios: { mes: f.mes ?? null, a: filtroDeValentina(f) }, ancla: "lista" });
  }, [irAHerramienta]);

  // ── Lo derivado: el mismo código que la página de antes ────────────────────────────────────────────────────
  const { g, alDia: viendo, error: errorGestion } =
    informeAMostrar(claveDelInforme(mes, version, claveA), ok, fallo, tablero ? tablero.ultimo_mes : undefined);
  const errorDelFiltroGestion = !!errorGestion && !!fallo?.delFiltro;
  const valorQueNoExiste = errorDelFiltroGestion && fallo?.status === 400;
  const ultimoMes = tablero?.ultimo_mes ?? g?.ultimo_mes ?? null;
  const reintentar = useCallback(() => {
    if (!tablero) {
      setErrorTablero(null);
      traer();
    }
    if (errorGestion || !g) setVersion((v) => v + 1);
  }, [tablero, traer, errorGestion, g]);
  const informe = tablero?.informe ?? null;
  const prediccion = useMemo(() => ({ suya: tablero?.prediccion_valentina ?? null, rapida: tablero?.prediccion ?? null }), [tablero]);
  const gDelFiltro = g && viendo && g.filtro ? g : null;
  const perfilAlDia = perfil && perfil.pedido === pedidoPerfil ? perfil : null;
  const infoDelGrupo = gDelFiltro?.filtro ?? perfilAlDia?.datos?.filtro ?? null;
  const sobre = hay
    ? (infoDelGrupo ? sobreEn(t, idioma, infoDelGrupo, true)
      : valorQueNoExiste && errorGestion ? t("clientesVip.filtro.sinGrupo", { motivo: errorGestion })
      : errorDelFiltroGestion || perfilAlDia?.error ? "" : null)
    : (perfilAlDia?.datos ? sobreEn(t, idioma, perfilAlDia.datos.filtro, false)
      : tablero && !mes ? t("clientesVip.filtro.sobreTodos", { n: numero(tablero.clientes) }) : null);
  const aviso = hay ? avisosDelGrupo(t, idioma, infoDelGrupo) : null;
  const sucursalesDelMes = perfil?.sucursales ?? [];
  const textoDelFiltroActual = infoDelGrupo ? textoDelGrupo(t, infoDelGrupo, sucursalesDelMes) : textoDelFiltroEn(t, filtro, sucursalesDelMes);
  const soloEstado = hay && !!filtro.estado && Object.entries(filtro).every(([k, v]) => k === "estado" || v === null);
  // Tocar un estado en Microsegmentos pone el estado del filtro general (un solo concepto) y lleva a la lista.
  const elegirEstado = useCallback((s: string | null) => {
    const nuevo = { ...filtro, estado: s ? corto(s) : null };
    setIgnorados([]);
    if (s) irAHerramienta("clientes", { cambios: { a: nuevo }, ancla: "lista" });
    else irA({ a: nuevo });
  }, [filtro, irA, irAHerramienta]);

  const valor: Vip = {
    user, ve, carga, t, idioma,
    herramienta, mes, filtro, claveA, hay, filtroB, bElegido, comparar, ignorados,
    setMes, setFiltro, sacarFiltro, cambiarB, volverB, irAHerramienta, abrirComparar, cerrarComparar,
    tablero, errorTablero, g, viendo, errorGestion, errorDelFiltroGestion, valorQueNoExiste, gDelFiltro,
    perfil, perfilAlDia, acciones, exp, delMes, version, reintentar, despuesDeCargar, recargarAcciones,
    ultimoMes, informe, prediccion, infoDelGrupo, sobre, aviso, sucursalesDelMes, textoDelFiltroActual, soloEstado,
    elegirEstado, abiertos, cambiarAbierto, abrir,
    comparaciones, guardarComparacion, lista, setLista, paginas, guardarPagina,
    ficha, setFicha, registrando, setRegistrando, cargando, setCargando, bajandoExcel, setBajandoExcel,
    hojaDelFiltro, setHojaDelFiltro, deValentina,
  };
  return <ContextoVip.Provider value={valor}>{children}</ContextoVip.Provider>;
}
