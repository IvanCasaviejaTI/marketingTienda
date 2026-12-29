"use client";
import { useMemo, useRef } from "react";
import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { preguntar } from "@/store/preguntas";

export interface MesSel { year: number; month: number }

/**
 * Selector de período de los pedidos de Redexpres (Ivan, 08/10/2026): un select
 * de AÑO arriba y las 12 pastillas Enero..Diciembre sin año, en vez de una
 * pastilla por cada mes-año que existe ("Enero 2026", "Febrero 2026"...), que
 * crecía sin límite. La planilla es la misma todos los meses.
 *
 * H-099 (Ivan, 01/12/2026: «los meses también»): en el celular eran palabras
 * grises de 28 px, sin borde, que no parecían tocables, no marcaban el mes en
 * curso y, en uno sin abrir, tocar no hacía nada ni explicaba. Ahora:
 * - una grilla de 4 por fila en el celular, de 44 px de alto (el dedo);
 * - un mes abierto se ve como botón (borde y letra oscura); el elegido, lleno;
 * - el mes en curso lleva un punto y «este mes» para el lector de pantalla;
 *   desde el 22/12/2026 (H-181) un anillo y «Este mes» escrito abajo del
 *   nombre: el punto de 5 px no se veía, y menos en el celular; desde el
 *   29/12/2026 (H-191) la leyenda de abajo no tiene cara de botón y, mirando
 *   otro año, es un botón de verdad que lleva al mes en curso;
 * - un mes sin abrir se ve apagado, pero se puede tocar: la pantalla dice que
 *   todavía no está abierto (al local) o pregunta si abrirlo (a quien gestiona);
 * - abajo, una línea que explica qué es cada cosa.
 *
 * Abrir un mes no se puede deshacer y les llega un aviso a todos los locales:
 * antes se pregunta (H-009), y si falla no se salta a ese mes.
 */
