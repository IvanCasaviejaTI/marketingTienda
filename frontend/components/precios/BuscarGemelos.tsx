"use client";
// El botón «Buscar gemelos» (productos relacionados, 03/12/2026): está en
// Productos Tienda Inglesa, en Buscar precios y en Listas de monitoreo. Solo
// aparece si la persona tiene Listas de monitoreo (precios.listas): lo que
// encuentra se guarda en una lista relacionada.
import { useState } from "react";
import { Sparkles } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import GemelosModal, { type DestinoGemelos, type Guardado, type OrigenGemelos } from "@/components/precios/GemelosModal";

export default function BuscarGemelos({
  origen, destino, onGuardado, estilo = "chip", compacto = false, className = "",
}: {
  origen: OrigenGemelos;
  destino?: DestinoGemelos;
  onGuardado?: (g: Guardado) => void;
  /** «chip»: el de las filas; «boton»: uno grande (el del detalle de un producto). */
  estilo?: "chip" | "boton";
  /** En el celular, solo el ícono (filas angostas). */
  compacto?: boolean;
  className?: string;
}) {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const [abierto, setAbierto] = useState(false);
  if (!hasPermission(user, "precios.listas")) return null;

  const clases = estilo === "boton"
    ? "btn-ghost flex items-center gap-2 border border-brand-200 dark:border-brand-800 text-brand-600 dark:text-brand-400"
    : "inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full text-slate-500 dark:text-slate-400 hover:bg-brand-50 dark:hover:bg-brand-950/40 hover:text-brand-600 dark:hover:text-brand-400 transition-colors shrink-0";
  return (
    <>
      <button
        type="button"
        onClick={(e) => { e.stopPropagation(); setAbierto(true); }}
        title={t("precios.relacionados.ayuda")}
        aria-label={t("precios.relacionados.boton")}
        className={`${clases} ${className}`}
      >
        <Sparkles size={estilo === "boton" ? 16 : 11} />
        <span className={compacto ? "hidden sm:inline" : undefined}>{t("precios.relacionados.boton")}</span>
      </button>
      {abierto && (
        <GemelosModal origen={origen} destino={destino} onClose={() => setAbierto(false)} onGuardado={onGuardado} />
      )}
    </>
  );
}
