"use client";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Ban, Loader2, Undo2 } from "lucide-react";
import { facturacionApi, type FacturacionMovimiento } from "@/lib/api";
import { fMoneyExact } from "@/lib/format";
import { MAX_MOTIVO, datosDeLaAnulacion, motivoParaMandar } from "@/lib/finanzas";

// Movimientos cronológicos tipo cuenta de débito, debajo de la torta de
// presupuesto. El signo +/- y el label "Entrada"/"Salida" van siempre
// visibles junto al color -- nunca codificar el tipo solo con color (rojo/
// verde es el par clásico de confusión para daltonismo, ver plan).
//
// Anular (30/12/2026, Ivan): quien administra Finanzas anula un movimiento con
// un motivo. No se borra: queda tachado con «Anulado por X el día Y: motivo»
// y deja de sumar (los totales los recalcula el servidor). Se puede deshacer.
// Un gasto cargado a mano lleva «Sin comprobante».

interface LedgerListProps {
  movimientos: FacturacionMovimiento[];
  total: number;
  onLoadMore?: () => void;
  loadingMore?: boolean;
  /** Quien administra Finanzas (facturacion.manage): ve «Anular» y «Deshacer anulación». */
  puedeAnular?: boolean;
  /** Lo llama con el movimiento como quedó, para que el tablero recalcule los totales. */
  onCambio?: (movimiento: FacturacionMovimiento) => void;
}

