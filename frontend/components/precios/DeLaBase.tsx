"use client";
/**
 * Buscar precios con la base viva (Ivan, 31/12/2026): lo que ya se conocía se ve enseguida, mientras
 * Valentina busca en las cadenas (LoDeLaBase), y cada producto de la lista dice si es «De la base» o
 * «Nuevo», cuán fresco es su precio, si se puede comprar y desde cuándo no cambia (EtiquetasDeLaBase).
 * Lo que decide qué decir está en lib/precios/deLaBase.ts.
 */
import { Database } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { ProductoVivo } from "@/lib/api";
import { fMoneyByCurrency } from "@/lib/format";
import { disponibilidad, frescuraDelPrecio, sinCambiosDesde } from "@/lib/precios/deLaBase";
import { CadenaBadge } from "@/components/precios/cadenaConfig";

// Lo que se ve del adelanto mientras se busca (el resto, en la lista del final).
const EN_EL_ADELANTO = 8;

/** Las etiquetas de un producto: de dónde viene, cuán fresco es su precio, si está y desde cuándo no cambia. */
export function EtiquetasDeLaBase({ producto, ahora = new Date() }: { producto: ProductoVivo; ahora?: Date }) {
  const { t } = useTranslation();
  if (!producto.origen) return null;
  const frescura = frescuraDelPrecio(producto.precio_visto, ahora);
  const desde = sinCambiosDesde(producto.precio_desde, ahora);
  const disponible = disponibilidad(producto.disponible);
  // Lo que vino en vivo tiene el precio de ahora: solo se dice de lo confirmado («De la base») y de lo que se
  // muestra con el precio guardado (un «Nuevo» que la base ya tenía y no volvió en vivo: «de hace 3 días»).
  const textoFrescura = producto.origen !== "base" && frescura.tipo === "ahora" ? null
    : frescura.tipo === "ahora" ? t("precios.base.precioAhora")
    : frescura.tipo === "hoy" ? t("precios.base.precioHoy")
    : frescura.tipo === "ayer" ? t("precios.base.precioAyer")
    : frescura.tipo === "dias" ? t("precios.base.precioDias", { count: frescura.dias })
    : null;
  return (
    <>
      {producto.origen === "base" ? (
        <span title={t("precios.base.ayudaBase")}
          className="inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300 shrink-0">
          <Database size={9} aria-hidden="true" />
          {t("precios.base.deLaBase")}
        </span>
      ) : (
        <span title={t("precios.base.ayudaNuevo")}
          className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-brand-50 text-brand-700 dark:bg-brand-950/50 dark:text-brand-300 shrink-0">
          {t("precios.base.nuevo")}
        </span>
      )}
      {textoFrescura && <span className="text-[10px] text-slate-500 dark:text-slate-400 shrink-0">{textoFrescura}</span>}
      {disponible === "si" && (
        <span className="text-[10px] font-medium text-emerald-700 dark:text-emerald-400 shrink-0">{t("precios.base.disponible")}</span>
      )}
      {disponible === "no" && (
        <span className="text-[10px] font-medium text-rose-700 dark:text-rose-400 shrink-0">{t("precios.base.sinStock")}</span>
      )}
      {desde && (
        <span className="text-[10px] text-slate-500 dark:text-slate-400 shrink-0">{t("precios.base.sinCambiosDesde", { fecha: desde })}</span>
      )}
    </>
  );
}

/** El adelanto: lo que ya se sabía que sirve para esta búsqueda, mientras Valentina sigue buscando. */
export function LoDeLaBase({ items, alDia }: { items: ProductoVivo[]; alDia: boolean }) {
  const { t } = useTranslation();
  const ahora = new Date();
  const quedan = items.length - EN_EL_ADELANTO;
  return (
    <section aria-live="polite"
      className="w-full max-w-2xl rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-sm overflow-hidden">
      <header className="flex items-center gap-2 px-4 py-2.5 border-b border-slate-100 dark:border-slate-800">
        <Database size={14} className="shrink-0 text-brand-600 dark:text-brand-400" aria-hidden="true" />
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">{t("precios.base.conocidos", { count: items.length })}</p>
      </header>
      <ul className="max-h-64 overflow-y-auto divide-y divide-slate-50 dark:divide-slate-800/50">
        {items.slice(0, EN_EL_ADELANTO).map((p, i) => (
          <li key={p.id_base ?? `${p.tienda}-${i}`} className="flex items-center gap-3 px-4 py-2">
            <div className="flex-1 min-w-0">
              <p className="text-sm text-slate-800 dark:text-slate-200 truncate">{p.nombre ?? "—"}</p>
              <div className="flex items-center flex-wrap gap-x-1.5 gap-y-1 mt-0.5">
                <CadenaBadge tienda={p.tienda} />
                <EtiquetasDeLaBase producto={p} ahora={ahora} />
              </div>
            </div>
            <span className="shrink-0 text-sm font-bold tabular-nums text-slate-900 dark:text-slate-100">
              {p.precio !== null ? fMoneyByCurrency(p.precio, p.moneda) : "—"}
            </span>
          </li>
        ))}
      </ul>
      <p className="px-4 py-2 text-xs text-slate-500 dark:text-slate-400 border-t border-slate-100 dark:border-slate-800">
        {quedan > 0 && <>{t("precios.base.yMas", { count: quedan })} · </>}
        {alDia ? t("precios.base.alDia") : t("precios.base.poniendoAlDia")}
      </p>
    </section>
  );
}
