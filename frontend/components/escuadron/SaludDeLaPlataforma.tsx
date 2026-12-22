"use client";

// La salud de la plataforma (22/12/2026), arriba de todo en la oficina (/escuadron#salud). Ivan: «tienen que probar
// toda la app… y tener la seguridad de qué anda y qué no anda», y verlo sin preguntar. Muestra la última prueba de la
// mañana en producción (cuándo, cuánto tardó, cuánto gastó de IA y qué versión probó), cuántas funciones andan, no
// andan, no se pudieron probar, hay que volver a probar (anduvieron hace mucho: no cuentan como que andan) y nunca se
// probaron (con ícono y texto, no solo el color), lo que no anda abierto con su detalle y cada área en un desplegable.
// Lo que solo se prueba en la copia (la noche) cuenta, con «en la copia». «Todo anda» se dice solo si hoy se probó
// algo en producción. Se pide al entrar, al volver a la pestaña y cada 5 minutos. La lógica, en
// lib/escuadron/salud.ts; el servidor, en GET /escuadron/salud.

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import Link from "next/link";
import {
  AlertTriangle, CheckCircle2, ChevronDown, CircleDashed, Clock, ExternalLink, HeartPulse, ImageIcon, MinusCircle,
  RefreshCw, X, XCircle,
} from "lucide-react";
import { extractErrorDetail } from "@/lib/errors";
import {
  cuandoCorto, errorEnUnaFrase, estadoDe, filtrar, haceCuanto, loQueNoAnda, loQueNoAndaEnLaCopia, loQueSePuedeDecir,
  minutosDe, nombreDeQuien, porArea, porcentaje, resultadoDe, rutaParaAbrir, versionCorta, type EstadoMostrado,
  type FiltroDeSalud, type FuncionDeSalud, type SaludDeLaPlataforma as Panel,
} from "@/lib/escuadron/salud";
import { saludApi } from "@/lib/escuadron/saludApi";

const CADA_MS = 5 * 60_000;

const ESTILO: Record<EstadoMostrado, { caja: string; texto: string; Icono: typeof CheckCircle2 }> = {
  anda: {
    caja: "border-emerald-300 bg-emerald-50 dark:border-emerald-700/60 dark:bg-emerald-950/40",
    texto: "text-emerald-800 dark:text-emerald-200",
    Icono: CheckCircle2,
  },
  no_anda: {
    caja: "border-red-300 bg-red-50 dark:border-red-700/60 dark:bg-red-950/40",
    texto: "text-red-800 dark:text-red-200",
    Icono: XCircle,
  },
  no_se_pudo: {
    caja: "border-slate-300 bg-slate-50 dark:border-slate-600 dark:bg-slate-800/60",
    texto: "text-slate-700 dark:text-slate-200",
    Icono: MinusCircle,
  },
  vencida: {
    caja: "border-amber-300 bg-amber-50 dark:border-amber-600/60 dark:bg-amber-950/40",
    texto: "text-amber-900 dark:text-amber-100",
    Icono: Clock,
  },
  nunca: {
    caja: "border-dashed border-slate-300 bg-white dark:border-slate-600 dark:bg-navy-900",
    texto: "text-slate-600 dark:text-slate-300",
    Icono: CircleDashed,
  },
};

