"use client";
// Clientes VIP · Cargar archivo › el costo por artículo o el gasto total (23/12/2026, etapa 5): lo que no es el archivo
// del mes, adentro de la misma ventana «Cargar archivo». Elegir el archivo (CSV o Excel, se lee en la computadora con
// leerArchivoExterno), revisar lo que se leyó (filas leídas, las que no entran con su motivo, los meses y las primeras
// filas), completar la fuente (obligatoria, de 3 a 160 caracteres) y, si el gasto total no dice de qué mes es, el
// período; subir en tandas de 5.000 (mientras sube la ventana no se cierra y «atrás» avisa que hay que esperar) y
// terminar: con costos, los meses y «se rearman en unos minutos»; con el gasto total, los períodos y cuántos clientes o
// segmentos. Los errores del servidor (507 base llena, 400 con la fila y el motivo, 409) se muestran tal cual.
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, FileUp, Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { TIPO_Y_ALCANCE, leerArchivoExterno, tandas, type ResultadoExterno, type TipoExterno } from "@/lib/clientes-vip/externos";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import { NOTA, useT } from "./Etapa5Comun";
import { useVip } from "./ProveedorVip";

type Paso =
  | { tipo: "elegir" }
  | { tipo: "leyendo"; nombre: string }
  | { tipo: "revisar"; archivo: File; r: ResultadoExterno }
  | { tipo: "subiendo"; hecho: number; total: number }
  | { tipo: "listo"; texto: string; aviso: string | null }
  | { tipo: "error"; mensaje: string; volver: Paso | null };

