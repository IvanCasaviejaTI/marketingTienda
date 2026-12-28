"use client";
// Clientes VIP · Datos › «Costos y gasto total» (23/12/2026, etapa 5): las cargas que no son el archivo del mes. Cada
// una con su tipo, su fuente, sus meses, sus filas, su estado, en qué meses manda (la última de costos de cada mes),
// quién la subió y cuándo; qué es cada dato (los textos «como» del servidor) y los botones para cargar cada uno (abren
// «Cargar archivo» ya en ese modo). «Anular», para quien tiene el permiso de carga: una ventana chica que pide el motivo
// y dice qué pasa (en esos meses vuelve a mandar la carga anterior). GET /externos es solo para quien carga: para quien
// solo ve, la parte dice eso. Un pedido al abrir Datos, guardado por vuelta.
//
// Lo que encontró la prueba (23/12/2026): el estado dice «en uso», «reemplazada por una más nueva», «anulada» o «a
// medias» con su puntito; una carga a medias o reemplazada también se puede anular (sus filas no ocupan lugar al
// pedo); en qué meses el costo no se usa porque el archivo trae su margen; y «Anular» va en rojo, como el de Acciones.
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { estadoDeLaCarga, mandaEn, type CargaExterna, type ExternosVip } from "@/lib/clientes-vip/etapa5";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import Ventana from "@/components/ui/Ventana";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { BotonCargar, CAJA_FILA, LINK, NOTA, SegunElPedido, useClavesE5, useT } from "./Etapa5Comun";
import { CAJA } from "./Piezas";

function fecha(iso: string | null, idioma: string): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(idioma || "es-UY", { day: "numeric", month: "short", year: "numeric", timeZone: "America/Montevideo" });
}

