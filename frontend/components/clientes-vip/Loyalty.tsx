"use client";
// Clientes VIP · Loyalty (etapa 6, tarjeta #16 de Fidelidad, 22/12/2026): los puntos y los canjes de los VIP, si los
// que canjean siguen comprando y cuántos están en Salesforce con la marca VIP. Tres partes, con salto desde la barra:
// Puntos y canjes, ¿Los que canjean se quedan? y En Salesforce.
//
// Al abrirse pide Loyalty (por mes, filtro y vuelta) y el estado de Salesforce, en paralelo y una sola vez (useEtapa6).
// Sin Loyalty cargado, «Puntos y canjes» es un «Acá va» con «Cargar archivo» (abre la ventana ya en Loyalty); «En
// Salesforce» se ve igual, porque es independiente. «Calculando», «falló» y «desactualizado», como en Selección.
// Con el filtro general, el grupo al lado de todos los VIP con la misma medida (si el grupo es chico, solo el aviso).
// «Sincronizar» (solo con permiso de carga) lee Salesforce: nada de acá escribe en Marketing Cloud. Sin la conexión, el
// «Acá va» dice que la conecta Ivan. Textos en clientesVip.etapa6.loyalty (es, en y pt); lo del servidor tal cual.
//
// Lo que encontraron la prueba y la revisión (23/12/2026): los meses en palabras («nov 26», no «2026-11»); en el celular
// también se ven los puntos ganados y canjeados; «¿Se quedan?» habla de puntos porcentuales (no de puntos de Loyalty),
// va de Q5 a Q1 como el resto y el gráfico tiene su escala (el 0 y los extremos); un quintil con menos de 10 de un lado
// dice solo cuántos son; después de «Sincronizar», el botón vuelve cuando el servidor termina y, si falló, se dice
// (sin nombres técnicos); y un recálculo que falló encima de uno anterior se ve.
import { useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";
import { clientesVipEtapa6Api } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { mesCorto, numero, plata, type LoyaltyVip, type SalesforceVip } from "@/lib/clientes-vip/tipos";
import {
  conSigno, enOrden, falloConLoAnterior, fechaEnMontevideo, mesesEnPalabras, pct, puedeFaltarElPermiso, queMostrar, textoDelRango,
} from "@/lib/clientes-vip/etapa6";
import { CAJA } from "./Piezas";
import { Seccion } from "./Gestion";
import { AcaVaDelServidor, AlPie, BOTON_CHICO, Cifra, EstadoDelCalculo, FUERTE, NOTA, RotuloEstimacion, TEXTO } from "./Etapa6Piezas";
import { useAncla, useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.loyalty";
const TH = `py-1.5 pl-2 text-right font-normal first:pl-0 first:text-left sm:pl-3`;
const TD = "whitespace-nowrap py-2 pl-2 text-right tabular-nums first:pl-0 first:text-left sm:pl-3";

/** «2025-01 a 2025-06» (como manda el servidor la base y el después) en palabras. */
function rangoDeMeses(t: ReturnType<typeof useVip>["t"], texto: string | undefined, idioma: string): string {
  if (!texto) return "";
  const [a, b] = texto.split(" a ");
  return mesesEnPalabras(t, a, b ?? a, idioma);
}

function PuntosYCanjes({ d }: { d: LoyaltyVip }) {
  const { t, idioma, hay } = useVip();
  const meses = [...(d.meses ?? [])].reverse();
  const c = d.cobertura;
  const gr = d.grupo;
  const todos = d.todos_los_vip;
  return (
    <div className={`${CAJA} p-5`}>
      {c && (
        <p className={`text-sm ${TEXTO}`}>
          {t(`${K}.cobertura`, { desde: mesEn(c.desde, idioma), hasta: mesEn(c.hasta, idioma), n: numero(c.meses) })}
          {c.faltan.length > 0 && <span className="block text-amber-800 dark:text-amber-300">{t(`${K}.faltan`, { meses: c.faltan.map(mesCorto).join(", ") })}</span>}
          {c.pct !== null && <span className={`block text-xs ${NOTA}`}>{t(`${K}.socios`, { n: numero(c.socios_vip), de: numero(c.vip), pct: pct(c.pct) })}</span>}
        </p>
      )}
      {/* Con el filtro: el grupo al lado de todos los VIP, con la misma medida y los mismos meses. */}
      {hay && gr && (
        <div className="mt-4 rounded-md bg-slate-50 p-3 text-sm dark:bg-slate-800/60">
          {gr.aviso ? <p className={TEXTO}>{textoServidor(t, gr.aviso, gr.aviso_clave)}</p> : (
            <p className={TEXTO}>{t(`${K}.grupo`, {
              a: pct(gr.pct_que_canjeo), b: pct(todos?.pct_que_canjeo), desde: gr.desde ? mesEn(gr.desde, idioma) : "—",
              hasta: gr.hasta ? mesEn(gr.hasta, idioma) : "—" })}</p>
          )}
          <p className={`mt-1 text-xs ${NOTA}`}>{gr.sobre}</p>
        </div>
      )}
      {meses.length > 0 ? (
        // Las cinco columnas también en el celular (antes se escondían los puntos ganados y canjeados, que es justo lo
        // que dice la frase de arriba), más apretadas; si no entran, la tabla se corre adentro de la tarjeta. Con lugar
        // a la derecha para la burbuja de Valentina, que no tapa la última columna.
        <div className="mt-4 overflow-x-auto md:pr-16">
          <table className="w-full text-xs sm:text-sm">
            <caption className="sr-only">{t(`${K}.titulo`)}</caption>
            <thead>
              <tr className={`text-xs ${NOTA}`}>
                <th scope="col" className={TH}>{t(`${K}.col.mes`)}</th>
                <th scope="col" className={TH}>{t(`${K}.col.ganados`)}</th>
                <th scope="col" className={TH}>{t(`${K}.col.canjeados`)}</th>
                <th scope="col" className={TH}>{t(`${K}.col.canjes`)}{d.canjes_aproximados ? " ≈" : ""}</th>
                <th scope="col" className={TH}>{t(`${K}.col.pctActivos`)}</th>
              </tr>
            </thead>
            <tbody className={`divide-y divide-slate-200 dark:divide-slate-700/80 ${TEXTO}`}>
              {meses.map((m) => (
                <tr key={m.mes}>
                  <td className={TD}>{mesCorto(m.mes)}</td>
                  <td className={TD}>{numero(m.puntos_ganados)}</td>
                  <td className={TD}>{numero(m.puntos_canjeados)}</td>
                  <td className={TD}>{numero(m.canjes)}</td>
                  <td className={TD}>{pct(m.pct_activos_que_canjearon)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className={`mt-4 text-sm ${NOTA}`}>{t(`${K}.sinMeses`)}</p>}
      <AlPie>
        {d.canjes_aproximados && <p className="text-amber-800 dark:text-amber-300">≈ {d.canjes_aproximados.aviso}</p>}
        <p>{t(`${K}.pctActivosQueEs`)}</p>
        {hay && gr?.regla && <p>{textoServidor(t, gr.regla, gr.regla_clave)}</p>}
      </AlPie>
    </div>
  );
}

/** Una fila por quintil con su diferencia en puntos porcentuales y su rango: el punto y el intervalo, con el 0 marcado
 *  (dataviz: marcas finas, un solo color, la línea del 0 en gris; el número también escrito). Arriba, la escala: el
 *  0 y los extremos redondeados, en puntos porcentuales (antes, una rayita gris sin rótulo). */
function PuntoEIntervalo({ filas }: {
  filas: { clave: string; nombre: string; valor: number | null; rango: [number | null, number | null]; detalle: string }[]
}) {
  const { t } = useVip();
  const xs = filas.flatMap((f) => [f.valor, ...f.rango]).filter((x): x is number => x !== null && Number.isFinite(x));
  const paso = Math.max(5, Math.ceil(Math.max(1, ...xs.map(Math.abs)) / 4 / 5) * 5);
  const min = Math.floor(Math.min(0, ...xs) / paso) * paso;
  const max = Math.ceil(Math.max(0, ...xs) / paso) * paso;
  const ancho = max - min || 1;
  const pos = (x: number) => `${(100 * (x - min)) / ancho}%`;
  const marcas = [min, ...(min < 0 && max > 0 ? [0] : []), max].filter((x, i, a) => a.indexOf(x) === i);
  const grilla = "grid grid-cols-[3rem_minmax(0,1fr)] items-center gap-x-3 gap-y-1 sm:grid-cols-[3rem_minmax(0,1fr)_minmax(0,14rem)]";
  return (
    <ul className="space-y-3">
      <li aria-hidden className={grilla}>
        <span />
        <span className={`relative block h-4 text-[12px] tabular-nums ${NOTA}`} title={t(`${K}.seQuedan.eje`)}>
          {marcas.map((x) => (
            <span key={x} className={`absolute top-0 ${x === min ? "" : x === max ? "-translate-x-full" : "-translate-x-1/2"}`} style={{ left: pos(x) }}>
              {x === 0 ? "0" : conSigno(x, 0)}
            </span>
          ))}
        </span>
      </li>
      {filas.map((f) => {
        const [a, b] = f.rango[0] !== null && f.rango[1] !== null ? enOrden([f.rango[0], f.rango[1]]) : [null, null];
        return (
          <li key={f.clave} className={grilla}>
            <span className={`text-sm font-medium ${TEXTO}`}>{f.nombre}</span>
            <span className="relative block h-5" aria-hidden>
              <span className="absolute inset-y-0 w-px bg-slate-400 dark:bg-slate-500" style={{ left: pos(0) }} />
              {a !== null && b !== null && (
                <span className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded bg-[#2a78d6] dark:bg-[#3987e5]" style={{ left: pos(a), width: `${(100 * (b - a)) / ancho}%` }} />
              )}
              {f.valor !== null && (
                <span className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#2a78d6] ring-2 ring-white dark:bg-[#3987e5] dark:ring-slate-900" style={{ left: pos(f.valor) }} />
              )}
            </span>
            <span className={`col-span-2 text-xs leading-snug sm:col-span-1 ${NOTA}`}>{f.detalle}</span>
          </li>
        );
      })}
    </ul>
  );
}

function SeQuedan({ d }: { d: LoyaltyVip }) {
  const { t, idioma, carga, setCargando } = useVip();
  const c = d.canje_y_permanencia;
  if (!c) return null;
  if (c.aca_va) {
    return (
      <AcaVaDelServidor texto={c.aca_va} clave={c.aca_va_clave} params={c.aca_va_params}>
        <p className={`basis-full text-sm ${NOTA}`}>{t(`${K}.seQuedan.alcanza`)}</p>
        {carga && <button type="button" onClick={() => setCargando("loyalty")} className={BOTON_CHICO}>{t("clientesVip.etapa6.cargarArchivo")}</button>}
      </AcaVaDelServidor>
    );
  }
  const p = c.ponderada;
  // Puntos porcentuales (no los puntos de Loyalty de la tabla de arriba).
  const puntos = (x: number | null | undefined) => (x === null || x === undefined ? "—" : t("clientesVip.etapa6.puntosPorcentuales", { n: conSigno(x) }));
  // De Q5 (los que más gastan) a Q1, como en el resto de Clientes VIP.
  const filas = [...(c.por_quintil ?? [])].sort((a, b) => b.quintil - a.quintil).map((q) => ({
    clave: String(q.quintil), nombre: `Q${q.quintil}`, valor: q.pocos ? null : q.diferencia_puntos ?? null,
    rango: (q.pocos ? [null, null] : q.rango_puntos ?? [null, null]) as [number | null, number | null],
    // Con menos de 10 de un lado, solo cuántos son (la regla de la etapa).
    detalle: q.pocos ? t(`${K}.seQuedan.pocos`, { c: numero(q.canjearon), n: numero(q.no_canjearon) }) : [
      puntos(q.diferencia_puntos),
      q.rango_puntos && q.rango_puntos[0] !== null && q.rango_puntos[1] !== null
        ? `(${textoDelRango(t, [q.rango_puntos[0], q.rango_puntos[1]], 1, "")})` : "",
      t(`${K}.seQuedan.lados`, { c: numero(q.canjearon), s: pct(q.siguieron_canje_pct), n: numero(q.no_canjearon), sn: pct(q.siguieron_sin_canje_pct) }),
    ].filter(Boolean).join(" "),
  }));
  return (
    <div className={`${CAJA} p-5`}>
      {c.base && c.despues && (
        <p className={`text-sm ${TEXTO}`}>{t(`${K}.seQuedan.como`, { base: rangoDeMeses(t, c.base, idioma), despues: rangoDeMeses(t, c.despues, idioma), n: numero(c.clientes), c: numero(c.canjearon) })}</p>
      )}
      {p ? (
        <div className="mt-3">
          <p className={`text-xs ${NOTA}`}>{t(`${K}.seQuedan.ponderada`)}</p>
          <p className={`mt-1 text-2xl font-semibold ${FUERTE}`}>{puntos(p.diferencia_puntos)}</p>
          {p.rango_puntos[0] !== null && p.rango_puntos[1] !== null && (
            <p className={`text-sm ${NOTA}`}>{textoDelRango(t, [p.rango_puntos[0], p.rango_puntos[1]], 1, "")} {t(`${K}.seQuedan.puntosDe`)}</p>
          )}
          {p.rango_venta && (
            <p className={`mt-1 text-sm ${NOTA}`}>{t(`${K}.seQuedan.venta`, {
              valor: p.diferencia_venta === undefined ? "—" : plata(p.diferencia_venta), a: plata(enOrden(p.rango_venta)[0]), b: plata(enOrden(p.rango_venta)[1]) })}</p>
          )}
        </div>
      ) : c.sin_ponderada ? <p className={`mt-3 text-sm ${TEXTO}`}>{c.sin_ponderada}</p> : null}
      {filas.length > 0 && (
        <div className="mt-5">
          <p className={`mb-2 text-xs ${NOTA}`}>{t(`${K}.seQuedan.porQuintil`)}</p>
          <PuntoEIntervalo filas={filas} />
        </div>
      )}
      <AlPie><p>{textoServidor(t, c.regla, c.regla_clave)}</p></AlPie>
    </div>
  );
}

function EnSalesforce({ sf }: { sf: SalesforceVip }) {
  const v = useVip();
  const { t, idioma, carga, e6 } = v;
  // «lanzada» guarda el estado que se veía al tocar «Sincronizar»: con la respuesta siguiente del servidor (que se mira
  // cada 20 s mientras corre), el botón vuelve solo. Antes quedaba en «Sincronizando…» para siempre y el fallo no se veía.
  const [sinc, setSinc] = useState<{ paso: "enviando" } | { paso: "lanzada"; antes: SalesforceVip } | { paso: "detalle"; texto: string } | null>(null);
  async function sincronizar() {
    setSinc({ paso: "enviando" });
    try {
      await clientesVipEtapa6Api.sincronizarSalesforce();
      setSinc({ paso: "lanzada", antes: sf });
      e6.recargarSalesforce();
    } catch (e) {
      setSinc({ paso: "detalle", texto: extractErrorDetail(e, t(`${K}.sf.noSeLanzo`)) });
    }
  }
  const x = sf.cruce;
  const corriendo = sf.corriendo || (sinc?.paso === "lanzada" && sinc.antes === sf);
  const fallo = sf.ultima?.estado === "fallo" ? sf.ultima.error : null;
  return (
    <div className="space-y-4">
      {!sf.configurada && <AcaVaDelServidor texto={t(`${K}.sf.sinConexion`)} />}
      {sf.configurada && sf.aca_va && <AcaVaDelServidor compacto texto={sf.aca_va} clave={sf.aca_va_clave} />}
      {sf.aviso && <p className="text-sm text-amber-800 dark:text-amber-300">{sf.aviso}</p>}
      {x && (
        <div className={`${CAJA} p-5`}>
          <div className="grid gap-5 sm:grid-cols-3">
            <Cifra titulo={t(`${K}.sf.conLaMarca`)} valor={numero(x.nuestros_con_la_marca)}>
              <p>{t(`${K}.sf.deLosNuestros`, { n: numero(x.nuestros_vip) })}</p>
            </Cifra>
            <Cifra titulo={t(`${K}.sf.sinCedula`)} valor={numero(x.nuestros_sin_cedula)}><p>{t(`${K}.sf.sinCedulaNota`)}</p></Cifra>
            <Cifra titulo={t(`${K}.sf.conCedulaSinCruce`)} valor={numero(x.nuestros_con_cedula_sin_cruce)}><p>{t(`${K}.sf.conCedulaSinCruceNota`)}</p></Cifra>
          </div>
          <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-3 border-t border-slate-200 pt-4 text-sm dark:border-slate-700 sm:grid-cols-3">
            {([
              ["socios", x.socios_vip_en_salesforce], ["cruzan", x.cruzan], ["ambiguos", x.ambiguos],
              ["sinDocumento", x.sin_documento], ["documentoInvalido", x.documento_invalido], ["leidos", x.contactos_leidos],
            ] as const).map(([k, n]) => (
              <div key={k}><dt className={`text-xs ${NOTA}`}>{t(`${K}.sf.${k}`)}</dt><dd className={`tabular-nums ${FUERTE}`}>{numero(n)}</dd></div>
            ))}
          </dl>
          <p className={`mt-2 text-xs ${NOTA}`}>{t(`${K}.sf.porCampo`, { d: numero(x.por_campo.documento), c: numero(x.por_campo.contact_key), e: numero(x.por_campo.external_id) })}</p>
          {x.parcial && <p className="mt-2 text-sm text-amber-800 dark:text-amber-300">{t(`${K}.sf.parcial`)}</p>}
          {x.tickets.length > 0 && (
            <div className="mt-5 overflow-x-auto">
              <p className={`mb-1 text-xs ${NOTA}`}>{t(`${K}.sf.tickets`)}</p>
              <table className="w-full text-sm">
                <thead>
                  <tr className={`text-xs ${NOTA}`}>
                    <th scope="col" className={TH}>{t(`${K}.col.mes`)}</th>
                    <th scope="col" className={TH}>{t(`${K}.sf.col.tickets`)}</th>
                    <th scope="col" className={`${TH} hidden sm:table-cell`}>{t(`${K}.sf.col.total`)}</th>
                    <th scope="col" className={`${TH} hidden sm:table-cell`}>{t(`${K}.sf.col.puntos`)}</th>
                    <th scope="col" className={TH}>{t(`${K}.sf.col.parte`)}</th>
                  </tr>
                </thead>
                <tbody className={`divide-y divide-slate-200 dark:divide-slate-700/80 ${TEXTO}`}>
                  {x.tickets.map((f) => ("aviso" in f ? (
                    <tr key={f.mes}>
                      <td className={TD}>{mesCorto(f.mes)}</td>
                      <td colSpan={4} className={`py-2 pl-3 text-xs ${NOTA}`}>{t(`${K}.sf.clientes`, { n: numero(f.clientes) })} · {textoServidor(t, f.aviso, f.aviso_clave)}</td>
                    </tr>
                  ) : (
                    <tr key={f.mes}>
                      <td className={TD}>{mesCorto(f.mes)}</td>
                      <td className={TD}>{numero(f.tickets)}</td>
                      <td className={`${TD} hidden sm:table-cell`}>{plata(f.total)}</td>
                      <td className={`${TD} hidden sm:table-cell`}>{numero(f.puntos)}</td>
                      <td className={`${TD} whitespace-normal`}>
                        {f.pct_de_la_venta_vip ? t(`${K}.sf.parte`, { rango: textoDelRango(t, f.pct_de_la_venta_vip.rango) }) : "—"}
                      </td>
                    </tr>
                  )))}
                </tbody>
              </table>
            </div>
          )}
          <AlPie>
            <p>{textoServidor(t, x.regla_marca, x.regla_marca_clave)}</p>
            {x.tickets.length > 0 && <p><span className="font-semibold">{t("clientesVip.estimacion")}.</span> {textoServidor(t, x.regla_tickets, x.regla_tickets_clave)}</p>}
          </AlPie>
        </div>
      )}
      {sf.configurada && !x && !sf.aca_va && <p className={`text-sm ${NOTA}`}>{t(`${K}.sf.nuncaSincronizo`)}</p>}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        {carga && sf.configurada && (
          <button type="button" onClick={sincronizar} disabled={corriendo || sinc?.paso === "enviando"} className={BOTON_CHICO}>
            {corriendo || sinc?.paso === "enviando" ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <RefreshCw size={14} aria-hidden />}
            {t(corriendo ? `${K}.sf.sincronizando` : `${K}.sf.sincronizar`)}
          </button>
        )}
        {sf.ultima?.terminado && (
          <span className={`text-xs ${NOTA}`}>{t(`${K}.sf.ultima`, { fecha: fechaEnMontevideo(sf.ultima.terminado, idioma) ?? "—", estado: t(`${K}.sf.estado.${sf.ultima.estado}`, { defaultValue: sf.ultima.estado }) })}</span>
        )}
      </div>
      {sinc?.paso === "detalle" && <p role="alert" className={`text-sm ${TEXTO}`}>{sinc.texto}</p>}
      {fallo && !corriendo && (
        // Sin nombres técnicos: si fue el permiso del paquete, eso; si no, el motivo que manda el servidor.
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {puedeFaltarElPermiso(fallo) ? t(`${K}.sf.faltaPermiso`) : t(`${K}.sf.fallo`, { error: fallo })}
        </p>
      )}
      <p className={`text-xs ${NOTA}`}>{t(`${K}.sf.soloLee`)}</p>
    </div>
  );
}

export default function Loyalty() {
  const v = useVip();
  const { t, carga, e6 } = v;
  const l = e6.loyalty;
  const d = l.datos;
  const que = !d && l.error ? "error" : queMostrar(d);
  const sf = e6.salesforce;
  useAncla(!!d || !!sf.datos);
  // 409 con el filtro de sexo o edad: el mes se está rearmando (sin rojo, se vuelve a mirar solo).
  const espera = l.status === 409;
  // El último cálculo falló y quedó lo anterior: se ve, tenue, con el aviso y «Volver a calcular» (quien carga).
  const conLoAnterior = falloConLoAnterior(d, !!d?.meses);
  const tenue = que === "desactualizado" || conLoAnterior || (!l.alDia && !!d);
  const seVe = !!d && (que === "listo" || que === "desactualizado" || conLoAnterior);

  return (
    <div className="space-y-10">
      <Seccion id="puntos-y-canjes" titulo={t(`${K}.titulo`)} frase={t(`${K}.frase`)}>
        {que === "aca_va" && d?.aca_va && (
          <AcaVaDelServidor texto={d.aca_va} clave={d.aca_va_clave}>
            {carga && <button type="button" onClick={() => v.setCargando("loyalty")} className={BOTON_CHICO}>{t("clientesVip.etapa6.cargarArchivo")}</button>}
          </AcaVaDelServidor>
        )}
        {espera && l.error ? (
          <p role="status" className="text-sm text-amber-800 dark:text-amber-300">{l.error} {t("clientesVip.etapa6.seVuelveAMirar")}</p>
        ) : (
          <>
            {que !== "aca_va" && que !== "listo" && (
              <EstadoDelCalculo que={que} mensaje={d?.mensaje} error={l.error} onReintentar={e6.reintentarLoyalty}
                                onVolverACalcular={carga ? () => e6.recalcular("loyalty") : undefined} />
            )}
            {d && l.error && que !== "error" && <EstadoDelCalculo que="error" error={l.error} onReintentar={e6.reintentarLoyalty} />}
          </>
        )}
        {d && seVe && (
          <div className={`transition-opacity ${tenue ? "opacity-60" : ""}`} aria-busy={tenue}><PuntosYCanjes d={d} /></div>
        )}
      </Seccion>

      {d && seVe && d.canje_y_permanencia && (
        <section id="se-quedan" aria-labelledby="se-quedan-titulo" className="scroll-mt-20 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <h2 id="se-quedan-titulo" className={`text-lg font-semibold ${FUERTE}`}>{t(`${K}.seQuedan.titulo`)}</h2>
              <p className="mt-1 max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t(`${K}.seQuedan.frase`)}</p>
            </div>
            {!d.canje_y_permanencia.aca_va && <RotuloEstimacion />}
          </div>
          <div className={`transition-opacity ${tenue ? "opacity-60" : ""}`}><SeQuedan d={d} /></div>
        </section>
      )}

      <Seccion id="salesforce" titulo={t(`${K}.sf.titulo`)} frase={t(`${K}.sf.frase`)}>
        {!sf.datos && sf.error && <EstadoDelCalculo que="error" error={sf.error} onReintentar={e6.recargarSalesforce} />}
        {!sf.datos && !sf.error && <EstadoDelCalculo que="cargando" />}
        {sf.datos && <EnSalesforce sf={sf.datos} />}
      </Seccion>
    </div>
  );
}
