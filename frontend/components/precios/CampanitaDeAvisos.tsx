"use client";
// La campanita para prender o apagar los avisos de cambio de precio de una
// lista o de un producto de Tienda en una relacionada (Ivan, 08/12/2026: «no
// quiero que me llegue siempre que se cambia, quiero poder marcar cuál quiero
// notificación y de cuál no quiero»). Es de cada persona: ver
// lib/precios/avisos.ts. Prendida, en el color de la marca; apagada, gris y
// con la campana tachada.
import { Bell, BellOff, Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";

export default function CampanitaDeAvisos({ prendida, onCambiar, ayuda, guardando = false }: {
  prendida: boolean;
  onCambiar: () => void;
  /** Qué pasa ahora y qué hace tocarla (el cartelito al pasar el mouse). */
  ayuda: string;
  guardando?: boolean;
}) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      onClick={onCambiar}
      disabled={guardando}
      aria-pressed={prendida}
      title={ayuda}
      className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-1 rounded-lg transition-colors shrink-0 disabled:opacity-60 ${
        prendida
          ? "bg-brand-600/10 text-brand-700 hover:bg-brand-600/20 dark:text-brand-300"
          : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
      }`}
    >
      {guardando
        ? <Loader2 size={12} className="animate-spin" aria-hidden />
        : prendida ? <Bell size={12} aria-hidden /> : <BellOff size={12} aria-hidden />}
      {t("precios.avisos.boton")}
    </button>
  );
}
