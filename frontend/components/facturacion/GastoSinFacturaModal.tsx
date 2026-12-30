"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { AlertTriangle, Loader2, PenLine, X } from "lucide-react";
import { facturacionApi, facturacionCuentasApi, type FacturacionCuenta } from "@/lib/api";
import { useEscapeKey } from "@/hooks/useEscapeKey";
import {
  faltanEnElGasto, gastoParaMandar, gastoVacio, hoyEnMontevideo, montoNoPositivo, type GastoForm,
} from "@/lib/finanzas";

// «Cargar un gasto sin factura» (Ivan, 30/12/2026): un gasto que no tiene
// factura ni foto. Los mismos campos y las mismas validaciones que la revisión
// de una factura (el servidor las repite); siempre es una salida y queda
// marcado «sin comprobante» en la lista de movimientos. Sin Valentina: no hay
// nada que leer, así que no gasta ninguna lectura.

interface GastoSinFacturaModalProps {
  onClose: () => void;
  onGuardado: () => void;
}

// Las monedas en que se guarda (el servidor rechaza cualquier otra, H-187).
const MONEDAS = ["UYU", "USD"] as const;

function Campo({ label, required, children }: { label: string; required?: boolean; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
        {label}
        {/* El asterisco es para la vista; al lector de pantalla se lo dice aria-required en el campo. */}
        {required && <span aria-hidden="true"> *</span>}
      </span>
      {children}
    </label>
  );
}

export default function GastoSinFacturaModal({ onClose, onGuardado }: GastoSinFacturaModalProps) {
  const { t } = useTranslation();
  const [cuentas, setCuentas] = useState<FacturacionCuenta[]>([]);
  const [gasto, setGasto] = useState<GastoForm>(() => gastoVacio(hoyEnMontevideo()));
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    facturacionCuentasApi.listar().then(({ data }) => {
      setCuentas(data);
      // Con una sola cuenta no hay nada que elegir.
      if (data.length === 1) setGasto((g) => (g.cuentaId === null ? { ...g, cuentaId: data[0].id } : g));
    }).catch(() => {});
  }, []);

  useEscapeKey(onClose, !guardando);

  function cambiar(patch: Partial<GastoForm>) {
    setGasto((g) => ({ ...g, ...patch }));
  }

  const faltan = faltanEnElGasto(gasto).map((clave) => t(clave));
  const montoMal = montoNoPositivo(gasto.monto);
  const payload = gastoParaMandar(gasto);

  async function guardar() {
    if (!payload) return;
    setGuardando(true);
    setError(null);
    try {
      await facturacionApi.cargarGasto(payload);
      toast.success(t("facturacion.gasto.guardado"));
      onGuardado();
      onClose();
    } catch (err: any) {
      setError(err?.response?.data?.detail ?? t("facturacion.upload.error"));
      setGuardando(false);
    }
  }

  return (
    // z-[70]: por encima de la mascota de Valentina (z-[60]), como la ventana de subir una factura.
    <div className="fixed inset-0 z-[70] bg-black/50 flex items-center justify-center p-4" onClick={guardando ? undefined : onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="gasto-sin-factura-titulo"
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-lg max-h-[90vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <p id="gasto-sin-factura-titulo" className="text-sm font-semibold flex items-center gap-1.5 text-slate-800 dark:text-slate-100">
            <PenLine size={15} className="text-brand-500" /> {t("facturacion.gasto.title")}
          </p>
          {!guardando && (
            <button onClick={onClose} aria-label={t("facturacion.upload.close")} className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
              <X size={18} />
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          <p className="text-xs text-slate-600 dark:text-slate-300">{t("facturacion.gasto.intro")}</p>

          {cuentas.length === 0 && (
            <div className="flex items-start gap-2 text-xs text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-500/10 rounded-lg px-3 py-2">
              <AlertTriangle size={14} className="shrink-0 mt-0.5" />
              <span>
                {t("facturacion.cuentas.sinCuentas")}{" "}
                <Link href="/facturacion/cuentas" className="underline font-medium">
                  {t("facturacion.cuentas.crearPrimera")}
                </Link>
              </span>
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Campo label={t("facturacion.upload.fieldCuenta")} required>
              <select
                aria-required="true"
                value={gasto.cuentaId ?? ""}
                onChange={(e) => cambiar({ cuentaId: e.target.value ? Number(e.target.value) : null })}
                disabled={cuentas.length === 0}
                className="input text-sm disabled:opacity-50"
              >
                <option value="" disabled>—</option>
                {cuentas.map((c) => (
                  <option key={c.id} value={c.id}>{c.nombre}</option>
                ))}
              </select>
            </Campo>
            <Campo label={t("facturacion.upload.fieldFecha")} required>
              <input type="date" aria-required="true" value={gasto.fecha} onChange={(e) => cambiar({ fecha: e.target.value })} className="input text-sm" />
            </Campo>

            <Campo label={t("facturacion.upload.fieldMonto")} required>
              <input
                type="number" aria-required="true" step="0.01" min="0.01" value={gasto.monto}
                aria-invalid={montoMal ? true : undefined}
                onChange={(e) => cambiar({ monto: e.target.value })}
                className={`input text-sm ${montoMal ? "border-red-500 focus:border-red-500 focus:ring-red-500/30 dark:border-red-500 dark:focus:border-red-500" : ""}`}
              />
            </Campo>
            <Campo label={t("facturacion.upload.fieldMoneda")}>
              <select value={gasto.moneda} onChange={(e) => cambiar({ moneda: e.target.value })} className="input text-sm">
                {MONEDAS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </Campo>

            <div className="col-span-2">
              <Campo label={t("facturacion.upload.fieldProveedor")}>
                <input type="text" maxLength={200} value={gasto.proveedor} onChange={(e) => cambiar({ proveedor: e.target.value })} className="input text-sm" />
              </Campo>
            </div>
            <div className="col-span-2">
              <Campo label={t("facturacion.upload.fieldConcepto")} required>
                <input
                  type="text" aria-required="true" maxLength={300} value={gasto.concepto}
                  onChange={(e) => cambiar({ concepto: e.target.value })}
                  className="input text-sm"
                />
              </Campo>
            </div>
          </div>

          {error && <p role="alert" className="text-sm text-red-600 dark:text-red-400">{error}</p>}
        </div>

        <div className="px-5 py-3 border-t border-slate-100 dark:border-slate-800 flex flex-col gap-2">
          {faltan.length > 0 && !guardando && (
            <p role="status" className="text-xs text-slate-600 dark:text-slate-300 text-right">
              {t("facturacion.upload.faltan", { campos: faltan.join(", ") })}
            </p>
          )}
          {montoMal && !guardando && (
            <p role="status" className="text-xs font-medium text-amber-800 dark:text-amber-300 text-right">
              {t("facturacion.gasto.montoPositivo")}
            </p>
          )}
          <div className="flex gap-2">
            <button onClick={onClose} disabled={guardando} className="btn-ghost flex-1 text-xs disabled:opacity-50">
              {t("facturacion.gasto.cancelar")}
            </button>
            <button
              onClick={guardar}
              disabled={guardando || !payload}
              className="btn-primary flex-1 text-xs flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {guardando && <Loader2 size={13} className="animate-spin" />}
              {guardando ? t("facturacion.gasto.guardando") : t("facturacion.gasto.guardar")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
