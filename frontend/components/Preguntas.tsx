"use client";
import { useEffect, useId, useRef, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { usePreguntas } from "@/store/preguntas";

/**
 * El «¿seguro?» de la plataforma (ver store/preguntas.ts). En la notebook, una
 * caja en el medio; en el celular, una hoja que sube desde abajo, con botones
 * grandes. El foco arranca en «Volver»: un Enter de más no borra ni confirma
 * nada. Escape o tocar afuera es «Volver». Y el segundo toque de un doble clic
 * no cuenta como respuesta (la pregunta puede salir justo debajo del dedo).
 */
export default function Preguntas() {
  const actual = usePreguntas((s) => s.actual);
  const { t } = useTranslation();
  const idTexto = useId();
  const idDetalle = useId();
  const volverRef = useRef<HTMLButtonElement>(null);
  const siRef = useRef<HTMLButtonElement>(null);

  // Al abrir, el foco a «Volver»; al cerrar, de vuelta a donde estaba.
  useEffect(() => {
    if (!actual) return;
    const antes = document.activeElement as HTMLElement | null;
    volverRef.current?.focus();
    return () => { antes?.focus?.(); };
  }, [actual]);

  if (!actual) return null;
  const { responder } = actual;

  function teclas(e: ReactKeyboardEvent) {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      responder(false);
      return;
    }
    // El foco no se escapa a la pantalla de atrás: va y vuelve entre los dos botones.
    if (e.key === "Tab") {
      e.preventDefault();
      const enVolver = document.activeElement === volverRef.current;
      (enVolver ? siRef : volverRef).current?.focus();
    }
  }

  return (
    <div className="fixed inset-0 z-[200] flex items-end justify-center sm:items-center sm:p-4" onKeyDown={teclas}>
      <div className="velo animate-fade-in" onClick={() => responder(false)} aria-hidden />
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={idTexto}
        aria-describedby={actual.detalle ? idDetalle : undefined}
        className="relative w-full max-w-md animate-sheet-up rounded-t-3xl bg-white px-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-5 shadow-panel dark:bg-slate-900 dark:ring-1 dark:ring-slate-800 sm:animate-scale-in sm:rounded-2xl sm:pb-5"
      >
        <p id={idTexto} className="text-base font-semibold leading-snug text-slate-900 dark:text-slate-100">
          {actual.texto}
        </p>
        {actual.detalle && (
          <p id={idDetalle} className="mt-2 whitespace-pre-line text-sm text-slate-600 dark:text-slate-300">
            {actual.detalle}
          </p>
        )}
        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button
            ref={volverRef}
            type="button"
            onClick={() => responder(false)}
            className="btn-secondary min-h-11 sm:min-h-0"
          >
            {actual.no ?? t("common.volver")}
          </button>
          <button
            ref={siRef}
            type="button"
            onMouseDown={(e) => { if (e.detail > 1) e.preventDefault(); }}
            onClick={(e) => { if (e.detail > 1) return; responder(true); }}
            className={
              actual.peligro
                ? "flex min-h-11 items-center justify-center gap-2 rounded-xl bg-red-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition-all duration-150 hover:bg-red-700 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900 sm:min-h-0"
                : "btn-primary min-h-11 sm:min-h-0"
            }
          >
            {actual.si}
          </button>
        </div>
      </div>
    </div>
  );
}
