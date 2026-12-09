"use client";
// «Buscar parecido» (Ivan, 09/12/2026), en «Mi surtido»: cuando a una cadena
// le falta un producto del surtido, hasta 6 de esa cadena que sirven igual
// (otra marca u otro envase), con su foto, su precio y lo que sale el kilo o
// el litro. En la lista grande el par tiene que ser el mismo producto; el
// surtido es una canasta y vale un equivalente.
//
// El que se elige entra a la lista «a mano» (pero no a la ficha de cadenas:
// no es el mismo producto) y desde ahí cuenta en «¿Dónde conviene comprar
// esta lista?», por kilo o por litro si el envase es otro. Se saca con el
// tachito de su tarjeta, como cualquier otro. El servidor:
// POST /relacionados/{id}/parecidos (backend/app/services/parecidos.py).
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, Check, ExternalLink, Loader2, Search, X } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { relacionadosApi, type ParecidosResponse } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import { porMedidaDeOpcion, textoPorMedida } from "@/lib/precios/canasta";
import { CADENA_CONFIG, CadenaBadge } from "@/components/precios/cadenaConfig";
import FotoCadena from "@/components/precios/FotoCadena";

type Opcion = ParecidosResponse["opciones"][number];

export default function BuscarParecido({ listaId, relacion, tienda, onGuardado, onClose }: {
  listaId: number;
  /** El producto de Tienda que le falta a la cadena. */
  relacion: { id: number; ti_sku: string; ti_nombre: string };
  tienda: string;
  /** Después de guardar: volver a pedir la lista (el panel la vuelve a sumar). */
  onGuardado: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const cadena = CADENA_CONFIG[tienda]?.label ?? tienda;
  const [res, setRes] = useState<ParecidosResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [intento, setIntento] = useState(0);
  const [guardando, setGuardando] = useState<string | null>(null);

  useEffect(() => {
    let vivo = true;
    relacionadosApi.parecidos(relacion.id, tienda)
      .then(({ data }) => { if (vivo) setRes(data); })
      .catch((e) => { if (vivo) setError(extractErrorDetail(e, t("precios.relacionados.parecido.error", { cadena }))); });
    return () => { vivo = false; };
  }, [relacion.id, tienda, intento, cadena, t]);

  useEffect(() => {
    const alApretar = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", alApretar);
    return () => window.removeEventListener("keydown", alApretar);
  }, [onClose]);

  function reintentar() {
    setError(null);
    setRes(null);
    setIntento((n) => n + 1);
  }

  async function elegir(o: Opcion) {
    const clave = o.sku ?? o.nombre;
    setGuardando(clave);
    try {
      await relacionadosApi.guardar({
        ti_sku: relacion.ti_sku, watchlist_id: listaId, parecido: true,
        productos: [{ ...o, como: "a_mano", imagen: o.imagen ?? null }],
      });
      toast.success(t("precios.relacionados.parecido.guardado", { nombre: o.nombre, cadena }));
      onGuardado();
      onClose();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.parecido.errorGuardar")));
    } finally {
      setGuardando(null);
    }
  }

  return createPortal(
    <div className="fixed inset-0 z-[80] bg-black/50 flex items-center justify-center p-2 sm:p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="parecido-titulo"
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-2xl max-h-[92vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="min-w-0">
            <p id="parecido-titulo" className="text-sm font-semibold text-slate-800 dark:text-slate-100 flex items-center gap-1.5 flex-wrap">
              <Search size={15} className="text-brand-500" aria-hidden />
              {t("precios.relacionados.parecido.titulo")} <CadenaBadge tienda={tienda} />
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
              {t("precios.relacionados.parecido.ayuda", { producto: relacion.ti_nombre, cadena })}
            </p>
            {res?.termino && (
              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                {t("precios.relacionados.parecido.buscadoCon", { termino: res.termino })}
              </p>
            )}
          </div>
          <button onClick={onClose} aria-label={t("common.close")} className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 shrink-0">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {error ? (
            <div role="alert" className="flex items-start gap-2 flex-wrap text-sm text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 rounded-xl px-3 py-2.5">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden /> {error}
              <button type="button" onClick={reintentar} className="font-semibold underline underline-offset-2">
                {t("precios.relacionados.parecido.reintentar")}
              </button>
            </div>
          ) : !res ? (
            <p role="status" className="flex items-center justify-center gap-2 py-8 text-sm text-slate-600 dark:text-slate-300">
              <Loader2 size={16} className="animate-spin" /> {t("precios.relacionados.parecido.buscando", { cadena })}
            </p>
          ) : res.opciones.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-600 dark:text-slate-300">{t("precios.relacionados.parecido.ninguno", { cadena })}</p>
          ) : (
            <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {res.opciones.map((o) => {
                const clave = o.sku ?? o.nombre;
                const medida = porMedidaDeOpcion(relacion.ti_nombre, o.nombre, o.tienda, o.precio, o.moneda);
                return (
                  <li key={clave} className="rounded-xl border border-slate-200 dark:border-slate-800 p-2.5 flex gap-2.5 min-w-0">
                    <FotoCadena src={o.imagen} alt={o.nombre} className="w-20 h-20" />
                    <div className="min-w-0 flex-1 flex flex-col gap-1">
                      <a
                        href={/^https?:\/\//i.test(o.url ?? "") ? o.url : undefined}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={t("precios.relacionados.parecido.verEnLaCadena")}
                        className="text-xs leading-snug text-slate-800 dark:text-slate-100 hover:text-brand-600 dark:hover:text-brand-400 line-clamp-2"
                      >
                        {o.nombre} <ExternalLink size={10} className="inline -mt-0.5" aria-hidden />
                      </a>
                      {o.precio === null ? (
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">{t("precios.relacionados.parecido.sinPrecio")}</span>
                      ) : (
                        <span className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(o.precio, o.moneda)}</span>
                      )}
                      {medida && (
                        <span className="text-[11px] font-semibold text-slate-600 dark:text-slate-300">
                          {textoPorMedida(medida, (c, v) => t(c, v))}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => void elegir(o)}
                        disabled={guardando !== null}
                        className="mt-auto self-start inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50"
                      >
                        {guardando === clave ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} aria-hidden />}
                        {t("precios.relacionados.parecido.elegir")}
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}