export default function CargasExternas() {
  const t = useT();
  const { carga, setAnulando, idioma } = useVip();
  const k = useClavesE5();
  const p = usePedidoE5<ExternosVip>(carga ? k.externos : null, () => clientesVipApi.externos(), t("clientesVip.externos.noSeTrajo"));
  if (!carga) return <p className={`${CAJA} p-5 text-sm text-slate-600 dark:text-slate-300`}>{t("clientesVip.externos.soloQuienCarga")}</p>;
  return (
    <SegunElPedido p={p}>
      {(x) => (
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className={`${CAJA} p-4 sm:p-5`}>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.externos.costos")}</h3>
              <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>{x.como.costos}</p>
              <BotonCargar modo="costos" texto={t("clientesVip.externos.cargarCostos")} />
            </div>
            <div className={`${CAJA} p-4 sm:p-5`}>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.externos.billetera")}</h3>
              <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>{x.como.billetera}</p>
              <BotonCargar modo="billetera_cliente" texto={t("clientesVip.externos.cargarBilletera")} />
            </div>
          </div>
          {x.cargas.length ? (
            <ul className={`${CAJA} divide-y divide-slate-200 dark:divide-slate-700/80`}>
              {x.cargas.map((c) => {
                const manda = mandaEn(c, x.costos_por_mes);
                const estado = estadoDeLaCarga(c.estado);
                const punto = estado.clave === "lista" ? "bg-emerald-600 dark:bg-emerald-400"
                  : estado.clave === "cargando" ? "bg-amber-500 dark:bg-amber-400" : "border border-slate-400 dark:border-slate-500";
                return (
                  <li key={c.id} className={CAJA_FILA}>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-slate-900 dark:text-slate-100">
                        {t(`clientesVip.externos.tipo.${c.tipo === "costos" ? "costos" : `billetera_${c.alcance}`}`)}
                        <span className={`ml-2 inline-flex items-center gap-1.5 text-xs font-normal ${estado.clave === "lista" ? "text-slate-700 dark:text-slate-200" : NOTA}`}>
                          <span className={`h-2 w-2 rounded-full ${punto}`} aria-hidden />{t(`clientesVip.externos.estado.${estado.clave}`)}
                        </span>
                      </p>
                      <p className={`mt-0.5 text-xs ${NOTA}`}>{t("clientesVip.externos.fuente", { fuente: c.fuente })} · {c.archivo}</p>
                      <p className={`mt-0.5 text-xs ${NOTA}`}>
                        {t("clientesVip.externos.meses", { meses: c.meses.map((m) => mesEn(m, idioma)).join(", ") || "—" })}
                        {" · "}{t("clientesVip.externos.filas", { count: c.filas, n: numero(c.filas) })}
                        {c.tipo === "costos" && c.estado === "lista" ? ` · ${manda.length ? t("clientesVip.externos.mandaEn", { meses: manda.map((m) => mesEn(m, idioma)).join(", ") }) : t("clientesVip.externos.noManda")}` : ""}
                        {c.tipo === "costos" && c.estado === "lista" && c.no_se_usa_en?.length ? ` · ${t("clientesVip.externos.noSeUsaEn", { meses: c.no_se_usa_en.map((m) => mesEn(m, idioma)).join(", ") })}` : ""}
                      </p>
                      <p className={`mt-0.5 text-xs ${NOTA}`}>{t("clientesVip.externos.quien", { quien: c.subida_por ?? "—", cuando: fecha(c.terminada ?? c.creada, idioma) })}
                        {c.estado === "anulada" && c.motivo ? ` · ${t("clientesVip.externos.motivoDe", { motivo: c.motivo })}` : ""}</p>
                    </div>
                    {estado.anulable && (
                      <button type="button" onClick={() => setAnulando(c)} aria-haspopup="dialog"
                              className={`min-h-[44px] shrink-0 px-2 text-sm md:min-h-[36px] ${LINK}`}>
                        {t("clientesVip.externos.anular")}
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          ) : <p className={`text-sm ${NOTA}`}>{t("clientesVip.externos.ninguna")}</p>}
        </div>
      )}
    </SegunElPedido>
  );
}

/** «Anular carga»: el motivo (de 3 a 300) y qué pasa con eso. */
export function AnularCarga({ carga }: { carga: CargaExterna }) {
  const t = useT();
  const { setAnulando, despuesDeExterno, idioma } = useVip();
  const [motivo, setMotivo] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [listo, setListo] = useState<string | null>(null);
  const valido = motivo.trim().length >= 3 && motivo.trim().length <= 300;
  const anular = async () => {
    setEnviando(true);
    setError(null);
    try {
      const { data } = await clientesVipApi.anularExterno(carga.id, motivo.trim());
      setListo(data.aviso);
      despuesDeExterno(carga.tipo);
    } catch (e) {
      setError(extractErrorDetail(e, t("clientesVip.externos.noSeAnulo")));
    } finally {
      setEnviando(false);
    }
  };
  return (
    <Ventana titulo={t("clientesVip.externos.anularTitulo")} onCerrar={() => setAnulando(null)} ancho="chica" bloqueada={enviando}
             pie={listo ? <button type="button" onClick={() => setAnulando(null)} className="btn-primary min-h-[44px] text-sm">{t("clientesVip.externos.listo")}</button> : (
               <>
                 <button type="button" onClick={() => setAnulando(null)} className="min-h-[44px] rounded-md px-3 text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">{t("clientesVip.externos.cancelar")}</button>
                 {/* En rojo, como «Anular» en Acciones: lo que borra va en rojo. */}
                 <button type="button" onClick={anular} disabled={!valido || enviando}
                         className="inline-flex min-h-[44px] items-center gap-2 rounded-md bg-red-700 px-4 text-sm font-medium text-white hover:bg-red-800 disabled:opacity-50 dark:bg-red-600 dark:hover:bg-red-700">
                   {enviando && <Loader2 size={15} className="animate-spin" aria-hidden />}{t("clientesVip.externos.anular")}
                 </button>
               </>
             )}>
      {listo ? <p role="status" className="text-sm text-slate-700 dark:text-slate-200">{listo}</p> : (
        <div className="space-y-3 text-sm">
          <p className="text-slate-700 dark:text-slate-200">
            {t("clientesVip.externos.anularQue", {
              tipo: t(`clientesVip.externos.tipo.${carga.tipo === "costos" ? "costos" : `billetera_${carga.alcance}`}`).toLowerCase(),
              meses: carga.meses.map((m) => mesEn(m, idioma)).join(", "),
            })}
          </p>
          <p className={`text-xs ${NOTA}`}>{t(carga.tipo === "costos" ? "clientesVip.externos.anularCostos" : "clientesVip.externos.anularBilletera")}</p>
          <label className="block">
            <span className="text-slate-700 dark:text-slate-200">{t("clientesVip.externos.motivoLabel")}</span>
            <textarea value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={300} rows={3}
                      className="campo mt-1 h-auto min-h-[4.5rem] py-2" />
            <span className={`text-xs ${NOTA}`}>{t("clientesVip.externos.motivoAyuda", { n: motivo.trim().length })}</span>
          </label>
          {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
        </div>
      )}
    </Ventana>
  );
}

/** Definiciones › las de la etapa 5 (la billetera, el techo, compra de menos, puente, confianza, «sin oferta» y los
 *  estados de un mes al otro). */
export function DefinicionesEtapa5() {
  const t = useT();
  const claves = ["billetera", "techo", "compraDeMenos", "puente", "confianza", "sinOferta", "estados"] as const;
  return (
    <div>
      <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.definiciones.titulo")}</h3>
      <dl className="mt-2 space-y-2 text-sm">
        {claves.map((k) => (
          <div key={k}>
            <dt className="font-medium text-slate-800 dark:text-slate-100">{t(`clientesVip.definiciones.${k}.nombre`)}</dt>
            <dd className="text-slate-600 dark:text-slate-300">{t(`clientesVip.definiciones.${k}.que`)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
