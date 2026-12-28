"use client";
// Buscar a un cliente VIP por su documento (pedido de Fidelidad, 22/12/2026, punto 4: «un filtro global por número de
// documento que permita consultar toda la información de un cliente individual… qué categorías o productos dejó de
// comprar»). Va en la fila del filtro general. Un grupo de un solo cliente no da montos en el informe (menos de 10), así
// que el documento abre la ficha de ese cliente: todo lo suyo mes a mes y lo que dejó de comprar.
//
// El documento viaja en el cuerpo del pedido (nunca en la URL ni en el historial), el servidor lo pasa a HMAC y no lo
// devuelve. El campo se vacía al encontrarlo. Los errores, por su código y en el idioma de la pantalla.
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Loader2, Search } from "lucide-react";
import { clientesVipApi } from "@/lib/api";

const K = "clientesVip.documento";

/** El texto del error de la búsqueda, por el código que contestó el servidor. Pura. */
export function errorDelDocumento(status: number | undefined): string {
  if (status === 404) return `${K}.noEsta`
  if (status === 422) return `${K}.noSeLee`
  if (status === 409) return `${K}.sinClave`
  if (status === 403) return `${K}.sinPermiso`
  if (status === 429) return `${K}.muchas`
  return `${K}.error`
}

export default function BuscarPorDocumento({ onEncontrado, id = "vip-documento" }: {
  onEncontrado: (idCliente: number) => void
  id?: string
}) {
  const { t } = useTranslation();
  const [documento, setDocumento] = useState("");
  const [buscando, setBuscando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Más de un cliente con ese documento (una cédula vieja «ambigua»): se elige, nunca se abre uno solo sin avisar.
  const [varios, setVarios] = useState<number[] | null>(null);

  async function buscar(e: FormEvent) {
    e.preventDefault();
    const d = documento.trim();
    if (!d || buscando) return;
    setBuscando(true);
    setError(null);
    setVarios(null);
    try {
      const { data } = await clientesVipApi.porDocumento(d);
      setDocumento("");
      if (data.otros?.length) setVarios([data.id_cliente, ...data.otros]);
      else onEncontrado(data.id_cliente);
    } catch (err) {
      setError(t(errorDelDocumento((err as { response?: { status?: number } }).response?.status)));
    } finally {
      setBuscando(false);
    }
  }

  return (
    <form onSubmit={buscar} role="search" aria-label={t(`${K}.etiqueta`)} className="col-span-2 min-w-0 sm:col-auto">
      <div className="flex min-w-0 items-center gap-2">
        <label htmlFor={id} className="sr-only">{t(`${K}.etiqueta`)}</label>
        <input id={id} type="text" autoComplete="off" spellCheck={false} maxLength={40} value={documento}
               onChange={(e) => { setDocumento(e.target.value); setError(null); setVarios(null); }} placeholder={t(`${K}.placeholder`)}
               aria-invalid={!!error} aria-describedby={error ? `${id}-error` : `${id}-ayuda`}
               className="min-h-[44px] w-full min-w-0 rounded-md border border-slate-200 bg-transparent px-2 py-1.5 text-sm dark:border-slate-700 sm:min-h-[36px] sm:w-44" />
        <button type="submit" disabled={!documento.trim() || buscando}
                className="inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-md border border-slate-200 px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 sm:min-h-[36px]">
          {buscando ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Search size={14} aria-hidden />}
          {t(`${K}.ver`)}
        </button>
      </div>
      {error
        ? <p id={`${id}-error`} role="alert" className="mt-1 text-xs text-red-700 dark:text-red-400">{error}</p>
        : <p id={`${id}-ayuda`} className="sr-only">{t(`${K}.ayuda`)}</p>}
      {varios && (
        <div role="status" className="mt-1 text-xs text-slate-700 dark:text-slate-200">
          <p>{t(`${K}.varios`, { n: varios.length })}</p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {varios.map((c) => (
              <button key={c} type="button" onClick={() => { setVarios(null); onEncontrado(c); }}
                      className="min-h-[36px] rounded-md border border-slate-300 px-2 tabular-nums hover:bg-slate-50 dark:border-slate-600 dark:hover:bg-slate-800">
                {t(`${K}.cliente`, { n: c })}
              </button>
            ))}
          </div>
        </div>
      )}
    </form>
  );
}
