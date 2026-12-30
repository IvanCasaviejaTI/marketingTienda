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
//
// Lo que encontraron la prueba y la revisión (22/12/2026):
//  - «atrás» (el gesto de Android) cierra la ventana que está abierta (el filtro, la ficha, registrar, el Excel, la
//    carga y el menú de herramientas), como ya cerraba «Comparar»: cada una suma un paso al historial con su marca
//    (useVentanasEnElHistorial; lo puro, en lib/ventana.ts). Con una ventana abierta, ir a otra herramienta reemplaza
//    ese paso (si no, «atrás» después caía en un paso muerto);
//  - «Comparar Ecommerce contra Salón», adentro de la ventana, ya no cambia el filtro del informe: A cambia solo en la
//    comparación. Y cierre como se cierre (la X, Escape o «atrás»), el informe queda igual y el grupo B elegido queda
//    para la próxima vez;
//  - mientras el perfil del mes se arma (409), el informe y el perfil se vuelven a pedir solos cada 20 segundos;
//  - después de una carga, la etapa 2 espera el tablero nuevo (antes pedía primero la del mes anterior).
//
// La etapa 5 (23/12/2026, tarjeta #19): cada herramienta pide lo suyo cuando se abre (usePedidoE5) y queda guardado
// por la clave de su pedido (el mes, el filtro, lo de más y la vuelta): al ir y volver no se pide de nuevo, y dos
// partes que piden lo mismo a la vez son un solo pedido. El 503 («se está preparando») se vuelve a pedir solo cada 20
// segundos. Las ventanas nuevas (el margen por artículo, el cierre del año, una categoría y anular una carga) suman su
// paso al historial como las demás, y la carga arranca en el modo que se pida (el archivo del mes, el costo o el gasto
// total).
//
// Lo que encontró la prueba de Fidelidad (23/12/2026): lo de la etapa 5 lo arma el trabajo aparte DESPUÉS de cada carga
// (la del mes, la del costo o anular un costo), y hasta que termina el servidor contesta el bloque de antes (con 200) o
// un 409 «se está armando». Ahora, después de una carga (o con un 409 que se arma solo), se mira el estado del trabajo
// (/gestion/explicacion/estado, chico) cada 5 segundos y, cuando termina, sube la vuelta de la etapa 5: lo que está
// abierto se vuelve a pedir solo (y mientras, el marco dice que se está armando). El cierre del año lleva además la
// vuelta de las acciones: registrar, corregir o anular una acción lo cambia.
//
// La etapa 6 (#14, #15 y #16): lo que piden sus partes vive en useEtapa6 (cada herramienta lo suyo al abrirse, una vez
// por mes, filtro y vuelta), las tres ventanas nuevas («Cómo se compone», «Peso por categoría y sucursal» y «Regla de
// selección») entran al historial como las demás y el filtro sabe si el sexo y la edad se pueden usar
// (`personaDelFiltro`: apagados mientras el perfil dice «Acá va»).
//
// La ventana de la carga es una sola para las dos etapas: `cargando` es false o la carga con que se abre (`ModoDeCarga`:
// la del mes, el costo o el gasto total de la etapa 5, o uno de los otros datos de la etapa 6). `abrirCarga(modo)` (la
// usan los «Acá va» de la etapa 5) y `setCargando(tipo)` (las herramientas de la etapa 6 y Datos) hacen lo mismo; sin
// modo, la del mes. Adentro, una sola pregunta: «¿Qué vas a cargar?» (CargarArchivo).
//
// Después de subir «Sexo y edad» (la prueba del 23/12/2026: el Perfil, el filtro y «Cómo se compone» seguían diciendo
// que faltaba hasta recargar la página): sube `vueltaPersona`, que va en el pedido del perfil, en el de Loyalty y en la
// clave de la composición. Mientras el servidor dice que el mes se está rearmando («rearmando»), el perfil se vuelve a
// pedir solo cada 20 segundos y, cuando llega con el sexo y la edad, sube otra vez: lo que dependía de eso se pide de
// nuevo.
//
// Las herramientas vuelven, como submenú del menú lateral (28/12/2026, segunda vuelta): cada herramienta es otra vez una
// página en su ruta, y este proveedor sigue siendo uno solo para todas (el layout no se vuelve a montar al pasar de una
// a otra). La etapa 2 se pide en el Resumen (donde van sus avisos), en ¿Qué lo explica? y en Datos
// (USAN_LA_EXPLICACION); el peso en la tienda, en el Resumen y en ¿Cómo nos fue?. Los desplegables de cada herramienta
// guardan acá si están abiertos (`abiertos`, por su id): quedan como se dejaron al ir y volver.
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { clientesVipApi, type FiltroDeValentina } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { textoServidor } from "@/lib/clientes-vip/textos";
import type { ClienteVip, Tablero } from "@/lib/clientes-vip/tipos";
import { claveDelInforme, informeAMostrar, type Gestion } from "@/lib/clientes-vip/gestion";
import {
  SIN_FILTRO, aParametros, avisosDelGrupo, claveDelFiltro, corto, esAcaVa, esServidorViejo, estadoDelError, esVacio,
  filtroDeValentina, grupoBPorDefecto, hayGrupoB, ignoradosDelLink, leerFiltro, mesDelLink, nuevaBusqueda, sobreEn,
  textoDelFiltroEn, textoDelGrupo, type ComparacionDeGrupos, type Filtro, type InfoDelFiltro, type PerfilVip, type Traducir,
} from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import type { AccionesVip } from "@/lib/clientes-vip/acciones";
import {
  ESPERA_DEL_PERFIL_MS, USAN_LA_EXPLICACION, busquedaAlAbrirComparar, comparaAbierto, conComparar, faltaElInforme,
  guardarRespuesta, hayQueVolverAPedir, herramientaDeLaRuta, linkA, mesDeLaExplicacion, type FaltaElInforme, type Herramienta,
} from "@/lib/clientes-vip/herramientas";
import {
  alVolverAtras, conVentana, direccionParaVolver, hayQueVolverAlCerrar, soloLaMarca, ventanasDelHistorial,
} from "@/lib/ventana";
import type { GrupoParaRegistrar } from "./RegistrarAccion";
import { useExplicacion, type VistaDeLaExplicacion } from "./Explicacion";
import { useAlertas, type VistaDeAlertas } from "./useAlertas";
import { useEtapa6, type Etapa6, type GrupoParaComponer } from "./useEtapa6";
import type { TipoDeArchivo } from "@/lib/clientes-vip/etapa6";
import {
  ESPERA_DEL_TRABAJO_MS, ESPERA_PREPARANDO_MS, comoTomarElError, pasoDelTrabajo, type CargaExterna, type RespuestaE5,
} from "@/lib/clientes-vip/etapa5";
import type { TipoExterno } from "@/lib/clientes-vip/externos";

