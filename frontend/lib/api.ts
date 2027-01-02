import axios, { AxiosInstance } from "axios";
import type { Ga4FunnelResponse } from "@/types";
import type { EstadoColocacion, EstadoVisibleColocacion } from "@/lib/colocacion/estados";
import type { Columna, ComentarioDeTarjeta, DetalleEntregas, Metricas, ResumenEntrega, Tarjeta, TipoDecision, TipoPieza } from "@/lib/calendario/entregas";
import type { TipoDeTarea } from "@/lib/calendario/tipos-de-tarea";
import type { NomenclaturaDeArchivo, TablaDeNomenclatura } from "@/lib/calendario/nomenclatura";
import type { ObservacionIA, RevisionIA } from "@/lib/calendario/revision-ia";
import type { HistorialDeArchivo } from "@/lib/calendario/veredictos";
import type { MiAgenda } from "@/lib/calendario/mi-agenda";
import type { ControlPrevio } from "@/lib/calendario/control-previo";
import type {
  AccionDelCalendario, Filtro, FocoComercial, MiCompetencia, OpcionesDeMiCompetencia, Orden, OrdenDeProductos, PerfilComercial,
  PreciosDeLaSeccion, ProductosDeLaSeccion, PuestaEnCurso, UltimaPuestaAlDia,
} from "@/lib/mi-competencia";
import { esperaDeEntrega, pesoDelFormulario } from "@/lib/calendario/zip";
// Al vencer la sesión, el login vuelve a donde se estaba (H-040, 25/11/2026).
import { loginVolviendoA } from "@/lib/volver";
import type { Adjunto } from "@/lib/calendario/adjuntos";
import type { ListaDeProductos } from "@/lib/calendario/productos";
import type { EstadoDeLoAprobado } from "@/lib/calendario/aprobados";
import type { Mencionable } from "@/lib/calendario/menciones";
import type {
  ClienteVip, LoQueVeValentina, MesDeCliente as MesDeClienteVip, NotaDeMemoria, PerfilDelCliente as PerfilDelClienteVip,
  SegmentoResumen as SegmentoVip, Tablero as TableroVip,
  ComposicionDelGrupoVip, EstadoEtapa6Vip, OtraCargaVip, PesoEnLaTiendaVip, ReglaDeSeleccionVip, SeleccionVip,
  LoyaltyVip, MarcaPropiaVip, SalesforceVip, PersonaDeLaFichaVip, LoyaltyDeLaFichaVip, SalesforceDeLaFichaVip,
  PromoDelClienteVip, PromoDelMesVip,
} from "@/lib/clientes-vip/tipos";
import type {
  FilaDia as FilaDiaVip, FilaDiaCanal as FilaDiaCanalVip, FilaDiaCategoria as FilaDiaCategoriaVip, FilaResumen as FilaResumenVip,
  TotalDelMes as TotalDelMesVip,
} from "@/lib/clientes-vip/resumen";
import type {
  ClienteEtapa5Vip, DiasVip, EscenariosVip, EstadosVip, ExternosVip, GrupoChico as GrupoChicoVip, MargenVip,
  OfertasVip, OportunidadCategoriaVip, OportunidadesVip,
} from "@/lib/clientes-vip/etapa5";
import type { ParteDetalle } from "@/lib/clientes-vip/detalle";
import type { ElMesVip } from "@/lib/clientes-vip/el-mes";
import type { CruceVip } from "@/lib/clientes-vip/cruce";
import type { AlertasDelCliente as AlertasDelClienteVip, AlertasVip } from "@/lib/clientes-vip/alertas";
import type { Gestion as GestionVip } from "@/lib/clientes-vip/gestion";
import {
  aParametros as parametrosDelFiltroVip, type ComparacionDeGrupos as ComparacionVip, type Filtro as FiltroVip,
  type InfoDelFiltro as InfoDelFiltroVip, type PerfilVip,
} from "@/lib/clientes-vip/filtro";
import type {
  Articulos as ArticulosVip, DondeProductos as DondeProductosVip, EstadoDeLaExplicacion as EstadoExplicacionVip,
  Explicacion as ExplicacionVip, ExplicacionEnCamino as ExplicacionEnCaminoVip,
} from "@/lib/clientes-vip/explicacion";
import type {
  AccionDelCliente as AccionDelClienteVip, AccionNueva as AccionNuevaVip, AccionesVip, CanalDeAccion as CanalDeAccionVip,
  PreviaDeAccion as PreviaDeAccionVip,
} from "@/lib/clientes-vip/acciones";
import type {
  ArchivoPackaging, CampoConArchivos, EntregaPackaging, FichaPackaging, ManualDeMarcaPackaging, ManualesPackaging,
  SolicitudPackaging, SolicitudPackagingInput, TipoManualPackaging, UsuarioAsignablePackaging,
} from "@/lib/packaging";
import type { SurtidoEnLaZona, Zona } from "@/lib/precios/canasta";
import type { PaginaDeRelaciones, PedidoDePagina } from "@/lib/precios/paginas";
import { pedidoDeGemelos } from "@/lib/precios/relacionados";
import type {
  CambioDeSugerencia, EstadoSugerencia, MisSugerencias, NuevaSugerencia, Sugerencia, TodasLasSugerencias,
} from "@/lib/sugerencias";
import type { BandejaDeMiniFer, ItemDeMiniFer, RecuerdoDeMiniFer } from "@/lib/miniFer";

/** Lo que viaja al comentar en una tarjeta (01/12/2026: responder y mencionar). */
type DatosDeComentario = { id: string; texto: string; respuestaA?: string | null; menciones?: number[] };

const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

// ── Token storage ─────────────────────────────────────────────────────────────
// On mobile browsers (especially Safari iOS) cross-site httpOnly cookies are
// blocked by ITP / Private Browsing even when SameSite=None; Secure is set.
// We store the access token in localStorage as fallback so auth works on all
// platforms. The backend accepts both cookie AND Authorization header.
const TOKEN_KEY = "mktg_at";
// La de renovación, por lo mismo. Sin ella, en Safari (y en el iPhone) la
// sesión se cortaba a los 30 minutos: la cookie de renovación es de otro sitio
// (la API no está en el dominio del front), Safari no la manda, /auth/refresh
// fallaba y te echaba al login, perdiendo lo que estabas editando. El backend
// ya la aceptaba en el cuerpo del pedido.
const REFRESH_KEY = "mktg_rt";

/** Guarda lo que devuelve el login, la renovación o el cambio de contraseña. */
function guardarSesion(datos: { access_token?: string; refresh_token?: string } | undefined): void {
  if (typeof window === "undefined" || !datos) return;
  if (datos.access_token) localStorage.setItem(TOKEN_KEY, datos.access_token);
  if (datos.refresh_token) localStorage.setItem(REFRESH_KEY, datos.refresh_token);
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function clearAccessToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

/**
 * Una sola renovación en viaje: si vencen a la vez la pregunta del calendario,
 * la campanita y un guardado, los tres esperan la misma en vez de pedir tres.
 * Devuelve el token nuevo (o null si el backend lo puso solo en la cookie).
 */
let renovando: Promise<string | null> | null = null;
function renovarSesion(): Promise<string | null> {
  if (!renovando) {
    const guardado = typeof window !== "undefined" ? localStorage.getItem(REFRESH_KEY) : null;
    renovando = axios
      .post(`${BASE_URL}/auth/refresh`, guardado ? { refresh_token: guardado } : {}, { withCredentials: true })
      .then((res) => {
        guardarSesion(res.data);
        return (res.data?.access_token as string | undefined) ?? null;
      })
      .finally(() => { renovando = null; });
  }
  return renovando;
}

/**
 * Renueva la sesión ya si el token guardado vence en menos de `margen`
 * segundos (o ya venció). Para lo que sale con keepalive al cerrar la pestaña
 * (Mi pedido, H-208): ese pedido no puede renovar ni reintentar, y con el
 * token vencido el último cambio se perdía. Se llama al escribir, así cuando
 * la persona se va el token ya es nuevo. Si no hay token o no se lee, nada.
 */
export function renovarSiVencePronto(margen = 120): void {
  const parte = getAccessToken()?.split(".")[1];
  if (!parte) return;
  let exp: unknown;
  try {
    exp = JSON.parse(atob(parte.replace(/-/g, "+").replace(/_/g, "/"))).exp;
  } catch {
    return;
  }
  if (typeof exp === "number" && exp - Date.now() / 1000 < margen) {
    // Si no se puede renovar, el próximo guardado común lo resuelve como siempre.
    renovarSesion().catch(() => undefined);
  }
}

// El backend exige este header en cualquier request que escriba/borre datos
// (POST/PUT/PATCH/DELETE) — una cookie sola puede viajar en un request
// cross-site forjado por otro sitio (CSRF), pero nadie fuera de nuestro
// propio origen puede leer este token de localStorage para forjar el header.
// Los fetch() crudos de este archivo (streaming) no pasan por el interceptor
// de axios, así que necesitan agregarlo a mano.
function authHeader(): Record<string, string> {
  const token = getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

/**
 * Un fetch() crudo a la API con la sesión: para lo que llega con streaming
 * (axios no lo lee de a pedazos). Lleva el token y, si vuelve 401, renueva la
 * sesión (la misma renovación que el resto, una sola a la vez) y reintenta. Si
 * la renovación dice que no (401/403), se cierra la sesión y se va al login,
 * que vuelve acá. Es lo que hacía buscarVivoStream de precios.
 */
export async function fetchConSesion(ruta: string, init: RequestInit = {}): Promise<Response> {
  const hacer = () => fetch(`${BASE_URL}${ruta}`, {
    ...init,
    headers: { ...((init.headers as Record<string, string> | undefined) ?? {}), ...authHeader() },
    credentials: "include",
  });
  let respuesta = await hacer();
  if (respuesta.status === 401) {
    try {
      await renovarSesion();
      respuesta = await hacer();
    } catch (errorAlRenovar) {
      const estado = (errorAlRenovar as { response?: { status?: number } })?.response?.status;
      if (estado === 401 || estado === 403) {
        clearAccessToken();
        if (typeof window !== "undefined") window.location.href = loginVolviendoA(window.location.pathname + window.location.search);
      }
    }
  }
  return respuesta;
}

// ── Axios instance ────────────────────────────────────────────────────────────
export const api: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  headers: { "Content-Type": "application/json" },
  withCredentials: true, // still send cookies when the browser supports them
});

// Request interceptor: attach token as Authorization header (fallback for mobile)
api.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token && !config.headers["Authorization"]) {
    config.headers["Authorization"] = `Bearer ${token}`;
  }
  return config;
});

// Endpoints donde un 401 significa "credenciales inválidas", no "sesión
// vencida" -- nunca hubo una sesión que intentar refrescar. Sin esta
// exclusión, un login con contraseña incorrecta disparaba además un
// /auth/refresh (que también falla, no hay nada que refrescar) y terminaba
// en window.location.href = "/login" -- una recarga completa de la página
// que tira el toast de error antes de que el usuario llegue a verlo.
const _NO_REFRESH_RETRY = ["/auth/login", "/auth/register", "/auth/forgot-password", "/auth/reset-password"];

const _PROBLEMA_POR_TIPO: Record<string, string> = {
  missing: "falta completarlo",
  string_too_short: "es demasiado corto",
  too_short: "es demasiado corto",
  string_too_long: "es demasiado largo",
  too_long: "es demasiado largo",
};

/** Un error de validación de FastAPI (422) como una frase para la persona. */
export function textoDeErroresDeValidacion(errores: { loc?: unknown[]; msg?: string; type?: string }[]): string {
  const partes = errores.map((e) => {
    const campo = [...(e.loc ?? [])].reverse().find((x) => typeof x === "string" && x !== "body") as string | undefined;
    const msg = String(e.msg ?? "").replace(/^Value error,\s*/, "");
    // Los validadores propios del backend ya escriben para la persona, en
    // castellano ("La contraseña necesita: ..."): van tal cual.
    if (e.type === "value_error" && !/email/i.test(msg)) return msg;
    const problema = _PROBLEMA_POR_TIPO[e.type ?? ""] ?? (/email/i.test(msg) ? "no es un email válido" : msg);
    return campo ? `${campo}: ${problema}` : problema;
  });
  return partes.length === 1 ? partes[0] : `Revisá los datos: ${partes.join(". ")}`;
}

