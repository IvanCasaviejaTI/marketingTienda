"use client";

// La salud de la plataforma (22/12/2026), arriba de todo en la oficina (/escuadron#salud). Ivan: «tienen que probar
// toda la app… y tener la seguridad de qué anda y qué no anda», y verlo sin preguntar. Se pide al entrar, al volver a
// la pestaña y cada 5 minutos. La lógica, en lib/escuadron/salud.ts; el servidor, en GET /escuadron/salud.
//
// Ordenada (29/12/2026). Ivan: «esto está horrendo, ¿por qué están así las alertas?… me gusta, pero ordenalo». Con la
// estética de tablero de Clientes VIP (tarjetas blancas con borde y sombra leve sobre un fondo gris suave, el color
// siempre con su palabra y lo que se abre con la animación de Animado), de arriba abajo, primero lo que hay que atender:
//  - El estado en una frase («4 cosas no andan · la última prueba fue hoy 6:42») y «Actualizar»; los datos de la
//    corrida (tardó, IA, versión) en chico.
//  - Lo que no anda: TODO lo que cuenta el número (en producción o en la copia), una fila por función con su área, desde
//    cuándo, si se usa todos los días y el motivo en una línea; el detalle, al tocarla.
//  - Lo que encontró el Escuadrón en la copia y no cuenta como «no anda»: avisos de una línea en un desplegable cerrado.
//  - Cómo están todas las funciones: una barra partida fina y su leyenda con los números (lo que está en 0, en gris).
//  - Por área: de la más grave a la que anda toda, con chips de conteo con color y los filtros de siempre.
// «Todo anda» se dice solo si hoy se probó algo en producción.

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import Link from "next/link";
import {
  AlertTriangle, CheckCircle2, ChevronDown, CircleDashed, Clock, ExternalLink, HeartPulse, ImageIcon, MinusCircle,
  RefreshCw, X, XCircle,
} from "lucide-react";
import { extractErrorDetail } from "@/lib/errors";
import {
  ESTADOS_DEL_PEOR_AL_MEJOR, contar, cuandoCorto, errorEnUnaFrase, estadoDe, filtrar, haceCuanto, loQueNoAnda,
  loQueNoAndaEnLaCopia, loQueSePuedeDecir, minutosDe, nombreCortoDeArea, nombreDeQuien, porArea, porcentaje,
  restoDelNombreDeArea, resultadoDe, rutaParaAbrir, versionCorta, type CuentasDeSalud, type EstadoMostrado,
  type FiltroDeSalud, type FuncionDeSalud, type ResultadoDeSalud, type SaludDeLaPlataforma as Panel,
} from "@/lib/escuadron/salud";
import { saludApi } from "@/lib/escuadron/saludApi";
import { Animado, TARJETA } from "@/components/clientes-vip/Tablero";

const CADA_MS = 5 * 60_000;

const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";

/** El aspecto de cada estado: su ícono (siempre con su palabra al lado), el color del ícono, la marca (el punto, el
 *  tramo de la barra) y el chip de conteo. Rojo = no anda; ámbar = hay que volver a probar; verde = anda; gris = no se
 *  pudo probar; gris claro y punteado = nunca se probó. */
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
const BOTON_CHICO = "btn-secondary min-h-[44px] text-xs md:min-h-[36px]";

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

