"use client";
// Mi competencia (Ivan, 15/12/2026): la página de cada comercial. Las
// campañas de la competencia de hoy que tienen que ver con lo suyo (sus
// secciones, cadenas y marcas, y lo que planificó), la más importante
// primero y con el porqué; su perfil, que también lee el Escuadrón Lechuza; y
// el ejemplo («déjame el ejemplo… para que yo pueda ver cómo sería que lo
// vería el comercial»). Permiso: mi_competencia.view. El servidor:
// backend/app/services/mi_competencia.py. El mail de Valentina no cambia.
//
// Cómo se ve (el mismo día: «prefiero que sean tarjetas, múltiples tarjetas en
// un carrusel… y si quieren expandir puedan abrir la tarjeta a un modal más
// grande… y aprovechá el espacio de arriba para info, KPIs, métricas»):
// arriba las cifras del día (se tocan para ver solo eso), cuántas hay por
// cadena y por sección, y lo que sigue; abajo, un carrusel con lo más
// importante y uno por cadena. Tocando una tarjeta se abre entera.
//
// «Precios» (pizarra del Escuadrón, tarjetas 3 y 4): los precios de su sección
// en cada cadena, semana a semana, del catálogo de la competencia de los lunes
// (components/mi-competencia/PreciosDeTuSeccion.tsx; ?ver=precios).
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { ChevronDown, Eye, Info, RefreshCw, UserRound } from "lucide-react";
import Carrusel from "@/components/mi-competencia/Carrusel";
import DetalleDeCampana from "@/components/mi-competencia/DetalleDeCampana";
import EditorDePerfil from "@/components/mi-competencia/EditorDePerfil";
import EditorDePlanificacion from "@/components/mi-competencia/EditorDePlanificacion";
import PreciosDeTuSeccion from "@/components/mi-competencia/PreciosDeTuSeccion";
import TarjetaDeCampana from "@/components/mi-competencia/TarjetaDeCampana";
import { Cifras, Ranking } from "@/components/mi-competencia/Tablero";
import ValentinaEnMiCompetencia from "@/components/mi-competencia/ValentinaEnMiCompetencia";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { miCompetenciaApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { hasPermission } from "@/lib/permissions";
import {
  diaCorto, filtrar, ordenar, perfilVacio, porCadena, resumenDelDia, seccionDicha, sinTusSecciones, tituloDe,
  type CampanaDelComercial, type Filtro, type MiCompetencia, type OpcionesDeMiCompetencia, type Orden, type PerfilComercial,
} from "@/lib/mi-competencia";

type Editor = "perfil" | "planificacion" | null;

/** Cuántas van en el carrusel de «lo más importante». */
const IMPORTANTES = 12;

function hoyUy(): string {
  return new Date(Date.now() - 3 * 3600_000).toISOString().slice(0, 10);
}

/** Los desplegables de arriba de los carruseles. */
const SELECT = "h-9 rounded-lg border border-slate-200 bg-white pl-2.5 pr-8 text-sm text-slate-900 transition hover:border-slate-300 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100";

/** El id de la fila de una cadena. */
function idDeFila(cadena: string): string {
  return `fila-${cadena.normalize("NFD").replace(/[^\w]+/g, "-").toLowerCase()}`;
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
  const { t } = useTranslation();
  const router = useRouter();
  const params = useSearchParams();
  const { user } = useCurrentUser();
  const ejemplo = params.get("ejemplo") === "1";
  const verPrecios = params.get("ver") === "precios";
  const [datos, setVista] = useState<MiCompetencia | null>(null);
  // Al pasar de «Lo mío» a «El ejemplo» (o al revés), lo de antes no se muestra mientras llega lo nuevo.
  const vista = datos && datos.es_ejemplo === ejemplo ? datos : null;
  const [opciones, setOpciones] = useState<OpcionesDeMiCompetencia | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(true);
  const [editor, setEditor] = useState<Editor>(null);
  const [filtro, setFiltro] = useState<Filtro>("todas");
  // Una cadena sola (Ivan, 15/12/2026: «poder filtrar también por cadena») y el orden de las tarjetas.
  const [cadena, setCadena] = useState<string | null>(null);
  const [orden, setOrden] = useState<Orden>("importancia");
  // La abierta y la fila de donde se abrió (las flechas pasan por esa fila).
  const [abierta, setAbierta] = useState<{ clave: string; fila: string[] } | null>(null);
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

  /** La dirección con «El ejemplo» y «Precios» como se pidan. */
  const direccion = (comoEjemplo: boolean, precios: boolean) => {
    const q = [comoEjemplo ? "ejemplo=1" : "", precios ? "ver=precios" : ""].filter(Boolean).join("&");
    return q ? `/mi-competencia?${q}` : "/mi-competencia";
  };

  const elegir = (comoEjemplo: boolean) => {
    setFiltro("todas");
    setCadena(null);
    setAbierta(null);
    router.replace(direccion(comoEjemplo, verPrecios));
  };

  const perfil = vista?.perfil ?? null;
  const fecha = vista?.fecha ?? hoyUy();
  const esDeHoy = fecha === hoyUy();
  const vacio = !ejemplo && perfilVacio(perfil);
  const fuera = vista?.fuera_de_tu_filtro;
  const focosVigentes = (perfil?.foco ?? []).filter((f) => f.hasta >= fecha);

  // Las del día con lo que se tocó recién; las marcadas «No me interesa» se van.
  const campanas: CampanaDelComercial[] = useMemo(
    () => (vista?.campanas ?? [])
      .filter((c) => reacciones[c.clave] !== "no")
      .map((c) => (c.clave in reacciones ? { ...c, reaccion: reacciones[c.clave] ?? null } : c)),
    [vista, reacciones],
  );
  // H-160: si de sus secciones hoy no hubo nada, se le dice arriba de los carruseles.
  const ocultasAhora = Object.values(reacciones).filter((r) => r === "no").length;
  // Con alguna oculta no se dice «no hay»: puede ser justo la de su sección.
  const sinLoSuyo = useMemo(
    () => sinTusSecciones(perfil, campanas, (vista?.ocultas ?? 0) + ocultasAhora),
    [perfil, campanas, vista, ocultasAhora],
  );
  const porClave = useMemo(() => new Map(campanas.map((c) => [c.clave, c])), [campanas]);
  // Las cifras de arriba son de la cadena elegida; el ranking por cadena, de todas (para poder cambiar).
  const deLaCadena = useMemo(() => (cadena ? campanas.filter((c) => c.cadena === cadena) : campanas), [campanas, cadena]);
  const resumenDeTodas = useMemo(() => resumenDelDia(campanas, fecha), [campanas, fecha]);
  const resumen = useMemo(() => (cadena ? resumenDelDia(deLaCadena, fecha) : resumenDeTodas), [cadena, deLaCadena, fecha, resumenDeTodas]);
  const filtradas = useMemo(() => ordenar(filtrar(deLaCadena, filtro, fecha), orden), [deLaCadena, filtro, fecha, orden]);
  const filas = useMemo(() => {
    const cadenas = porCadena(filtradas);
    const out: { id: string; titulo: string; campanas: CampanaDelComercial[] }[] = [];
    if (filtradas.length > IMPORTANTES && cadenas.length > 1) {
      out.push({
        id: "fila-primeras",
        titulo: orden === "fuerza" ? t("miCompetencia.lasMasFuertes", "Las más fuertes")
          : orden === "vencen" ? t("miCompetencia.lasQueTerminan", "Las que terminan antes")
            : vacio ? t("miCompetencia.loMasFuerte", "Lo más fuerte del día") : t("miCompetencia.loMasImportante", "Lo más importante para vos"),
        campanas: filtradas.slice(0, IMPORTANTES),
      });
    }
    for (const f of cadenas) out.push({ id: idDeFila(f.cadena), titulo: f.cadena, campanas: f.campanas });
    return out;
  }, [filtradas, orden, vacio, t]);

  const abrir = useCallback((clave: string, fila: string[]) => setAbierta({ clave, fila }), []);

  // Guarda la reacción (en el ejemplo no); si no se pudo, vuelve atrás.
  const guardar = useCallback((clave: string, reaccion: "mas" | "no" | null) => {
    setReacciones((r) => ({ ...r, [clave]: reaccion }));
    if (ejemplo) return;
    miCompetenciaApi.reaccion(clave, reaccion).catch((e) => {
      setReacciones((r) => Object.fromEntries(Object.entries(r).filter(([k]) => k !== clave)));
      toast.error(extractErrorDetail(e, t("miCompetencia.noSeGuardo", "No se pudo guardar. Probá de nuevo.")));
    });
  }, [ejemplo, t]);

  const reaccionar = useCallback((clave: string, reaccion: "mas" | "no" | null) => {
    guardar(clave, reaccion);
    if (reaccion === "no") {
      // La abierta pasa a la siguiente de su fila (o se cierra si era la última).
      setAbierta((a) => {
        if (!a || a.clave !== clave) return a;
        const resto = a.fila.filter((k) => k !== clave);
        const i = a.fila.indexOf(clave);
        const siguiente = resto[Math.min(i, resto.length - 1)];
        return siguiente ? { clave: siguiente, fila: resto } : null;
      });
      const c = porClave.get(clave);
      toast(t("miCompetencia.ocultaste", "Ocultaste «{{promo}}» de {{cadena}}", {
        promo: c ? tituloDe(c.promo).titulo : "", cadena: c?.cadena ?? "",
      }), { action: { label: t("miCompetencia.deshacer", "Deshacer"), onClick: () => guardar(clave, null) } });
    }
  }, [guardar, porClave, t]);

  const alGuardar = useCallback((p: PerfilComercial) => {
    setVista((v) => (v ? { ...v, perfil: { ...p, reacciones: v.perfil.reacciones } } : v));
    setEditor(null);
    traer();
  }, [traer]);

  // Tocar una cadena en el ranking la deja sola (y otra vez, vuelven todas).
  const elegirCadena = useCallback((nombre: string | null) => {
    setCadena((ya) => (nombre && ya !== nombre ? nombre : null));
  }, []);

  // La abierta, con su lugar en la fila (sin las que se ocultaron).
  const filaAbierta = abierta ? abierta.fila.filter((k) => porClave.has(k)) : [];
  const enLaFila = abierta ? filaAbierta.indexOf(abierta.clave) : -1;
  const campanaAbierta = abierta ? porClave.get(abierta.clave) ?? null : null;
  const pasarA = (i: number) => setAbierta({ clave: filaAbierta[i], fila: filaAbierta });

  const delDia = vista ? vista.campanas.length + (fuera?.total ?? 0) + vista.ocultas : 0;
  const hayFiltro = filtro !== "todas" || !!cadena;
  const nombreDelFiltro = {
    todas: "",
    nuevas: t("miCompetencia.kpiNuevas", "Nuevas hoy"),
    fuertes: t("miCompetencia.kpiFuertes", "Fuertes"),
    pronto: t("miCompetencia.kpiPronto", "Terminan en 3 días"),
  }[filtro];

  return (
    <div className="mx-auto w-full max-w-[90rem] space-y-5 pb-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="page-header">{t("miCompetencia.titulo", "Mi competencia")}</h1>
          <p className="page-sub">
            {/* H-160: «hoy» solo si la corrida es de hoy; si no, se dice de qué día es. */}
            {verPrecios ? t("miCompetencia.bajadaPrecios", "Los precios de tu sección en cada cadena, semana a semana.")
              : vista && !vista.sin_corrida
              ? (esDeHoy
                ? t("miCompetencia.bajadaDelDia", "Lo que hace la competencia hoy ({{dia}}) en lo tuyo, lo más importante primero.", { dia: diaCorto(fecha) })
                : t("miCompetencia.bajadaDeOtroDia", "Lo último que hizo la competencia (el {{dia}}) en lo tuyo, lo más importante primero.", { dia: diaCorto(fecha) }))
              : t("miCompetencia.bajada", "Las campañas de la competencia de hoy que tienen que ver con lo tuyo, la más importante primero.")}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {!verPrecios && (
            <button type="button" onClick={traer} disabled={cargando} aria-label={t("miCompetencia.actualizar", "Actualizar")}
              title={t("miCompetencia.actualizar", "Actualizar")}
              className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 sm:h-9 sm:w-9">
              <RefreshCw size={15} className={cargando ? "animate-spin" : ""} aria-hidden />
            </button>
          )}
          {/* En el celular, de 44 px de alto para el dedo (H-156: medían 26). */}
          <div className="segmentado" role="group" aria-label={t("miCompetencia.queVer", "Qué ver")}>
            <button type="button" aria-pressed={!ejemplo} onClick={() => elegir(false)} className="segmento whitespace-nowrap !min-h-[44px] !px-3 text-sm sm:!min-h-[32px]">
              <UserRound size={14} aria-hidden /> {t("miCompetencia.loMio", "Lo mío")}
            </button>
            <button type="button" aria-pressed={ejemplo} onClick={() => elegir(true)} className="segmento whitespace-nowrap !min-h-[44px] !px-3 text-sm sm:!min-h-[32px]">
              <Eye size={14} aria-hidden /> {t("miCompetencia.elEjemplo", "El ejemplo")}
            </button>
          </div>
        </div>
      </header>

      {ejemplo && (
        <p className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-900 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-100">
          {t("miCompetencia.avisoEjemplo", "Así lo ve «{{nombre}}», con las campañas de verdad de hoy. Es un ejemplo: lo que toques acá no se guarda.", {
            nombre: vista?.nombre ?? t("miCompetencia.unComercial", "un comercial"),
          })}
        </p>
      )}

      {/* Las campañas del día o los precios de su sección, semana a semana. */}
      <div className="segmentado" role="group" aria-label={t("miCompetencia.queMirar", "Qué mirar")}>
        <button type="button" aria-pressed={!verPrecios} onClick={() => router.replace(direccion(ejemplo, false))}
          className="segmento whitespace-nowrap !min-h-[44px] !px-3 text-sm sm:!min-h-[32px]">
          {t("miCompetencia.verCampanas", "Campañas")}
        </button>
        <button type="button" aria-pressed={verPrecios} onClick={() => router.replace(direccion(ejemplo, true))}
          className="segmento whitespace-nowrap !min-h-[44px] !px-3 text-sm sm:!min-h-[32px]">
          {t("miCompetencia.verPrecios", "Precios")}
        </button>
      </div>

      {verPrecios ? (
        <PreciosDeTuSeccion ejemplo={ejemplo} secciones={opciones?.secciones ?? []} />
      ) : error ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center dark:border-slate-700 dark:bg-slate-900">
          <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
          <button type="button" onClick={traer} className="btn-secondary mx-auto mt-3">{t("miCompetencia.reintentar", "Probar de nuevo")}</button>
        </div>
      ) : (
        <>
          {/* Arriba: las cifras del día, por cadena y por sección, y lo que sigue. */}
          <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_19rem]">
            <div className="min-w-0 space-y-3">
              {!vista ? (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5" aria-hidden>
                  {[0, 1, 2, 3, 4].map((i) => <div key={i} className="h-[5.5rem] animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
                </div>
              ) : !vista.sin_corrida && (
                <>
                  <Cifras resumen={resumen} delDia={cadena ? 0 : delDia} cadena={cadena} filtro={filtro} onFiltro={setFiltro}
                    onRebaja={(clave) => abrir(clave, deLaCadena.map((c) => c.clave))}
                    dia={esDeHoy ? null : diaCorto(fecha)} />
                  <div className="grid gap-3 md:grid-cols-2">
                    <Ranking titulo={t("miCompetencia.porCadenaTitulo", "Campañas por cadena")} filas={resumenDeTodas.porCadena}
                      elegido={cadena} onElegir={elegirCadena} />
                    <Ranking titulo={t("miCompetencia.porSeccionTitulo", "Campañas por sección")}
                      filas={resumen.porSeccion.map((s) => ({ ...s, nombre: seccionDicha(s.nombre) }))} />
                  </div>
                </>
              )}
              {vista?.sin_corrida && (
                <p className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                  {t("miCompetencia.sinCorrida", "Todavía no hay campañas de hoy: se buscan de lunes a viernes a las 7:30.")}
                </p>
              )}
            </div>

            <section aria-labelledby="lo-que-seguis" className="rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm dark:border-slate-700 dark:bg-slate-900 lg:self-start">
              <div className="flex items-center justify-between gap-2">
                <h2 id="lo-que-seguis" className="text-xs font-medium text-slate-600 dark:text-slate-400">
                  {ejemplo ? t("miCompetencia.loQueSigue", "Lo que sigue") : t("miCompetencia.loQueSeguis", "Lo que seguís")}
                </h2>
                {!ejemplo && perfil && !vacio && (
                  <button type="button" onClick={() => setEditor("perfil")} className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
                    {t("miCompetencia.editar", "Editar")}
                  </button>
                )}
              </div>
              {!perfil ? (
                <div aria-hidden className="mt-3 h-24 animate-pulse rounded-lg bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
              ) : vacio ? (
                <div className="mt-2">
                  <p className="text-slate-700 dark:text-slate-300">
                    {t("miCompetencia.empezaCorto", "Todavía no elegiste qué seguís, así que ves todas las campañas del día.")}
                  </p>
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <button type="button" onClick={() => setEditor("perfil")}
                      className="inline-flex min-h-[34px] items-center rounded-lg bg-slate-900 px-3 text-sm font-medium text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200">
                      {t("miCompetencia.armarPerfil", "Armar mi perfil")}
                    </button>
                    <button type="button" onClick={() => elegir(true)} className="text-sm font-medium text-slate-700 hover:underline dark:text-slate-300">
                      {t("miCompetencia.verEjemplo", "Ver el ejemplo")}
                    </button>
                  </div>
                </div>
              ) : (
                <dl className="mt-2 space-y-1.5">
                  {[
                    [t("miCompetencia.secciones", "Secciones"), perfil.secciones.map(seccionDicha).join(", ") || t("miCompetencia.todas", "Todas")],
                    [t("miCompetencia.cadenas", "Cadenas"), perfil.cadenas.join(", ") || t("miCompetencia.todas", "Todas")],
                    [t("miCompetencia.marcas", "Marcas"), perfil.marcas.join(", ") || t("miCompetencia.ningunaMarca", "Ninguna")],
                  ].map(([nombre, valor]) => (
                    <div key={nombre} className="grid grid-cols-[4.75rem_minmax(0,1fr)] gap-2">
                      <dt className="text-slate-500 dark:text-slate-400">{nombre}</dt>
                      <dd className="line-clamp-2 text-slate-800 dark:text-slate-200" title={valor}>{valor}</dd>
                    </div>
                  ))}
                </dl>
              )}

              <div className="mt-3 border-t border-slate-100 pt-3 dark:border-slate-800">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xs font-medium text-slate-600 dark:text-slate-400">{t("miCompetencia.planificacion", "Planificación")}</h3>
                  {!ejemplo && perfil && (
                    <button type="button" onClick={() => setEditor("planificacion")} className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
                      {focosVigentes.length ? t("miCompetencia.editar", "Editar") : t("miCompetencia.cargar", "Cargar")}
                    </button>
                  )}
                </div>
                {focosVigentes.length ? (
                  <ul className="mt-1.5 space-y-1">
                    {focosVigentes.map((f, i) => (
                      <li key={`${f.seccion}-${i}`} className="flex items-baseline justify-between gap-2">
                        <span className="min-w-0 truncate text-slate-800 dark:text-slate-200" title={seccionDicha(f.seccion)}>{f.detalle || seccionDicha(f.seccion)}</span>
                        <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">{t("miCompetencia.hastaEl", "hasta el {{dia}}", { dia: diaCorto(f.hasta) })}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                    {t("miCompetencia.sinPlan", "Contá qué vas a hacer en las próximas semanas: mientras dure, lo de esa sección te aparece primero.")}
                  </p>
                )}
              </div>
            </section>
          </div>

          {/* Abajo: los carruseles. */}
          {!vista ? (
            <div className="space-y-2" aria-hidden>
              <div className="h-4 w-40 animate-pulse rounded bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
              <div className="flex gap-3 overflow-hidden">
                {[0, 1, 2, 3, 4].map((i) => <div key={i} className="h-[17rem] w-[17rem] shrink-0 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
              </div>
            </div>
          ) : !vista.sin_corrida && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-slate-200 pb-3 text-sm dark:border-slate-800">
                <label className="flex items-center gap-2 text-slate-600 dark:text-slate-400">
                  {t("miCompetencia.cadena", "Cadena")}
                  <select value={cadena ?? ""} onChange={(e) => setCadena(e.target.value || null)} className={SELECT}>
                    <option value="">{t("miCompetencia.todasLasCadenas", "Todas ({{n}})", { n: campanas.length })}</option>
                    {resumenDeTodas.porCadena.map((c) => (
                      <option key={c.nombre} value={c.nombre}>{c.nombre} ({c.n})</option>
                    ))}
                  </select>
                </label>
                <label className="flex items-center gap-2 text-slate-600 dark:text-slate-400">
                  {t("miCompetencia.ordenar", "Ordenar")}
                  <select value={orden} onChange={(e) => setOrden(e.target.value as Orden)} className={SELECT}>
                    <option value="importancia">{vacio ? t("miCompetencia.ordenImportanciaTodas", "Lo más importante") : t("miCompetencia.ordenImportancia", "Lo más importante para vos")}</option>
                    <option value="fuerza">{t("miCompetencia.ordenFuerza", "Más fuertes primero")}</option>
                    <option value="vencen">{t("miCompetencia.ordenVencen", "Terminan antes")}</option>
                  </select>
                </label>
                <span className="ml-auto flex items-center gap-3 text-slate-600 dark:text-slate-400">
                  {hayFiltro
                    ? t("miCompetencia.nDeTotal", "{{n}} de {{total}}{{que}}", {
                      n: filtradas.length, total: campanas.length,
                      que: [cadena, nombreDelFiltro.toLowerCase()].filter(Boolean).map((x) => ` · ${x}`).join(""),
                    })
                    : (campanas.length === 1 ? t("miCompetencia.unaCampana", "1 campaña") : t("miCompetencia.nCampanasCorto", "{{n}} campañas", { n: campanas.length }))}
                  {hayFiltro && (
                    <button type="button" onClick={() => { setFiltro("todas"); setCadena(null); }}
                      className="font-medium text-brand-700 hover:underline dark:text-brand-300">
                      {t("miCompetencia.verTodas", "Ver todas")}
                    </button>
                  )}
                </span>
              </div>
              {perfil && !vacio && campanas.length > 0 && sinLoSuyo.falta && (
                // Gris y no ámbar: es un dato del día, no un error ni algo que se espera.
                <p role="status" className="flex items-start gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                  <Info size={16} className="mt-0.5 shrink-0" aria-hidden />
                  <span>
                    {/* Con una corrida vieja no se dice «hoy»: va el día, como en la bajada. */}
                    {(() => {
                      const datos = {
                        secciones: perfil.secciones.map(seccionDicha).join(", "), cadenas: perfil.cadenas.join(", "), dia: diaCorto(fecha),
                      };
                      if (perfil.cadenas.length) {
                        return esDeHoy
                          ? t("miCompetencia.sinTusSeccionesEn", "Hoy no hay campañas de {{secciones}} en {{cadenas}}.", datos)
                          : t("miCompetencia.sinTusSeccionesElDiaEn", "El {{dia}} no hubo campañas de {{secciones}} en {{cadenas}}.", datos);
                      }
                      return esDeHoy
                        ? t("miCompetencia.sinTusSecciones", "Hoy no hay campañas de {{secciones}}.", datos)
                        : t("miCompetencia.sinTusSeccionesElDia", "El {{dia}} no hubo campañas de {{secciones}}.", datos);
                    })()}
                    {sinLoSuyo.todasGenerales && ` ${t("miCompetencia.lasQueVesSonGenerales", "Las que ves son generales, para toda la tienda.")}`}
                  </span>
                </p>
              )}
              {campanas.length === 0 ? (
                <p className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                  {t("miCompetencia.nadaParaVos", "Hoy no hay campañas de lo que seguís. Abajo están las demás.")}
                </p>
              ) : filtradas.length === 0 ? (
                <p className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                  {t("miCompetencia.nadaConFiltro", "Hoy no hay ninguna así.")}
                </p>
              ) : (
                filas.map((f) => {
                  const claves = f.campanas.map((c) => c.clave);
                  return (
                    <Carrusel key={f.id} id={f.id} titulo={f.titulo}
                      cuenta={f.campanas.length === 1
                        ? t("miCompetencia.unaCampana", "1 campaña")
                        : t("miCompetencia.nCampanasCorto", "{{n}} campañas", { n: f.campanas.length })}>
                      {f.campanas.map((c) => (
                        <TarjetaDeCampana key={c.clave} campana={c} hoy={fecha} soloLectura={ejemplo}
                          onAbrir={(k) => abrir(k, claves)} onReaccion={reaccionar} />
                      ))}
                    </Carrusel>
                  );
                })
              )}

              {(vista.ocultas + ocultasAhora) > 0 && (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {t("miCompetencia.ocultas", "{{n}} que marcaste «No me interesa» no se muestran.", { n: vista.ocultas + ocultasAhora })}
                </p>
              )}

              {fuera && fuera.total > 0 && (
                <details className="group rounded-xl border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900">
                  <summary className="flex min-h-[44px] cursor-pointer list-none items-center justify-between gap-2 px-4 py-2.5 text-sm font-medium text-slate-900 dark:text-slate-100">
                    {t("miCompetencia.fuera", "{{n}} campañas más, de otras secciones o cadenas", { n: fuera.total })}
                    <ChevronDown size={16} className="shrink-0 text-slate-500 transition group-open:rotate-180" aria-hidden />
                  </summary>
                  <div className="space-y-3 border-t border-slate-200 px-4 py-3 dark:border-slate-700">
                    <p className="text-xs text-slate-600 dark:text-slate-400">
                      {fuera.por_seccion.map((s) => `${seccionDicha(s.seccion)} ${s.n}`).join(" · ")}
                    </p>
                    <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                      {fuera.campanas.map((c) => (
                        <li key={c.clave} className="flex items-start justify-between gap-3 py-2 text-sm">
                          <span className="min-w-0">
                            <span className="font-medium text-slate-900 dark:text-slate-100">{c.cadena}</span>{" "}
                            <span className="text-slate-700 dark:text-slate-300">{tituloDe(c.promo).titulo}</span>
                            {c.secciones.length > 0 && (
                              <span className="block text-xs text-slate-500 dark:text-slate-400">{c.secciones.map(seccionDicha).join(", ")}</span>
                            )}
                          </span>
                          {c.hasta && <span className="shrink-0 text-xs text-slate-500 dark:text-slate-400">{diaCorto(c.hasta)}</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                </details>
              )}
            </div>
          )}
        </>
      )}

      {/* Valentina, que sigue las campañas (15/12/2026: el ayudante de cada
          herramienta es quien tiene la tarea). Con el permiso de la página: los
          comerciales no tienen uno de IA (el servidor pone un tope por día
          bajo). Va antes de las ventanas para que la tarjeta abierta la tape. */}
      {hasPermission(user, "mi_competencia.view") && (
        <ValentinaEnMiCompetencia ejemplo={ejemplo} cadena={cadena} filtro={filtro} orden={orden} />
      )}
      {campanaAbierta && (
        <DetalleDeCampana campana={campanaAbierta} hoy={fecha} soloLectura={ejemplo}
          lugar={enLaFila + 1} total={filaAbierta.length}
          onAnterior={enLaFila > 0 ? () => pasarA(enLaFila - 1) : null}
          onSiguiente={enLaFila >= 0 && enLaFila < filaAbierta.length - 1 ? () => pasarA(enLaFila + 1) : null}
          onCerrar={() => setAbierta(null)} onReaccion={reaccionar} />
      )}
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
