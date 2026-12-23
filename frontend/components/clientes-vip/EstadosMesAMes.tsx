"use client";
// Clientes VIP · Perfil › «Cómo se mueven» (23/12/2026, etapa 5): de qué estado a qué estado pasan los clientes de un
// mes al otro. La matriz (6 estados, más «Entró a la lista» y «Salió»; con filtro, sin «Salió»), lo esperado para el
// mes que viene con su rango (o «Sin rango» con menos de 3 matrices), la prueba hacia atrás y la venta en juego. En el
// celular la matriz de 7 × 7 se lee como lista: «De <estado> pasaron a…», con el estado de origen para elegir. Las
// celdas de menos de 10 clientes van sin Δ venta («menos de 10 clientes»). Sin historia: el motivo y solo la matriz.
// Un pedido al abrir Perfil (GET /estados, con el filtro), guardado por mes, filtro y vuelta.
import { useState } from "react";
import { clientesVipApi } from "@/lib/api";
import { esGrupoChico, matrizALista, POCOS, type EstadosVip, type GrupoChico } from "@/lib/clientes-vip/etapa5";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { plataConSigno } from "@/lib/clientes-vip/gestion";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { AvisoGrupoChico, Caja, MontoOChico, NOTA, SegunElPedido, useClavesE5, useT } from "./Etapa5Comun";
import { Seccion } from "./Gestion";

export function usePedidoEstados() {
  const { mes, filtro, hay } = useVip();
  const k = useClavesE5();
  const t = useT();
  return usePedidoE5<EstadosVip | GrupoChico>(k.estados, () => clientesVipApi.estados(mes, hay ? filtro : null), t("clientesVip.estados.noSeTrajo"));
}

export default function EstadosMesAMes() {
  const t = useT();
  const p = usePedidoEstados();
  return (
    <Seccion id="como-se-mueven" titulo={t("clientesVip.estados.titulo")} frase={t("clientesVip.estados.frase")}>
      <SegunElPedido p={p}>{(e) => (esGrupoChico(e) ? <AvisoGrupoChico g={e} /> : <Estados e={e} />)}</SegunElPedido>
    </Seccion>
  );
}

