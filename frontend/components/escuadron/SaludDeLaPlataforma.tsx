"use client";

// La salud de la plataforma (22/12/2026), en la oficina (/escuadron#salud). Ivan: «tienen que probar toda la app… y
// tener la seguridad de qué anda y qué no anda», y verlo sin preguntar. Se pide al entrar, al volver a la pestaña y cada
// 5 minutos. La lógica, en lib/escuadron/salud.ts; el servidor, en GET /escuadron/salud.
//
// En un botón (30/12/2026). Ivan: «toda la sección de salud debería expandirse en un modal, no debería estar acá: dejalo
// como un botón que expande todo en un modal». En la página queda una sola línea, abajo del título (el estado con su
// ícono, «Salud de la plataforma», «4 cosas no andan · última prueba hoy 6:42» y «Ver»; si no se pudo traer, lo dice y
// vuelve a probar: lib/escuadron/salud.ts, botonDeSalud), así la escena de la oficina queda arriba, a la vista. Tocarla
// abre la ventana grande con todo lo de abajo; las de una falla, un área, la copia y la captura se apilan arriba de esa
// (Escape cierra solo la de arriba y el foco vuelve, sin mover la página, al botón que la abrió). Quién la abre lo
// decide la página (`abierta`): también el link /escuadron#salud de la prueba de la mañana.
//
// Ordenada (29/12/2026). Ivan: «esto está horrendo, ¿por qué están así las alertas?… me gusta, pero ordenalo». Con la
// estética de tablero de Clientes VIP (tarjetas blancas con borde y sombra leve sobre un fondo gris suave y el color
// siempre con su palabra o su ícono), de arriba abajo, primero lo que hay que atender.
//
// En ventanas (29/12/2026). Ivan: «está ordenado, está más lindo, pero debería ser modales que se abren por encima, no
// algo que genere scroll». Nada se despliega en la página: el recuadro entero entra en una pantalla de notebook y todo
// el detalle se abre en una ventana por encima (la Ventana común de la plataforma: velo, Escape y la X, el foco adentro
// y, en el celular, una hoja que sube desde abajo y ocupa la pantalla), con el scroll solo adentro de la ventana.
//  - El estado en una frase («4 cosas no andan · la última prueba fue hoy 6:42») y «Actualizar»; los datos de la
//    corrida (tardó, IA, versión) en chico.
//  - Lo que no anda: TODO lo que cuenta el número (en producción o en la copia), una línea por función (nombre, área,
//    si es de todos los días o de la copia y desde cuándo); tocarla abre la ventana con el detalle entero (quién lo vio,
//    el motivo, el detalle técnico, la captura y la pantalla).
//  - Al lado, cómo están todas las funciones: una barra partida fina y su leyenda con los números.
//  - Lo que encontró el Escuadrón en la copia y no cuenta como «no anda»: una fila con su conteo que abre la lista.
//  - Por área: una grilla de tarjetitas (4 columnas en una pantalla ancha, 3 en una notebook chica, 2 en la tableta y
//    1 en el celular) de la más grave a la que anda toda, con los chips de conteo (ícono y número, como la leyenda) y
//    los filtros de siempre; cada una abre la ventana con sus funciones.
// «Todo anda» se dice solo si hoy se probó algo en producción.

