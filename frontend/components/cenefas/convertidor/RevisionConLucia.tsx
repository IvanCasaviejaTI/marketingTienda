"use client";
import { type ReactNode, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Sparkles, X, Check, type LucideIcon } from "lucide-react";
import { useTranslation } from "react-i18next";

// Una sola puerta para todo lo que Lucía encontró en la grilla.
//
// Antes había tres accesos distintos para la misma conversación: el botón
// "Unificar categorías" (que había que apretar), el cartel de pares parecidos y
// el cartel de filas sin descripción (que aparecían solos). Tres cajas
// compitiendo arriba de la grilla, cada una con su modal, para decir todas lo
// mismo: "encontré algo, mirá".
//
// Ahora es una barra: "encontré N cosas". Se abre y se resuelven de a UNA, con
// Siguiente. Mostrar todo junto de una es lo que vuelve la pantalla ilegible
// para alguien que no la usa todos los días.

export interface ItemTema {
  clave: string;
  texto: string;
  /**
   * Segunda línea, resaltada. Con ella el item NO se corta con puntos
   * suspensivos: es para cuando hay que leer entero lo que la acción va a
   * dejar escrito (una descripción y cómo quedaría).
   */
  subtexto?: string;
  /** Llevar la grilla hasta esa fila. */
  onIr?: () => void;
  /** Acción principal sobre ese item puntual (ej. revisar un par). */
  onRevisar?: () => void;
  revisarEtiqueta?: string;
  /** Descartar ese item sin hacer nada. */
  onDescartar?: () => void;
  descartarEtiqueta?: string;
}

export interface TemaRevision {
  id: string;
  titulo: string;
  detalle: string;
  /** Acción que resuelve el tema entero (ej. generar todas las descripciones). */
  accion?: { etiqueta: string; onClick: () => void };
  items?: ItemTema[];
  /**
   * Un tema que no se resuelve con un botón sino contestando algo (elegir la
   * familia de una mecánica nueva) trae su propia pieza. Va acá adentro y no en
   * un modal aparte: la gracia de esta barra es que haya UNA sola puerta.
   */
  panel?: ReactNode;
}

interface Props {
  temas: TemaRevision[];
  /**
   * Prefijo i18n para los textos de la barra (barra/paso/anterior/siguiente/
   * cerrar/sinTemas) — por default los de Lucía. Otro llamador que use este
   * mismo patrón "de a uno, con Siguiente" para algo que NO es una sugerencia
   * de IA (ej. la revisión de reglas de un lote de cenefas) pasa el suyo acá
   * para no atribuirle a Lucía un hallazgo que no generó.
   */
  i18nPrefix?: string;
  /** Ícono de la barra colapsada — por default el sparkle de IA. */
  icon?: LucideIcon;
  /**
   * "neutral" (default): la sugerencia tranquila de Lucía, colapsada, se
   * abre si a la persona le interesa. "alerta": algo que puede arruinar el
   * cartel si nadie lo mira -- arranca ABIERTA y con más peso visual, para
   * que no compita en silencio contra el resto de la pantalla y se pierda.
   */
  tono?: "neutral" | "alerta";
}

const ESTILOS_TONO = {
  neutral: {
    barra: "card overflow-hidden border-l-4 border-l-brand-400",
    icono: "text-brand-500",
    titulo: "text-sm font-semibold text-slate-800 dark:text-slate-100",
  },
  alerta: {
    barra: "overflow-hidden rounded-xl border-2 border-amber-400 dark:border-amber-600 bg-amber-50 dark:bg-amber-950/30 shadow-sm",
    icono: "text-amber-600 dark:text-amber-400",
    titulo: "text-sm font-bold text-amber-800 dark:text-amber-300",
  },
} as const;

