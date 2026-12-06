"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ClipboardList, Loader2, PackagePlus } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { packagingApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { TipoTrabajoPackaging } from "@/lib/packaging";

const TIPO_TRABAJO: { value: TipoTrabajoPackaging; label: string }[] = [
  { value: "ajustar_legales", label: "Ajustar legales" },
  { value: "ajustar_diseno", label: "Ajustar diseño" },
  { value: "hacer_de_cero", label: "Hacer de cero" },
  { value: "otros", label: "Otros" },
];

const CAMPO = "mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/15 dark:border-white/10 dark:bg-navy-900 dark:text-slate-100";
const ETIQUETA = "block text-sm font-medium text-slate-700 dark:text-slate-200";

export default function FormularioPackagingPage() {
  const router = useRouter();
  const { user } = useCurrentUser();
  const puedeCrear = hasPermission(user, "packaging.pedido.create");
  const puedeVerTablero = hasPermission(user, "packaging.tablero.view");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState<string | null>(null);
  const [producto, setProducto] = useState("");
  const [tipoTrabajo, setTipoTrabajo] = useState<TipoTrabajoPackaging | "">("");
  const [detalleTrabajo, setDetalleTrabajo] = useState("");
  const [troquel, setTroquel] = useState("");
  const [legales, setLegales] = useState("");
  const [tieneOctogonos, setTieneOctogonos] = useState(false);
  const [cantidadOctogonos, setCantidadOctogonos] = useState("");
  const [codigoEan, setCodigoEan] = useState("");
  const [referencias, setReferencias] = useState("");
  const [manual, setManual] = useState<"basico" | "premium" | "">("");

  async function enviar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (!tipoTrabajo) {
      setError("Elegí el tipo de trabajo.");
      return;
    }
    if (tipoTrabajo === "otros" && !detalleTrabajo.trim()) {
      setError("Describí el otro tipo de trabajo.");
      return;
    }
    if (!manual) {
      setError("Elegí si corresponde el manual básico o premium.");
      return;
    }
    setEnviando(true);
    try {
      const { data } = await packagingApi.crear({
        producto: producto.trim(),
        tipo_trabajo: tipoTrabajo,
        detalle_trabajo: detalleTrabajo.trim() || null,
        troquel: troquel.trim() || null,
        legales: legales.trim() || null,
        tiene_octogonos: tieneOctogonos,
        cantidad_octogonos: tieneOctogonos ? Number(cantidadOctogonos) : null,
        codigo_ean: codigoEan.trim() || null,
        referencias: referencias.trim() || null,
        manual,
      });
      toast.success(`Pedido de ${data.producto} creado en Diseño.`);
      if (puedeVerTablero) router.push("/packaging/tablero");
      else {
        setProducto("");
        setMensaje("El pedido se creó correctamente. No tenés permiso para abrir el tablero.");
      }
    } catch (e) {
      setError(extractErrorDetail(e, "No se pudo crear el pedido. Revisá los datos e intentá de nuevo."));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-4xl space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Nuevo pedido</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Completá los datos iniciales. El equipo puede agregar el resto después.</p>
        </div>
        {puedeVerTablero && (
          <Link href="/packaging/tablero" className="btn-secondary flex min-h-10 items-center gap-2 px-4 text-sm">
            <ClipboardList size={16} /> Ver tablero
          </Link>
        )}
      </div>

      {!puedeCrear && (
        <p role="status" className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          Tenés permiso para ver el formulario, pero no para crear pedidos. Pedile a quien administra que te habilite esa acción.
        </p>
      )}

      <form onSubmit={enviar} className="space-y-5 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900 sm:p-6">
        <fieldset disabled={!puedeCrear} className="contents">
          <section className="space-y-4 rounded-lg border border-slate-200 p-4 dark:border-white/10 sm:p-5">
            <div className="border-b border-slate-200 pb-3 dark:border-white/10">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Datos del pedido</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Producto, tipo de trabajo y manual de marca.</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={ETIQUETA}>
                Producto / marca <span className="text-red-500">*</span>
                <input className={CAMPO} value={producto} onChange={(e) => setProducto(e.target.value)} maxLength={180} required />
              </label>
              <label className={ETIQUETA}>
                Tipo de trabajo <span className="text-red-500">*</span>
                <select className={CAMPO} value={tipoTrabajo} onChange={(e) => setTipoTrabajo(e.target.value as TipoTrabajoPackaging | "")} required>
                  <option value="" disabled>Elegí una opción</option>
                  {TIPO_TRABAJO.map((tipo) => <option key={tipo.value} value={tipo.value}>{tipo.label}</option>)}
                </select>
              </label>
            </div>

            {tipoTrabajo === "otros" && (
              <label className={ETIQUETA}>
                ¿Qué trabajo necesitás?
                <textarea className={CAMPO} value={detalleTrabajo} onChange={(e) => setDetalleTrabajo(e.target.value)} rows={3} maxLength={3000} required />
              </label>
            )}
            <fieldset className="border-t border-slate-200 pt-4 dark:border-white/10">
              <legend className="text-sm font-semibold text-slate-900 dark:text-slate-100">Manual de marca</legend>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {(["basico", "premium"] as const).map((opcion) => (
                  <label key={opcion} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 text-sm transition-colors ${manual === opcion ? "border-brand-500 bg-brand-50 text-brand-800 dark:bg-brand-500/10 dark:text-brand-200" : "border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/5"}`}>
                    <input type="radio" name="manual" value={opcion} checked={manual === opcion} onChange={() => setManual(opcion)} required />
                    Manual {opcion === "basico" ? "básico" : "premium"}
                  </label>
                ))}
              </div>
            </fieldset>
          </section>

          <section className="space-y-4 rounded-lg border border-slate-200 p-4 dark:border-white/10 sm:p-5">
            <div className="border-b border-slate-200 pb-3 dark:border-white/10">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Información del producto</h2>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Los campos pueden completarse más adelante.</p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={ETIQUETA}>
                Troquel (molde) o enlace al archivo
                <textarea className={CAMPO} value={troquel} onChange={(e) => setTroquel(e.target.value)} rows={3} maxLength={3000} placeholder="Podés agregar el enlace o una referencia; se puede completar después." />
              </label>
              <label className={ETIQUETA}>
                Información legal
                <textarea className={CAMPO} value={legales} onChange={(e) => setLegales(e.target.value)} rows={3} maxLength={5000} placeholder="Opcional para iniciar: se puede agregar más adelante." />
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 sm:items-start">
              <div>
                <label className="flex min-h-[4.25rem] cursor-pointer items-center gap-2 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-700 dark:border-white/10 dark:text-slate-200">
                  <input
                    type="checkbox"
                    checked={tieneOctogonos}
                    onChange={(e) => { setTieneOctogonos(e.target.checked); if (!e.target.checked) setCantidadOctogonos(""); }}
                    className="h-4 w-4 shrink-0 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                  />
                  El producto tiene octógonos
                </label>
                {tieneOctogonos && (
                  <label className={`${ETIQUETA} mt-2`}>
                    Cantidad de octógonos <span className="text-red-500">*</span>
                    <input className={CAMPO} type="number" min={1} step={1} required value={cantidadOctogonos} onChange={(e) => setCantidadOctogonos(e.target.value)} />
                  </label>
                )}
              </div>
              <label className={ETIQUETA}>
                Código EAN
                <input className={CAMPO} value={codigoEan} onChange={(e) => setCodigoEan(e.target.value)} maxLength={32} placeholder="Opcional; puede agregarse más adelante." />
              </label>
            </div>

            <label className={ETIQUETA}>
              Referencias, competencia y lineamientos de diseño
              <textarea className={CAMPO} value={referencias} onChange={(e) => setReferencias(e.target.value)} rows={4} maxLength={5000} placeholder="Contanos qué referencias o pautas debería tener en cuenta el equipo." />
            </label>

          </section>

          {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">{error}</p>}
          {mensaje && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-300">{mensaje}</p>}
        </fieldset>

        <div className="flex flex-wrap items-center justify-end gap-3 border-t border-slate-200 pt-4 dark:border-white/10">
          <button type="submit" disabled={enviando || !puedeCrear} className="btn-primary flex min-h-11 items-center gap-2">
            {enviando ? <Loader2 size={16} className="animate-spin" /> : <PackagePlus size={16} />}
            {enviando ? "Creando pedido…" : "Crear pedido"}
          </button>
        </div>
      </form>

    </div>
  );
}
