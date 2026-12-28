"use client";
// El Perfil de los clientes VIP (etapa 3, Emilia, 21/12/2026). No es mensual: cómo se reparten los VIP (o los del
// grupo del filtro de arriba) por sucursal principal, canal principal, quintil de gasto, tipo y estado, como estaban
// en el mes que se mira, con sobre cuántos hay dato. Etapa 6 (#14): sexo y edad, con «con dato N de M» y la regla al
// pie; mientras Fidelidad no los suba, cada una con el «Acá va» que manda el servidor (ya vienen en /gestion/perfil:
// ningún pedido nuevo).
// Lo arma el servidor con el perfil del mes (/clientes-vip/gestion/perfil): acá solo se dibuja.
//
// Una sola medida por barra (los clientes, en el azul de los datos), con el número escrito al lado: el ancho es
// relativo al valor más grande de la tarjeta. La venta de 12 meses va escrita, sin barra.
//
// Lo que manda el servidor (los valores, «sobre cuántos», el mes) va en el idioma de la pantalla (revisión del
// 22/12/2026). Si el perfil del mes todavía se arma (409), se dice sin rojo: no es un error de nadie.
//
// Las herramientas (22/12/2026): es la herramienta Perfil, y en su encabezado está «Comparar con otro grupo», que abre
// la ventana de comparar con este grupo como A.
//
// Pedido de Fidelidad (22/12/2026): en el quintil de gasto, el porcentaje es el peso de cada quintil en la venta de los
// clientes VIP (de 12 meses), no la parte de los clientes (punto 2): con quintiles, la parte de los clientes es siempre
// 20%. La barra mide lo mismo. En Estado, al pie, por qué no da lo mismo que «Venta por tipo de cliente» (punto 14).
//
// Las herramientas vuelven (28/12/2026, segunda vuelta; Ivan: «¿no tenemos apartado de perfiles de clientes como
// teníamos antes?… reducir el ruido»): es la herramienta «Perfil de clientes» (/clientes-vip/perfil). A la vista, el
// quintil de gasto y el canal; el tipo, el estado, la sucursal, el sexo y la edad van cerrados, cada uno con su renglón
// (el valor más grande y su parte), y se abren con un clic.
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { GitCompareArrows, Loader2 } from "lucide-react";
import {
  anchos, esAcaVa, etiquetaEn, mesEn, sobreEn, textoDelGrupo, type PerfilVip, type Reparto, type Traducir, type ValorDelReparto,
} from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { AcaVa, Plegable, Seccion, Tarjeta, TarjetaPlegada } from "./Gestion";
import { AcaVaDelServidor } from "./Etapa6Piezas";

const NOTA = "text-slate-500 dark:text-slate-400";
const BARRA = "bg-[#2a78d6] dark:bg-[#3987e5]";