// Response interceptor: auto-refresh on 401
api.interceptors.response.use(
  (res) => res,
  async (error) => {
    // FastAPI contesta los datos mal formados (422) con una LISTA de errores en
    // `detail`, no con un texto. Casi todas las pantallas hacen
    // toast.error(err.response.data.detail): con una lista React se cae entero
    // ("This page couldn't load", visto el 15/11/2026 editando un usuario). Se
    // convierte en texto acá, una sola vez para toda la app.
    const datos = error.response?.data;
    if (
      datos && Array.isArray(datos.detail) &&
      datos.detail.every((d: unknown) => d && typeof d === "object" && "msg" in (d as object))
    ) {
      datos.detail = textoDeErroresDeValidacion(datos.detail);
    }
    const original = error.config;
    const isAuthEndpoint = _NO_REFRESH_RETRY.some((p) => original?.url?.includes(p));
    if (error.response?.status === 401 && !original._retry && !isAuthEndpoint) {
      original._retry = true;
      // Salió con un token que ya se renovó mientras viajaba (otro pedido
      // vencido llegó antes y renovó): se reintenta con el actual, sin pedir
      // otra renovación.
      const actual = getAccessToken();
      const usado = String(original.headers?.["Authorization"] ?? "");
      if (actual && usado && usado !== `Bearer ${actual}`) {
        original.headers["Authorization"] = `Bearer ${actual}`;
        return api(original);
      }
      try {
        const newToken = await renovarSesion();
        if (newToken) {
          // `original` ya trae el header Authorization con el token VIEJO,
          // puesto por el request interceptor en el intento original — ese
          // interceptor solo lo agrega si todavía no está seteado, así que
          // sin esta línea el reintento reenvía el mismo token vencido,
          // pega otro 401 (ahora sin reintentar de nuevo, por _retry) y el
          // error termina en pantalla como si el refresh nunca hubiera
          // pasado. Pisarlo acá a mano asegura que el reintento use el
          // token nuevo.
          original.headers["Authorization"] = `Bearer ${newToken}`;
        }
        return api(original);
      } catch (errorAlRenovar) {
        // Solo un "no" del servidor cierra la sesión. Si la renovación no
        // llegó (sin conexión, el servidor reiniciándose), echar al login
        // tiraba lo que se estaba editando: se devuelve ese error, que el
        // calendario trata como "sin conexión" y deja el cambio pendiente.
        const estado = (errorAlRenovar as { response?: { status?: number } })?.response?.status;
        if (estado !== 401 && estado !== 403) return Promise.reject(errorAlRenovar);
        clearAccessToken();
        if (typeof window !== "undefined") window.location.href = loginVolviendoA(window.location.pathname + window.location.search);
      }
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  login: async (email: string, password: string) => {
    const res = await api.post("/auth/login", { email, password });
    // Los tokens del cuerpo: andan aunque el navegador bloquee las cookies (Safari, celular).
    guardarSesion(res.data);
    return res;
  },
  register: (email: string, full_name: string, password: string) =>
    api.post("/auth/register", { email, full_name, password }),
  me: () => api.get("/auth/me"),
  logout: async () => {
    // El pase de renovar va en el cuerpo: con él la API sabe de quién es la
    // sesión aunque el pase corto ya haya vencido, y la cierra en el servidor.
    const guardado = typeof window !== "undefined" ? localStorage.getItem(REFRESH_KEY) : null;
    clearAccessToken();
    return api.post("/auth/logout", guardado ? { refresh_token: guardado } : {});
  },
  forgotPassword: (email: string) => api.post("/auth/forgot-password", { email }),
  /** Lo que cada uno elige para sí: hoy, si quiere los avisos por mail. */
  preferencias: (datos: { avisosPorMail: boolean }) =>
    api.patch<{ avisosPorMail: boolean }>("/auth/me/preferencias", datos),
  /** Corregir el nombre propio desde Mi perfil (H-104). Una sucursal no puede. */
  cambiarNombre: (full_name: string) =>
    api.patch<{ full_name: string }>("/auth/me/nombre", { full_name }),
  resetPassword: (token: string, new_password: string) =>
    api.post("/auth/reset-password", { token, new_password }),
  changePassword: async (current_password: string, new_password: string) => {
    const res = await api.post("/auth/change-password", { current_password, new_password });
    // El backend invalida el token viejo al cambiar la contraseña (por
    // seguridad) y emite uno nuevo en la misma respuesta — sin guardarlo acá,
    // la siguiente request se cae con 401 y el interceptor manda a /login,
    // como si cambiar la contraseña te hubiera desconectado.
    guardarSesion(res.data);
    return res;
  },
};

export const metricsApi = {
  sync: (platform: string, date_from: string, date_to: string) =>
    api.post("/metrics/sync", { platform, date_from, date_to }),
  getMetrics: (date_from: string, date_to: string, platforms?: string) =>
    api.get("/metrics/", { params: { date_from, date_to, platforms } }),
  getSummary: (date_from: string, date_to: string) =>
    api.get("/metrics/summary", { params: { date_from, date_to } }),
  getAutoSyncStatus: () =>
    api.get<{
      last_run: string | null;
      next_run: string | null;
      interval_hours: number;
      active: boolean;
    }>("/metrics/auto-sync/status"),
  getGa4Funnel: (date_from: string, date_to: string) =>
    api.get<Ga4FunnelResponse>("/metrics/ga4-funnel", { params: { date_from, date_to } }),
  getSpendByObjective: (date_from: string, date_to: string) =>
    api.get("/metrics/spend-by-objective", { params: { date_from, date_to } }),
};

export const analyticsApi = {
  streamDebate: (platforms: string[], date_from: string, date_to: string, user_prompt: string = "", signal?: AbortSignal) =>
    fetch(`${BASE_URL}/analytics/analyze/debate/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeader() },
      credentials: "include",
      signal,
      body: JSON.stringify({ platforms, date_from, date_to, analysis_type: "debate", user_prompt }),
    }),
  streamDebateTurn: (
    platforms: string[], date_from: string, date_to: string,
    history: object[], user_message: string,
    signal?: AbortSignal,
    conversation_id?: number | null,
    date_from_2?: string, date_to_2?: string,
  ) =>
    fetch(`${BASE_URL}/analytics/debate/turn`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeader() },
      credentials: "include",
      signal,
      body: JSON.stringify({
        platforms, date_from, date_to, history, user_message,
        ...(conversation_id ? { conversation_id } : {}),
        ...(date_from_2 && date_to_2 ? { date_from_2, date_to_2 } : {}),
      }),
    }),
  streamDebateVerdict: (
    platforms: string[], date_from: string, date_to: string,
    history: object[],
    signal?: AbortSignal,
    conversation_id?: number | null,
    date_from_2?: string, date_to_2?: string,
  ) =>
    fetch(`${BASE_URL}/analytics/debate/verdict`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeader() },
      credentials: "include",
      signal,
      body: JSON.stringify({
        platforms, date_from, date_to, history,
        ...(conversation_id ? { conversation_id } : {}),
        ...(date_from_2 && date_to_2 ? { date_from_2, date_to_2 } : {}),
      }),
    }),
  getHistory: () => api.get("/analytics/history"),
  getAnalysis: (id: number) => api.get(`/analytics/history/${id}`),
  getAvailablePlatforms: () => api.get("/analytics/available-platforms"),
};

export const sfmcApi = {
  getEmail: (date_from: string, date_to: string) =>
    api.post("/sfmc/email", { date_from, date_to }),
  getWhatsApp: (date_from: string, date_to: string) =>
    api.post("/sfmc/whatsapp", { date_from, date_to }),
};

export const connectionsApi = {
  list: () => api.get("/connections/"),
  create: (data: object) => api.post("/connections/", data),
  delete: (id: number, current_password: string) =>
    api.delete(`/connections/${id}`, { data: { current_password } }),
};

export const toolsApi = {
  // El CRUD de plantillas v1 (PPTX crudo) se eliminó en 08/2026 -- hay un
  // solo sistema de plantillas, ver cenefasV2Api.
  downloadExcelTemplate: (destino: string = "cenefas") =>
    api.get("/tools/cenefas/template", { params: { destino }, responseType: "blob" }),
  getBuiltinTemplates: () =>
    api.get<{ slug: string; name: string; format_name: string }[]>("/tools/cenefas/builtin-templates"),
};

// Total de tokens/costo que gastó UN agente en UNA tarea puntual (puede ser
// más de una llamada si hubo vueltas de tool-use) -- ver resumir_usage() en
// backend/app/services/ai_usage_service.py. Se muestra chico debajo de cada
// respuesta del bot en las burbujas de chat de la familia Tino.
export interface AiTaskUsage {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
}

export interface ChatMessageResponse {
  reply: string;
  usage?: AiTaskUsage;
}

export const chatApi = {
  sendMessage: (message: string, history: { role: string; content: string }[]) =>
    api.post<ChatMessageResponse>("/chat/message", { message, history }),
};

// ---------------------------------------------------------------------------
// Mini Fer, el asistente personal (30/12/2026): la página /mini-fer. Sin clave
// API: se guarda lo que escribe y contesta la rutina de la nube. Ver
// backend/app/api/routes/mini_fer.py y lib/miniFer.ts.
// ---------------------------------------------------------------------------

export const miniFerApi = {
  bandeja: () => api.get<BandejaDeMiniFer>("/mini-fer/bandeja"),
  escribir: (texto: string) => api.post<ItemDeMiniFer>("/mini-fer/mensajes", { texto }),
  cambiar: (id: number, cambio: { para?: string[]; cc?: string[]; asunto?: string; texto?: string }) =>
    api.patch<ItemDeMiniFer>(`/mini-fer/bandeja/${id}`, cambio),
  decidir: (id: number, decision: "mandar" | "borrador" | "descartar", confirmo = false) =>
    api.post<ItemDeMiniFer>(`/mini-fer/bandeja/${id}/decidir`, { decision, confirmo }),
  visto: (id: number) => api.post<ItemDeMiniFer>(`/mini-fer/bandeja/${id}/visto`),
  borrarConversacion: () => api.delete<{ borrados: number }>("/mini-fer/conversacion"),
  memoria: () => api.get<{ tipos: string[]; recuerdos: RecuerdoDeMiniFer[] }>("/mini-fer/memoria"),
  contarle: (tipo: string, texto: string) => api.post<RecuerdoDeMiniFer>("/mini-fer/memoria", { tipo, texto }),
  corregir: (id: number, cambio: { tipo?: string; texto?: string }) =>
    api.patch<RecuerdoDeMiniFer>(`/mini-fer/memoria/${id}`, cambio),
  olvidar: (id: number) => api.delete(`/mini-fer/memoria/${id}`),
  olvidarTodo: () => api.delete<{ borrados: number }>("/mini-fer/memoria"),
  // El superadmin: quién tiene Mini Fer.
  duenas: () => api.get<{ id: number; nombre: string; email: string; asignada: string | null }[]>("/mini-fer/duenas"),
  asignar: (userId: number) => api.put(`/mini-fer/duenas/${userId}`),
  sacar: (userId: number) => api.delete(`/mini-fer/duenas/${userId}`),
};

// ---------------------------------------------------------------------------
// Dictar el brief: la IA ordena un pedido dictado (o escrito) en los campos de
// su tipo de pieza. Ver backend/app/services/brief_ia.py.
// ---------------------------------------------------------------------------

export type TipoPiezaBrief = "cenefa" | "mailing" | "banner_web" | "redes" | "otro";

export interface CampoBrief {
  clave: string;
  etiqueta: string;
  /** null = no se dijo. */
  valor: string | null;
  /** Cómo se avisa que falta: "Falta la vigencia", "Faltan las medidas". */
  falta: string;
}

export interface BriefOrdenado {
  tipo: TipoPiezaBrief;
  tipoNombre: string;
  /** Título corto del pedido. */
  resumen: string;
  /** En el orden del tipo de pieza. */
  campos: CampoBrief[];
  /** Los campos vacíos, ya dichos ("Falta la vigencia"). */
  falta: string[];
  /** Lo ambiguo, como preguntas. */
  dudas: string[];
  /** Lo que se dijo y no entra en ningún campo. */
  notas: string | null;
  usage?: AiTaskUsage;
}

/** El tope del texto que se manda a ordenar: el mismo que el servidor (MAX_TEXTO). */
export const MAX_TEXTO_BRIEF = 4000;

export const iaApi = {
  ordenarBrief: (texto: string, tipo: TipoPiezaBrief) =>
    // La IA tarda unos segundos: el tope general de axios no alcanza siempre.
    api.post<BriefOrdenado>("/ia/brief/ordenar", { texto, tipo }, { timeout: 60_000 }),
};

// ---------------------------------------------------------------------------
// Cenefas v2
// ---------------------------------------------------------------------------

import type {
  CenefaFormat,
  CenefaJob,
  CenefaTemplate,
  CenefaTemplateRecord,
  CenefaComponent,
  CenefaRule,
  ComponentBounds,
  ComponentOverride,
  CenefaDestino,
  CenefaLote,
  CenefaLoteItem,
  CenefaMia,
} from "@/types/cenefas";

export const cenefasV2Api = {
  // Formatos del sistema
  // Informe de produccion: cuantas cenefas se hicieron, cuantas correctas y
  // cuanto vale. `costo` es el precio por cenefa disenada -- viaja en la
  // consulta para poder cambiarlo sin un deploy.
  getInforme: (params?: {
    desde?: string; hasta?: string; template?: string; costo?: number;
  }) => api.get<CenefaInforme>("/tools/cenefas/v2/informe", { params }),

  downloadInforme: (params?: {
    desde?: string; hasta?: string; template?: string; costo?: number;
  }) => api.get("/tools/cenefas/v2/informe/export", { params, responseType: "blob" }),

  downloadInformePdf: (params?: {
    desde?: string; hasta?: string; template?: string; costo?: number;
  }) => api.get("/tools/cenefas/v2/informe/export/pdf", { params, responseType: "blob" }),

  // Marca una corrida como revisada y correcta por una persona. La validacion
  // automatica dice si la cenefa se pudo armar, no si quedo bien.
  verificarCorrida: (jobId: string, verificado: boolean) =>
    api.patch<{ id: string; verificado: boolean; verificado_at: string | null }>(
      `/tools/cenefas/v2/informe/${jobId}/verificar`, { verificado }),

  // Lo que el modulo aprendio de como se lo usa. Nada esta activo hasta que
  // una persona lo aprueba: ver conocimiento.py.
  listarConocimiento: (params?: { estado?: string; tipo?: string }) =>
    api.get<CenefaConocimiento[]>("/tools/cenefas/v2/conocimiento", { params }),

  decidirConocimiento: (id: string, estado: string, contenido?: string) =>
    api.patch<{ id: string; estado: string; contenido: string }>(
      `/tools/cenefas/v2/conocimiento/${id}`, { estado, contenido }),

  getFormats: () => api.get<CenefaFormat[]>("/tools/cenefas/v2/formats"),

  // Las reglas de medicion, que viven en UN solo archivo del backend
  // (app/data/reglas_de_medicion.json). El preview las PIDE en vez de tener su
  // propia copia: hasta el 18/09/2026 cada numero estaba escrito a mano de los
  // dos lados y cuando uno se tocaba y el otro no, la pantalla dejaba de
  // mostrar lo que salia impreso. Ver lib/cenefas/reglasDeMedicion.ts.
  getReglasDeMedicion: () =>
    api.get<Record<string, { valor: number }>>("/tools/cenefas/v2/reglas-de-medicion"),

  // El tamano de hoja, que vive en UN solo archivo del backend
  // (app/data/formatos_de_hoja.json). Antes estaba escrito a mano en cinco
  // tablas distintas --tres de los seis formatos tenian numeros DIFERENTES
  // segun a cual se le preguntara, porque unas decian el PAPEL que sale de la
  // impresora y otras la CELDA que ocupa una cenefa adentro-- y encima el
  // preview tomaba una sexta decision al dibujar: agrandaba la hoja hasta que
  // entrara el contenido. Ver lib/cenefas/formatosDeHoja.ts.
  getFormatosDeHoja: () =>
    api.get<{
      formatos: Record<string, {
        label: string;
        papel_cm: { ancho: number; alto: number };
        celda_cm: { ancho: number; alto: number };
        slots: number;
        slot_cols?: number;
        slot_rows?: number;
        scale: number;
      }>;
      tolerancia_desborde_cm: { valor: number };
      ruido_emu_cm: { valor: number };
    }>("/tools/cenefas/v2/formatos-de-hoja"),

  // Agrupa los componentes de una plantilla multi-banda (3xA4/6xA4/A5/
  // pinchos) en bandas -- una por cenefa de la hoja. Reusa la misma lógica
  // que ya corre en generación (_detect_slot_bands), para que el editor
  // standalone pueda vincular edición entre bandas igual que ya hace
  // PreviewStep con job.slot_bands.
  detectSlotBands: (components: CenefaComponent[]) =>
    api.post<{ slot_bands: string[][] | null }>(
      "/tools/cenefas/v2/slot-bands", { components }),
  // Relleno de capacidad: cuántas "X" entra en cada cuadro segun su caja y
  // su cuerpo. Lo calcula el backend con la MISMA tabla de metricas de
  // fuente que usa el render final, para que lo que se ve en el preview sea
  // la misma cuenta que despues decide el achique al exportar.
  // Propone con que cuadro se podria relacionar cada "$" suelto. Solo
  // propone: la relacion queda declarada cuando la persona la confirma.
  detectarRelaciones: (components: CenefaComponent[]) =>
    api.post<{
      sugerencias: { desde: string; desde_nombre: string; hacia: string; hacia_nombre: string; confianza: number }[];
      ya_declaradas: { desde: string; desde_nombre: string; hacia: string; hacia_nombre: string }[];
    }>("/tools/cenefas/v2/detectar-relaciones", { components }),
  // `capacidad` es el relleno del CUADRO ENTERO, uno por componente: sigue
  // siendo lo que usan los cuadros de una sola variable, que son casi todos.
  //
  // `segmentos` viene SOLO para los cuadros de 2 o mas segmentos, y trae un
  // relleno por segmento en el mismo orden que `component.segments`. Se
  // agrego porque en "Fiesta Alemania-202608-A4" el bloque del precio es UN
  // cuadro con tres segmentos (unidadMoneda 60 pt, precioOferta 140,
  // decimalPrecioOferta 36): el relleno del cuadro entero se calculaba con el
  // cuerpo MAXIMO y tapaba la caja con un solo bloque de digitos, asi que el
  // decimal no se dibujaba nunca con su tamano y no habia forma de verlo ni
  // de acomodarlo (reportado por Ivan, 18/09/2026).
  calcularCapacidad: (components: CenefaComponent[]) =>
    api.post<{
      capacidad: Record<string, string>;
      segmentos?: Record<string, string[]>;
    }>("/tools/cenefas/v2/capacidad", { components }),

  // Templates
  listTemplates: (params?: { category?: string }) =>
    api.get<CenefaTemplateRecord[]>("/tools/cenefas/v2/templates", { params }),
  getTemplate: (id: string) =>
    api.get<CenefaTemplateRecord>(`/tools/cenefas/v2/templates/${id}`),
  createTemplate: (payload: CenefaTemplate & { category?: string; source_pptx_b64?: string }) =>
    api.post<{ id: string; name: string; created_at: string }>(
      "/tools/cenefas/v2/templates",
      payload
    ),
  updateTemplate: (id: string, payload: CenefaTemplate & { category?: string; source_pptx_b64?: string }) =>
    api.put<{ id: string; name: string }>(`/tools/cenefas/v2/templates/${id}`, payload),
  renameTemplate: (id: string, name: string) =>
    api.patch<{ id: string; name: string }>(`/tools/cenefas/v2/templates/${id}/rename`, { name }),
  deleteTemplate: (id: string) =>
    api.delete(`/tools/cenefas/v2/templates/${id}`),

  // Destinos ("mundos")
  /** Los tipos de cenefa. Con `mundo`, solo los de ese mundo de la plataforma. */
  listDestinos: (mundo?: string) =>
    api.get<CenefaDestino[]>("/tools/cenefas/v2/destinos", { params: mundo ? { mundo } : {} }),
  createDestino: (payload: { nombre: string; descripcion?: string; icono?: string; color?: string; cobrable?: boolean; mundo?: string }) =>
    api.post<CenefaDestino>("/tools/cenefas/v2/destinos", payload),
  deleteDestino: (slug: string) =>
    api.delete(`/tools/cenefas/v2/destinos/${slug}`),

  // Lotes: varios Excel, cada uno contra varias plantillas
  createLote: (formData: FormData) =>
    api.post<{ lote_id: string; cenefas: CenefaLoteItem[] }>("/tools/cenefas/v2/lotes", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  getLote: (loteId: string) =>
    api.get<CenefaLote>(`/tools/cenefas/v2/lotes/${loteId}`),
  // overrides: job_id -> lo que se ajustó en ESE job dentro de LotePreviewStep
  // (arrastre/resize en el canvas), mismo formato que confirmJob.
  // rules: job_id -> lista de reglas de visibilidad completa de ESE job, si
  // se agregó/borró alguna revisando esa cenefa puntual.
  confirmLote: (
    loteId: string,
    overrides?: Record<string, ComponentOverride[]>,
    rules?: Record<string, CenefaRule[]>,
  ) =>
    api.post<{ lote_id: string; confirmadas: number }>(
      `/tools/cenefas/v2/lotes/${loteId}/confirm`,
      { overrides: overrides ?? {}, rules: rules ?? {} },
    ),
  downloadLote: (loteId: string) =>
    api.get(`/tools/cenefas/v2/lotes/${loteId}/download`, { responseType: "blob" }),
  // Mis cenefas listas de las últimas 24 horas, para volver a bajarlas (H-201).
  listMias: () => api.get<CenefaMia[]>("/tools/cenefas/v2/mias"),

  // Jobs
  listJobs: () => api.get<CenefaJob[]>("/tools/cenefas/v2/jobs"),
  getJob: (id: string) => api.get<CenefaJob>(`/tools/cenefas/v2/jobs/${id}`),
  createJob: (formData: FormData) =>
    api.post<{ job_id: string; status: string; format: string }>(
      "/tools/cenefas/v2/jobs",
      formData,
      { headers: { "Content-Type": "multipart/form-data" } }
    ),
  // `rules`, si viene, reemplaza la lista de reglas de visibilidad completa de
  // este job -- lo manda PreviewStep cuando se agregó o borró alguna revisando
  // la cenefa. Sin el campo, el job conserva las reglas de la plantilla.
  confirmJob: (id: string, components: ComponentOverride[], rules?: CenefaRule[]) =>
    api.post<{ job_id: string; status: string }>(
      `/tools/cenefas/v2/jobs/${id}/confirm`,
      rules ? { components, rules } : { components }
    ),
  downloadJob: (id: string) =>
    api.get(`/tools/cenefas/v2/jobs/${id}/download`, { responseType: "blob" }),

  // Validación
  validateCsv: (formData: FormData) =>
    api.post("/tools/cenefas/v2/validate", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),

  // Importar PPTX → definición v2
  importPptx: (formData: FormData) =>
    api.post<CenefaTemplate>("/tools/cenefas/v2/import-pptx", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),

  // Definiciones de templates predeterminados
  getBuiltinDefinitions: () =>
    api.get<{ slug: string; name: string; format_id: string; definition: CenefaTemplate }[]>(
      "/tools/cenefas/v2/builtin-definitions"
    ),
};

// ---------------------------------------------------------------------------
// Convertidor de Excel
// ---------------------------------------------------------------------------

export interface ConvertidorRow {
  row_id: number;
  matched: boolean;

  // Contexto del export de gestión: no se exporta, sirve para entender de
  // dónde salió cada valor calculado y poder corregirlo.
  nombreArticulo: string;
  comprador: string;
  moneda: string;
  ofertaOrigen: string;
  ofertaDet: string;
  descripcionWeb: string;
  precioRaw: string;
  precioAnteriorRaw: string;
  esFiambreKg: boolean;
  /**
   * De dónde salió la descripción: "excel" (la escribió una persona en el
   * listado), "catalogo" (la puso la plataforma) o "" (falta). Una escrita en el
   * Excel no se vuelve a proponer: si alguien la escribió, por algo la escribió
   * (decisión de 2026-08-24, ver match_rows en convertidor.py).
   */
  descripcionOrigen: string;
  /**
   * Cómo quedaría la descripción GUARDADA sin la marca propia (TIENDA INGLESA /
   * TIENDA CASA) que el listado no dice, o con la que sí dice; "" si no hay
   * nada que revisar. La arma el servidor (match_rows en convertidor.py) y la
   * grilla la ofrece con "Quitar la marca" / "Está bien así". Vuelve con la
   * fila al exportar: el Excel marca la celda si nadie la resolvió.
   */
  descripcionMarcaCorregida?: string;
  /**
   * "100g" | "kg" | "" — con qué unidad se cobra el producto, cuando el nombre
   * de gestión no lo dice (morcilla por kilo, queso de corte y panceta por
   * 100 g). Es lo que le permite a Lucía escribir el gramaje sin inventarlo.
   * Ver _unidad_de_venta en backend/app/services/cenefas/convertidor.py.
   */
  unidadVenta: string;
  /**
   * Se vende por 100 g pero el precio que vino parece el del kilo. La app no
   * divide sola: lo propone y una persona confirma. Ver el bloque de
   * comentarios en backend/app/services/cenefas/convertidor.py.
   */
  precioDeKiloEn100g: boolean;
  warningsMecanica: string[];
  /**
   * {nombre_de_columna: unidades} — cuánto stock tiene esta fila en cada
   * sucursal. El nombre de la clave es el encabezado crudo de la columna, que es
   * literalmente el nombre de la sucursal: los listados que traen stock no usan
   * ningún prefijo (decisión de Ivan, 15/09/2026, todavía sin un export real
   * a la vista).
   *
   * Viene vacío salvo que alguien haya confirmado columnas de stock en el paso
   * de mapeo — el listado normal de gestión no las trae. Es contexto puro: no se
   * exporta al xlsx, solo decide a qué carpeta va la fila cuando se descarga
   * dividido por sucursales.
   *
   * Las sucursales sin valor legible NO entran en el dict: celda vacía es "no
   * hay dato", que no es lo mismo que cero, y una fila con cero se tiene que
   * poder distinguir de una que nadie cargó.
   */
  stockPorSucursal?: Record<string, number>;
  /**
   * Categoría deducida del NOMBRE del producto ("Freidoras de aire",
   * "Heladeras"), porque los listados casi nunca traen una columna de categoría.
   * La resuelve primero una tabla de palabras clave en el backend y solo lo que
   * queda sin clasificar se le manda a Lucía — el mismo reparto que ya usa la
   * detección de alcohol, que es lo que evita gastar IA en lo obvio.
   *
   * Ojo con el nombre: no tiene nada que ver con "Unificar categorías" (agrupar
   * variantes de la misma línea de producto) ni con el campo `categoria` del
   * generador (el que dispara la leyenda de alcohol). Son tres cosas distintas
   * que ya se pisaban al hablar, así que ésta se llama categoriaProducto de
   * punta a punta.
   */
  categoriaProducto?: string;

  // Las 27 variables — es lo que se exporta y lo que consume la cenefa.
  codigo: string;
  descripcion: string;
  mecanica: string;
  /** Titular grande ("2x1", "25% OFF"). Texto: se imprime tal cual venga. */
  tipoOferta: string;
  unidadMoneda: string;
  precioRegular: string;
  decimalPrecioRegular: string;
  precioOferta: string;
  decimalPrecioOferta: string;
  ofertaUno: string;
  decimalPrecioUno: string;
  ofertaDos: string;
  decimalPrecioDos: string;
  ofertaTres: string;
  decimalPrecioTres: string;
  ofertaCuatro: string;
  decimalPrecioCuatro: string;
  precioBanco: string;
  decimalPrecioBanco: string;
  banco: string;
  vigencia: string;
  aclaracionUno: string;
  aclaracionDos: string;
  aclaracionTres: string;
  legales: string;
  dia: string;
  mes: string;
  "año": string;

  warnings: string[];
}

/** Una columna del Excel subido, con muestras para poder reconocerla. */
/**
 * Un grupo unificado guardado que toca los SKU de la grilla actual.
 *
 * `completo: false` es el caso que importa: la promo de hoy trae parte del
 * grupo, así que la descripción guardada menciona un producto que NO está en
 * oferta -- y un cartel de góndola no puede anunciar algo que no se vende a
 * ese precio. Hay que reescribirla con los que sí vinieron.
 */
export interface GrupoUnificado {
  id: string;
  nombre: string;
  descripcion: string;
  /** Todos los SKU del grupo, como se guardó. */
  skus: string[];
  /** Los que sí están en este listado. */
  presentes: string[];
  /** Los que faltan. Vacío = el grupo vino entero. */
  faltantes: string[];
  completo: boolean;
}

export interface BuscarGruposResponse {
  grupos: GrupoUnificado[];
  parciales: GrupoUnificado[];
}

/** Un OFERTADET que el motor no reconoce, con la familia que propone Lucía. */
export interface SugerenciaMecanica {
  ofertadet_norm: string;
  ofertadet_display: string;
  /** combo | mxn | segunda | sin_mecanica */
  familia: string;
  motivo: string;
  /** Lo que trae la columna OFERTA en esas filas (vuelve con la confirmación). */
  ejemplos_oferta?: string[];
}

export interface MecanicaAprendida {
  ofertadet_norm: string;
  ofertadet_display: string;
  familia: string;
}

export interface SugerirMecanicaIAResponse {
  sugerencias: SugerenciaMecanica[];
  ya_aprendidas: MecanicaAprendida[];
  errores: string[];
  /** {familia: qué significa} — para explicar cada opción del desplegable. */
  familias: Record<string, string>;
}

/** Una columna del archivo que el Convertidor no reconoció, con la propuesta de Lucía. */
export interface SugerenciaColumna {
  header_norm: string;
  header_display: string;
  muestras: string[];
  /** El campo que Lucía propone. null = "esto no es ninguno de los campos". */
  campo: string | null;
  motivo: string;
}

/** Una columna de nombre raro que ya se confirmó antes y por eso ya funciona. */
export interface AliasAprendido {
  header_norm: string;
  header_display: string;
  campo: string;
}

export interface SugerirColumnasIAResponse {
  sugerencias: SugerenciaColumna[];
  ya_aprendidas: AliasAprendido[];
  errores: string[];
  /** Los campos a los que se puede atar una columna, para el desplegable. */
  campos: string[];
}

export interface ConvertidorColumna {
  nombre: string;
  muestras: string[];
  /**
   * Posición 0-based de la columna en la hoja. El backend siempre la tuvo (la
   * necesita para juntar las muestras) pero la descartaba al armar la respuesta;
   * se empezó a devolver para poder señalar columnas que NO están mapeadas a
   * ninguna variable y por eso no tienen otro identificador estable que el
   * índice -- hoy lo usa el aviso de formato largo, que mira la columna
   * `sucursal` sin parsear el archivo entero. Opcional para que la pantalla
   * siga funcionando contra un backend que todavía no la manda.
   */
  col_idx?: number;
}

/**
 * La hoja viene en FORMATO LARGO: una fila por producto y por sucursal, con el
 * nombre de la sucursal como VALOR de la columna `sucursal`.
 *
 * Así es el export real de gestión que pasó Ivan (15/09/2026): 4.773 filas que
 * son 274 productos en 18 sucursales. Durante un tiempo supusimos lo contrario
 * —una columna por sucursal, con el encabezado llamándose como el local— y no
 * existe: ninguna columna se llama como una sucursal.
 *
 * Esto es un AVISO, no un interruptor: no hay nada que elegir porque el formato
 * se reconoce solo mirando si la hoja trae columna `sucursal`. Lo que sí hace
 * falta es que la persona sepa, ANTES de convertir, que esas 4.773 filas van a
 * bajar a 274 cenefas -- si no, el número de la grilla parece un error.
 *
 * null = la hoja no trae columna `sucursal` y se lee como siempre.
 */
export interface ConvertidorFormatoLargo {
  /** Filas de datos de la hoja, antes de juntar. */
  filas: number;
  /** Códigos distintos: las cenefas que van a salir. */
  productos: number;
  /** Los nombres tal como los escribe gestión, en orden de aparición. */
  sucursales: string[];
}

/**
 * El resumen de lo que efectivamente se juntó al convertir. Es
 * ConvertidorFormatoLargo ya consumado, más lo que solo se puede saber
 * parseando de verdad: cuántos productos traían un valor distinto entre sus
 * filas (mismo código, dos descripciones). Se avisa, no frena nada: gana el
 * primer valor no vacío.
 */
export interface ConvertidorJuntado extends ConvertidorFormatoLargo {
  con_diferencias: number;
}

/**
 * La columna OFERTA trae precios en vez del titular de la mecanica ("2x$299",
 * "6x4"). Pasa cuando alguien edita el Excel a mano: el Convertidor la sigue
 * leyendo como titular, la mecanica queda sin parsear y el precio que estaba ahi
 * no lo usa nadie. La app NO lo cambia sola -- lo propone y la persona decide.
 */
export interface OfertaConPrecios {
  /** Nombre de la columna tal como viene en el archivo. */
  columna: string;
  /** El campo al que se esta leyendo hoy: "oferta". */
  campo_actual: string;
  /** El campo que se propone: "precio". */
  campo_propuesto: string;
  /** Valores que lo delatan, para mostrarlos. */
  muestras: string[];
}

/**
 * Una hoja del archivo subido. Un boceto real trae varias y son listados
 * distintos (el export crudo de gestion, el "Frente" curado a mano, el
 * "Dorso"), cada uno con sus propias columnas y su propio mapeo.
 */
export interface ConvertidorHoja {
  /** Indice 0-based. Es lo que se le manda al backend para convertirla. */
  indice: number;
  nombre: string;
  columnas: ConvertidorColumna[];
  /**
   * Campos de entrada que el Convertidor ya reconoce solo en esta hoja
   * (codigo, precio, oferta, ofertaDet, comprador...). Sirve para no pedir a
   * mano una variable que el archivo ya trae resuelta -- ver
   * `resuelta_por_campo`.
   */
  campos_reconocidos: string[];
  /** null = la columna OFERTA esta bien. */
  oferta_con_precios: OfertaConPrecios | null;
  /**
   * null = esta hoja no trae stock por sucursal, que es el caso normal. Va por
   * hoja y no solo a nivel archivo porque un mismo boceto puede traer el export
   * crudo de gestión con stock y un "Frente" curado a mano sin él, y cada hoja
   * se mapea por separado.
   */
  formato_largo: ConvertidorFormatoLargo | null;
  total_filas: number;
  /** Por que no se puede convertir. null = se puede. */
  error: string | null;
}

/** Lo que Lucía marcó como bebida con alcohol, para confirmar. */
export interface DetectarAlcoholIAResponse {
  alcohol: { row_id: number; codigo: string; texto: string; motivo: string }[];
  errores: string[];
  /** Cuantas filas se le pasaron a Lucía (las que el chequeo por tipo no vio). */
  revisadas: number;
  /** Cuantas ya estaban reconocidas por codigo, sin gastar IA. */
  ya_reconocidas: number;
  /** El texto exacto de la leyenda, para no duplicarlo en el front. */
  leyenda: string;
}

// Acá estaba DetectarCategoriasIAResponse: se fue con categoriasIa el 15/09/2026, cuando la categoría pasó a salir de dsc_subfamilia y dejó de deducirse.

export interface ConvertidorColumnasResponse {
  hojas: ConvertidorHoja[];
  /** La primera hoja con filas: con la que conviene arrancar. */
  hoja_sugerida: number;
  /** Compat: las columnas de la hoja sugerida. */
  columnas: ConvertidorColumna[];
  variables_mapeables: string[];
  /** Compat: los campos reconocidos de la hoja sugerida. */
  campos_reconocidos: string[];
  /**
   * {variable_mapeable: campo_de_entrada} -- esa variable deja de pedirse a mano
   * cuando ese campo ya vino reconocido, porque el Convertidor la calcula solo.
   * Hoy es una sola: tipoOferta sale de la columna OFERTA leida junto con
   * OFERTADET. Viene del backend para no duplicar aca de donde sale cada
   * variable calculada.
   */
  resuelta_por_campo: Record<string, string>;
  /** Compat: el aviso de la hoja sugerida. */
  oferta_con_precios: OfertaConPrecios | null;
  /** Compat: el aviso de formato largo de la hoja sugerida. */
  formato_largo: ConvertidorFormatoLargo | null;
  /** {campo: que es} -- a que campos se puede reasignar una columna. */
  campos_asignables: Record<string, string>;
  total_filas: number;
}

/** Plantilla de mapeo reutilizable: {variable: nombre_de_columna}. */
/** Un bloque de cifras del informe de cenefas. */
/** Algo que el modulo de cenefas aprendio de como se lo usa. */
export interface CenefaConocimiento {
  id: string;
  /** alias_columna | plantilla | aviso | correccion | preferencia */
  tipo: string;
  contenido: string;
  detalle: Record<string, unknown> & { confianza?: string };
  /** revision_previa | mapeo | grilla | job | manual */
  origen: string;
  /** propuesto | activo | descartado | archivado */
  estado: string;
  veces_visto: number;
  visto_at: string | null;
  decidido_at: string | null;
}

export interface CenefaInformeBloque {
  corridas: number;
  cenefas: number;
  correctas: number;
  avisos: number;
  criticos: number;
  /** Corridas que una persona reviso y marco como correctas. */
  verificadas_corridas: number;
  /** Cenefas de esas corridas verificadas. */
  verificadas: number;
  costo: number;
  costo_correctas: number;
  costo_verificadas: number;
  /**
   * Lo que hacia falta de verdad: filas del listado x formatos distintos
   * pedidos, sin pagar de nuevo el reproceso del mismo Excel. Solo viene
   * cuando hay `excel_nombre` guardado (desde el 23/08/2026) -- ausente en
   * los bloques que agrupan corridas de antes de esa fecha.
   */
  cenefas_reales?: number;
  costo_real?: number;
}

/** Un mundo (destino) con su produccion. `cobrable=false` -> valorizado en 0. */
export interface CenefaInformeMundo extends CenefaInformeBloque {
  /** Slug del destino. Vacio = corridas sin mundo registrado. */
  mundo: string;
  nombre: string;
  cobrable: boolean;
}

/**
 * Produccion declarada: cenefas hechas antes de que el job guardara el mundo.
 * No tiene corridas detras -- es una cifra afirmada, no medida, y por eso va
 * en su propio renglon en vez de sumarse en silencio.
 */
export interface CenefaInformeDeclarada {
  mundo: string;
  nombre: string;
  cobrable: boolean;
  cenefas: number;
  nota: string;
  costo: number;
}

export interface CenefaInforme {
  costo_unitario: number;
  /** TODO lo que paso por el motor, valorizado. Cifra bruta. */
  total: CenefaInformeBloque & { desde: string | null; hasta: string | null };
  por_mes: (CenefaInformeBloque & { mes: string })[];
  por_plantilla: (CenefaInformeBloque & { plantilla: string })[];
  por_mundo: CenefaInformeMundo[];
  declaradas: CenefaInformeDeclarada[];
  /** Lo facturable: mundos cobrables, medido mas declarado. */
  cobrable: CenefaInformeBloque & {
    declaradas: number;
    cenefas_totales: number;
    costo_total: number;
    /** Medido con la regla de listado x formatos, mas lo declarado (que ya es real). */
    cenefas_reales_totales: number;
    costo_real_total: number;
  };
  /** Mundos marcados sin costo (Redexpres, pruebas). Volumen si, plata no. */
  sin_costo: CenefaInformeBloque;
  /** Corridas anteriores a que el job guardara el mundo. No se valorizan. */
  sin_clasificar: CenefaInformeBloque;
  plantillas: string[];
  detalle?: {
    id: string;
    fecha: string | null;
    formato: string;
    plantilla: string;
    excel: string;
    cenefas: number;
    correctas: number;
    avisos: number;
    criticos: number;
    verificado: boolean;
    verificado_at: string | null;
    costo: number;
  }[];
  /** Las corridas agrupadas por listado, para ver cuantos intentos llevo cada uno. */
  intentos?: {
    excel: string;
    plantilla: string;
    /** true cuando el grupo se armo por formato + cantidad, sin nombres. */
    sin_registrar: boolean;
    intentos: number;
    primera: string | null;
    ultima: string | null;
    cenefas: number;
    correctas: number;
    criticos: number;
    verificado: boolean;
    costo: number;
    detalle: {
      id: string; fecha: string | null; cenefas: number;
      correctas: number; criticos: number; verificado: boolean;
    }[];
  }[];
}

export interface ConvertidorMapeo {
  id: string;
  nombre: string;
  destino: string | null;
  /** {variable: nombre_de_columna} — la variable se lee de esa columna. */
  mapeo: Record<string, string>;
  /** {variable: texto_fijo} — el mismo texto para todas las filas. */
  valores?: Record<string, string>;
  updated_at?: string | null;
}

// Preset reutilizable de "banco con descuento": resuelve precioBanco/banco
// como precioOferta × multiplicador en vez de mapear una columna del Excel —
// para descuentos que Tienda Inglesa define como porcentaje fijo ("15%
// extra con Club Card Scotia") y que gestión nunca trae calculados por fila.
export interface BancoPreset {
  id: string;
  nombre: string;
  multiplicador: number;
}

export interface ConvertidorSummary {
  total: number;
  matched_count: number;
  unmatched_count: number;
}

// Par "mismo producto, dos SKUs" (sufijo suelto M/A en el nombre) detectado
// por el backend -- todavía sin unificar. "base" es el nombre más largo de
// los dos, sin el sufijo, usado como punto de partida para la sugerencia IA.
export interface MaPair {
  sku1: string;
  sku2: string;
  nombre1: string;
  nombre2: string;
  base: string;
}

export interface ConvertidorPreviewResponse extends ConvertidorSummary {
  rows: ConvertidorRow[];
  ma_pairs: MaPair[];
  /**
   * De dónde salieron estas filas cuando el listado venía en formato largo.
   * null = no hubo juntado y `rows` es fila por fila del archivo, como siempre.
   * Es la única señal de que 4.773 filas se volvieron 274: sin esto la grilla
   * muestra un total que no coincide con nada de lo que la persona vio.
   */
  juntado: ConvertidorJuntado | null;
}

export interface DescripcionSugerencia {
  row_id: number;
  codigo: string;
  descripcion: string;
  too_long: boolean;
  /** Ni el nombre de artículo ni la descripción web traen marca: Lucía la deja
   * sin marca y el modal la muestra aparte (Ivan, 15/10/2026). Opcional por si
   * el backend desplegado todavía no lo manda. */
  sin_marca?: boolean;
}

export interface GenerarDescripcionesIAResponse {
  suggestions: DescripcionSugerencia[];
  failed_row_ids: number[];
  /** El MOTIVO de cada fallo, sin repetir — el backend lo manda desde 09/2026
   * (ver generar_descripciones en convertidor_ai.py) pero la pantalla lo
   * tiraba: el 29/09 un tope de uso de la API dejó 448 filas en "completalos
   * a mano" sin decir por qué. */
  errores: string[];
  requested_count: number;
  processed_count: number;
  truncated: boolean;
}

export interface SkuDescripcionItem {
  sku: string;
  descripcion: string;
  updated_at: string | null;
}

/** Una fila de la solapa Plurales del Diccionario: un grupo de varios SKU
 * que comparten un cartel. Vive en cenefa_grupos_unificados, nunca en el
 * catálogo singular. */
export interface GrupoUnificadoItem {
  id: string;
  nombre: string;
  descripcion: string;
  skus: string[];
  updated_at: string | null;
}

// Grupo de variantes de la misma línea de producto ("Unificar categorías") que
// Lucía propuso a partir del nombre crudo de TODAS las filas cargadas -- distinto
// de MaPair (que son pares exactos "mismo SKU, sufijo M/A" detectados sin IA sin
// necesitar ver todas las filas a la vez). Al aprobar un grupo, el frontend lo
// combina en una sola fila (mismo criterio que un MaPair, ver commitUnificacion
// en ConvertidorGrid.tsx) -- no hay endpoint de confirmación aparte.
/** Una redacción alternativa para el cartel de un grupo unificado. */
export interface OpcionDescripcion {
  texto: string;
  /** 2-5 palabras que dicen en qué se diferencia, para el desplegable. */
  etiqueta: string;
}

/**
 * Lo que se le manda al analisis de unificacion por cada fila de la grilla.
 *
 * El nombre y la descripcion son lo que MIRA Lucía para reconocer variantes de
 * la misma linea de producto. Los precios no: los usa el backend para
 * descartar del grupo lo que no este exactamente al mismo precio, porque un
 * grupo unificado imprime UN precio para todos sus SKU. Van partidos en sus
 * dos columnas, como en toda la plataforma -- comparar solo la entera da
 * $276,75 == $276.
 */
export interface UnificarCategoriasRow {
  row_id: number;
  codigo: string;
  nombreArticulo: string;
  descripcion: string;
  precioRegular: string;
  decimalPrecioRegular: string;
  precioOferta: string;
  decimalPrecioOferta: string;
  precioBanco: string;
  decimalPrecioBanco: string;
  ofertaUno: string;
  decimalPrecioUno: string;
  mecanica: string;
  unidadMoneda: string;
  banco: string;
}

export interface UnificarGrupoItem {
  row_ids: number[];
  skus: string[];
  grupo: string;
  descripcion: string;
  /**
   * 2 o 3 redacciones alternativas, ordenadas de la más segura a la más
   * riesgosa: Lucía solo ve los productos EN OFERTA, no el surtido completo, así
   * que "todas las variedades" puede ser mentira. La persona elige. Puede venir
   * vacío si el análisis degradó a una sola opción (ver _parsear_opciones en
   * backend/app/services/cenefas/convertidor_ai.py).
   */
  opciones?: OpcionDescripcion[];
}

export interface UnificarCategoriasIAResponse {
  grupos: UnificarGrupoItem[];
  truncated: boolean;
  // true si el análisis en sí falló (red, JSON cortado, etc.) -- distinto de
  // "Claude ya revisó todo y no encontró grupos" (grupos: [], error: false).
  error: boolean;
}

export const convertidorApi = {
  columnas: (formData: FormData) =>
    api.post<ConvertidorColumnasResponse>("/tools/cenefas/convertidor/columnas", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  preview: (formData: FormData) =>
    api.post<ConvertidorPreviewResponse>("/tools/cenefas/convertidor/preview", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }),
  listarMapeos: (destino?: string) =>
    api.get<ConvertidorMapeo[]>("/tools/cenefas/convertidor/mapeos", {
      params: { destino: destino || undefined },
    }),
  guardarMapeo: (payload: {
    nombre: string;
    destino?: string | null;
    mapeo: Record<string, string>;
    valores: Record<string, string>;
  }) =>
    api.post<ConvertidorMapeo>("/tools/cenefas/convertidor/mapeos", payload),
  borrarMapeo: (id: string) =>
    api.delete(`/tools/cenefas/convertidor/mapeos/${id}`),
  listarBancos: () =>
    api.get<BancoPreset[]>("/tools/cenefas/convertidor/bancos"),
  guardarBanco: (payload: { nombre: string; multiplicador: number }) =>
    api.post<BancoPreset>("/tools/cenefas/convertidor/bancos", payload),
  borrarBanco: (id: string) =>
    api.delete(`/tools/cenefas/convertidor/bancos/${id}`),
  /**
   * `sugerida`: lo que había escrito Lucía, cuando se guarda encima de eso (su
   * sugerencia del modal, o una descripción suya que se corrige). Si lo guardado
   * es otra cosa, el backend se lo anota para que aprenda (descripcion_corregida).
   */
  updateDescripcion: (sku: string, descripcion: string, sugerida?: string) =>
    api.patch<{ sku: string; descripcion: string }>(
      `/tools/cenefas/convertidor/descripciones/${encodeURIComponent(sku)}`,
      { descripcion, sugerida }
    ),
  listarDescripciones: (q?: string, limit = 100, offset = 0) =>
    api.get<{ items: SkuDescripcionItem[]; total: number }>("/tools/cenefas/convertidor/descripciones", {
      params: { q: q || undefined, limit, offset },
    }),
  export: (rows: ConvertidorRow[]) =>
    api.post("/tools/cenefas/convertidor/export", { rows }, { responseType: "blob" }),
  /**
   * La misma descarga, pero partida: un zip con una carpeta por sucursal y/o un
   * Excel por categoría de producto, según los dos interruptores.
   *
   * Es un endpoint aparte y NO una opción de `export` a propósito: el que
   * descarga el Excel hardcodea la extensión .xlsx, y handleConvertirACenefa le
   * manda ese mismo blob al generador dando por sentado que es un Excel. Meter
   * un zip por ahí rompía las dos cosas sin un solo error visible.
   *
   * Los dos interruptores en false son 400, no "bajá todo junto": para eso está
   * `export`. El resumen (cuántos archivos salieron, cuántas filas quedaron
   * afuera por no tener stock, cuántas cayeron en "Sin categoría") viaja en los
   * headers X-Archivos, X-Filas-Sin-Stock y X-Filas-Sin-Categoria.
   */
  exportDividido: (
    rows: ConvertidorRow[],
    opts: { por_categoria: boolean; por_sucursal: boolean; nombre_base: string },
  ) =>
    api.post(
      "/tools/cenefas/convertidor/export-dividido",
      { rows, ...opts },
      { responseType: "blob" },
    ),
  generarDescripcionesIA: (
    rows: {
      row_id: number;
      codigo: string;
      nombreArticulo: string;
      descripcionWeb: string;
      esFiambreKg: boolean;
      unidadVenta: string;
    }[]
  ) =>
    api.post<GenerarDescripcionesIAResponse>("/tools/cenefas/convertidor/descripciones/generar-ia", { rows }),
  /**
   * Bebidas con alcohol entre las filas que el chequeo por TIPO no reconocio
   * ("cerveza", "whisky", "fernet"...). Se le pregunta a Lucía solo por las que
   * quedan: una cerveza ya esta resuelta por codigo y no vale gastar una
   * llamada. El filtro lo aplica el backend, que usa la MISMA funcion que
   * despues decide la leyenda al generar -- asi no hay dos criterios.
   */
  /**
   * Le pide a Lucía que diga qué es cada columna que el Convertidor no
   * reconoció. NO aplica nada: devuelve propuestas para confirmar. Lo que ya
   * está aprendido no se vuelve a preguntar (ni se gasta una llamada en él).
   */
  /**
   * Le pide a Lucía la familia de mecánica de los OFERTADET que el motor no
   * reconoce. Se agrupa por tipo, no por fila: cuarenta filas con el mismo
   * OFERTADET nuevo son UNA pregunta.
   */
  /**
   * Recuerda un grupo por su CONJUNTO de SKU. Las descripciones individuales de
   * cada SKU no se tocan: son las que permiten rearmar el texto cuando mañana
   * venga solo una parte del grupo.
   *
   * `propuesta`: el grupo tal como lo armó Lucía (sus SKU y las redacciones que
   * ofreció), solo cuando sale de ella. Si la persona lo cambió, el backend se
   * lo anota para que aprenda (categoria_corregida / descripcion_corregida).
   */
  guardarGrupoUnificado: (
    nombre: string, descripcion: string, skus: string[],
    propuesta?: { skus: string[]; opciones: string[] },
  ) =>
    api.post<{ id: string; nombre: string; skus: string[] }>(
      "/tools/cenefas/convertidor/grupos-unificados", { nombre, descripcion, skus, propuesta }),
  /** Grupos guardados que tocan los SKU de este listado. */
  buscarGruposUnificados: (skus: string[]) =>
    api.post<BuscarGruposResponse>(
      "/tools/cenefas/convertidor/grupos-unificados/buscar", { skus }),
  /** La solapa Plurales del Diccionario: grupos de varios SKU con un cartel. */
  listarGruposUnificados: (q?: string, limit = 100, offset = 0) =>
    api.get<{ items: GrupoUnificadoItem[]; total: number }>(
      "/tools/cenefas/convertidor/grupos-unificados",
      { params: { q: q || undefined, limit, offset } }),
  updateGrupoUnificado: (id: string, payload: { nombre?: string; descripcion?: string }) =>
    api.patch<GrupoUnificadoItem>(
      `/tools/cenefas/convertidor/grupos-unificados/${id}`, payload),
  deleteGrupoUnificado: (id: string) =>
    api.delete(`/tools/cenefas/convertidor/grupos-unificados/${id}`),
  /** Descarga del Diccionario a Excel, una solapa por vez. */
  exportDiccionario: (tipo: "singulares" | "plurales") =>
    api.get(
      tipo === "plurales"
        ? "/tools/cenefas/convertidor/grupos-unificados/export"
        : "/tools/cenefas/convertidor/descripciones/export",
      { responseType: "blob" }),
  sugerirMecanicaIA: (rows: { ofertaDet: string; oferta: string }[]) =>
    api.post<SugerirMecanicaIAResponse>(
      "/tools/cenefas/convertidor/mecanica/sugerir-ia", { rows }),
  /** Guarda las confirmaciones. Ese OFERTADET no vuelve a pasar por IA nunca.
   * Con `sugerida`: si la persona eligió otra familia, el backend se lo anota a
   * Lucía para que aprenda (mecanica_corregida). */
  confirmarAliasMecanica: (
    mecanicas: {
      ofertadet_norm: string; ofertadet_display: string; familia: string;
      sugerida?: string; ejemplos_oferta?: string[];
    }[]
  ) =>
    api.post<{ guardados: number }>(
      "/tools/cenefas/convertidor/mecanica/confirmar-alias", { mecanicas }),
  sugerirColumnasIA: (excel: File, hoja?: string) => {
    const fd = new FormData();
    fd.append("excel", excel);
    if (hoja) fd.append("hoja", hoja);
    return api.post<SugerirColumnasIAResponse>(
      "/tools/cenefas/convertidor/columnas/sugerir-ia", fd,
      { headers: { "Content-Type": "multipart/form-data" } });
  },
  /**
   * Guarda las confirmaciones. De acá en adelante esos encabezados los resuelve
   * el código, sin pasar nunca más por IA. `campo: null` también se guarda: es
   * una respuesta válida ("esta columna no es ninguno") y evita repreguntar.
   */
  confirmarAliasColumnas: (aliases: { header_norm: string; campo: string | null }[]) =>
    api.post<{ guardados: number }>(
      "/tools/cenefas/convertidor/columnas/confirmar-alias", { aliases }),
  detectarAlcoholIA: (
    rows: { row_id: number; codigo: string; descripcion: string; nombreArticulo: string }[]
  ) =>
    api.post<DetectarAlcoholIAResponse>("/tools/cenefas/convertidor/alcohol/detectar-ia", { rows }),
  // Acá estaba categoriasIa (POST /categorias/detectar-ia): se sacó el 15/09/2026 porque la categoría sale de la columna dsc_subfamilia y ya no se deduce con IA.
  unificarCategoriasIA: (
    rows: UnificarCategoriasRow[]
  ) =>
    api.post<UnificarCategoriasIAResponse>("/tools/cenefas/convertidor/categorias/unificar-ia", { rows }),
};

// "convertidor", "diccionario" (15/12/2026) o el slug de un mundo de cenefas.
// No es una unión cerrada porque los mundos se crean desde la UI (ver
// cenefa_destinos). Cada uno le dice a Lucía en qué pantalla está (ver
// _CONTEXTOS en backend/app/services/cenefas/chat_cenefas.py).
// Las pantallas del motor v2 (16/12/2026) también son de Lucía: cada una con su contexto.
export type ContextoCenefas = "convertidor" | "diccionario" | "cenefas_v2" | "cenefas_v2_generar"
  | "cenefas_v2_informe" | "cenefas_v2_jobs" | "cenefas_v2_conocimiento" | (string & {});

/** La respuesta de un chat de la plataforma (Lucía en Cenefas, el de Finanzas). */
export interface RespuestaDelChat {
  respuesta: string;
  usage?: AiTaskUsage;
}

/** El chat de Lucía en Cenefas y el Convertidor. */
export const chatCenefasApi = {
  consultar: (
    mensaje: string,
    historial: { role: "user" | "assistant"; content: string }[],
    contexto?: ContextoCenefas,
    // Las filas que la persona tiene en pantalla. Sin esto Lucía no puede
    // contestar "por que esta fila esta marcada" y solo tira hipotesis.
    filas?: object[],
  ) =>
    api.post<RespuestaDelChat>("/tools/cenefas/convertidor/chat/consultar", {
      mensaje,
      historial,
      filas: filas ?? [],
      contexto,
    }),
};

// ---------------------------------------------------------------------------
// Facturación — presupuesto y canjes, extraídos por Valentina (antes DogTi) de facturas en PDF o en foto
// ---------------------------------------------------------------------------

// Tal cual la tool registrar_extraccion_factura de Valentina en Finanzas (ver
// backend/app/services/facturacion/extraccion.py) -- lo que propone antes de
// que el usuario lo revise y edite.
export interface FacturacionExtraccion {
  tipo_sugerido: "movimiento" | "canje";
  proveedor_marca: string;
  concepto: string;
  monto: number;
  moneda: string;
  fecha: string;
  numero_factura?: string | null;
  cuenta_sugerida?: string | null;
  cuenta_recomendada?: string | null;
  vigencia_desde?: string | null;
  vigencia_hasta?: string | null;
  confianza: "alta" | "media" | "baja";
  notas?: string | null;
}

export interface FacturacionDocumento {
  id: number;
  filename: string;
  status: "pendiente_revision" | "confirmado" | "descartado";
  extraccion: FacturacionExtraccion | null;
  extraction_error: string | null;
  /** "application/pdf", o una foto: "image/jpeg" | "image/png" | "image/webp" (30/12/2026). */
  content_type?: string;
  created_at: string | null;
}

export interface FacturacionMovimiento {
  id: number;
  tipo: "entrada" | "salida";
  monto: number;
  moneda: string;
  concepto: string;
  proveedor_marca: string | null;
  numero_factura: string | null;
  fecha: string;
  cuenta_id: number | null;
  documento_id: number | null;
  created_at: string | null;
  /** Cargado a mano, sin factura («Cargar un gasto sin factura», 30/12/2026). */
  sin_comprobante?: boolean;
  /** Anulado: sigue en la lista, tachado, pero no suma (30/12/2026). */
  anulado?: boolean;
  anulado_en?: string | null;
  anulado_por?: string | null;
  anulado_motivo?: string | null;
}

// "Eliminar" una cuenta desde el panel de administración solo la desactiva
// (activa=false) -- nunca se borra, así que movimientos/canjes viejos
// conservan su cuenta y su historial para siempre. Ver FacturacionCuenta
// en el backend.
export interface FacturacionCuenta {
  id: number;
  nombre: string;
  activa: boolean;
}

export interface FacturacionDashboardResponse {
  // Cuentas activas -- para poblar los selects de Presupuesto/Canjes.
  cuentas: { id: number; nombre: string }[];
  presupuesto: {
    cuenta_id: number | null;
    entradas_total: number;
    salidas_total: number;
    saldo: number;
    movimientos: FacturacionMovimiento[];
    movimientos_total: number;
  };
  canjes: {
    cuenta_id: number | null;
    total_valor: number;
    por_estado: Record<string, number>;
  };
  general: {
    // Saldo del presupuesto (entradas - salidas) + valor de canjes, de
    // TODAS las cuentas juntas (nunca se filtra).
    total: number;
    por_cuenta: { cuenta_id: number | null; cuenta: string; monto: number }[];
  };
}

export interface ConfirmarDocumentoPayload {
  tipo: "movimiento" | "canje";
  tipo_movimiento?: "entrada" | "salida";
  monto: number;
  moneda?: string;
  concepto: string;
  proveedor_marca?: string | null;
  numero_factura?: string | null;
  fecha: string;
  cuenta_id: number;
  estado?: string | null;
  vigencia_desde?: string | null;
  vigencia_hasta?: string | null;
}

export interface GastoSinFacturaPayload {
  cuenta_id: number;
  monto: number;
  moneda: string;
  fecha: string;
  proveedor_marca?: string;
  concepto: string;
}

export const facturacionApi = {
  // Un solo POST con varios "files" -- el backend corre las extracciones de
  // Claude en paralelo y devuelve un documento por archivo, en el mismo
  // orden en que se mandaron (ver crear_documentos_y_extraer en el backend).
  uploadDocumentos: (files: File[]) => {
    const formData = new FormData();
    for (const file of files) formData.append("files", file);
    return api.post<FacturacionDocumento[]>("/facturacion/documentos/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  getDocumento: (id: number) => api.get<FacturacionDocumento>(`/facturacion/documentos/${id}`),
  // Blob (no un <iframe src> directo a la URL cruda) -- así el interceptor de
  // axios adjunta el header Authorization, sin depender de que el navegador
  // mande la cookie de sesión en una navegación cross-site (ver el comentario
  // sobre Safari/ITP más arriba en este archivo). PDF o foto (30/12/2026).
  getDocumentoArchivoBlob: (id: number) =>
    api.get(`/facturacion/documentos/${id}/archivo`, { responseType: "blob" }),
  confirmarDocumento: (id: number, payload: ConfirmarDocumentoPayload) =>
    api.post<{ tipo: string; id: number }>(`/facturacion/documentos/${id}/confirmar`, payload),
  descartarDocumento: (id: number) =>
    api.post<{ status: string }>(`/facturacion/documentos/${id}/descartar`),
  // «Cargar un gasto sin factura» (30/12/2026): una salida, marcada sin comprobante.
  cargarGasto: (payload: GastoSinFacturaPayload) =>
    api.post<FacturacionMovimiento>("/facturacion/movimientos", payload),
  // Anular un movimiento y deshacerlo (30/12/2026): pide facturacion.manage.
  anularMovimiento: (id: number, motivo: string) =>
    api.post<FacturacionMovimiento>(`/facturacion/movimientos/${id}/anular`, { motivo }),
  deshacerAnulacion: (id: number) =>
    api.post<FacturacionMovimiento>(`/facturacion/movimientos/${id}/deshacer-anulacion`),
  dashboard: (params?: {
    limit?: number; offset?: number;
    presupuesto_cuenta_id?: number; canjes_cuenta_id?: number;
  }) =>
    api.get<FacturacionDashboardResponse>("/facturacion/dashboard", { params }),
};

export const facturacionCuentasApi = {
  listar: (incluirInactivas = false) =>
    api.get<FacturacionCuenta[]>("/facturacion/cuentas", { params: { incluir_inactivas: incluirInactivas } }),
  crear: (nombre: string) =>
    api.post<FacturacionCuenta>("/facturacion/cuentas", { nombre }),
  editar: (id: number, payload: { nombre?: string; activa?: boolean }) =>
    api.patch<FacturacionCuenta>(`/facturacion/cuentas/${id}`, payload),
};

// En qué pantalla de Finanzas está Valentina: el dashboard o Cuentas (15/12/2026;
// ver _CONTEXTOS en backend/app/services/facturacion/chat_finanzas.py).
export type ContextoDeFinanzas = "dashboard" | "cuentas";

export const finanzasApi = {
  consultar: (
    mensaje: string,
    historial: { role: "user" | "assistant"; content: string }[],
    contexto?: ContextoDeFinanzas
  ) =>
    api.post<RespuestaDelChat>("/facturacion/chat/consultar", {
      mensaje,
      historial,
      contexto,
    }),
};

// ---------------------------------------------------------------------------
// Redes sociales — Validación de RRSS: Ramiro (antes CatTi) compara las placas contra el
// mailing original (ver backend/app/services/rrss/)
// ---------------------------------------------------------------------------

export type RrssEstado = "ok" | "avisos" | "diferencias" | "sin_match" | "error";

/** [x0, y0, x1, y1] como fracción (0..1) de la imagen. */
export type RrssCaja = [number, number, number, number];

/** Una fila de la planilla: el número REAL del archivo y los valores de sus columnas. */
export interface RrssFilaPlanilla {
  numero: number;
  valores: Record<string, string>;
}

export interface RrssProductoMailing {
  descripcion: string;
  precio_anterior: string;
  precio_anterior_tachado: boolean;
  mecanica: string;
  oferta_encabezado: string;
  oferta_precio: string;
  oferta_pie: string;
  es_alcohol: boolean;
  cajas: Record<string, RrssCaja>;
  /** null cuando la fuente es una planilla: no hay páginas. */
  pagina: number | null;
  /** Recorte del producto en la página del mailing, o la tira de la fila de la
   *  planilla dibujada (data URI). Va en el mismo lugar en los dos casos. */
  recorte: string | null;
  /** Solo con planilla: de qué fila del archivo salió. */
  fila?: RrssFilaPlanilla;
}

export interface RrssPlanilla {
  archivo: string;
  hoja: string;
  titulos: Record<string, string>;
  /** Número de fila REAL del archivo donde estaban los encabezados. */
  fila_encabezado: number;
  filas_leidas: number;
  filas_ignoradas: number;
  /** Cuántas filas del archivo se juntaron en esos productos: un listado en
   *  formato largo trae una fila por producto Y POR SUCURSAL. 0 = no era largo. */
  filas_juntadas?: number;
  /** La columna de descripción venía con el nombre corto de gestión, en
   *  MAYÚSCULAS: se usa para emparejar pero no dicta el texto de la placa. */
  descripcion_de_gestion?: boolean;
  /** Lo que la lectura tuvo para decir: una hoja de más, una fila de pie que no
   *  se contó como producto, una columna en el vocabulario de gestión. Se
   *  muestran: el motor avisa cuando no entendió, no adivina en silencio. */
  avisos?: string[];
  /** Qué entendió Ramiro de la planilla: la planilla puede venir de cualquier
   *  forma y qué columna es cada dato lo razona él (ver
   *  planilla.CAMPOS_DE_LA_PLANILLA en el backend). null si se leyó por los
   *  nombres de las columnas porque Ramiro (la IA) no estaba disponible. */
  interpretacion?: {
    explicacion: string;
    dudas: string;
    columnas: { dato: string; letra: string; titulo: string }[];
  } | null;
}

export interface RrssMailing {
  fecha: string;
  fecha_pagina: number | null;
  legal_alcohol: string;
  productos: RrssProductoMailing[];
  /** Contra qué se validó. Las validaciones viejas no lo traen: son "mailing". */
  origen?: "mailing" | "planilla";
  /** Solo con planilla: qué campos puede exigir (los demás no se validan). */
  campos?: string[];
  planilla?: RrssPlanilla;
}

export interface RrssFila {
  campo: string;
  etiqueta: string;
  /** "lote": la escribe al cerrar una regla fija sobre el conjunto (faltan o sobran adaptaciones), no es
   *  algo que Ramiro leyó en la placa. Ver comparador.aplicar_avisos_del_lote y lib/rrss/marca.ts. */
  grupo: "producto" | "placa" | "lote";
  placa: string | null;
  mailing: string | null;
  estado: "ok" | "diferente" | "falta_en_placa" | "sobra_en_placa" | "revisar" | "info";
  severidad: "error" | "aviso" | null;
  nota: string;
  caja: string | null;
  recorte_placa: string | null;
  recorte_mailing: string | null;
}

export interface RrssImagen {
  id: number;
  orden: number;
  nombre_archivo: string;
  ancho: number;
  alto: number;
  formato: string;
  estado: RrssEstado;
  /** Con qué fila se emparejó. `duda` = se emparejó igual, pero el motor no
   *  está seguro: o había otra casi igual (`otra_parecida`) o ninguna la calza
   *  del todo (`no_la_calza`). Emparejar con duda y mostrarla es mejor que no
   *  emparejar: sin pareja se pierde el diagnóstico de qué hay que corregir. */
  match: {
    indice: number;
    puntaje: number;
    segundo?: number | null;
    parecido?: number;
    duda?: boolean;
    motivo_duda?: "otra_parecida" | "no_la_calza" | null;
  } | null;
  /** Las filas que más se parecieron, con su puntaje. Van cuando no hubo pareja
   *  y también cuando la hubo con duda. */
  candidatos?: { indice: number; descripcion: string; puntaje: number }[];
  /** La tira de la fila de la planilla con la que se emparejó esta placa (data
   *  URI). Se dibuja al emparejar y no al leer el archivo —una por placa y no
   *  una por fila—, así que viaja con la placa y no con el producto. `null` =
   *  no se pudo dibujar, y eso se dice: no se deja el hueco mudo. Las
   *  validaciones viejas no lo traen y usan `producto.recorte`. */
  recorte_fuente?: string | null;
  /** "ambiguo" (dos filas EMPATAN) o "ninguna" (no se parece ninguna). */
  sin_pareja?: "ambiguo" | "ninguna" | null;
  filas: RrssFila[];
  error: string | null;
  /** Vista de la placa (data URI). */
  vista: string | null;
  /** Lo que marcó quien hizo la validación: «Está bien» o «Está mal» (tarjeta #20). null = sin marcar.
   *  Opcional: un servidor anterior no lo manda. Ver backend/app/services/rrss/marcas.py. */
  marca?: RrssMarca | null;
}

/** La marca de la persona en una placa. Si no coincide con lo que dijo Ramiro, o si dice qué estaba
 *  mal, le queda a Ramiro para aprender (señal validacion_corregida). Se puede cambiar: vale la última. */
export interface RrssMarca {
  correcta: boolean;
  /** Qué estaba mal, si lo dijo (vacío con «Está bien»). */
  que_estaba_mal: string;
  cuando: string | null;
}

export interface RrssAvisoGrupo {
  tipo: "repetida" | "formato_raro" | "falta_formato" | "inconsistente"
    // Regla fija (rrss_reglas.json): cada producto sale en 3 adaptaciones.
    // Menos es error, más es advertencia. El backend además lo escribe como
    // fila en cada placa del grupo al cerrar el lote, así se ve donde todo.
    | "faltan_adaptaciones" | "sobran_adaptaciones";
  /** "error" | "aviso". Lo pone el backend; sin esto, todo aviso del lote era una advertencia. */
  severidad?: "error" | "aviso";
  formato: string | null;
  imagenes: number[];
  texto: string;
}

export interface RrssGrupo {
  clave: string;
  titulo: string;
  match_indice: number | null;
  imagenes: number[];
  formatos: string[];
  avisos: RrssAvisoGrupo[];
  inconsistencias: { campo: string; etiqueta: string; valores: { imagen: number; formato: string; valor: string }[] }[];
}

export interface RrssResumen {
  total: number;
  ok: number;
  avisos: number;
  diferencias: number;
  sin_match: number;
  error: number;
  grupos: RrssGrupo[];
  formatos_esperados: string[];
  cta: { hay_mezcla: boolean; variantes: { cta: string | null; cantidad: number; imagenes: number[] }[] };
  productos_mailing: number;
  productos_con_placa: number;
  /** Las filas de la fuente que ninguna placa reclamó. */
  productos_sin_placa?: { indice: number; descripcion: string; fila: number | null }[];
}

export interface RrssPagina {
  numero: number;
  ancho: number;
  alto: number;
  imagen: string;
}

export interface RrssConfig {
  legal_bases: string;
  legal_alcohol: string;
  /** El texto de vigencia como va impreso. Vacío = el que traiga la fuente. */
  fecha: string;
}

/** Qué archivos se aceptan. NO se escribe acá: viene del backend, que lo lee de
 *  app/data/rrss_archivos.json — el mismo archivo con el que acepta o rechaza.
 *  Tenerlo escrito de los dos lados fue el bug que esto viene a matar. */
export interface RrssTipoArchivo {
  etiqueta: string;
  extensiones: string[];
  content_types: string[];
  /** Tamaño máximo, del mismo archivo que usa el backend para rechazarlo: así
   *  la pantalla no deja empezar a subir algo que el servidor va a tirar. */
  max_mb: number;
  /** Cuántas filas puede traer (solo la planilla). Mismo criterio que max_mb:
   *  el número vive en app/data/rrss_archivos.json y lo leen los dos lados. */
  max_filas?: number;
}

export interface RrssTipos {
  placas: RrssTipoArchivo;
  /** La planilla además dice qué columnas OPCIONALES entiende (nombres para
   *  mostrar, los mismos que usa el informe). */
  fuentes: { mailing: RrssTipoArchivo; planilla: RrssTipoArchivo & { columnas?: string[] } };
}

export interface RrssConfigRespuesta extends RrssConfig {
  tipos: RrssTipos;
}

/** Cómo quedó una placa al cerrar el lote: lo único que cambia es su estado, las filas del lote
 *  (faltan o sobran adaptaciones) y las del logo y el isotipo (si la mayoría de las placas los tiene, el
 *  «falta» pasa a revisar). Sin las que dieron error. */
export interface RrssPlacaCerrada {
  id: number;
  estado: RrssEstado;
  filas_del_lote: RrssFila[];
  /** Opcional: un servidor anterior no lo manda. */
  filas_revisadas?: RrssFila[];
}

export interface RrssCierre {
  resumen: RrssResumen;
  /** Opcional: un servidor anterior no lo manda. */
  placas?: RrssPlacaCerrada[];
}

export interface RrssValidacion {
  id: number;
  nombre_mailing: string;
  estado: "en_proceso" | "completada";
  config: RrssConfig;
  mailing: RrssMailing;
  resumen: RrssResumen | null;
  created_at: string | null;
  usuario: string | null;
  /** Si quien mira puede marcar las placas: quien la hizo (o un superadmin), con rrss.validate. La misma
   *  regla que reintentar o borrar. Se marca recién con el lote terminado (`estado` «completada»): eso lo
   *  mira aparte la pantalla (lib/rrss/marca.ts, puedeMarcarAhora). Opcional: un servidor anterior no lo manda. */
  puede_marcar?: boolean;
  paginas: RrssPagina[];
  imagenes: RrssImagen[];
}

export interface RrssValidacionResumen {
  id: number;
  nombre_mailing: string;
  estado: string;
  created_at: string | null;
  usuario: string | null;
  total: number;
  ok: number;
  con_diferencias: number;
  sin_match: number;
  error: number;
  /** Si quien mira puede borrarla: la propia, o cualquiera si es superadmin.
   *  La misma regla que DELETE en el servidor. Opcional: un servidor anterior
   *  no lo manda. */
  puede_borrar?: boolean;
}

const _MULTIPART = { headers: { "Content-Type": "multipart/form-data" } };

export const rrssApi = {
  config: () => api.get<RrssConfigRespuesta>("/rrss/config"),
  /** Ramiro en la pantalla (15/12/2026): contesta cómo valida y qué encontró hoy. */
  hablarConRamiro: (mensaje: string, historial: { role: "user" | "assistant"; content: string }[]) =>
    api.post<{ respuesta: string; usage: AiTaskUsage }>("/rrss/ramiro/hablar", { mensaje, historial }, { timeout: 90_000 }),
  // La fuente puede ser un mailing (PDF: Ramiro lo lee y ubica cada producto,
  // tarda medio minuto) o una planilla (.xlsx/.csv: se lee como datos, es
  // instantáneo). El backend decide cuál por el archivo.
  crear: (mailing: File, config: RrssConfig) => {
    const fd = new FormData();
    fd.append("mailing", mailing);
    fd.append("legal_bases", config.legal_bases);
    fd.append("legal_alcohol", config.legal_alcohol);
    fd.append("fecha", config.fecha);
    return api.post<RrssValidacion>("/rrss/validaciones", fd, { ..._MULTIPART, timeout: 300_000 });
  },
  validarImagen: (validacionId: number, archivo: File, orden: number) => {
    const fd = new FormData();
    fd.append("archivo", archivo);
    fd.append("orden", String(orden));
    return api.post<RrssImagen>(`/rrss/validaciones/${validacionId}/imagenes`, fd, { ..._MULTIPART, timeout: 300_000 });
  },
  /** Cierra el lote. Devuelve el resumen y cómo quedó cada placa (lib/rrss/cierre.ts, conElCierre). */
  cerrar: (validacionId: number) =>
    api.post<RrssCierre>(`/rrss/validaciones/${validacionId}/cerrar`),
  /** «Está bien» o «Está mal» (y qué estaba mal) en una placa. Se puede cambiar: vale la última. */
  marcar: (validacionId: number, imagenId: number, correcta: boolean, queEstabaMal: string) =>
    api.put<{ marca: RrssMarca }>(`/rrss/validaciones/${validacionId}/imagenes/${imagenId}/marca`,
      { correcta, que_estaba_mal: queEstabaMal }),
  listar: () => api.get<RrssValidacionResumen[]>("/rrss/validaciones"),
  obtener: (validacionId: number) => api.get<RrssValidacion>(`/rrss/validaciones/${validacionId}`),
  borrar: (validacionId: number) => api.delete(`/rrss/validaciones/${validacionId}`),
  // El Excel de correcciones para el diseñador (ver backend/app/services/rrss/excel.py).
  excel: (validacionId: number) =>
    api.get<Blob>(`/rrss/validaciones/${validacionId}/excel`, { responseType: "blob", timeout: 120_000 }),
};

// ---------------------------------------------------------------------------
// Precios — catálogo de supermercados uruguayos
// ---------------------------------------------------------------------------

export interface ProductoVivo {
  tienda:          string;
  url:             string;
  nombre:          string | null;
  precio:          number | null;
  precio_lista:    number | null;
  sku:             string | null;
  barcode:         string | null;
  marca:           string | null;
  categoria:       string | null;
  sucursal_id:     string | null;
  sucursal_nombre: string | null;
  relevancia:      number;
  moneda:          string | null;
  tienda_real:     string | null;
  /** Si se puede comprar hoy: «si», «no» o «sin dato». */
  disponible?:     string | null;
  /** La base viva (31/12/2026, lib/precios/deLaBase.ts): «base» si ya se conocía, «nuevo» si apareció ahora;
   *  cuándo se vio el precio, desde qué día no cambia y el producto en la base. */
  origen?:         "base" | "nuevo" | null;
  precio_visto?:   string | null;
  precio_desde?:   string | null;
  id_base?:        string | null;
}

export interface BuscarVivoResponse {
  query: string;
  total: number;
  items: ProductoVivo[];
  no_respondieron?: NoRespondio[];
}

/** Una cadena que no contestó (no es lo mismo que «no lo tiene»): el porqué
 *  en palabras simples y si es algo de afuera, que no arregla el equipo
 *  técnico (backend/app/services/scraper/live_search.py, FallaDeCadena). */
export interface NoRespondio {
  cadena: string;
  nombre: string;
  tipo: string;
  motivo: string;
  de_afuera: boolean;
  detalle?: string;
  /** Lo que dice la pantalla, con el nombre: «Electrohogar no deja entrar al servidor de la
   *  plataforma» o «FarmaShop no respondió: no contestó a tiempo» (live_search.frase_de_falla). */
  frase?: string;
}

/** Un mensaje guardado del chat de Valentina en Precios (solo texto). */
export interface MensajeDePrecios {
  rol: "tina" | "persona";
  texto: string;
  en: string;
}

/** Una conversación de Valentina en Precios (Ivan, 03/12/2026: el chat queda guardado
 *  por persona para volver a él). `pendientes`: las cadenas que no
 *  contestaron y todavía no se completaron. */
export interface ConversacionDePrecios {
  id: number;
  termino: string;
  cadenas: string[];
  pendientes: string[];
  actualizada: string | null;
  mensajes?: MensajeDePrecios[];
  ultimo?: string;
}

export interface ConsultarIAResponse {
  tipo: "seleccion" | "respuesta";
  mantener: number[] | null;
  respuesta: string;
  usage?: AiTaskUsage;
  // En Buscar precios: la conversación donde quedó guardado y lo que Doña
  // Valentina completó de las cadenas que no habían contestado.
  conversacion_id?: number;
  items_nuevos?: ProductoVivo[];
  completadas?: string[];
}

export interface ReporteIAResponse {
  reporte: string;
  usage?: AiTaskUsage;
}

export const preciosApi = {
  buscarVivo: (q: string) =>
    api.get<BuscarVivoResponse>("/precios/buscar-vivo", { params: { q } }),

  // `conversacion`: al volver a una conversación de Valentina (el aviso de
  // la campanita), lo que estaba pendiente se completa ahí.
  buscarVivoStream: async (q: string, signal?: AbortSignal, cadenas?: string[], conversacion?: number | null): Promise<Response> => {
    const doFetch = () => {
      const token = getAccessToken();
      const params = new URLSearchParams({ q });
      if (cadenas && cadenas.length > 0) params.set("cadenas", cadenas.join(","));
      if (conversacion) params.set("conversacion", String(conversacion));
      return fetch(
        `${BASE_URL}/precios/buscar-vivo-stream?${params.toString()}`,
        {
          headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
          credentials: "include",
          signal,
        },
      );
    };

    let response = await doFetch();
    if (response.status === 401) {
      try {
        // La misma renovación que el resto (anda en Safari, una sola a la vez).
        await renovarSesion();
        response = await doFetch();
      } catch (errorAlRenovar) {
        const estado = (errorAlRenovar as { response?: { status?: number } })?.response?.status;
        if (estado === 401 || estado === 403) {
          clearAccessToken();
          if (typeof window !== "undefined") window.location.href = loginVolviendoA(window.location.pathname + window.location.search);
        }
      }
    }
    return response;
  },

  consultarIA: (
    termino: string,
    items: { tienda: string; nombre: string; precio: number; moneda: string }[],
    mensaje: string,
    conversacion?: { conversacion_id?: number | null; cadenas?: string[] },
  ) =>
    api.post<ConsultarIAResponse>(
      "/precios/ia/consultar",
      { termino, items, mensaje, ...(conversacion ?? {}) },
      // Si hay que completar una cadena que volvió a andar, busca de nuevo.
      { timeout: 90_000 },
    ),

  // El historial de Valentina en Precios de quien entra, y una conversación entera.
  conversaciones: () =>
    api.get<{ conversaciones: ConversacionDePrecios[] }>("/precios/ia/conversaciones"),
  conversacion: (id: number) =>
    api.get<ConversacionDePrecios>(`/precios/ia/conversaciones/${id}`),

  generarReporteIA: (
    items: { tienda: string; nombre: string; precio: number; moneda: string }[],
    nuestro_precio?: number | null,
    nuestra_moneda?: string | null,
  ) =>
    api.post<ReporteIAResponse>("/precios/ia/reporte", { items, nuestro_precio, nuestra_moneda }),

  cotizacionDolar: () => api.get<CotizacionDolar>("/precios/cotizacion-dolar"),

  // «Solo este producto» (Ivan, 03/12/2026): Valentina busca el elegido en
  // las cadenas elegidas. Puede tener que buscar de nuevo en las que no lo
  // trajeron: el servidor corta a los 45 s.
  mismoProducto: (
    producto: PublicacionPrecio,
    candidatos: PublicacionPrecio[],
    cadenas: string[],
    signal?: AbortSignal,
  ) =>
    api.post<MismoProductoResponse>("/precios/mismo-producto", { producto, candidatos, cadenas }, { timeout: 90_000, signal }),

  // «Comparar con Tienda Inglesa»: el mismo producto en nuestro catálogo.
  equivalenteTi: (nombre: string, marca: string | null, codigos: string[], signal?: AbortSignal) =>
    api.post<EquivalenteTiResponse>("/precios/equivalente-ti", { nombre, marca, codigos }, { timeout: 90_000, signal }),

  /** Valentina en Listas de monitoreo y en Productos Tienda Inglesa (15/12/2026): contesta con lo que se ve.
   *  Puede buscar en vivo en las cadenas, que tarda: hasta 2 minutos. */
  hablarConValentina: (
    pantalla: PantallaDeValentina,
    mensaje: string,
    historial: { role: "user" | "assistant"; content: string }[],
    contexto: LoQueSeVeEnPrecios,
  ) =>
    api.post<{ respuesta: string; usage: AiTaskUsage }>(
      "/precios/valentina/hablar", { pantalla, mensaje, historial, contexto }, { timeout: 120_000 }),
};

/** Las pantallas de Precios donde Valentina contesta con su chat (además de Buscar precios y el gráfico). */
export type PantallaDeValentina = "listas" | "productos_ti";

/** Lo que tiene la persona a la vista, para que Valentina sepa de qué le hablan. En Listas de monitoreo:
 *  la pestaña, las listas abiertas, lo buscado en Relacionadas y el día del link de los cambios. En
 *  Productos Tienda Inglesa: lo buscado y los SKUs que se ven. */
export interface LoQueSeVeEnPrecios {
  pestana?: "mias" | "compartidas" | "relacionadas" | "finalizadas";
  abiertas?: number[];
  buscando?: string;
  cambios_desde?: string | null;
  buscado?: string;
  skus?: string[];
}

export interface PublicacionPrecio {
  tienda: string;
  nombre: string;
  marca: string | null;
  barcode: string | null;
}

/** Cómo se supo que es el mismo producto. */
export type ComoCoincide = "elegido" | "codigo" | "ia" | "modelo";

/** Si se usó a Valentina (la IA): no hizo falta (alcanzó el código), la persona no
 *  tiene el permiso, la usó, o falló (y se siguió por código de modelo). */
export type EstadoIA = "no_hizo_falta" | "sin_permiso" | "usada" | "fallo";

export interface MismoProductoResponse {
  codigo: string | null;
  coincidencias: { tienda: string; nombre: string; como: ComoCoincide }[];
  nuevos: (ProductoVivo & { como: ComoCoincide })[];
  sin_encontrar: string[];
  sin_tiempo: string[];
  // Las que no contestaron (no es «no está»): con el porqué.
  no_respondieron?: NoRespondio[];
  ia: EstadoIA;
  usage: AiTaskUsage;
}

export interface EquivalenteTiResponse {
  producto: ProductoTi | null;
  como: "codigo" | "ia" | "modelo" | null;
  ia: EstadoIA;
  usage: AiTaskUsage;
  /** De dónde salió el precio de Tienda (01/01/2027): el feed o su copia guardada. */
  origen?: OrigenCatalogoTi;
  actualizado?: string;
}

/**
 * De dónde sale lo de Tienda (01/01/2027): el feed del e-commerce, su copia
 * guardada en el Drive (cuando el feed no contesta) o la web de Tienda, por
 * SKU y sin precio (cuando no hay ninguno de los dos).
 */
export type OrigenCatalogoTi = "feed" | "copia" | "web";

// ── Productos de Tienda Inglesa (03/12/2026) ─────────────────────────────────
// El catálogo del e-commerce con precio y foto, de a 15. Las fotos se ven
// directo del servidor de fotos de Tienda Inglesa (img-src en next.config.mjs).
// Ver backend/app/services/productos_ti.py.

export interface ProductoTi {
  sku: string;
  nombre: string;
  moneda: string;
  precio: number | null;
  oferta: number | null;
  foto_chica: string | null;
  foto_grande: string | null;
  /** El código de barras, sin ceros adelante (03/12/2026, para «Comparar con Tienda Inglesa»). */
  gtin?: string | null;
  /** La marca del feed (03/12/2026, para «Buscar gemelos»). */
  marca?: string | null;
}

export interface BusquedaProductosTi {
  total: number;
  pagina: number;
  por_pagina: number;
  items: ProductoTi[];
  no_encontrados: string[];
  cantidad_no_encontrados: number;
  actualizado: string;
  /** null cuando sale de la web (no hay catálogo entero). */
  total_catalogo: number | null;
  origen?: OrigenCatalogoTi;
  /** Solo de la web: los SKUs por los que no contestó (no es «no están»). */
  sin_respuesta?: string[];
}

export const productosTiApi = {
  buscar: (q: string, pagina = 1) =>
    api.post<BusquedaProductosTi>("/productos-ti/buscar", { q, pagina }, { timeout: 90_000 }),
  // El ZIP con las fotos grandes de lo buscado (hasta 200), cada una con su SKU.
  fotos: (q: string) =>
    api.post<Blob>("/productos-ti/fotos", { q }, { responseType: "blob", timeout: 180_000 }),
  foto: (sku: string) =>
    api.get<Blob>(`/productos-ti/foto/${encodeURIComponent(sku)}`, { responseType: "blob", timeout: 60_000 }),
};

// ── La ficha (07/12/2026) ────────────────────────────────────────────────────
// El número propio de cada cadena para cada SKU de Tienda Inglesa: GDU (el
// mismo en Disco, Devoto y Géant), Ta-Ta, El Dorado… Ver
// backend/app/services/fichas.py.

export interface FilaFicha {
  /** «GDU» para Disco, Devoto y Géant; si no, la cadena. */
  grupo: string;
  tiendas: string[];
  /** El número del producto en esa cadena. */
  codigo: string;
  nombre: string;
  url: string | null;
  barcode: string | null;
  como: "persona" | "ia" | "foto" | "codigo" | "revisar" | "parecido";
  /** Se usa para buscar y relacionar sin preguntar (no es «para revisar» ni «por parecido»). */
  confirmada: boolean;
  coincidencia: number | null;
  actualizado_at: string | null;
}

export interface ResumenFicha {
  skus: number;
  cadenas: { grupo: string; total: number; por_como: Record<string, number> }[];
}

export const fichasApi = {
  de: (skus: string[]) =>
    api.get<{ fichas: Record<string, FilaFicha[]> }>("/fichas", { params: { skus: skus.join(",") } }),
  resumen: () => api.get<ResumenFicha>("/fichas/resumen"),
  // La ficha entera, como la planilla de pricing.
  excel: () => api.get<Blob>("/fichas/excel", { responseType: "blob", timeout: 180_000 }),
  // Solo administradores: el ficha.jsonl de la corrida masiva (backend/scripts/relacionar_todo.py).
  cargar: (archivo: File) => {
    const datos = new FormData();
    datos.append("archivo", archivo);
    return api.post<ResumenFicha & { cargadas: number; invalidas: number }>("/fichas/cargar", datos, {
      headers: { "Content-Type": "multipart/form-data" }, timeout: 300_000,
    });
  },
};

export interface CotizacionDolar {
  fecha:   string;
  compra:  number;
  venta:   number;
  fuente:  string;
}

// ---------------------------------------------------------------------------
// Listas de monitoreo + notificaciones
// ---------------------------------------------------------------------------

export interface WatchlistItem {
  id: number;
  watchlist_id: number;
  tienda: string;
  sku: string | null;
  nombre: string;
  termino_busqueda: string;
  url: string;
  /** null: no está cargado en su sucursal de referencia («No está cargado en esta sucursal»). */
  precio_actual: number | null;
  moneda: string;
  sucursal_id: string | null;
  sucursal_nombre: string | null;
  ultimo_chequeo: string | null;
  created_at: string | null;
  // Productos relacionados (03/12/2026): ver backend/app/services/relacionados.py.
  /** El precio sin oferta, si la cadena lo manda más alto que el que cobra. */
  precio_lista?: number | null;
  barcode?: string | null;
  /** A qué producto de Tienda Inglesa corresponde (la relación R-000123). */
  relacion_id?: number | null;
  /** 0-100: cuánto coincide con el de Tienda. */
  coincidencia?: number | null;
  /** «revisar»: Valentina dijo que es el mismo sin ver las dos fotos; lo tiene que mirar una persona.
   *  «foto»: mismo código y la misma foto (sin IA); «ficha»: el que dice la ficha de la cadena. */
  como?: "codigo" | "ia" | "parecido" | "a_mano" | "revisar" | "foto" | "ficha" | null;
  imagen?: string | null;
  /** Valentina vio que la foto es otra (para reclamarle al proveedor); null: no la miró. */
  foto_distinta?: boolean | null;
  /** El precio de antes del último cambio. */
  antes?: { precio: number; moneda: string; desde: string | null } | null;
}

export type WatchlistEstado = "activa" | "finalizada";

/** El producto de Tienda Inglesa de una relación, con su código interno. */
export interface Relacion {
  id: number;
  /** «R-000123»: el código de Core Tienda de la relación. */
  codigo: string;
  watchlist_id: number;
  ti_sku: string;
  ti_nombre: string;
  ti_marca: string | null;
  ti_moneda: string;
  ti_precio: number | null;
  ti_oferta: number | null;
  ti_foto: string | null;
  ti_gtin: string | null;
  /** Unidades de este producto en el surtido de la lista (sin el dato, 1): ver lib/precios/canasta.ts. */
  cantidad?: number;
  created_at: string | null;
  ultimo_chequeo: string | null;
}

/** Lo de una lista sin sus productos. */
export interface WatchlistEncabezado {
  id: number;
  nombre: string;
  created_at: string | null;
  fecha_inicio: string | null;
  fecha_fin: string | null;
  estado: WatchlistEstado;
  es_propia: boolean;
  compartida_por: string | null;
  /** «monitoreo» o «relacionada» (productos de Tienda con sus pares de las otras cadenas). */
  tipo?: "monitoreo" | "relacionada";
  /** La sucursal de referencia de cada cadena con sucursales (solo las relacionadas). */
  sucursales_referencia?: Record<string, string> | null;
  /** La campanita de la lista de quien la mira (08/12/2026; sin el dato, prendida). Ver lib/precios/avisos.ts. */
  avisos?: boolean;
  /** Lo que eligió distinto que la lista para cada producto de Tienda, por id de la relación. */
  avisos_relaciones?: Record<string, boolean>;
}

/** La lista entera, con sus productos (GET /watchlist/{id}: al abrirla). */
export interface WatchlistConItems extends WatchlistEncabezado {
  relaciones?: Relacion[];
  items: WatchlistItem[];
}

/** Los productos de una lista que se abrió: quedan en memoria mientras dure la página. */
export interface ProductosDeLista {
  items: WatchlistItem[];
  relaciones: Relacion[];
}

/**
 * La lista sin sus productos (GET /watchlist?livianas=true; Ivan, 09/12/2026:
 * una relacionada de 25.000 productos, «velocidad primero»): lo que pide su
 * encabezado cerrado, contado por el servidor. Ver lib/precios/livianas.ts.
 */
export interface ListaLiviana extends WatchlistEncabezado {
  /** Cuántos productos tiene («12 productos»). */
  cantidad_items: number;
  /** Cuántos productos de Tienda (relaciones): el botón del Excel. */
  cantidad_relaciones: number;
  /** Cuántos no tienen producto de Tienda: el botón «Relacionar con Tienda». */
  items_sin_relacion: number;
}

/** Lo que manda GET /watchlist?livianas=true. Un servidor de antes (mientras se
 *  actualiza) no conoce `livianas` y manda cada lista entera: ver separarListas. */
export type ListaDelServidor = WatchlistEncabezado & Partial<Omit<ListaLiviana, keyof WatchlistEncabezado>> &
  Partial<ProductosDeLista>;

/** Una página de una lista relacionada (GET /watchlist/{id}/pagina; 09/12/2026:
 *  abrir una de 32.740 productos entera tiró la API). Ver lib/precios/paginas.ts. */
export type PaginaDeLaLista = PaginaDeRelaciones<Relacion, WatchlistItem>;

/** El buscador de Relacionadas en el servidor: en qué listas está lo buscado. */
export interface BusquedaEnListas {
  q: string;
  /** Cada lista con lo buscado, con sus relaciones y sus productos de otras cadenas que coinciden. */
  listas: { id: number; relaciones: number[]; items: number[] }[];
}

/** Lo único que compara la estrellita de Buscar precios (las listas propias y activas). */
export interface ProductoSeguido {
  watchlist_id: number;
  tienda: string;
  sku: string | null;
  nombre: string;
  sucursal_id: string | null;
}

/** Lo que devuelve tocar una campanita: cómo quedaron las de esa lista. */
export interface AvisosDeLista {
  watchlist_id: number;
  avisos: boolean;
  avisos_relaciones: Record<string, boolean>;
}

export interface WatchlistHistorialFila {
  producto: string;
  tienda: string;
  precio: number;
  moneda: string;
  checked_at: string | null;
}

export interface UsuarioCompartible {
  id: number;
  email: string;
  full_name: string;
}

/** Un producto del aviso único de los cambios de precio (backend/app/services/aviso_de_precios.py). */
export interface ProductoDelAviso {
  id: number;
  nombre: string;
  tienda: string;
  sucursal_nombre: string | null;
  url: string;
  lista: string;
  /** El precio que se avisó y el de antes. */
  precio: number | null;
  moneda: string;
  antes: { precio: number; moneda: string } | null;
  cambio_el: string;
  /** Si después del aviso volvió a cambiar, el de hoy. */
  precio_hoy: number | null;
  moneda_hoy: string;
}

export interface ProductosDelAviso {
  total: number;
  suben: number;
  bajan: number;
  otros: number;
  /** Los días (de Uruguay) del primer y del último cambio. */
  desde: string | null;
  ultimo: string | null;
  pagina: number;
  paginas: number;
  por_pagina: number;
  productos: ProductoDelAviso[];
  /** Si parte del aviso está en el Drive del Escuadrón y no contestó (backend/app/services/historia.py). */
  aviso_historia?: string | null;
}

export interface Notificacion {
  id: number;
  tipo: string;
  mensaje: string;
  leida: boolean;
  watchlist_item_id: number | null;
  origen_tipo: string | null;
  origen_ref: string | null;
  created_at: string | null;
}

export const watchlistApi = {
  // Livianas (09/12/2026): cada lista sin sus productos; los de una, al abrirla.
  listar: () => api.get<ListaDelServidor[]>("/watchlist", { params: { livianas: true } }),
  /** Entera: las de monitoreo y «Mi surtido» (el servidor no arma una de más de 5.000 productos). */
  lista: (id: number) => api.get<WatchlistConItems>(`/watchlist/${id}`),
  /** Una página de una relacionada, con la búsqueda, los filtros y el orden (los resuelve el servidor). */
  pagina: (id: number, pedido: PedidoDePagina) =>
    api.get<PaginaDeLaLista>(`/watchlist/${id}/pagina`, { params: pedido, timeout: 60_000 }),
  buscar: (q: string) => api.get<BusquedaEnListas>("/watchlist/buscar", { params: { q } }),
  /** Con el link del mail de los cambios: cuántos productos de cada lista cambiaron desde ese día (y se avisaron). */
  cambios: (desde: string) =>
    api.get<{ desde: string; listas: Record<string, number> }>("/watchlist/cambios", { params: { desde } }),
  /** Los productos del aviso único de la campanita, por páginas. */
  productosDelAviso: (de: number, hasta: number, pagina: number) =>
    api.get<ProductosDelAviso>("/watchlist/cambios/productos", { params: { de, hasta, pagina } }),
  seguidos: () => api.get<ProductoSeguido[]>("/watchlist/seguidos"),
  crear: (nombre: string, fecha_fin?: string | null) =>
    api.post<WatchlistConItems>("/watchlist", { nombre, fecha_fin }),
  actualizar: (id: number, payload: { fecha_fin?: string | null; estado?: WatchlistEstado }) =>
    api.patch<ListaLiviana>(`/watchlist/${id}`, payload),
  eliminar: (id: number) => api.delete(`/watchlist/${id}`),
  agregarItem: (
    watchlistId: number,
    item: {
      tienda: string; sku: string | null; nombre: string; termino_busqueda: string; url: string;
      precio: number; moneda: string; sucursal_id?: string | null; sucursal_nombre?: string | null;
      precio_lista?: number | null; barcode?: string | null;
    },
  ) => api.post<WatchlistItem>(`/watchlist/${watchlistId}/items`, item),
  eliminarItem: (itemId: number) => api.delete(`/watchlist/items/${itemId}`),
  historial: (id: number) => api.get<WatchlistHistorialFila[]>(`/watchlist/${id}/historial`),
  usuariosCompartibles: () => api.get<UsuarioCompartible[]>("/watchlist/usuarios-compartibles"),
  listarCompartidos: (id: number) => api.get<UsuarioCompartible[]>(`/watchlist/${id}/compartidos`),
  compartir: (id: number, userId: number) => api.post(`/watchlist/${id}/compartir`, { user_id: userId }),
  dejarDeCompartir: (id: number, userId: number) => api.delete(`/watchlist/${id}/compartir/${userId}`),
  // La campanita de la lista: es de cada persona (también en una compartida).
  avisos: (id: number, avisos: boolean) => api.put<AvisosDeLista>(`/watchlist/${id}/avisos`, { avisos }),

  notificaciones: () => api.get<Notificacion[]>("/notificaciones"),
  notificacionesNoLeidasCount: () => api.get<{ count: number }>("/notificaciones/no-leidas/count"),
  marcarLeida: (id: number) => api.post(`/notificaciones/${id}/marcar-leida`),
  marcarTodasLeidas: () => api.post("/notificaciones/marcar-todas-leidas"),
};

// ---------------------------------------------------------------------------
// Productos relacionados (Ivan, 03/12/2026, pedido de Santiago de pricing):
// un producto de Tienda Inglesa con el mismo producto en las otras cadenas.
// Ver backend/app/api/routes/relacionados.py.
// ---------------------------------------------------------------------------

/** Un producto de otra cadena, como lo trae Buscar precios o una lista. */
export interface PublicacionGemelo {
  tienda: string;
  nombre: string;
  /** null: no está cargado en la sucursal de referencia. */
  precio: number | null;
  precio_lista?: number | null;
  moneda: string;
  sku: string | null;
  barcode?: string | null;
  marca?: string | null;
  url: string;
  sucursal_id?: string | null;
  sucursal_nombre?: string | null;
  termino?: string | null;
}

/** «Buscar parecido» (Mi surtido, 09/12/2026): lo que se ofrece de una cadena para un producto que le falta. */
export interface ParecidosResponse {
  relacion_id: number;
  tienda: string;
  /** Con qué se buscó: el nombre del de Tienda sin la marca ni el tamaño («suprema de pollo»). */
  termino: string;
  /** Hasta 6, con el precio de la sucursal de referencia de la lista (null si ahí no está) y su foto. */
  opciones: (PublicacionGemelo & { imagen?: string | null })[];
}

export interface GemelosResponse {
  ti: ProductoTi;
  candidatos: import("./precios/relacionados").CandidatoGemelo[];
  consultas: string[];
  /** «equivalente»: otra marca que sirve igual (non food, 09/12/2026); sin el dato, el mismo producto. */
  modo?: import("./precios/relacionados").ModoGemelos;
  /** Con «equivalente», las frases con que se buscó (las armó Valentina o salieron de las indicaciones). */
  frases?: string[];
  sin_encontrar: string[];
  sin_tiempo: string[];
  /** De las de sin_tiempo, las que dijeron por qué no contestaron (con su frase), desde el 29/12/2026. */
  no_respondieron?: NoRespondio[];
  ia: EstadoIA;
  usage: AiTaskUsage;
}

export interface OpcionTi extends ProductoTi {
  coincidencia: number;
  detalle: import("./precios/relacionados").DetalleCoincidencia;
}

export interface TiParaResponse {
  elegido: ProductoTi | null;
  como: "codigo" | "ia" | "parecido" | "ficha" | null;
  opciones: OpcionTi[];
  ia: EstadoIA;
  usage: AiTaskUsage;
}

export interface RelacionConItems {
  relacion: Relacion;
  items: WatchlistItem[];
}

export interface RelacionarListaResponse {
  relacionados: number;
  relaciones: string[];
  sin_par: string[];
  cantidad_sin_par: number;
  quedan: number;
  ia: EstadoIA;
  usage: AiTaskUsage;
}

export interface PrecioEnSucursal {
  item_id: number;
  sucursal_id: string;
  sucursal_nombre: string;
  esta: boolean;
  precio?: number;
  precio_lista?: number | null;
  moneda?: string;
}

export interface SucursalConPrecio {
  id: string;
  nombre: string;
  precio: number;
  precio_lista: number | null;
  moneda: string;
}

export interface CambioDeSucursal {
  watchlist_id: number;
  tienda: string;
  sucursal_id: string;
  sucursal_nombre: string;
  productos: number;
  movidos: number;
  sin_cargar: number;
  sucursales_referencia: Record<string, string>;
}

export interface CargaDeArchivo {
  watchlist_id: number;
  lista_nombre: string;
  relaciones: number;
  productos: number;
  para_revisar: number;
  invalidas: number;
  no_estan: string[];
  cantidad_no_estan: number;
  /** Los pares que el archivo dijo que estaban mal («quitar») y se sacaron de la lista. */
  quitados?: number;
}

export const relacionadosApi = {
  // Busca en las cadenas y Valentina mira las fotos: puede tardar ~45 s. Con
  // `modo` «equivalente», uno de otra marca que sirve igual, con las
  // `indicaciones` para Valentina (09/12/2026).
  gemelos: (
    ti_sku: string, incluir?: PublicacionGemelo | null, cadenas: string[] = [],
    opciones: { modo?: import("./precios/relacionados").ModoGemelos; indicaciones?: string | null } = {},
  ) =>
    api.post<GemelosResponse>("/relacionados/gemelos", {
      ti_sku, incluir: incluir ?? null, cadenas, ...pedidoDeGemelos(opciones.modo, opciones.indicaciones),
    }, { timeout: 120_000 }),
  tiPara: (producto: PublicacionGemelo) =>
    api.post<TiParaResponse>("/relacionados/ti-para", { producto }, { timeout: 90_000 }),
  tiBuscar: (q: string) => api.get<{ items: ProductoTi[] }>("/relacionados/ti-buscar", { params: { q }, timeout: 90_000 }),
  guardar: (payload: {
    ti_sku: string;
    watchlist_id?: number | null;
    nueva_lista?: string | null;
    /** `ia` / `por_que`: lo que había dicho Valentina de ese producto (para aprender si la persona la corrige). */
    productos: (PublicacionGemelo & { como?: string | null; imagen?: string | null; foto?: string | null; ia?: boolean | null; por_que?: string | null })[];
    /** Los que Valentina propuso y la persona destildó (para que aprenda: «no es el mismo»). */
    descartados?: { tienda: string; nombre: string; sku?: string | null; por_que?: string | null }[];
    item_ids?: number[];
    /** Un parecido de «Mi surtido» (otra marca u otro envase): entra «a mano» y no va a la ficha de cadenas. */
    parecido?: boolean;
  }) => api.post<RelacionConItems & { watchlist_id: number; lista_nombre: string }>("/relacionados", payload),
  // «Buscar parecido» en esa cadena para un producto de «Mi surtido» que le falta (búsqueda en vivo).
  parecidos: (relacionId: number, tienda: string) =>
    api.post<ParecidosResponse>(`/relacionados/${relacionId}/parecidos`, { tienda }, { timeout: 90_000 }),
  relacionarLista: (watchlistId: number) =>
    api.post<RelacionarListaResponse>(`/relacionados/lista/${watchlistId}`, {}, { timeout: 180_000 }),
  actualizar: (id: number) =>
    api.post<RelacionConItems & { al_dia: boolean }>(`/relacionados/${id}/actualizar`, {}, { timeout: 120_000 }),
  revisarFotos: (id: number) =>
    api.post<RelacionConItems & { ia: EstadoIA; usage: AiTaskUsage; resultados: { id: number; mismo: boolean; foto: string | null; por_que: string | null }[] }>(
      `/relacionados/${id}/fotos`, {}, { timeout: 120_000 }),
  borrar: (id: number) => api.delete(`/relacionados/${id}`),
  // La campanita de un producto de Tienda: manda sobre la de la lista.
  avisos: (id: number, avisos: boolean) => api.put<AvisosDeLista>(`/relacionados/${id}/avisos`, { avisos }),
  // Cuántas unidades de ese producto lleva el surtido de la lista (solo el dueño, con la lista activa).
  cantidad: (id: number, cantidad: number) =>
    api.put<{ watchlist_id: number; relacion_id: number; cantidad: number }>(`/relacionados/${id}/cantidad`, { cantidad }),
  // «Cargar relaciones (archivo)», solo administradores: el propuestas.jsonl
  // de la corrida masiva (backend/scripts/relacionar_todo.py) a una lista. Uno
  // grande va en partes (lib/precios/cargaEnPartes.ts): la `parte` de
  // `partes`, con las «para revisar» de las anteriores para el aviso final.
  cargarArchivo: (archivo: Blob, lista: string, enPartes?: { parte: number; partes: number; paraRevisarAntes: number }) => {
    const datos = new FormData();
    datos.append("archivo", archivo, archivo instanceof File ? archivo.name : "relaciones.jsonl");
    datos.append("lista", lista);
    if (enPartes) {
      datos.append("parte", String(enPartes.parte));
      datos.append("partes", String(enPartes.partes));
      datos.append("para_revisar_antes", String(enPartes.paraRevisarAntes));
    }
    return api.post<CargaDeArchivo>("/relacionados/cargar-archivo", datos, {
      headers: { "Content-Type": "multipart/form-data" }, timeout: 300_000,
    });
  },
  // «Buscar pares de una lista de SKUs» (09/12/2026; lib/precios/pares.ts):
  // los productos de Tienda de los SKU pegados y, de a UNO por pedido, sus
  // pares a una lista relacionada (lo que ya se sabe se copia; lo demás se
  // busca en vivo en las cadenas, sin Valentina: dos o tres minutos; lo que
  // a los 200 s no empezó queda como «no contestó» y el pedido entero corta a
  // los 300 s: pares_de_skus.TOPE_BUSQUEDA_SEG y TOPE_PEDIDO_SEG. Sin contar
  // el rato en que la tanda se corre porque busca una persona: por eso la
  // espera acá es larga).
  paresProductos: (skus: string[]) =>
    api.post<{ items: ProductoTi[]; no_estan: string[] }>("/relacionados/pares/productos", { skus }, { timeout: 90_000 }),
  pares: (pedido: { sku: string; watchlist_id: number | null; lista: string }) =>
    api.post<import("./precios/pares").ResultadoDelSku>("/relacionados/pares", pedido, { timeout: 900_000 }),
  // El selector de sucursal de cada producto relacionado: las sucursales de la
  // cadena y el precio en la elegida, pedido en vivo (no se guarda).
  sucursales: (tienda: string) =>
    api.get<{ tienda: string; sucursales: { id: string; nombre: string }[] }>("/relacionados/sucursales", { params: { tienda } }),
  precioEnSucursal: (itemId: number, sucursalId: string) =>
    api.get<PrecioEnSucursal>(`/relacionados/items/${itemId}/sucursal/${encodeURIComponent(sucursalId)}`, { timeout: 40_000 }),
  // Las sucursales donde está cargado ese producto, con su precio (GDU: un
  // solo pedido; Ta-Ta y El Dorado: sus regiones en paralelo).
  sucursalesDelItem: (itemId: number) =>
    api.get<{ item_id: number; referencia: string | null; sucursales: SucursalConPrecio[] }>(
      `/relacionados/items/${itemId}/sucursales`, { timeout: 60_000 }),
  // La sucursal de referencia de una cadena en la lista: mueve todos sus
  // productos a la nueva, con su precio (sin aviso ni «antes»).
  cambiarSucursalReferencia: (watchlistId: number, tienda: string, sucursalId: string) =>
    api.put<CambioDeSucursal>(`/relacionados/lista/${watchlistId}/sucursal-referencia`,
      { tienda, sucursal_id: sucursalId }, { timeout: 180_000 }),
  // «Mi surtido» en una zona (Centro o Carrasco; Ivan, 09/12/2026): Disco,
  // Devoto y Géant en su sucursal cercana, con el precio de cada producto ahí.
  // Todo el surtido en un pedido a GDU (no uno por producto).
  surtidoEnZona: (watchlistId: number, zona: Zona) =>
    api.get<SurtidoEnLaZona & { watchlist_id: number; zona_nombre: string }>(
      `/relacionados/lista/${watchlistId}/zona/${zona}`, { timeout: 60_000 }),
  // La foto de una publicación de otra cadena, achicada por el servidor: la
  // página solo deja ver directo las fotos de Tienda Inglesa (img-src).
  foto: (url: string) =>
    api.get<Blob>("/relacionados/foto", { params: { url }, responseType: "blob", timeout: 30_000 }),
  // Lo que la base viva de productos propone como par de las relaciones de la página que se ve (31/12/2026;
  // lib/precios/sugerencias.ts): `relaciones`, sus ids separados por comas. «Es el mismo» se guarda con `guardar`.
  sugerencias: (watchlistId: number, relaciones: string) =>
    api.get<{ sugerencias: import("./precios/sugerencias").SugerenciasPorRelacion }>(
      `/relacionados/lista/${watchlistId}/sugerencias`, { params: { relaciones }, timeout: 15_000 }),
  // «No es»: queda en la base que no es el mismo (no se vuelve a proponer y Buscar precios lo aprende).
  noEs: (relacionId: number, productoId: string) =>
    api.post<{ relacion_id: number; producto_id: string }>(`/relacionados/${relacionId}/no-es`, { producto_id: productoId }),
  // «Buscar gemelos», antes de ir a las cadenas (02/01/2027): lo que la base viva ya dio por el mismo producto que ese
  // SKU. Con `watchlistId` (la lista donde se guarda), sin lo que esa relación ya tiene. Nunca guarda nada.
  deLaBase: (tiSku: string, watchlistId: number | null = null) =>
    api.get<{ ti_sku: string; productos: import("./precios/sugerencias").SugerenciaDeLaBase[] }>("/relacionados/de-la-base", {
      params: { ti_sku: tiSku, ...(watchlistId !== null ? { watchlist_id: watchlistId } : {}) }, timeout: 10_000,
    }),
  // «Es el mismo» en un par «para revisar»: queda confirmado por la persona (la lista, la ficha y la base viva).
  esElMismo: (itemId: number) =>
    api.post<RelacionConItems & { watchlist_id: number; lista_nombre: string }>(`/relacionados/items/${itemId}/es-el-mismo`),
};

// ---------------------------------------------------------------------------
// Admin — audit log y uso/costo de IA
// ---------------------------------------------------------------------------

export interface AuditLogEntry {
  id: number;
  user_id: number | null;
  user_email: string | null;
  action: string;
  resource: string | null;
  resource_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string | null;
}

export interface AiUsageByKey {
  cost_usd: number;
}

export interface AiUsageSummary {
  date_from: string;
  date_to: string;
  total_cost_usd: number;
  total_input_tokens: number;
  total_output_tokens: number;
  by_provider: ({ provider: string } & AiUsageByKey)[];
  by_feature: ({ feature: string } & AiUsageByKey)[];
  by_user: ({ user_id: number | null; user_email: string | null } & AiUsageByKey)[];
  daily: ({ date: string } & AiUsageByKey)[];
  /** Si lo viejo está en el Drive del Escuadrón y no contestó (backend/app/services/historia.py); si no, null. */
  aviso_historia?: string | null;
}

export interface UserStats {
  login_count: number;
  last_login_at: string | null;
  last_login_ip: string | null;
  cenefas_generated_count: number;
  ai_cost_last_30d_usd: number;
  account_created_at: string | null;
}

export const adminApi = {
  auditLog: (limit = 50, offset = 0, userId?: number) =>
    api.get<AuditLogEntry[]>("/admin/audit-log", { params: { limit, offset, user_id: userId } }),
  aiUsageSummary: (dateFrom?: string, dateTo?: string, userId?: number) =>
    api.get<AiUsageSummary>("/admin/ai-usage/summary", { params: { date_from: dateFrom, date_to: dateTo, user_id: userId } }),
  userStats: (userId: number) =>
    api.get<UserStats>(`/admin/users/${userId}/stats`),
};

// ---------------------------------------------------------------------------
// Redexpress — planilla de pedidos
// ---------------------------------------------------------------------------

export interface PlanillaRow {
  id: number;
  local_nombre: string;
  year: number;
  month: number;
  a4_oferta_vertical: number | null;
  cenefa_oferta_x3: number | null;
  pinchos: number | null;
  afiche_54x74: number | null;
  cenefa_valle_del_sol: number | null;
  cenefa_supremo_hogar: number | null;
  bombas_3xa4: number | null;
  bombas_a4: number | null;
  bombas_74x54: number | null;
  pinchos_bombas: number | null;
  sticker_valle_del_sol: number | null;
  sticker_carne: number | null;
  cenefas_preciazos: number | null;
  cenefas_a4_preciazos: number | null;
  afiche_super_ahorro: number | null;
  afiche_grande_preciazos: number | null;
  pinchos_dias_expres: number | null;
  hojas_amarillas: string | null;
  otros: string | null;
  /** Valores de las columnas que agregó quien arma la planilla del mes (clave -> valor). */
  extras?: Record<string, number | string | null>;
  confirmado: boolean;
  confirmed_at: string | null;
  updated_at: string | null;
  can_edit: boolean;
}

export const redexpresApi = {
  getMeses: () => api.get<{ year: number; month: number }[]>("/redexpres/meses"),
  crearMes: (year: number, month: number) => api.post("/redexpres/meses", { year, month }),
  getPlanilla: (year: number, month: number) =>
    api.get<PlanillaRow[]>(`/redexpres/planilla/${year}/${month}`),
  getMiPlanilla: (year: number, month: number, local?: string) =>
    api.get<PlanillaRow[]>(`/redexpres/mi-planilla/${year}/${month}`, {
      params: local ? { local } : undefined,
    }),
  getLocales: () =>
    api.get<{ local_nombre: string; user_ids: number[] }[]>("/redexpres/locales"),
  getEstructura: (year: number, month: number) =>
    api.get<{ estructura: { grupos: any[] }; puede_editar: boolean }>(`/redexpres/estructura/${year}/${month}`),
  putEstructura: (year: number, month: number, estructura: { grupos: any[] }) =>
    api.put(`/redexpres/estructura/${year}/${month}`, { estructura }),
  // `timeout` lo pasa Mi pedido: un guardado colgado ya no traba los que vienen
  // atrás en la fila (la Planilla lo llama sin él, como siempre).
  updateRow: (year: number, month: number, local_nombre: string, data: Partial<PlanillaRow>, opciones?: { timeout?: number }) =>
    api.patch<PlanillaRow>(`/redexpres/planilla/${year}/${month}/${encodeURIComponent(local_nombre)}`, data, opciones),
  // El mismo guardado, para cuando el local cierra o recarga la pestaña (H-208):
  // con `keepalive` el navegador lo termina de mandar aunque la página ya no
  // esté. Va con fetch porque axios no lo permite; nadie lee la respuesta.
  updateRowAlSalir: (year: number, month: number, local_nombre: string, data: Partial<PlanillaRow>) =>
    fetch(`${BASE_URL}/redexpres/planilla/${year}/${month}/${encodeURIComponent(local_nombre)}`, {
      method: "PATCH",
      keepalive: true,
      credentials: "include",
      headers: { "Content-Type": "application/json", ...authHeader() },
      body: JSON.stringify(data),
    }).catch(() => undefined),
  confirmar: (year: number, month: number, local_nombre: string) =>
    api.post(`/redexpres/planilla/${year}/${month}/${encodeURIComponent(local_nombre)}/confirmar`),
  desconfirmar: (year: number, month: number, local_nombre: string) =>
    api.post(`/redexpres/planilla/${year}/${month}/${encodeURIComponent(local_nombre)}/desconfirmar`),
  getAsignaciones: () => api.get("/redexpres/asignaciones"),
  createAsignacion: (user_id: number, local_nombre: string) =>
    api.post("/redexpres/asignaciones", { user_id, local_nombre }),
  deleteAsignacion: (id: number) => api.delete(`/redexpres/asignaciones/${id}`),
};

// ---------------------------------------------------------------------------
// Calendario
// ---------------------------------------------------------------------------
// El calendario guardaba en localStorage: cada navegador tenía su copia y el
// servidor no sabía que existiera ninguna acción. Con esto el mes vive en la
// base, lo ve todo el mundo igual y el aviso de los 10 días tiene de dónde
// leer.

/** Lo que contesta cada escritura del calendario: la revisión en que quedó. */
type CalendarioEscrito = { id?: string; rev?: number; yaExistia?: boolean };

/** Lo que contesta la copia de una acción a otra fecha (ver copiar_barra en el backend). */
export type CalendarioCopia = CalendarioEscrito & {
  /** La acción nueva entera, como la trae /datos: se pone en pantalla sin bajarse todo. */
  barra?: unknown;
  copiadas?: { piezas: number; tareas: number; avisos: number };
  /** Tareas que no se copiaron porque quien copió no puede cargar tareas. */
  tareasSinPermiso?: number;
  /** Tareas copiadas sin responsable: esa persona ya no abre ese mundo, o
   *  ahora es de una agencia y la tarea es de Tienda (19/11/2026). */
  sinResponsable?: number;
  /** Personas sacadas de los avisos, por lo mismo: ya no abren ese mundo, o
   *  ahora son de una agencia (21/11/2026: los avisos son internos). */
  destinatariosQuitados?: number;
  /** Avisos que no se copiaron porque se quedaban sin nadie. */
  avisosSinNadie?: number;
  /** A cuántas personas les llegó el aviso de sus tareas (uno por persona). */
  avisados?: number;
  /** Avisos que con la fecha nueva ya tocaban y salieron en el momento. */
  enviadosAhora?: number;
};

/**
 * El calendario, una barra por vez. Hasta el 28/09/2026 se subía el mes entero
 * y dos personas editando el mismo mes se pisaban; ahora cada llamada toca solo
 * lo que cambió. Ver backend/app/api/routes/calendario.py.
 */
/** Cuánto se espera al servidor en cada llamada del calendario. Sin tope, un
 *  pedido colgado congelaba la sincronización (nada más se actualizaba) sin
 *  ningún aviso. Pasado el tope cuenta como "sin conexión" y el cambio queda
 *  pendiente (ver escribir en lib/calendario/store.ts). Solo el calendario:
 *  cenefas o el análisis con IA tardan más a propósito. */
const ESPERA = { timeout: 15_000 };

export const calendarioApi = {
  /** Mi agenda: el calendario de Outlook o Google de quien pregunta (solo el suyo).
   *  Leer el link puede tardar: el servidor lo baja y lo entiende en el momento. */
  miAgenda: () => api.get<MiAgenda>("/calendario/mi-agenda", { timeout: 30_000 }),
  conectarAgenda: (url: string) => api.put<MiAgenda>("/calendario/mi-agenda", { url }, { timeout: 30_000 }),
  actualizarAgenda: () => api.post<MiAgenda>("/calendario/mi-agenda/actualizar", {}, { timeout: 30_000 }),
  desconectarAgenda: () => api.delete<MiAgenda>("/calendario/mi-agenda", ESPERA),
  /** Todo el calendario, o `sinCambios` si sigue en la revisión `rev`. */
  traerDatos: (mundo: string, rev?: number | null) =>
    api.get<{
      rev: number; mundo?: string; sinCambios?: boolean; barras?: any[]; posicionesRM?: Record<string, number[]>; plantillas?: any[];
      /** Cuenta externa: `rev` es la huella de lo que ve, no un contador (ver store.ts). */
      opaca?: boolean;
    }>(
      "/calendario/datos", { ...ESPERA, params: rev == null ? { mundo } : { mundo, rev } }),
  /** A quién se le puede mandar un aviso o asignar una tarea en ese mundo. Una
   *  cuenta externa (la agencia) viene marcada, con su empresa: se le pueden
   *  asignar tareas, pero no avisos ni aprobar. */
  personas: (mundo: string) =>
    api.get<{ id: number; nombre: string; externo?: boolean; empresa?: string | null }[]>(
      "/calendario/personas", { ...ESPERA, params: { mundo } }),

  crearTarea: (barraId: string, tarea: unknown) =>
    api.post<CalendarioEscrito & { avisados?: number }>(
      `/calendario/barras/${encodeURIComponent(barraId)}/tareas`, tarea, ESPERA),
  /** Una tarjeta sin acción, desde Tableros (24/11/2026): como una tarea
   *  nueva, más el mundo. Ver backend/app/services/sin_accion.py. */
  crearTarjeta: (tarjeta: unknown) =>
    api.post<CalendarioEscrito & { avisados?: number; titulo?: string; yaExistia?: boolean }>(
      "/calendario/tarjetas", tarjeta, ESPERA),
  cambiarTarea: (id: string, cambios: unknown) =>
    api.patch<CalendarioEscrito & { avisados?: number }>(`/calendario/tareas/${encodeURIComponent(id)}`, cambios, ESPERA),
  borrarTarea: (id: string) => api.delete<CalendarioEscrito>(`/calendario/tareas/${encodeURIComponent(id)}`, ESPERA),
  /** Unas tareas hermanas en el orden nuevo (arrastradas, 20/11/2026). */
  ordenarTareas: (barraId: string, ids: string[]) =>
    api.put<CalendarioEscrito>(`/calendario/barras/${encodeURIComponent(barraId)}/tareas/orden`, { ids }, ESPERA),
  /** Lo que tengo asignado, en todos mis mundos, con la acción de cada tarea. */
  misTareas: () => api.get<any[]>("/calendario/mis-tareas", ESPERA),
  /** El catálogo de tipos de tarea (Banners, Cenefas…) con sus opciones y medidas. */
  tiposDeTarea: () => api.get<TipoDeTarea[]>("/calendario/tipos-de-tarea", ESPERA),
  /** La nomenclatura de lo que entrega la agencia (31/12/2026): los códigos de
   *  cada material y cada pieza con su medida y formato, y ejemplos. Sale del
   *  catálogo; la usan la guía del tablero y el formulario de entrega. */
  nomenclatura: () => api.get<TablaDeNomenclatura>("/calendario/nomenclatura", ESPERA),
  /** En qué mundo está una acción (para abrir su ficha desde un aviso). */
  /** Los tres tableros a los que va una pieza (17/11/2026). */
  tableros: (mundo: string) =>
    api.get<{ nombre: string; cuentas: number }[]>("/calendario/tableros", { params: { mundo } }),
  ubicar: (barraId: string) =>
    api.get<{ id: string; mundo: string; desde: string }>(`/calendario/ubicar/${encodeURIComponent(barraId)}`, ESPERA),

  crearBarra: (barra: unknown) => api.post<CalendarioEscrito>("/calendario/barras", barra, ESPERA),
  /** `tareasMovidas`: cuántas tareas de plantilla se corrieron con la acción. */
  cambiarBarra: (id: string, cambios: unknown) =>
    api.patch<CalendarioEscrito & { tareasMovidas?: number }>(`/calendario/barras/${encodeURIComponent(id)}`, cambios, ESPERA),
  borrarBarra: (id: string) => api.delete<CalendarioEscrito>(`/calendario/barras/${encodeURIComponent(id)}`, ESPERA),
  /** Una acción nueva a partir de `desde`, con todo lo de `barraId`. El id lo
   *  pone el front, como al crear una: un reintento no la duplica. */
  copiarBarra: (barraId: string, copia: { id: string; desde: string; nombre?: string; carril?: number }) =>
    api.post<CalendarioCopia>(`/calendario/barras/${encodeURIComponent(barraId)}/copiar`, copia, ESPERA),

  agregarPieza: (barraId: string, pieza: unknown) =>
    api.post<CalendarioEscrito>(`/calendario/barras/${encodeURIComponent(barraId)}/piezas`, pieza, ESPERA),
  cambiarPieza: (id: string, cambios: unknown) =>
    api.patch<CalendarioEscrito>(`/calendario/piezas/${encodeURIComponent(id)}`, cambios, ESPERA),
  quitarPieza: (id: string) => api.delete<CalendarioEscrito>(`/calendario/piezas/${encodeURIComponent(id)}`, ESPERA),

  configurarAviso: (barraId: string, aviso: { id: string; diasAntes: number; destinatarios: number[]; piezaId?: string | null }) =>
    api.post<CalendarioEscrito & { enviadosAhora?: number }>(
      `/calendario/barras/${encodeURIComponent(barraId)}/avisos`, aviso, ESPERA),
  quitarAviso: (id: string) => api.delete<CalendarioEscrito>(`/calendario/avisos/${encodeURIComponent(id)}`, ESPERA),

  /** Crea o reemplaza entera una plantilla de tareas (el id lo genera el front). */
  guardarPlantilla: (id: string, plantilla: unknown) =>
    api.put<CalendarioEscrito>(`/calendario/plantillas/${encodeURIComponent(id)}`, plantilla, ESPERA),
  borrarPlantilla: (id: string) =>
    api.delete<CalendarioEscrito>(`/calendario/plantillas/${encodeURIComponent(id)}`, ESPERA),
  /** Crea en la acción las tareas de la plantilla. `ids`: el id nuevo de cada tarea de la plantilla.
   *  `agenciasSinCuentas`: las agencias de la plantilla que no tienen ninguna cuenta (sus tarjetas no las ve nadie de afuera). */
  aplicarPlantilla: (barraId: string, datos: { plantillaId: string; ids: Record<string, string> }) =>
    api.post<CalendarioEscrito & { creadas?: number; avisados?: number; sinAsignar?: number; tarjetas?: number; agenciasSinCuentas?: string[] }>(
      `/calendario/barras/${encodeURIComponent(barraId)}/plantilla`, datos, ESPERA),

  /** Guarda las posiciones de RM de un mes y avisa a quien lleva Retail Media. */
  moverPosicionesRM: (clave: string, posiciones: number[]) =>
    api.put<CalendarioEscrito & { avisados: number }>(`/calendario/posiciones-rm/${clave}`, { posiciones }, ESPERA),
};

// ---------------------------------------------------------------------------
// Foto de colocación
// ---------------------------------------------------------------------------
// Promo le pide a los locales una foto de cómo quedó la cartelería de una
// acción; el local la saca con el teléfono y la sube; promo la aprueba o la
// devuelve. Ver backend/app/api/routes/colocacion.py.

export type { EstadoColocacion, EstadoVisibleColocacion };

export interface FotoColocacion {
  id: number;
  ancho: number;
  alto: number;
  /** Estaba cuando la devolvieron: se borra cuando el local manda la nueva. */
  devuelta: boolean;
  subidaAt: string | null;
}

export interface ResumenColocacion {
  total: number;
  pendientes: number;
  enviadas: number;
  aprobadas: number;
  devueltas: number;
  atrasadas: number;
  /** El de las aprobadas. */
  porcentaje: number;
}

/** Un local en el tablero de promo. */
export interface LocalColocacion {
  id: number;
  local: string;
  estado: EstadoColocacion;
  visible: EstadoVisibleColocacion;
  /** Mandó la foto después del día límite. */
  tarde: boolean;
  comentario: string | null;
  enviadaAt: string | null;
  revisadoAt: string | null;
  revisadoPor: string | null;
  fotos: FotoColocacion[];
}

export interface PedidoColocacion {
  id: number;
  tipoLocal: string;
  limite: string;
  indicacion: string | null;
  creadoPor: string | null;
  createdAt: string | null;
  resumen: ResumenColocacion;
  locales: LocalColocacion[];
}

export interface TableroColocacion {
  accion: { id: string; mundo: string; nombre: string; desde: string; hasta: string };
  hoy: string;
  tipoLocal: string | null;
  disponibles: string[];
  limitePorDefecto: string;
  pedido: PedidoColocacion | null;
}

/** Lo que ve el local de un pedido: la acción (solo nombre y fechas) y lo suyo. */
export interface MiPedidoColocacion {
  id: number;
  local: string;
  estado: EstadoColocacion;
  visible: EstadoVisibleColocacion;
  comentario: string | null;
  limite: string;
  indicacion: string | null;
  accion: { nombre: string; desde: string; hasta: string };
  fotos: FotoColocacion[];
  puedeSubir: boolean;
  quedan: number;
}

export interface FilaResumenColocacion {
  pedidoId: number;
  accion: { id: string; nombre: string; color: string | null; desde: string; hasta: string };
  limite: string;
  indicacion: string | null;
  resumen: ResumenColocacion;
  atrasados: string[];
}

export const colocacionApi = {
  disponibles: (mundo: string) =>
    api.get<{ mundo: string; tipoLocal: string | null; locales: string[] }>("/colocacion/disponibles", { params: { mundo } }),
  resumen: (mundo: string) =>
    api.get<{
      mundo: string; hoy: string; tipoLocal: string | null;
      abiertas: FilaResumenColocacion[]; completas: FilaResumenColocacion[];
      espacio: { ocupadoMb: number; topeMb: number; retencionDias: number };
    }>("/colocacion/resumen", { params: { mundo } }),
  tablero: (barraId: string) =>
    api.get<TableroColocacion>(`/colocacion/acciones/${encodeURIComponent(barraId)}`),
  pedir: (barraId: string, datos: { locales: string[] | null; limite: string | null; indicacion: string | null }) =>
    api.post<{ rev: number; avisados: number; pedido: PedidoColocacion }>(
      `/colocacion/acciones/${encodeURIComponent(barraId)}`, datos),
  cambiarPedido: (pedidoId: number, cambios: { locales?: string[]; limite?: string; indicacion?: string | null }) =>
    api.patch<{ rev: number; avisados: number; pedido: PedidoColocacion }>(`/colocacion/pedidos/${pedidoId}`, cambios),
  cancelarPedido: (pedidoId: number) => api.delete<{ rev: number }>(`/colocacion/pedidos/${pedidoId}`),
  aprobar: (localId: number) => api.post<LocalColocacion>(`/colocacion/locales/${localId}/aprobar`),
  devolver: (localId: number, comentario: string) =>
    api.post<LocalColocacion>(`/colocacion/locales/${localId}/devolver`, { comentario }),

  misFotos: () =>
    api.get<{ locales: string[]; pedidos: MiPedidoColocacion[]; maxFotos: number }>("/colocacion/mis-fotos"),
  /** Sube una foto ya achicada (ver lib/colocacion/imagen.ts), con su miniatura. */
  subir: (localId: number, foto: Blob, miniatura: Blob, onProgreso?: (fraccion: number) => void) => {
    const datos = new FormData();
    datos.append("foto", foto, "foto.jpg");
    datos.append("miniatura", miniatura, "miniatura.jpg");
    return api.post<MiPedidoColocacion>(`/colocacion/locales/${localId}/fotos`, datos, {
      headers: { "Content-Type": "multipart/form-data" },
      // Con mala señal una foto puede tardar: un minuto antes de darla por perdida.
      timeout: 60_000,
      onUploadProgress: (e) => { if (onProgreso && e.total) onProgreso(e.loaded / e.total); },
    });
  },
  sacarFoto: (fotoId: number) => api.delete<MiPedidoColocacion>(`/colocacion/fotos/${fotoId}`),
  /** La imagen como Blob: va con la sesión en el header, así que no puede ser un
   *  <img src> directo. El navegador la guarda en su caché (el servidor dice
   *  "private, immutable"), así que la segunda vez no viaja. */
  imagen: (fotoId: number, tamano: "mini" | "grande") =>
    api.get<Blob>(`/colocacion/fotos/${fotoId}`, { params: { tamano }, responseType: "blob" }),
};

/** Cómo quedó un archivo al mandarlo (02/12/2026): el nombre que le puso la
 *  plataforma, el SKU, la pieza del pedido y si coincide con alguna medida.
 *  Con la nomenclatura (31/12/2026), su código y su control. */
export type ArchivoEnviado = {
  nombre: string; sku: string | null; pieza: string | null; coincide: boolean | null
  codigo?: string | null; nomenclatura?: NomenclaturaDeArchivo | null
};

// ---------------------------------------------------------------------------
// Entregas por fases (ver backend/app/api/routes/entregas.py)
// ---------------------------------------------------------------------------
// La agencia sube versiones de una pieza y los aprobadores las aprueban o las
// devuelven con marcas. Las imágenes NO vienen con la tarea: se piden de a
// una (`imagen`), con la sesión, y el front arma una URL local.

export const entregasApi = {
  /** Que la tarea lleve entregas (o cambiarle el pedido, las fases o los
   *  aprobadores). Lo que no se manda queda como está (H-054, 30/12/2026):
   *  para que una tarea empiece a llevarlas, van las fases y los aprobadores. */
  configurar: (tareaId: string, datos: {
    tipoPieza: TipoPieza; brief?: Record<string, string | number>; aprobadores?: number[];
    fases?: { id?: string | null; nombre: string }[];
    /** Cada archivo lleva el SKU del producto (02/12/2026); sin mandarlo, no cambia. */
    pideSku?: boolean;
    /** Lo que se pidió, con los campos con que se creó la tarjeta: lo
     *  tildado, sus datos, lo escrito (sin el pedido adelante) y cuándo vence.
     *  Solo lo que cambió; `detalle` y `vence` en null, sacarlos. */
    pedido?: {
      opciones?: string[]; detalles?: Record<string, string>; detalle?: string | null; vence?: string | null;
    };
  }) =>
    api.put<CalendarioEscrito & { entrega: ResumenEntrega; avisados?: number }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/entregas`, datos, ESPERA),
  quitar: (tareaId: string) =>
    api.delete<CalendarioEscrito>(`/calendario/tareas/${encodeURIComponent(tareaId)}/entregas`, ESPERA),
  detalle: (tareaId: string) =>
    api.get<DetalleEntregas>(`/calendario/tareas/${encodeURIComponent(tareaId)}/entregas`, ESPERA),
  /** Lo mismo, pero si la tarjeta no cambió desde `huella` vuelve solo
   *  `{ sinCambios: true }` (la tarjeta abierta pregunta cada tanto). */
  detalleSiCambio: (tareaId: string, huella: string) =>
    api.get<DetalleEntregas | { huella: string; sinCambios: true }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/entregas`, { ...ESPERA, params: { huella } }),
  /** La persona abrió la tarjeta: SUS avisos de la campanita de esta tarjeta
   *  quedan leídos (H-111, 26/11/2026). Vuelve cuántos marcó y el número de
   *  la campanita ya al día, para cambiarlo en el acto. */
  avisosLeidos: (tareaId: string) =>
    api.post<{ marcados: number; noLeidos: number }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/avisos-leidos`, undefined, ESPERA),
  /** Una ronda, con sus imágenes (y las miniaturas) en el mismo pedido. Si
   *  vino un ZIP, `zip.guardado` dice si se guardó (sin lugar, no) y
   *  `zip.sumadas` cuántas imágenes de la ronda sacó de él el servidor.
   *  Puede tardar (fotos desde el teléfono, un ZIP de 40 MB): se espera
   *  según lo que se sube, 180 s más 1 s por cada 100 KB (`esperaDeEntrega`,
   *  revisión del 19/11/2026; antes eran 180 s fijos). */
  entregar: (tareaId: string, form: FormData, onProgreso?: (fraccion: number) => void) =>
    api.post<CalendarioEscrito & {
      ronda: number; entrega: ResumenEntrega;
      /** La versión que esta reemplazó, si esperaba revisión (25/11/2026, ir y venir). */
      reemplazo?: number | null;
      /** Cómo quedó cada archivo (02/12/2026; un servidor de antes no lo manda). */
      archivos?: ArchivoEnviado[];
      zip?: {
        nombre: string; tamano: number; guardado: boolean; sumadas: number; archivos: string[]; ignorados: string[];
        /** El nombre con el que se subió y si los de adentro quedaron renombrados (02/12/2026). */
        nombreOriginal?: string | null; renombrado?: boolean | null;
      } | null;
    }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/versiones`, form, {
        timeout: esperaDeEntrega(pesoDelFormulario(form)),
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (e) => { if (onProgreso && e.total) onProgreso(e.loaded / e.total); },
      }),
  /** Antes de entregar (20/11/2026): la IA mira si con estas imágenes se ven
   *  hechos los cambios pedidos. Tarda hasta un minuto (el servidor corta a
   *  los 100 s y contesta "no-disponible"); `signal` es "Mandar sin esperar". */
  /** Sumar imágenes a la versión que espera revisión, sin mandar otra (25/11/2026). */
  sumarArchivos: (versionId: string, form: FormData, onProgreso?: (fraccion: number) => void) =>
    api.post<CalendarioEscrito & {
      ronda: number; sumadas: number; entrega: ResumenEntrega; avisados: number; faltan: string[] | null;
      archivos?: ArchivoEnviado[];
    }>(
      `/calendario/versiones/${encodeURIComponent(versionId)}/archivos`, form, {
        timeout: esperaDeEntrega(pesoDelFormulario(form)),
        headers: { "Content-Type": "multipart/form-data" },
        onUploadProgress: (e) => { if (onProgreso && e.total) onProgreso(e.loaded / e.total); },
      }),
  controlPrevio: (tareaId: string, form: FormData, signal?: AbortSignal) =>
    api.post<ControlPrevio>(`/calendario/tareas/${encodeURIComponent(tareaId)}/control-previo`, form, {
      timeout: 130_000 + Math.round(pesoDelFormulario(form) / 100_000) * 1_000,
      signal,
      headers: { "Content-Type": "multipart/form-data" },
    }),
  decidir: (versionId: string, datos: {
    decision: TipoDecision; comentario?: string | null;
    /** `observacionIA`: si la marca salió de una observación de la IA ("Hacer marca"). */
    marcas: { imagenId: string; x: number; y: number; texto: string; observacionIA?: string | null }[];
    /** Solo para el equipo: la agencia nunca la ve (el servidor no se la manda). */
    notaInterna?: string | null;
    /** Imagen por imagen (31/12/2026): uno por archivo del envío, también lo
     *  arrastrado. Sin la lista se decide sobre todo el envío, como antes. */
    veredictos?: { archivoId: string; veredicto: "aprobada" | "cambios"; comentario: string | null }[] | null;
  }) =>
    api.post<CalendarioEscrito & { resultado: string; entrega: ResumenEntrega }>(
      `/calendario/versiones/${encodeURIComponent(versionId)}/decision`, datos, ESPERA),
  /** La historia de una pieza (31/12/2026, el reloj de cada imagen): cada vez
   *  que se mandó, cómo quedó, sus marcas y lo que se le escribió. */
  historialDeArchivo: (archivoId: string) =>
    api.get<HistorialDeArchivo>(`/calendario/archivos/${encodeURIComponent(archivoId)}/historial`, ESPERA),
  /** Un comentario en la tarjeta (17/11/2026), al costado como en Trello.
   *  Desde el 01/12/2026, respondiendo a otro (`respuestaA`) y con los ids
   *  de los mencionados con @ (el servidor los vuelve a controlar). */
  comentar: (tareaId: string, datos: DatosDeComentario) =>
    api.post<{ id: string; comentario: ComentarioDeTarjeta; avisados: number }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/comentarios`, datos, ESPERA),
  /** Lo mismo con archivos (01/12/2026): el sistema de adjuntos del pedido,
   *  hasta 10 MB cada uno. Se espera según lo que se sube, como una entrega. */
  comentarConArchivos: (tareaId: string, datos: DatosDeComentario, archivos: File[]) => {
    const form = new FormData();
    form.append("datos", JSON.stringify(datos));
    for (const a of archivos) form.append("archivos", a, a.name);
    return api.post<{ id: string; comentario: ComentarioDeTarjeta; avisados: number }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/comentarios/con-archivos`, form, {
        timeout: esperaDeEntrega(pesoDelFormulario(form)),
        headers: { "Content-Type": "multipart/form-data" },
      });
  },
  /** A quiénes se puede mencionar con @ en la tarjeta: los que la ven (01/12/2026). */
  mencionables: (tareaId: string) =>
    api.get<Mencionable[]>(`/calendario/tareas/${encodeURIComponent(tareaId)}/mencionables`, ESPERA),
  /** Devolver una pieza ya aprobada, con lo que hay que cambiar: abre la
   *  Entrega siguiente (Entrega 2, 3...) y le avisa a quien entrega. */
  devolver: (tareaId: string, comentario: string) =>
    api.post<CalendarioEscrito & { fase: { id: string; nombre: string }; entrega: ResumenEntrega; avisados: number }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/devolver`, { comentario }, ESPERA),
  /** Lo que encontró la IA en una versión (solo aprobadores y quien gestiona). */
  revisionIA: (versionId: string) =>
    api.get<RevisionIA>(`/calendario/versiones/${encodeURIComponent(versionId)}/revision-ia`, ESPERA),
  descartarObservacionIA: (versionId: string, observacionId: string, descartada: boolean) =>
    api.patch<ObservacionIA>(
      `/calendario/versiones/${encodeURIComponent(versionId)}/revision-ia/${encodeURIComponent(observacionId)}`,
      { descartada }, ESPERA),
  imagen: (imagenId: string, tam: "mini" | "grande") =>
    api.get<Blob>(`/calendario/entregas/imagenes/${encodeURIComponent(imagenId)}`, {
      params: { tam }, responseType: "blob", timeout: 60_000,
    }),
  /** El ZIP original de una ronda, tal cual lo mandó la agencia (19/11/2026).
   *  Viaja con la sesión, como las imágenes. Hasta 40 MB: con tiempo de sobra. */
  zip: (versionId: string, onProgreso?: (fraccion: number) => void) =>
    api.get<Blob>(`/calendario/versiones/${encodeURIComponent(versionId)}/zip`, {
      responseType: "blob", timeout: 300_000,
      onDownloadProgress: (e) => { if (onProgreso && e.total) onProgreso(e.loaded / e.total); },
    }),
  /** El tablero del mundo, o `sinCambios` si sigue en la revisión `rev`.
   *  Liviano: las columnas activas y la primera página de Archivado. Sin
   *  mundo (`null`: una cuenta externa), lo suyo de todos los mundos. */
  tablero: (mundo: string | null, rev?: number | null) =>
    api.get<{
      rev: number; sinCambios?: boolean; hoy?: string; tarjetas?: Tarjeta[];
      archivadas?: { total: number; mostradas: number }; dias?: { archivar: number; ocultar: number };
    }>("/calendario/entregas", { ...ESPERA, params: { ...(mundo ? { mundo } : {}), ...(rev == null ? {} : { rev }) } }),
  /** "Ver más" de Archivado. */
  archivadas: (mundo: string | null, desde: number) =>
    api.get<{ tarjetas: Tarjeta[]; total: number; hasta: number }>(
      "/calendario/entregas/archivadas", { ...ESPERA, params: { ...(mundo ? { mundo } : {}), desde } }),
  /** El buscador: lo del tablero y, aparte, lo archivado de verdad. */
  buscar: (mundo: string | null, q: string) =>
    api.get<{ enTablero: Tarjeta[]; archivadas: Tarjeta[]; palabras: string[] }>(
      "/calendario/entregas/buscar", { ...ESPERA, params: { ...(mundo ? { mundo } : {}), q } }),
  /** El análisis de entregas (ex «Retrabajo»): aparte del tablero, que no cambia con cada movimiento. */
  metricas: (mundo: string, dias = 90) =>
    api.get<Metricas>("/calendario/entregas/metricas", { ...ESPERA, params: { mundo, dias } }),
  /** Arrastrar la tarjeta a otra columna. `desde` es donde la veía la pantalla. */
  mover: (tareaId: string, datos: { desde: Columna; a: Columna; comentario?: string | null }) =>
    api.post<CalendarioEscrito & {
      columna: Columna; resultado?: string | null; entrega?: ResumenEntrega; avisados?: number
      /** "a-mano": alguien del equipo la movió sin entregar ni decidir (18/11/2026). */
      accion?: string
    }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/mover`, datos, ESPERA),
  misEntregas: () =>
    api.get<{ paraRevisar: Tarjeta[]; conCambios: Tarjeta[] }>("/calendario/mis-entregas", ESPERA),
};

/** Lo aprobado en el Drive (0143, 01/01/2027): la carpeta de la acción en
 *  «Materiales aprobados» del Drive del Escuadrón y cuántos archivos tiene.
 *  Solo el equipo (una cuenta externa recibe 403). Ver lib/calendario/aprobados.ts. */
export const aprobadosApi = {
  deLaAccion: (barraId: string) =>
    api.get<EstadoDeLoAprobado>(`/calendario/barras/${encodeURIComponent(barraId)}/aprobados`, ESPERA),
  /** Desde la tarjeta: la carpeta de su acción, con `tarea` (lo de ella). */
  deLaTarjeta: (tareaId: string) =>
    api.get<EstadoDeLoAprobado>(`/calendario/tareas/${encodeURIComponent(tareaId)}/aprobados`, ESPERA),
};

/** Los archivos del pedido de una tarea (0089, 24/11/2026: "deberíamos poder
 *  adjuntar archivos, como el Excel"). Ver lib/calendario/adjuntos.ts. */
export const adjuntosApi = {
  /** Los de la tarea y los de la tarea de la que cuelga. */
  listar: (tareaId: string) =>
    api.get<{ adjuntos: Adjunto[]; puedoAdjuntar: boolean }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/adjuntos`, ESPERA),
  /** Hasta 10 MB cada uno: se espera según lo que se sube, como una entrega. */
  subir: (tareaId: string, archivos: File[]) => {
    const form = new FormData();
    for (const a of archivos) form.append("archivos", a, a.name);
    return api.post<CalendarioEscrito & { adjuntos: Adjunto[]; puedoAdjuntar: boolean }>(
      `/calendario/tareas/${encodeURIComponent(tareaId)}/adjuntos`, form, {
        timeout: esperaDeEntrega(pesoDelFormulario(form)),
        headers: { "Content-Type": "multipart/form-data" },
      });
  },
  /** El archivo, con la sesión. */
  bajar: (adjuntoId: string) =>
    api.get<Blob>(`/calendario/adjuntos/${encodeURIComponent(adjuntoId)}`, {
      responseType: "blob", timeout: 120_000,
    }),
  sacar: (adjuntoId: string) =>
    api.delete<{ id: string; sacado: boolean }>(`/calendario/adjuntos/${encodeURIComponent(adjuntoId)}`, ESPERA),
};

