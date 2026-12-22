"use client";
// Registrar una acción a un grupo (etapa 4, 22/12/2026): desde «Grupos para accionar» o desde las predicciones de un
// grupo del filtro general. Qué se hizo (nombre, qué se mandó u ofreció, canal y fechas) y, antes de registrar, la
// previa del servidor: cuántos recibirían, cuántos quedan de control y el efecto mínimo que se va a poder ver (lo que
// advirtió Valentina: con un control chico, solo se ve un efecto grande). Si la lista cambió desde que esta persona la
// bajó, lo dice. Al registrar, el servidor rearma la lista con los mismos parámetros que «Bajar lista» (el navegador
// nunca manda ids) y la deja guardada; el camino que propone es bajar la lista de la acción.
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, Download, Loader2, TriangleAlert, X } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { aParametros, type Filtro, type Traducir } from "@/lib/clientes-vip/filtro";
import {
  avisoDeLaPrevia, faltaEnLaAccion, fechaCorta, ventanasDeAccion, type CanalDeAccion, type PreviaDeAccion,
} from "@/lib/clientes-vip/acciones";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { CamposDeLaAccion, CuandoSeMide, bajarListaDeAccion } from "./Acciones";

const NOTA = "text-slate-500 dark:text-slate-400";

/** Hoy, AAAA-MM-DD, en la hora de la computadora. */
function hoy(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export type GrupoParaRegistrar = { clave: string; nombre: string; clientes: number | null; mes: string; filtro: Filtro | null };

export default function RegistrarAccion({ grupo, onCerrar, onRegistrada }: {
  grupo: GrupoParaRegistrar; onCerrar: () => void; onRegistrada: () => void
}) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const [x, setX] = useState({ nombre: "", que: "", canal: "mail" as CanalDeAccion, desde: hoy(), hasta: hoy() });
  const [previa, setPrevia] = useState<{ pedido: string; datos: PreviaDeAccion | null; error: boolean } | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hecha, setHecha] = useState<{ id: number; medida: boolean } | null>(null);
  const [bajando, setBajando] = useState(false);
  const falta = faltaEnLaAccion(x);
  const v = ventanasDeAccion(x.desde, x.hasta);
  // La previa depende de cuántos meses mide la acción: se pide de nuevo solo si cambia eso.
  const pedido = `${grupo.clave}|${grupo.mes}|${v ? v.despues.length : 2}`;

  useEffect(() => {
    let vigente = true;
    const conFechas = v ? { desde: x.desde, hasta: x.hasta } : {};
    clientesVipApi.previaAccion({ clave: grupo.clave, mes: grupo.mes, filtro: grupo.filtro, ...conFechas })
      .then(({ data }) => { if (vigente) setPrevia({ pedido, datos: data, error: false }); })
      .catch(() => { if (vigente) setPrevia({ pedido, datos: null, error: true }); });
    return () => { vigente = false; };
    // Las fechas entran por la cantidad de meses (va en `pedido`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pedido]);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") onCerrar(); };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, [onCerrar]);

  async function registrar() {
    if (falta) return;
    setGuardando(true);
    setError(null);
    try {
      const { data } = await clientesVipApi.registrarAccion({
        ...x, nombre: x.nombre.trim(), que: x.que.trim(), clave: grupo.clave, mes: grupo.mes,
        filtro: grupo.filtro ? aParametros(grupo.filtro) : {},
      });
      setHecha({ id: data.id, medida: data.medida });
      onRegistrada();
    } catch (e) {
      setError(extractErrorDetail(e, t("clientesVip.acciones.registrar.error")));
    } finally {
      setGuardando(false);
    }
  }

  async function bajar() {
    if (!hecha) return;
    setBajando(true);
    setError(null);
    try {
      await bajarListaDeAccion(hecha.id);
    } catch {
      setError(t("clientesVip.acciones.noSeBajo"));
    } finally {
      setBajando(false);
    }
  }

  const p = previa?.pedido === pedido ? previa : null;
  const aviso = p?.datos ? avisoDeLaPrevia(t, p.datos) : null;
  const minimo = p?.datos?.venta && !p.datos.venta.muy_chico && !p.datos.venta.chico && p.datos.venta.minimo_pct !== null
    ? t("clientesVip.acciones.registrar.minimo", { minimo: plata(p.datos.venta.minimo), pct: numero(p.datos.venta.minimo_pct, 0) })
    : null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/30 p-4" onClick={onCerrar}>
      <div role="dialog" aria-modal="true" aria-labelledby="registrar-accion-titulo" onClick={(e) => e.stopPropagation()}
           className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 id="registrar-accion-titulo" className="text-lg font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.acciones.registrar.titulo")}</h3>
            <p className={`mt-0.5 break-words text-sm ${NOTA}`}>{t("clientesVip.acciones.registrar.grupo", { grupo: grupo.nombre })}</p>
          </div>
          <button type="button" onClick={onCerrar} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                  aria-label={t("clientesVip.acciones.registrar.cerrar")}><X size={16} /></button>
        </div>

        {hecha ? (
          <div className="mt-5 space-y-4">
            <p className="flex items-start gap-2 text-sm text-slate-800 dark:text-slate-100">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-[#2a78d6] dark:text-[#5ea2ee]" aria-hidden />
              {t(hecha.medida ? "clientesVip.acciones.registrar.listoMedida" : "clientesVip.acciones.registrar.listo")}
            </p>
            <p className={`text-xs leading-relaxed ${NOTA}`}>{t("clientesVip.acciones.registrar.aviso")}</p>
            {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={bajar} disabled={bajando} className="btn-primary px-4 py-2">
                {bajando ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Download size={14} aria-hidden />}
                {t("clientesVip.acciones.registrar.bajar")}
              </button>
              <button type="button" onClick={onCerrar} className="btn-secondary px-4 py-2">{t("clientesVip.acciones.registrar.cerrar")}</button>
            </div>
          </div>
        ) : (
          <div className="mt-5 space-y-4">
            {/* La previa: cuántos reciben, cuántos de control y cuánto efecto se va a poder ver. */}
            <div className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800/60">
              {!p ? (
                <p className={`flex items-center gap-2 text-xs ${NOTA}`}><Loader2 size={13} className="animate-spin" aria-hidden />{t("clientesVip.acciones.registrar.calculando")}</p>
              ) : p.error || !p.datos ? (
                <p className={`text-xs ${NOTA}`}>{t("clientesVip.acciones.registrar.noSePrevia")}</p>
              ) : (
                <>
                  <p className="text-slate-800 dark:text-slate-100">
                    {t("clientesVip.acciones.registrar.previa", { r: numero(p.datos.recibirian), c: numero(p.datos.control) })}
                  </p>
                  {minimo && <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>{minimo}</p>}
                  {aviso && (
                    <p className="mt-2 flex items-start gap-1.5 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
                      <TriangleAlert size={13} className="mt-0.5 shrink-0" aria-hidden /> <span>{aviso}</span>
                    </p>
                  )}
                  {p.datos.cambio && (
                    <p className="mt-2 flex items-start gap-1.5 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
                      <TriangleAlert size={13} className="mt-0.5 shrink-0" aria-hidden />
                      <span>{t("clientesVip.acciones.registrar.cambio", { fecha: fechaCorta(p.datos.cambio.cuando), n: numero(p.datos.cambio.clientes) })}</span>
                    </p>
                  )}
                </>
              )}
            </div>

            <CamposDeLaAccion valores={x} onCambio={setX} t={t} idPrefijo="registrar" />
            {!falta && <CuandoSeMide desde={x.desde} hasta={x.hasta} t={t} idioma={idioma} />}
            {falta && (x.nombre || x.que || falta === "fechas" || falta === "largo") && (
              <p className="text-xs text-amber-800 dark:text-amber-300">{t(`clientesVip.acciones.registrar.falta.${falta}`)}</p>
            )}
            <p className={`text-xs leading-relaxed ${NOTA}`}>{t("clientesVip.acciones.registrar.aviso")}</p>
            {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={registrar} disabled={!!falta || guardando} className="btn-primary px-4 py-2">
                {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}
                {t(guardando ? "clientesVip.acciones.registrar.guardando" : "clientesVip.acciones.registrar.guardar")}
              </button>
              <button type="button" onClick={onCerrar} className="btn-secondary px-4 py-2">{t("clientesVip.acciones.cancelar")}</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
