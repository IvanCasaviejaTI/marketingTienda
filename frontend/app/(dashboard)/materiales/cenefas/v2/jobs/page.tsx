"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useTranslation } from "react-i18next";
import { cenefasV2Api } from "@/lib/api";
import { useSuperuserGuard } from "@/hooks/useSuperuserGuard";
import type { CenefaJob, CenefaJobIssue } from "@/types/cenefas";
import {
  ChevronLeft, Download, Loader2, CheckCircle2,
  AlertCircle, Clock, RefreshCw, X, AlertTriangle, PlayCircle,
} from "lucide-react";
import { toast } from "sonner";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import LuciaEnCenefas from "@/components/cenefas/LuciaEnCenefas";
import { hasPermission } from "@/lib/permissions";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { dondeRetomar, motivoDelHistorial } from "@/lib/cenefas/corrida";

const STATUS_CONFIG = {
  pending: { label: "En espera",   color: "text-slate-400",   bg: "bg-slate-100",   icon: <Clock      size={12} /> },
  running: { label: "Generando…",  color: "text-blue-600",    bg: "bg-blue-50",     icon: <Loader2    size={12} className="animate-spin" /> },
  preview: { label: "Esperando confirmación", color: "text-amber-700", bg: "bg-amber-50", icon: <Clock size={12} /> },
  done:    { label: "Listo",       color: "text-emerald-600", bg: "bg-emerald-50",  icon: <CheckCircle2 size={12} /> },
  error:   { label: "Error",       color: "text-red-600",     bg: "bg-red-50",      icon: <AlertCircle size={12} /> },
};

const FORMAT_LABELS: Record<string, string> = {
  a4:      "A4",
  a3:      "A3",
  "3xa4":  "3×A4",
  pinchos: "Pinchos",
};

const ISSUE_TYPE_LABELS: Record<string, string> = {
  missing_price:       "Precio faltante",
  invalid_price:       "Precio inválido",
  empty_description:   "Descripción vacía",
  description_too_long:"Descripción muy larga",
  description_long:    "Descripción larga",
  combo_missing_price: "Combo sin precio",
  pbanco_without_banco:"Precio banco sin banco",
};