function RepartoTarjeta({ titulo, r, primeros, acaVa, porVenta = false, nota, plegada }: {
  titulo: string; r: Reparto
  /** Cerrada de entrada, con este id (lo secundario del perfil): el renglón dice el valor más grande y su parte. */
  plegada?: string
  /** Cuántos se ven de entrada (el resto, con «Ver las N»). */
  primeros?: number
  /** Lo que falta si el reparto viene con «Acá va» (sin esto, el texto del servidor tal cual). */
  acaVa?: { falta: string; quien: string }
  /** El porcentaje y la barra son la parte de la venta de 12 meses (el quintil de gasto), no la de los clientes. */
  porVenta?: boolean
  /** Una línea más al pie. */
  nota?: string
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const [todas, setTodas] = useState(false);
  if (esAcaVa(r)) {
    const falta = acaVa ? <AcaVa titulo={titulo} falta={acaVa.falta} quien={acaVa.quien} /> : <AcaVaDelServidor titulo={titulo} texto={r.aca_va} clave={r.aca_va_clave} />;
    return plegada ? <Plegable id={plegada} titulo={titulo} resumen={t("clientesVip.perfil.faltaElDato")}>{falta}</Plegable> : falta;
  }
  const visibles = primeros && !todas ? r.valores.slice(0, primeros) : r.valores;
  const ventaTotal = r.valores.reduce((a, v) => a + (v.venta_12m || 0), 0);
  const parteDeLaVenta = (venta: number) => (ventaTotal > 0 ? (100 * (venta || 0)) / ventaTotal : null);
  const w = anchos(visibles.map((v) => (porVenta ? v.venta_12m || 0 : v.clientes)));
  const sub = t("clientesVip.perfil.conDato", { n: numero(r.con_dato), de: numero(r.de) });
  const pie = r.sin_dato.clientes > 0 || r.regla || porVenta || nota ? (
    <>
      {r.sin_dato.clientes > 0 && <span className="block">{t("clientesVip.perfil.sinDato", { etiqueta: etiquetaEn(t, r.sin_dato.etiqueta), n: numero(r.sin_dato.clientes) })}</span>}
      {r.regla && <span className="block">{textoServidor(t, r.regla, r.regla_clave)}</span>}
      {porVenta && <span className="block">{t("clientesVip.perfil.porVentaNota")}</span>}
      {nota && <span className="block">{nota}</span>}
    </>
  ) : undefined;
  const cuerpo = (
    <>
      {visibles.length ? (
        <ul className="space-y-2.5" aria-label={titulo}>
          {visibles.map((v, i) => {
            const parte = porVenta ? parteDeLaVenta(v.venta_12m) : v.pct;
            const pct = parte === null ? "—" : numero(parte, 1);
            const valor = etiquetaEn(t, v.valor);
            const ayuda = t(porVenta ? "clientesVip.perfil.filaPorVenta" : "clientesVip.perfil.fila", { valor, n: numero(v.clientes), pct, plata: plata(v.venta_12m) });
            return (
              <li key={v.valor} title={ayuda} aria-label={ayuda} className="text-sm">
                <div className="flex items-baseline justify-between gap-3">
                  <span className="min-w-0 break-words text-slate-700 dark:text-slate-200">{valor}</span>
                  <span className="whitespace-nowrap tabular-nums text-slate-700 dark:text-slate-200">
                    {t(porVenta ? "clientesVip.perfil.clientesPorVenta" : "clientesVip.perfil.clientes", { n: numero(v.clientes), pct })}
                  </span>
                </div>
                <div className="mt-1 flex items-center gap-3">
                  <span className="relative block h-2 flex-1 overflow-hidden rounded-r bg-slate-100 dark:bg-slate-800" aria-hidden>
                    <span className={`absolute inset-y-0 left-0 rounded-r ${BARRA}`} style={{ width: `${Math.max(w[i], (porVenta ? v.venta_12m : v.clientes) ? 1 : 0)}%` }} />
                  </span>
                  <span className={`w-20 shrink-0 text-right text-[11px] tabular-nums ${NOTA}`}>{plata(v.venta_12m)}</span>
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className={`text-sm ${NOTA}`}>{t("clientesVip.perfil.ninguno")}</p>
      )}
      {primeros && r.valores.length > primeros && (
        <button type="button" onClick={() => setTodas(!todas)} className={`mt-3 text-xs hover:text-slate-800 dark:hover:text-slate-200 ${NOTA}`}>
          {todas ? t("clientesVip.perfil.verMenos") : t("clientesVip.perfil.verTodas", { n: r.valores.length })}
        </button>
      )}
    </>
  );
  if (!plegada) return <Tarjeta titulo={titulo} sub={sub} pie={pie}>{cuerpo}</Tarjeta>;
  // El renglón de la tarjeta cerrada: el valor con más clientes y su parte.
  const mayor = r.valores.reduce<ValorDelReparto | null>((a, v) => (!a || v.clientes > a.clientes ? v : a), null);
  return (
    <TarjetaPlegada id={plegada} titulo={titulo} sub={sub} pie={pie}
                    resumen={mayor ? `${etiquetaEn(t, mayor.valor)}, ${mayor.pct === null ? "—" : `${numero(mayor.pct, 1)}%`}` : null}>
      {cuerpo}
    </TarjetaPlegada>
  );
}

export default function Perfil({ datos, cargando, error, filtrado, espera = false, onComparar, tituloOculto = false }: {
  /** El título ya lo dice la cabecera de la herramienta. */
  tituloOculto?: boolean
  /** El perfil del mes y del filtro de ahora (null mientras llega o si falló). */
  datos: PerfilVip | null
  cargando: boolean
  error: string | null
  filtrado: boolean
  /** El error es que el perfil del mes todavía se arma (409): va sin rojo. */
  espera?: boolean
  /** «Comparar con otro grupo» (abre la ventana): sin él, no va el botón. */
  onComparar?: () => void
}) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const p = datos?.perfil;
  const frase = datos
    ? t("clientesVip.perfil.frase", {
        quienes: filtrado ? t("clientesVip.perfil.grupo", { texto: textoDelGrupo(t, datos.filtro, datos.sucursales) }) : t("clientesVip.perfil.todos"),
        mes: mesEn(datos.mes, i18n.language),
      })
    : null;
  const colorDelError = espera ? "text-amber-800 dark:text-amber-300" : "text-red-700 dark:text-red-400";
  return (
    <Seccion id="perfil" titulo={t("clientesVip.perfil.titulo")} frase={frase} tituloOculto={tituloOculto}>
      <div className="-mt-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        {datos ? <p className="text-xs font-medium text-slate-600 dark:text-slate-300">{sobreEn(t, i18n.language, datos.filtro, filtrado)}</p> : <span />}
        {onComparar && (
          <button type="button" onClick={onComparar}
                  className="inline-flex min-h-[40px] items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800">
            <GitCompareArrows size={15} aria-hidden /> {t("clientesVip.comparar.abrir")}
          </button>
        )}
      </div>
      {!datos && (
        <p className={`flex items-center gap-2 text-sm ${error ? colorDelError : NOTA}`} role={error ? (espera ? "status" : "alert") : "status"}>
          {!error && <Loader2 size={14} className="animate-spin" aria-hidden />}
          {error ?? t("clientesVip.perfil.trayendo")}
        </p>
      )}
      {p && (
        <div className={`space-y-4 transition-opacity ${cargando ? "opacity-60" : ""}`} aria-busy={cargando}>
          {/* A la vista, lo principal: cuánto pesa cada quintil y por dónde compran. */}
          <div className="grid gap-4 lg:grid-cols-2">
            <RepartoTarjeta titulo={t("clientesVip.perfil.quintil")} r={p.quintil} porVenta />
            <RepartoTarjeta titulo={t("clientesVip.perfil.canal")} r={p.canal}
                            acaVa={{ falta: t("clientesVip.perfil.canalFalta"), quien: t("clientesVip.perfil.canalQuien") }} />
          </div>
          {/* Lo demás, cerrado, con el valor más grande en el renglón. */}
          <div className="space-y-3">
            <RepartoTarjeta plegada="perfil-tipo" titulo={t("clientesVip.perfil.tipo")} r={p.tipo} />
            <RepartoTarjeta plegada="perfil-estado" titulo={t("clientesVip.perfil.estado")} r={p.estado} nota={t("clientesVip.perfil.estadoNota")} />
            <RepartoTarjeta plegada="perfil-sucursal" titulo={t("clientesVip.perfil.sucursal")} r={p.sucursal} primeros={8} />
            {/* Etapa 6 (#14): sexo y edad, o el «Acá va» del servidor mientras Fidelidad no los suba. */}
            <RepartoTarjeta plegada="perfil-sexo" titulo={t("clientesVip.perfil.sexo")} r={p.sexo} />
            <RepartoTarjeta plegada="perfil-edad" titulo={t("clientesVip.perfil.edad")} r={p.edad} />
          </div>
        </div>
      )}
    </Seccion>
  );
}
