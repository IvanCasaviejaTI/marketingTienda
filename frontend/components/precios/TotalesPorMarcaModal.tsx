"use client";
import { Info, PackageCheck } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useEscapeKey } from "@/hooks/useEscapeKey";
import type { EstadoDelFiltro } from "@/lib/precios/filtroDeValentina";

interface Props {
  conteoPorMarca: Record<string, number>;
  totalReal: number;
  /** Productos distintos: las filas de la lista, como «Todas (N)». */
  filas: number;
  /** Precios (contando cada sucursal) que se muestran sin que Valentina los haya revisado. */
  sinRevisar: number;
  estado: EstadoDelFiltro;
  onContinuar: () => void;
}

export default function TotalesPorMarcaModal({ conteoPorMarca, totalReal, filas, sinRevisar, estado, onContinuar }: Props) {
  const { t } = useTranslation();
  useEscapeKey(onContinuar);

  const marcas = Object.entries(conteoPorMarca).sort((a, b) => b[1] - a[1]);
  // El total mostrado es SIEMPRE la cantidad real de productos que vas a ver
  // al tocar Continuar, nunca la suma de conteoPorMarca -- si Valentina no
  // pudo clasificar algunas tandas (estado parcial), esa suma queda por debajo
  // de la realidad y decir "0 relevantes" con resultados de sobra es peor
  // que no decir nada.
  const total = totalReal;
  // Si una parte no se revisó, no se puede decir que lo que se ve es «lo relevante»
  // (Ivan buscó «aceite de girasol» y le salió soja, 31/12/2026).
  const aviso = estado === "sin_filtrar"
    ? t("precios.valentina.sinFiltro")
    : estado === "parcial" ? t("precios.valentina.falloParcial", { sinRevisar, count: total }) : null;
  // Los dos números, cada uno con su plural («1 producto distinto», «3 precios…»).
  const numeros = {
    productos: t("precios.valentina.productosDistintos", { count: filas }),
    precios: t("precios.valentina.preciosContando", { count: total }),
  };
  const subtitulo = marcas.length === 0
    ? "precios.valentina.modalSubtitleSinMarcas"
    // Con una parte sin revisar, los números por marca son solo de lo revisado.
    : estado === "parcial" ? "precios.valentina.modalSubtitleParcial" : "precios.valentina.modalSubtitle";
  const titulo = estado === "sin_filtrar" ? "precios.valentina.modalTitleSinFiltro"
    : estado === "parcial" ? "precios.valentina.modalTitleSinRevisar" : "precios.valentina.modalTitle";

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onContinuar}>
      <div
        role="dialog"
        aria-modal="true"
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-md max-h-[85vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-1.5 px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <PackageCheck size={15} className="text-brand-500" />
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
            {t(titulo)}
          </p>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-2">
          {/* Primero lo que no se revisó: es lo que cambia cómo leer el resto. */}
          {aviso && (
            <p role="status" className="flex items-start gap-1.5 text-xs text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 rounded-lg px-3 py-2 mb-2">
              <Info size={14} className="shrink-0 mt-px text-slate-500 dark:text-slate-400" aria-hidden="true" />
              <span>{aviso}</span>
            </p>
          )}
          <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">
            {t(subtitulo, numeros)}
          </p>
          {marcas.length === 0 && !aviso && (
            <p className="text-sm text-slate-400 text-center py-4">
              {t("precios.valentina.sinMarcas")}
            </p>
          )}
          {marcas.map(([marca, count]) => (
            <div
              key={marca}
              className="flex items-center justify-between text-sm px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60"
            >
              <span className="text-slate-700 dark:text-slate-200 font-medium">{marca}</span>
              <span className="text-slate-500 dark:text-slate-400 text-xs">{count}</span>
            </div>
          ))}
        </div>

        <div className="px-5 py-3 border-t border-slate-100 dark:border-slate-800">
          <button onClick={onContinuar} className="btn-primary w-full text-xs">
            {t("precios.valentina.continuar")}
          </button>
        </div>
      </div>
    </div>
  );
}