export default function JobsPage() {
  const allowed = useSuperuserGuard();
  // Lucía (16/12/2026: «el asistente de cada uno debe ser el que tiene la tarea»), con ai.cenefas.
  const { user } = useCurrentUser();
  const [jobs,     setJobs]     = useState<CenefaJob[]>([]);
  const [loading,  setLoading]  = useState(true);
  const [downloading, setDownloading] = useState<string | null>(null);
  const [detailJob,   setDetailJob]   = useState<CenefaJob | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const dlRef   = useRef<HTMLAnchorElement>(null);
  const { t } = useTranslation();

  useEffect(() => {
    loadJobs();
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  useEffect(() => {
    const active = jobs.some((j) => j.status === "pending" || j.status === "running");
    if (active && !pollRef.current) {
      pollRef.current = setInterval(loadJobs, 3000);
    } else if (!active && pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, [jobs]);

  async function loadJobs() {
    try {
      const { data } = await cenefasV2Api.listJobs();
      setJobs(data);
    } catch {
      // silencioso
    } finally {
      setLoading(false);
    }
  }

  async function handleDownload(job: CenefaJob) {
    setDownloading(job.id);
    try {
      const { data, headers } = await cenefasV2Api.downloadJob(job.id);
      const url = URL.createObjectURL(new Blob([data]));
      // El servidor manda el nombre real (plantilla y Excel), como en la revisión del lote.
      const cd = String(headers?.["content-disposition"] ?? "");
      const nombre = cd.match(/filename="?([^";]+)"?/)?.[1];
      if (dlRef.current) {
        dlRef.current.href = url;
        dlRef.current.download = nombre ?? `cenefas_${job.format}_${job.id.slice(0, 8)}.pptx`;
        dlRef.current.click();
      }
      URL.revokeObjectURL(url);
    } catch {
      // Decía «7 días»: desde el 26/11/2026 el archivo de toda corrida se borra a las 24 horas.
      toast.error("El archivo ya no está disponible: se borra a las 24 horas de generado");
    } finally {
      setDownloading(null);
    }
  }

  async function handleOpenDetail(job: CenefaJob) {
    // Si ya tenemos los errores cargados, mostramos directo
    if (job.errors !== undefined || job.warnings !== undefined) {
      setDetailJob(job);
      return;
    }
    setLoadingDetail(true);
    try {
      const { data } = await cenefasV2Api.getJob(job.id);
      // Actualizar en la lista local para no re-fetchear
      setJobs((prev) => prev.map((j) => j.id === data.id ? { ...j, ...data } : j));
      setDetailJob({ ...job, ...data });
    } catch {
      toast.error("No se pudo cargar el detalle");
    } finally {
      setLoadingDetail(false);
    }
  }

  function fDate(iso: string) {
    try { return format(parseISO(iso), "dd MMM yyyy HH:mm", { locale: es }); }
    catch { return iso; }
  }

  if (!allowed) return null;

  return (
    <div className="max-w-4xl mx-auto space-y-6">

      {/* Modal de detalle de errores */}
      {detailJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
              <div>
                <p className="font-semibold text-slate-800 dark:text-slate-200 text-sm">
                  Detalle de issues · {fDate(detailJob.created_at)}
                </p>
                <p className="text-xs text-slate-400 dark:text-slate-500 mt-0.5">
                  {FORMAT_LABELS[detailJob.format] ?? detailJob.format.toUpperCase()} · {detailJob.row_count} filas
                </p>
              </div>
              <button onClick={() => setDetailJob(null)} className="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
                <X size={16} />
              </button>
            </div>

            <div className="overflow-y-auto flex-1 p-5 space-y-4">
              {/* Errores */}
              {detailJob.errors && detailJob.errors.length > 0 && (
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <AlertCircle size={13} className="text-rose-500" />
                    <p className="text-xs font-semibold text-rose-600 uppercase tracking-wider">
                      Errores ({detailJob.errors.length})
                    </p>
                  </div>
                  <div className="space-y-1.5">
                    {detailJob.errors.map((e, i) => (
                      <IssueRow key={i} issue={e} variant="error" />
                    ))}
                  </div>
                </div>
              )}

              {/* Warnings */}
              {detailJob.warnings && detailJob.warnings.length > 0 && (
                <div>
                  <div className="flex items-center gap-2 mb-2">
                    <AlertTriangle size={13} className="text-amber-500" />
                    <p className="text-xs font-semibold text-amber-600 uppercase tracking-wider">
                      Advertencias ({detailJob.warnings.length})
                    </p>
                  </div>
                  <div className="space-y-1.5">
                    {detailJob.warnings.map((w, i) => (
                      <IssueRow key={i} issue={w} variant="warning" />
                    ))}
                  </div>
                </div>
              )}

              {/* Sin issues con detalle */}
              {(!detailJob.errors || detailJob.errors.length === 0) &&
               (!detailJob.warnings || detailJob.warnings.length === 0) && (
                <p className="text-sm text-slate-400 text-center py-8">
                  No hay detalle de errores disponible para esta generación.
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="flex items-center gap-3">
        <a href="/materiales/cenefas/v2/generar"
          aria-label="Volver"
          className="shrink-0 min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 flex items-center justify-center p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors">
          <ChevronLeft size={18} />
        </a>
        <div>
          <h1 className="text-xl font-bold text-slate-800 dark:text-slate-200">Historial de generaciones</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">Últimos 20 trabajos generados · El archivo de cada corrida se borra a las 24 horas: bajalo antes si lo necesitás</p>
        </div>
        <button onClick={loadJobs}
          aria-label="Actualizar"
          className="ml-auto shrink-0 min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 flex items-center justify-center p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
          title="Actualizar">
          <RefreshCw size={15} />
        </button>
      </div>

      <div className="card overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center py-16">
            <Loader2 size={22} className="animate-spin text-slate-300" />
          </div>
        ) : jobs.length === 0 ? (
          <div className="py-16 text-center">
            <Clock size={28} className="mx-auto text-slate-300 mb-3" />
            <p className="text-sm font-medium text-slate-500 dark:text-slate-400">Sin generaciones aún</p>
            <p className="text-xs text-slate-400 dark:text-slate-500 mt-1">
              Cuando generes cenefas desde el editor, aparecerán acá.
            </p>
            <a href="/materiales/cenefas/v2/generar"
              className="inline-flex items-center gap-1.5 mt-4 text-xs text-brand-600 hover:text-brand-700 font-medium">
              Generar ahora →
            </a>
          </div>
        ) : (
          <>
          {/* En el celular, una tarjeta por corrida: la tabla de seis columnas
              no entraba y «Descargar» quedaba fuera de la pantalla (H-138,
              17/12/2026). Mismos datos y mismo botón que la tabla. */}
          <ul className="sm:hidden divide-y divide-slate-100 dark:divide-slate-800">
            {jobs.map((job) => {
              const st     = STATUS_CONFIG[job.status] ?? STATUS_CONFIG.error;
              const active = job.status === "pending" || job.status === "running";
              const hasIssues = job.error_count > 0;
              const motivo = motivoDelHistorial(job);
              const retomar = dondeRetomar(job);
              return (
                <li key={job.id} className="p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs text-slate-500 dark:text-slate-400">{fDate(job.created_at)}</span>
                    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-full ${st.bg} ${st.color}`}>
                      {st.icon} {st.label}
                    </span>
                  </div>
                  <QueCorrida job={job} />
                  {motivo && <p className="text-xs text-rose-600 dark:text-rose-400">{motivo}</p>}
                  <div className="flex items-center gap-4 text-sm text-slate-600 dark:text-slate-400">
                    <span className="font-semibold text-slate-700 dark:text-slate-300">
                      {FORMAT_LABELS[job.format] ?? job.format.toUpperCase()}
                    </span>
                    <span>{job.row_count ?? "—"} filas</span>
                    {hasIssues ? (
                      <button
                        onClick={() => handleOpenDetail(job)}
                        disabled={loadingDetail}
                        className="min-h-[44px] inline-flex items-center gap-1 text-amber-600 font-semibold hover:underline disabled:opacity-50"
                      >
                        {loadingDetail ? <Loader2 size={11} className="animate-spin" /> : <AlertCircle size={11} />}
                        {t("cenefas.historial.problemas")}: {job.error_count}
                      </button>
                    ) : motivo ? null : (
                      <span className="text-slate-500 dark:text-slate-400">{t("cenefas.historial.problemas")}: 0</span>
                    )}
                  </div>
                  {job.status === "done" && (
                    <button
                      onClick={() => handleDownload(job)}
                      disabled={downloading === job.id}
                      className="btn-primary w-full min-h-[44px] disabled:opacity-50"
                    >
                      {downloading === job.id
                        ? <Loader2 size={14} className="animate-spin" />
                        : <Download size={14} />
                      }
                      {t("cenefas.historial.descargar")}
                    </button>
                  )}
                  {retomar && (
                    <Link href={retomar} className="btn-secondary w-full min-h-[44px] justify-center">
                      <PlayCircle size={14} /> Retomar la revisión
                    </Link>
                  )}
                  {active && (
                    <p className="text-xs text-slate-400 dark:text-slate-500">procesando…</p>
                  )}
                </li>
              );
            })}
          </ul>
          <div className="hidden sm:block overflow-x-auto">
          <table className="w-full min-w-[520px]">
            <thead>
              <tr className="border-b border-slate-100 dark:border-slate-800">
                {["Fecha", "Formato", "Estado", "Filas", t("cenefas.historial.problemas"), ""].map((h) => (
                  <th key={h} className="table-th">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => {
                const st     = STATUS_CONFIG[job.status] ?? STATUS_CONFIG.error;
                const active = job.status === "pending" || job.status === "running";
                const hasIssues = job.error_count > 0;
                const motivo = motivoDelHistorial(job);
                const retomar = dondeRetomar(job);
                return (
                  <tr key={job.id} className="table-tr align-top">
                    <td className="table-td text-xs text-slate-500 dark:text-slate-400 max-w-[220px]">
                      {fDate(job.created_at)}
                      <QueCorrida job={job} />
                    </td>
                    <td className="table-td">
                      <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                        {FORMAT_LABELS[job.format] ?? job.format.toUpperCase()}
                      </span>
                    </td>
                    <td className="table-td">
                      <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded-full ${st.bg} ${st.color}`}>
                        {st.icon} {st.label}
                      </span>
                      {/* Por qué falló: antes la fila decía «Error» y «Problemas 0» (H-202). */}
                      {motivo && (
                        <p className="mt-1 max-w-[260px] text-xs text-rose-600 dark:text-rose-400 line-clamp-3" title={motivo}>
                          {motivo}
                        </p>
                      )}
                    </td>
                    <td className="table-td text-sm text-slate-600 dark:text-slate-400">
                      {job.row_count ?? (active ? "—" : "—")}
                    </td>
                    <td className="table-td text-sm">
                      {hasIssues ? (
                        <button
                          onClick={() => handleOpenDetail(job)}
                          disabled={loadingDetail}
                          className="inline-flex items-center gap-1 text-amber-500 font-semibold hover:text-amber-600 hover:underline transition-colors disabled:opacity-50"
                          title="Ver detalle de errores"
                        >
                          {loadingDetail ? <Loader2 size={11} className="animate-spin" /> : <AlertCircle size={11} />}
                          {job.error_count}
                        </button>
                      ) : (
                        <span className="text-slate-400 dark:text-slate-500">{motivo ? "—" : "0"}</span>
                      )}
                    </td>
                    <td className="table-td text-right">
                      {job.status === "done" && (
                        <button
                          onClick={() => handleDownload(job)}
                          disabled={downloading === job.id}
                          className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:text-brand-700 disabled:opacity-50"
                        >
                          {downloading === job.id
                            ? <Loader2 size={12} className="animate-spin" />
                            : <Download size={12} />
                          }
                          {t("cenefas.historial.descargar")}
                        </button>
                      )}
                      {retomar && (
                        <Link
                          href={retomar}
                          className="inline-flex items-center gap-1.5 text-xs font-medium text-brand-600 hover:text-brand-700"
                        >
                          <PlayCircle size={12} /> Retomar
                        </Link>
                      )}
                      {active && (
                        <span className="text-xs text-slate-400 dark:text-slate-500">procesando…</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          </div>
          </>
        )}
      </div>

      <a ref={dlRef} className="hidden" />
      {/* Lucía, la de Cenefas (16/12/2026): con ai.cenefas, el permiso que pide su chat. */}
      {hasPermission(user, "ai.cenefas") && <LuciaEnCenefas contexto="cenefas_v2_jobs" />}
    </div>
  );
}

/** Qué plantilla y qué Excel eran: con eso se reconoce la corrida (H-202). */
function QueCorrida({ job }: { job: CenefaJob }) {
  const partes = [job.template, job.excel].filter(Boolean);
  if (!partes.length) return null;
  return (
    <span className="block mt-0.5 text-[11px] text-slate-400 dark:text-slate-500 truncate" title={partes.join(" · ")}>
      {partes.join(" · ")}
    </span>
  );
}

function IssueRow({ issue, variant }: { issue: CenefaJobIssue; variant: "error" | "warning" }) {
  const isError = variant === "error";
  return (
    <div className={`flex items-start gap-3 px-3 py-2.5 rounded-xl border text-xs ${
      isError
        ? "bg-rose-50 border-rose-100"
        : "bg-amber-50 border-amber-100"
    }`}>
      <span className={`font-semibold shrink-0 ${isError ? "text-rose-500" : "text-amber-500"}`}>
        F{issue.row}
      </span>
      <span className={`shrink-0 font-medium ${isError ? "text-rose-700" : "text-amber-700"}`}>
        {ISSUE_TYPE_LABELS[issue.type] ?? issue.type}
      </span>
      <span className="text-slate-500 dark:text-slate-400 truncate flex-1" title={issue.detail}>
        {issue.product !== `Fila ${issue.row}` && (
          <span className="font-medium text-slate-600 dark:text-slate-400 mr-1">{issue.product} ·</span>
        )}
        {issue.detail}
      </span>
    </div>
  );
}
