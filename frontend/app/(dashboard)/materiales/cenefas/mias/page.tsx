"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ChevronLeft, Clock, Download, FileSpreadsheet, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { cenefasV2Api } from "@/lib/api";
import { usePermissionGuard } from "@/hooks/usePermissionGuard";
import { agruparMias, horasRestantes, type GrupoDeMias } from "@/lib/cenefas/mias";
import type { CenefaMia } from "@/types/cenefas";

// «Volver a bajar las de antes» (H-201). El archivo de cada cenefa queda
// guardado 24 horas, pero si se cerraba la pestaña de la revisión no había
// cómo volver a encontrarlo. Acá están las mías de ese día, con un botón para
// bajarlas: un lote entero en un ZIP, una suelta en su archivo.

const VOLVER = "/materiales/cenefas";

const LOCALES: Record<string, string> = { es: "es-UY", en: "en-GB", pt: "pt-BR" };

export default function CenefasMiasPage() {
  const { allowed, checked } = usePermissionGuard({ permission: "cenefas.view", redirectTo: VOLVER });
  const { t, i18n } = useTranslation();
  const [mias, setMias] = useState<CenefaMia[] | null>(null);
  const [fallo, setFallo] = useState(false);
  const [bajando, setBajando] = useState<string | null>(null);
  const dlRef = useRef<HTMLAnchorElement>(null);

  useEffect(() => {
    if (!allowed) return;
    let vivo = true;
    cenefasV2Api
      .listMias()
      .then(({ data }) => { if (vivo) setMias(data); })
      .catch(() => { if (vivo) setFallo(true); });
    return () => { vivo = false; };
  }, [allowed]);

  const grupos = useMemo(() => agruparMias(mias ?? []), [mias]);
  const ahora = Date.now();

  const fecha = (iso: string) =>
    new Date(iso).toLocaleString(LOCALES[i18n.language] ?? "es-UY", {
      weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    });

  // La misma descarga que la revisión del lote (LotePreviewStep): el blob a
  // un <a download> escondido.
  async function bajar(grupo: GrupoDeMias<CenefaMia>) {
    setBajando(grupo.clave);
    try {
      let url: string;
      let nombre: string;
      if (grupo.loteId) {
        const { data } = await cenefasV2Api.downloadLote(grupo.loteId);
        url = URL.createObjectURL(new Blob([data], { type: "application/zip" }));
        nombre = `cenefas_${grupo.loteId.slice(0, 8)}.zip`;
      } else {
        const { data, headers } = await cenefasV2Api.downloadJob(grupo.cenefas[0].job_id);
        url = URL.createObjectURL(new Blob([data]));
        // El servidor manda el nombre real (plantilla + Excel) en la cabecera.
        const m = String(headers?.["content-disposition"] ?? "").match(/filename="?([^";]+)"?/);
        nombre = m?.[1] ?? "cenefa.pptx";
      }
      if (dlRef.current) {
        dlRef.current.href = url;
        dlRef.current.download = nombre;
        dlRef.current.click();
      }
      URL.revokeObjectURL(url);
    } catch (err: any) {
      // 410: la purga ya borró el archivo (pasaron las 24 horas mientras la
      // pantalla estaba abierta). Se saca de la lista para que no lo vuelva a intentar.
      if (err?.response?.status === 410 || err?.response?.status === 404) {
        toast.error(t("cenefasMias.yaNoEsta"));
        const fuera = new Set(grupo.cenefas.map((c) => c.job_id));
        setMias((prev) => (prev ?? []).filter((c) => !fuera.has(c.job_id)));
      } else {
        toast.error(t("cenefasMias.errorAlBajar"));
      }
    } finally {
      setBajando(null);
    }
  }

  if (!checked || !allowed) return null;

  return (
    <div className="p-4 sm:p-6 space-y-5 max-w-2xl mx-auto">
      <a ref={dlRef} className="hidden" />

      <div className="flex items-center gap-3">
        <Link
          href={VOLVER}
          aria-label={t("cenefasMias.volver")}
          className="p-2 rounded-lg text-slate-500 dark:text-slate-400 hover:text-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
        >
          <ChevronLeft size={18} />
        </Link>
        <div>
          <h1 className="text-lg font-bold text-slate-800 dark:text-slate-100">{t("cenefasMias.titulo")}</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">{t("cenefasMias.subtitulo")}</p>
        </div>
      </div>

      {fallo ? (
        <div className="card p-6 text-sm text-rose-600 dark:text-rose-400" role="alert">
          {t("cenefasMias.error")}
        </div>
      ) : mias === null ? (
        <div className="flex justify-center py-10 text-slate-400">
          <Loader2 size={20} className="animate-spin" />
        </div>
      ) : grupos.length === 0 ? (
        <div className="card p-8 text-center space-y-4">
          <p className="text-sm text-slate-600 dark:text-slate-300">{t("cenefasMias.vacio")}</p>
          <Link
            href={VOLVER}
            className="inline-flex items-center justify-center gap-1.5 min-h-[44px] px-4 rounded-xl text-sm font-semibold text-brand-600 dark:text-brand-400 hover:bg-brand-50 dark:hover:bg-brand-950/30"
          >
            <ChevronLeft size={15} /> {t("cenefasMias.volver")}
          </Link>
        </div>
      ) : (
        <ul className="flex flex-col gap-3">
          {grupos.map((g) => {
            const n = g.cenefas.length;
            return (
              <li key={g.clave} className="card p-4 space-y-3">
                <div className="flex items-center justify-between gap-3 flex-wrap">
                  <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">{fecha(g.completedAt)}</p>
                  <p className="flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
                    <Clock size={12} aria-hidden="true" />
                    {t("cenefasMias.seBorraEn", { n: horasRestantes(g.venceAt, ahora) })}
                  </p>
                </div>

                <ul className="space-y-1.5">
                  {g.cenefas.map((c) => (
                    <li key={c.job_id} className="text-sm text-slate-600 dark:text-slate-300">
                      <span className="font-medium text-slate-700 dark:text-slate-200">
                        {c.plantilla || t("cenefasMias.sinNombre")}
                      </span>
                      {c.excel && (
                        <span className="flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400 min-w-0">
                          <FileSpreadsheet size={12} className="text-emerald-500 shrink-0" aria-hidden="true" />
                          <span className="truncate">{c.excel}</span>
                        </span>
                      )}
                    </li>
                  ))}
                </ul>

                <button
                  type="button"
                  onClick={() => bajar(g)}
                  disabled={bajando !== null}
                  className="btn-primary w-full sm:w-auto min-h-[44px] inline-flex items-center justify-center gap-2 disabled:opacity-60"
                >
                  {bajando === g.clave
                    ? <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                    : <Download size={15} aria-hidden="true" />}
                  {n > 1 ? t("cenefasMias.bajarTodas", { n }) : t("cenefasMias.bajar")}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