import { useCallback, useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import Link from "next/link";
import {
  AlertTriangle, CheckCircle2, ChevronRight, CircleDashed, Clock, ExternalLink, HeartPulse, ImageIcon, MinusCircle,
  RefreshCw, XCircle,
} from "lucide-react";
import { extractErrorDetail } from "@/lib/errors";
import {
  ESTADOS_DEL_PEOR_AL_MEJOR, botonDeSalud, contar, cuandoCorto, estadoDe, estadosConCuenta, filtrar, grupoDeArea,
  haceCuanto, loQueNoAnda, loQueNoAndaEnLaCopia, loQueSePuedeDecir, minutosDe, nombreCortoDeArea, nombreDeQuien,
  porArea, porcentaje, restoDelNombreDeArea, resultadoDe, rutaParaAbrir, versionCorta, type CuentasDeSalud,
  type EstadoMostrado, type FiltroDeSalud, type FuncionDeSalud, type ResultadoDeSalud,
  type SaludDeLaPlataforma as Panel,
} from "@/lib/escuadron/salud";
import { saludApi } from "@/lib/escuadron/saludApi";
import { TARJETA } from "@/components/clientes-vip/Tablero";
import Ventana from "@/components/ui/Ventana";

const CADA_MS = 5 * 60_000;

const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";

/** El aspecto de cada estado: su ícono (siempre con su palabra al lado, o en la leyenda), el color del ícono, la marca
 *  (el tramo de la barra) y el chip de conteo. Rojo = no anda; ámbar = hay que volver a probar; verde = anda; gris = no
 *  se pudo probar; gris claro y punteado = nunca se probó. */
const ESTADO: Record<EstadoMostrado, { Icono: typeof CheckCircle2; icono: string; marca: string; chip: string }> = {
  no_anda: {
    Icono: XCircle,
    icono: "text-red-600 dark:text-red-400",
    marca: "bg-red-600 dark:bg-red-400",
    chip: "border-red-200 bg-red-50 text-red-800 dark:border-red-800/80 dark:bg-red-950/60 dark:text-red-200",
  },
  no_se_pudo: {
    Icono: MinusCircle,
    icono: "text-slate-500 dark:text-slate-400",
    marca: "bg-slate-500 dark:bg-slate-400",
    chip: "border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200",
  },
  nunca: {
    Icono: CircleDashed,
    icono: "text-slate-400 dark:text-slate-500",
    marca: "bg-slate-300 dark:bg-slate-600",
    chip: "border-dashed border-slate-300 bg-white text-slate-600 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-300",
  },
  vencida: {
    Icono: Clock,
    icono: "text-amber-600 dark:text-amber-400",
    marca: "bg-amber-500 dark:bg-amber-400",
    chip: "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-800/80 dark:bg-amber-950/60 dark:text-amber-100",
  },
  anda: {
    Icono: CheckCircle2,
    icono: "text-emerald-600 dark:text-emerald-400",
    marca: "bg-emerald-600 dark:bg-emerald-400",
    chip: "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-800/80 dark:bg-emerald-950/60 dark:text-emerald-200",
  },
};

const CHIP = "inline-flex max-w-full items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium";
const CHIP_AREA = `${CHIP} border-slate-200 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200`;
const CHIP_FUERTE = `${CHIP} border-slate-800 bg-slate-800 text-white dark:border-slate-200 dark:bg-slate-200 dark:text-slate-900`;
const CHIP_COPIA = `${CHIP} border-violet-200 bg-violet-50 text-violet-800 dark:border-violet-800/80 dark:bg-violet-950/60 dark:text-violet-200`;
const CHIP_IA = `${CHIP} border-violet-200 bg-violet-100 text-violet-800 dark:border-violet-800/80 dark:bg-violet-900/50 dark:text-violet-200`;
/** El chip chico de las tarjetas de área: el ícono del estado y el número (lo que dice va para el lector y al pasar). */
const CHIP_CONTEO = "inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-1.5 py-px text-xs font-semibold tabular-nums";
const BOTON = "btn-secondary min-h-[44px] text-sm md:min-h-[38px]";
/** Los botones de cada función adentro de una ventana: livianos (son muchos), con 44 px de alto en el celular. */
const ACCION = `inline-flex min-h-[44px] items-center gap-1.5 rounded-lg px-2 text-xs font-medium text-brand-700 hover:bg-brand-50 hover:underline dark:text-brand-300 dark:hover:bg-slate-800 md:min-h-[30px] ${FOCO}`;
const SUBTITULO = "text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400";

/** Qué ventana está abierta: la de una falla, la de un área o la de los avisos de la copia. */
type Abierta = { tipo: "falla"; clave: string } | { tipo: "area"; clave: string } | { tipo: "copia" } | null;

/** El título de una tarjeta, con la rayita de color a la izquierda (como los encabezados de Clientes VIP). */
function TituloDeTarjeta({ rayita, children, derecha }: { rayita: string; children: ReactNode; derecha?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
      <h3 className="flex min-w-0 items-center gap-2.5 text-[0.95rem] font-semibold leading-tight text-slate-900 dark:text-slate-50">
        <span aria-hidden className={`h-5 w-1 shrink-0 rounded-full ${rayita}`} />
        {children}
      </h3>
      {derecha}
    </div>
  );
}

export default function SaludDeLaPlataforma({ abierta, onAbrir, onCerrar }: {
  /** La ventana grande, con el panel entero, abierta. */
  abierta: boolean;
  onAbrir: () => void;
  onCerrar: () => void;
}) {
  const { t } = useTranslation();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const [filtro, setFiltro] = useState<FiltroDeSalud>("todo");
  // La ventana de una falla, un área o la copia, arriba de la grande.
  const [detalle, setDetalle] = useState<Abierta>(null);
  const [captura, setCaptura] = useState<{ nombre: string; url: string | null; error: string | null } | null>(null);

  const traer = useCallback(() => {
    setCargando(true);
    saludApi.ver()
      .then(({ data }) => { setPanel(data); setError(null); })
      .catch((e) => setError(extractErrorDetail(e, t("salud.noSePudo", "No pude traer la salud de la plataforma. Probá de nuevo en un rato."))))
      .finally(() => setCargando(false));
  }, [t]);

  useEffect(() => {
    // La primera vez, apenas se monta (fuera del efecto: no pinta dos veces).
    const primera = setTimeout(traer, 0);
    const reloj = setInterval(() => { if (!document.hidden) traer(); }, CADA_MS);
    const alVolver = () => { if (!document.hidden) traer(); };
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      clearTimeout(primera);
      clearInterval(reloj);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [traer]);

  // La captura se baja con la sesión y se suelta al cerrar.
  useEffect(() => () => { if (captura?.url) URL.revokeObjectURL(captura.url); }, [captura]);

  // Se abre arriba de la ventana de la falla o del área (la Ventana común las apila: Escape cierra solo la de arriba
  // y el foco vuelve al botón que la abrió).
  const verCaptura = useCallback((f: FuncionDeSalud, entorno: "produccion" | "copia") => {
    setCaptura({ nombre: f.nombre, url: null, error: null });
    saludApi.captura(f.clave, entorno)
      .then(({ data }) => setCaptura({ nombre: f.nombre, url: URL.createObjectURL(data), error: null }))
      .catch(() => setCaptura({ nombre: f.nombre, url: null, error: t("salud.capturaNoEsta", "La captura ya no está (se guardan las últimas tres de cada función, 30 días).") }));
  }, [t]);

  const cerrar = useCallback(() => setDetalle(null), []);
  const cerrarCaptura = useCallback(() => setCaptura(null), []);
  // Al cerrar la grande no queda ninguna de las de arriba.
  const cerrarTodo = useCallback(() => {
    setDetalle(null);
    setCaptura(null);
    onCerrar();
  }, [onCerrar]);

  const ahora = panel ? new Date(panel.ahora) : new Date();

  const estadoEnPalabras = (e: EstadoMostrado) => ({
    anda: t("salud.anda", "Anda"),
    no_anda: t("salud.noAnda", "No anda"),
    no_se_pudo: t("salud.noSePudoProbar", "No se pudo probar"),
    vencida: t("salud.vencidaTitulo", "Hay que volver a probar"),
    nunca: t("salud.nunca", "Sin probar todavía"),
  }[e]);

  /** Lo que dice el chip de conteo de un estado en un área. */
  const enElChip = (e: EstadoMostrado, n: number) => ({
    no_anda: n === 1 ? t("salud.nNoAnda1", "1 no anda") : t("salud.nNoAndan", "{{n}} no andan", { n }),
    no_se_pudo: t("salud.nNoSePudo", "{{n}} sin poder probar", { n }),
    nunca: t("salud.nNunca", "{{n}} sin probar", { n }),
    vencida: t("salud.nVencidas", "{{n}} para volver a probar", { n }),
    anda: n === 1 ? t("salud.nAnda1", "1 anda") : t("salud.nAndan", "{{n}} andan", { n }),
  }[e]);

  const hace = (iso: string | null | undefined) => {
    const h = haceCuanto(iso, ahora);
    if (!h) return t("salud.nuncaProbada", "nunca se probó");
    if (h.unidad === "minutos") return h.n < 2 ? t("salud.haceUnMomento", "hace un momento") : t("salud.haceMinutos", "hace {{n}} min", { n: h.n });
    if (h.unidad === "horas") return t("salud.haceHoras", "hace {{n}} h", { n: h.n });
    return t("salud.haceDias", "hace {{n}} días", { n: h.n });
  };

  /** «desde hoy 6:43», «desde ayer 7:10» o «desde el 23/12». */
  const desde = (iso: string | null | undefined) => {
    const c = cuandoCorto(iso, ahora);
    if (!c) return null;
    if (c.cuando === "hoy") return t("salud.desdeHoy", "desde hoy {{hora}}", { hora: c.hora });
    if (c.cuando === "ayer") return t("salud.desdeAyer", "desde ayer {{hora}}", { hora: c.hora });
    return t("salud.desdeFecha", "desde el {{fecha}}", { fecha: c.fecha });
  };

  const critica = (c: string) => c === "alta"
    ? t("salud.criticaAlta", "Se usa todos los días")
    : c === "media" ? t("salud.criticaMedia", "Se usa cada semana") : t("salud.criticaBaja", "Se usa poco");

  const quienLoVio = (r: ResultadoDeSalud, entorno: "produccion" | "copia") => entorno === "copia"
    ? t("salud.loVioEnLaCopia", "lo vio {{quien}} en la copia", { quien: nombreDeQuien(r.quien) ?? t("salud.elEscuadron", "el Escuadrón") })
    : r.origen === "humo"
      ? t("salud.loVioLaManana", "lo vio la prueba de la mañana")
      : t("salud.loAnoto", "lo anotó {{quien}}", { quien: nombreDeQuien(r.quien) ?? t("salud.elEscuadron", "el Escuadrón") });

  const nFunciones = (n: number) => n === 1 ? t("salud.nFunciones1", "1 función") : t("salud.nFunciones", "{{n}} funciones", { n });

  const manana = panel?.corridas["humo-produccion"];
  const cuando = cuandoCorto(manana?.empezo_at, ahora);
  const minutos = minutosDe(manana);
  const version = versionCorta(manana?.commit);
  const fallas = panel ? loQueNoAnda(panel.funciones) : [];
  const sePuedeDecir = panel ? loQueSePuedeDecir(panel) : "nada_probado";
  const enLaCopia = panel ? loQueNoAndaEnLaCopia(panel.funciones) : [];
  // Las cuentas salen de las mismas funciones que la lista y las áreas (no del resumen del servidor): coinciden siempre.
  const cuentas: CuentasDeSalud | null = panel ? contar(panel.funciones) : null;
  const total = panel?.funciones.length ?? 0;
  const grupos = panel ? porArea(panel.areas, panel.funciones, filtrar(panel.funciones, filtro)) : [];
  const cobertura = panel?.resumen.cobertura_7_dias;
  const nombreDeArea = (clave: string) => panel?.areas.find(a => a.clave === clave)?.nombre ?? clave;

  const filtros: { valor: FiltroDeSalud; texto: string }[] = [
    { valor: "todo", texto: t("salud.filtroTodo", "Todo") },
    { valor: "no_anda", texto: t("salud.filtroNoAnda", "Lo que no anda") },
    { valor: "criticas", texto: t("salud.filtroCriticas", "Lo de todos los días") },
    { valor: "sin_probar", texto: t("salud.filtroSinProbar", "Lo que no se probó") },
  ];

  // La frase de arriba: cuántas cosas no andan (o que anda todo, o que hoy no se probó nada) y cuándo fue la prueba.
  const frase = [
    sePuedeDecir === "hay_fallas"
      ? (fallas.length === 1 ? t("salud.fraseNoAnda1", "1 cosa no anda") : t("salud.fraseNoAndan", "{{n}} cosas no andan", { n: fallas.length }))
      : sePuedeDecir === "todo_anda"
        ? t("salud.fraseTodoAnda", "Anda todo lo que se probó")
        : t("salud.fraseNadaProbado", "Hoy no se probó nada en producción"),
    manana && cuando
      ? t("salud.fraseUltima", "la última prueba fue {{cuando}} {{hora}}", {
        cuando: cuando.cuando === "hoy" ? t("salud.hoy", "hoy") : cuando.cuando === "ayer" ? t("salud.ayer", "ayer") : cuando.fecha,
        hora: cuando.hora,
      })
      : t("salud.fraseSinPrueba", "todavía no corrió la prueba de la mañana"),
  ].join(" · ");
  const IconoDeLaFrase = sePuedeDecir === "hay_fallas" ? XCircle : sePuedeDecir === "todo_anda" ? CheckCircle2 : MinusCircle;
  const colorDeLaFrase = sePuedeDecir === "hay_fallas" ? ESTADO.no_anda.icono : sePuedeDecir === "todo_anda" ? ESTADO.anda.icono : ESTADO.no_se_pudo.icono;
  const datosDeLaCorrida = manana
    ? [
      minutos !== null ? t("salud.tardo", "tardó {{n}} min", { n: minutos }) : t("salud.enCurso", "todavía corriendo"),
      manana.costo_ia_usd !== null ? t("salud.gasto", "gastó US$ {{n}} de IA", { n: manana.costo_ia_usd.toFixed(2).replace(".", ",") }) : null,
      version ? t("salud.version", "versión {{v}}", { v: version }) : null,
    ].filter(Boolean).join(" · ")
    : null;

  /** «Ver captura» y «Abrir la pantalla» de una función (los que haya). */
  const acciones = (f: FuncionDeSalud, r: ResultadoDeSalud | null, entorno: "produccion" | "copia", clase: string) => {
    const ruta = rutaParaAbrir(f);
    if (!r?.evidencia && !ruta) return null;
    return (
      <>
        {r?.evidencia && (
          <button type="button" onClick={() => verCaptura(f, entorno)} className={clase}>
            <ImageIcon size={14} aria-hidden />
            {t("salud.verCaptura", "Ver captura")}
          </button>
        )}
        {ruta && (
          <Link href={ruta} className={clase}>
            <ExternalLink size={14} aria-hidden />
            {t("salud.abrirPantalla", "Abrir la pantalla")}
          </Link>
        )}
      </>
    );
  };

  /** Una función adentro de la ventana de un área o de los avisos de la copia: su estado, cuándo se probó, el motivo,
   *  los avisos y los botones. */
  const fichaDeFuncion = (f: FuncionDeSalud, r: ResultadoDeSalud | null, e: EstadoMostrado, entorno: "produccion" | "copia", meta: string) => {
    const { Icono, icono } = ESTADO[e];
    const botones = acciones(f, r, entorno, ACCION);
    return (
      <li key={f.clave} data-salud-funcion className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-start sm:gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-2.5">
          <Icono size={16} className={`mt-0.5 shrink-0 ${icono}`} aria-hidden />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
              {f.nombre}
              {f.usa_ia && <span className="ml-1.5 rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold text-violet-800 dark:bg-violet-900/50 dark:text-violet-200">{t("salud.ia", "IA")}</span>}
            </p>
            <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
              <span className="font-medium text-slate-800 dark:text-slate-200">{estadoEnPalabras(e)}</span>
              {meta ? ` · ${meta}` : ""}
            </p>
            {r && e !== "anda" && r.error && (
              <p className="mt-1 whitespace-pre-wrap break-words text-xs text-slate-800 dark:text-slate-200">{r.error.trim()}</p>
            )}
            {r && r.avisos.length > 0 && <p className="mt-1 text-xs text-amber-800 dark:text-amber-300">{r.avisos.join(" · ")}</p>}
          </div>
        </div>
        {botones && <div className="-ml-2 flex shrink-0 flex-wrap gap-x-1 pl-[26px] sm:ml-0 sm:pl-0">{botones}</div>}
      </li>
    );
  };

  /** La ventana de una falla: lo que antes se desplegaba en la fila, entero. */
  const ventanaDeFalla = (f: FuncionDeSalud) => {
    const r = resultadoDe(f);
    const e = estadoDe(f);
    const entorno = f.actual?.entorno === "copia" ? "copia" : "produccion";
    const { Icono, icono } = ESTADO[e];
    const desdeCuando = r ? desde(r.desde_at) : null;
    const botones = acciones(f, r, entorno, BOTON);
    return (
      <Ventana
        hoja
        onCerrar={cerrar}
        titulo={(
          <span className="flex items-start gap-2">
            <Icono size={18} className={`mt-0.5 shrink-0 ${icono}`} aria-hidden />
            <span className="min-w-0">{f.nombre}</span>
          </span>
        )}
        bajada={nombreDeArea(f.area)}
        pie={botones ?? undefined}
      >
        <div data-salud-ventana="falla" className="space-y-4 text-sm">
          <div className="flex flex-wrap gap-1.5">
            <span className={`${CHIP} ${ESTADO[e].chip}`}>{estadoEnPalabras(e)}</span>
            {f.critica === "alta" && <span className={CHIP_FUERTE}>{t("salud.todosLosDias", "Todos los días")}</span>}
            {entorno === "copia" && <span className={CHIP_COPIA}>{t("salud.enLaCopia", "en la copia")}</span>}
            {f.usa_ia && <span className={CHIP_IA}>{t("salud.usaIa", "usa IA")}</span>}
          </div>
          {r ? (
            <>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                {[
                  e === "no_anda" && desdeCuando ? `${t("salud.noAnda", "No anda")} ${desdeCuando} (${hace(r.desde_at)})` : hace(r.probado_at),
                  e === "no_anda" && r.fallas_seguidas > 1 ? t("salud.seguidas", "{{n}} pruebas seguidas", { n: r.fallas_seguidas }) : null,
                  quienLoVio(r, entorno),
                  critica(f.critica),
                ].filter(Boolean).join(" · ")}
              </p>
              <section>
                <h3 className={SUBTITULO}>{t("salud.motivo", "Motivo")}</h3>
                <p className="mt-1 whitespace-pre-wrap break-words text-slate-900 dark:text-slate-100">
                  {r.error?.trim() || t("salud.sinMotivo", "Sin motivo anotado: mirá el detalle.")}
                </p>
              </section>
              {r.avisos.length > 0 && (
                <section>
                  <h3 className={SUBTITULO}>{t("salud.avisos", "Avisos")}</h3>
                  <ul className="mt-1 space-y-0.5 text-amber-800 dark:text-amber-300">
                    {r.avisos.map((a, i) => <li key={i}>{a}</li>)}
                  </ul>
                </section>
              )}
              {r.detalle && (
                <section>
                  <h3 className={SUBTITULO}>{t("salud.detalleTecnico", "Detalle técnico")}</h3>
                  <pre className="mt-1 whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-slate-50 p-2.5 font-mono text-[11px] text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">{r.detalle}</pre>
                </section>
              )}
            </>
          ) : (
            <p className="text-slate-700 dark:text-slate-300">{t("salud.nuncaProbada", "nunca se probó")}</p>
          )}
        </div>
      </Ventana>
    );
  };

  /** La ventana de un área: sus funciones (las que pasan el filtro), lo peor primero. */
  const ventanaDeArea = (clave: string) => {
    if (!panel) return null;
    const grupo = grupoDeArea(panel.areas, panel.funciones, clave, filtro);
    if (!grupo) return null;
    const { area, cuentas: delArea, peor, funciones } = grupo;
    const { Icono, icono } = ESTADO[peor];
    const todas = Object.values(delArea).reduce((s, n) => s + n, 0);
    const conFiltro = filtro !== "todo"
      ? t("salud.conFiltro", "Con el filtro «{{filtro}}»: {{n}} de {{total}}", {
        filtro: filtros.find(x => x.valor === filtro)?.texto ?? filtro, n: funciones.length, total: todas,
      })
      : null;
    return (
      <Ventana
        hoja
        onCerrar={cerrar}
        titulo={(
          <span className="flex items-center gap-2">
            <Icono size={18} className={`shrink-0 ${icono}`} aria-hidden />
            <span className="sr-only">{estadoEnPalabras(peor)}: </span>
            <span className="min-w-0">{nombreCortoDeArea(area.nombre)}</span>
          </span>
        )}
        bajada={[restoDelNombreDeArea(area.nombre), nFunciones(todas)].filter(Boolean).join(" · ")}
      >
        <div data-salud-ventana="area">
          <div className="flex flex-wrap items-center gap-1.5">
            {estadosConCuenta(delArea).map(e => (
              <span key={e} className={`${CHIP} ${ESTADO[e].chip}`}>
                <span aria-hidden className={`h-1.5 w-1.5 shrink-0 rounded-full ${e === "nunca" ? "border border-slate-400 dark:border-slate-500" : ESTADO[e].marca}`} />
                {enElChip(e, delArea[e])}
              </span>
            ))}
          </div>
          {conFiltro && <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">{conFiltro}</p>}
          <ul className="mt-3 divide-y divide-slate-200 border-t border-slate-200 pt-3 dark:divide-slate-700/70 dark:border-slate-700/80">
            {funciones.map(f => {
              const e = estadoDe(f);
              const r = resultadoDe(f);
              const entorno = f.actual?.entorno === "copia" ? "copia" : "produccion";
              const meta = [
                f.actual
                  ? (f.actual.entorno === "copia"
                    ? t("salud.probadoEnLaCopia", "probado en la copia {{hace}}", { hace: hace(f.actual.probado_at) })
                    : t("salud.probado", "probado {{hace}}", { hace: hace(f.actual.probado_at) }))
                  : t("salud.nuncaProbadaFila", "nunca se probó"),
                f.actual?.vencida && e !== "vencida" ? t("salud.vencida", "hay que volver a probarla") : null,
                r?.ms ? `${(r.ms / 1000).toFixed(1).replace(".", ",")} s` : null,
                critica(f.critica),
              ].filter(Boolean).join(" · ");
              return fichaDeFuncion(f, r, e, entorno, meta);
            })}
          </ul>
        </div>
      </Ventana>
    );
  };

  /** La ventana de lo que encontró el Escuadrón en la copia (y no cuenta como «no anda»). */
  const ventanaDeLaCopia = () => (
    <Ventana
      hoja
      onCerrar={cerrar}
      titulo={t("salud.enLaCopiaTitulo", "Lo que encontró el Escuadrón en la copia")}
      bajada={t("salud.enLaCopiaBajada", "De la sesión de cada noche: no anduvo en la copia y producción todavía no lo vio andar después. No cuenta en «no anda».")}
    >
      <ul data-salud-ventana="copia" className="divide-y divide-slate-200 dark:divide-slate-700/70">
        {enLaCopia.map(f => {
          const r = f.copia!;
          const meta = [
            nombreCortoDeArea(nombreDeArea(f.area)),
            `${quienLoVio(r, "copia")} ${hace(r.probado_at)}`,
            critica(f.critica),
          ].join(" · ");
          return fichaDeFuncion(f, r, "no_anda", "copia", meta);
        })}
      </ul>
    </Ventana>
  );

  const laVentana = (() => {
    if (!panel || !detalle) return null;
    if (detalle.tipo === "falla") {
      const f = panel.funciones.find(x => x.clave === detalle.clave);
      return f ? ventanaDeFalla(f) : null;
    }
    if (detalle.tipo === "area") return ventanaDeArea(detalle.clave);
    return enLaCopia.length > 0 ? ventanaDeLaCopia() : null;
  })();

  // El botón de la página: una línea con el estado (o que está mirando, o que no se pudo traer).
  const boton = botonDeSalud(panel, !!error);
  const Boton = boton.tipo === "cargando" ? HeartPulse : boton.tipo === "error" ? AlertTriangle
    : boton.dice === "hay_fallas" ? XCircle : boton.dice === "todo_anda" ? CheckCircle2 : MinusCircle;
  const colorDelBoton = boton.tipo === "cargando" ? "text-slate-400 dark:text-slate-500"
    : boton.tipo === "error" ? "text-amber-600 dark:text-amber-400"
      : boton.dice === "hay_fallas" ? ESTADO.no_anda.icono : boton.dice === "todo_anda" ? ESTADO.anda.icono : ESTADO.no_se_pudo.icono;
  const fraseDelBoton = boton.tipo === "cargando"
    ? t("salud.botonCargando", "Mirando cómo está…")
    : boton.tipo === "error"
      ? t("salud.botonError", "No la pude traer")
      : [
        boton.dice === "hay_fallas"
          ? (boton.fallas === 1 ? t("salud.fraseNoAnda1", "1 cosa no anda") : t("salud.fraseNoAndan", "{{n}} cosas no andan", { n: boton.fallas }))
          : boton.dice === "todo_anda"
            ? t("salud.fraseTodoAnda", "Anda todo lo que se probó")
            : t("salud.fraseNadaProbado", "Hoy no se probó nada en producción"),
        boton.ultima
          ? t("salud.botonUltima", "última prueba {{cuando}} {{hora}}", {
            cuando: boton.ultima.cuando === "hoy" ? t("salud.hoy", "hoy") : boton.ultima.cuando === "ayer" ? t("salud.ayer", "ayer") : boton.ultima.fecha,
            hora: boton.ultima.hora,
          })
          : t("salud.botonSinPrueba", "sin la prueba de la mañana"),
        boton.desactualizado ? t("salud.botonDesactualizado", "sin actualizar") : null,
      ].filter(Boolean).join(" · ");

  return (
    <>
      {/* id="salud": el link /escuadron#salud baja hasta acá (y la página abre la ventana). */}
      <div id="salud" className="scroll-mt-20">
        <button
          type="button"
          data-salud-boton
          aria-haspopup={boton.tipo === "error" ? undefined : "dialog"}
          onClick={boton.tipo === "error" ? traer : onAbrir}
          disabled={boton.tipo === "error" && cargando}
          className={`flex min-h-[44px] w-full items-center gap-2.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-left shadow-sm transition-colors hover:border-slate-300 hover:bg-slate-50 disabled:opacity-60 dark:border-white/10 dark:bg-navy-900 dark:hover:border-white/20 dark:hover:bg-slate-800/60 sm:px-4 ${FOCO}`}
        >
          <Boton size={18} className={`shrink-0 ${colorDelBoton} ${boton.tipo === "cargando" ? "animate-pulse motion-reduce:animate-none" : ""}`} aria-hidden />
          {/* En la compu, una línea; en el celular, el nombre arriba y la frase abajo, entera (no entran juntos en 390 px
              y cortada perdía la hora). */}
          <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-2">
            <span className="block whitespace-nowrap text-sm font-semibold text-slate-900 dark:text-slate-50">
              {t("salud.titulo", "Salud de la plataforma")}
            </span>
            <span aria-hidden className="hidden text-slate-300 dark:text-slate-600 sm:inline">·</span>
            <span className={`block text-sm sm:truncate ${boton.tipo === "error" ? "text-amber-800 dark:text-amber-300" : "text-slate-700 dark:text-slate-300"}`}>
              {fraseDelBoton}
            </span>
          </span>
          <span className="ml-auto inline-flex shrink-0 items-center gap-0.5 text-sm font-medium text-brand-700 dark:text-brand-300">
            {boton.tipo === "error" ? (
              <>
                <RefreshCw size={14} className={cargando ? "animate-spin motion-reduce:animate-none" : ""} aria-hidden />
                {t("salud.probarDeNuevo", "Probar de nuevo")}
              </>
            ) : (
              <>
                {/* En el celular, solo la flecha (el lector de pantalla igual oye «Ver»). */}
                <span className="max-sm:sr-only">{t("salud.ver", "Ver")}</span>
                <ChevronRight size={18} aria-hidden />
              </>
            )}
          </span>
        </button>
      </div>

      {abierta && (
        <Ventana
          hoja
          ancho="enorme"
          onCerrar={cerrarTodo}
          titulo={(
            <span className="flex items-center gap-2">
              <HeartPulse size={18} className="shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
              {t("salud.titulo", "Salud de la plataforma")}
            </span>
          )}
        >
          <div data-salud-ventana="panel">
            {/* El estado en una frase y los datos de la corrida en chico. */}
            <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
              <div className="min-w-0 flex-1">
                {panel ? (
                  <p className="flex items-start gap-2 text-lg font-semibold leading-snug text-slate-900 dark:text-slate-50">
                    <IconoDeLaFrase size={20} className={`mt-[3px] shrink-0 ${colorDeLaFrase}`} aria-hidden />
                    <span className="min-w-0">{frase}</span>
                  </p>
                ) : !error && (
                  <div aria-hidden className="mt-2 h-6 w-72 max-w-full animate-pulse rounded-md bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
                )}
                {panel && datosDeLaCorrida && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 sm:pl-7">{datosDeLaCorrida}</p>
                )}
              </div>
              <button type="button" onClick={traer} disabled={cargando} className="btn-secondary min-h-[44px] md:min-h-[40px]">
                <RefreshCw size={15} className={cargando ? "animate-spin motion-reduce:animate-none" : ""} aria-hidden />
                {t("salud.actualizar", "Actualizar")}
              </button>
            </div>

            {error && !panel && (
              <p role="alert" className="mt-3 rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-700/60 dark:bg-red-950/40 dark:text-red-200">
                {error}
              </p>
            )}
            {error && panel && (
              <p className="mt-2 text-xs text-amber-800 dark:text-amber-300">{t("salud.desactualizado", "No pude actualizar: se ve lo último que supe.")}</p>
            )}

            {!panel && !error && (
              <div aria-hidden className="mt-3 space-y-2.5 rounded-xl bg-slate-100/80 p-2 dark:bg-slate-950/50 sm:p-2.5">
                {[0, 1].map(i => <div key={i} className="h-24 animate-pulse rounded-xl bg-white motion-reduce:animate-none dark:bg-slate-900" />)}
              </div>
            )}

            {panel && cuentas && (
              <>
                {panel.falta_la_de_la_manana && (
                  <p role="alert" className="mt-3 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-600/60 dark:bg-amber-950/40 dark:text-amber-100">
                    <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
                    {t("salud.faltaLaDeLaManana", "La prueba de esta mañana no corrió: lo que se ve abajo puede estar viejo. Mirá la rutina «Escuadrón Lechuza: prueba de punta a punta».")}
                  </p>
                )}

                <div className="mt-3 space-y-2.5 rounded-xl bg-slate-100/80 p-2 dark:bg-slate-950/50 sm:p-2.5">
                  <div className="grid gap-2.5 lg:grid-cols-[minmax(0,1fr)_minmax(0,21rem)]">
                    <div className="min-w-0 space-y-2.5">
                      {/* 1. Lo que no anda: todo lo que cuenta el número, una línea por función; el detalle, en su ventana. */}
                      <div className={`${TARJETA} overflow-hidden`}>
                        <div className="px-3 pb-2 pt-2.5 sm:px-4">
                          <TituloDeTarjeta
                            rayita={sePuedeDecir === "hay_fallas" ? ESTADO.no_anda.marca : sePuedeDecir === "todo_anda" ? ESTADO.anda.marca : ESTADO.no_se_pudo.marca}
                            derecha={sePuedeDecir === "hay_fallas" ? <span className={`${CHIP} ${ESTADO.no_anda.chip}`}>{enElChip("no_anda", fallas.length)}</span> : undefined}
                          >
                            {t("salud.loQueNoAnda", "Lo que no anda")}
                          </TituloDeTarjeta>
                        </div>
                        {sePuedeDecir === "nada_probado" ? (
                          <p className="flex items-start gap-2 px-3 pb-3 text-sm text-slate-700 dark:text-slate-200 sm:px-4">
                            <MinusCircle size={16} className={`mt-0.5 shrink-0 ${ESTADO.no_se_pudo.icono}`} aria-hidden />
                            {t("salud.nadaProbado", "En las últimas 24 horas no se probó nada en producción: todavía no se puede decir que algo ande.")}
                          </p>
                        ) : sePuedeDecir === "todo_anda" ? (
                          <p className="flex items-start gap-2 px-3 pb-3 text-sm text-slate-700 dark:text-slate-200 sm:px-4">
                            <CheckCircle2 size={16} className={`mt-0.5 shrink-0 ${ESTADO.anda.icono}`} aria-hidden />
                            {t("salud.todoAnda", "Anda todo lo que se probó en producción en las últimas 24 horas ({{n}} funciones).", { n: panel.resumen.probadas_en_produccion_hoy })}
                          </p>
                        ) : (
                          <ul className="divide-y divide-slate-200 border-t border-slate-200 dark:divide-slate-700/80 dark:border-slate-700/80">
                            {fallas.map(f => {
                              const r = resultadoDe(f);
                              if (!r) return null;
                              const entorno = f.actual?.entorno === "copia" ? "copia" : "produccion";
                              const desdeCuando = desde(r.desde_at);
                              return (
                                <li key={f.clave}>
                                  <button
                                    type="button"
                                    data-salud-falla
                                    aria-haspopup="dialog"
                                    onClick={() => setDetalle({ tipo: "falla", clave: f.clave })}
                                    className={`flex min-h-[44px] w-full items-center gap-2.5 px-3 py-1.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 sm:px-4 md:min-h-[36px] ${FOCO}`}
                                  >
                                    <XCircle size={16} className={`shrink-0 ${ESTADO.no_anda.icono}`} aria-hidden />
                                    <span className="min-w-0 truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
                                      <span className="sr-only">{t("salud.noAnda", "No anda")}: </span>{f.nombre}
                                    </span>
                                    {/* En la tableta y el celular, solo el nombre (y desde cuándo). En la compu, los chips usan el
                                        lugar que deja el nombre (que va primero): el que no entra entero pasa a
                                        una segunda línea que no se ve. El primer lugar es de un separador sin ancho y con el
                                        alto de un chip, así hasta el del área puede pasar abajo (el primero de una línea nunca
                                        baja) sin que se asome. */}
                                    <span className="hidden max-h-[1.5rem] min-w-0 shrink-[100] flex-wrap items-center gap-y-2 overflow-hidden lg:flex">
                                      <span aria-hidden className="invisible inline-flex w-0 overflow-hidden whitespace-nowrap border-y py-0.5 text-xs">{" "}</span>
                                      <span className={`${CHIP_AREA} mr-1.5`} title={nombreDeArea(f.area)}>{nombreCortoDeArea(nombreDeArea(f.area))}</span>
                                      {f.critica === "alta" && <span className={`${CHIP_FUERTE} mr-1.5`}>{t("salud.todosLosDias", "Todos los días")}</span>}
                                      {entorno === "copia" && <span className={`${CHIP_COPIA} mr-1.5`}>{t("salud.enLaCopia", "en la copia")}</span>}
                                    </span>
                                    {desdeCuando && (
                                      <span className="ml-auto hidden shrink-0 whitespace-nowrap text-xs font-medium text-slate-600 dark:text-slate-300 sm:block">{desdeCuando}</span>
                                    )}
                                    <ChevronRight size={16} aria-hidden className="ml-auto shrink-0 text-slate-400 dark:text-slate-500 sm:ml-0" />
                                  </button>
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </div>

                      {/* 2. Lo que encontró el Escuadrón en la copia y no cuenta como «no anda»: una fila que abre la lista. */}
                      {enLaCopia.length > 0 && (
                        <button
                          type="button"
                          data-salud-copia
                          aria-haspopup="dialog"
                          onClick={() => setDetalle({ tipo: "copia" })}
                          className={`${TARJETA} flex min-h-[44px] w-full items-center gap-2.5 px-3 py-2 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 sm:px-4 ${FOCO}`}
                        >
                          <span aria-hidden className={`h-5 w-1 shrink-0 rounded-full ${ESTADO.vencida.marca}`} />
                          <span className="min-w-0 flex-1 truncate text-[0.95rem] font-semibold leading-tight text-slate-900 dark:text-slate-50">
                            {t("salud.enLaCopiaTitulo", "Lo que encontró el Escuadrón en la copia")}
                          </span>
                          <span className={`${CHIP} ${ESTADO.vencida.chip}`}>
                            {enLaCopia.length === 1 ? t("salud.nAvisos1", "1 aviso") : t("salud.nAvisos", "{{n}} avisos", { n: enLaCopia.length })}
                          </span>
                          <ChevronRight size={16} aria-hidden className="shrink-0 text-slate-400 dark:text-slate-500" />
                        </button>
                      )}
                    </div>

                    {/* 3. Cómo están todas: una barra partida fina y su leyenda con los números (la de los chips de abajo). */}
                    <div className={`${TARJETA} px-3 py-2.5 sm:px-4`}>
                      <TituloDeTarjeta rayita="bg-slate-400 dark:bg-slate-500">
                        {t("salud.comoEstan", "Cómo están las {{n}} funciones", { n: total })}
                      </TituloDeTarjeta>
                      <div
                        role="img"
                        aria-label={ESTADOS_DEL_PEOR_AL_MEJOR.map(e => `${cuentas[e]} ${estadoEnPalabras(e).toLowerCase()}`).join(", ")}
                        className="mt-3 flex h-2 w-full gap-[2px] overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
                      >
                        {ESTADOS_DEL_PEOR_AL_MEJOR.filter(e => cuentas[e] > 0).map(e => (
                          <span
                            key={e}
                            title={`${estadoEnPalabras(e)}: ${cuentas[e]} (${porcentaje(cuentas[e], total)} %)`}
                            className={`h-full min-w-[3px] ${ESTADO[e].marca}`}
                            style={{ flexGrow: cuentas[e], flexBasis: 0 }}
                          />
                        ))}
                      </div>
                      <ul className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5" aria-label={t("salud.cuentas", "Cuántas funciones, por estado")}>
                        {ESTADOS_DEL_PEOR_AL_MEJOR.map(e => {
                          const { Icono, icono } = ESTADO[e];
                          const cero = cuentas[e] === 0;
                          return (
                            <li key={e} className={`flex items-center gap-1.5 text-sm ${cero ? "text-slate-400 dark:text-slate-500" : "text-slate-700 dark:text-slate-200"}`}>
                              <Icono size={15} className={`shrink-0 ${cero ? "text-slate-300 dark:text-slate-600" : icono}`} aria-hidden />
                              <span className={`font-semibold ${cero ? "" : "text-slate-900 dark:text-slate-50"}`}>{cuentas[e]}</span>
                              {estadoEnPalabras(e)}
                            </li>
                          );
                        })}
                      </ul>
                      {cobertura && (
                        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                          {t("salud.coberturaPct", "Probado en los últimos 7 días: {{n}} de {{total}} funciones ({{pct}} %)", {
                            n: cobertura.probadas, total: cobertura.total, pct: porcentaje(cobertura.probadas, cobertura.total),
                          })}
                        </p>
                      )}
                    </div>
                  </div>

                  {/* 4. Por área: tarjetitas de la más grave a la que anda toda; cada una abre su ventana. */}
                  <div className={`${TARJETA} px-3 pb-3 pt-2.5 sm:px-4`}>
                    <TituloDeTarjeta
                      rayita="bg-slate-400 dark:bg-slate-500"
                      derecha={(
                        <div role="group" aria-label={t("salud.filtrar", "Filtrar")} className="flex flex-wrap gap-1.5">
                          {filtros.map(({ valor, texto }) => (
                            <button
                              key={valor}
                              type="button"
                              aria-pressed={filtro === valor}
                              onClick={() => setFiltro(valor)}
                              className={`min-h-[44px] rounded-full border px-3 text-xs font-medium transition-colors md:min-h-[30px] ${filtro === valor
                                ? "border-brand-600 bg-brand-600 text-white dark:border-brand-400 dark:bg-brand-500"
                                : "border-slate-300 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800"}`}
                            >
                              {texto}
                            </button>
                          ))}
                        </div>
                      )}
                    >
                      {t("salud.porArea", "Por área")}
                    </TituloDeTarjeta>
                    {grupos.length === 0 ? (
                      <p className="mt-2.5 text-sm text-slate-600 dark:text-slate-400">{t("salud.nadaConEsteFiltro", "Nada con este filtro.")}</p>
                    ) : (
                      <ul className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3 min-[1400px]:grid-cols-4">
                        {grupos.map(({ area, cuentas: delArea, peor }) => {
                          const { Icono, icono } = ESTADO[peor];
                          return (
                            <li key={area.clave} className="min-w-0">
                              <button
                                type="button"
                                data-salud-area
                                aria-haspopup="dialog"
                                title={area.nombre}
                                onClick={() => setDetalle({ tipo: "area", clave: area.clave })}
                                className={`flex h-full min-h-[44px] w-full flex-wrap content-start items-center gap-x-2 gap-y-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-left transition-colors hover:border-slate-400 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-500 dark:hover:bg-slate-800/70 ${FOCO}`}
                              >
                                {/* El nombre y los chips en una línea si entran (así la grilla queda corta también con 3, 2
                                    o 1 columnas); si no, y siempre con 4, los chips abajo. */}
                                <span className="flex min-w-0 flex-auto items-center gap-2 min-[1400px]:basis-full">
                                  <Icono size={16} className={`shrink-0 ${icono}`} aria-hidden />
                                  <span className="sr-only">{estadoEnPalabras(peor)}: </span>
                                  <span className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900 dark:text-slate-50">{nombreCortoDeArea(area.nombre)}</span>
                                </span>
                                <span className="flex flex-wrap items-center gap-1 pl-6">
                                  {estadosConCuenta(delArea).map(e => {
                                    const { Icono: IconoChip } = ESTADO[e];
                                    return (
                                      <span key={e} className={`${CHIP_CONTEO} ${ESTADO[e].chip}`} title={enElChip(e, delArea[e])}>
                                        <IconoChip size={12} className="shrink-0" aria-hidden />
                                        <span aria-hidden>{delArea[e]}</span>
                                        <span className="sr-only">{enElChip(e, delArea[e])}</span>
                                      </span>
                                    );
                                  })}
                                </span>
                              </button>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </div>
              </>
            )}
          </div>
        </Ventana>
      )}

      {/* Las de arriba de la grande (van después: se apilan encima y Escape cierra solo la de arriba). */}
      {abierta && laVentana}

      {abierta && captura && (
        <Ventana hoja ancho="grande" onCerrar={cerrarCaptura} titulo={t("salud.capturaDe", "Captura: {{nombre}}", { nombre: captura.nombre })}>
          {captura.url ? (
            // eslint-disable-next-line @next/next/no-img-element -- es un blob bajado con la sesión, no una imagen pública
            <img src={captura.url} alt={t("salud.capturaDe", "Captura: {{nombre}}", { nombre: captura.nombre })} className="h-auto w-full rounded-lg" />
          ) : captura.error ? (
            <p className="text-sm text-slate-700 dark:text-slate-300">{captura.error}</p>
          ) : (
            <div aria-hidden className="h-64 w-full animate-pulse rounded-lg bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
          )}
        </Ventana>
      )}
    </>
  );
}