/** La lista de productos de una acción (0134, 30/12/2026): su Excel con SKU, descripción y los dos precios. */
export const productosDeLaAccionApi = {
  ver: (accionId: string) =>
    api.get<{ lista: ListaDeProductos | null }>(`/calendario/barras/${encodeURIComponent(accionId)}/productos`, ESPERA),
  subir: (accionId: string, archivo: File) => {
    const form = new FormData();
    form.append("archivo", archivo, archivo.name);
    return api.put<{ lista: ListaDeProductos; avisos: string[] }>(
      `/calendario/barras/${encodeURIComponent(accionId)}/productos`, form, {
        timeout: 120_000, headers: { "Content-Type": "multipart/form-data" },
      });
  },
  sacar: (accionId: string) =>
    api.delete<{ lista: null }>(`/calendario/barras/${encodeURIComponent(accionId)}/productos`, ESPERA),
};

/** La guía de uso (/ayuda): las secciones que la persona puede usar (25/11/2026). */
export const guiaApi = {
  ver: () => api.get<{ secciones: import("./guia").SeccionDeGuia[] }>("/guia", ESPERA),
};

/** Un integrante del Escuadrón Lechuza en la oficina, y qué está haciendo ahora. */
export interface IntegranteEnLaOficina {
  clave: string;
  nombre: string;
  oficio: string;
  /** Lo suyo en el equipo, en una línea. */
  que_hace_en_el_equipo: string;
  /** «atento»: pendiente del correo (de lunes a viernes, de 8 a 19, también en el almuerzo). */
  estado: "trabajando" | "buscando" | "atento" | "descansando";
  /** Lo que está haciendo ahora, en una frase (puede venir vacío). */
  que_hace: string;
  desde: string | null;
  hasta: string | null;
  /** Si lo avisó el agente (si no, es lo de siempre: en pausa o descansando). */
  avisado: boolean;
  /** Lo que dejó terminado hoy en su escritorio (la carpeta), con dónde verlo. */
  entrega?: { titulo: string; enlace: string; en: string } | null;
  /** Algo que le salió mal (el cartel rojo), de los últimos días. */
  alerta?: { texto: string; en: string } | null;
  /**
   * Lo que decidió hacer cuando no trabaja (el mundo de la oficina, 15/12/2026):
   * lo de ahora, con de dónde viene, y lo de los próximos minutos; `que`, en palabras.
   */
  mundo?: {
    pasos: { desde: string; rincon: string; actividad: string; con?: string; viene_de?: string }[];
    que?: string;
  } | null;
}