/** Con qué carga se abre la ventana «Cargar archivo»: la del mes, el costo o el gasto total (etapa 5) o uno de los otros
 *  datos (etapa 6). Adentro se puede cambiar con «¿Qué vas a cargar?». */
export type ModoDeCarga = "mes" | TipoExterno | TipoDeArchivo;
/** Contra qué se compara el margen (la tarjeta de Análisis y su ventana usan el mismo). */
export type ContraDelMargen = "anio_anterior" | "mes_anterior";
/** Cuántas respuestas de la etapa 5 se guardan (todas las herramientas juntas). */
const MAX_E5 = 40;

/** Lo que devuelve /clientes-vip/clientes (una página de la lista). */
export type PaginaDeClientes = { total: number; por_pagina: number; filas: ClienteVip[]; filtro?: InfoDelFiltro | null };
/** Una respuesta guardada de la lista o de «Comparar». */
export type RespuestaDeLista = { datos: PaginaDeClientes | null; error: string | null };
export type RespuestaDeComparar = { datos: ComparacionDeGrupos | null; error: string | null; espera: boolean };
/** La búsqueda, el orden y la página de la lista (la página vale para unos filtros: si cambian, vuelve a la 1). */
export type EstadoDeLaLista = { buscar: string; orden: string; /** Un número de las alertas («pausa», «entraron», «cat:POLLO»…), o null: todos. */ alerta: string | null; pag: { filtros: string; n: number } };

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
  /** El grupo A de «Comparar»: el filtro del informe o, si se tocó «Ecommerce contra Salón», ese (solo ahí). */
  aComparar: Filtro
  aEsDeLaComparacion: boolean
  compararCanales: () => void
  volverAlFiltroEnComparar: () => void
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
  /** Qué dice una parte que sale del informe cuando el informe no está. */
  falta: FaltaElInforme
  /** El perfil del mes se está armando (409): el informe se vuelve a pedir solo. */
  reintentaSolo: boolean
  /** El informe del grupo, si es el del filtro de ahora. */
  gDelFiltro: Gestion | null
  perfil: Perfil | null
  perfilAlDia: Perfil | null
  acciones: { datos: AccionesVip | null; error: string | null }
  exp: VistaDeLaExplicacion
  /** Las alertas de cada cliente contra su propia historia (30/12/2026): los totales. */
  alertas: VistaDeAlertas
  /** Los clientes de un número de las alertas: pone la lista en eso y lleva a Clientes. */
  verAlerta: (que: string | null) => void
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
  /** La ventana de la carga: cerrada o abierta con una carga (la del mes o, desde un «Acá va», Datos o una
   *  herramienta, ya en otra). */
  cargando: false | ModoDeCarga
  setCargando: (x: false | ModoDeCarga) => void
  /** Etapa 6: lo que se pidió (peso, selección, Loyalty, Salesforce, qué falta…) y sus ventanas. */
  e6: Etapa6
  componiendo: GrupoParaComponer | null
  setComponiendo: (g: GrupoParaComponer | null) => void
  viendoPeso: boolean
  setViendoPeso: (si: boolean) => void
  editandoRegla: boolean
  setEditandoRegla: (si: boolean) => void
  reglaOcupada: boolean
  setReglaOcupada: (si: boolean) => void
  /** Si el sexo y la edad del filtro se pueden usar (o, si no, el «Acá va» del perfil). */
  personaDelFiltro: { habilitado: boolean; motivo: string | null }
  bajandoExcel: boolean
  setBajandoExcel: (si: boolean) => void
  hojaDelFiltro: boolean
  setHojaDelFiltro: (si: boolean) => void
  /** El menú de las herramientas (en el celular). */
  hojaHerramientas: boolean
  setHojaHerramientas: (si: boolean) => void
  /** Si la carga, el Excel o registrar están trabajando (no se cierran con «atrás»). */
  cargaOcupada: boolean
  setCargaOcupada: (si: boolean) => void
  excelOcupado: boolean
  setExcelOcupado: (si: boolean) => void
  registroOcupado: boolean
  setRegistroOcupado: (si: boolean) => void
  /** Cuántas veces se intentó cerrar con «atrás» cada ventana mientras trabajaba (la ventana avisa). */
  intentos: Readonly<Record<string, number>>
  /** Valentina dejó un filtro (y una búsqueda y un orden): a Clientes, en un solo paso. */
  deValentina: (f: FiltroDeValentina) => void
  // La etapa 5: lo guardado, la vuelta de sus pedidos y sus ventanas
  e5: ReadonlyMap<string, RespuestaE5>
  /** La vuelta de los pedidos de la etapa 5: sube con cada carga (la del mes, la del costo o la del gasto total) y
   *  cuando termina el trabajo aparte que la sigue. */
  vueltaE5: string
  /** La vuelta de las acciones (el cierre del año «con acciones» cambia con ellas). */
  versionAcciones: number
  /** Si el trabajo aparte está armando lo nuevo (después de una carga): el marco lo dice. */
  trabajoE5: boolean
  /** Mirar el trabajo aparte (un 409 «se está armando»): cuando termine, lo de la etapa 5 se vuelve a pedir solo. */
  mirarElTrabajo: () => void
  guardarE5: (clave: string, r: RespuestaE5) => void
  borrarE5: (clave: string) => void
  /** Si un pedido de la etapa 5 ya salió (para no pedir dos veces lo mismo a la vez). */
  enCursoE5: Set<string>
  /** Después de cargar o anular el costo o el gasto total (`tipo`: «costos…» rearma los bloques; el gasto total no). */
  despuesDeExterno: (tipo?: string) => void
  /** Abre «Cargar archivo» ya en una carga (sin modo, la del mes); arriba siempre se puede elegir otra. */
  abrirCarga: (modo?: ModoDeCarga) => void
  contraMargen: ContraDelMargen
  setContraMargen: (c: ContraDelMargen) => void
  ventanaMargen: boolean
  setVentanaMargen: (si: boolean) => void
  ventanaCierre: boolean
  setVentanaCierre: (si: boolean) => void
  /** La categoría de Oportunidades abierta en su ventana. */
  categoriaAbierta: string | null
  setCategoriaAbierta: (c: string | null) => void
  /** La carga externa que se está por anular (Datos › Costos y gasto total). */
  anulando: CargaExterna | null
  setAnulando: (c: CargaExterna | null) => void
};