export default function LedgerList({ movimientos, total, onLoadMore, loadingMore, puedeAnular, onCambio }: LedgerListProps) {
  const { t } = useTranslation();
  const [anulando, setAnulando] = useState<number | null>(null);
  const [motivo, setMotivo] = useState("");
  const [guardando, setGuardando] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  function abrirAnular(id: number) {
    setAnulando(id);
    setMotivo("");
    setError(null);
  }

  async function anular(m: FacturacionMovimiento) {
    const limpio = motivoParaMandar(motivo);
    if (!limpio) {
      setError(t("facturacion.ledger.motivoFalta"));
      return;
    }
    setGuardando(m.id);
    setError(null);
    try {
      const { data } = await facturacionApi.anularMovimiento(m.id, limpio);
      setAnulando(null);
      toast.success(t("facturacion.ledger.anuladoOk"));
      onCambio?.(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? t("facturacion.upload.error"));
    } finally {
      setGuardando(null);
    }
  }

  async function deshacer(m: FacturacionMovimiento) {
    setGuardando(m.id);
    try {
      const { data } = await facturacionApi.deshacerAnulacion(m.id);
      toast.success(t("facturacion.ledger.deshechoOk"));
      onCambio?.(data);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("facturacion.upload.error"));
    } finally {
      setGuardando(null);
    }
  }

  if (movimientos.length === 0) {
    return (
      <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 text-sm text-slate-400 dark:text-slate-500 text-center py-4">
        {t("facturacion.ledger.empty")}
      </div>
    );
  }

  return (
    <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800">
      <p className="text-xs font-semibold text-slate-500 dark:text-slate-400 mb-2">{t("facturacion.ledger.title")}</p>
      <div className="space-y-1.5 max-h-72 overflow-y-auto">
        {movimientos.map((m) => {
          const esEntrada = m.tipo === "entrada";
          const anulacion = datosDeLaAnulacion(m, t("facturacion.ledger.alguien"));
          const tachado = anulacion ? "line-through" : "";
          return (
            <div key={m.id} className="px-2 py-2 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800/60">
              <div className={`flex items-center gap-3 ${anulacion ? "opacity-60" : ""}`}>
                <span
                  className={`text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded shrink-0 ${
                    anulacion
                      ? "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400"
                      : esEntrada
                        ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400"
                        : "bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400"
                  }`}
                >
                  {anulacion ? t("facturacion.ledger.anulado") : esEntrada ? t("facturacion.entrada") : t("facturacion.salida")}
                </span>
                <div className="min-w-0 flex-1">
                  <p className={`text-sm text-slate-700 dark:text-slate-300 truncate ${tachado}`}>{m.concepto}</p>
                  <p className="text-[11px] text-slate-400 dark:text-slate-500 truncate">
                    {m.proveedor_marca ? `${m.proveedor_marca} · ` : ""}{m.fecha}
                    {m.sin_comprobante && (
                      <span className="font-medium text-amber-700 dark:text-amber-400"> · {t("facturacion.ledger.sinComprobante")}</span>
                    )}
                  </p>
                </div>
                <span
                  className={`text-sm font-semibold shrink-0 ${tachado} ${
                    anulacion
                      ? "text-slate-500 dark:text-slate-400"
                      : esEntrada ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"
                  }`}
                >
                  {esEntrada ? "+" : "−"}{fMoneyExact(m.monto)}
                </span>
              </div>

              {anulacion && (
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                  {t("facturacion.ledger.anuladoPor", anulacion)}
                </p>
              )}

              {puedeAnular && anulando !== m.id && (
                <div className="mt-1 flex justify-end">
                  {anulacion ? (
                    <button
                      type="button"
                      onClick={() => deshacer(m)}
                      disabled={guardando === m.id}
                      className="text-[11px] font-semibold text-brand-600 dark:text-brand-400 hover:underline inline-flex items-center gap-1 disabled:opacity-50"
                    >
                      {guardando === m.id ? <Loader2 size={11} className="animate-spin" /> : <Undo2 size={11} />}
                      {guardando === m.id ? t("facturacion.ledger.deshaciendo") : t("facturacion.ledger.deshacer")}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => abrirAnular(m.id)}
                      className="text-[11px] font-semibold text-slate-500 dark:text-slate-400 hover:text-red-600 dark:hover:text-red-400 inline-flex items-center gap-1"
                    >
                      <Ban size={11} /> {t("facturacion.ledger.anular")}
                    </button>
                  )}
                </div>
              )}

              {puedeAnular && anulando === m.id && (
                <div className="mt-2 space-y-1.5 rounded-lg border border-slate-200 dark:border-slate-700 p-2">
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">{t("facturacion.ledger.explicaAnular")}</p>
                  <input
                    type="text"
                    value={motivo}
                    maxLength={MAX_MOTIVO}
                    autoFocus
                    aria-label={t("facturacion.ledger.motivo")}
                    aria-required="true"
                    placeholder={t("facturacion.ledger.motivoPlaceholder")}
                    onChange={(e) => setMotivo(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") anular(m);
                    }}
                    className="input text-sm w-full"
                  />
                  {error && <p role="alert" className="text-[11px] text-red-600 dark:text-red-400">{error}</p>}
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setAnulando(null)}
                      disabled={guardando === m.id}
                      className="btn-ghost text-xs disabled:opacity-50"
                    >
                      {t("facturacion.ledger.cancelar")}
                    </button>
                    <button
                      type="button"
                      onClick={() => anular(m)}
                      disabled={guardando === m.id}
                      className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white inline-flex items-center gap-1.5 disabled:opacity-50"
                    >
                      {guardando === m.id && <Loader2 size={12} className="animate-spin" />}
                      {guardando === m.id ? t("facturacion.ledger.anulando") : t("facturacion.ledger.confirmarAnular")}
                    </button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      {movimientos.length < total && (
        <button
          onClick={onLoadMore}
          disabled={loadingMore}
          className="mt-3 w-full flex items-center justify-center gap-2 text-xs font-semibold text-brand-600 dark:text-brand-400 hover:text-brand-700 dark:hover:text-brand-300 disabled:opacity-50 py-1.5"
        >
          {loadingMore && <Loader2 size={12} className="animate-spin" />}
          {t("facturacion.ledger.loadMore")}
        </button>
      )}
    </div>
  );
}