/** La oficina: los ocho y si se les puede hablar (el tope del día y cuántas van). */
export interface LaOficina {
  integrantes: IntegranteEnLaOficina[];
  /** La hora del servidor (para que el dibujo vaya con el mundo, aunque el reloj de acá ande corrido). */
  ahora?: string;
  chat: { activo: boolean; tope_por_dia: number; usados_hoy: number; busqueda_web: boolean };
  /** De 13 a 14 de Montevideo: están almorzando. */
  almuerzo?: boolean;
  /** Cuántas cosas hay en el archivo (la biblioteca). */
  archivo_total?: number;
}

/**
 * Con quién habla quien pide un cambio desde «Tus pedidos» (Clara) y si se le puede hablar ahora (21/12/2026: sin la
 * oficina y sin un ayudante en sus pantallas, no tenía dónde pedir). Sin lo que dejó hoy ni su cartel.
 */
export interface ParaPedir {
  integrante: IntegranteEnLaOficina;
  chat: LaOficina["chat"];
}

/** Lo que guarda el archivo del Escuadrón: un PR, un commit, un mail o una lección (lo que estudió uno, 30/12/2026). */
export type TipoDelArchivo = "pr" | "commit" | "correo" | "leccion";

/** La biblioteca de cada integrante: cuántas lecciones tiene (en el orden del equipo, también los que no tienen). */
export interface LeccionesDe {
  clave: string;
  nombre: string;
  n: number;
}

