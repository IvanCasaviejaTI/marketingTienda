"use client";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PenLine, Receipt, Upload } from "lucide-react";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import FacturacionDashboard from "@/components/facturacion/FacturacionDashboard";
import FacturaUploadModal from "@/components/facturacion/FacturaUploadModal";
import GastoSinFacturaModal from "@/components/facturacion/GastoSinFacturaModal";
import ValentinaEnFinanzas from "@/components/facturacion/ValentinaEnFinanzas";

export default function FacturacionPage() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const [showUpload, setShowUpload] = useState(false);
  const [showGasto, setShowGasto] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);

  // La ventana va fuera del div con space-y-6 y la animación: el margen de
  // space-y la bajaba 24 px y dejaba una franja blanca arriba (H-066).
  return (
    <>
    <div className="animate-fade-in w-full space-y-6">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-4">
          <div className="w-11 h-11 rounded-2xl bg-amber-500/10 flex items-center justify-center shrink-0">
            <Receipt size={22} className="text-amber-500" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{t("facturacion.title")}</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">{t("facturacion.subtitle")}</p>
          </div>
        </div>
        {hasPermission(user, "facturacion.upload") && (
          <div className="flex items-center gap-2 flex-wrap">
            {/* Un gasto sin factura ni foto (30/12/2026): queda «sin comprobante». */}
            <button onClick={() => setShowGasto(true)} className="btn-ghost flex items-center gap-2 text-sm">
              <PenLine size={15} /> {t("facturacion.gastoButton")}
            </button>
            <button onClick={() => setShowUpload(true)} className="btn-primary flex items-center gap-2 text-sm">
              <Upload size={15} /> {t("facturacion.uploadButton")}
            </button>
          </div>
        )}
      </div>

      <FacturacionDashboard refreshToken={refreshToken} puedeAnular={hasPermission(user, "facturacion.manage")} />

      {hasPermission(user, "ai.finanzas") && <ValentinaEnFinanzas contexto="dashboard" />}
    </div>

    {showUpload && (
      <FacturaUploadModal
        onClose={() => setShowUpload(false)}
        onConfirmed={() => setRefreshToken((v) => v + 1)}
      />
    )}
    {showGasto && (
      <GastoSinFacturaModal
        onClose={() => setShowGasto(false)}
        onGuardado={() => setRefreshToken((v) => v + 1)}
      />
    )}
    </>
  );
}