export default function RevisionConLucia({
  temas, i18nPrefix = "convertidor.lucia", icon: Icon = Sparkles, tono = "neutral",
}: Props) {
  const { t } = useTranslation();
  const [abierto, setAbierto] = useState(tono === "alerta");
  const [paso, setPaso] = useState(0);
  const estilo = ESTILOS_TONO[tono];

  // Los temas se recalculan con cada cambio de la grilla: si el que estabas
  // mirando se resolvió y desapareció, el paso guardado queda apuntando al
  // vacío. Se acota al LEERLO en vez de resincronizarlo con un efecto -- así no
  // hay un render intermedio con el índice fuera de rango.
  const total = temas.length;
  const pasoActual = Math.min(paso, Math.max(0, total - 1));
  const actual = temas[pasoActual];
  const resumen = useMemo(
    () => temas.map((x) => x.titulo).join(" · "),
    [temas],
  );

  if (total === 0) {
    return (
      <div className="card px-4 py-2.5 flex items-center gap-2 border-l-4 border-l-emerald-400">
        <Check size={14} className="text-emerald-500 shrink-0" />
        <p className="text-xs text-slate-600 dark:text-slate-300">
          {t(`${i18nPrefix}.sinTemas`)}
        </p>
      </div>
    );
  }

  return (
    <div className={estilo.barra}>
      <button
        type="button"
        onClick={() => setAbierto((v) => !v)}
        className="w-full flex items-center gap-2.5 px-4 py-2.5 text-left hover:bg-black/[0.03] dark:hover:bg-white/[0.03] transition-colors"
      >
        {tono === "alerta" ? (
          <span className="relative shrink-0 w-7 h-7 rounded-full bg-amber-400/20 flex items-center justify-center">
            <span className="absolute inset-0 rounded-full bg-amber-400/40 animate-ping" />
            <Icon size={15} className={`relative ${estilo.icono}`} />
          </span>
        ) : (
          <Icon size={15} className={`${estilo.icono} shrink-0`} />
        )}
        {/* min-w-0 y no shrink-0: en una columna angosta (el paso de vista
            previa del lote) el título baja de renglón en vez de cortarse
            contra el borde; el resumen de al lado es el que cede. */}
        <span className={`${estilo.titulo} min-w-0`}>
          {t(`${i18nPrefix}.barra`, { count: total })}
        </span>
        <span className="text-xs text-slate-400 truncate flex-1 min-w-0">{resumen}</span>
        <ChevronRight
          size={15}
          className={`text-slate-400 shrink-0 transition-transform ${abierto ? "rotate-90" : ""}`}
        />
      </button>

      {abierto && actual && (
        <div className="border-t border-slate-100 dark:border-slate-800 px-4 py-3 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                {actual.titulo}
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{actual.detalle}</p>
            </div>
            <span className="text-[11px] text-slate-400 shrink-0 tabular-nums">
              {t(`${i18nPrefix}.paso`, { actual: pasoActual + 1, total })}
            </span>
          </div>

          {actual.accion && (
            <button
              type="button"
              onClick={actual.accion.onClick}
              className="btn-secondary text-xs flex items-center gap-1.5"
            >
              <Sparkles size={13} /> {actual.accion.etiqueta}
            </button>
          )}

          {actual.panel && <div className="mt-2">{actual.panel}</div>}

          {actual.items && actual.items.length > 0 && (
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {actual.items.map((it) => (
                <div
                  key={it.clave}
                  className="flex items-center justify-between gap-3 flex-wrap text-xs bg-slate-50 dark:bg-slate-800/60 rounded-lg px-3 py-2"
                >
                  <button
                    type="button"
                    onClick={it.onIr}
                    disabled={!it.onIr}
                    className={`min-w-0 text-left text-slate-600 dark:text-slate-300 ${
                      it.subtexto ? "flex-1 basis-72" : "truncate"
                    } ${
                      it.onIr ? "hover:text-brand-600 dark:hover:text-brand-400 cursor-pointer" : "cursor-default"
                    }`}
                    title={it.onIr ? t("convertidor.unmatchedNavGo") : undefined}
                  >
                    {it.subtexto ? (
                      <>
                        <span className="block break-words">{it.texto}</span>
                        <span className="mt-0.5 block break-words font-semibold text-slate-900 dark:text-slate-100">
                          {it.subtexto}
                        </span>
                      </>
                    ) : it.texto}
                  </button>
                  <div className="flex items-center gap-2 shrink-0">
                    {it.onRevisar && (
                      <button type="button" onClick={it.onRevisar} className="btn-secondary text-[11px] py-1">
                        {it.revisarEtiqueta ?? t("convertidor.merge.review")}
                      </button>
                    )}
                    {/* Con borde y texto oscuro: descartar también es una decisión
                        (en el aviso de marca es "Está bien así") y en gris claro
                        de 11 px no se leía con la luz de la oficina. */}
                    {it.onDescartar && (
                      <button
                        type="button"
                        onClick={it.onDescartar}
                        className="btn-ghost border border-slate-300 py-1 text-[11px] font-medium text-slate-700 dark:border-slate-600 dark:text-slate-200"
                      >
                        {it.descartarEtiqueta ?? t("convertidor.merge.notSameProduct")}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="flex items-center justify-between gap-2 pt-1">
            <button
              type="button"
              onClick={() => setPaso(Math.max(0, pasoActual - 1))}
              disabled={pasoActual === 0}
              className="btn-ghost text-xs flex items-center gap-1 disabled:opacity-30"
            >
              <ChevronLeft size={13} /> {t(`${i18nPrefix}.anterior`)}
            </button>
            {pasoActual < total - 1 ? (
              <button
                type="button"
                onClick={() => setPaso(pasoActual + 1)}
                className="btn-primary text-xs flex items-center gap-1"
              >
                {t(`${i18nPrefix}.siguiente`)} <ChevronRight size={13} />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setAbierto(false)}
                className="btn-secondary text-xs flex items-center gap-1"
              >
                <X size={13} /> {t(`${i18nPrefix}.cerrar`)}
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