/** Una cosa del archivo (la biblioteca de la oficina, 14/12/2026). */
export interface CosaDelArchivo {
  clave: string;
  tipo: TipoDelArchivo;
  titulo: string;
  fecha: string | null;
  url: string;
  /** Las claves del Escuadrón que la hicieron (sofia, bruno…). */
  autores: string[];
  /** De un PR: «abierto», «publicado» o «cerrado». De una lección: «estudio» o «investigacion». */
  estado: string;
  /** El PR al que pertenece (un commit, un mail). */
  pr: number | null;
  /** El principio del texto, sin formato. */
  resumen: string;
}

/** Una página del archivo, con cuántos hay de cada cosa. */
export interface PaginaDelArchivo {
  items: CosaDelArchivo[];
  total: number;
  pagina: number;
  por_pagina: number;
  /** Cuándo se puso al día con GitHub y el correo por última vez. */
  al_dia: string | null;
  /** Las lecciones viven en el Drive de las lechuzas (31/12/2026): si no contestó, lo dice
   *  («La biblioteca del Drive no contesta ahora…») y la página trae lo demás. */
  aviso?: string | null;
  resumen: {
    prs: number;
    publicados: number;
    correos: number;
    cambios: number;
    lecciones: number;
    lecciones_por_agente: LeccionesDe[];
  };
}