const ContextoVip = createContext<Vip | null>(null);

// Si el último cambio de herramienta vino del historial («atrás» o «adelante»): ahí el marco vuelve a poner la página
// donde estaba (y no se salta al ancla del link); si no, arriba. Vale un momento después del popstate.
let ultimoPopstate = 0;
if (typeof window !== "undefined") window.addEventListener("popstate", () => { ultimoPopstate = Date.now(); });
export function porElHistorial(): boolean {
  return Date.now() - ultimoPopstate < 700;
}

/** Lleva a la vista la parte `id` de la herramienta, justo debajo de la barra de las herramientas (que queda fija
 *  arriba: con scrollIntoView quedaba tapada). El que hace scroll es <main>. */
export function llevarA(id: string, suave = true) {
  const el = document.getElementById(id);
  const main = document.querySelector("main");
  if (!el || !main) return;
  const barra = document.querySelector<HTMLElement>("[data-vip-barra]");
  const alto = barra ? barra.getBoundingClientRect().height : 0;
  const y = el.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop - alto - 12;
  const quieto = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  main.scrollTo({ top: Math.max(0, y), behavior: suave && !quieto ? "smooth" : "auto" });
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
    // Un desplegable (Gestion.tsx, Desplegable: lleva data-vip-plegable) se abre; lo demás se lleva a la vista.
    if (el.hasAttribute("data-vip-plegable")) abrir(id);
    else setTimeout(() => llevarA(id, false), 80);
  });
}

/** Un pedido de la etapa 5: sale cuando la herramienta (o la parte) que lo usa se abre y su clave no está guardada,
 *  una sola vez aunque lo pidan dos partes a la vez (clave null: no se pide). Con 503 («se está preparando») se
 *  vuelve a pedir solo cada 20 segundos; un 409 o un 404 queda como explicación (sin rojo). */
export function usePedidoE5<T>(clave: string | null, pedir: () => Promise<{ data: T }>, textoDelError: string) {
  const { e5, guardarE5, borrarE5, enCursoE5, mirarElTrabajo } = useVip();
  const r = clave ? (e5.get(clave) as RespuestaE5<T> | undefined) : undefined;
  const ultimo = useRef({ pedir, e5, textoDelError });
  useLayoutEffect(() => { ultimo.current = { pedir, e5, textoDelError }; });
  const [vuelta, setVuelta] = useState(0);
  useEffect(() => {
    if (!clave || ultimo.current.e5.has(clave) || enCursoE5.has(clave)) return;
    enCursoE5.add(clave);
    ultimo.current.pedir()
      .then(({ data }) => guardarE5(clave, { datos: data, error: null, status: 200, espera: false, explicacion: false }))
      .catch((e) => {
        const status = estadoDelError(e);
        guardarE5(clave, { datos: null, error: extractErrorDetail(e, ultimo.current.textoDelError), status, ...comoTomarElError(status) });
      })
      .finally(() => enCursoE5.delete(clave));
  }, [clave, vuelta, guardarE5, enCursoE5]);
  const espera = !!r?.espera;
  useEffect(() => {
    if (!espera || !clave) return;
    const t = setTimeout(() => { borrarE5(clave); setVuelta((v) => v + 1); }, ESPERA_PREPARANDO_MS);
    return () => clearTimeout(t);
  }, [espera, clave, borrarE5]);
  // Un 409 «se está armando»: se mira el trabajo y, cuando termina, se vuelve a pedir solo (antes había que tocar
  // «Volver a probar»). Si no había nada armándose, no se vuelve a pedir.
  const armandose = !!r?.explicacion && r.status === 409;
  useEffect(() => { if (armandose) mirarElTrabajo(); }, [armandose, mirarElTrabajo]);
  const reintentar = useCallback(() => { if (clave) { borrarE5(clave); setVuelta((v) => v + 1); } }, [clave, borrarE5]);
  return { r: r ?? null, cargando: !!clave && !r, reintentar };
}

export function useVip(): Vip {
  const v = useContext(ContextoVip);
  if (!v) throw new Error("useVip va adentro de ProveedorVip (el layout de /clientes-vip).");
  return v;
}

const LISTA_INICIAL: EstadoDeLaLista = { buscar: "", orden: "alerta", alerta: null, pag: { filtros: "", n: 1 } };

