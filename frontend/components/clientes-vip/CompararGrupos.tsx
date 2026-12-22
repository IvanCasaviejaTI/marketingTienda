"use client";
// Comparar dos grupos lado a lado (etapa 3, Emilia, 21/12/2026: «por ejemplo Ecommerce contra Salón»). El grupo A es
// el filtro general de arriba; el B se elige acá, con la misma fila (por defecto, el contrario del primer corte). Venta,
// clientes que compraron, frecuencia, ticket y riesgo de cada uno, con su variación contra los mismos clientes un año
// antes; la probabilidad de abandono de Valentina y la venta esperada van como «Estimación», sin variación. Si los
// grupos comparten clientes, lo dice. Lo arma el servidor en una consulta (/clientes-vip/gestion/comparar, unos 50 ms):
// se pide recién cuando la parte se ve en la pantalla, y no se guarda.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { claveDelFiltro, esVacio, type ComparacionDeGrupos, type Filtro, type LadoComparado, type Medida } from "@/lib/clientes-vip/filtro";
import { puntos } from "@/lib/clientes-vip/gestion";
import { mesCorto, mesLargo, numero, plata } from "@/lib/clientes-vip/tipos";
import { Estimacion, Seccion } from "./Gestion";
import FiltroGeneral from "./FiltroGeneral";
import { CAJA, Cambio } from "./Piezas";

const NOTA = "text-slate-500 dark:text-slate-400";

/** Si un elemento ya se vio en la pantalla (una vez visto, queda en true). Sin IntersectionObserver, true. */
function useVisto<T extends HTMLElement>(): [React.RefObject<T>, boolean] {
  const ref = useRef<T>(null);
  const [visto, setVisto] = useState(false);
  useEffect(() => {
    if (visto) return;
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setVisto(true); return; }
    const o = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) { setVisto(true); o.disconnect(); }
    }, { rootMargin: "400px 0px" });
    o.observe(el);
    return () => o.disconnect();
  }, [visto]);
  return [ref, visto];
}

function Celda({ valor, debajo }: { valor: ReactNode; debajo?: ReactNode }) {
  return (
    <td className="px-2 py-2 text-right align-top">
      <span className="block whitespace-nowrap tabular-nums font-medium text-slate-800 dark:text-slate-100">{valor}</span>
      {/* Lo de abajo se parte si no entra (en el celular, las dos columnas son angostas). */}
      {debajo && <span className="mt-0.5 block text-xs leading-snug">{debajo}</span>}
    </td>
  );
}

