import { AlertTriangle } from "lucide-react";

/**
 * «Lo anterior no está disponible ahora»: lo viejo de una tabla está en el
 * Drive del Escuadrón y el Drive no contestó, así que la pantalla muestra lo
 * que hay en la base (backend/app/services/historia.py, 31/12/2026). El texto
 * lo arma el servidor; sin texto no se muestra nada.
 */
export default function AvisoDeHistoria({ texto, className = "" }: { texto?: string | null; className?: string }) {
  if (!texto) return null;
  return (
    <p role="status" className={`flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs leading-snug text-amber-900 dark:bg-amber-950/40 dark:text-amber-200 ${className}`}>
      <AlertTriangle size={14} aria-hidden className="mt-px shrink-0" /> {texto}
    </p>
  );
}

/** El aviso que viene en el encabezado X-Historia-Aviso (las respuestas que son una lista). */
export function avisoDelEncabezado(headers: Record<string, unknown> | undefined): string | null {
  const crudo = headers?.["x-historia-aviso"];
  if (typeof crudo !== "string" || !crudo) return null;
  try {
    return decodeURIComponent(crudo);
  } catch {
    return null;
  }
}
