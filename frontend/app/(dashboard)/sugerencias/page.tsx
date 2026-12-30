"use client";

import { Suspense, useEffect, useId, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { clsx } from "clsx";
import { CheckCircle2, Hourglass, Inbox, Lightbulb, Loader2, PauseCircle, RotateCcw, Send } from "lucide-react";
import { sugerenciasApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import PantallaVacia from "@/components/ui/PantallaVacia";
import {
  CAMINO, ESTADOS, MAX_DETALLE, MAX_RESPUESTA, MAX_TITULO, conLaSugerencia, errorDeCambio, errorDeSugerencia,
  fechaCorta, hayCambios, idMarcado, pantallaValida, pantallasPara, parametrosDeQuien, pasoDelCamino,
  vistaDeLaDireccion, type EstadoSugerencia, type MisSugerencias, type Sugerencia, type TodasLasSugerencias,
} from "@/lib/sugerencias";

/**
 * Las sugerencias (0137, H-082 del cuaderno). Ivan (25/11/2026; OK el 30/12/2026):
 * «una sección o botón de Sugerencias donde las agencias puedan dejar
 * comentarios. Cada sugerencia tendría un estado visible (Recibida, En
 * evaluación, Implementada), así ven que su aporte se tiene en cuenta».
 *
 * - Cualquiera deja una (título, detalle y, si quiere, de qué pantalla) y ve
 *   las suyas con su estado y la respuesta del equipo. Una cuenta de agencia
 *   ve también las de su agencia.
 * - Quien tiene «sugerencias.gestionar» tiene además «Todas»: filtra por
 *   estado y por agencia, cambia el estado y responde (a quien la dejó le
 *   llega a la campanita).
 * - `?id=N` (el aviso de la campanita) la marca; `?pantalla=tablero` (el botón
 *   del tablero) deja elegida la pantalla.
 */
export default function SugerenciasPage() {
  return (
    <Suspense fallback={null}>
      <Sugerencias />
    </Suspense>
  );
}

const COLORES: Record<EstadoSugerencia, string> = {
  recibida: "bg-slate-100 text-slate-800 ring-slate-300 dark:bg-slate-800 dark:text-slate-100 dark:ring-slate-600",
  en_evaluacion: "bg-amber-50 text-amber-900 ring-amber-300 dark:bg-amber-500/15 dark:text-amber-100 dark:ring-amber-500/40",
  implementada: "bg-emerald-50 text-emerald-900 ring-emerald-300 dark:bg-emerald-500/15 dark:text-emerald-100 dark:ring-emerald-500/40",
  no_por_ahora: "bg-rose-50 text-rose-900 ring-rose-300 dark:bg-rose-500/15 dark:text-rose-100 dark:ring-rose-500/40",
};
const ICONOS: Record<EstadoSugerencia, typeof Inbox> = {
  recibida: Inbox, en_evaluacion: Hourglass, implementada: CheckCircle2, no_por_ahora: PauseCircle,
};
/** Un campo que falta completar (aria-invalid), con el borde en rojo. */
const CAMPO_CON_ERROR = "aria-[invalid=true]:border-rose-500 aria-[invalid=true]:ring-2 aria-[invalid=true]:ring-rose-500/20 dark:aria-[invalid=true]:border-rose-400";
/** El filtro de estado de quien las administra: todos ("") o uno. */
const FILTROS_DE_ESTADO: (EstadoSugerencia | "")[] = ["", ...ESTADOS];

function Sugerencias() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const params = useSearchParams();
  const marcada = idMarcado(params.get("id"));
  const pantallaInicial = pantallaValida(params.get("pantalla"));
  const [datos, setDatos] = useState<MisSugerencias | null>(null);
  const [error, setError] = useState(false);
  const [intento, setIntento] = useState(0);
  // La pestaña la pide la dirección (el aviso de una nueva lleva a «Todas»); lo que toca la persona vale mientras
  // no cambie la dirección (otro aviso con la página abierta vuelve a mandar).
  const direccion = params.toString();
  const [elegida, setElegida] = useState<{ direccion: string; vista: "mias" | "todas" } | null>(null);
  const vista = elegida && elegida.direccion === direccion ? elegida.vista : vistaDeLaDireccion(params.get("vista"));
  const setVista = (v: "mias" | "todas") => setElegida({ direccion, vista: v });

  useEffect(() => {
    let vivo = true;
    sugerenciasApi.mias()
      .then(({ data }) => { if (vivo) { setDatos(data); setError(false); } })
      .catch(() => { if (vivo) setError(true); });
    return () => { vivo = false; };
  }, [intento]);

  // El aviso de la campanita lleva acá con ?id=N: se baja hasta esa sugerencia (queda marcada).
  useEffect(() => {
    if (!datos || marcada == null) return;
    document.getElementById(`sugerencia-${marcada}`)?.scrollIntoView({ block: "center" });
  }, [datos, marcada]);

  const puedeGestionar = !!datos?.puedeGestionar;
  const enTodas = puedeGestionar && vista === "todas";
  // Con ?vista=todas, mientras no se sabe si las administra, no se muestra un instante «Las mías».
  const esperandoTodas = vista === "todas" && !datos && !error;

  return (
    <div className="mx-auto max-w-6xl animate-fade-in">
      <header className="mb-5 flex flex-wrap items-center gap-x-4 gap-y-3">
        <span className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm shadow-brand-600/30 sm:flex">
          <Lightbulb className="h-6 w-6" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{t("sugerencias.titulo")}</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">{t("sugerencias.bajada")}</p>
        </div>
        {puedeGestionar && (
          <div className="segmentado w-full sm:w-auto" role="tablist" aria-label={t("sugerencias.vistas.etiqueta")}>
            {(["mias", "todas"] as const).map((v) => (
              <button key={v} type="button" role="tab" aria-selected={vista === v} onClick={() => setVista(v)} className="segmento">
                {t(`sugerencias.vistas.${v}`)}
              </button>
            ))}
          </div>
        )}
      </header>

      {esperandoTodas ? (
        <div role="status" aria-label={t("sugerencias.lista.cargando")} className="space-y-3">
          {[0, 1, 2].map((i) => <div key={i} className="skeleton h-40 rounded-2xl" />)}
        </div>
      ) : enTodas ? (
        <PanelDeGestion
          marcada={marcada}
          onGuardada={(s) => setDatos((d) => (d && d.sugerencias.some((x) => x.id === s.id)
            ? { ...d, sugerencias: conLaSugerencia(d.sugerencias, { ...s, propia: true, quien: null }) } : d))}
        />
      ) : (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:items-start">
          <FormularioNueva
            pantallaInicial={pantallaInicial}
            onDejada={(s) => setDatos((d) => (d ? { ...d, sugerencias: conLaSugerencia(d.sugerencias, s) } : d))}
          />
          <section aria-labelledby="titulo-mis-sugerencias" className="min-w-0">
            <h2 id="titulo-mis-sugerencias" className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {datos?.conLasDeSuAgencia ? t("sugerencias.lista.tituloAgencia") : t("sugerencias.lista.tituloMias")}
            </h2>
            {datos?.conLasDeSuAgencia && user?.empresa && (
              <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">
                {t("sugerencias.lista.agenciaAyuda", { empresa: user.empresa })}
              </p>
            )}
            <div className="mt-3 space-y-3">
              {!datos && !error && (
                <div role="status" aria-label={t("sugerencias.lista.cargando")} className="space-y-3">
                  {[0, 1].map((i) => <div key={i} className="skeleton h-36 rounded-2xl" />)}
                </div>
              )}
              {error && !datos && (
                <ErrorDeCarga onReintentar={() => { setError(false); setIntento((n) => n + 1); }} />
              )}
              {datos && datos.sugerencias.length === 0 && (
                <div className="card">
                  <PantallaVacia icono={Lightbulb} titulo={t("sugerencias.lista.vaciaTitulo")}>
                    {t("sugerencias.lista.vaciaTexto")}
                  </PantallaVacia>
                </div>
              )}
              {datos?.sugerencias.map((s) => (
                <TarjetaSugerencia key={s.id} s={s} marcada={s.id === marcada} />
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function ErrorDeCarga({ onReintentar }: { onReintentar: () => void }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-100">
      <p className="min-w-0 flex-1">{t("sugerencias.lista.errorCarga")}</p>
      <button type="button" onClick={onReintentar} className="btn-secondary">
        <RotateCcw size={15} aria-hidden /> {t("sugerencias.lista.reintentar")}
      </button>
    </div>
  );
}

// ── Dejar una ────────────────────────────────────────────────────────────────

function FormularioNueva({ pantallaInicial, onDejada }: {
  pantallaInicial: string | null;
  onDejada: (s: Sugerencia) => void;
}) {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const id = useId();
  const [titulo, setTitulo] = useState("");
  const [detalle, setDetalle] = useState("");
  const [pantalla, setPantalla] = useState(pantallaInicial ?? "");
  const [enviando, setEnviando] = useState(false);
  const [intentado, setIntentado] = useState(false);
  const falta = errorDeSugerencia(titulo, detalle);
  const opciones = pantallasPara(user);
  // Si llegó con una pantalla que no está entre las suyas, se ofrece igual (la eligió el botón de donde venía).
  const conLaElegida = pantalla && !opciones.some((p) => p.clave === pantalla) ? [{ clave: pantalla }, ...opciones] : opciones;

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    setIntentado(true);
    if (falta) {
      // El cursor va al campo que hay que completar (el aviso queda abajo, cerca del botón).
      document.getElementById(falta === "faltaTitulo" || falta === "tituloLargo" ? `${id}-t` : `${id}-d`)?.focus();
      return;
    }
    setEnviando(true);
    try {
      const { data } = await sugerenciasApi.dejar({ titulo: titulo.trim(), detalle: detalle.trim(), pantalla: pantalla || null });
      onDejada(data);
      setTitulo("");
      setDetalle("");
      setIntentado(false);
      toast.success(t("sugerencias.nueva.enviada"));
    } catch (err) {
      toast.error(extractErrorDetail(err, t("sugerencias.nueva.error")));
    } finally {
      setEnviando(false);
    }
  }

  const mostrarFalta = intentado && falta;
  return (
    <form onSubmit={enviar} noValidate className="card p-4 sm:p-5 lg:sticky lg:top-0" aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`} className="text-base font-semibold text-slate-900 dark:text-slate-100">{t("sugerencias.nueva.titulo")}</h2>
      <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">{t("sugerencias.nueva.bajada")}</p>

      <div className="mt-4 space-y-4">
        <div>
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor={`${id}-t`} className="etiqueta-campo">{t("sugerencias.nueva.campoTitulo")}</label>
            <span className={clsx("text-xs tabular-nums", titulo.trim().length > MAX_TITULO ? "font-semibold text-rose-700 dark:text-rose-300" : "text-slate-500 dark:text-slate-400")}>
              {t("sugerencias.nueva.letras", { usadas: titulo.trim().length, max: MAX_TITULO })}
            </span>
          </div>
          <input
            id={`${id}-t`} value={titulo} onChange={(e) => setTitulo(e.target.value)} maxLength={MAX_TITULO + 40}
            placeholder={t("sugerencias.nueva.campoTituloEjemplo")} className={clsx("campo", CAMPO_CON_ERROR)} autoComplete="off"
            aria-invalid={mostrarFalta === "faltaTitulo" || mostrarFalta === "tituloLargo" || undefined}
          />
        </div>
        <div>
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor={`${id}-d`} className="etiqueta-campo">{t("sugerencias.nueva.campoDetalle")}</label>
            <span className={clsx("text-xs tabular-nums", detalle.trim().length > MAX_DETALLE ? "font-semibold text-rose-700 dark:text-rose-300" : "text-slate-500 dark:text-slate-400")}>
              {t("sugerencias.nueva.letras", { usadas: detalle.trim().length, max: MAX_DETALLE })}
            </span>
          </div>
          <textarea
            id={`${id}-d`} value={detalle} onChange={(e) => setDetalle(e.target.value)} rows={5} maxLength={MAX_DETALLE + 200}
            placeholder={t("sugerencias.nueva.campoDetalleEjemplo")}
            className={clsx("campo h-auto min-h-[132px] resize-y py-2.5 leading-relaxed", CAMPO_CON_ERROR)}
            aria-invalid={mostrarFalta === "faltaDetalle" || mostrarFalta === "detalleLargo" || undefined}
          />
        </div>
        <div>
          <label htmlFor={`${id}-p`} className="etiqueta-campo">{t("sugerencias.nueva.campoPantalla")}</label>
          <select id={`${id}-p`} value={pantalla} onChange={(e) => setPantalla(e.target.value)} className="campo">
            <option value="">{t("sugerencias.nueva.general")}</option>
            {conLaElegida.map((p) => (
              <option key={p.clave} value={p.clave}>{t(`sugerencias.pantallas.${p.clave}`, p.clave)}</option>
            ))}
          </select>
        </div>
      </div>

      {mostrarFalta && (
        <p role="alert" className="mt-3 text-sm font-medium text-rose-700 dark:text-rose-300">
          {t(`sugerencias.errores.${mostrarFalta}`, { max: mostrarFalta === "tituloLargo" ? MAX_TITULO : MAX_DETALLE })}
        </p>
      )}
      {/* A su ancho, a la izquierda: en el celular la burbuja de Don Tino (abajo a la derecha) no lo tapa. */}
      <button type="submit" disabled={enviando} className="btn-primary mt-4 min-h-[44px] sm:min-h-0">
        {enviando ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Send size={15} aria-hidden />}
        {enviando ? t("sugerencias.nueva.enviando") : t("sugerencias.nueva.enviar")}
      </button>
    </form>
  );
}

// ── Una sugerencia ───────────────────────────────────────────────────────────

function EstadoPill({ estado }: { estado: EstadoSugerencia }) {
  const { t } = useTranslation();
  const Icono = ICONOS[estado];
  return (
    <span className={clsx("inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1", COLORES[estado])}>
      <Icono size={13} aria-hidden />
      {t(`sugerencias.estados.${estado}`)}
    </span>
  );
}

/** La línea Recibida → En evaluación → Implementada, con el paso de ahora marcado: tres columnas iguales, el punto
 *  arriba y el nombre abajo (en el celular, en una fila de puntos y nombres a lo largo no entraban: «En evaluaci…»). */
function Camino({ estado }: { estado: EstadoSugerencia }) {
  const { t } = useTranslation();
  const paso = pasoDelCamino(estado);
  return (
    <ol className="grid grid-cols-3" aria-label={t("sugerencias.lista.camino")}>
      {CAMINO.map((e, i) => {
        const hecho = i <= paso;
        const actual = i === paso;
        return (
          <li key={e} className="relative flex flex-col items-center gap-1 text-center" aria-current={actual ? "step" : undefined}>
            {/* El tramo desde el paso anterior: del centro de su columna al de esta. */}
            {i > 0 && (
              <span className={clsx("absolute right-1/2 top-[5px] h-0.5 w-full rounded-full", i <= paso ? "bg-brand-600 dark:bg-brand-400" : "bg-slate-200 dark:bg-slate-700")} aria-hidden />
            )}
            <span className={clsx("relative h-3 w-3 rounded-full",
              hecho ? "bg-brand-600 dark:bg-brand-400" : "border-2 border-slate-300 bg-white dark:border-slate-600 dark:bg-slate-900")} aria-hidden />
            <span className={clsx("text-xs leading-tight",
              actual ? "font-semibold text-slate-900 dark:text-slate-100" : hecho ? "text-slate-700 dark:text-slate-300" : "text-slate-500 dark:text-slate-400")}>
              {t(`sugerencias.estados.${e}`)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/** El detalle, en unos renglones; si es largo, «Ver todo». Recortado va de corrido (un renglón en blanco del medio
 *  dejaba los «…» solos en un renglón); abierto, con sus renglones. */
function Detalle({ texto }: { texto: string }) {
  const { t } = useTranslation();
  const [abierto, setAbierto] = useState(false);
  const largo = texto.length > 280 || texto.split("\n").length > 4;
  const recortado = largo && !abierto;
  return (
    <div>
      <p className={clsx("text-sm leading-relaxed text-slate-700 [overflow-wrap:anywhere] dark:text-slate-300",
        recortado ? "line-clamp-4" : "whitespace-pre-line")}>
        {recortado ? texto.split(/\s+/).join(" ") : texto}
      </p>
      {largo && (
        <button type="button" onClick={() => setAbierto((a) => !a)} aria-expanded={abierto}
          className="mt-1 min-h-[32px] rounded-lg text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300">
          {abierto ? t("sugerencias.lista.verMenos") : t("sugerencias.lista.verTodo")}
        </button>
      )}
    </div>
  );
}

function TarjetaSugerencia({ s, marcada = false, quienLaDejo, children }: {
  s: Sugerencia;
  marcada?: boolean;
  /** Para quien las administra: quién la dejó y de qué agencia (lo arma el panel). */
  quienLaDejo?: string;
  children?: React.ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const autor = quienLaDejo ?? (s.propia
    ? t("sugerencias.lista.deVos")
    : s.quien ? t("sugerencias.lista.deOtro", { nombre: s.quien }) : t("sugerencias.lista.deAlguien"));
  const partes = [
    autor,
    fechaCorta(s.creadaEl, i18n.language),
    s.pantalla ? t("sugerencias.lista.pantalla", { nombre: t(`sugerencias.pantallas.${s.pantalla}`, s.pantalla) }) : null,
  ].filter(Boolean);
  return (
    <article id={`sugerencia-${s.id}`}
      className={clsx("card scroll-mt-4 p-4 transition-shadow sm:p-5", marcada && "ring-2 ring-brand-500 ring-offset-2 ring-offset-slate-50 dark:ring-brand-400 dark:ring-offset-slate-950")}>
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <h3 className="min-w-0 flex-1 text-[15px] font-semibold leading-snug text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{s.titulo}</h3>
        <EstadoPill estado={s.estado} />
      </div>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{partes.join(" · ")}</p>
      <div className="mt-3">
        <Detalle texto={s.detalle} />
      </div>
      {s.estado !== "no_por_ahora" ? (
        <div className="mt-3"><Camino estado={s.estado} /></div>
      ) : !quienLaDejo && (
        <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">{t("sugerencias.estadosAyuda.no_por_ahora")}</p>
      )}
      {/* A quien las administra la respuesta se la muestra el editor (abajo): acá no se repite. */}
      {s.respuesta && !quienLaDejo && (
        <div className="mt-3 rounded-xl border-l-4 border-brand-500 bg-slate-50 px-3 py-2.5 dark:border-brand-400 dark:bg-slate-800/60">
          <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            {s.estado === "no_por_ahora" ? t("sugerencias.lista.motivo") : t("sugerencias.lista.respuestaDelEquipo")}
          </p>
          <p className="mt-0.5 whitespace-pre-line text-sm leading-relaxed text-slate-800 [overflow-wrap:anywhere] dark:text-slate-200">{s.respuesta}</p>
        </div>
      )}
      {children}
    </article>
  );
}

// ── Quien las administra ────────────────────────────────────────────────────

function PanelDeGestion({ marcada, onGuardada }: {
  /** La del aviso «entró una sugerencia nueva» (`?vista=todas&id=N`): queda marcada y se baja hasta ella. */
  marcada: number | null;
  onGuardada: (s: Sugerencia) => void;
}) {
  const { t } = useTranslation();
  const id = useId();
  const [estado, setEstado] = useState<EstadoSugerencia | "">("");
  const [quien, setQuien] = useState("");
  const [intento, setIntento] = useState(0);
  const clave = `${estado}|${quien}|${intento}`;
  const [resultado, setResultado] = useState<{ clave: string; datos?: TodasLasSugerencias; error?: boolean } | null>(null);

  useEffect(() => {
    let vivo = true;
    const pedido = `${estado}|${quien}|${intento}`;
    sugerenciasApi.todas({ estado, ...parametrosDeQuien(quien) })
      .then(({ data }) => { if (vivo) setResultado({ clave: pedido, datos: data }); })
      .catch(() => { if (vivo) setResultado({ clave: pedido, error: true }); });
    return () => { vivo = false; };
  }, [estado, quien, intento]);

  const cargando = resultado?.clave !== clave;
  const datos = resultado?.datos;
  const total = datos ? ESTADOS.reduce((n, e) => n + (datos.porEstado[e] ?? 0), 0) : 0;

  // El aviso de una nueva lleva acá: se baja hasta ella cuando llega la lista.
  useEffect(() => {
    if (!datos || marcada == null) return;
    document.getElementById(`sugerencia-${marcada}`)?.scrollIntoView({ block: "center" });
  }, [datos, marcada]);

  function guardada(antes: Sugerencia, s: Sugerencia) {
    setResultado((r) => {
      if (!r?.datos) return r;
      const porEstado = { ...r.datos.porEstado };
      if (antes.estado !== s.estado) {
        porEstado[antes.estado] = Math.max(0, (porEstado[antes.estado] ?? 0) - 1);
        porEstado[s.estado] = (porEstado[s.estado] ?? 0) + 1;
      }
      return { ...r, datos: { ...r.datos, sugerencias: conLaSugerencia(r.datos.sugerencias, s), porEstado } };
    });
    if (s.propia) onGuardada(s);
  }

  return (
    <section aria-labelledby={`${id}-titulo`}>
      <h2 id={`${id}-titulo`} className="text-base font-semibold text-slate-900 dark:text-slate-100">{t("sugerencias.gestion.titulo")}</h2>
      <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">{t("sugerencias.gestion.bajada")}</p>

      <div className="mt-4 flex flex-col gap-3 lg:flex-row lg:items-end">
        <fieldset className="min-w-0 flex-1">
          <legend className="etiqueta-campo">{t("sugerencias.gestion.filtroEstado")}</legend>
          <div className="flex flex-wrap gap-2">
            {FILTROS_DE_ESTADO.map((e) => {
              const n = e ? datos?.porEstado[e] : total;
              const nombre = e ? t(`sugerencias.estados.${e}`) : t("sugerencias.gestion.todosLosEstados");
              return (
                <button key={e || "todos"} type="button" aria-pressed={estado === e} onClick={() => setEstado(e)}
                  className={clsx("inline-flex min-h-[40px] items-center gap-1.5 rounded-full border px-3 text-sm font-semibold transition",
                    estado === e
                      ? "border-brand-600 bg-brand-600 text-white dark:border-brand-400 dark:bg-brand-500"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800")}>
                  {nombre}
                  {datos && <span className={clsx("tabular-nums", estado === e ? "text-white/85" : "text-slate-500 dark:text-slate-400")}>{n ?? 0}</span>}
                </button>
              );
            })}
          </div>
        </fieldset>
        <div className="lg:w-64">
          <label htmlFor={`${id}-quien`} className="etiqueta-campo">{t("sugerencias.gestion.filtroQuien")}</label>
          <select id={`${id}-quien`} value={quien} onChange={(e) => setQuien(e.target.value)} className="campo">
            <option value="">{t("sugerencias.gestion.todas")}</option>
            <option value="equipo">{t("sugerencias.gestion.delEquipo")}</option>
            {datos?.agencias.map((a) => <option key={a} value={`agencia:${a}`}>{a}</option>)}
            {/* La elegida, aunque con otro filtro ya no aparezca en la lista. */}
            {quien.startsWith("agencia:") && !datos?.agencias.includes(quien.slice(8)) && (
              <option value={quien}>{quien.slice(8)}</option>
            )}
          </select>
        </div>
      </div>

      <div className="mt-4 space-y-3" aria-busy={cargando}>
        {cargando && !datos && (
          <div role="status" aria-label={t("sugerencias.lista.cargando")} className="space-y-3">
            {[0, 1, 2].map((i) => <div key={i} className="skeleton h-40 rounded-2xl" />)}
          </div>
        )}
        {!cargando && resultado?.error && (
          <ErrorDeCarga onReintentar={() => setIntento((n) => n + 1)} />
        )}
        {datos && datos.sugerencias.length === 0 && !resultado?.error && (
          <div className="card">
            <PantallaVacia icono={Lightbulb} titulo={estado || quien ? t("sugerencias.gestion.vacia") : t("sugerencias.gestion.vaciaTodas")} />
          </div>
        )}
        {datos?.sugerencias.map((s) => (
          <TarjetaSugerencia key={s.id} s={s} marcada={s.id === marcada}
            quienLaDejo={`${s.propia ? t("sugerencias.lista.deVos") : s.quien ?? t("sugerencias.lista.cuentaQueNoEsta")} · ${s.empresa ?? t("sugerencias.gestion.delEquipo")}`}>
            <EditorDeEstado s={s} onGuardada={(nueva) => guardada(s, nueva)} />
          </TarjetaSugerencia>
        ))}
      </div>
    </section>
  );
}

function EditorDeEstado({ s, onGuardada }: { s: Sugerencia; onGuardada: (s: Sugerencia) => void }) {
  const { t } = useTranslation();
  const id = useId();
  const [estado, setEstado] = useState<EstadoSugerencia>(s.estado);
  const [respuesta, setRespuesta] = useState(s.respuesta ?? "");
  const [guardando, setGuardando] = useState(false);
  const falta = errorDeCambio(estado, respuesta);
  const cambio = hayCambios(s, estado, respuesta);

  async function guardar(e: React.FormEvent) {
    e.preventDefault();
    if (falta || !cambio) return;
    // Le llega el aviso si cambió el estado o hay una respuesta nueva, y no es suya (ni de una cuenta que ya no está).
    const avisa = !s.propia && !!s.quien
      && (estado !== s.estado || (!!respuesta.trim() && respuesta.trim() !== (s.respuesta ?? "").trim()));
    setGuardando(true);
    try {
      const { data } = await sugerenciasApi.cambiar(s.id, { estado, respuesta: respuesta.trim() });
      onGuardada(data);
      toast.success(avisa ? t("sugerencias.gestion.guardado") : t("sugerencias.gestion.guardadoSinAviso"));
    } catch (err) {
      toast.error(extractErrorDetail(err, t("sugerencias.gestion.error")));
    } finally {
      setGuardando(false);
    }
  }

  return (
    <form onSubmit={guardar} noValidate className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-700">
      <div className="grid gap-3 sm:grid-cols-[13rem_minmax(0,1fr)]">
        <div>
          <label htmlFor={`${id}-e`} className="etiqueta-campo">{t("sugerencias.gestion.estado")}</label>
          <select id={`${id}-e`} value={estado} onChange={(e) => setEstado(e.target.value as EstadoSugerencia)} className="campo">
            {ESTADOS.map((e) => <option key={e} value={e}>{t(`sugerencias.estados.${e}`)}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`${id}-r`} className="etiqueta-campo">{t("sugerencias.gestion.respuesta")}</label>
          <textarea id={`${id}-r`} value={respuesta} onChange={(e) => setRespuesta(e.target.value)} rows={2}
            maxLength={MAX_RESPUESTA + 100} placeholder={t("sugerencias.gestion.respuestaEjemplo")}
            aria-invalid={!!falta || undefined} aria-describedby={`${id}-ayuda`}
            className="campo h-auto min-h-[72px] resize-y py-2 leading-relaxed" />
          <p id={`${id}-ayuda`} className={clsx("mt-1 text-xs", falta ? "font-medium text-rose-700 dark:text-rose-300" : "text-slate-600 dark:text-slate-400")}>
            {falta ? t(`sugerencias.errores.${falta}`, { max: MAX_RESPUESTA }) : t("sugerencias.gestion.respuestaAyuda")}
          </p>
        </div>
      </div>
      {/* «Guardar» a su ancho y a la izquierda, como «Enviar sugerencia»: en el celular la burbuja de Don Tino
          (abajo a la derecha) no lo tapa. */}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <button type="submit" disabled={guardando || !cambio || !!falta} className="btn-primary min-h-[44px] sm:min-h-0">
          {guardando && <Loader2 size={15} className="animate-spin" aria-hidden />}
          {guardando ? t("sugerencias.gestion.guardando") : t("sugerencias.gestion.guardar")}
        </button>
        {s.cambiadaPor && (
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("sugerencias.gestion.cambiadaPor", { nombre: s.cambiadaPor })}</p>
        )}
      </div>
    </form>
  );
}
