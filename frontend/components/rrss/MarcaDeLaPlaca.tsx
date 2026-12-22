"use client";
// «Está bien» o «Está mal» en cada placa (tarjeta #20). Quien hizo la validación dice lo suyo y, si está
// mal, qué estaba mal. Si no coincide con lo que dijo Ramiro, o si dice qué estaba mal, a él le queda para
// aprender (backend/app/services/rrss/marcas.py). Se puede cambiar: vale la última.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Check, Loader2, X } from "lucide-react";
import { clsx } from "clsx";
import { toast } from "sonner";
import { rrssApi, type RrssImagen, type RrssMarca } from "@/lib/api";
import { hayCambio, limpiar, loQueLeyoRamiro, MAX_QUE_ESTABA_MAL, queLeDeja, tieneReglaDelLote } from "@/lib/rrss/marca";
import { yaNoEsta } from "./reintentos";

function mensajeDeError(e: unknown, porDefecto: string): string {
  const detalle = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detalle === "string" ? detalle : porDefecto;
}

export default function MarcaDeLaPlaca({ validacionId, img, onMarca }: {
  validacionId: number;
  img: RrssImagen;
  onMarca: (marca: RrssMarca) => void;
}) {
  const { t } = useTranslation();
  const marca = img.marca ?? null;
  const [texto, setTexto] = useState(marca?.que_estaba_mal ?? "");
  const [guardando, setGuardando] = useState<"bien" | "mal" | "texto" | null>(null);
  // Contra lo que leyó Ramiro, no contra el estado de la pantalla: la regla del lote no la leyó él.
  const deja = queLeDeja(loQueLeyoRamiro(img), marca);
  const delLote = tieneReglaDelLote(img);
  const idTexto = `que-estaba-mal-${img.id}`;

  async function guardar(correcta: boolean, que: string, cual: "bien" | "mal" | "texto") {
    if (guardando || !hayCambio(marca, correcta, que)) return;
    setGuardando(cual);
    try {
      const { data } = await rrssApi.marcar(validacionId, img.id, correcta, correcta ? "" : limpiar(que));
      onMarca(data.marca);
      setTexto(data.marca.que_estaba_mal);
    } catch (e) {
      toast.error(yaNoEsta(e) ? t("rrss.yaNoEsta") : mensajeDeError(e, t("rrss.marca.error")));
    } finally {
      setGuardando(null);
    }
  }

  // Al pasar a «Está mal» se guarda enseguida (con lo que ya hubiera escrito): la marca no espera al texto.
  const textoGuardado = marca && !marca.correcta ? marca.que_estaba_mal : "";
  const textoCambio = limpiar(texto) !== limpiar(textoGuardado);

  return (
    <section aria-labelledby={`marca-${img.id}`}
      className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800/40 p-4 space-y-3">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="min-w-0">
          <h4 id={`marca-${img.id}`} className="text-sm font-semibold text-slate-800 dark:text-slate-100">
            {t("rrss.marca.pregunta")}
          </h4>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{t("rrss.marca.hint")}</p>
        </div>
        <div role="group" aria-label={t("rrss.marca.pregunta")} className="grid grid-cols-2 gap-2 sm:flex shrink-0">
          <button type="button" aria-pressed={marca?.correcta === true} disabled={guardando !== null}
            onClick={() => guardar(true, "", "bien")}
            className={clsx(
              "flex items-center justify-center gap-1.5 min-h-[40px] px-4 rounded-xl border text-sm font-medium transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900",
              "disabled:opacity-60",
              marca?.correcta === true
                ? "bg-emerald-700 border-emerald-700 text-white dark:bg-emerald-500 dark:border-emerald-500 dark:text-slate-950"
                : "bg-white border-slate-200 text-slate-700 hover:bg-emerald-50 hover:border-emerald-300 dark:bg-slate-800 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-emerald-500/10 dark:hover:border-emerald-500/40",
            )}>
            {guardando === "bien" ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
            {t("rrss.marca.estaBien")}
          </button>
          <button type="button" aria-pressed={marca?.correcta === false} disabled={guardando !== null}
            onClick={() => guardar(false, texto, "mal")}
            className={clsx(
              "flex items-center justify-center gap-1.5 min-h-[40px] px-4 rounded-xl border text-sm font-medium transition-colors",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900",
              "disabled:opacity-60",
              marca?.correcta === false
                ? "bg-red-600 border-red-600 text-white dark:bg-red-500 dark:border-red-500 dark:text-slate-950"
                : "bg-white border-slate-200 text-slate-700 hover:bg-red-50 hover:border-red-300 dark:bg-slate-800 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-red-500/10 dark:hover:border-red-500/40",
            )}>
            {guardando === "mal" ? <Loader2 size={15} className="animate-spin" /> : <X size={15} />}
            {t("rrss.marca.estaMal")}
          </button>
        </div>
      </div>

      {marca?.correcta === false && (
        <form className="space-y-1.5" onSubmit={(e) => { e.preventDefault(); guardar(false, texto, "texto"); }}>
          <label htmlFor={idTexto} className="block text-xs font-medium text-slate-600 dark:text-slate-300">
            {t("rrss.marca.queEstabaMal")}
          </label>
          <div className="flex flex-col sm:flex-row gap-2">
            <input id={idTexto} type="text" className="input flex-1 min-w-0" value={texto}
              maxLength={MAX_QUE_ESTABA_MAL} placeholder={t("rrss.marca.queEstabaMalEjemplo")}
              onChange={(e) => setTexto(e.target.value)} disabled={guardando !== null} />
            <button type="submit" disabled={!textoCambio || guardando !== null} className="btn-secondary text-sm shrink-0">
              {guardando === "texto" && <Loader2 size={14} className="animate-spin" />}
              {t("rrss.marca.guardar")}
            </button>
          </div>
        </form>
      )}

      {/* Que se note para qué sirve: si le queda a Ramiro o si coincidió con él. Si la placa salió «Con
          diferencias» solo por las adaptaciones, se aclara: eso es del lote, no de lo que leyó él. */}
      {deja !== "nada" && (
        <p role="status" className={clsx("text-xs", deja === "aprende"
          ? "text-violet-700 dark:text-violet-300"
          : "text-slate-500 dark:text-slate-400")}>
          {deja === "aprende" ? t("rrss.marca.aprende") : t("rrss.marca.coincide")}
          {delLote && <span className="block mt-0.5 text-slate-500 dark:text-slate-400">{t("rrss.marca.delLote")}</span>}
        </p>
      )}
    </section>
  );
}