export default function SaludDeLaPlataforma() {
  const { t } = useTranslation();
  const [panel, setPanel] = useState<Panel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  const [filtro, setFiltro] = useState<FiltroDeSalud>("todo");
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

  const verCaptura = useCallback((f: FuncionDeSalud, boton: HTMLButtonElement) => {
    botonDeLaCaptura.current = boton;
    setCaptura({ nombre: f.nombre, url: null, error: null });
    const entorno = f.produccion?.evidencia ? "produccion" : "copia";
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

  const hace = (iso: string | null | undefined) => {
    const h = haceCuanto(iso, ahora);
    if (!h) return t("salud.nuncaProbada", "nunca se probó");
    if (h.unidad === "minutos") return h.n < 2 ? t("salud.haceUnMomento", "hace un momento") : t("salud.haceMinutos", "hace {{n}} min", { n: h.n });
    if (h.unidad === "horas") return t("salud.haceHoras", "hace {{n}} h", { n: h.n });
    return t("salud.haceDias", "hace {{n}} días", { n: h.n });
  };

  const critica = (c: string) => c === "alta"
    ? t("salud.criticaAlta", "Se usa todos los días")
    : c === "media" ? t("salud.criticaMedia", "Se usa cada semana") : t("salud.criticaBaja", "Se usa poco");

  const manana = panel?.corridas["humo-produccion"];
  const cuando = cuandoCorto(manana?.empezo_at, ahora);
  const minutos = minutosDe(manana);
  const version = versionCorta(manana?.commit);
  const fallas = panel ? loQueNoAnda(panel.funciones) : [];
  const sePuedeDecir = panel ? loQueSePuedeDecir(panel) : "nada_probado";
  const enLaCopia = panel ? loQueNoAndaEnLaCopia(panel.funciones) : [];
  const visibles = panel ? filtrar(panel.funciones, filtro) : [];
  const grupos = panel ? porArea(panel.areas, visibles) : [];
  const cobertura = panel?.resumen.cobertura_7_dias;

  const filtros: { valor: FiltroDeSalud; texto: string }[] = [
    { valor: "todo", texto: t("salud.filtroTodo", "Todo") },
    { valor: "no_anda", texto: t("salud.filtroNoAnda", "Lo que no anda") },
    { valor: "criticas", texto: t("salud.filtroCriticas", "Lo de todos los días") },
    { valor: "sin_probar", texto: t("salud.filtroSinProbar", "Lo que no se probó") },
  ];

  return (
    <section
      id="salud"
      aria-labelledby="salud-titulo"
      className="scroll-mt-20 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id="salud-titulo" className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-slate-100">
            <HeartPulse size={18} className="shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
            {t("salud.titulo", "Salud de la plataforma")}
          </h2>
          <p className="mt-1 text-sm text-slate-700 dark:text-slate-300">
            {manana && cuando
              ? [
                t("salud.ultimaPrueba", "Última prueba en producción: {{cuando}} {{hora}}", {
                  cuando: cuando.cuando === "hoy" ? t("salud.hoy", "hoy") : cuando.cuando === "ayer" ? t("salud.ayer", "ayer") : cuando.fecha,
                  hora: cuando.hora,
                }),
                minutos !== null ? t("salud.tardo", "tardó {{n}} min", { n: minutos }) : t("salud.enCurso", "todavía corriendo"),
                manana.costo_ia_usd !== null
                  ? t("salud.gasto", "gastó US$ {{n}} de IA", { n: manana.costo_ia_usd.toFixed(2).replace(".", ",") })
                  : null,
                version ? t("salud.version", "versión {{v}}", { v: version }) : null,
              ].filter(Boolean).join(" · ")
              : t("salud.sinPrueba", "Todavía no corrió la prueba de la mañana en producción.")}
          </p>
        </div>
        <button type="button" onClick={traer} disabled={cargando} className="btn-secondary min-h-[40px]">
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
        <div aria-hidden className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map(i => <div key={i} className="h-20 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
        </div>
      )}

      {panel && (
        <>
          {panel.falta_la_de_la_manana && (
            <p role="alert" className="mt-3 flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-600/60 dark:bg-amber-950/40 dark:text-amber-100">
              <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
              {t("salud.faltaLaDeLaManana", "La prueba de esta mañana no corrió: lo que se ve abajo puede estar viejo. Mirá la rutina «Escuadrón Lechuza: prueba de punta a punta».")}
            </p>
          )}

          <ul className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5" aria-label={t("salud.cuentas", "Cuántas funciones, por estado")}>
            {(["anda", "no_anda", "no_se_pudo", "vencida", "nunca"] as EstadoMostrado[]).map(e => {
              const { caja, texto, Icono } = ESTILO[e];
              const n = e === "vencida" ? panel.resumen.vencidas : panel.resumen[e];
              return (
                <li key={e} className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 ${caja}`}>
                  <Icono size={22} className={`shrink-0 ${texto}`} aria-hidden />
                  <div className="min-w-0">
                    <p className={`text-2xl font-bold leading-none tabular-nums ${texto}`}>{n}</p>
                    <p className={`mt-1 text-xs font-medium ${texto}`}>{estadoEnPalabras(e)}</p>
                  </div>
                </li>
              );
            })}
          </ul>

          {cobertura && (
            <div className="mt-3">
              <p className="text-xs font-medium text-slate-700 dark:text-slate-300">
                {t("salud.cobertura", "Probado en los últimos 7 días: {{n}} de {{total}} funciones", { n: cobertura.probadas, total: cobertura.total })}
              </p>
              <div aria-hidden className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                <div className="h-full rounded-full bg-brand-600 dark:bg-brand-400" style={{ width: `${porcentaje(cobertura.probadas, cobertura.total)}%` }} />
              </div>
            </div>
          )}

          <h3 className="mt-4 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("salud.loQueNoAnda", "Lo que no anda")}</h3>
          {sePuedeDecir === "nada_probado" ? (
            <p className="mt-1 flex items-start gap-1.5 text-sm text-slate-700 dark:text-slate-200">
              <MinusCircle size={15} className="mt-0.5 shrink-0" aria-hidden />
              {t("salud.nadaProbado", "En las últimas 24 horas no se probó nada en producción: todavía no se puede decir que algo ande.")}
            </p>
          ) : sePuedeDecir === "todo_anda" ? (
            <p className="mt-1 flex items-start gap-1.5 text-sm text-emerald-800 dark:text-emerald-200">
              <CheckCircle2 size={15} className="mt-0.5 shrink-0" aria-hidden />
              {t("salud.todoAnda", "Anda todo lo que se probó en producción en las últimas 24 horas ({{n}} funciones).", { n: panel.resumen.probadas_en_produccion_hoy })}
            </p>
          ) : (
            <ul className="mt-2 space-y-2">
              {fallas.map(f => {
                const r = f.produccion!;
                const ruta = rutaParaAbrir(f);
                return (
                  <li key={f.clave} className="rounded-xl border border-red-300 bg-red-50 p-3 dark:border-red-700/60 dark:bg-red-950/30">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <XCircle size={16} className="shrink-0 text-red-700 dark:text-red-300" aria-hidden />
                      <p className="text-sm font-semibold text-red-900 dark:text-red-100">
                        <span className="sr-only">{t("salud.noAnda", "No anda")}: </span>{f.nombre}
                      </p>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                        {panel.areas.find(a => a.clave === f.area)?.nombre ?? f.area}
                      </span>
                      {f.critica === "alta" && (
                        <span className="rounded-full bg-red-700 px-2 py-0.5 text-[11px] font-semibold text-white dark:bg-red-600">{critica("alta")}</span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-red-900 dark:text-red-100">
                      {t("salud.noAndaDesde", "No anda desde {{hace}}", { hace: hace(r.desde_at) })}
                      {r.fallas_seguidas > 1 ? ` · ${t("salud.seguidas", "{{n}} pruebas seguidas", { n: r.fallas_seguidas })}` : ""}
                      {" · "}
                      {r.origen === "humo"
                        ? t("salud.loVioLaManana", "lo vio la prueba de la mañana")
                        : t("salud.loAnoto", "lo anotó {{quien}}", { quien: nombreDeQuien(r.quien) ?? t("salud.elEscuadron", "el Escuadrón") })}
                    </p>
                    {r.error && <p className="mt-1 text-sm text-slate-900 dark:text-slate-100">{errorEnUnaFrase(r.error)}</p>}
                    {r.detalle && (
                      <details className="mt-1 text-xs text-slate-700 dark:text-slate-300">
                        <summary className="cursor-pointer font-medium">{t("salud.verDetalle", "Ver el detalle")}</summary>
                        <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap break-words rounded bg-white p-2 font-mono text-[11px] dark:bg-slate-900">{r.detalle}</pre>
                      </details>
                    )}
                    <div className="mt-2 flex flex-wrap gap-2">
                      {r.evidencia && (
                        <button type="button" onClick={(e) => verCaptura(f, e.currentTarget)} className="btn-secondary min-h-[36px] text-xs">
                          <ImageIcon size={14} aria-hidden />
                          {t("salud.verCaptura", "Ver captura")}
                        </button>
                      )}
                      {ruta && (
                        <Link href={ruta} className="btn-secondary min-h-[36px] text-xs">
                          <ExternalLink size={14} aria-hidden />
                          {t("salud.abrirPantalla", "Abrir la pantalla")}
                        </Link>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          {enLaCopia.length > 0 && (
            <>
              <h3 className="mt-4 text-sm font-semibold text-slate-900 dark:text-slate-100">
                {t("salud.enLaCopiaTitulo", "Lo que encontró el Escuadrón en la copia")}
              </h3>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                {t("salud.enLaCopiaBajada", "De la sesión de cada noche: todavía no se vio andar en producción.")}
              </p>
              <ul className="mt-2 space-y-1.5">
                {enLaCopia.map(f => (
                  <li key={f.clave} className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 dark:border-amber-600/60 dark:bg-amber-950/30">
                    <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100">{f.nombre}</p>
                      <p className="text-xs text-slate-700 dark:text-slate-300">
                        {t("salud.loVioEnLaCopia", "lo vio {{quien}} en la copia", { quien: nombreDeQuien(f.copia?.quien) ?? t("salud.elEscuadron", "el Escuadrón") })}
                        {" · "}{hace(f.copia?.probado_at)}
                        {f.copia?.error ? ` · ${errorEnUnaFrase(f.copia.error)}` : ""}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("salud.porArea", "Por área")}</h3>
            <div role="group" aria-label={t("salud.filtrar", "Filtrar")} className="flex flex-wrap gap-1.5">
              {filtros.map(({ valor, texto }) => (
                <button
                  key={valor}
                  type="button"
                  aria-pressed={filtro === valor}
                  onClick={() => setFiltro(valor)}
                  className={`min-h-[36px] rounded-full border px-3 text-xs font-medium transition-colors ${filtro === valor
                    ? "border-brand-600 bg-brand-600 text-white dark:border-brand-400 dark:bg-brand-500"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:bg-navy-900 dark:text-slate-100 dark:hover:bg-slate-800"}`}
                >
                  {texto}
                </button>
              ))}
            </div>
          </div>
          {grupos.length === 0 ? (
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">{t("salud.nadaConEsteFiltro", "Nada con este filtro.")}</p>
          ) : (
            <div className="mt-2 space-y-2">
              {grupos.map(({ area, funciones }) => {
                const { texto, Icono } = ESTILO[area.peor];
                return (
                  <details key={area.clave} className="group rounded-xl border border-slate-200 dark:border-slate-700" open={filtro !== "todo"}>
                    <summary className="flex min-h-[44px] cursor-pointer list-none items-center gap-2 px-3 py-2">
                      <Icono size={16} className={`shrink-0 ${texto}`} aria-hidden />
                      <span className="min-w-0 flex-1 text-sm font-medium text-slate-900 dark:text-slate-100">{area.nombre}</span>
                      <span className="shrink-0 text-xs text-slate-600 dark:text-slate-300">
                        {[
                          area.no_anda ? t("salud.nNoAndan", "{{n}} no andan", { n: area.no_anda }) : null,
                          area.no_se_pudo ? t("salud.nNoSePudo", "{{n}} sin poder probar", { n: area.no_se_pudo }) : null,
                          area.vencida ? t("salud.nVencidas", "{{n}} para volver a probar", { n: area.vencida }) : null,
                          area.nunca ? t("salud.nNunca", "{{n}} sin probar", { n: area.nunca }) : null,
                          area.anda ? t("salud.nAndan", "{{n}} andan", { n: area.anda }) : null,
                        ].filter(Boolean).join(" · ")}
                      </span>
                      <ChevronDown size={16} className="shrink-0 text-slate-500 transition-transform group-open:rotate-180" aria-hidden />
                    </summary>
                    <ul className="divide-y divide-slate-100 border-t border-slate-200 dark:divide-slate-800 dark:border-slate-700">
                      {funciones.map(f => {
                        const e = estadoDe(f);
                        const r = resultadoDe(f);
                        const { texto: color, Icono: IconoFila } = ESTILO[e];
                        return (
                          <li key={f.clave} className="flex flex-wrap items-start gap-x-2 gap-y-0.5 px-3 py-2">
                            <IconoFila size={15} className={`mt-0.5 shrink-0 ${color}`} aria-hidden />
                            <div className="min-w-0 flex-1">
                              <p className="text-sm text-slate-900 dark:text-slate-100">
                                {f.nombre}
                                {f.usa_ia && <span className="ml-1.5 rounded bg-violet-100 px-1.5 py-0.5 text-[10px] font-semibold text-violet-800 dark:bg-violet-900/50 dark:text-violet-200">{t("salud.ia", "IA")}</span>}
                              </p>
                              <p className="text-xs text-slate-600 dark:text-slate-400">
                                <span className={`font-medium ${color}`}>{estadoEnPalabras(e)}</span>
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
                  </details>
                );
              })}
            </div>
          )}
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
              <button type="button" onClick={cerrarCaptura} className="btn-secondary min-h-[36px]" autoFocus>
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