function Matriz({ e }: { e: EstadosVip }) {
  const t = useT();
  const [ver, setVer] = useState<"clientes" | "delta">("clientes");
  const m = e.matriz!;
  const max = Math.max(1, ...m.clientes.flat());
  return (
    <div>
      <div className="mb-2 inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="tablist" aria-label={t("clientesVip.estados.matriz")}>
        {(["clientes", "delta"] as const).map((k) => (
          <button key={k} type="button" role="tab" aria-selected={ver === k} onClick={() => setVer(k)}
                  className={`min-h-[36px] rounded-md px-3 text-xs ${ver === k ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>
            {t(k === "clientes" ? "clientesVip.estados.verClientes" : "clientesVip.estados.verDelta")}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[40rem] border-separate border-spacing-0.5 text-xs tabular-nums">
          <thead>
            <tr>
              <th className={`p-1 text-left font-normal ${NOTA}`}>{t("clientesVip.estados.deA")}</th>
              {e.columnas.map((c) => <th key={c} scope="col" className={`p-1 text-right font-normal ${NOTA}`}>{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {e.filas.map((f, i) => (
              <tr key={f}>
                <th scope="row" className="whitespace-nowrap p-1 text-left font-medium text-slate-700 dark:text-slate-200">{f}</th>
                {m.clientes[i].map((n, j) => {
                  const d = m.delta_venta[i]?.[j] ?? null;
                  const intensidad = n / max;
                  return (
                    <td key={j} className="rounded p-1.5 text-right text-slate-800 dark:text-slate-100"
                        style={{ background: n ? `rgba(42,120,214,${(0.06 + 0.4 * intensidad).toFixed(2)})` : undefined }}>
                      {ver === "clientes" ? (n ? numero(n) : "") : n === 0 ? "" : n < POCOS ? <span className={NOTA}>{t("clientesVip.etapa5.menosDe10Corto")}</span> : d === null ? "—" : plataConSigno(d)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.estados.matrizLeer")}</p>
      {m.aviso_pocos && <p className={`mt-1 text-xs ${NOTA}`}>{m.aviso_pocos} {t("clientesVip.estados.menosDe10Es")}</p>}
      {m.aviso && <p className={`mt-1 text-xs ${NOTA}`}>{m.aviso}</p>}
    </div>
  );
}

function MatrizComoLista({ e }: { e: EstadosVip }) {
  const t = useT();
  const [origen, setOrigen] = useState(0);
  const lista = matrizALista(e, origen);
  return (
    <div>
      <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
        <span>{t("clientesVip.estados.de")}</span>
        <select value={origen} onChange={(ev) => setOrigen(Number(ev.target.value))}
                className="min-h-[44px] min-w-0 flex-1 rounded-md border border-slate-200 bg-transparent px-2 text-sm dark:border-slate-700">
          {e.filas.map((f, i) => <option key={f} value={i}>{f} ({numero(e.matriz!.clientes[i].reduce((s, x) => s + x, 0))})</option>)}
        </select>
      </label>
      <p className="mt-3 text-sm font-medium text-slate-900 dark:text-slate-100">{t("clientesVip.estados.pasaronA", { estado: e.filas[origen] })}</p>
      {lista.length ? (
        <ul className="mt-1 divide-y divide-slate-100 text-sm dark:divide-slate-800">
          {lista.map((x) => (
            <li key={x.destino} className="flex items-baseline justify-between gap-3 py-2">
              <span className="text-slate-700 dark:text-slate-200">{x.destino}</span>
              <span className="text-right tabular-nums text-slate-800 dark:text-slate-100">
                {numero(x.clientes)}{x.parte !== null ? <span className={NOTA}> · {numero(x.parte, 1)}%</span> : null}
                <span className={`block text-xs ${NOTA}`}>{x.chica ? t("clientesVip.etapa5.menosDe10") : x.deltaVenta !== null ? t("clientesVip.estados.delta", { monto: plataConSigno(x.deltaVenta) }) : ""}</span>
              </span>
            </li>
          ))}
        </ul>
      ) : <p className={`mt-1 text-sm ${NOTA}`}>{t("clientesVip.estados.nadie")}</p>}
    </div>
  );
}

function Estados({ e }: { e: EstadosVip }) {
  const t = useT();
  const { idioma } = useVip();
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Caja className="lg:col-span-2" titulo={t("clientesVip.estados.matriz")}
            sub={e.anterior ? t("clientesVip.estados.matrizSub", { anterior: mesEn(e.anterior, idioma), mes: mesEn(e.mes, idioma) }) : undefined}>
        {e.motivo && <p className="mb-3 text-sm text-slate-700 dark:text-slate-200">{e.motivo}</p>}
        {e.matriz ? (
          <>
            <div className="hidden md:block"><Matriz e={e} /></div>
            <div className="md:hidden"><MatrizComoLista e={e} /></div>
          </>
        ) : !e.motivo && <p className={`text-sm ${NOTA}`}>{t("clientesVip.estados.sinMatriz")}</p>}
      </Caja>
      {e.esperado && (
        <Caja titulo={t("clientesVip.estados.esperado", { mes: mesEn(e.esperado.mes, idioma) })} estimacion regla={e.regla}>
          <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
            {e.esperado.estados.map((x) => (
              <li key={x.estado} className="flex items-baseline justify-between gap-3 py-1.5">
                <span className="text-slate-700 dark:text-slate-200">{x.estado}</span>
                <span className="text-right tabular-nums text-slate-800 dark:text-slate-100">
                  {numero(x.clientes)}
                  <span className={`block text-xs ${NOTA}`}>
                    {x.desde !== null && x.desde !== undefined && x.hasta !== null && x.hasta !== undefined
                      ? t("clientesVip.estados.rango", { desde: numero(x.desde), hasta: numero(x.hasta) }) : t("clientesVip.estados.sinRango")}
                    {x.hoy !== undefined ? ` · ${t("clientesVip.estados.hoy", { n: numero(x.hoy) })}` : ""}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          {e.esperado.aviso && <p className={`mt-2 text-xs ${NOTA}`}>{e.esperado.aviso}</p>}
          {e.P?.aviso && <p className={`mt-1 text-xs ${NOTA}`}>{e.P.aviso}</p>}
        </Caja>
      )}
      <div className="space-y-4">
        {e.en_juego && (
          <Caja titulo={t("clientesVip.estados.enJuego")} sub={t("clientesVip.estados.enJuegoSub")} estimacion>
            <p className="text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100"><MontoOChico valor={e.en_juego.total} formato={plata} /></p>
            <ul className="mt-2 divide-y divide-slate-100 text-sm dark:divide-slate-800">
              {e.en_juego.filas.map((f) => (
                <li key={f.estado} className="flex items-baseline justify-between gap-3 py-1.5">
                  <span className="text-slate-700 dark:text-slate-200">{f.estado}<span className={`block text-xs ${NOTA}`}>
                    {t("clientesVip.estados.clientesProb", { n: numero(f.clientes), pct: f.probabilidad === null ? "—" : numero(f.probabilidad, 1) })}</span></span>
                  <span className="tabular-nums text-slate-800 dark:text-slate-100"><MontoOChico valor={f.pocos_clientes ? null : f.venta_en_juego} formato={plata} /></span>
                </li>
              ))}
            </ul>
            {e.en_juego.aviso_pocos && <p className={`mt-2 text-xs ${NOTA}`}>{e.en_juego.aviso_pocos}</p>}
          </Caja>
        )}
        {e.prueba_hacia_atras && (
          <Caja titulo={t("clientesVip.estados.prueba")} sub={t("clientesVip.estados.pruebaSub", { n: e.prueba_hacia_atras.meses.length })}>
            <ul className="space-y-1 text-sm">
              {e.prueba_hacia_atras.errores.map((x) => (
                <li key={x.estado} className="flex justify-between gap-3">
                  <span className="text-slate-700 dark:text-slate-200">{x.estado}</span>
                  <span className="tabular-nums text-slate-800 dark:text-slate-100">{x.error_pct === null ? "—" : t("clientesVip.estados.erro", { pct: numero(x.error_pct, 1), n: numero(x.error_medio, 1) })}</span>
                </li>
              ))}
            </ul>
          </Caja>
        )}
      </div>
    </div>
  );
}
