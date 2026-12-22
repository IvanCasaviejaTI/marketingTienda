"use client";
// Lo que dice una parte que sale del informe del mes cuando el informe no está (22/12/2026). Una sola vez para todas
// las herramientas (antes el mismo texto estaba fijo en español en cuatro páginas) y sin contradecir el aviso de
// arriba: mientras el perfil del mes se arma (409, con filtro) decía «no se pudo armar» justo abajo de «se está
// armando». Qué caso es: lib/clientes-vip/herramientas.ts (faltaElInforme).
import { useVip } from "./ProveedorVip";

export default function SinInforme() {
  const { t, falta } = useVip();
  return <p className="text-sm text-slate-500 dark:text-slate-400">{t(`clientesVip.herramientas.faltaElInforme.${falta}`)}</p>;
}