export default function CargarExterno({ modo, onOcupado, onCargado, onCerrar }: {
  modo: TipoExterno; onOcupado?: (si: boolean) => void; onCargado: () => void; onCerrar: () => void
}) {
  const t = useT();
  const { idioma, ultimoMes } = useVip();
  const [tipo, setTipo] = useState<TipoExterno>(modo);
  const [paso, setPaso] = useState<Paso>({ tipo: "elegir" });
  const [fuente, setFuente] = useState("");
  const [periodo, setPeriodo] = useState(ultimoMes ?? "");
  const input = useRef<HTMLInputElement>(null);
  const ocupado = paso.tipo === "subiendo";
  useEffect(() => { onOcupado?.(ocupado); }, [ocupado, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);

  async function leer(archivo: File) {
    setPaso({ tipo: "leyendo", nombre: archivo.name });
    try {
      const r = await leerArchivoExterno(archivo, tipo);
      setPaso({ tipo: "revisar", archivo, r });
    } catch (e) {
      setPaso({ tipo: "error", mensaje: (e as Error)?.message || t("clientesVip.externos.noSeLeyo"), volver: null });
    }
  }

  async function subir(archivo: File, r: ResultadoExterno) {
    const partes = tandas(r.filas);
    const total = partes.length + 2;
    const meses = r.meses.length ? r.meses : [periodo];
    setPaso({ tipo: "subiendo", hecho: 0, total });
    try {
      const { tipo: tipoApi, alcance } = TIPO_Y_ALCANCE[tipo];
      const { data: c } = await clientesVipApi.empezarExterno({ tipo: tipoApi, alcance, archivo: archivo.name, fuente: fuente.trim(), meses, filas: r.filas.length });
      setPaso({ tipo: "subiendo", hecho: 1, total });
      for (let i = 0; i < partes.length; i++) {
        await clientesVipApi.tandaExterna(c.id, partes[i]);
        setPaso({ tipo: "subiendo", hecho: i + 2, total });
      }
      const { data } = await clientesVipApi.terminarExterno(c.id);
      const texto = tipo === "costos"
        ? t("clientesVip.externos.listoCostos", { meses: (data.meses ?? []).map((m) => mesEn(m, idioma)).join(", ") })
        : t(tipo === "billetera_cliente" ? "clientesVip.externos.listoClientes" : "clientesVip.externos.listoSegmentos", {
          periodos: (data.periodos ?? []).map((m) => mesEn(m, idioma)).join(", "), n: numero(data.clientes ?? data.segmentos ?? 0) });
      setPaso({ tipo: "listo", texto, aviso: data.aviso });
      onCargado();
    } catch (e) {
      setPaso({ tipo: "error", mensaje: extractErrorDetail(e, t("clientesVip.externos.noSeSubio")), volver: { tipo: "revisar", archivo, r } });
    }
  }

  const fuenteOk = fuente.trim().length >= 3 && fuente.trim().length <= 160;
  return (
    <section aria-label={t(`clientesVip.externos.tipo.${tipo}`)}>
      {paso.tipo === "elegir" && (
        <div>
          {tipo !== "costos" && (
            <fieldset className="mb-4">
              <legend className="text-sm text-slate-700 dark:text-slate-200">{t("clientesVip.externos.porQue")}</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {(["billetera_cliente", "billetera_segmento"] as const).map((x) => (
                  <label key={x} className={`flex min-h-[44px] cursor-pointer items-center gap-2 rounded-md border px-3 text-sm ${tipo === x ? "border-[#2a78d6] bg-[#2a78d6]/5 dark:border-[#5ea2ee]" : "border-slate-200 dark:border-slate-700"}`}>
                    <input type="radio" name="alcance-billetera" checked={tipo === x} onChange={() => setTipo(x)} />
                    {t(`clientesVip.externos.tipo.${x}`)}
                  </label>
                ))}
              </div>
            </fieldset>
          )}
          <p className={`text-sm text-slate-600 dark:text-slate-300`}>{t(`clientesVip.externos.columnas.${tipo}`)}</p>
          <div className="mt-3 rounded-xl border-2 border-dashed border-slate-200 px-6 py-8 text-center dark:border-slate-700"
               onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); const f = e.dataTransfer.files?.[0]; if (f) leer(f); }}>
            <FileUp size={22} className="mx-auto mb-3 text-slate-400" aria-hidden />
            <button type="button" onClick={() => input.current?.click()} className="btn-primary min-h-[44px] text-sm">{t("clientesVip.externos.elegirArchivo")}</button>
            <input ref={input} type="file" accept=".csv,.txt,.tsv,.xlsx,.xlsm" className="hidden"
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) leer(f); e.target.value = ""; }} />
          </div>
        </div>
      )}

      {paso.tipo === "leyendo" && (
        <p className="flex items-center gap-2 py-4 text-sm text-slate-700 dark:text-slate-200"><Loader2 size={15} className="animate-spin" aria-hidden /> {t("clientesVip.externos.leyendo", { nombre: paso.nombre })}</p>
      )}

      {paso.tipo === "revisar" && (() => {
        const r = paso.r;
        const sinPeriodo = tipo !== "costos" && r.meses.length === 0;
        const periodoOk = !sinPeriodo || /^\d{4}-\d{2}$/.test(periodo);
        return (
          <div className="space-y-4">
            <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-4 dark:border-emerald-800 dark:bg-emerald-950/40" role="status">
              <p className="flex items-start gap-2 text-sm font-semibold text-emerald-900 dark:text-emerald-200">
                <CheckCircle2 size={18} className="mt-0.5 shrink-0" aria-hidden />
                {t("clientesVip.externos.leidas", { n: numero(r.leidas), entran: numero(r.filas.length), archivo: paso.archivo.name })}
              </p>
              <p className="ml-7 mt-1 text-sm text-slate-700 dark:text-slate-200">
                {r.meses.length ? t(tipo === "costos" ? "clientesVip.externos.losMeses" : "clientesVip.externos.losPeriodos", { meses: r.meses.map((m) => mesEn(m, idioma)).join(", ") })
                  : t("clientesVip.externos.sinPeriodo")}
              </p>
              <p className={`ml-7 mt-1 text-xs ${NOTA}`}>{t("clientesVip.externos.columnasLeidas", { columnas: Object.entries(r.columnas).map(([k, v]) => `${v} → ${t(`clientesVip.externos.campo.${k}`)}`).join(" · ") })}</p>
            </div>
            {r.descartadas > 0 && (
              <div className="text-sm text-amber-800 dark:text-amber-300">
                <p>{t("clientesVip.externos.noEntran", { n: numero(r.descartadas) })}</p>
                <ul className="mt-1 list-disc pl-5">
                  {Object.entries(r.motivos).map(([m, n]) => <li key={m}>{t(`clientesVip.externos.motivo.${m}`)}: {numero(n ?? 0)}</li>)}
                </ul>
                {r.primeras.length > 0 && (
                  <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.externos.primerasQueNo", { filas: r.primeras.map((p) => `${p.fila}${p.dato ? ` («${p.dato}»)` : ""}`).join(", ") })}</p>
                )}
              </div>
            )}
            <div>
              <p className={`text-xs ${NOTA}`}>{t("clientesVip.externos.primeras")}</p>
              <div className="mt-1 overflow-x-auto">
                <table className="w-full text-xs tabular-nums">
                  <tbody className="divide-y divide-slate-100 text-slate-700 dark:divide-slate-800 dark:text-slate-200">
                    {r.filas.slice(0, 5).map((f, i) => <tr key={i}>{f.map((x, j) => <td key={j} className="py-1 pr-3">{x === null ? "—" : String(x)}</td>)}</tr>)}
                  </tbody>
                </table>
              </div>
            </div>
            {sinPeriodo && (
              <label className="block text-sm text-slate-700 dark:text-slate-200">
                <span>{t("clientesVip.externos.periodo")}</span>
                <input type="month" value={periodo} onChange={(e) => setPeriodo(e.target.value)} required
                       className="mt-1 block min-h-[44px] rounded-md border border-slate-200 bg-transparent px-2 text-sm dark:border-slate-700" />
              </label>
            )}
            <label className="block text-sm text-slate-700 dark:text-slate-200">
              <span>{t("clientesVip.externos.fuenteLabel")}</span>
              <input type="text" value={fuente} onChange={(e) => setFuente(e.target.value)} maxLength={160} required
                     placeholder={t(tipo === "costos" ? "clientesVip.externos.fuenteEjemploCostos" : "clientesVip.externos.fuenteEjemploBilletera")}
                     className="mt-1 block min-h-[44px] w-full rounded-md border border-slate-200 bg-transparent px-2 text-sm dark:border-slate-700" />
              <span className={`text-xs ${NOTA}`}>{t("clientesVip.externos.fuenteAyuda")}</span>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => subir(paso.archivo, r)} disabled={!fuenteOk || !periodoOk} className="btn-primary min-h-[44px] text-sm disabled:opacity-50">
                {t("clientesVip.externos.cargar", { n: numero(r.filas.length) })}
              </button>
              <button type="button" onClick={() => setPaso({ tipo: "elegir" })} className="min-h-[44px] rounded-lg px-3 text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
                {t("clientesVip.externos.otroArchivo")}
              </button>
            </div>
          </div>
        );
      })()}

      {paso.tipo === "subiendo" && (
        <div className="py-4">
          <p className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200"><Loader2 size={15} className="animate-spin" aria-hidden /> {t("clientesVip.externos.subiendo")}</p>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div className="h-full bg-slate-700 transition-[width] duration-300 dark:bg-slate-300" style={{ width: `${(100 * paso.hecho) / paso.total}%` }} />
          </div>
          <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.externos.noCierres")}</p>
        </div>
      )}

      {paso.tipo === "listo" && (
        <div className="flex items-start gap-3 py-2">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600" aria-hidden />
          <div className="text-sm text-slate-700 dark:text-slate-200">
            <p className="font-medium">{paso.texto}</p>
            {paso.aviso && <p className={`mt-0.5 ${NOTA}`}>{paso.aviso}</p>}
            <button type="button" onClick={onCerrar} className="btn-primary mt-3 min-h-[44px] text-sm">{t("clientesVip.externos.listo")}</button>
          </div>
        </div>
      )}

      {paso.tipo === "error" && (
        <div className="flex items-start gap-3 py-2">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-red-600" aria-hidden />
          <div className="text-sm">
            <p className="text-slate-700 dark:text-slate-200">{paso.mensaje}</p>
            <button type="button" onClick={() => setPaso(paso.volver ?? { tipo: "elegir" })} className="btn-primary mt-3 min-h-[44px] text-sm">{t("clientesVip.externos.probarDeNuevo")}</button>
          </div>
        </div>
      )}
    </section>
  );
}