export default function CompararGrupos({ mes, a, b, bElegido, onCambiarB, onVolverB, sucursales, hayCanal, version }: {
  /** El mes que se mira (null: el último). */
  mes: string | null
  a: Filtro
  /** El grupo B que se compara (el elegido o el de por defecto). */
  b: Filtro
  /** Si B lo eligió alguien (está en el link) o es el de por defecto. */
  bElegido: boolean
  onCambiarB: (f: Filtro) => void
  onVolverB: () => void
  sucursales: string[] | null
  hayCanal: boolean
  version: number
}) {
  const { t } = useTranslation();
  const [ref, visto] = useVisto<HTMLDivElement>();
  const claveA = claveDelFiltro(a);
  const claveB = claveDelFiltro(b);
  const nada = esVacio(a) && esVacio(b);
  const iguales = claveA === claveB;
  const pedido = `${mes ?? ""}|${claveA}|${claveB}|${version}`;
  const [r, setR] = useState<{ pedido: string; datos: ComparacionDeGrupos | null; error: string | null } | null>(null);

  useEffect(() => {
    if (!visto || nada || iguales) return;
    let vigente = true;
    clientesVipApi.comparar(mes, a, b)
      .then(({ data }) => { if (vigente) setR({ pedido, datos: data, error: null }); })
      .catch((e) => { if (vigente) setR({ pedido, datos: null, error: extractErrorDetail(e, "No se pudieron comparar los dos grupos.") }); });
    return () => { vigente = false; };
    // Los grupos entran por su clave (van en `pedido`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visto, nada, iguales, pedido]);

  const alDia = r?.pedido === pedido;
  const d = r?.datos ?? null;
  const cargando = !nada && !iguales && !alDia;
  const contra = d ? t("clientesVip.comparar.contra", { mes: mesCorto(d.anterior) }) : "";

  const medida = (m: Medida, formato: (x: number | null) => string) => (
    <Celda valor={formato(m.ahora)} debajo={<Cambio v={m.variacion} contra={contra} />} />
  );
  const fila = (titulo: ReactNode, celda: (l: LadoComparado) => ReactNode) => d && (
    <tr className="border-t border-slate-100 dark:border-slate-800">
      <th scope="row" className="py-2 pr-2 text-left align-top text-sm font-normal text-slate-700 dark:text-slate-200">{titulo}</th>
      {celda(d.lados.A)}
      {celda(d.lados.B)}
    </tr>
  );
  const pct = (x: number | null) => (x === null ? "—" : `${numero(x, 1)}%`);

  return (
    <Seccion id="comparar" titulo={t("clientesVip.comparar.titulo")}
             frase={d ? t("clientesVip.comparar.frase", { mes: mesLargo(d.mes), anterior: mesLargo(d.anterior) }) : t("clientesVip.comparar.fraseSinMes")}>
      <div ref={ref} className="space-y-3">
        <p className={`text-xs ${NOTA}`}>
          {t("clientesVip.comparar.aEsElFiltro")}{!bElegido ? ` ${t("clientesVip.comparar.bPorDefecto")}` : ""}
        </p>
        <FiltroGeneral id="filtro-grupo-b" filtro={b} onCambio={onCambiarB} sucursales={sucursales} hayCanal={hayCanal}
                       etiqueta={t("clientesVip.filtro.grupoB")} conLink={false} cargando={cargando && !!r}
                       sobre={nada || iguales ? "" : d && alDia ? d.b.sobre : null}
                       onLimpiar={bElegido ? onVolverB : undefined}
                       textoLimpiar={bElegido ? t("clientesVip.comparar.volverAlDeSiempre") : undefined} />

        <div className={`${CAJA} p-4 sm:p-5`}>
          {nada || iguales ? (
            <p className={`text-sm ${NOTA}`}>{nada ? t("clientesVip.comparar.elegirAlgo") : t("clientesVip.comparar.iguales")}</p>
          ) : !d ? (
            <p className={`flex items-center gap-2 text-sm ${r?.error && alDia ? "text-red-700 dark:text-red-400" : NOTA}`} role={r?.error && alDia ? "alert" : "status"}>
              {!(r?.error && alDia) && <Loader2 size={14} className="animate-spin" aria-hidden />}
              {r?.error && alDia ? r.error : t("clientesVip.comparar.comparando")}
            </p>
          ) : (
            <div className={`transition-opacity ${cargando ? "opacity-60" : ""}`} aria-busy={cargando}>
              {r?.error && alDia && <p role="alert" className="mb-3 text-sm text-red-700 dark:text-red-400">{r.error}</p>}
              <table className="w-full table-fixed text-sm">
                <colgroup><col className="w-[34%] sm:w-[30%]" /><col /><col /></colgroup>
                <thead>
                  <tr className="align-bottom">
                    <th scope="col" className={`pb-2 pr-2 text-left text-xs font-normal ${NOTA}`}>{t("clientesVip.comparar.medida")}</th>
                    {([["A", d.a], ["B", d.b]] as const).map(([lado, info]) => (
                      <th key={lado} scope="col" className="px-2 pb-2 text-right align-bottom">
                        <span className="block text-xs font-semibold text-slate-900 dark:text-slate-100">
                          {lado === "A" ? t("clientesVip.comparar.grupoA") : t("clientesVip.comparar.grupoB")} · <span className="font-normal break-words">{info.texto}</span>
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {fila(t("clientesVip.comparar.clientesDelGrupo"), (l) => <Celda valor={numero(l.clientes_del_grupo)} />)}
                  {fila(t("clientesVip.comparar.venta"), (l) => medida(l.venta, plata))}
                  {fila(t("clientesVip.comparar.clientes"), (l) => medida(l.clientes, (x) => numero(x)))}
                  {fila(t("clientesVip.comparar.frecuencia"), (l) => medida(l.frecuencia, (x) => numero(x, 2)))}
                  {fila(t("clientesVip.comparar.ticket"), (l) => medida(l.ticket, plata))}
                  {fila(t("clientesVip.comparar.riesgo"), (l) => (
                    <Celda valor={l.riesgo.ahora ? pct(l.riesgo.ahora.pct) : "—"}
                           debajo={<span className={NOTA}>
                             {l.riesgo.ahora && <span className="block">{t("clientesVip.comparar.deTantos", { n: numero(l.riesgo.ahora.clientes), de: numero(l.riesgo.ahora.de) })}</span>}
                             {l.riesgo.puntos !== null && <span className="block">{puntos(l.riesgo.puntos)} {contra}</span>}
                           </span>} />
                  ))}
                  {fila(<span className="flex flex-wrap items-center gap-1.5">{t("clientesVip.comparar.probabilidad")} <Estimacion /></span>, (l) => (
                    <Celda valor={l.riesgo.valentina.probabilidad_promedio === null ? "—" : pct(100 * l.riesgo.valentina.probabilidad_promedio)}
                           debajo={<span className={NOTA}>{l.riesgo.valentina.con_analisis
                             ? t("clientesVip.comparar.conAnalisis", { n: numero(l.riesgo.valentina.con_analisis) })
                             : t("clientesVip.comparar.sinAnalisis")}</span>} />
                  ))}
                  {fila(<span className="flex flex-wrap items-center gap-1.5">{t("clientesVip.comparar.esperada")} <Estimacion /></span>, (l) => (
                    <Celda valor={l.venta_esperada ? plata(l.venta_esperada.total) : "—"} />
                  ))}
                </tbody>
              </table>
              <div className={`mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>
                <p className="font-medium text-slate-600 dark:text-slate-300">A: {d.a.sobre}. B: {d.b.sobre}.</p>
                {d.aviso_comparten && <p className="text-amber-800 dark:text-amber-300">{d.aviso_comparten}</p>}
                {d.a.aviso && <p>{d.a.aviso}</p>}
                {Math.abs(d.factor_dias - 1) > 1e-9 && <p>{t("clientesVip.comparar.porDia", { factor: numero(d.factor_dias, 3) })}</p>}
                {!d.riesgo_antes_disponible && <p>{t("clientesVip.comparar.sinRiesgoAntes")}</p>}
                {!d.lados.A.venta_esperada && <p>{t("clientesVip.comparar.esperadaSoloUltimo")}</p>}
                {Object.values(d.definiciones).map((x) => <p key={x}>{x}</p>)}
              </div>
            </div>
          )}
        </div>
      </div>
    </Seccion>
  );
}