type NombreDeVentana = "ficha" | "registrar" | "cargar" | "excel" | "filtro" | "herramientas" | "margen" | "cierre" | "categoria"
  | "anular" | "composicion" | "peso" | "regla";

/** «Atrás» cierra la ventana abierta (lo puro en lib/ventana.ts). Al abrir una, un paso más en el historial, con la
 *  misma dirección y su marca; «atrás» lo saca y la ventana se cierra (si está trabajando, se queda y avisa). Si se
 *  cierra con la X, Escape o «Listo», se vuelve ese paso. Si adentro cambió el filtro (la hoja del filtro), al volver se
 *  deja la dirección con el filtro nuevo: si no, «atrás» lo deshacía. */
function useVentanasEnElHistorial(x: {
  abiertas: Record<NombreDeVentana, boolean>; cerrar: Record<NombreDeVentana, () => void>
  trabajando: ReadonlySet<string>; url: string; avisar: (n: NombreDeVentana) => void
}) {
  const antes = useRef<Partial<Record<NombreDeVentana, boolean>>>({});
  const porAtras = useRef(new Set<string>());
  const volviendo = useRef(false);
  const ultimo = useRef(x);
  // La dirección mientras el paso de arriba es el de una ventana. Al volver, Next ya redibujó con la de antes cuando
  // llega el popstate: la de la ventana hay que tenerla guardada de antes.
  const urlDeLaVentana = useRef<string | null>(null);
  useLayoutEffect(() => {
    ultimo.current = x;
    if (ventanasDelHistorial(window.history.state).length) urlDeLaVentana.current = x.url;
  });
  const nombres = Object.keys(x.abiertas) as NombreDeVentana[];
  const clave = nombres.map((n) => (x.abiertas[n] ? "1" : "0")).join("");
  useEffect(() => {
    const abiertas = ultimo.current.abiertas;
    for (const n of Object.keys(abiertas) as NombreDeVentana[]) {
      const era = !!antes.current[n];
      if (abiertas[n] && !era) {
        // Con el estado de ahora (lo de Next incluido): la dirección no cambia y Next no tiene nada que hacer.
        window.history.pushState(conVentana(window.history.state, n), "", window.location.href);
        urlDeLaVentana.current = window.location.pathname + window.location.search;
      } else if (!abiertas[n] && era) {
        if (porAtras.current.delete(n)) continue;
        if (hayQueVolverAlCerrar(window.history.state, n)) {
          volviendo.current = true;
          window.history.back();
        }
      }
    }
    antes.current = { ...abiertas };
  }, [clave]);
  useEffect(() => {
    const alVolver = () => {
      const u = ultimo.current;
      const abiertas = (Object.keys(u.abiertas) as NombreDeVentana[]).filter((n) => u.abiertas[n]);
      const { cerrar, avisar } = alVolverAtras(abiertas, window.history.state, u.trabajando);
      for (const n of cerrar) { porAtras.current.add(n); u.cerrar[n as NombreDeVentana](); }
      for (const n of avisar) u.avisar(n as NombreDeVentana);
      if (volviendo.current || cerrar.length || avisar.length) {
        volviendo.current = false;
        const deLaVentana = urlDeLaVentana.current;
        urlDeLaVentana.current = null;
        const volver = deLaVentana ? direccionParaVolver(deLaVentana, window.location.pathname + window.location.search) : null;
        if (volver) window.history.replaceState(soloLaMarca(window.history.state), "", volver);
      }
    };
    // En la fase de captura: corre antes que el de Next, así Next ya lee la dirección con el filtro nuevo y no se dibuja
    // (ni se pide) el informe con el filtro de antes por un momento.
    window.addEventListener("popstate", alVolver, { capture: true });
    return () => window.removeEventListener("popstate", alVolver, { capture: true });
  }, []);
}

/** Si el perfil dice que el sexo y la edad recién cargados se están rearmando (el servidor lo marca con «rearmando»). */
function personaRearmandose(p: PerfilVip | null | undefined): boolean {
  const s = p?.perfil.sexo;
  return !!s && esAcaVa(s) && !!s.rearmando;
}

