"use client";
// Lo que dice la base viva de productos de uno que propone, en una línea chica (02/01/2027; ver
// lib/precios/sugerencias.ts): si está disponible, de dónde salió (una persona o una búsqueda de Valentina, con el
// día) y desde cuándo no cambia el precio. Lo usan «Buscar gemelos» y «Buscar pares».
import { useTranslation } from "react-i18next";
import { diaCompleto, origen, type SugerenciaDeLaBase } from "@/lib/precios/sugerencias";

export default function DatosDeLaBase({ s }: { s: SugerenciaDeLaBase }) {
  const { t } = useTranslation();
  const de = origen(s);
  const desde = diaCompleto(s.precio_sin_cambios_desde);
  return (
    <span className="flex items-center gap-x-1.5 gap-y-0.5 flex-wrap text-[10.5px] text-slate-500 dark:text-slate-400">
      {s.disponible === "si" && (
        <span className="font-semibold px-1.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400">
          {t("precios.relacionados.base.disponible")}
        </span>
      )}
      {s.disponible === "no" && (
        <span className="font-semibold px-1.5 py-0.5 rounded-full bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-400">
          {t("precios.relacionados.base.sinStock")}
        </span>
      )}
      <span
        className={s.quien === "persona" ? "font-medium text-emerald-700 dark:text-emerald-400" : undefined}
        title={s.por_que ?? undefined}
      >
        {t(de.clave, { fecha: de.fecha })}
      </span>
      {desde && <span>{t("precios.relacionados.base.sinCambiosDesde", { fecha: desde })}</span>}
    </span>
  );
}
