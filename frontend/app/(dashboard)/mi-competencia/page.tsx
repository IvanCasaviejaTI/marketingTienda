"use client";
// Mi competencia (Ivan, 15/12/2026): la página de cada comercial. Las
// campañas de la competencia de hoy que tienen que ver con lo suyo (sus
// secciones, cadenas y marcas, y lo que planificó), la más importante
// primero y con el porqué; su perfil, que también lee el Escuadrón Lechuza; y
// el ejemplo («déjame el ejemplo… para que yo pueda ver cómo sería que lo
// vería el comercial»). Permiso: mi_competencia.view. El servidor:
// backend/app/services/mi_competencia.py. El mail de Valentina no cambia.
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { CalendarRange, ChevronDown, Eye, Info, Pencil, RefreshCw, Tag, UserRound } from "lucide-react";
import EditorDePerfil from "@/components/mi-competencia/EditorDePerfil";
import EditorDePlanificacion from "@/components/mi-competencia/EditorDePlanificacion";
import TarjetaDeCampana from "@/components/mi-competencia/TarjetaDeCampana";
import { miCompetenciaApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  diaCorto, perfilVacio, seccionDicha, soloGenerales,
  type CampanaDelComercial, type MiCompetencia, type OpcionesDeMiCompetencia, type PerfilComercial,
} from "@/lib/mi-competencia";

type Editor = "perfil" | "planificacion" | null;

function hoyUy(): string {
  return new Date(Date.now() - 3 * 3600_000).toISOString().slice(0, 10);
}

// useSearchParams pide un Suspense alrededor (si no, la página no se arma al publicar).
export default function MiCompetenciaPage() {
  return (
    <Suspense fallback={null}>
      <VistaDeMiCompetencia />
    </Suspense>
  );
}

