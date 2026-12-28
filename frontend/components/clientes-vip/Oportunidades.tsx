"use client";
// Clientes VIP · Oportunidades (23/12/2026, etapa 5): para crecer, no para recuperar (eso queda en Qué hacer). Qué
// ofrecerle a cada cliente (no es una promoción), lo que compran de menos, cuánto podrían gastar (el techo, que NO es lo
// que gastan afuera), la billetera si alguien la cargó (siempre con su fuente) y la primera compra y los productos
// puente. Con el filtro general. Al abrirse pide /ofertas y /oportunidades a la vez (guardadas por mes, filtro y
// vuelta); el detalle de una categoría (su ventana) y la lista para accionar (el CSV, que queda en la auditoría) se
// piden solo cuando se tocan. Lo de pocos clientes dice «menos de 10 clientes», nunca un monto.
//
// Lo que encontró la prueba de Fidelidad (23/12/2026): «A cuántos clientes» por tipo cuenta clientes (el servidor), la
// pastilla dice qué mide («La compraría igual: Baja», que no es cuán buena es la oferta), «sin oferta» sin medir o la
// billetera sin coincidencias ya no dicen «menos de 10 clientes», «Cuánto valen» no repite la regla y «Por categoría»
// la lleva al pie, los productos puente y las primeras compras muestran las primeras y «Ver las N» (la página medía
// 6.277 px a 1366), y la ventana de una categoría trae qué ofrecer adentro (subcategorías y producto) y dice lo que no
// tiene, con solo las reglas de lo que muestra.
//
// Menos ruido (28/12/2026, segunda vuelta): a la vista queda «Qué ofrecer»; «Dónde crecer» y «Primera compra y puentes»
// van cerrados, cada uno con su renglón, y /oportunidades se pide recién cuando se abre uno de los dos (antes, siempre
// al entrar).
import { useState } from "react";
import { ChevronRight, Download, Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import {
  TIPOS_DE_OFERTA, esGrupoChico, montoOChico, type Billetera, type CategoriaDeOfertas, type GrupoChico, type OfertasVip,
  type OportunidadCategoriaVip, type OportunidadesVip, type PrimeraCompra, type PuentesDeUnaCategoria, type Techo,
} from "@/lib/clientes-vip/etapa5";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { mesEn, type Filtro } from "@/lib/clientes-vip/filtro";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import Ventana from "@/components/ui/Ventana";
import { usePedidoE5, useVip } from "./ProveedorVip";
import { CATEGORIAS_EN_CELULAR, SUBCATEGORIAS_EN_CELULAR, ocultaEnCelular } from "@/lib/clientes-vip/etapa5";
import { MATIZ_DE_LA_OFERTA, matizDelNivel } from "@/lib/clientes-vip/tablero";
import {
  AcaVaE5, AvisoGrupoChico, BotonCargar, Caja, LINK, MontoOChico, NOTA, SegunElPedido, useClavesE5, useT,
} from "./Etapa5Comun";
import { Desplegable, Estimacion, NoSeFiltra, Plegable, Seccion } from "./Gestion";
import { Animado, Chip, EncabezadoDeSeccion, Indicador, TARJETA, VerMas, matiz } from "./Tablero";

/** Las dos partes que van cerradas de entrada (sus id: un link con su ancla las abre). */
const CERRADAS = ["donde-crecer", "primera-compra"] as const;

/** Los dos pedidos de Oportunidades: /ofertas sale al abrirse la herramienta; /oportunidades, cuando se abre una de las
 *  dos partes que lo usan (`conOportunidades`). */
export function usePedidosOportunidades(conOportunidades = true) {
  const { mes, filtro, hay } = useVip();
  const k = useClavesE5();
  const t = useT();
  const f = hay ? filtro : null;
  const ofertas = usePedidoE5<OfertasVip | GrupoChico>(k.ofertas, () => clientesVipApi.ofertas(mes, f), t("clientesVip.ofertas.noSeTrajo"));
  const oportunidades = usePedidoE5<OportunidadesVip | GrupoChico>(conOportunidades ? k.oportunidades : null, () => clientesVipApi.oportunidades(mes, f), t("clientesVip.oportunidades.noSeTrajo"));
  return { ofertas, oportunidades };
}

export default function Oportunidades() {
  const t = useT();
  const { abiertos } = useVip();
  const { ofertas, oportunidades } = usePedidosOportunidades(CERRADAS.some((id) => abiertos.has(id)));
  const chico = [ofertas.r?.datos, oportunidades.r?.datos].find((x) => esGrupoChico(x)) as GrupoChico | undefined;
  if (chico) return <AvisoGrupoChico g={chico} />;
  return (
    <div className="space-y-6">
      {/* A la vista, lo principal: qué ofrecerle a cada cliente. */}
      <Seccion nivel={3} id="que-ofrecer" titulo={t("clientesVip.ofertas.titulo")} frase={t("clientesVip.ofertas.frase")}>
        <SegunElPedido p={ofertas}>{(o) => (esGrupoChico(o) ? <AvisoGrupoChico g={o} /> : <QueOfrecer o={o} />)}</SegunElPedido>
      </Seccion>
      {/* Lo demás, cerrado: se pide y se dibuja al abrirlo. */}
      <div className="space-y-3">
        <Plegable id="donde-crecer" titulo={t("clientesVip.oportunidades.dondeCrecer")} resumen={t("clientesVip.oportunidades.dondeCrecerResumen")}>
          <p className={`max-w-4xl text-sm leading-relaxed ${NOTA}`}>{t("clientesVip.oportunidades.dondeCrecerFrase")}</p>
          <SegunElPedido p={oportunidades}>{(o) => (esGrupoChico(o) ? <AvisoGrupoChico g={o} /> : <DondeCrecer o={o} />)}</SegunElPedido>
        </Plegable>
        <Plegable id="primera-compra" titulo={t("clientesVip.oportunidades.primeraTitulo")} resumen={t("clientesVip.oportunidades.primeraResumen")}>
          <p className={`max-w-4xl text-sm leading-relaxed ${NOTA}`}>{t("clientesVip.oportunidades.primeraFrase")}</p>
          <SegunElPedido p={oportunidades}>{(o) => (esGrupoChico(o) ? <AvisoGrupoChico g={o} /> : <PrimerasYPuentes o={o} />)}</SegunElPedido>
        </Plegable>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Qué ofrecer
// ---------------------------------------------------------------------------

/** La probabilidad de que la compre SIN oferta, como etiqueta y con su nombre: «La compraría igual: Baja» (o «Sin
 *  medir»). Antes decía solo «Alta» y se leía como «la mejor oferta»: es al revés, una «Baja» es la que más puede sumar
 *  si se ofrece. Todas con el mismo peso (ninguna se destaca). */
export function Confianza({ nivel, sinMedir = false }: { nivel: string | null; sinMedir?: boolean }) {
  const t = useT();
  const ayuda = t("clientesVip.ofertas.nivelPillAyuda");
  if (!nivel || sinMedir) {
    return <span title={ayuda} className="inline-flex whitespace-nowrap rounded-full border border-dashed border-slate-400 px-2 py-0.5 text-xs text-slate-600 dark:border-slate-500 dark:text-slate-300">{t("clientesVip.ofertas.nivelPill", { nivel: t("clientesVip.ofertas.sinMedir") })}</span>;
  }
  // Con color (tablero.ts, matizDelNivel): «Baja» es donde la oferta más puede sumar (verde); «Media», ámbar; «Alta»
  // (la compraría igual), gris. La palabra va siempre escrita.
  return <Chip m={matizDelNivel(nivel)} titulo={ayuda}>{t("clientesVip.ofertas.nivelPill", { nivel: t(`clientesVip.ofertas.nivel.${nivel}`) })}</Chip>;
}

/** «Ver las N» / «Ver menos» solo en el celular (md:hidden): las filas de más se esconden con `ocultaEnCelular`, así
 *  que en notebook no hay botón y se ve todo como antes. Mismo aspecto que el «Ver las N» de las primeras compras. */
function VerMasEnCelular({ abierto, n, clave, onCambiar }: { abierto: boolean; n: number; clave: string; onCambiar: () => void }) {
  const t = useT();
  return (
    <button type="button" onClick={onCambiar} aria-expanded={abierto} className={`mt-2 min-h-[44px] text-sm md:hidden ${LINK}`}>
      {abierto ? t("clientesVip.oportunidades.verMenos") : t(clave, { n })}
    </button>
  );
}

/** Baja la lista para accionar. Si falla, el error va con un texto para la persona (antes salía «500», «Failed to fetch»
 *  o «[object Object]»): solo el «detail» del servidor si es un texto. */
async function bajarListaDeOfertas(mes: string | null, filtro: Filtro | null): Promise<void> {
  const r = await clientesVipApi.ofertasLista(mes, filtro);
  if (!r.ok) {
    let detalle = "";
    try { const d = (await r.json()).detail; if (typeof d === "string" && r.status < 500) detalle = d; } catch { /* sin cuerpo */ }
    throw new Error(detalle);
  }
  const blob = await r.blob();
  const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? `vip_ofertas_${(mes ?? "").replace("-", "_")}.csv`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

function QueOfrecer({ o }: { o: OfertasVip }) {
  const t = useT();
  const { mes, filtro, hay, setCategoriaAbierta } = useVip();
  const [bajando, setBajando] = useState(false);
  const [errorLista, setErrorLista] = useState<string | null>(null);
  const [todasLasCategorias, setTodasLasCategorias] = useState(false);
  const [todasLasSubcategorias, setTodasLasSubcategorias] = useState(false);
  const [verCalibracion, setVerCalibracion] = useState(false);
  const bajar = async () => {
    setBajando(true);
    setErrorLista(null);
    try { await bajarListaDeOfertas(mes, hay ? filtro : null); } catch (e) {
      const d = e instanceof Error && e.message && !/fetch|network/i.test(e.message) ? e.message : "";
      setErrorLista(d ? `${t("clientesVip.ofertas.noSeBajo")} ${d}` : t("clientesVip.ofertas.noSeBajo"));
    }
    finally { setBajando(false); }
  };
  const sinMedirTexto = o.sin_prueba || (o.sin_medir > 0 && o.sin_oferta === null) ? t("clientesVip.ofertas.sinMedir") : undefined;
  const maximoPorTipo = Math.max(1, ...TIPOS_DE_OFERTA.map((tipo) => o.por_tipo[tipo] ?? 0));
  const visibles = o.categorias.slice(0, CATEGORIAS_A_LA_VISTA);
  const resto = o.categorias.slice(CATEGORIAS_A_LA_VISTA);
  return (
    <div className="space-y-6">
      {/* «A cuántos clientes» y «Cuánto valen», como indicadores; lo que explica cada uno, al pasar el mouse y en ⓘ. */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Indicador etiqueta={t("clientesVip.ofertas.aQuienes")} valor={numero(o.con_oferta)}
                   contexto={t("clientesVip.ofertas.aQuienesSub", { n: numero(o.con_oferta), de: numero(o.clientes) })} />
        <Indicador etiqueta={t("clientesVip.ofertas.valorMensual")} derecha={<Estimacion />}
                   valor={<MontoOChico valor={o.valor_mensual} formato={plata} />} contexto={t("clientesVip.ofertas.valorMensualNota")} />
        <Indicador acento="gris" etiqueta={t("clientesVip.ofertas.sinOferta")} derecha={<Estimacion />}
                   valor={<MontoOChico valor={o.sin_oferta} formato={plata} sinMonto={sinMedirTexto} />}
                   contexto={`${o.sin_oferta_desde !== null && o.sin_oferta_hasta !== null ? `${t("clientesVip.etapa5.entre", { desde: plata(o.sin_oferta_desde), hasta: plata(o.sin_oferta_hasta) })} · ` : ""}${t("clientesVip.ofertas.sinOfertaNota")}`} />
        {/* Cuántos clientes hay de cada tipo de oferta: cada tipo con su color (el mismo de las tarjetas de abajo). */}
        <div className={`${TARJETA} relative min-w-0 overflow-hidden px-4 pb-4 pt-5`}>
          <span aria-hidden className="absolute inset-x-0 top-0 h-1 bg-[color:var(--vip-acento,#64748b)]" />
          <p title={t("clientesVip.ofertas.tiposNota")} className="text-sm font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.tablero.ofertas.porTipo")}</p>
          <ul className="mt-2.5 space-y-2">
            {TIPOS_DE_OFERTA.map((tipo) => {
              const n = o.por_tipo[tipo] ?? 0;
              return (
                <li key={tipo} {...matiz(MATIZ_DE_LA_OFERTA[tipo])} className="text-sm">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-1.5 text-slate-700 dark:text-slate-200">
                      <span aria-hidden className="h-2 w-2 shrink-0 rounded-full bg-[color:var(--m-marca)]" />
                      <span className="truncate">{t(`clientesVip.ofertas.tipo.${tipo}`)}</span>
                    </span>
                    <span className="shrink-0 font-semibold tabular-nums text-slate-900 dark:text-slate-50">{numero(n)}</span>
                  </span>
                  <span aria-hidden className="mt-1 block h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                    <span className="block h-full rounded-full bg-[color:var(--m-marca)]" style={{ width: `${(100 * n) / maximoPorTipo}%` }} />
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      </div>

      {/* La lista para accionar: el botón y, al lado, qué trae. */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <button type="button" onClick={bajar} disabled={bajando}
                className="btn-secondary inline-flex min-h-[44px] items-center gap-2 text-sm md:min-h-[36px]">
          {bajando ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Download size={15} aria-hidden />}
          {t("clientesVip.ofertas.bajar")}
        </button>
        <span className={`text-sm ${NOTA}`}>{t("clientesVip.ofertas.bajarNota")}</span>
        {errorLista && <p role="alert" className="w-full text-sm text-red-700 dark:text-red-400">{errorLista}</p>}
      </div>
      {o.sin_medir > 0 && <p className={`text-sm ${NOTA}`}>{t("clientesVip.ofertas.sinMedirN", { count: o.sin_medir, n: numero(o.sin_medir) })}</p>}
      {o.aviso_sin_prueba && <p className="text-sm text-amber-800 dark:text-amber-300">{o.aviso_sin_prueba}</p>}

      {/* «Por categoría», en tarjetas (Ivan, 28/12/2026: «¿por qué debe ser en formato lista? ¿por qué no puede ser a
          modo tarjetas?»): tres por renglón en la notebook, dos en la tableta y una en el celular. La tarjeta entera
          abre el detalle de la categoría (su ventana). Las explicaciones largas, detrás de ⓘ. */}
      <section aria-labelledby="ofertas-por-categoria" className="space-y-3">
        <EncabezadoDeSeccion nivel={3} id="ofertas-por-categoria" titulo={t("clientesVip.ofertas.categorias")} derecha={<Estimacion />}
                             etiquetaDeAyuda={t("clientesVip.pagina.queMuestra")}
                             sub={<span className="block space-y-1.5">
                               <span className="block">{t("clientesVip.ofertas.categoriasSub")}</span>
                               <span className="block">{t("clientesVip.ofertas.tiposNota")}</span>
                               <span className="block">{t("clientesVip.ofertas.confianzaQueEs")}</span>
                               <span className="block"><span className="font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.etapa5.comoSeCalcula")}</span> {textoServidor(t, o.regla, o.regla_clave)}</span>
                               <span className="block">{textoServidor(t, o.regla_valor, o.regla_valor_clave)}</span>
                             </span>} />
        <ul className={GRILLA_DE_CATEGORIAS}>
          {/* En el celular, las primeras 5 (una por renglón: nueve eran mucho scroll); el resto, con «Ver las N». */}
          {visibles.map((c, i) => <TarjetaDeCategoria key={c.clave} c={c} onAbrir={() => setCategoriaAbierta(c.clave)}
            className={ocultaEnCelular(i, CATEGORIAS_EN_CELULAR, todasLasCategorias)} />)}
        </ul>
        {o.categorias.length > CATEGORIAS_EN_CELULAR && (
          <>
            <Animado abierto={todasLasCategorias} id="ofertas-mas-categorias">
              <ul className={GRILLA_DE_CATEGORIAS}>
                {resto.map((c) => <TarjetaDeCategoria key={c.clave} c={c} onAbrir={() => setCategoriaAbierta(c.clave)} />)}
              </ul>
            </Animado>
            <VerMas className={resto.length ? "" : "md:hidden"} abierto={todasLasCategorias} onCambio={setTodasLasCategorias} controla="ofertas-mas-categorias"
                    abrir={t("clientesVip.tablero.ofertas.verTodas", { n: o.categorias.length })} cerrar={t("clientesVip.tablero.verMenos")} />
          </>
        )}
        {o.aviso_pocos && <p className={`text-sm ${NOTA}`}>{textoServidor(t, o.aviso_pocos, o.aviso_pocos_clave)}</p>}
      </section>

      <Caja titulo={t("clientesVip.ofertas.subcategorias")} sub={t("clientesVip.ofertas.subcategoriasSub")}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[30rem] text-sm">
            <thead>
              <tr className={`text-xs ${NOTA}`}>
                <th className="py-1 text-left font-normal">{t("clientesVip.ofertas.subcategoria")}</th>
                <th className="py-1 text-left font-normal">{t("clientesVip.ofertas.producto")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.ofertas.clientes")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.ofertas.valorCorto")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
              {o.subcategorias.map((s, i) => (
                <tr key={`${s.categoria}|${s.subcategoria}`} className={ocultaEnCelular(i, SUBCATEGORIAS_EN_CELULAR, todasLasSubcategorias)}>
                  <td className="py-1.5 pr-3">{s.subcategoria}<span className={`block text-xs ${NOTA}`}>{s.categoria}</span></td>
                  <td className="py-1.5 pr-3">{s.producto ? <>{s.producto.nombre}<span className={`block text-xs ${NOTA}`}>{t("clientesVip.ofertas.representativo")}</span></> : "—"}</td>
                  <td className="py-1.5 text-right tabular-nums">{numero(s.clientes)}</td>
                  <td className="py-1.5 text-right tabular-nums"><MontoOChico valor={montoOChico(s.valor_mensual, s)} formato={plata} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {o.subcategorias.length > SUBCATEGORIAS_EN_CELULAR && <VerMasEnCelular abierto={todasLasSubcategorias} n={o.subcategorias.length}
          clave="clientesVip.oportunidades.verTodasLasSubcategorias" onCambiar={() => setTodasLasSubcategorias((x) => !x)} />}
      </Caja>

      <Desplegable plano id="ofertas-calibracion" titulo={t("clientesVip.ofertas.calibracion")} abierto={verCalibracion} onCambio={setVerCalibracion}>
        <p className={`text-sm ${NOTA}`}>{t("clientesVip.ofertas.calibracionNota")}</p>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full min-w-[26rem] text-xs tabular-nums">
            <thead className={NOTA}>
              <tr>
                <th className="py-1 text-left font-normal">{t("clientesVip.ofertas.tipoCol")}</th>
                <th className="py-1 text-left font-normal">{t("clientesVip.ofertas.banda")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.ofertas.casos")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.ofertas.compraron")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
              {TIPOS_DE_OFERTA.flatMap((tipo) => (o.calibracion[tipo]?.bandas ?? []).map((b, i) => (
                <tr key={`${tipo}|${i}`}>
                  <td className="py-1">{i === 0 ? t(`clientesVip.ofertas.tipo.${tipo}`) : ""}</td>
                  <td className="py-1">{b.banda}{b.usa_tipo ? <span className={`block ${NOTA}`}>{t("clientesVip.ofertas.usaTipo")}</span> : null}</td>
                  <td className="py-1 text-right">{numero(b.n)}</td>
                  <td className="py-1 text-right">{b.tasa === null ? t("clientesVip.ofertas.sinMedir") : `${numero(100 * b.tasa, 1)}%`}
                    {b.desde_ic !== null && b.hasta_ic !== null ? <span className={NOTA}> ({numero(100 * b.desde_ic, 0)}–{numero(100 * b.hasta_ic, 0)}%)</span> : null}</td>
                </tr>
              )))}
            </tbody>
          </table>
        </div>
      </Desplegable>
    </div>
  );
}

/** Cuántas categorías se ven de entrada (tres renglones de la grilla en la notebook); el resto, con «Ver las N». */
const CATEGORIAS_A_LA_VISTA = 9;
const GRILLA_DE_CATEGORIAS = "grid gap-3 sm:grid-cols-2 lg:grid-cols-3";

/** El tipo de oferta que más clientes tiene en una categoría (su color y su nombre). Null si no tiene ninguno. */
function tipoPrincipal(c: CategoriaDeOfertas): (typeof TIPOS_DE_OFERTA)[number] | null {
  let mayor: (typeof TIPOS_DE_OFERTA)[number] | null = null;
  for (const tipo of TIPOS_DE_OFERTA) if ((c.por_tipo?.[tipo] ?? 0) > (mayor ? c.por_tipo[mayor] ?? 0 : 0)) mayor = tipo;
  return mayor;
}

/** Una categoría para ofrecer, en su tarjeta: el nombre, cuánto vale por mes (grande), a cuántos clientes, el tipo de
 *  oferta en su color (compra de menos, producto puente o volver a comprar: el de más clientes, con el porqué del
 *  servidor) y «La compraría igual», también con color. La tarjeta entera es el botón que abre su detalle. */
function TarjetaDeCategoria({ c, onAbrir, className = "" }: { c: CategoriaDeOfertas; onAbrir: () => void; className?: string }) {
  const t = useT();
  const tipo = tipoPrincipal(c);
  const m = tipo ? MATIZ_DE_LA_OFERTA[tipo] : "gris";
  return (
    <li className={`min-w-0 ${className}`}>
      <button type="button" onClick={onAbrir} aria-haspopup="dialog" {...matiz(m)}
              aria-label={t("clientesVip.tablero.ofertas.verCategoria", { categoria: c.categoria })}
              className={`${TARJETA} group relative flex h-full w-full min-w-0 flex-col overflow-hidden px-4 pb-3.5 pt-5 text-left transition-shadow hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] motion-reduce:transition-none`}>
        <span aria-hidden className="absolute inset-x-0 top-0 h-1 bg-[color:var(--m-marca)]" />
        <span className="flex items-start justify-between gap-2">
          <span className="min-w-0 break-words text-sm font-semibold leading-tight text-slate-900 dark:text-slate-50">{c.categoria}</span>
          <ChevronRight size={16} aria-hidden className="shrink-0 text-slate-400 transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none" />
        </span>
        <span className="mt-2.5 block text-2xl font-semibold leading-none text-slate-900 dark:text-slate-50">
          <MontoOChico valor={montoOChico(c.valor_mensual, c)} formato={plata} />
          {montoOChico(c.valor_mensual, c) !== null && <span className={`ml-1 text-sm font-normal ${NOTA}`}>{t("clientesVip.etapa5.porMes").trim()}</span>}
        </span>
        <span className={`mt-1.5 block text-sm ${NOTA}`}>{t("clientesVip.ofertas.clientesN", { count: c.clientes, n: numero(c.clientes) })}</span>
        <span className="mt-3 flex flex-wrap gap-1.5">
          {tipo && <Chip m={m} titulo={c.por_que || undefined}>{c.por_que || t(`clientesVip.ofertas.tipo.${tipo}`)}</Chip>}
          <Confianza nivel={c.nivel} sinMedir={!c.nivel} />
        </span>
      </button>
    </li>
  );
}

// ---------------------------------------------------------------------------
// Dónde crecer
// ---------------------------------------------------------------------------

function TechoCaja({ techo, regla, reglaClave, conFiltro }: { techo: Techo; regla: string; reglaClave?: string; conFiltro?: string }) {
  const t = useT();
  // En el celular la tabla por quintil arranca cerrada: los montos de arriba y las notas se ven igual.
  const [verQuintiles, setVerQuintiles] = useState(false);
  return (
    // A lo ancho, en dos mitades: los dos montos y sus notas a la izquierda y, a la derecha, la tabla por quintil (antes
    // ocupaba media fila y dejaba la otra mitad vacía).
    <Caja className="lg:col-span-2" titulo={t("clientesVip.oportunidades.techo")} sub={t("clientesVip.oportunidades.techoSub")} estimacion regla={regla} reglaClave={reglaClave}>
      <div className="grid gap-x-8 gap-y-2 lg:grid-cols-2">
      <div>
      <dl className="grid grid-cols-2 gap-3">
        <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.podrian75")}</dt>
          <dd className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100"><MontoOChico valor={techo.podrian_75} formato={plata} /></dd></div>
        <div><dt className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.podrian90")}</dt>
          <dd className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100"><MontoOChico valor={techo.podrian_90} formato={plata} /></dd></div>
      </dl>
      <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.techoDe", { n: numero(techo.clientes), gasto: plata(techo.gasto) })}</p>
      <p className="mt-2 text-sm font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.oportunidades.techoNoEsAfuera")}</p>
      </div>
      <div>
      {techo.por_quintil?.length ? (<>
        <div className={`mt-3 overflow-x-auto lg:mt-0 ${verQuintiles ? "" : "max-md:hidden"}`}>
          <table className="w-full min-w-[18rem] text-xs tabular-nums">
            <thead className={NOTA}><tr>
              <th className="py-1 text-left font-normal">{t("clientesVip.oportunidades.quintil")}</th>
              <th className="py-1 text-right font-normal">{t("clientesVip.ofertas.clientes")}</th>
              <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.podrian75")}</th>
            </tr></thead>
            <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
              {techo.por_quintil.map((q) => (
                <tr key={q.quintil}><td className="py-1">Q{q.quintil}</td><td className="py-1 text-right">{numero(q.clientes)}</td>
                  <td className="py-1 text-right"><MontoOChico valor={montoOChico(q.podrian_75, q)} formato={plata} /></td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <VerMasEnCelular abierto={verQuintiles} n={techo.por_quintil.length} clave="clientesVip.oportunidades.verPorQuintil"
          onCambiar={() => setVerQuintiles((x) => !x)} />
      </>) : conFiltro ? <p className={`mt-2 text-xs ${NOTA}`}>{conFiltro}</p> : null}
      </div>
      </div>
    </Caja>
  );
}

function BilleteraCaja({ b }: { b: Billetera }) {
  const t = useT();
  const { idioma } = useVip();
  if (!b.disponible) return null;
  const pc = b.por_cliente;
  const ps = b.por_segmento;
  return (
    <Caja titulo={t("clientesVip.oportunidades.billetera")} sub={t("clientesVip.oportunidades.billeteraSub")} regla={b.regla} reglaClave={b.regla_clave}>
      {pc && (
        <div>
          <p className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.fuente", { fuente: pc.fuente, periodo: mesEn(pc.periodo, idioma) })}</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">
            {pc.sow.mediana === null ? <MontoOChico valor={null} formato={plata} sinMonto={pc.clientes_con_dato === 0 ? t("clientesVip.etapa5.sinDato") : undefined} /> : `${numero(pc.sow.mediana, 1)}%`}
          </p>
          {pc.clientes_con_dato === 0 && <p className="mt-1 text-xs font-medium text-amber-800 dark:text-amber-300">{t("clientesVip.oportunidades.ningunoConDato")}</p>}
          {pc.sow.p25 !== null && pc.sow.p75 !== null && <p className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.oportunidades.sowRango", { p25: numero(pc.sow.p25, 1), p75: numero(pc.sow.p75, 1) })}</p>}
          <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.conDato", { n: numero(pc.clientes_con_dato), de: numero(pc.de) })}
            {pc.gasto_afuera !== null ? ` · ${t("clientesVip.oportunidades.gastoAfuera", { monto: plata(pc.gasto_afuera) })}` : ""}</p>
          {pc.aviso && <p className="mt-2 text-xs font-medium text-amber-800 dark:text-amber-300">{textoServidor(t, pc.aviso, pc.aviso_clave)}</p>}
          {pc.aviso_pocos && <p className={`mt-1 text-xs ${NOTA}`}>{textoServidor(t, pc.aviso_pocos, pc.aviso_pocos_clave)}</p>}
        </div>
      )}
      {ps && (
        <div className={pc ? "mt-4 border-t border-slate-200 pt-3 dark:border-slate-700" : ""}>
          <p className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.fuente", { fuente: ps.fuente, periodo: mesEn(ps.periodo, idioma) })}</p>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full min-w-[22rem] text-xs tabular-nums">
              <thead className={NOTA}><tr>
                <th className="py-1 text-left font-normal">{t("clientesVip.oportunidades.segmento")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.gastoTotal")}</th>
                <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.sow")}</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
                {ps.filas.map((f) => (
                  <tr key={`${f.dimension}|${f.valor}`}>
                    <td className="py-1">{f.valor}<span className={`block ${NOTA}`}>{f.dimension}</span></td>
                    <td className="py-1 text-right">{plata(f.gasto_mensual_fuente)}</td>
                    <td className="py-1 text-right">{f.pocos_clientes ? <MontoOChico valor={null} formato={plata} /> : f.sow === null ? "—" : `${numero(f.sow, 1)}%${f.mas_de_100 ? " ⚠" : ""}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {ps.aviso && <p className="mt-2 text-xs font-medium text-amber-800 dark:text-amber-300">{textoServidor(t, ps.aviso, ps.aviso_clave)}</p>}
          {ps.aviso_pocos && <p className={`mt-1 text-xs ${NOTA}`}>{textoServidor(t, ps.aviso_pocos, ps.aviso_pocos_clave)}</p>}
        </div>
      )}
      <BotonCargar modo="billetera_cliente" texto={t("clientesVip.oportunidades.cargarGasto")} />
    </Caja>
  );
}

function DondeCrecer({ o }: { o: OportunidadesVip }) {
  const t = useT();
  const { setCategoriaAbierta } = useVip();
  const cm = o.compran_de_menos;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Caja className="lg:col-span-2" titulo={t("clientesVip.oportunidades.compranDeMenos")} estimacion regla={o.reglas.compra_de_menos} reglaClave={o.reglas_clave?.compra_de_menos}
            sub={t("clientesVip.oportunidades.compranDeMenosSub", { n: numero(cm.clientes) })}>
        <div className="flex flex-wrap items-baseline gap-x-3">
          <span className="text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-100"><MontoOChico valor={cm.total} formato={(n) => `${plata(n)}${t("clientesVip.etapa5.porMes")}`} /></span>
          {cm.desde !== null && cm.hasta !== null && <span className={`text-xs tabular-nums ${NOTA}`}>{t("clientesVip.etapa5.entre", { desde: plata(cm.desde), hasta: plata(cm.hasta) })}</span>}
        </div>
        {/* Cada categoría, en su cuadro (como «Por categoría», arriba): el cuadro entero abre su detalle. */}
        <ul className={`mt-4 ${GRILLA_DE_CATEGORIAS}`}>
          {cm.filas.map((f) => (
            <li key={f.clave} className="min-w-0">
              <button type="button" onClick={() => setCategoriaAbierta(f.clave)} aria-haspopup="dialog"
                      className="group flex h-full min-h-[44px] w-full min-w-0 flex-col rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-3 text-left transition-colors hover:border-slate-300 hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] motion-reduce:transition-none dark:border-slate-700 dark:bg-slate-800/50 dark:hover:bg-slate-800">
                <span className="flex items-start justify-between gap-2">
                  <span className="min-w-0 break-words text-sm font-semibold leading-tight text-slate-900 dark:text-slate-50">{f.categoria}</span>
                  <ChevronRight size={16} aria-hidden className="shrink-0 text-slate-400 transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none" />
                </span>
                <span className="mt-2 block text-xl font-semibold leading-none text-slate-900 dark:text-slate-50">
                  <MontoOChico valor={montoOChico(f.brecha, f)} formato={plata} />
                  {montoOChico(f.brecha, f) !== null && <span className={`ml-1 text-sm font-normal ${NOTA}`}>{t("clientesVip.etapa5.porMes").trim()}</span>}
                </span>
                <span className={`mt-1.5 block text-sm ${NOTA}`}>{t("clientesVip.ofertas.clientesN", { count: f.clientes, n: numero(f.clientes) })}{f.no_la_compran ? ` · ${t("clientesVip.oportunidades.noLaCompran", { n: numero(f.no_la_compran) })}` : ""}</span>
              </button>
            </li>
          ))}
        </ul>
        {!!cm.nuevos_sin_comparar && <p className={`mt-2 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.nuevosSinComparar", { n: numero(cm.nuevos_sin_comparar) })}</p>}
        {cm.aviso_pocos && <p className={`mt-1 text-xs ${NOTA}`}>{textoServidor(t, cm.aviso_pocos, cm.aviso_pocos_clave)}</p>}
      </Caja>
      <TechoCaja techo={o.techo} regla={o.reglas.techo} reglaClave={o.reglas_clave?.techo} conFiltro={o.no_se_filtra?.techo_por_quintil} />
      {/* Sin el gasto estimado fuera de la tienda (la billetera): pedido de Fidelidad, 22/12/2026, punto 11. BilleteraCaja
          queda exportada. */}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Primera compra y puentes
// ---------------------------------------------------------------------------

/** `sinEncabezado`: las filas que siguen a otra tabla igual (las de «Ver las N», que se abren con animación): las
 *  columnas miden lo mismo en las dos (table-fixed con el mismo reparto), así quedan alineadas. */
function TablaDePrimeras({ filas, onAbrir, sinEncabezado = false }: { filas: PrimeraCompra[]; onAbrir?: (clave: string) => void; sinEncabezado?: boolean }) {
  const t = useT();
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[30rem] table-fixed text-sm tabular-nums">
        <colgroup><col className="w-[28%]" /><col className="w-[31%]" /><col className="w-[17%]" /><col className="w-[24%]" /></colgroup>
        <thead className={sinEncabezado ? "sr-only" : undefined}>
          <tr className={`text-xs ${NOTA}`}>
            <th className="py-1 text-left font-normal">{t("clientesVip.oportunidades.categoria")}</th>
            <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.entradasPorMes")}</th>
            <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.gastoPrimerMes")}</th>
            <th className="py-1 text-right font-normal">{t("clientesVip.oportunidades.vuelven")}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 text-slate-700 dark:divide-slate-700/80 dark:text-slate-200">
          {filas.map((f) => (
            <tr key={f.clave}>
              <td className="py-1.5 pr-2">
                {onAbrir ? <button type="button" onClick={() => onAbrir(f.clave)} className={`min-h-[36px] text-left ${LINK}`}>{f.categoria}</button> : f.categoria}
              </td>
              <td className="py-1.5 text-right">{f.pocos_clientes ? <MontoOChico valor={null} formato={plata} /> : <>{numero(f.por_mes.promedio, 1)}
                {f.por_mes.minimo !== null && f.por_mes.maximo !== null ? <span className={`block text-xs ${NOTA}`}>{t("clientesVip.oportunidades.minMax", { min: numero(f.por_mes.minimo), max: numero(f.por_mes.maximo), meses: f.por_mes.meses })}</span> : null}</>}</td>
              <td className="py-1.5 text-right"><MontoOChico valor={montoOChico(f.gasto_primer_mes, f)} formato={plata} /></td>
              <td className="py-1.5 text-right">{f.vuelven.tasa === null ? "—" : `${numero(f.vuelven.tasa, 1)}%`}
                {f.vuelven.desde !== null && f.vuelven.hasta !== null ? <span className={`block text-xs ${NOTA}`}>{numero(f.vuelven.desde, 0)}–{numero(f.vuelven.hasta, 0)}% · {t("clientesVip.oportunidades.medidos", { n: numero(f.vuelven.medidos) })}</span> : null}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ListaDePuentes({ p }: { p: PuentesDeUnaCategoria }) {
  const t = useT();
  return (
    <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
      {p.puentes.map((x) => (
        <li key={x.clave} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 py-1.5">
          <span className="min-w-0 text-slate-800 dark:text-slate-100">{x.subcategoria} <span className={`text-xs ${NOTA}`}>({x.categoria_de_la_subcategoria})</span>
            {x.producto && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.oportunidades.productoRepresentativo", { producto: x.producto.nombre })}</span>}</span>
          <span className="whitespace-nowrap text-xs tabular-nums text-slate-700 dark:text-slate-200">
            {t("clientesVip.oportunidades.lift", { lift: numero(x.lift, 1), desde: numero(x.lift_desde, 1) })}
            {x.tasa_3_meses !== null ? ` · ${t("clientesVip.oportunidades.tasa3", { pct: numero(x.tasa_3_meses, 1) })}` : ""}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Cuántas filas se ven de entrada en las primeras compras y cuántas categorías en los productos puente: el resto, con
 *  «Ver las N» (sin esto la página medía 6.277 px a 1366 y 12.100 en el celular). */
export const PRIMERAS_A_LA_VISTA = 8
export const PUENTES_A_LA_VISTA = 3

function PrimerasYPuentes({ o }: { o: OportunidadesVip }) {
  const t = useT();
  const { setCategoriaAbierta } = useVip();
  const [todasLasPrimeras, setTodasLasPrimeras] = useState(false);
  const [todosLosPuentes, setTodosLosPuentes] = useState(false);
  const conPuentes = o.puentes.filter((p) => p.puentes.length);
  const primeras = o.primera_compra.slice(0, PRIMERAS_A_LA_VISTA);
  const puentes = conPuentes.slice(0, PUENTES_A_LA_VISTA);
  // «Ver las N»: lo que sigue se abre y se cierra con animación (Animado), con la flecha que gira.
  const verMas = (todas: boolean, n: number, clave: string, cambiar: (abierto: boolean) => void, controla: string) => (
    <VerMas className="mt-3" abierto={todas} onCambio={cambiar} controla={controla} abrir={t(clave, { n })} cerrar={t("clientesVip.oportunidades.verMenos")} />
  );
  const unPuente = (p: PuentesDeUnaCategoria) => (
    <div key={p.clave}>
      <button type="button" onClick={() => setCategoriaAbierta(p.clave)} className={`min-h-[36px] text-sm ${LINK}`}>
        {t("clientesVip.oportunidades.hacia", { categoria: p.categoria, n: numero(p.entraron) })}
      </button>
      <ListaDePuentes p={p} />
    </div>
  );
  return (
    // items-start: cada caja con su alto (antes la de las primeras compras se estiraba al de los puentes y dejaba unos
    // 2.500 px vacíos, con su «Cómo se calcula» lejos de la tabla).
    <div className="grid items-start gap-4 lg:grid-cols-2">
      {o.no_se_filtra && <NoSeFiltra enLinea className="lg:col-span-2" motivo={o.no_se_filtra.primera_compra} />}
      <Caja titulo={t("clientesVip.oportunidades.primera")} estimacion regla={o.reglas.primera_compra} reglaClave={o.reglas_clave?.primera_compra}>
        {o.primera_compra.length ? (
          <>
            <TablaDePrimeras filas={primeras} onAbrir={setCategoriaAbierta} />
            {o.primera_compra.length > PRIMERAS_A_LA_VISTA && (
              <>
                <Animado abierto={todasLasPrimeras} id="mas-primeras-compras">
                  <div className="border-t border-slate-200 dark:border-slate-700">
                    <TablaDePrimeras sinEncabezado filas={o.primera_compra.slice(PRIMERAS_A_LA_VISTA)} onAbrir={setCategoriaAbierta} />
                  </div>
                </Animado>
                {verMas(todasLasPrimeras, o.primera_compra.length, "clientesVip.oportunidades.verTodasLasPrimeras", setTodasLasPrimeras, "mas-primeras-compras")}
              </>
            )}
          </>
        ) : <p className={`text-sm ${NOTA}`}>{t("clientesVip.oportunidades.sinPrimeras")}</p>}
      </Caja>
      <Caja titulo={t("clientesVip.oportunidades.puentes")} sub={t("clientesVip.oportunidades.puentesSub")} estimacion regla={o.reglas.puentes} reglaClave={o.reglas_clave?.puentes}>
        {conPuentes.length ? (
          <div>
            <div className="space-y-4">{puentes.map(unPuente)}</div>
            {conPuentes.length > PUENTES_A_LA_VISTA && (
              <>
                <Animado abierto={todosLosPuentes} id="mas-puentes">
                  <div className="space-y-4 pt-4">{conPuentes.slice(PUENTES_A_LA_VISTA).map(unPuente)}</div>
                </Animado>
                {verMas(todosLosPuentes, conPuentes.length, "clientesVip.oportunidades.verTodosPuentes", setTodosLosPuentes, "mas-puentes")}
              </>
            )}
          </div>
        ) : <p className={`text-sm ${NOTA}`}>{t("clientesVip.oportunidades.sinPuentes")}</p>}
      </Caja>
    </div>
  );
}

// ---------------------------------------------------------------------------
// La ventana de una categoría
// ---------------------------------------------------------------------------

export function VentanaDeLaCategoria({ categoria }: { categoria: string }) {
  const t = useT();
  const { mes, setCategoriaAbierta } = useVip();
  const k = useClavesE5();
  const p = usePedidoE5<OportunidadCategoriaVip>(k.categoria(categoria), () => clientesVipApi.oportunidadCategoria(mes, categoria),
    t("clientesVip.oportunidades.noSeTrajo"));
  const nombre = p.r?.datos?.categoria ?? categoria;
  return (
    <Ventana titulo={nombre} bajada={t("clientesVip.oportunidades.ventanaBajada")} onCerrar={() => setCategoriaAbierta(null)} ancho="media">
      <SegunElPedido p={p}>
        {(c) => (
          <div className="space-y-5">
            <div className="flex justify-end"><Estimacion /></div>
            {c.ofertas && (
              <div>
                <p className={`text-xs ${NOTA}`}>{t("clientesVip.ofertas.titulo")}</p>
                <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-800 dark:text-slate-100">
                  <span>{t("clientesVip.ofertas.clientesN", { count: c.ofertas.clientes, n: numero(c.ofertas.clientes) })} · <MontoOChico valor={montoOChico(c.ofertas.valor_mensual, c.ofertas)} formato={(n) => `${plata(n)}${t("clientesVip.etapa5.porMes")}`} /></span>
                  <Confianza nivel={c.ofertas.nivel} sinMedir={!c.ofertas.nivel} />
                </p>
                {c.ofertas.subcategorias && c.ofertas.subcategorias.length > 0 && (
                  <div className="mt-3">
                    <p className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.queOfrecerAdentro")}</p>
                    <ul className="mt-1 divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
                      {c.ofertas.subcategorias.map((s) => (
                        <li key={s.subcategoria} className="flex items-baseline justify-between gap-3 py-1.5">
                          <span className="min-w-0 text-slate-800 dark:text-slate-100">{s.subcategoria}
                            {s.producto && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.oportunidades.productoRepresentativo", { producto: s.producto.nombre })}</span>}</span>
                          <span className="shrink-0 text-right text-xs tabular-nums text-slate-700 dark:text-slate-200">
                            {t("clientesVip.ofertas.clientesN", { count: s.clientes, n: numero(s.clientes) })}
                            <span className="block"><MontoOChico valor={montoOChico(s.valor_mensual, s)} formato={(n) => `${plata(n)}${t("clientesVip.etapa5.porMes")}`} /></span>
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
            {c.compran_de_menos && (
              <div>
                <p className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.compranDeMenos")}</p>
                <p className="mt-1 text-sm text-slate-800 dark:text-slate-100">
                  {t("clientesVip.ofertas.clientesN", { count: c.compran_de_menos.clientes, n: numero(c.compran_de_menos.clientes) })} · <MontoOChico valor={montoOChico(c.compran_de_menos.brecha, c.compran_de_menos)} formato={(n) => `${plata(n)}${t("clientesVip.etapa5.porMes")}`} />
                </p>
              </div>
            )}
            {c.primera_compra && (
              <div>
                <p className={`mb-1 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.primera")}</p>
                <TablaDePrimeras filas={[c.primera_compra]} />
              </div>
            )}
            {c.puentes && c.puentes.puentes.length > 0 && (
              <div>
                <p className={`mb-1 text-xs ${NOTA}`}>{t("clientesVip.oportunidades.puentesHacia", { n: numero(c.puentes.entraron) })}</p>
                <ListaDePuentes p={c.puentes} />
              </div>
            )}
            {c.no_tiene && Object.keys(c.no_tiene).length > 0 && (
              <div>
                <p className={`text-xs ${NOTA}`}>{t("clientesVip.oportunidades.noTiene")}</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-slate-700 dark:text-slate-200">
                  {Object.entries(c.no_tiene).map(([k2, x]) => <li key={k2}>{x}</li>)}
                </ul>
              </div>
            )}
            {/* Solo las reglas de lo que se muestra (antes venían todas: techo, primera compra y puentes aunque no estuvieran). */}
            <details className={`border-t border-slate-200 pt-3 text-xs leading-relaxed dark:border-slate-700 ${NOTA}`}>
              <summary className="cursor-pointer font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.comoSeCalcula")}</summary>
              <div className="mt-1 space-y-1">{Object.entries(c.reglas ?? {}).map(([k2, r]) => <p key={k2}>{textoServidor(t, r, c.reglas_clave?.[k2])}</p>)}</div>
            </details>
          </div>
        )}
      </SegunElPedido>
    </Ventana>
  );
}
