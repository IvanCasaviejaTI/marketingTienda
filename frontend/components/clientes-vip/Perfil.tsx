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
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { GitCompareArrows, Loader2 } from "lucide-react";
import {
  anchos, esAcaVa, etiquetaEn, mesEn, sobreEn, textoDelGrupo, type PerfilVip, type Reparto, type Traducir, type ValorDelReparto,
} from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { AcaVa, Plegable, Seccion, Tarjeta, TarjetaPlegada } from "./Gestion";
import { AcaVaDelServidor } from "./Etapa6Piezas";
import { Animado, BarraPartida, COLORES_DE_LAS_PARTES, EncabezadoDeSeccion, VerMas, matiz } from "./Tablero";
import { matizDelEstado } from "@/lib/clientes-vip/tablero";

const NOTA = "text-slate-500 dark:text-slate-400";
// Las barras, en el color de la familia de la herramienta (var(--vip-acento): el magenta de «conocer»; el marco lo pone).
const BARRA = "bg-[color:var(--vip-acento,#2a78d6)]";

function RepartoTarjeta({ titulo, r, primeros, acaVa, porVenta = false, nota, plegada, id, forma = "barras", porEstado = false }: {
  titulo: string; r: Reparto
  /** `partida`: un todo en pocas partes (el canal, el sexo) va como una barra partida con su leyenda; con más de cuatro
   *  valores, en barras igual. */
  forma?: "barras" | "partida"
  /** Cada barra, en el color de su estado (Creciendo en verde, Perdido en rojo…: el mismo de la lista de clientes). */
  porEstado?: boolean
  /** Cerrada de entrada, con este id (lo secundario del perfil): el renglón dice el valor más grande y su parte. */
  plegada?: string
  /** El id de la tarjeta cuando va a la vista (un link con su ancla la trae). */
  id?: string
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
  const idResto = useId();
  if (esAcaVa(r)) {
    const falta = acaVa ? <AcaVa titulo={titulo} falta={acaVa.falta} quien={acaVa.quien} /> : <AcaVaDelServidor titulo={titulo} texto={r.aca_va} clave={r.aca_va_clave} />;
    return plegada ? <Plegable id={plegada} titulo={titulo} resumen={t("clientesVip.perfil.faltaElDato")}>{falta}</Plegable> : falta;
  }
  const ventaTotal = r.valores.reduce((a, v) => a + (v.venta_12m || 0), 0);
  const parteDeLaVenta = (venta: number) => (ventaTotal > 0 ? (100 * (venta || 0)) / ventaTotal : null);
  const sub = t("clientesVip.perfil.conDato", { n: numero(r.con_dato), de: numero(r.de) });
  const pie = r.sin_dato.clientes > 0 || r.regla || porVenta || nota ? (
    <>
      {r.sin_dato.clientes > 0 && <span className="block">{t("clientesVip.perfil.sinDato", { etiqueta: etiquetaEn(t, r.sin_dato.etiqueta), n: numero(r.sin_dato.clientes) })}</span>}
      {r.regla && <span className="block">{textoServidor(t, r.regla, r.regla_clave)}</span>}
      {porVenta && <span className="block">{t("clientesVip.perfil.porVentaNota")}</span>}
      {nota && <span className="block">{nota}</span>}
    </>
  ) : undefined;
  const partida = forma === "partida" && r.valores.length > 0 && r.valores.length <= COLORES_DE_LAS_PARTES.length;
  /** Una fila: el nombre, la barra y, a la derecha, los clientes con su parte y, chica, la venta de 12 meses. */
  const fila = (v: ValorDelReparto, ancho: number) => {
    const parte = porVenta ? parteDeLaVenta(v.venta_12m) : v.pct;
    const pct = parte === null ? "—" : numero(parte, 1);
    const valor = etiquetaEn(t, v.valor);
    const ayuda = t(porVenta ? "clientesVip.perfil.filaPorVenta" : "clientesVip.perfil.fila", { valor, n: numero(v.clientes), pct, plata: plata(v.venta_12m) });
    return (
      <li key={v.valor} title={ayuda} aria-label={ayuda} {...(porEstado ? matiz(matizDelEstado(v.valor)) : {})}
          className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 py-1.5 text-sm ${porVenta ? "sm:grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)_11.5rem]" : "sm:grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)_7.5rem]"}`}>
        <span className="flex min-w-0 items-center gap-1.5 font-medium text-slate-800 dark:text-slate-100">
          {porEstado && <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-[color:var(--m-marca)]" />}
          <span className="min-w-0 break-words">{valor}</span>
        </span>
        <span aria-hidden className="relative col-span-2 row-start-2 block h-2.5 overflow-hidden rounded-r-[4px] bg-slate-100 dark:bg-slate-800 sm:col-span-1 sm:row-start-auto">
          <span className={`absolute inset-y-0 left-0 rounded-r-[4px] ${porEstado ? "bg-[color:var(--m-marca)]" : BARRA}`}
                style={{ width: `${Math.max(ancho, (porVenta ? v.venta_12m : v.clientes) ? 1 : 0)}%` }} />
        </span>
        <span className="text-right">
          <span className="block whitespace-nowrap tabular-nums text-slate-800 dark:text-slate-100">
            {t(porVenta ? "clientesVip.perfil.clientesPorVenta" : "clientesVip.perfil.clientes", { n: numero(v.clientes), pct })}
          </span>
          <span className={`block whitespace-nowrap text-xs tabular-nums ${NOTA}`}>{plata(v.venta_12m)}</span>
        </span>
      </li>
    );
  };
  // El ancho de cada barra es relativo al valor más grande de TODA la tarjeta (no cambia al abrir «Ver las N»).
  const todos = anchos(r.valores.map((v) => (porVenta ? v.venta_12m || 0 : v.clientes)));
  const cuerpo = (
    <>
      {!r.valores.length ? (
        <p className={`text-sm ${NOTA}`}>{t("clientesVip.perfil.ninguno")}</p>
      ) : partida ? (
        <BarraPartida etiqueta={titulo} partes={r.valores.map((v) => ({
          clave: v.valor, nombre: etiquetaEn(t, v.valor), valor: v.clientes,
          texto: `${t("clientesVip.perfil.clientes", { n: numero(v.clientes), pct: v.pct === null ? "—" : numero(v.pct, 1) })} · ${plata(v.venta_12m)}`,
        }))} />
      ) : (
        <>
          <ul className="divide-y divide-slate-200 dark:divide-slate-700/80" aria-label={titulo}>
            {(primeros ? r.valores.slice(0, primeros) : r.valores).map((v, i) => fila(v, todos[i]))}
          </ul>
          {primeros && r.valores.length > primeros && (
            <>
              <Animado abierto={todas} id={idResto}>
                <ul className="divide-y divide-slate-200 border-t border-slate-200 dark:divide-slate-700/80 dark:border-slate-700/80">
                  {r.valores.slice(primeros).map((v, i) => fila(v, todos[primeros + i]))}
                </ul>
              </Animado>
              <VerMas className="mt-3" abierto={todas} onCambio={setTodas} controla={idResto}
                      abrir={t("clientesVip.perfil.verTodas", { n: r.valores.length })} cerrar={t("clientesVip.perfil.verMenos")} />
            </>
          )}
        </>
      )}
    </>
  );
  if (!plegada) return <Tarjeta id={id} className="scroll-mt-20" titulo={titulo} sub={sub} pie={pie}>{cuerpo}</Tarjeta>;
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
        <div data-vip-perfil className={`space-y-6 transition-opacity ${cargando ? "opacity-60" : ""}`} aria-busy={cargando}>
          {/* A la vista, lo principal: cuánto pesa cada quintil y, al lado, por dónde compran y el sexo (dos barras
              partidas, cortas). */}
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <RepartoTarjeta titulo={t("clientesVip.perfil.quintil")} r={p.quintil} porVenta />
            <div className="space-y-4">
              <RepartoTarjeta forma="partida" titulo={t("clientesVip.perfil.canal")} r={p.canal}
                              acaVa={{ falta: t("clientesVip.perfil.canalFalta"), quien: t("clientesVip.perfil.canalQuien") }} />
              {/* Etapa 6 (#14): el sexo, o el «Acá va» del servidor mientras Fidelidad no lo suba. */}
              <RepartoTarjeta forma="partida" id="perfil-sexo" titulo={t("clientesVip.perfil.sexo")} r={p.sexo} />
            </div>
          </div>
          {/* Lo demás, cerrado, con el valor más grande en el renglón. */}
          <div className="space-y-3">
            <EncabezadoDeSeccion titulo={t("clientesVip.tablero.perfil.masCortes")} />
            <RepartoTarjeta plegada="perfil-tipo" titulo={t("clientesVip.perfil.tipo")} r={p.tipo} />
            <RepartoTarjeta porEstado plegada="perfil-estado" titulo={t("clientesVip.perfil.estado")} r={p.estado} nota={t("clientesVip.perfil.estadoNota")} />
            <RepartoTarjeta plegada="perfil-sucursal" titulo={t("clientesVip.perfil.sucursal")} r={p.sucursal} primeros={8} />
            {/* Etapa 6 (#14): la edad, o el «Acá va» del servidor mientras Fidelidad no la suba. */}
            <RepartoTarjeta plegada="perfil-edad" titulo={t("clientesVip.perfil.edad")} r={p.edad} />
          </div>
        </div>
      )}
    </Seccion>
  );
}