export default function SelectorMes({
  meses, seleccionado, onSeleccionar, onCrear,
}: {
  meses: MesSel[];
  seleccionado: MesSel | null;
  onSeleccionar: (m: MesSel) => void;
  /** Si viene, un mes inexistente se puede crear con un clic. */
  onCrear?: (m: MesSel) => Promise<void>;
}) {
  const { t } = useTranslation();
  const nombres = t("redexpres.months", { returnObjects: true }) as string[];
  const hoy = new Date();
  const anioActual = hoy.getFullYear();
  const mesActual = hoy.getMonth() + 1;
  const anio = seleccionado?.year ?? anioActual;
  // Un doble clic en un mes sin abrir no tiene que preguntar (ni crear) dos veces.
  const creando = useRef(false);

  const anios = useMemo(() => {
    const existentes = meses.map((m) => m.year);
    const desde = Math.min(2024, ...existentes);
    const hasta = Math.max(anioActual + 2, anio, ...existentes);
    return Array.from({ length: hasta - desde + 1 }, (_, i) => desde + i);
  }, [meses, anio, anioActual]);

  const existe = (y: number, m: number) => meses.some((x) => x.year === y && x.month === m);
  const hayCerrados = Array.from({ length: 12 }, (_, i) => i + 1).some((m) => !existe(anio, m));

  // Al cambiar de año se queda en el mismo mes si existe; si no, en el último que haya.
  function cambiarAnio(y: number) {
    const mes = seleccionado?.month ?? mesActual;
    if (existe(y, mes)) return onSeleccionar({ year: y, month: mes });
    const delAnio = meses.filter((x) => x.year === y);
    if (delAnio.length) return onSeleccionar(delAnio[delAnio.length - 1]);
    onSeleccionar({ year: y, month: mes });
  }

  async function tocar(m: number) {
    const hay = existe(anio, m);
    if (!hay && onCrear) {
      if (creando.current) return;
      creando.current = true;
      try {
        const abrir = await preguntar({
          texto: t("redexpres.abrirMesPregunta", { mes: nombres[m], year: anio }),
          detalle: t("redexpres.abrirMesDetalle"),
          si: t("redexpres.abrirMes"),
        });
        if (!abrir) return;
        await onCrear({ year: anio, month: m });
      } catch {
        return; // el error ya lo avisó quien crea el mes
      } finally {
        creando.current = false;
      }
    }
    // Al local, un mes sin abrir también se elige: la pantalla dice por qué está vacío.
    onSeleccionar({ year: anio, month: m });
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:gap-3">
        <select
          value={anio}
          onChange={(e) => cambiarAnio(Number(e.target.value))}
          aria-label={t("redexpres.anio")}
          className="input w-28 text-base sm:w-24 sm:text-sm"
        >
          {anios.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        <div className="grid flex-1 grid-cols-4 gap-1.5 sm:grid-cols-6 xl:grid-cols-12">
          {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
            const hay = existe(anio, m);
            const activo = seleccionado?.year === anio && seleccionado?.month === m;
            const esteMes = anio === anioActual && m === mesActual;
            return (
              <button
                key={m}
                type="button"
                aria-pressed={activo}
                aria-label={[
                  nombres[m],
                  esteMes ? t("redexpres.esteMes") : null,
                  hay ? null : onCrear ? t("redexpres.crearMesAqui") : t("redexpres.mesNoHabilitado"),
                ].filter(Boolean).join(", ")}
                onClick={() => tocar(m)}
                className={clsx(
                  "relative flex min-h-11 flex-col items-center justify-center rounded-xl border px-2 py-1 text-sm font-semibold leading-tight transition-colors sm:min-h-9 sm:text-xs",
                  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-1 dark:focus-visible:ring-offset-slate-900",
                  activo
                    ? "border-brand-600 bg-brand-600 text-white shadow-sm dark:border-brand-500 dark:bg-brand-500"
                    : hay
                      ? "border-slate-300 bg-white text-slate-800 hover:border-brand-400 hover:bg-brand-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-brand-500 dark:hover:bg-brand-500/10"
                      : onCrear
                        ? "border-dashed border-slate-400 bg-transparent text-slate-500 hover:border-brand-400 hover:text-slate-700 dark:border-slate-600 dark:text-slate-400 dark:hover:text-slate-200"
                        : "border-transparent bg-slate-100 text-slate-500 dark:bg-slate-800/60 dark:text-slate-400",
                  // Con separación del color del fondo de la página (body: slate-50 y
                  // slate-950): elegido, el anillo no se funde con el relleno.
                  esteMes && "ring-2 ring-brand-500 ring-offset-2 ring-offset-slate-50 dark:ring-brand-400 dark:ring-offset-slate-950",
                )}
              >
                {nombres[m]}
                {esteMes && (
                  <span
                    aria-hidden
                    className={clsx(
                      "text-[11px] font-bold",
                      activo ? "text-white" : "text-brand-700 dark:text-brand-200",
                    )}
                  >
                    {t("redexpres.esteMesEtiqueta")}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </div>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
        {anio === anioActual ? (
          // H-191: el cartelito «Este mes» con borde parecía un botón y tocarlo no
          // hacía nada. Ahora es una leyenda: la muestra del anillo y qué quiere decir.
          <span className="inline-flex items-center gap-1.5">
            <span aria-hidden className="inline-block h-3 w-3 rounded-sm ring-2 ring-brand-500 dark:ring-brand-400" />
            {t("redexpres.leyendaEsteMes")}
          </span>
        ) : (
          // Mirando otro año, el mes en curso no está en la grilla (el local que
          // entraba en enero del año que viene no encontraba diciembre): un toque lo trae.
          <button
            type="button"
            onClick={() => onSeleccionar({ year: anioActual, month: mesActual })}
            className="inline-flex min-h-11 items-center font-semibold text-brand-700 underline underline-offset-2 hover:text-brand-800 sm:min-h-0 dark:text-brand-300 dark:hover:text-brand-200"
          >
            {t("redexpres.irAEsteMes", { mes: nombres[mesActual], year: anioActual })}
          </button>
        )}
        {hayCerrados && (
          <span>{onCrear ? t("redexpres.leyendaSinAbrirGestor") : t("redexpres.leyendaSinAbrir")}</span>
        )}
      </p>
    </div>
  );
}
