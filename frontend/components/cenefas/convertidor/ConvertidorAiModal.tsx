"use client";
import { useEffect, useRef, useState } from "react";
import { Check, Loader2, Sparkles, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { convertidorApi, type ConvertidorRow, type DescripcionSugerencia } from "@/lib/api";
import { useEscapeKey } from "@/hooks/useEscapeKey";
import { preciosDeFila } from "@/lib/cenefas/preciosDeFila";
import LuciaTrabajando from "@/components/cenefas/LuciaTrabajando";

interface PrecioOverride {
  precio?: number;
  precioAnterior?: number;
}

interface Props {
  // ya filtradas y ordenadas por el caller: fiambres por kg primero, después
  // el resto de las que faltan descripción
  rows: ConvertidorRow[];
  // `sugerida` es lo que escribió Lucía: si la persona lo cambió antes de
  // aprobar, el backend se lo anota a ella para que aprenda.
  onApprove: (rowId: number, sku: string, descripcion: string, precioOverride?: PrecioOverride, sugerida?: string) => Promise<void>;
  onClose: () => void;
}

type RowState = {
  value: string;
  // Lo que propuso Lucía, tal cual. `value` es lo que la persona va editando.
  sugerida: string;
  // Solo se usan cuando la fila es esFiambreKg — precargados con el
  // precio÷10 de la fila original, editables antes de aprobar. El precio
  // NUNCA se persiste en el catálogo compartido (solo la descripción va por
  // ese PATCH) — esto viaja únicamente al estado local de la grilla.
  precio: string;
  precioAnterior: string;
  status: "pending" | "approving" | "approved" | "error";
  // Se aprobó al menos una vez en esta sesión. Queda en true aunque "Editar"
  // devuelva la fila a "pending": es lo que distingue "todavía no la guardé" de
  // "ya está guardada y la estoy corrigiendo", y sirve para que el botón diga
  // "Guardar cambios" en vez de "Aprobar". Sin esto, corregir una descripción
  // recién aprobada obligaba a salir al Diccionario y volver a cargar el Excel.
  yaAprobado: boolean;
  // Ni el nombre de artículo ni la descripción web traen marca. Va en el
  // listado aparte y no entra en "Aprobar todas": la marca, si la tiene, la
  // pone una persona (Ivan, 15/10/2026: "che, mirá que tenés estos productos
  // que no tienen marca").
  sinMarca: boolean;
};

// Los precios ahora viajan como texto ya formateado y con el decimal en su
// propia columna (ej. "1.234" + ",50"), así que hay que rearmar el número
// antes de dividirlo. Un valor que no sea numérico (el literal de un M x N,
// tipo "2x1") no se toca: no hay precio que dividir ahí.
function precioDividido(entero: string, decimal: string): string {
  const crudo = (entero || "").replace(/\./g, "") + (decimal || "").replace(",", ".");
  const n = parseFloat(crudo);
  if (!Number.isFinite(n) || n <= 0) return "";
  return String(Math.round((n / 10) * 100) / 100);
}

// Mismo umbral que DESCRIPTION_WARN_CHARS en
// backend/app/services/cenefas/validation_engine.py (60) — se recalcula acá
// en vivo mientras el usuario edita la sugerencia, no solo el "too_long"
// estático que vino del backend al momento de generarla.
const DESCRIPTION_WARN_CHARS = 60;
// Mismo tope que _ROWS_MAX_PER_REQUEST en
// backend/app/services/cenefas/convertidor_ai.py — duplicado acá para poder
// trocear el pedido en tandas de este tamaño y pedirlas todas en secuencia
// (ver el efecto de carga más abajo), en vez de que el usuario tenga que
// cerrar y reabrir el modal para las filas que quedan afuera de la primera.
const ROWS_CHUNK_SIZE = 80;
// slowapi limita /descripciones/generar-ia a 30 pedidos por minuto POR IP (ver
// @limiter.limit en cenefas_convertidor.py) -- si una tanda pega 429, se
// espera este piso (o el Retry-After real si vino en la respuesta) antes de
// reintentarla una vez, en vez de darla por perdida de una.
const RATE_LIMIT_RETRY_MS = 60000;

export default function ConvertidorAiModal({ rows, onApprove, onClose }: Props) {
  const { t } = useTranslation();
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<"not_configured" | "generic" | null>(null);
  // `errores` es el POR QUÉ de cada fallo, ya redactado por el backend (una
  // key vencida, un tope de uso, un Excel sin columna de nombre...). Se venía
  // descartando y "completalos a mano" salía sin causa: el 29/09 un tope de
  // uso de la API dejó 448 filas fallidas y hubo que ir a los logs del
  // servidor para saber por qué.
  const [meta, setMeta] = useState<{ failedRowIds: number[]; errores: string[] } | null>(null);
  const [state, setState] = useState<Map<number, RowState>>(new Map());
  // Tandas 2+ (por encima de ROWS_CHUNK_SIZE) se piden solas en segundo
  // plano, sin bloquear la pantalla -- las filas de la primera tanda ya son
  // aprobables mientras el resto sigue cargando.
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreProgress, setLoadMoreProgress] = useState<{ done: number; total: number } | null>(null);
  const [approvingAll, setApprovingAll] = useState(false);
  // Si el usuario cierra el modal a mitad de "Aprobar todas", el for-loop de
  // approveAll sigue corriendo (JS no cancela un await por un unmount) —
  // este flag corta el loop entre iteraciones y evita setState en un
  // componente ya desmontado. Los PATCH que ya salieron antes de cerrar
  // siguen su curso igual (correcto: ya se comprometió a guardarlos).
  const mountedRef = useRef(true);
  useEffect(() => () => { mountedRef.current = false; }, []);

  useEscapeKey(onClose);

  function buildRequestItem(r: ConvertidorRow) {
    return {
      row_id: r.row_id,
      codigo: r.codigo,
      nombreArticulo: r.nombreArticulo,
      descripcionWeb: r.descripcionWeb,
      esFiambreKg: r.esFiambreKg,
      // Sin esto el nombre de gestión llega pelado ("MUZZA NATURALACT") y
      // Lucía escribe la descripción sin gramaje, porque tiene prohibido
      // inventar lo que no está en la fuente.
      unidadVenta: r.unidadVenta ?? "",
    };
  }

  function applySuggestions(chunkRows: ConvertidorRow[], suggestions: DescripcionSugerencia[]) {
    setState((prev) => {
      const next = new Map(prev);
      suggestions.forEach((s) => {
        const row = chunkRows.find((r) => r.row_id === s.row_id);
        next.set(s.row_id, {
          value: s.descripcion,
          sugerida: s.descripcion,
          precio: row?.esFiambreKg ? precioDividido(row.precioOferta, row.decimalPrecioOferta) : "",
          precioAnterior: row?.esFiambreKg ? precioDividido(row.precioRegular, row.decimalPrecioRegular) : "",
          status: "pending",
          yaAprobado: false,
          sinMarca: s.sin_marca ?? false,
        });
      });
      return next;
    });
  }

  // Reintenta una vez ante 429 (esperando el Retry-After real si vino, o el
  // piso de RATE_LIMIT_RETRY_MS) -- cualquier otro error se propaga tal cual
  // para que el caller decida cómo tratarlo (loadError duro en la primera
  // tanda, fail-soft por fila en las siguientes).
  async function requestChunk(chunkRows: ConvertidorRow[], attemptedRetry = false) {
    try {
      const { data } = await convertidorApi.generarDescripcionesIA(chunkRows.map(buildRequestItem));
      // `?? []` por si el backend desplegado todavía no manda el campo.
      return { suggestions: data.suggestions, failedRowIds: data.failed_row_ids, errores: data.errores ?? [] };
    } catch (err: any) {
      if (err?.response?.status === 429 && !attemptedRetry) {
        const retryAfterHeader = err.response.headers?.["retry-after"];
        const waitMs = retryAfterHeader ? Number(retryAfterHeader) * 1000 : RATE_LIMIT_RETRY_MS;
        await new Promise((resolve) => setTimeout(resolve, waitMs));
        if (!mountedRef.current) throw err;
        return requestChunk(chunkRows, true);
      }
      throw err;
    }
  }

  useEffect(() => {
    // Piso mínimo para la pantalla de Lucía trabajando — esto NUNCA
    // corta la animación antes de que la IA real termine (Math.max abajo:
    // si Claude tarda más que el piso, se espera lo que Claude tarde, sin
    // techo). El piso solo entra a jugar cuando la respuesta llega rápido
    // (lotes chicos, 1-3 productos) y evita que la animación se sienta
    // cortada antes de disfrutarla.
    const MIN_LOADING_MS = 6000;
    const start = Date.now();
    const finishInitialLoading = () => {
      const remaining = Math.max(0, MIN_LOADING_MS - (Date.now() - start));
      setTimeout(() => {
        if (mountedRef.current) setLoading(false);
      }, remaining);
    };

    const chunks: ConvertidorRow[][] = [];
    for (let i = 0; i < rows.length; i += ROWS_CHUNK_SIZE) chunks.push(rows.slice(i, i + ROWS_CHUNK_SIZE));
    if (chunks.length === 0) {
      finishInitialLoading();
      return;
    }

    (async () => {
      let first;
      try {
        first = await requestChunk(chunks[0]);
      } catch (err: any) {
        if (mountedRef.current) setLoadError(err?.response?.status === 503 ? "not_configured" : "generic");
        finishInitialLoading();
        return;
      }
      if (!mountedRef.current) return;
      applySuggestions(chunks[0], first.suggestions);
      setMeta({ failedRowIds: first.failedRowIds, errores: first.errores });
      finishInitialLoading();

      // El resto de las tandas (si el archivo trae más de ROWS_CHUNK_SIZE
      // productos sin descripción) se piden solas en secuencia, sin que el
      // usuario tenga que cerrar y reabrir el modal -- las filas de la
      // primera tanda ya se pueden ir aprobando mientras tanto.
      if (chunks.length > 1) {
        setLoadingMore(true);
        for (let i = 1; i < chunks.length; i++) {
          if (!mountedRef.current) return;
          setLoadMoreProgress({ done: i * ROWS_CHUNK_SIZE, total: rows.length });
          let result;
          try {
            result = await requestChunk(chunks[i]);
          } catch {
            result = { suggestions: [] as DescripcionSugerencia[], failedRowIds: chunks[i].map((r) => r.row_id), errores: [] as string[] };
          }
          if (!mountedRef.current) return;
          applySuggestions(chunks[i], result.suggestions);
          setMeta((prev) => {
            // Mismo criterio que _sumar_error en el backend: si las 6 tandas
            // fallan por lo mismo, el motivo se muestra una sola vez.
            const errores = [...(prev?.errores ?? [])];
            for (const e of result.errores) if (!errores.includes(e)) errores.push(e);
            return {
              failedRowIds: [...(prev?.failedRowIds ?? []), ...result.failedRowIds],
              errores,
            };
          });
        }
        if (mountedRef.current) {
          setLoadingMore(false);
          setLoadMoreProgress(null);
        }
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function approveOne(rowId: number, sku: string) {
    const row = state.get(rowId);
    if (!row) return;
    setState((prev) => new Map(prev).set(rowId, { ...row, status: "approving" }));
    const rowData = rows.find((r) => r.row_id === rowId);
    const precioOverride: PrecioOverride | undefined = rowData?.esFiambreKg
      ? {
          precio: row.precio.trim() ? parseFloat(row.precio) : undefined,
          precioAnterior: row.precioAnterior.trim() ? parseFloat(row.precioAnterior) : undefined,
        }
      : undefined;
    try {
      await onApprove(rowId, sku, row.value, precioOverride, row.sugerida);
      if (mountedRef.current) {
        setState((prev) => new Map(prev).set(rowId, { ...row, status: "approved", yaAprobado: true }));
      }
    } catch {
      if (mountedRef.current) setState((prev) => new Map(prev).set(rowId, { ...row, status: "error" }));
    }
  }

  // Vuelve una fila ya aprobada a editable, sin salir del Convertidor. Guardar
  // de nuevo es un upsert por SKU (ver upsert_sku_descripcion), así que la
  // segunda aprobación pisa la primera y no duplica nada.
  function editarDeNuevo(rowId: number) {
    setState((prev) => {
      const row = prev.get(rowId);
      if (!row) return prev;
      return new Map(prev).set(rowId, { ...row, status: "pending" });
    });
  }

  async function approveAll() {
    setApprovingAll(true);
    // Secuencial, no Promise.all: mismo criterio que el flush de guardados
    // pendientes en handleExport de ConvertidorGrid — no golpear el PATCH
    // con N requests concurrentes, y poder mostrar progreso fila por fila.
    for (const row of rows) {
      if (!mountedRef.current) break;
      const s = state.get(row.row_id);
      // "error" también se reintenta acá -- si no, una fila que falló en un
      // intento individual quedaría trabada ahí para siempre salvo que el
      // usuario la reintente fila por fila.
      if (s && !s.sinMarca && (s.status === "pending" || s.status === "error")) await approveOne(row.row_id, row.codigo);
    }
    if (mountedRef.current) setApprovingAll(false);
  }

  const visibleRows = rows.filter((r) => state.has(r.row_id));
  const filasConMarca = visibleRows.filter((r) => !state.get(r.row_id)!.sinMarca);
  const filasSinMarca = visibleRows.filter((r) => state.get(r.row_id)!.sinMarca);

  function renderFila(row: ConvertidorRow) {
    const s = state.get(row.row_id)!;
    // Los dos precios de la fila, para confirmarlos junto con la
    // descripción sin salir del modal (Ivan, 07/10/2026: "en todas las
    // sugerencias ... tenés que traer el precio regular y el precio
    // oferta para confirmar"). Son los de la fila tal como vino: en
    // un fiambre por kg, los campos editables de abajo siguen siendo
    // el precio dividido por 10, aparte de esto.
    const precios = preciosDeFila(row);
    return (
      <div
        key={row.row_id}
        className="flex items-center gap-2 border-b border-slate-100 dark:border-slate-800 pb-2"
      >
        <div className="min-w-0 flex-1">
          <p className="text-[10px] text-slate-400 flex items-center gap-1.5">
            {row.esFiambreKg && (
              <span className="badge badge-yellow text-[9px] px-1.5 py-0 shrink-0">
                {t("convertidor.ai.fiambreKgBadge")}
              </span>
            )}
            {/* Por qué la sugerencia trae un gramaje que el nombre de
                gestión no dice: lo puso la plataforma, no el modelo. */}
            {!row.esFiambreKg && row.unidadVenta && (
              <span className="badge badge-blue text-[9px] px-1.5 py-0 shrink-0">
                {t("convertidor.ai.unidadVentaBadge", {
                  unidad: row.unidadVenta === "kg" ? "Kg" : "100g",
                })}
              </span>
            )}
            <span className="truncate flex-1 min-w-0">{row.codigo} · {row.nombreArticulo}</span>
            {/* Grandes y con contraste, a propósito: están para
                confirmar el precio antes de aprobar, y a 10 px en
                gris claro no se leían (Ivan, 08/10/2026: "bien
                legibles y en todos"). */}
            {(precios.anterior || precios.oferta) && (
              <span className="shrink-0 tabular-nums flex items-baseline gap-2">
                {precios.anterior && (
                  <span
                    title={t("convertidor.ai.precioRegular")}
                    className="text-xs line-through text-slate-400 dark:text-slate-500"
                  >
                    {precios.anterior}
                  </span>
                )}
                {precios.oferta && (
                  <span
                    title={t("convertidor.ai.precioOferta")}
                    className="text-sm font-bold text-slate-800 dark:text-slate-100"
                  >
                    {precios.oferta}
                  </span>
                )}
              </span>
            )}
          </p>
          <input
            value={s.value}
            disabled={s.status === "approved" || s.status === "approving"}
            onChange={(e) => setState((prev) => new Map(prev).set(row.row_id, { ...s, value: e.target.value }))}
            className="input text-xs w-full"
          />
          {row.esFiambreKg && (
            <div className="flex items-center gap-3 mt-1">
              <label className="flex items-center gap-1 text-[10px] text-slate-500 dark:text-slate-400">
                {t("convertidor.columns.precio")}
                <input
                  type="text"
                  inputMode="decimal"
                  value={s.precio}
                  disabled={s.status === "approved" || s.status === "approving"}
                  onChange={(e) => setState((prev) => new Map(prev).set(row.row_id, { ...s, precio: e.target.value }))}
                  className="input text-xs w-20 py-0.5"
                />
              </label>
              <label className="flex items-center gap-1 text-[10px] text-slate-500 dark:text-slate-400">
                {t("convertidor.columns.precioAnterior")}
                <input
                  type="text"
                  inputMode="decimal"
                  value={s.precioAnterior}
                  disabled={s.status === "approved" || s.status === "approving"}
                  onChange={(e) => setState((prev) => new Map(prev).set(row.row_id, { ...s, precioAnterior: e.target.value }))}
                  className="input text-xs w-20 py-0.5"
                />
              </label>
            </div>
          )}
          {s.value.trim().length > DESCRIPTION_WARN_CHARS && (
            <p className="text-[10px] text-amber-600 dark:text-amber-400 mt-0.5">
              {t("convertidor.ai.tooLong")}
            </p>
          )}
          {s.status === "error" && (
            <p className="text-[10px] text-red-600 dark:text-red-400 mt-0.5">
              {t("convertidor.ai.rowError")}
            </p>
          )}
        </div>
        {s.status === "approved" ? (
          // Ya guardada, pero editable en el mismo lugar: sin esto había
          // que salir al Diccionario, corregir, volver y recargar el Excel.
          <div className="flex items-center gap-1.5 shrink-0">
            <Check size={16} className="text-emerald-500" />
            <button
              onClick={() => editarDeNuevo(row.row_id)}
              disabled={approvingAll}
              className="btn-secondary text-xs disabled:opacity-50"
            >
              {t("convertidor.ai.edit")}
            </button>
          </div>
        ) : (
          <button
            onClick={() => approveOne(row.row_id, row.codigo)}
            disabled={s.status === "approving" || approvingAll}
            className={`text-xs shrink-0 disabled:opacity-50 ${
              s.status === "error" ? "btn-secondary border-red-300 text-red-600 dark:text-red-400" : "btn-secondary"
            }`}
          >
            {s.status === "approving" ? (
              <Loader2 size={13} className="animate-spin" />
            ) : s.status === "error" ? (
              t("convertidor.ai.retry")
            ) : s.yaAprobado ? (
              t("convertidor.ai.saveChanges")
            ) : (
              t("convertidor.ai.approve")
            )}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <p className="text-sm font-semibold flex items-center gap-1.5 text-slate-800 dark:text-slate-100">
            <Sparkles size={15} className="text-brand-500" /> {t("convertidor.ai.modalTitle")}
          </p>
          <button onClick={onClose} aria-label={t("common.close")} className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
          {loading && <LuciaTrabajando texto={t("convertidor.ai.loading")} />}

          {loadError === "not_configured" && (
            <p className="text-sm text-amber-600 dark:text-amber-400 text-center py-8">
              {t("convertidor.ai.notConfigured")}
            </p>
          )}
          {loadError === "generic" && (
            <p className="text-sm text-red-600 dark:text-red-400 text-center py-8">
              {t("convertidor.ai.genericError")}
            </p>
          )}

          {!loading && !loadError && loadingMore && loadMoreProgress && (
            <p className="text-xs text-slate-400 flex items-center gap-1.5">
              <Loader2 size={11} className="animate-spin shrink-0" />
              {t("convertidor.ai.loadingMore", { done: loadMoreProgress.done, total: loadMoreProgress.total })}
            </p>
          )}
          {!loading && !loadError && meta && meta.failedRowIds.length > 0 && (
            <div className="space-y-0.5">
              <p className="text-xs text-slate-400">
                {t("convertidor.ai.failedCount", { count: meta.failedRowIds.length })}
              </p>
              {/* El motivo, tal como lo redactó el backend. Sin esto, un tope
                  de uso de la API y un Excel sin columna de nombre se ven
                  idénticos: "completalos a mano". */}
              {meta.errores.map((e) => (
                <p key={e} className="text-xs text-amber-600 dark:text-amber-400">
                  {e}
                </p>
              ))}
            </div>
          )}

          {!loading && !loadError && filasConMarca.map(renderFila)}

          {/* El listado aparte (Ivan, 15/10/2026): lo que no trae marca ni en el
              nombre de artículo ni en la descripción web. Lucía no le pone
              ninguna; la pone una persona si la tiene. */}
          {!loading && !loadError && filasSinMarca.length > 0 && (
            <div className="space-y-3 pt-2">
              <div className="rounded-lg border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 px-3 py-2">
                <p className="text-xs font-semibold text-amber-700 dark:text-amber-400">
                  {t("convertidor.ai.sinMarcaTitle", { count: filasSinMarca.length })}
                </p>
                <p className="text-[11px] text-amber-700 dark:text-amber-400">{t("convertidor.ai.sinMarcaHint")}</p>
              </div>
              {filasSinMarca.map(renderFila)}
            </div>
          )}
        </div>

        {!loading && !loadError && state.size > 0 && (
          <div className="px-5 py-3 border-t border-slate-100 dark:border-slate-800">
            <button
              onClick={approveAll}
              disabled={approvingAll || loadingMore}
              className="btn-primary w-full text-xs disabled:opacity-50"
            >
              {approvingAll
                ? t("convertidor.ai.approving")
                : loadingMore
                ? t("convertidor.ai.loadingMore", { done: loadMoreProgress?.done ?? 0, total: loadMoreProgress?.total ?? 0 })
                : t("convertidor.ai.approveAll")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