/** Una cosa del archivo entera: el texto y, si es un PR, sus commits y sus mails. */
export interface CosaDelArchivoEntera extends CosaDelArchivo {
  texto: string;
  commits?: CosaDelArchivo[];
  correos?: CosaDelArchivo[];
}

/** Lo que viaja con cada cosa que se le escribe a un integrante. */
export interface PedidoAlIntegrante {
  mensaje: string;
  historial: { rol: "user" | "assistant"; texto: string }[];
}

/**
 * La oficina del Escuadrón Lechuza (14/12/2026; antes, Clara). La respuesta
 * llega con streaming (SSE): `hablar` devuelve la Response para leerla de a
 * pedazos (lib/escuadron/chat.ts).
 */
export const escuadronApi = {
  ver: () => api.get<LaOficina>("/escuadron", ESPERA),
  /** «Ya lo leí» del cartel rojo (29/12/2026): lo saca sin tocar lo que está haciendo, y el mismo texto no
   *  vuelve a prenderse ese día. Un admin o la cuenta de agente (puedeSacarElCartel). */
  alertaLeida: (agente: string) =>
    api.post<IntegranteEnLaOficina>(`/escuadron/alerta/${encodeURIComponent(agente)}/leida`, {}, ESPERA),
  /** «Tus pedidos»: con quién se habla para pedir un cambio (Clara) y si se le puede hablar ahora. */
  paraPedir: () => api.get<ParaPedir>("/escuadron/para-pedir", ESPERA),
  /** El archivo (la biblioteca): la primera vez del rato se pone al día con GitHub, por eso espera más. */
  archivo: (params: { tipo?: TipoDelArchivo | "todo"; q?: string; pagina?: number; agente?: string }) =>
    api.get<PaginaDelArchivo>("/escuadron/archivo", { params, timeout: 45_000 }),
  cosaDelArchivo: (clave: string) =>
    api.get<CosaDelArchivoEntera>("/escuadron/archivo/item", { params: { clave }, ...ESPERA }),
  hablar: (agente: string, cuerpo: PedidoAlIntegrante, signal?: AbortSignal) =>
    fetchConSesion(`/escuadron/${encodeURIComponent(agente)}/hablar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
      signal,
    }),
  /**
   * La pizarra de la oficina (el pizarrón): lo que nos pidieron y el plan, solo lo abierto. Lo terminado está en la
   * biblioteca (pizarraTerminados). Sin `vista`, el servidor trae todo: así la leen las rutinas y el publicador.
   * Con `mios`, solo los pedidos de quien mira, con lo terminado («Tus pedidos», 21/12/2026: quien puede pedir
   * cambios y no entra a la oficina ve y aprueba los suyos, y no tiene la biblioteca).
   */
  pizarra: (mios = false) =>
    api.get<LaPizarra>("/escuadron/pizarra", { params: mios ? { mios: true } : { vista: "abierta" }, ...ESPERA }),
  /** Lo terminado de la pizarra, en la biblioteca («Pedidos terminados»), con el pedido del aviso aparte. */
  pizarraTerminados: (params: { pagina?: number; q?: string; resaltar?: number }) =>
    api.get<PedidosTerminados>("/escuadron/pizarra/terminados", { params, ...ESPERA }),
  /** Quien pidió el cambio (o un admin) aprueba el plan del Escuadrón o pide cambiarle algo. */
  responderPlan: (id: number, ok: boolean, comentario = "") =>
    api.post<EnLaPizarra>(`/escuadron/pizarra/${id}/respuesta`, { ok, comentario }, ESPERA),
  /** Ivan decide un pedido hecho (0117): A PRUEBAS, A PRODUCCIÓN o NO. Lo hace el Escuadrón. */
  decidir: (id: number, decision: DecisionDeIvan) =>
    api.post<EnLaPizarra>(`/escuadron/pizarra/${id}/decision`, { decision }, ESPERA),
  /** Quiénes le pueden pedir cambios al Escuadrón (0119): los nombres, solo para el equipo de Tienda. */
  puedenPedir: () => api.get<QuienesPuedenPedir>("/escuadron/pueden-pedir", ESPERA),
};

/** Quiénes le pueden pedir cambios al Escuadrón (0119): los admins y quienes tienen escuadron.pedir. */
export interface QuienesPuedenPedir {
  total: number;
  /** En orden alfabético. null para quien no es del equipo de Tienda (ve solo cuántos son). */
  nombres: string[] | null;
  /** Si quien mira puede pedirle cambios. */
  puede_pedir: boolean;
  /** Si quien mira puede sumar a alguien (Administración → Usuarios → el permiso). */
  puede_sumar: boolean;
}

/** Lo que Ivan decide de un pedido hecho (0117). */
export type DecisionDeIvan = "a_pruebas" | "a_produccion" | "no";

/** Cómo va algo de la pizarra. */
export type EstadoEnLaPizarra =
  | "anotado" | "plan_listo" | "aprobado" | "en_curso" | "para_ivan" | "hecho" | "descartado";

/** Algo anotado en la pizarra de la oficina (15/12/2026). */
export interface EnLaPizarra {
  id: number;
  lado: "pedido" | "plan";
  titulo: string;
  detalle: string;
  estado: EstadoEnLaPizarra;
  /** Quién lo pidió: solo lo ve el equipo de Tienda. */
  quien: string | null;
  creado: string | null;
  actualizado: string | null;
  /** Los pedidos de cambios (0116): a qué agente, desde qué pantalla, el plan, el PR y lo que dijo quien lo pidió. */
  agente?: string | null;
  /** El nombre de ese agente, con su tilde («Tomás», «Lucía»): el de escuadron.POR_CLAVE. */
  agente_nombre?: string | null;
  pantalla?: string | null;
  plan?: string;
  pr?: string;
  respuesta?: string;
  es_pedido_de_cambio?: boolean;
  /** Si quien mira puede aprobar el plan (lo pidió o es admin, y el plan está listo). */
  puede_responder?: boolean;
  /** Si lo pidió quien mira: su plan le toca a él; el de otro, un admin lo puede aprobar en su lugar. */
  es_tuyo?: boolean;
  /** Si el plan lo aprobó Ivan (una propuesta del Escuadrón solo la aprueba él). */
  aprobado_por_ivan?: boolean;
  /** Una iniciativa del Escuadrón en «El plan» (no lo que arman Claude e Ivan). */
  iniciativa_del_escuadron?: boolean;
  /** La decisión de Ivan (0117): pendiente hasta que la hace el Escuadrón, y lo que pasó. */
  decision?: DecisionDeIvan | null;
  decision_at?: string | null;
  /** Cuándo llegó la decisión a la pizarra (por mail, después de `decision_at`, la hora del mail). */
  decision_llego?: string | null;
  decision_pendiente?: boolean;
  decision_nota?: string;
  /** Si quien mira es Ivan y el cambio está hecho: ve los botones. */
  puede_decidir?: boolean;
  /** Si llegó por mail (0118): el plan también se aprueba respondiendo el mail del plan. */
  llego_por_correo?: boolean;
}

/** La pizarra: lo que nos pidieron y el plan (lo en curso primero), sin lo terminado. */
export interface LaPizarra {
  pedido: EnLaPizarra[];
  plan: EnLaPizarra[];
  /** Cuántas cosas terminadas hay en la biblioteca. */
  terminados?: number;
  /** Las últimas que terminaron y cómo: para decir «Publicado: pasó a la biblioteca» cuando se va una tarjeta. */
  recien_terminados?: { id: number; estado: EstadoEnLaPizarra }[];
}

/** Algo de la pizarra que ya terminó (hecho o descartado), en la biblioteca. */
export interface TerminadoDeLaPizarra extends EnLaPizarra {
  /** Cuándo terminó. */
  terminado: string | null;
}

/** Una página de lo terminado de la pizarra, del más reciente al más viejo. */
export interface PedidosTerminados {
  items: TerminadoDeLaPizarra[];
  total: number;
  pagina: number;
  por_pagina: number;
  /** El pedido del aviso de la campanita, si ya terminó; null si no existe o sigue en la pizarra. */
  resaltado: TerminadoDeLaPizarra | null;
}

// ── Mi competencia (15/12/2026): la página de cada comercial ────────────────
// Los tipos están en lib/mi-competencia.ts (con lo puro, para probarlo sin la API).
export type {
  AccionDelCalendario, CampanaDelComercial, CampanaFuera, FocoComercial, MiCompetencia, NivelDeFuerza, OpcionesDeMiCompetencia,
  PerfilComercial, ProductoDeCampana, RazonDeCampana, PreciosDeLaSeccion, ProductosDeLaSeccion, ProductoDeLaSeccion,
} from "@/lib/mi-competencia";

export const miCompetenciaApi = {
  ver: (params: { ejemplo?: boolean; fecha?: string } = {}) =>
    api.get<MiCompetencia>("/mi-competencia", { params, timeout: 45_000 }),
  opciones: () => api.get<OpcionesDeMiCompetencia>("/mi-competencia/opciones", { timeout: 45_000 }),
  guardarPerfil: (body: Pick<PerfilComercial, "quien_soy" | "secciones" | "cadenas" | "marcas">) =>
    api.put<PerfilComercial>("/mi-competencia/perfil", body, { timeout: 45_000 }),
  /** Lo que contó, vuelto secciones, cadenas y marcas (no guarda nada). */
  sugerir: (quien_soy: string) =>
    api.post<{ secciones: string[]; cadenas: string[]; marcas: string[]; con_ia: boolean }>(
      "/mi-competencia/perfil/sugerir", { quien_soy }, { timeout: 60_000 }),
  planificacion: (texto: string) =>
    api.post<PerfilComercial & { con_ia: boolean }>("/mi-competencia/planificacion", { texto }, { timeout: 60_000 }),
  /** El texto de un Excel, CSV o TXT con la planificación (no guarda nada). */
  planificacionArchivo: (archivo: File) => {
    const form = new FormData();
    form.append("archivo", archivo);
    return api.post<{ texto: string }>("/mi-competencia/planificacion/archivo", form, { timeout: 60_000 });
  },
  guardarFoco: (foco: FocoComercial[]) => api.put<PerfilComercial>("/mi-competencia/foco", { foco }, ESPERA),
  /** Las acciones del calendario comercial de ahora y de los próximos 120 días, para sumarlas como propias. */
  accionesDelCalendario: () => api.get<AccionDelCalendario[]>("/mi-competencia/acciones-del-calendario", ESPERA),
  reaccion: (clave: string, reaccion: "mas" | "no" | null) =>
    api.put<{ clave: string; reaccion: "mas" | "no" | null }>("/mi-competencia/reaccion", { clave, reaccion }, ESPERA),
  banner: (huella: string) =>
    api.get<Blob>(`/mi-competencia/banner/${encodeURIComponent(huella)}`, { responseType: "blob", timeout: 30_000 }),
  /** Valentina, que sigue las campañas (15/12/2026): contesta sobre las que se ven (o las del ejemplo). */
  hablarConValentina: (
    mensaje: string,
    historial: { role: "user" | "assistant"; content: string }[],
    ejemplo: boolean,
    pantalla: { cadena: string | null; filtro: Filtro; orden: Orden },
  ) =>
    api.post<{ respuesta: string; usage: AiTaskUsage }>(
      "/mi-competencia/valentina/hablar", { mensaje, historial, ejemplo, pantalla }, { timeout: 90_000 }),
  /** Los precios de una sección, por cadena, semana a semana (sin sección: la primera suya). */
  precios: (params: { seccion?: string; ejemplo?: boolean } = {}) =>
    api.get<PreciosDeLaSeccion>("/mi-competencia/precios", { params, timeout: 45_000 }),
  /** Los productos de una sección en una cadena, con el precio de cada semana. */
  productosDeLaSeccion: (params: { seccion: string; cadena: string; q?: string; orden?: OrdenDeProductos; pagina?: number }) =>
    api.get<ProductosDeLaSeccion>("/mi-competencia/precios/productos", { params, timeout: 45_000 }),
  /** Poner al día una sección de una cadena (en segundo plano). */
  ponerAlDia: (seccion: string, cadena: string) =>
    api.post<{ en_curso: PuestaEnCurso }>("/mi-competencia/precios/al-dia", { seccion, cadena }, ESPERA),
  comoVaLaPuestaAlDia: () =>
    api.get<{ en_curso: PuestaEnCurso | null; ultimo: UltimaPuestaAlDia | null }>("/mi-competencia/precios/al-dia", ESPERA),
};

/** Clientes VIP (25/11/2026): el tablero y la carga del resumen mensual. */
/** Lo que Valentina deja a la vista en Clientes VIP (segmento, búsqueda, orden y el mes: null = todos). Desde la
 *  etapa 3, también el filtro general: sucursal principal, canal (salon | ecommerce), estado (en_riesgo…), quintil
 *  (1 a 5) y tipo (frescos…); un servidor de antes manda solo el segmento. */
export interface FiltroDeValentina {
  segmento: string | null; buscar: string; orden: string; mes?: string | null
  sucursal?: string | null; canal?: string | null; estado?: string | null; quintil?: number | null; tipo?: string | null
}

/** El mes y el filtro general (etapa 3) como parámetros: sin los vacíos. */
function delMesYFiltro(mes?: string | null, filtro?: FiltroVip | null, extra: Record<string, string> = {}) {
  const p = { ...extra, ...(mes ? { mes } : {}), ...(filtro ? parametrosDelFiltroVip(filtro) : {}) };
  return Object.keys(p).length ? p : undefined;
}

export const clientesVipApi = {
  /** Valentina en la pantalla (15/12/2026): contesta sobre su informe y puede filtrar la lista. */
  hablarConValentina: (mensaje: string, historial: { role: "user" | "assistant"; content: string }[]) =>
    api.post<{ respuesta: string; filtro: FiltroDeValentina | null; usage: AiTaskUsage }>(
      "/clientes-vip/valentina/hablar", { mensaje, historial }, { timeout: 90_000 }),
  tablero: () => api.get<TableroVip>("/clientes-vip/tablero", { timeout: 60_000 }),
  /** El informe del mes para la gerencia (Emilia y Carolina, 20/12/2026). Sin mes, el último cargado. Con el filtro
   *  general (etapa 3), el de ese grupo: 409 con el motivo si todavía no hay perfil del mes, 400 si un valor no existe. */
  gestion: (mes?: string | null, filtro?: FiltroVip | null) =>
    api.get<GestionVip>("/clientes-vip/gestion", { params: delMesYFiltro(mes, filtro), timeout: 60_000 }),
  /** La etapa 2 del mes (productos y subcategorías, 21/12/2026): ya armada en el servidor; si todavía se arma,
   *  dice en qué está. Con el filtro general, la del grupo (lo que no se filtra, con su motivo). */
  explicacion: (mes: string, filtro?: FiltroVip | null) =>
    api.get<ExplicacionVip | ExplicacionEnCaminoVip>("/clientes-vip/gestion/explicacion", {
      params: delMesYFiltro(mes, filtro), timeout: 60_000 }),
  /** Comparar dos grupos lado a lado (etapa 3): A con el filtro general y B con «vs_». */
  comparar: (mes: string | null, a: FiltroVip, b: FiltroVip) =>
    api.get<ComparacionVip>("/clientes-vip/gestion/comparar", {
      params: delMesYFiltro(mes, a, parametrosDelFiltroVip(b, "vs_")), timeout: 30_000 }),
  /** El Perfil (etapa 3): cómo se reparten los VIP (o el grupo) por sucursal, canal, quintil, tipo y estado. */
  perfil: (mes: string | null, filtro?: FiltroVip | null) =>
    api.get<PerfilVip>("/clientes-vip/gestion/perfil", { params: delMesYFiltro(mes, filtro), timeout: 30_000 }),
  explicacionEstado: () => api.get<EstadoExplicacionVip>("/clientes-vip/gestion/explicacion/estado", { timeout: 30_000 }),
  /** Volver a armar todos los meses (quien carga). */
  rearmar: () => api.post<{ corrida: number; estado: string }>("/clientes-vip/gestion/explicacion/rearmar", {}, { timeout: 30_000 }),
  /** Bajar a artículo: los 15 que más sumaron y los 15 que más restaron de una subcategoría o una categoría. */
  articulos: (p: { mes: string; contra: string; categoria: string; subcategoria?: string | null }) =>
    api.get<ArticulosVip>("/clientes-vip/gestion/articulos", {
      params: p.subcategoria ? p : { mes: p.mes, contra: p.contra, categoria: p.categoria }, timeout: 30_000 }),
  /** «Dónde compraron», de subcategoría a producto (Carolina). */
  donde: (p: { mes: string; categoria: string; subcategoria: string }) =>
    api.get<DondeProductosVip>("/clientes-vip/gestion/donde", { params: p, timeout: 30_000 }),
  /** La lista de un grupo para accionar (CSV para Salesforce, con la columna de control). Con el filtro general,
   *  solo los del grupo; la clave «segmento» es el grupo del filtro entero (etapa 3). */
  grupo: (clave: string, mes?: string | null, filtro?: FiltroVip | null) =>
    fetchConSesion(`/clientes-vip/gestion/grupo?${new URLSearchParams(delMesYFiltro(mes, filtro, { clave }))}`, { cache: "no-store" }),
  /** Con `mes` (AAAA-MM), solo los que compraron ese mes, cada uno con lo de ese mes (pedido #7, 15/12/2026). Cada
   *  fila trae su perfil del mes (quintil, canal, tipo); con el filtro general, solo los del grupo (etapa 3). */
  clientes: (params: { segmento?: string; q?: string; orden?: string; mes?: string; pagina?: number; alerta?: string; por_pagina?: number }, filtro?: FiltroVip | null) =>
    api.get<{ total: number; pagina: number; por_pagina: number; filas: ClienteVip[]; perfil_mes?: string | null
              filtro?: InfoDelFiltroVip | null }>(
      "/clientes-vip/clientes", { params: { ...params, ...(filtro ? parametrosDelFiltroVip(filtro) : {}) }, timeout: 30_000 }),
  /** Cuántos clientes en cada alerta, cuánta plata y qué cambió contra el mes anterior (30/12/2026). Sin ids. */
  alertas: (mes: string | null, filtro?: FiltroVip | null) =>
    api.get<AlertasVip>("/clientes-vip/alertas", { params: delMesYFiltro(mes, filtro), timeout: 30_000 }),
  /** Por categoría, sucursal, canal y marca propia, de un mes elegido. */
  periodo: (mes: string) =>
    api.get<{ mes: string; dimensiones: TableroVip["dimensiones"] }>("/clientes-vip/periodo", { params: { mes }, timeout: 30_000 }),
  /** La ficha: con el perfil del último mes (quintil de gasto, canal principal y su parte online, tipo; etapa 3). */
  cliente: (id: number) =>
    api.get<{ cliente: ClienteVip | null; perfil?: PerfilDelClienteVip | null; valentina: LoQueVeValentina | null
              meses: MesDeClienteVip[]; acciones?: AccionDelClienteVip[]
              /** Su estado contra su propia historia, con el motivo, y sus categorías (30/12/2026). */
              alertas?: AlertasDelClienteVip
              /** Etapa 6: sexo, tramo y edad aproximada (nunca la fecha), Loyalty de los meses que trajo y Salesforce. */
              persona?: PersonaDeLaFichaVip | null; loyalty?: LoyaltyDeLaFichaVip | null; salesforce?: SalesforceDeLaFichaVip | null
              /** Ecosistema, etapa 4: si compró con promoción y cuánto descuento usó (o el «Acá va»). */
              promo?: PromoDelClienteVip }>(
      `/clientes-vip/clientes/${id}`, { timeout: 30_000 }),
  /** Ecosistema, etapa 4: de todos los VIP del mes, cuántos compraron con promoción y cuánto descuento (o el «Acá va»). */
  promo: (mes: string) => api.get<PromoDelMesVip>("/clientes-vip/promo", { params: { mes }, timeout: 30_000 }),
  /** El número de cliente de un documento (pedido de Fidelidad, 22/12/2026, punto 4). El documento va en el cuerpo,
   *  nunca en la URL: el servidor lo pasa a HMAC y no lo devuelve. 404 si ningún VIP lo tiene. */
  porDocumento: (documento: string) =>
    api.post<{ id_cliente: number; otros: number[] }>("/clientes-vip/clientes/por-documento", { documento }, { timeout: 30_000 }),
  /** Las acciones de Fidelidad con su grupo de control y su resultado (etapa 4, 22/12/2026). Sin ids de cliente. */
  acciones: () => api.get<AccionesVip>("/clientes-vip/acciones", { timeout: 30_000 }),
  /** Antes de registrar: cuántos recibirían, cuántos de control y el efecto mínimo que se va a poder ver. Los mismos
   *  parámetros que la lista de un grupo, y las fechas (para saber cuántos meses mide). */
  previaAccion: (p: { clave: string; mes: string | null; filtro: FiltroVip | null; desde?: string; hasta?: string }) =>
    api.get<PreviaDeAccionVip>("/clientes-vip/acciones/previa", {
      params: delMesYFiltro(p.mes, p.filtro, { clave: p.clave, ...(p.desde && p.hasta ? { desde: p.desde, hasta: p.hasta } : {}) }),
      timeout: 30_000 }),
  /** Registrar una acción: el servidor rearma la lista del grupo (el navegador nunca manda ids). */
  registrarAccion: (body: AccionNuevaVip) =>
    api.post<{ id: number; recibieron: number; control: number; huella: string; medida: boolean }>(
      "/clientes-vip/acciones", body, { timeout: 60_000 }),
  /** Corregir lo que se hizo mientras no tiene resultado (la lista no cambia). */
  corregirAccion: (id: number, body: Partial<{ nombre: string; que: string; canal: CanalDeAccionVip; desde: string; hasta: string }>) =>
    api.patch<{ id: number; medida: boolean }>(`/clientes-vip/acciones/${id}`, body, { timeout: 60_000 }),
  /** Corregir una ya medida: se anula y se registra de nuevo con lo corregido y la MISMA lista (no la del grupo de hoy). */
  rehacerAccion: (id: number, body: Partial<{ nombre: string; que: string; canal: CanalDeAccionVip; desde: string; hasta: string }>) =>
    api.post<{ id: number; anulada: number; recibieron: number; control: number; medida: boolean }>(
      `/clientes-vip/acciones/${id}/rehacer`, body, { timeout: 60_000 }),
  anularAccion: (id: number, motivo: string) =>
    api.post<{ id: number; estado: string }>(`/clientes-vip/acciones/${id}/anular`, { motivo }, { timeout: 30_000 }),
  /** La lista de una acción para Salesforce (CSV: recibió y control), la que quedó guardada al registrar. */
  listaDeAccion: (id: number) => fetchConSesion(`/clientes-vip/acciones/${id}/lista`, { cache: "no-store" }),
  /** Lo que aprendió Valentina (su memoria, en la base de la plataforma). */
  memoria: () => api.get<NotaDeMemoria[]>("/clientes-vip/memoria", { timeout: 30_000 }),
  empezar: (body: { archivo: string; meses: string[]; filas_archivo: number; filas: number }) =>
    api.post<{ id: number; meses: string[] }>("/clientes-vip/cargas", body, { timeout: 60_000 }),
  /** Etapa 6: cada fila puede llevar la cédula (el 13.º dato); `cedulas` dice cuántas se guardaron o, sin la clave del
   *  servidor (sin_clave), el aviso. Ecosistema, etapa 4: y la promoción (14.º y 15.º, con la cédula o null en el 13.º). */
  tanda: (cargaId: number, filas: (FilaResumenVip | [...FilaResumenVip, string] | [...FilaResumenVip, string | null, number, number | null])[]) =>
    api.post<{ filas: number; cedulas?: { sin_clave?: number; aviso?: string; guardadas?: number; no_se_leyeron?: number; no_se_guardaron?: number } }>(
      `/clientes-vip/cargas/${cargaId}/filas`, { filas }, { timeout: 120_000 }),
  /** Una parte comprimida del detalle para Valentina. */
  detalle: (cargaId: number, p: ParteDetalle) =>
    api.post<{ bytes: number }>(`/clientes-vip/cargas/${cargaId}/detalle`, p.datos, {
      params: { nombre: p.nombre, parte: p.parte, filas: p.filas },
      headers: { "Content-Type": "application/gzip" }, timeout: 120_000,
    }),
  /** Con la venta de cada día (y de cada día y categoría), para medir los eventos del Calendario (21/12/2026). */
  terminar: (cargaId: number, body: {
    dimensiones: TotalDelMesVip[]; clientes: number; venta: number; dias: FilaDiaVip[]; dias_categoria: FilaDiaCategoriaVip[]
    /** La venta de cada día por canal (etapa 5): sin eso, esos meses quedan con el «Acá va» del canal por día. */
    dias_canal?: FilaDiaCanalVip[]
  }) =>
    api.post<{ id: number; clientes: number; filas: number; segmentos: SegmentoVip[] }>(
      `/clientes-vip/cargas/${cargaId}/terminar`, body, { timeout: 180_000 }),

  // ── La etapa 5 (23/12/2026, tarjeta #19): cada herramienta pide lo suyo al abrirse (ver ProveedorVip) ──────────
  /** Día de la semana, día del mes, canal y cada día (sin filtrar: la venta por día viene sin clientes). */
  dias: (mes: string | null) =>
    api.get<DiasVip>("/clientes-vip/dias", { params: delMesYFiltro(mes), timeout: 30_000 }),
  /** Por qué cambió el margen, por artículo: precio, costo, volumen, mezcla, nuevos, dejados y sin unidades. */
  margen: (mes: string | null, contra: "anio_anterior" | "mes_anterior", categoria?: string | null) =>
    api.get<MargenVip>("/clientes-vip/margen", {
      params: delMesYFiltro(mes, null, { contra, ...(categoria ? { categoria } : {}) }), timeout: 30_000 }),
  /** Dónde crecer: lo que compran de menos, el techo, la billetera, la primera compra y los puentes (con el filtro). */
  oportunidades: (mes: string | null, filtro?: FiltroVip | null) =>
    api.get<OportunidadesVip | GrupoChicoVip>("/clientes-vip/oportunidades", { params: delMesYFiltro(mes, filtro), timeout: 30_000 }),
  oportunidadCategoria: (mes: string | null, categoria: string) =>
    api.get<OportunidadCategoriaVip>("/clientes-vip/oportunidades/categoria", {
      params: delMesYFiltro(mes, null, { categoria }), timeout: 30_000 }),
  /** Qué ofrecer a cada cliente (no es una promoción), con el filtro. */
  ofertas: (mes: string | null, filtro?: FiltroVip | null) =>
    api.get<OfertasVip | GrupoChicoVip>("/clientes-vip/ofertas", { params: delMesYFiltro(mes, filtro), timeout: 30_000 }),
  /** La lista para accionar (CSV con los números de cliente: queda en la auditoría). */
  ofertasLista: (mes: string | null, filtro?: FiltroVip | null) => {
    const p = delMesYFiltro(mes, filtro);
    return fetchConSesion(`/clientes-vip/ofertas/lista${p ? `?${new URLSearchParams(p)}` : ""}`, { cache: "no-store" });
  },
  /** Lo de la etapa 5 de un cliente: qué ofrecerle, su billetera y sus estados (queda en la auditoría). */
  clienteEtapa5: (id: number) => api.get<ClienteEtapa5Vip>(`/clientes-vip/clientes/${id}/etapa5`, { timeout: 30_000 }),
  /** El cierre del año sin y con acciones; `alcance`: los clientes por mes que reciben una acción. */
  escenarios: (alcance?: number | null) =>
    api.get<EscenariosVip>("/clientes-vip/escenarios", {
      params: alcance !== null && alcance !== undefined ? { alcance } : undefined, timeout: 30_000 }),
  /** De qué estado a qué estado pasan (con el filtro). */
  estados: (mes: string | null, filtro?: FiltroVip | null) =>
    api.get<EstadosVip | GrupoChicoVip>("/clientes-vip/estados", { params: delMesYFiltro(mes, filtro), timeout: 30_000 }),
  /** Las cargas de costos y del gasto total (quien carga). */
  externos: () => api.get<ExternosVip>("/clientes-vip/externos", { timeout: 30_000 }),
  empezarExterno: (body: { tipo: "costos" | "billetera"; alcance: "articulo" | "cliente" | "segmento"; archivo: string
                           fuente: string; meses: string[]; filas: number }) =>
    api.post<{ id: number; tipo: string; alcance: string; meses: string[] }>("/clientes-vip/externos", body, { timeout: 60_000 }),
  tandaExterna: (id: number, filas: (string | number | null)[][]) =>
    api.post<{ filas: number }>(`/clientes-vip/externos/${id}/filas`, { filas }, { timeout: 120_000 }),
  terminarExterno: (id: number) =>
    api.post<{ id: number; estado: string; filas: number; rearma: boolean; aviso: string | null; meses?: string[]
               articulos?: Record<string, number>; periodos?: string[]; clientes?: number; segmentos?: number
               /** Por cliente: cuántos números de cliente del archivo son clientes VIP. */
               coinciden?: number }>(
      `/clientes-vip/externos/${id}/terminar`, {}, { timeout: 180_000 }),
  anularExterno: (id: number, motivo: string) =>
    api.post<{ id: number; estado: string; aviso: string }>(`/clientes-vip/externos/${id}/anular`, { motivo }, { timeout: 60_000 }),
};

/** Clientes VIP, etapa 6 (tarjetas #14, #15 y #16): las cargas nuevas, «qué falta», la tienda, Loyalty y Salesforce.
 *  Las tandas van como {desde, filas} (el servidor lee el cuerpo crudo: los errores dicen el número de fila). */
export const clientesVipEtapa6Api = {
  estado: () => api.get<EstadoEtapa6Vip>("/clientes-vip/etapa6/estado", { timeout: 30_000 }),
  cargas: () => api.get<{ cargas: OtraCargaVip[]; tipos: Record<string, { nombre: string; quien: string; columnas: string[]; tarjeta: string }> }>(
    "/clientes-vip/otras-cargas", { timeout: 30_000 }),
  empezar: (body: { tipo: string; archivo: string; filas_archivo: number; filas: number; opciones?: Record<string, unknown> }) =>
    api.post<{ id: number; tipo: string; filas_por_tanda: number }>("/clientes-vip/otras-cargas", body, { timeout: 60_000 }),
  tanda: (cargaId: number, desde: number, filas: unknown[][]) =>
    api.post<{ filas: number; contadores: Record<string, number> }>(`/clientes-vip/otras-cargas/${cargaId}/filas`,
      { desde, filas }, { timeout: 120_000 }),
  terminar: (cargaId: number, cierre: Record<string, unknown> = {}) =>
    api.post<Record<string, unknown>>(`/clientes-vip/otras-cargas/${cargaId}/terminar`, cierre, { timeout: 180_000 }),
  composicion: (clave: string, mes?: string | null, filtro?: Record<string, string>) =>
    api.get<ComposicionDelGrupoVip>("/clientes-vip/gestion/grupo/composicion",
      { params: { clave, ...(mes ? { mes } : {}), ...(filtro ?? {}) }, timeout: 30_000 }),
  // Parte 2 (#15): el peso en la tienda, la regla y quiénes serían VIP hoy.
  peso: (mes?: string | null) =>
    api.get<PesoEnLaTiendaVip>("/clientes-vip/tienda/peso", { params: mes ? { mes } : {}, timeout: 30_000 }),
  seleccion: () => api.get<SeleccionVip>("/clientes-vip/tienda/seleccion", { timeout: 30_000 }),
  guardarRegla: (regla: ReglaDeSeleccionVip) =>
    api.put<{ regla: ReglaDeSeleccionVip; calculando: boolean }>("/clientes-vip/tienda/regla", regla, { timeout: 30_000 }),
  /** «entran» (no son VIP y hoy entrarían) o «salen» (son VIP y hoy no calificarían): un CSV, queda anotado. 409 con
   *  el «Acá va» en `detail` si el cálculo no se pudo hacer; la cabecera X-Lista-Desactualizada: 1 si cambiaron los
   *  datos desde el cálculo. */
  listaDeSeleccion: (quien: "entran" | "salen") =>
    fetchConSesion(`/clientes-vip/tienda/seleccion/lista?quien=${quien}`, { cache: "no-store" }),
  // Parte 3 (#16): Loyalty, marca propia y Salesforce (solo lectura).
  loyalty: (mes?: string | null, filtro?: Record<string, string>) =>
    api.get<LoyaltyVip>("/clientes-vip/loyalty/resumen", { params: { ...(mes ? { mes } : {}), ...(filtro ?? {}) }, timeout: 30_000 }),
  marcaPropia: () => api.get<MarcaPropiaVip>("/clientes-vip/marca-propia/estado", { timeout: 30_000 }),
  salesforce: () => api.get<SalesforceVip>("/clientes-vip/salesforce/estado", { timeout: 30_000 }),
  /** 202 si arrancó; 409 (con el «Acá va» en `detail`) si falta configurar la conexión o la clave de las cédulas. */
  sincronizarSalesforce: () => api.post<{ estado: "lanzada" | "ya_corre" }>("/clientes-vip/salesforce/sincronizar", {}, { timeout: 30_000 }),
  /** «Volver a calcular» un cálculo que falló (Selección o Loyalty): 202 enseguida; 409 con el «Acá va» sin la carga. */
  recalcular: (que: "seleccion" | "loyalty") =>
    api.post<{ estado: "lanzada"; calculando: true }>("/clientes-vip/etapa6/recalcular", {}, { params: { que }, timeout: 30_000 }),
};

/** El ecosistema conectado (Ivan, 28/12/2026): lo que junta todas las partes de la plataforma. */
export const ecosistemaApi = {
  /** Etapa 1, «El mes»: las acciones del Calendario, las campañas de la competencia, los cambios de precio y las acciones
   *  de Clientes VIP del mes, cada fuente solo si la persona la puede ver (403 si no ve ninguna). */
  mes: (mes: string) => api.get<ElMesVip>("/ecosistema/mes", { params: { mes }, timeout: 60_000 }),
  /** Etapa 2, «¿Qué movió la compra de los VIP?»: esas acciones cruzadas con la venta VIP (por sección y por producto,
   *  contra el mismo mes del año anterior y contra las que no tuvieron acción, o contra su grupo de control). Solo con
   *  clientes_vip.view. */
  cruce: (mes: string) => api.get<CruceVip>("/ecosistema/cruce", { params: { mes }, timeout: 60_000 }),
};

export const packagingApi = {
  solicitudes: () => api.get<SolicitudPackaging[]>("/packaging/solicitudes"),
  usuarios: () => api.get<UsuarioAsignablePackaging[]>("/packaging/usuarios"),
  crear: (body: SolicitudPackagingInput) => api.post<SolicitudPackaging>("/packaging/solicitudes", body),
  actualizar: (id: number, body: Partial<SolicitudPackagingInput> & {
    estado?: SolicitudPackaging["estado"];
    asignado_a_id?: number | null;
  }) => api.patch<SolicitudPackaging>(`/packaging/solicitudes/${id}`, body),
  /** Borrar el pedido con sus archivos y sus entregas (solo quien coordina, 29/12/2026). */
  borrar: (id: number) =>
    api.delete<{ id: number; borrado: boolean; archivos: number; entregas: number }>(`/packaging/solicitudes/${id}`, ESPERA),
  /** Los archivos del pedido y las entregas de las áreas que ve quien mira (29/12/2026). */
  ficha: (id: number) => api.get<FichaPackaging>(`/packaging/solicitudes/${id}/ficha`, ESPERA),
  /** Adjuntar al troquel o a los legales: hasta 25 MB cada uno, se espera según lo que se sube. */
  adjuntar: (id: number, campo: CampoConArchivos, archivos: File[]) => {
    const form = new FormData();
    form.append("campo", campo);
    for (const a of archivos) form.append("archivos", a, a.name);
    return api.post<{ archivos: ArchivoPackaging[] }>(`/packaging/solicitudes/${id}/archivos`, form, {
      timeout: esperaDeEntrega(pesoDelFormulario(form)),
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  sacarArchivo: (archivoId: string) =>
    api.delete<{ id: string; sacado: boolean }>(`/packaging/archivos/${encodeURIComponent(archivoId)}`, ESPERA),
  /** El link firmado para bajarlo (dura 10 minutos): el Storage no es público. */
  enlace: (archivoId: string) =>
    api.get<{ url: string; nombre: string; vence_en: number }>(`/packaging/archivos/${encodeURIComponent(archivoId)}/enlace`, ESPERA),
  /** Un área entrega lo suyo (o quien coordina comenta, 31/12/2026): texto y/o archivos, en una etapa.
   *  `avisados`: a cuántos del pedido les llegó el aviso del comentario (0 en una entrega). */
  entregar: (id: number, datos: { etapa: SolicitudPackaging["estado"]; comentario: string; archivos: File[] }) => {
    const form = new FormData();
    form.append("etapa", datos.etapa);
    if (datos.comentario.trim()) form.append("comentario", datos.comentario.trim());
    for (const a of datos.archivos) form.append("archivos", a, a.name);
    return api.post<EntregaPackaging & { avisados?: number }>(`/packaging/solicitudes/${id}/entregas`, form, {
      timeout: esperaDeEntrega(pesoDelFormulario(form)),
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
  /** Quien coordina aprueba una entrega o la rechaza con un motivo. */
  revisar: (entregaId: number, body: { estado: "aprobada" | "rechazada"; motivo?: string }) =>
    api.post<EntregaPackaging>(`/packaging/entregas/${entregaId}/revision`, body, ESPERA),
  /** Qué manuales de marca hay cargados (30/12/2026). */
  manuales: () => api.get<ManualesPackaging>("/packaging/manuales", ESPERA),
  /** El link firmado para abrir un manual (dura 10 minutos). */
  enlaceDelManual: (tipo: TipoManualPackaging) =>
    api.get<{ url: string; nombre: string; vence_en: number }>(`/packaging/manuales/${tipo}/enlace`, ESPERA),
  /** Subir o reemplazar un manual (solo quien coordina): un PDF de hasta 25 MB. */
  subirManual: (tipo: TipoManualPackaging, archivo: File) => {
    const form = new FormData();
    form.append("archivo", archivo, archivo.name);
    return api.put<ManualDeMarcaPackaging & { reemplazo: boolean }>(`/packaging/manuales/${tipo}`, form, {
      timeout: esperaDeEntrega(pesoDelFormulario(form)),
      headers: { "Content-Type": "multipart/form-data" },
    });
  },
};

// ---------------------------------------------------------------------------
// El cronograma de los proyectos de la oficina (0126; Ivan, 22/12/2026: «una línea de tiempo de progreso de cada
// proyecto que estamos realizando, todo con seguimiento»). Lo puro, en lib/escuadron/proyectos.ts.
// ---------------------------------------------------------------------------

export type EstadoDeEtapaDelProyecto = "en_fila" | "en_curso" | "para_ivan" | "publicada" | "frenada" | "en_pausa";
export type TipoDeAtrasoDeEtapa = "a_tiempo" | "tarde" | "atrasada" | "esperando" | "no_arranco" | "sin_fecha" | "en_pausa";

export interface TarjetaDeLaEtapa {
  id: number;
  titulo: string;
  estado: EstadoEnLaPizarra;
  pr: string | null;
}

export interface EtapaDelProyecto {
  id: number;
  clave: string;
  orden: number;
  titulo: string;
  /** «Etapa 4», «Calendario»: la columna de la línea de tiempo. */
  nombre_corto: string | null;
  detalle: string;
  estado: EstadoDeEtapaDelProyecto;
  /** Si cuenta para el total y el porcentaje (todas menos las en pausa). */
  cuenta: boolean;
  porcentaje: number;
  peso: number;
  /** Días de Montevideo, «2026-12-23». */
  inicio_estimado: string | null;
  fin_estimado: string | null;
  inicio_real: string | null;
  fin_real: string | null;
  /** En días corridos (hora de Montevideo); lo calcula el servidor con su «hoy». */
  atraso: { tipo: TipoDeAtrasoDeEtapa; dias: number };
  esperando_a: string | null;
  pr: string | null;
  /** El suyo y el de sus tarjetas, sin repetir. */
  prs: string[];
  /** Las tarjetas que esperan a Ivan mientras otras partes de la etapa siguen (la etapa dice «en curso»). */
  partes_para_ivan: number;
  /** Abierta y sin fecha estimada: sin ella no se ven los atrasos. */
  sin_estimar: boolean;
  /** Lo que dicen sus tarjetas, si la etapa no lo tomó todavía (el enganche falló); si no, null. */
  desfasada: EstadoDeEtapaDelProyecto | null;
  tarjetas: TarjetaDeLaEtapa[];
}

export interface ProyectoDelEscuadron {
  id: number;
  clave: string;
  titulo: string;
  detalle: string;
  orden: number;
  archivado: boolean;
  /** Ponderado por el peso de cada etapa, sin las en pausa. */
  porcentaje: number;
  publicadas: number;
  total: number;
  estado: "terminado" | "en_curso" | "frenado" | "en_fila" | "en_pausa";
  inicio: string | null;
  fin_estimado: string | null;
  fin_real: string | null;
  atrasadas: number;
  atraso_max: number;
  /** Etapas abiertas sin fecha estimada. */
  sin_estimar: number;
  desfasadas: number;
  /** Etapas que esperan a Ivan, enteras o una parte. */
  esperan_a_ivan: number;
  /** La línea en castellano para las rutinas y los mails (la pantalla arma la suya con i18n). */
  resumen: string;
  etapas: EtapaDelProyecto[];
}

export interface EtapaQueEsperaAIvan {
  proyecto_id: number;
  proyecto: string;
  etapa_id: number;
  etapa: string;
  /** La tarjeta que tiene que decidir en la pizarra; si no tiene, el PR. */
  tarjeta_id: number | null;
  tarjeta: string | null;
  /** Si es una parte de la etapa (otras siguen en curso). */
  parte: boolean;
  pr: string | null;
}

export interface LosProyectosDelEscuadron {
  /** El día de hoy en Montevideo, del servidor. */
  hoy: string;
  puede_editar: boolean;
  /** Si mira Ivan, el único que decide en la pizarra («Te toca a vos»). */
  es_quien_publica: boolean;
  esperando_a_ivan: EtapaQueEsperaAIvan[];
  proyectos: ProyectoDelEscuadron[];
}

export interface CambioDeLaEtapa {
  id: number;
  cuando: string | null;
  campo: string;
  antes: string | null;
  despues: string | null;
  motivo: string;
  origen: "pizarra" | "persona" | "rutina" | "precarga";
  tarjeta_id: number | null;
  /** Solo para el equipo de Tienda. */
  quien: string | null;
}

export interface EtapaConSuHistorial {
  hoy: string;
  puede_editar: boolean;
  es_quien_publica: boolean;
  proyecto: { id: number; clave: string; titulo: string };
  etapa: EtapaDelProyecto;
  historial: CambioDeLaEtapa[];
}

export interface CambioDeEtapa {
  estado?: EstadoDeEtapaDelProyecto;
  porcentaje?: number;
  inicio_estimado?: string | null;
  fin_estimado?: string | null;
  inicio_real?: string | null;
  fin_real?: string | null;
  esperando_a?: string | null;
  /** Obligatorio al reprogramar (cambiar una fecha que ya estaba o pisar una real). */
  motivo?: string;
}

export const proyectosApi = {
  ver: () => api.get<LosProyectosDelEscuadron>("/escuadron/proyectos", ESPERA),
  etapa: (id: number) => api.get<EtapaConSuHistorial>(`/escuadron/proyectos/etapas/${id}`, ESPERA),
  cambiarEtapa: (id: number, cambio: CambioDeEtapa) =>
    api.patch<EtapaConSuHistorial>(`/escuadron/proyectos/etapas/${id}`, cambio, ESPERA),
};

/** Las sugerencias (0137, H-082): las deja cualquiera y ve en qué quedaron; verlas todas y cambiarles el estado
 *  pide sugerencias.gestionar (lib/sugerencias.ts). */
export const sugerenciasApi = {
  mias: () => api.get<MisSugerencias>("/sugerencias", ESPERA),
  dejar: (nueva: NuevaSugerencia) => api.post<Sugerencia>("/sugerencias", nueva, ESPERA),
  todas: (filtro: { estado?: EstadoSugerencia | ""; agencia?: string; equipo?: boolean }) =>
    api.get<TodasLasSugerencias>("/sugerencias/todas", {
      ...ESPERA,
      params: {
        ...(filtro.estado ? { estado: filtro.estado } : {}),
        ...(filtro.agencia ? { agencia: filtro.agencia } : {}),
        ...(filtro.equipo ? { equipo: true } : {}),
      },
    }),
  cambiar: (id: number, cambio: CambioDeSugerencia) => api.patch<Sugerencia>(`/sugerencias/${id}`, cambio, ESPERA),
};