function VistaDeMiCompetencia() {
  const { t, i18n } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const ejemplo = params.get("ejemplo") === "1";
  const [datos, setVista] = useState<MiCompetencia | null>(null);
  // Al pasar de «Lo mío» a «El ejemplo» (o al revés), lo de antes no se muestra mientras llega lo nuevo.
  const vista = datos && datos.es_ejemplo === ejemplo ? datos : null;
  const [opciones, setOpciones] = useState<OpcionesDeMiCompetencia | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(true);
  const [editor, setEditor] = useState<Editor>(null);
  // «Más de esto» / «No me interesa» al instante (el ejemplo no guarda nada).
  const [reacciones, setReacciones] = useState<Record<string, "mas" | "no" | null>>({});

  // Si se pide de nuevo (cambiar a «El ejemplo»), solo vale la última respuesta.
  const pedido = useRef(0);
  const traer = useCallback(() => {
    const este = ++pedido.current;
    // El «cargando» se prende un instante después (no en medio del efecto que lo pide).
    Promise.resolve()
      .then(() => {
        setCargando(true);
        setError(null);
        return miCompetenciaApi.ver({ ejemplo });
      })
      .then(({ data }) => { if (este === pedido.current) { setVista(data); setReacciones({}); } })
      .catch((e) => {
        if (este === pedido.current) setError(extractErrorDetail(e, t("miCompetencia.noSePudo", "No pude traer las campañas. Probá de nuevo en un rato.")));
      })
      .finally(() => { if (este === pedido.current) setCargando(false); });
  }, [ejemplo, t]);

  useEffect(() => { traer(); }, [traer]);
  useEffect(() => {
    miCompetenciaApi.opciones().then(({ data }) => setOpciones(data)).catch(() => setOpciones(null));
  }, []);

  const elegir = (comoEjemplo: boolean) => router.replace(comoEjemplo ? "/mi-competencia?ejemplo=1" : "/mi-competencia");

  const reaccionar = useCallback((clave: string, reaccion: "mas" | "no" | null) => {
    setReacciones((r) => ({ ...r, [clave]: reaccion }));
    if (ejemplo) return;
    miCompetenciaApi.reaccion(clave, reaccion).catch((e) => {
      setReacciones((r) => Object.fromEntries(Object.entries(r).filter(([k]) => k !== clave)));
      toast.error(extractErrorDetail(e, t("miCompetencia.noSeGuardo", "No se pudo guardar. Probá de nuevo.")));
    });
  }, [ejemplo, t]);

  const alGuardar = useCallback((p: PerfilComercial) => {
    setVista((v) => (v ? { ...v, perfil: { ...p, reacciones: v.perfil.reacciones } } : v));
    setEditor(null);
    traer();
  }, [traer]);

  const campanas: CampanaDelComercial[] = useMemo(
    () => (vista?.campanas ?? []).map((c) => (c.clave in reacciones ? { ...c, reaccion: reacciones[c.clave] ?? null } : c)),
    [vista, reacciones],
  );
  const perfil = vista?.perfil ?? null;
  const fecha = vista?.fecha ?? hoyUy();
  const vacio = !ejemplo && perfilVacio(perfil);
  const fuera = vista?.fuera_de_tu_filtro;
  const focosVigentes = (perfil?.foco ?? []).filter((f) => f.hasta >= fecha);
  // H-160: si todo lo que hay es «para toda la tienda», decirlo antes de la
  // lista («1 para vos» no es de su sección). «Ta-Ta y El Dorado» en su idioma.
  const enLista = (cosas: string[]) => new Intl.ListFormat(i18n.language || "es", { type: "conjunction" }).format(cosas);
  const avisoGenerales = perfil && soloGenerales(campanas, perfil)
    ? perfil.cadenas.length
      ? t("miCompetencia.soloGenerales", "{{cadenas}} no tienen nada de {{secciones}}. Estas son para toda la tienda.", {
          cadenas: enLista(perfil.cadenas), secciones: enLista(perfil.secciones.map(seccionDicha)), count: perfil.cadenas.length,
        })
      : t("miCompetencia.soloGeneralesTodas", "Ninguna cadena tiene nada de {{secciones}}. Estas son para toda la tienda.", {
          secciones: enLista(perfil.secciones.map(seccionDicha)),
        })
    : null;
  // La corrida puede ser de ayer (o del viernes): entonces no es «de hoy».
  const deHoy = fecha === hoyUy();

  return (
    <div className="mx-auto w-full max-w-6xl space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="page-header">{t("miCompetencia.titulo", "Mi competencia")}</h1>
          <p className="page-sub">
            {t("miCompetencia.bajada", "Las últimas campañas de la competencia que tienen que ver con lo tuyo, la más importante primero.")}
          </p>
        </div>
        <div className="segmentado" role="group" aria-label={t("miCompetencia.queVer", "Qué ver")}>
          <button type="button" aria-pressed={!ejemplo} onClick={() => elegir(false)} className="segmento !min-h-[40px] !px-3 whitespace-nowrap text-sm">
            <UserRound size={14} aria-hidden /> {t("miCompetencia.loMio", "Lo mío")}
          </button>
          <button type="button" aria-pressed={ejemplo} onClick={() => elegir(true)} className="segmento !min-h-[40px] !px-3 whitespace-nowrap text-sm">
            <Eye size={14} aria-hidden /> {t("miCompetencia.elEjemplo", "Ejemplo")}
          </button>
        </div>
      </header>

      {ejemplo && (
        <p className="rounded-xl bg-sky-50 px-3 py-2.5 text-sm text-sky-900 dark:bg-sky-500/10 dark:text-sky-100">
          {t("miCompetencia.avisoEjemplo", "Así lo ve «{{nombre}}», con las campañas de verdad de la última búsqueda. Es un ejemplo: lo que toques acá no se guarda.", {
            nombre: vista?.nombre ?? t("miCompetencia.unComercial", "un comercial"),
          })}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        {/* Las campañas */}
        <section aria-labelledby="campanas-de-hoy" className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="campanas-de-hoy" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {vista && !vista.sin_corrida
                ? deHoy
                  ? t("miCompetencia.campanasDel", "Campañas del {{dia}}: {{n}} para vos", { dia: diaCorto(fecha), n: campanas.length })
                  : t("miCompetencia.campanasUltima", "Campañas de la última búsqueda ({{dia}}): {{n}} para vos", { dia: diaCorto(fecha), n: campanas.length })
                : t("miCompetencia.campanasDeHoy", "Campañas de hoy")}
            </h2>
            <button type="button" onClick={traer} disabled={cargando} className="btn-secondary min-h-[36px] text-xs disabled:opacity-60">
              <RefreshCw size={13} className={cargando ? "animate-spin" : ""} aria-hidden /> {t("miCompetencia.actualizar", "Actualizar")}
            </button>
          </div>

          {error ? (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center dark:border-white/10 dark:bg-navy-900">
              <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
              <button type="button" onClick={traer} className="btn-secondary mt-3">{t("miCompetencia.reintentar", "Probar de nuevo")}</button>
            </div>
          ) : !vista ? (
            <div className="space-y-3" aria-hidden>
              {[0, 1, 2].map((i) => <div key={i} className="h-48 animate-pulse rounded-2xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
            </div>
          ) : vista.sin_corrida ? (
            <p className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-white/10 dark:bg-navy-900 dark:text-slate-300">
              {t("miCompetencia.sinCorrida", "Todavía no hay campañas de hoy: se buscan de lunes a viernes a las 7:30.")}
            </p>
          ) : (
            <>
              {vacio && (
                <div className="rounded-2xl border border-brand-200 bg-brand-50 p-4 dark:border-brand-500/30 dark:bg-brand-500/10">
                  <p className="text-sm font-semibold text-brand-900 dark:text-brand-100">{t("miCompetencia.empeza", "Contanos qué seguís y te mostramos lo tuyo")}</p>
                  <p className="mt-1 text-sm text-brand-900/80 dark:text-brand-100/80">
                    {t("miCompetencia.empezaBajada", "Mientras tanto ves todas las campañas del día. Elegí tus secciones, cadenas y marcas, o mirá el ejemplo.")}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button type="button" onClick={() => setEditor("perfil")} className="btn-primary min-h-[40px] text-sm">
                      <Pencil size={14} aria-hidden /> {t("miCompetencia.armarPerfil", "Armar mi perfil")}
                    </button>
                    <button type="button" onClick={() => elegir(true)} className="btn-secondary min-h-[40px] text-sm">
                      <Eye size={14} aria-hidden /> {t("miCompetencia.verEjemplo", "Ver el ejemplo")}
                    </button>
                  </div>
                </div>
              )}
              {campanas.length === 0 ? (
                <p className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-white/10 dark:bg-navy-900 dark:text-slate-300">
                  {t("miCompetencia.nadaParaVos", "Hoy no hay campañas de lo que seguís. Abajo están las demás.")}
                </p>
              ) : (
                <>
                {avisoGenerales && (
                  <p className="flex items-start gap-2 rounded-xl bg-amber-50 px-3 py-2.5 text-sm text-amber-950 dark:bg-amber-500/10 dark:text-amber-100">
                    <Info size={16} className="mt-0.5 shrink-0" aria-hidden /> {avisoGenerales}
                  </p>
                )}
                <ul className="grid items-start gap-3 xl:grid-cols-2">
                  {campanas.map((c) => (
                    <TarjetaDeCampana key={c.clave} campana={c} hoy={fecha} soloLectura={ejemplo}
                      oculta={reacciones[c.clave] === "no"} onReaccion={reaccionar} />
                  ))}
                </ul>
                </>
              )}
              {vista.ocultas > 0 && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  {t("miCompetencia.ocultas", "{{n}} que marcaste «No me interesa» no se muestran.", { n: vista.ocultas })}
                </p>
              )}
              {fuera && fuera.total > 0 && (
                <details className="group rounded-2xl border border-slate-200 bg-white dark:border-white/10 dark:bg-navy-900">
                  <summary className="flex min-h-[48px] cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {t("miCompetencia.fuera", "{{n}} campañas más, de otras secciones o cadenas", { n: fuera.total })}
                    <ChevronDown size={16} className="shrink-0 transition group-open:rotate-180" aria-hidden />
                  </summary>
                  <div className="space-y-3 border-t border-slate-200 px-4 py-3 dark:border-slate-700">
                    <ul className="flex flex-wrap gap-1.5">
                      {fuera.por_seccion.map((s) => (
                        <li key={s.seccion} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {s.seccion} · {s.n}
                        </li>
                      ))}
                    </ul>
                    <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                      {fuera.campanas.map((c) => (
                        <li key={c.clave} className="flex items-start justify-between gap-3 py-2 text-sm">
                          <span className="min-w-0">
                            <span className="font-semibold text-slate-900 dark:text-slate-100">{c.cadena}</span>{" "}
                            <span className="text-slate-700 dark:text-slate-300">{c.promo}</span>
                            {c.secciones.length > 0 && (
                              <span className="block text-xs text-slate-600 dark:text-slate-300">{c.secciones.map(seccionDicha).join(", ")}</span>
                            )}
                          </span>
                          {c.hasta && <span className="shrink-0 text-xs text-slate-600 dark:text-slate-300">{diaCorto(c.hasta)}</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                </details>
              )}
            </>
          )}
        </section>

        {/* El perfil */}
        <aside className="space-y-3 lg:sticky lg:top-4 lg:self-start">
          <section aria-labelledby="tu-perfil" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900">
            <div className="flex items-center justify-between gap-2">
              <h2 id="tu-perfil" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                {ejemplo ? t("miCompetencia.suPerfil", "Su perfil") : t("miCompetencia.tuPerfil", "Tu perfil")}
              </h2>
              {!ejemplo && perfil && (
                <button type="button" onClick={() => setEditor("perfil")} className="btn-secondary min-h-[36px] text-xs">
                  <Pencil size={13} aria-hidden /> {t("miCompetencia.editar", "Editar")}
                </button>
              )}
            </div>
            {!perfil ? (
              <div aria-hidden className="mt-3 h-32 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
            ) : (
              <dl className="mt-3 space-y-3 text-sm">
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{t("miCompetencia.secciones", "Secciones")}</dt>
                  <dd className="mt-1 flex flex-wrap gap-1.5">
                    {perfil.secciones.length
                      ? perfil.secciones.map((s) => <span key={s} className="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800 dark:bg-brand-500/15 dark:text-brand-100">{seccionDicha(s)}</span>)
                      : <span className="text-xs text-slate-600 dark:text-slate-300">{t("miCompetencia.ninguna", "Ninguna todavía")}</span>}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{t("miCompetencia.cadenas", "Cadenas")}</dt>
                  <dd className="mt-1 text-xs text-slate-700 dark:text-slate-300">
                    {perfil.cadenas.length ? perfil.cadenas.join(", ") : t("miCompetencia.todas", "Todas")}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{t("miCompetencia.marcas", "Marcas")}</dt>
                  <dd className="mt-1 flex flex-wrap gap-1.5">
                    {perfil.marcas.length
                      ? perfil.marcas.map((m) => <span key={m} className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-200"><Tag size={10} aria-hidden />{m}</span>)
                      : <span className="text-xs text-slate-600 dark:text-slate-300">{t("miCompetencia.ninguna", "Ninguna todavía")}</span>}
                  </dd>
                </div>
                {perfil.quien_soy && (
                  <div>
                    <dt className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300">{t("miCompetencia.loQueLeContaste", "Lo que le contó al Escuadrón")}</dt>
                    <dd className="mt-1 line-clamp-6 whitespace-pre-line text-xs leading-relaxed text-slate-700 dark:text-slate-300">{perfil.quien_soy}</dd>
                  </div>
                )}
              </dl>
            )}
          </section>

          <section aria-labelledby="tu-plan" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900">
            <div className="flex items-center justify-between gap-2">
              <h2 id="tu-plan" className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("miCompetencia.planificacion", "Planificación")}</h2>
              {!ejemplo && perfil && (
                <button type="button" onClick={() => setEditor("planificacion")} className="btn-secondary min-h-[36px] text-xs">
                  <CalendarRange size={13} aria-hidden /> {focosVigentes.length ? t("miCompetencia.editar", "Editar") : t("miCompetencia.cargar", "Cargar")}
                </button>
              )}
            </div>
            {focosVigentes.length ? (
              <ul className="mt-3 space-y-2">
                {focosVigentes.map((f, i) => (
                  <li key={`${f.seccion}-${i}`} className="rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-800/60">
                    <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{f.detalle || seccionDicha(f.seccion)}</p>
                    <p className="text-xs text-slate-600 dark:text-slate-400">
                      {seccionDicha(f.seccion)} · {diaCorto(f.desde)} – {diaCorto(f.hasta)}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
                {t("miCompetencia.sinPlan", "Contá qué vas a hacer en las próximas semanas: mientras dure, lo de esa sección te aparece primero.")}
              </p>
            )}
          </section>

          <section className="rounded-2xl border border-dashed border-slate-300 p-4 dark:border-slate-700">
            <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-300">{t("miCompetencia.preciosProximamente", "Los precios de tu sección")}</h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              {t("miCompetencia.preciosBajada", "Próximamente: cada semana, cómo están los precios de lo tuyo en cada cadena.")}
            </p>
          </section>
        </aside>
      </div>

      {editor === "perfil" && perfil && (
        <EditorDePerfil perfil={perfil} opciones={opciones} onCerrar={() => setEditor(null)} onGuardado={alGuardar} />
      )}
      {editor === "planificacion" && perfil && (
        <EditorDePlanificacion perfil={perfil} opciones={opciones} hoy={hoyUy()} onCerrar={() => setEditor(null)}
          onGuardado={(p) => {
            setVista((v) => (v ? { ...v, perfil: { ...p, reacciones: v.perfil.reacciones } } : v));
            traer();
          }} />
      )}
    </div>
  );
}