export default function SaludDeLaPlataforma() {
  const { t } = useTranslation();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const [filtro, setFiltro] = useState<FiltroDeSalud>("todo");
  const [abiertas, setAbiertas] = useState<Set<string>>(() => new Set());
  const [areasAbiertas, setAreasAbiertas] = useState<Set<string>>(() => new Set());
  const [verCopia, setVerCopia] = useState(false);
  const [captura, setCaptura] = useState<{ nombre: string; url: string | null; error: string | null } | null>(null);
  const botonDeLaCaptura = useRef<HTMLButtonElement | null>(null);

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

  // El link del mail o de la oficina lleva a /escuadron#salud: la página se arma en el navegador, así que se baja acá
  // cuando el panel ya tiene algo, una sola vez.
  const yaBajo = useRef(false);
  useEffect(() => {
    if (!panel || yaBajo.current) return;
    yaBajo.current = true;
    if (window.location.hash === "#salud") document.getElementById("salud")?.scrollIntoView({ block: "start" });
  }, [panel]);

  // La captura se baja con la sesión y se suelta al cerrar.
  useEffect(() => () => { if (captura?.url) URL.revokeObjectURL(captura.url); }, [captura]);

  const verCaptura = useCallback((f: FuncionDeSalud, entorno: "produccion" | "copia", boton: HTMLButtonElement) => {
    botonDeLaCaptura.current = boton;
    setCaptura({ nombre: f.nombre, url: null, error: null });
    saludApi.captura(f.clave, entorno)
      .then(({ data }) => setCaptura({ nombre: f.nombre, url: URL.createObjectURL(data), error: null }))
      .catch(() => setCaptura({ nombre: f.nombre, url: null, error: t("salud.capturaNoEsta", "La captura ya no está (se guardan las últimas tres de cada función, 30 días).") }));
  }, [t]);

  const cerrarCaptura = useCallback(() => {
    setCaptura(null);
    setTimeout(() => botonDeLaCaptura.current?.focus(), 0);
  }, []);

  useEffect(() => {
    if (!captura) return;
    const alTeclear = (e: KeyboardEvent) => { if (e.key === "Escape") cerrarCaptura(); };
    document.addEventListener("keydown", alTeclear);
    return () => document.removeEventListener("keydown", alTeclear);
  }, [captura, cerrarCaptura]);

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

  const alternar = (setter: (f: (s: Set<string>) => Set<string>) => void, clave: string) => setter(s => {
    const nuevo = new Set(s);
    if (nuevo.has(clave)) nuevo.delete(clave); else nuevo.add(clave);
    return nuevo;
  });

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

  const elegirFiltro = (valor: FiltroDeSalud) => {
    setFiltro(valor);
    // Con un filtro, las áreas que quedan se abren; con «Todo», se cierran.
    setAreasAbiertas(valor === "todo" || !panel
      ? new Set()
      : new Set(porArea(panel.areas, panel.funciones, filtrar(panel.funciones, valor)).map(g => g.area.clave)));
  };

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

  /** El detalle de una falla o de un aviso: quién lo vio, el motivo entero, los avisos, el detalle técnico y los botones. */
  const detalleDe = (f: FuncionDeSalud, r: ResultadoDeSalud, entorno: "produccion" | "copia", deUnaFalla: boolean) => {
    const ruta = rutaParaAbrir(f);
    const desdeCuando = desde(r.desde_at);
    return (
      <div className="space-y-2 text-sm">
        <p className="text-xs text-slate-600 dark:text-slate-300">
          {[
            deUnaFalla && desdeCuando ? `${t("salud.noAnda", "No anda")} ${desdeCuando} (${hace(r.desde_at)})` : hace(r.probado_at),
            deUnaFalla && r.fallas_seguidas > 1 ? t("salud.seguidas", "{{n}} pruebas seguidas", { n: r.fallas_seguidas }) : null,
            quienLoVio(r, entorno),
            critica(f.critica),
            f.usa_ia ? t("salud.usaIa", "usa IA") : null,
          ].filter(Boolean).join(" · ")}
        </p>
        {/* El motivo entero, si es más que la línea que ya se ve en la fila. */}
        {r.error && r.error.trim() !== errorEnUnaFrase(r.error) && (
          <p className="whitespace-pre-wrap break-words text-slate-900 dark:text-slate-100">{r.error}</p>
        )}
        {r.avisos.length > 0 && (
          <ul className="space-y-0.5 text-xs text-amber-800 dark:text-amber-300">
            {r.avisos.map((a, i) => <li key={i}>{a}</li>)}
          </ul>
        )}
        {r.detalle && (
          <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-white p-2 font-mono text-[11px] text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">{r.detalle}</pre>
        )}
        {(r.evidencia || ruta) && (
          <div className="flex flex-wrap gap-2 pt-0.5">
            {r.evidencia && (
              <button type="button" onClick={(e) => verCaptura(f, entorno, e.currentTarget)} className={BOTON_CHICO}>
                <ImageIcon size={14} aria-hidden />
                {t("salud.verCaptura", "Ver captura")}
              </button>
            )}
            {ruta && (
              <Link href={ruta} className={BOTON_CHICO}>
                <ExternalLink size={14} aria-hidden />
                {t("salud.abrirPantalla", "Abrir la pantalla")}
              </Link>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <section
      id="salud"
      aria-labelledby="salud-titulo"
      className="scroll-mt-20 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm dark:border-white/10 dark:bg-navy-900 sm:p-4"
    >
      {/* El estado en una frase y los datos de la corrida en chico. */}
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1">
          <h2 id="salud-titulo" className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">
            <HeartPulse size={16} className="shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
            {t("salud.titulo", "Salud de la plataforma")}
          </h2>
          {panel ? (
            <p className="mt-1.5 flex items-start gap-2 text-lg font-semibold leading-snug text-slate-900 dark:text-slate-50">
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
        <div aria-hidden className="mt-4 space-y-3 rounded-xl bg-slate-100/80 p-2.5 dark:bg-slate-950/50 sm:p-3">
          {[0, 1, 2].map(i => <div key={i} className="h-20 animate-pulse rounded-xl bg-white motion-reduce:animate-none dark:bg-slate-900" />)}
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

          <div className="mt-4 space-y-3 rounded-xl bg-slate-100/80 p-2 dark:bg-slate-950/50 sm:p-3">
            {/* 1. Lo que no anda: todo lo que cuenta el número, una fila por función. */}
            <div className={`${TARJETA} overflow-hidden`}>
              <div className="px-3 pb-2 pt-3 sm:px-4">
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
                    const entorno = f.actual?.entorno === "copia" ? "copia" : "produccion";
                    const r = resultadoDe(f);
                    if (!r) return null;
                    const abierta = abiertas.has(f.clave);
                    const idPanel = `salud-falla-${f.clave}`;
                    const desdeCuando = desde(r.desde_at);
                    const motivo = errorEnUnaFrase(r.error) || t("salud.sinMotivo", "Sin motivo anotado: mirá el detalle.");
                    return (
                      <li key={f.clave} data-salud-falla>
                        <button
                          type="button"
                          aria-expanded={abierta}
                          aria-controls={idPanel}
                          onClick={() => alternar(setAbiertas, f.clave)}
                          className={`flex min-h-[44px] w-full items-start gap-2.5 px-3 py-2.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60 sm:px-4 ${FOCO}`}
                        >
                          <XCircle size={17} className={`mt-px shrink-0 ${ESTADO.no_anda.icono}`} aria-hidden />
                          <span className="min-w-0 flex-1">
                            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                              <span className="text-sm font-semibold text-slate-900 dark:text-slate-50">
                                <span className="sr-only">{t("salud.noAnda", "No anda")}: </span>{f.nombre}
                              </span>
                              <span className={CHIP_AREA} title={nombreDeArea(f.area)}>{nombreCortoDeArea(nombreDeArea(f.area))}</span>
                              {f.critica === "alta" && <span className={CHIP_FUERTE}>{t("salud.todosLosDias", "Todos los días")}</span>}
                              {entorno === "copia" && <span className={CHIP_COPIA}>{t("salud.enLaCopia", "en la copia")}</span>}
                            </span>
                            <span className="mt-1 line-clamp-2 break-words text-xs text-slate-600 dark:text-slate-300 sm:line-clamp-1">
                              {desdeCuando && <span className="font-medium text-slate-700 dark:text-slate-200 sm:hidden">{desdeCuando} · </span>}
                              {motivo}
                            </span>
                          </span>
                          {desdeCuando && (
                            <span className="mt-px hidden shrink-0 whitespace-nowrap text-xs font-medium text-slate-600 dark:text-slate-300 sm:block">{desdeCuando}</span>
                          )}
                          <ChevronDown size={16} aria-hidden className={`mt-px shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none dark:text-slate-400 ${abierta ? "rotate-180" : ""}`} />
                        </button>
                        <Animado abierto={abierta} id={idPanel}>
                          <div className="border-t border-slate-200 bg-slate-50 px-3 py-3 dark:border-slate-700/80 dark:bg-slate-800/40 sm:pl-11 sm:pr-4">
                            {detalleDe(f, r, entorno, true)}
                          </div>
                        </Animado>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {/* 2. Lo que encontró el Escuadrón en la copia y no cuenta como «no anda»: cerrado, con su conteo. */}
            {enLaCopia.length > 0 && (
              <div data-salud-copia className={`${TARJETA} overflow-hidden`}>
                <button
                  type="button"
                  aria-expanded={verCopia}
                  aria-controls="salud-copia-panel"
                  onClick={() => setVerCopia(v => !v)}
                  className={`flex min-h-[48px] w-full items-center gap-2.5 px-3 py-2.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60 sm:px-4 ${FOCO}`}
                >
                  <span aria-hidden className={`h-5 w-1 shrink-0 rounded-full ${ESTADO.vencida.marca}`} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-[0.95rem] font-semibold leading-tight text-slate-900 dark:text-slate-50">
                      {t("salud.enLaCopiaTitulo", "Lo que encontró el Escuadrón en la copia")}
                    </span>
                    <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">
                      {t("salud.enLaCopiaBajada", "De la sesión de cada noche: no anduvo en la copia y producción todavía no lo vio andar después. No cuenta en «no anda».")}
                    </span>
                  </span>
                  <span className={`${CHIP} ${ESTADO.vencida.chip}`}>
                    {enLaCopia.length === 1 ? t("salud.nAvisos1", "1 aviso") : t("salud.nAvisos", "{{n}} avisos", { n: enLaCopia.length })}
                  </span>
                  <ChevronDown size={18} aria-hidden className={`shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none dark:text-slate-400 ${verCopia ? "rotate-180" : ""}`} />
                </button>
                <Animado abierto={verCopia} id="salud-copia-panel">
                  <ul className="space-y-1.5 border-t border-slate-200 bg-slate-50 p-2 dark:border-slate-700/80 dark:bg-slate-800/40 sm:p-3">
                    {enLaCopia.map(f => {
                      const r = f.copia!;
                      const clave = `copia:${f.clave}`;
                      const abierta = abiertas.has(clave);
                      const idPanel = `salud-aviso-${f.clave}`;
                      return (
                        <li key={f.clave} className="overflow-hidden rounded-lg border border-amber-200 bg-amber-50/70 dark:border-amber-800/70 dark:bg-amber-950/30">
                          <button
                            type="button"
                            aria-expanded={abierta}
                            aria-controls={idPanel}
                            onClick={() => alternar(setAbiertas, clave)}
                            className={`flex min-h-[44px] w-full items-start gap-2 px-3 py-2 text-left hover:bg-amber-100/60 dark:hover:bg-amber-900/20 ${FOCO}`}
                          >
                            <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden />
                            <span className="min-w-0 flex-1 text-sm">
                              <span className="font-medium text-slate-900 dark:text-slate-50">{f.nombre}</span>
                              <span className="text-slate-600 dark:text-slate-300">
                                {" · "}{nombreCortoDeArea(nombreDeArea(f.area))}
                                {" · "}{t("salud.loVioEnLaCopia", "lo vio {{quien}} en la copia", { quien: nombreDeQuien(r.quien) ?? t("salud.elEscuadron", "el Escuadrón") })}
                                {" "}{hace(r.probado_at)}
                              </span>
                              {r.error && <span className="mt-0.5 line-clamp-2 break-words text-xs text-slate-600 dark:text-slate-300 sm:line-clamp-1">{errorEnUnaFrase(r.error)}</span>}
                            </span>
                            <ChevronDown size={15} aria-hidden className={`mt-0.5 shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none dark:text-slate-400 ${abierta ? "rotate-180" : ""}`} />
                          </button>
                          <Animado abierto={abierta} id={idPanel}>
                            <div className="border-t border-amber-200 bg-white/70 px-3 py-2.5 dark:border-amber-800/70 dark:bg-slate-900/40 sm:pl-9">
                              {detalleDe(f, r, "copia", false)}
                            </div>
                          </Animado>
                        </li>
                      );
                    })}
                  </ul>
                </Animado>
              </div>
            )}

            {/* 3. Cómo están todas: una barra partida fina y su leyenda con los números. */}
            <div className={`${TARJETA} px-3 py-3 sm:px-4`}>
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
              <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2" aria-label={t("salud.cuentas", "Cuántas funciones, por estado")}>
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

            {/* 4. Por área: de la más grave a la que anda toda. */}
            <div className={`${TARJETA} overflow-hidden`}>
              <div className="px-3 pb-3 pt-3 sm:px-4">
                <TituloDeTarjeta
                  rayita="bg-slate-400 dark:bg-slate-500"
                  derecha={(
                    <div role="group" aria-label={t("salud.filtrar", "Filtrar")} className="flex flex-wrap gap-1.5">
                      {filtros.map(({ valor, texto }) => (
                        <button
                          key={valor}
                          type="button"
                          aria-pressed={filtro === valor}
                          onClick={() => elegirFiltro(valor)}
                          className={`min-h-[44px] rounded-full border px-3 text-xs font-medium transition-colors md:min-h-[32px] ${filtro === valor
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
              </div>
              {grupos.length === 0 ? (
                <p className="border-t border-slate-200 px-3 py-3 text-sm text-slate-600 dark:border-slate-700/80 dark:text-slate-400 sm:px-4">{t("salud.nadaConEsteFiltro", "Nada con este filtro.")}</p>
              ) : (
                <ul className="border-t border-slate-200 dark:border-slate-700/80">
                  {grupos.map(({ area, cuentas: delArea, peor, funciones }, i) => {
                    const { Icono, icono } = ESTADO[peor];
                    const abierta = areasAbiertas.has(area.clave);
                    const idPanel = `salud-area-${area.clave}`;
                    const resto = restoDelNombreDeArea(area.nombre);
                    return (
                      <li
                        key={area.clave}
                        data-salud-area
                        className={`border-b border-slate-200 last:border-b-0 dark:border-slate-700/80 ${i % 2 ? "bg-slate-50/80 dark:bg-slate-800/30" : ""}`}
                      >
                        <button
                          type="button"
                          aria-expanded={abierta}
                          aria-controls={idPanel}
                          onClick={() => alternar(setAreasAbiertas, area.clave)}
                          className={`flex min-h-[48px] w-full flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-2.5 text-left transition-colors hover:bg-slate-100/80 dark:hover:bg-slate-800/70 sm:flex-nowrap sm:px-4 ${FOCO}`}
                        >
                          <span className="flex min-w-0 flex-1 basis-[calc(100%-2rem)] items-center gap-2.5 sm:basis-auto">
                            <Icono size={16} className={`shrink-0 ${icono}`} aria-hidden />
                            <span className="sr-only">{estadoEnPalabras(peor)}: </span>
                            <span className="min-w-0">
                              <span className="block text-sm font-semibold text-slate-900 dark:text-slate-50">{nombreCortoDeArea(area.nombre)}</span>
                              {resto && <span className="block truncate text-xs text-slate-500 dark:text-slate-400" title={area.nombre}>{resto}</span>}
                            </span>
                          </span>
                          <ChevronDown size={16} aria-hidden className={`shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none dark:text-slate-400 sm:order-last ${abierta ? "rotate-180" : ""}`} />
                          <span className="flex basis-full flex-wrap items-center gap-1.5 pl-[26px] sm:basis-auto sm:justify-end sm:pl-0">
                            {ESTADOS_DEL_PEOR_AL_MEJOR.filter(e => delArea[e] > 0).map(e => (
                              <span key={e} className={`${CHIP} ${ESTADO[e].chip}`}>
                                <span aria-hidden className={`h-1.5 w-1.5 shrink-0 rounded-full ${e === "nunca" ? "border border-slate-400 dark:border-slate-500" : ESTADO[e].marca}`} />
                                {enElChip(e, delArea[e])}
                              </span>
                            ))}
                          </span>
                        </button>
                        <Animado abierto={abierta} id={idPanel}>
                          <ul className="divide-y divide-slate-200 border-t border-slate-200 bg-white dark:divide-slate-700/70 dark:border-slate-700/80 dark:bg-slate-900">
                            {funciones.map(f => {
                              const e = estadoDe(f);
                              const r = resultadoDe(f);
                              const { Icono: IconoFila, icono: color } = ESTADO[e];
                              return (
                                <li key={f.clave} className="flex items-start gap-2.5 px-3 py-2 sm:pl-11 sm:pr-4">
                                  <IconoFila size={15} className={`mt-0.5 shrink-0 ${color}`} aria-hidden />
                                  <div className="min-w-0 flex-1">
                                    <p className="text-sm text-slate-900 dark:text-slate-100">
                                      {f.nombre}
                                      {f.usa_ia && <span className="ml-1.5 rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold text-violet-800 dark:bg-violet-900/50 dark:text-violet-200">{t("salud.ia", "IA")}</span>}
                                    </p>
                                    <p className="text-xs text-slate-600 dark:text-slate-400">
                                      <span className="font-medium text-slate-800 dark:text-slate-200">{estadoEnPalabras(e)}</span>
                                      {" · "}
                                      {f.actual
                                        ? (f.actual.entorno === "copia"
                                          ? t("salud.probadoEnLaCopia", "probado en la copia {{hace}}", { hace: hace(f.actual.probado_at) })
                                          : t("salud.probado", "probado {{hace}}", { hace: hace(f.actual.probado_at) }))
                                        : t("salud.nuncaProbadaFila", "nunca se probó")}
                                      {f.actual?.vencida && e !== "vencida" ? ` · ${t("salud.vencida", "hay que volver a probarla")}` : ""}
                                      {r?.ms ? ` · ${(r.ms / 1000).toFixed(1).replace(".", ",")} s` : ""}
                                      {" · "}{critica(f.critica)}
                                    </p>
                                    {r && e !== "anda" && r.error && <p className="mt-0.5 text-xs text-slate-700 dark:text-slate-300">{errorEnUnaFrase(r.error)}</p>}
                                    {r && r.avisos.length > 0 && <p className="mt-0.5 text-xs text-amber-800 dark:text-amber-300">{r.avisos.join(" · ")}</p>}
                                  </div>
                                </li>
                              );
                            })}
                          </ul>
                        </Animado>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </div>
        </>
      )}

      {captura && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={cerrarCaptura}>
          <div
            role="dialog"
            aria-modal="true"
            aria-label={t("salud.capturaDe", "Captura: {{nombre}}", { nombre: captura.nombre })}
            className="max-h-full w-full max-w-4xl overflow-auto rounded-2xl bg-white p-3 shadow-xl dark:bg-navy-900"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{captura.nombre}</p>
              <button type="button" onClick={cerrarCaptura} className="btn-secondary min-h-[44px] md:min-h-[36px]" autoFocus>
                <X size={15} aria-hidden />
                {t("salud.cerrar", "Cerrar")}
              </button>
            </div>
            {captura.url ? (
              // eslint-disable-next-line @next/next/no-img-element -- es un blob bajado con la sesión, no una imagen pública
              <img src={captura.url} alt={t("salud.capturaDe", "Captura: {{nombre}}", { nombre: captura.nombre })} className="h-auto w-full rounded-lg" />
            ) : captura.error ? (
              <p className="text-sm text-slate-700 dark:text-slate-300">{captura.error}</p>
            ) : (
              <div aria-hidden className="h-64 w-full animate-pulse rounded-lg bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
            )}
          </div>
        </div>
      )}
    </section>
  );
}