/** Sube cada 20 segundos mientras `si`: para volver a pedir lo que espera que el perfil del mes termine de armarse. */
function useVolverAPedir(si: boolean): number {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!si) return;
    const t = setTimeout(() => setN((x) => x + 1), ESPERA_DEL_PERFIL_MS);
    return () => clearTimeout(t);
  }, [si, n]);
  return n;
}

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
  // Con una ventana abierta, su marca queda (soloLaMarca; sin ventanas, null, como antes).
  const reemplazar = useCallback((busqueda: string) => {
    window.history.replaceState(soloLaMarca(window.history.state), "", busqueda ? `${pathname}?${busqueda}` : pathname);
  }, [pathname]);
  // Cambiar el mes o el filtro: reemplaza la búsqueda, como antes (no llena el historial).
  const irA = useCallback((cambios: { mes?: string | null; a?: Filtro; b?: Filtro | null }) => {
    reemplazar(nuevaBusqueda(window.location.search, cambios));
  }, [reemplazar]);
  // Cambiar de herramienta es un paso del historial. A otra ruta, con el router; a la misma (Valentina estando en
  // Clientes), con la historia del navegador (por lo de arriba).
  // Desde una ventana abierta (registrar → «Ver en Acciones»), el paso de la ventana se reemplaza: si no, quedaba un
  // paso muerto en el historial y «atrás» no hacía nada la primera vez.
  // Las herramientas vuelven (28/12/2026, segunda vuelta): ir a una herramienta es ir a su ruta (linkA; una que salió
  // de la pantalla lleva a la más cercana). Con un ancla, la página que llega la lleva a la vista (useAncla) y, si es un
  // desplegable, lo abre.
  const [abiertos, setAbiertos] = useState<Set<string>>(() => new Set());
  const irAHerramienta = useCallback((h: Herramienta, x: { cambios?: { mes?: string | null; a?: Filtro }; ancla?: string | null } = {}) => {
    const ancla = x.ancla ?? null;
    const destino = linkA(h, nuevaBusqueda(window.location.search, x.cambios ?? {}), ancla);
    const desdeUnaVentana = ventanasDelHistorial(window.history.state).length > 0;
    if (destino.split(/[?#]/)[0] !== window.location.pathname) {
      if (desdeUnaVentana) router.replace(destino, { scroll: false });
      else router.push(destino, { scroll: false });
      return;
    }
    if (desdeUnaVentana) window.history.replaceState(null, "", destino);
    else window.history.pushState(null, "", destino);
    if (ancla) setTimeout(() => {
      if (document.getElementById(ancla)?.tagName === "DETAILS") {
        setAbiertos((antes) => (antes.has(ancla) ? antes : new Set(antes).add(ancla)));
        setTimeout(() => llevarA(ancla), 80);
      } else llevarA(ancla);
    }, 80);
  }, [router, setAbiertos]);

  // Lo que el link trae y no existe (quintil=9, canal=telefono): se saca del link y se dice en la fila del filtro.
  // Se guarda al leerlo (durante el render, el patrón de React para lo que sale de la URL) y el efecto limpia el link
  // con history.replaceState (Next lo sincroniza con useSearchParams).
  const [ignorados, setIgnorados] = useState<string[]>([]);
  const textoIgnorados = [...ignoradosDelLink(params), ...ignoradosDelLink(params, "vs_")].join(" ");
  if (textoIgnorados && ignorados.join(" ") !== textoIgnorados) setIgnorados(textoIgnorados.split(" "));
  useEffect(() => {
    if (!textoIgnorados) return;
    const busqueda = nuevaBusqueda(window.location.search, {});
    window.history.replaceState(soloLaMarca(window.history.state), "", busqueda ? `${pathname}?${busqueda}` : pathname);
  }, [textoIgnorados, pathname]);
  const setMes = useCallback((m: string | null) => irA({ mes: m }), [irA]);
  const setFiltro = useCallback((f: Filtro) => { setIgnorados([]); irA({ a: f }); }, [irA]);
  const sacarFiltro = useCallback(() => setFiltro(SIN_FILTRO), [setFiltro]);
  // El grupo B elegido queda para la próxima vez que se abra «Comparar», se cierre como se cierre.
  const bRecordado = useRef<Filtro | null>(null);
  const cambiarB = useCallback((f: Filtro) => { bRecordado.current = f; irA({ b: f }); }, [irA]);
  const volverB = useCallback(() => { bRecordado.current = null; irA({ b: null }); }, [irA]);

  // «Comparar» en la URL: abrirla es un paso del historial («atrás» la cierra y el link se comparte abierto). Al
  // cerrarla con la X o Escape, si la abrimos nosotros, se vuelve ese paso, igual que con «atrás» (antes la X volvía a
  // poner en el link lo de adentro y «atrás» no: el informe quedaba distinto según cómo se cerrara); si llegó por un
  // link, se saca con replace.
  const laAbrimos = useRef(false);
  const abrirComparar = useCallback(() => {
    if (comparaAbierto(new URLSearchParams(window.location.search))) return;
    laAbrimos.current = true;
    window.history.pushState(null, "", `${pathname}?${busquedaAlAbrirComparar(window.location.search, bRecordado.current)}`);
  }, [pathname]);
  const cerrarComparar = useCallback(() => {
    if (laAbrimos.current) {
      laAbrimos.current = false;
      window.history.back();
    } else {
      reemplazar(conComparar(window.location.search, false));
    }
  }, [reemplazar]);
  useEffect(() => { if (!comparar) laAbrimos.current = false; }, [comparar]);
  // «Comparar Ecommerce contra Salón» cambia A solo en la comparación (el filtro del informe no se toca); al cerrar la
  // ventana, A vuelve a ser el filtro.
  const [aDeLaComparacion, setADeLaComparacion] = useState<Filtro | null>(null);
  if (!comparar && aDeLaComparacion) setADeLaComparacion(null);
  const compararCanales = useCallback(() => {
    setADeLaComparacion({ ...SIN_FILTRO, canal: "ecommerce" });
    bRecordado.current = null;
    irA({ b: null });
  }, [irA]);
  const volverAlFiltroEnComparar = useCallback(() => setADeLaComparacion(null), []);

  // ── Lo que se pide al entrar, como antes: el tablero, el informe del mes, el perfil y las acciones ──────────────
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [errorTablero, setErrorTablero] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [ok, setOk] = useState<{ clave: string; g: Gestion; version: number } | null>(null);
  const [fallo, setFallo] = useState<{ clave: string; texto: string; sinDatos: boolean; delFiltro: boolean; status: number | null } | null>(null);
  const [acciones, setAcciones] = useState<{ datos: AccionesVip | null; error: string | null }>({ datos: null, error: null });
  const [versionAcciones, setVersionAcciones] = useState(0);
  const recargarAcciones = useCallback(() => setVersionAcciones((v) => v + 1), []);
  const [perfil, setPerfil] = useState<Perfil | null>(null);
  const hayCanalDelMes = perfil?.hayCanal ?? true;
  const aComparar = aDeLaComparacion ?? filtro;
  const filtroB = useMemo(
    () => (textoB !== null ? leerFiltro(new URLSearchParams(textoB)) : grupoBPorDefecto(aComparar, hayCanalDelMes)),
    [textoB, aComparar, hayCanalDelMes]);

  // Después de una carga, el tablero de antes dice el mes anterior hasta que llega el nuevo (`tableroAlDia`).
  const [tableroAlDia, setTableroAlDia] = useState(true);
  const traer = useCallback(() => {
    clientesVipApi.tablero()
      .then(({ data }) => { setTablero(data); setErrorTablero(null); })
      .catch((e) => setErrorTablero(extractErrorDetail(e, "No se pudo traer el tablero.")))
      .finally(() => setTableroAlDia(true));
  }, []);
  // Lo que sigue a una carga: el trabajo aparte (se mira hasta que termina; ver más abajo).
  const [trabajo, setTrabajo] = useState<{ vuelta: number; porUnaCarga: boolean } | null>(null);
  const mirarDespuesDeUnaCarga = useCallback(() => setTrabajo((antes) => ({ vuelta: (antes?.vuelta ?? 0) + 1, porUnaCarga: true })), []);
  const mirarElTrabajo = useCallback(() => setTrabajo((antes) => antes ?? { vuelta: 1, porUnaCarga: false }), []);
  const despuesDeCargar = useCallback(() => {
    setTableroAlDia(false); traer(); setVersion((v) => v + 1); mirarDespuesDeUnaCarga();
  }, [traer, mirarDespuesDeUnaCarga]);
  useEffect(() => { if (ve) traer(); }, [ve, traer]);

  // Mientras el perfil del mes se arma (409) o el sexo y la edad recién cargados se rearman, el informe con filtro y el
  // perfil se vuelven a pedir solos.
  const [vueltaPersona, setVueltaPersona] = useState(0);
  const pedidoPerfil = `${mes ?? ""}|${version}.${vueltaPersona}|${claveA}`;
  const falloAlDia = fallo && fallo.clave === claveDelInforme(mes, version, claveA) ? fallo : null;
  const perfilAlDia = perfil && perfil.pedido === pedidoPerfil ? perfil : null;
  const rearmando = personaRearmandose(perfilAlDia?.datos);
  const vueltaDelInforme = useVolverAPedir(ve && hayQueVolverAPedir(falloAlDia, false));
  const vueltaDelPerfil = useVolverAPedir(ve && (hayQueVolverAPedir(null, !!perfilAlDia?.espera) || rearmando));
  // Cuando el perfil deja de decir «rearmando» (ya trae el sexo y la edad), lo que dependía de eso se vuelve a pedir.
  const estabaRearmando = useRef(false);
  useEffect(() => {
    if (estabaRearmando.current && !rearmando && perfilAlDia?.datos) setVueltaPersona((n) => n + 1);
    if (perfilAlDia?.datos || perfilAlDia?.error) estabaRearmando.current = rearmando;
  }, [rearmando, perfilAlDia]);

  // Cada pedido sale un instante después (setTimeout 0): si en el mismo paso la dirección cambia otra vez, el del medio
  // no sale. Pasa al cerrar con «atrás» la hoja del filtro después de cambiarlo: Next dibuja un momento la dirección de
  // antes y, sin esto, se pedían el informe, el perfil y la etapa 2 con el filtro viejo (8 pedidos de más).
  // Lo último que llegó, para no volver a pedir lo mismo (el informe y el perfil de este mismo pedido ya están).
  const yaLlego = useRef({ ok, fallo, perfil });
  useLayoutEffect(() => { yaLlego.current = { ok, fallo, perfil }; });
  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    const pedido = claveDelInforme(mes, version, claveA);
    if (yaLlego.current.ok?.clave === pedido && yaLlego.current.fallo?.clave !== pedido) return;
    const conFiltro = !esVacio(filtro);
    const pedir = setTimeout(() => clientesVipApi.gestion(mes, conFiltro ? filtro : null)
      .then(({ data }) => {
        if (!vigente) return;
        // Un servidor de antes contesta sin filtrar: no se muestra como si fuera del grupo.
        if (conFiltro && !data.filtro) {
          setFallo({ clave: pedido, texto: t("clientesVip.filtro.servidorViejo"), sinDatos: false, delFiltro: true, status: null });
          return;
        }
        setOk({ clave: pedido, g: data, version });
        setFallo(null);
      })
      .catch((e) => {
        if (!vigente) return;
        const status = (e as { response?: { status?: number } } | null)?.response?.status;
        const sinDatos = !mes && !conFiltro && status === 404;
        setFallo({ clave: pedido, texto: extractErrorDetail(e, "No se pudo armar el informe del mes."), sinDatos,
                   delFiltro: conFiltro && (status === 400 || status === 409), status: status ?? null });
      }), 0);
    return () => { vigente = false; clearTimeout(pedir); };
    // `t` cambia con el idioma; el texto del servidor viejo se arma en el momento.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, mes, version, claveA, filtro, vueltaDelInforme]);

  // El perfil del mes (y del filtro). Si el filtro tiene un valor que ese mes no existe (400), las sucursales para
  // elegir otra salen del perfil sin filtro.
  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    const pedido = pedidoPerfil;
    const llego = yaLlego.current.perfil;
    if (llego?.pedido === pedido && !llego.error && !personaRearmandose(llego.datos)) return;
    const conFiltro = !esVacio(filtro);
    const pedir = setTimeout(() => clientesVipApi.perfil(mes, conFiltro ? filtro : null)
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
      }), 0);
    return () => { vigente = false; clearTimeout(pedir); };
    // El filtro entra por su clave (va en `pedidoPerfil`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ve, pedidoPerfil, vueltaDelPerfil]);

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

  // ── Los desplegables (quedan abiertos al ir y volver; el estado, arriba, junto a irAHerramienta) ─────────────
  const cambiarAbierto = useCallback((id: string) => (abierto: boolean) => {
    setAbiertos((antes) => {
      const n = new Set(antes);
      if (abierto) n.add(id); else n.delete(id);
      return n;
    });
  }, [setAbiertos]);
  const abrir = useCallback((id: string) => {
    setAbiertos((antes) => (antes.has(id) ? antes : new Set(antes).add(id)));
    setTimeout(() => llevarA(id), 80);
  }, [setAbiertos]);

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
  const mesExp = mesDeLaExplicacion({
    mes, tablero: tablero?.ultimo_mes ?? null, tableroAlDia, informe: ok?.g.ultimo_mes ?? null, informeAlDia: ok?.version === version,
  });
  const exp = useExplicacion(ve ? mesExp : null, version, hay ? filtro : null, usaExp);

  // ── La etapa 6: cada herramienta pide lo suyo al abrirse (useEtapa6) ─────────────────────────────────────────
  const alCargar = useCallback((tipo: TipoDeArchivo | "regla") => {
    if (tipo === "persona") setVueltaPersona((n) => n + 1);
  }, []);
  const e6 = useEtapa6({ ve, herramienta, mes, version, filtro, claveA, hay, t, vueltaPersona, alCargar });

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
  const [cargando, setCargando] = useState<false | ModoDeCarga>(false);
  const [componiendo, setComponiendo] = useState<GrupoParaComponer | null>(null);
  const [viendoPeso, setViendoPeso] = useState(false);
  const [editandoRegla, setEditandoRegla] = useState(false);
  const [reglaOcupada, setReglaOcupada] = useState(false);
  const [bajandoExcel, setBajandoExcel] = useState(false);
  const [hojaDelFiltro, setHojaDelFiltro] = useState(false);
  const [hojaHerramientas, setHojaHerramientas] = useState(false);
  const [cargaOcupada, setCargaOcupada] = useState(false);
  const [excelOcupado, setExcelOcupado] = useState(false);
  const [registroOcupado, setRegistroOcupado] = useState(false);
  const [intentos, setIntentos] = useState<Readonly<Record<string, number>>>({});
  const abrirCarga = useCallback((modo: ModoDeCarga = "mes") => setCargando(modo), []);
  const [contraMargen, setContraMargen] = useState<ContraDelMargen>("anio_anterior");
  const [ventanaMargen, setVentanaMargen] = useState(false);
  const [ventanaCierre, setVentanaCierre] = useState(false);
  const [categoriaAbierta, setCategoriaAbierta] = useState<string | null>(null);
  const [anulando, setAnulando] = useState<CargaExterna | null>(null);
  // La ficha, registrar, el Excel y las hojas se cierran si cambia la herramienta; la carga no (sigue subiendo). Se
  // mira al dibujar (el patrón de React para lo que sale de la URL).
  const [rutaDeLasVentanas, setRutaDeLasVentanas] = useState(pathname);
  if (rutaDeLasVentanas !== pathname) {
    setRutaDeLasVentanas(pathname);
    setFicha(null);
    setRegistrando(null);
    setBajandoExcel(false);
    setHojaDelFiltro(false);
    setHojaHerramientas(false);
    setVentanaMargen(false);
    setVentanaCierre(false);
    setCategoriaAbierta(null);
    setAnulando(null);
    setComponiendo(null);
    setViendoPeso(false);
    if (!reglaOcupada) setEditandoRegla(false);
  }
  const busquedaDeAhora = params.toString();
  useVentanasEnElHistorial({
    abiertas: {
      ficha: ficha !== null, registrar: !!registrando, cargar: !!cargando, excel: bajandoExcel, filtro: hojaDelFiltro,
      herramientas: hojaHerramientas, margen: ventanaMargen, cierre: ventanaCierre, categoria: categoriaAbierta !== null,
      anular: anulando !== null, composicion: !!componiendo, peso: viendoPeso, regla: editandoRegla,
    },
    cerrar: {
      ficha: () => setFicha(null), registrar: () => setRegistrando(null), cargar: () => setCargando(false),
      excel: () => setBajandoExcel(false), filtro: () => setHojaDelFiltro(false), herramientas: () => setHojaHerramientas(false),
      margen: () => setVentanaMargen(false), cierre: () => setVentanaCierre(false), categoria: () => setCategoriaAbierta(null),
      anular: () => setAnulando(null),
      composicion: () => setComponiendo(null), peso: () => setViendoPeso(false), regla: () => setEditandoRegla(false),
    },
    trabajando: new Set([...(cargaOcupada ? ["cargar"] : []), ...(excelOcupado ? ["excel"] : []), ...(registroOcupado ? ["registrar"] : []),
                         ...(reglaOcupada ? ["regla"] : [])]),
    url: busquedaDeAhora ? `${pathname}?${busquedaDeAhora}` : pathname,
    avisar: (n) => setIntentos((x) => ({ ...x, [n]: (x[n] ?? 0) + 1 })),
  });

  // ── La etapa 5: lo guardado por la clave de cada pedido ──────────────────────────────────────────────────────
  const [e5, setE5] = useState<ReadonlyMap<string, RespuestaE5>>(() => new Map());
  const guardarE5 = useCallback((clave: string, r: RespuestaE5) => setE5((antes) => guardarRespuesta(antes, clave, r, MAX_E5)), []);
  const borrarE5 = useCallback((clave: string) => setE5((antes) => {
    if (!antes.has(clave)) return antes;
    const n = new Map(antes);
    n.delete(clave);
    return n;
  }), []);
  // Los pedidos que ya salieron (un Set estable: no se dibuja con él, solo se mira al pedir).
  const [enCursoE5] = useState(() => new Set<string>());
  const [versionExterno, setVersionExterno] = useState(0);
  const despuesDeExterno = useCallback((tipo?: string) => {
    setVersionExterno((v) => v + 1);
    // El costo rearma los bloques del margen en el trabajo aparte: se lo mira hasta que termina.
    if (!tipo || tipo.startsWith("costos")) mirarDespuesDeUnaCarga();
  }, [mirarDespuesDeUnaCarga]);
  // El trabajo aparte: se mira su estado hasta que termina (pasoDelTrabajo) y entonces sube la vuelta de la etapa 5.
  const [versionTrabajo, setVersionTrabajo] = useState(0);
  const [trabajoE5, setTrabajoE5] = useState(false);
  useEffect(() => {
    if (!trabajo || !ve) return;
    let vigente = true;
    let espera: ReturnType<typeof setTimeout> | undefined;
    let miradas = 0;
    let vioCorriendo = false;
    const mirar = () => {
      clientesVipApi.explicacionEstado()
        .then(({ data }) => {
          if (!vigente) return;
          miradas++;
          const r = pasoDelTrabajo({ estado: data.estado, corrida: data.corrida, vioCorriendo, miradas, porUnaCarga: trabajo.porUnaCarga });
          vioCorriendo = vioCorriendo || r.corriendo;
          if (r.paso === "seguir") {
            setTrabajoE5(trabajo.porUnaCarga || r.corriendo);
            espera = setTimeout(mirar, ESPERA_DEL_TRABAJO_MS);
            return;
          }
          setTrabajoE5(false);
          setTrabajo(null);
          if (r.paso === "listo") setVersionTrabajo((v) => v + 1);
        })
        .catch(() => { if (vigente) espera = setTimeout(mirar, ESPERA_DEL_TRABAJO_MS); });
    };
    espera = setTimeout(mirar, trabajo.porUnaCarga ? 2_000 : 0);
    return () => { vigente = false; if (espera) clearTimeout(espera); };
  }, [trabajo, ve]);
  const vueltaE5 = `${version}.${versionExterno}.${versionTrabajo}`;

  const deValentina = useCallback((f: FiltroDeValentina) => {
    setListaEstado((antes) => ({ ...antes, buscar: f.buscar, orden: f.orden, alerta: null }));
    setIgnorados([]);
    irAHerramienta("clientes", { cambios: { mes: f.mes ?? null, a: filtroDeValentina(f) }, ancla: "lista" });
  }, [irAHerramienta]);

  // Las alertas (30/12/2026): donde se muestran sus totales y donde la lista las usa.
  const alertas = useAlertas({ activo: ve && (herramienta === "resumen" || herramienta === "que-hacer" || herramienta === "clientes" || herramienta === "acciones"), mes, version, filtro, claveA, hay });
  const verAlerta = useCallback((que: string | null) => {
    setListaEstado((antes) => ({ ...antes, buscar: "", orden: "alerta", alerta: que }));
    irAHerramienta("clientes", { ancla: "lista" });
  }, [irAHerramienta]);

  // ── Lo derivado: el mismo código que la página de antes ────────────────────────────────────────────────────
  const { g, alDia: viendo, error: errorGestion } =
    informeAMostrar(claveDelInforme(mes, version, claveA), ok, fallo, tablero ? tablero.ultimo_mes : undefined);
  const errorDelFiltroGestion = !!errorGestion && !!fallo?.delFiltro;
  const valorQueNoExiste = errorDelFiltroGestion && fallo?.status === 400;
  const falta = faltaElInforme({ error: !!errorGestion, delFiltro: errorDelFiltroGestion, status: falloAlDia?.status ?? null });
  const reintentaSolo = hayQueVolverAPedir(falloAlDia, false);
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

  // El sexo y la edad del filtro: se pueden usar si el perfil los trae; mientras dice «Acá va», apagados con ese texto.
  // Si el link ya los trae, quedan para poder sacarlos.
  const repartoSexo = perfil?.datos?.perfil.sexo;
  const personaDelFiltro = useMemo(() => {
    const ya = !!filtro.sexo || !!filtro.edad;
    if (repartoSexo && esAcaVa(repartoSexo)) return { habilitado: ya, motivo: textoServidor(t, repartoSexo.aca_va, repartoSexo.aca_va_clave) };
    return { habilitado: ya || !!repartoSexo, motivo: null };
  }, [repartoSexo, filtro.sexo, filtro.edad, t]);

  const valor: Vip = {
    user, ve, carga, t, idioma,
    herramienta, mes, filtro, claveA, hay, filtroB, bElegido, comparar, aComparar, aEsDeLaComparacion: !!aDeLaComparacion,
    compararCanales, volverAlFiltroEnComparar, ignorados,
    setMes, setFiltro, sacarFiltro, cambiarB, volverB, irAHerramienta, abrirComparar, cerrarComparar,
    tablero, errorTablero, g, viendo, errorGestion, errorDelFiltroGestion, valorQueNoExiste, falta, reintentaSolo, gDelFiltro,
    perfil, perfilAlDia, acciones, exp, alertas, verAlerta, delMes, version, reintentar, despuesDeCargar, recargarAcciones,
    ultimoMes, informe, prediccion, infoDelGrupo, sobre, aviso, sucursalesDelMes, textoDelFiltroActual, soloEstado,
    elegirEstado, abiertos, cambiarAbierto, abrir,
    comparaciones, guardarComparacion, lista, setLista, paginas, guardarPagina,
    ficha, setFicha, registrando, setRegistrando, cargando, setCargando, bajandoExcel, setBajandoExcel,
    hojaDelFiltro, setHojaDelFiltro, hojaHerramientas, setHojaHerramientas, cargaOcupada, setCargaOcupada,
    excelOcupado, setExcelOcupado, registroOcupado, setRegistroOcupado, intentos, deValentina,
    e5, vueltaE5, versionAcciones, trabajoE5, mirarElTrabajo, guardarE5, borrarE5, enCursoE5, despuesDeExterno,
    abrirCarga, contraMargen, setContraMargen,
    ventanaMargen, setVentanaMargen, ventanaCierre, setVentanaCierre, categoriaAbierta, setCategoriaAbierta, anulando, setAnulando,
    e6, componiendo, setComponiendo, viendoPeso, setViendoPeso, editandoRegla, setEditandoRegla, reglaOcupada, setReglaOcupada,
    personaDelFiltro,
  };
  return <ContextoVip.Provider value={valor}>{children}</ContextoVip.Provider>;
}
