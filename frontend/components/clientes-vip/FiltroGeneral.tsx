"use client";
// El filtro general de Clientes VIP (etapa 3, Carolina y Emilia, Fidelidad, 21/12/2026): una fila arriba de todo que
// filtra el tablero entero a la vez (los indicadores, el gráfico, las categorías, la etapa 2, los grupos para
// accionar y la lista). Corta por sucursal principal, canal principal, estado, quintil de gasto y tipo de cliente;
// sexo y edad van con «Acá va» hasta que Fidelidad los suba (tarjeta #14). Siempre dice sobre cuántos clientes se
// calcula. El filtro vive en la URL (lo pone la página): «Copiar link» comparte lo que se ve.
//
// La misma fila sirve para el grupo B de «Comparar» (sin «Copiar link»). Las listas cerradas y los textos:
// lib/clientes-vip/filtro.ts; los nombres, en el idioma de la pantalla (clientesVip.filtro.valor).
//
// Cómo se acomoda (revisión del 22/12/2026): arriba, el título con «Limpiar» y «Copiar link» a la derecha; abajo, los
// siete desplegables. En la notebook van en una fila (si no entran, en dos); en el celular, de a dos, con el estado, el
// quintil y el tipo a lo ancho (sus nombres son los más largos), y el título se ve también ahí.
//
// Las herramientas (22/12/2026): al lado de «Copiar link», «Comparar con otro grupo» abre la ventana de comparar (el
// grupo A es este filtro). En el celular, la fila va en una hoja a pantalla completa (`sinCaja`: sin su caja, que ya
// está la de la ventana).
//
// Etapa 6 (#14): el «Sexo y edad · Acá va» pasa a ser dos desplegables de verdad, Sexo (femenino, masculino, otro) y
// Edad (los tramos de 18 a 24 a 75 o más). Mientras el perfil diga «Acá va» (Fidelidad todavía no los subió) o que se
// están rearmando, quedan apagados y el porqué va escrito debajo de la fila (en la notebook también: antes solo en el
// title, y el «Acá va» que se veía en main se perdía), atado a los dos desplegables. Van al link (sexo=, edad=) y a
// «Comparar» (vs_sexo, vs_edad).
//
// Menos ruido (28/12/2026, segunda vuelta; Ivan: «más como botones que como modales abiertos»): en la notebook el filtro
// arranca plegado (`plegable`). Queda una fila: el botón «Filtrar» (con cuántos cortes hay elegidos; abre y cierra los
// desplegables, con aria-expanded), cada corte elegido en un chip que se saca con un clic, y a la derecha «Limpiar»,
// «Comparar con otro grupo» y «Copiar link». Abajo, siempre, sobre cuántos clientes se calcula. Abierto, los siete
// desplegables y la búsqueda por documento, como antes. Si está abierto o no lo recuerda quien lo usa (el marco).
import { useState } from "react";
import { Animado } from "./Tablero";
import { useTranslation } from "react-i18next";
import { Check, ChevronDown, Filter, GitCompareArrows, Link2, Loader2, X } from "lucide-react";
import {
  CANALES, EDADES, ESTADOS, QUINTILES, SEXOS, SIN_FILTRO, TIPOS, claveDeSucursal, esVacio, nombreDelValor, partesDelFiltro,
  quintilEn, sucursalYOtro, type Canal, type Filtro, type Traducir,
} from "@/lib/clientes-vip/filtro";
import { CAJA } from "./Piezas";
import BuscarPorDocumento from "./BuscarPorDocumento";

const NOTA = "text-slate-500 dark:text-slate-400";
const CONTROL = "w-full min-w-0 truncate rounded-lg border bg-white px-2 py-1.5 text-[13px] sm:w-auto sm:max-w-[14rem] sm:text-sm dark:bg-slate-900";
const ELEGIDO = "border-[#2a78d6] text-slate-900 dark:border-[#5ea2ee] dark:text-slate-100";
const SIN_ELEGIR = "border-slate-200 text-slate-600 dark:border-slate-700 dark:text-slate-300";

export default function FiltroGeneral({
  filtro, onCambio, sucursales, hayCanal = true, sobre, aviso = null, cargando = false, etiqueta, conLink = true,
  onLimpiar, textoLimpiar, id = "filtro-general", ignorados = [], onComparar, sinCaja = false, sinTitulo = false,
  persona = { habilitado: false, motivo: null }, onDocumento, plegable,
}: {
  /** Plegado en el botón «Filtrar» (la fila de arriba, en la notebook): si está abierto y cómo se cambia. Sin esto, los
   *  desplegables van siempre a la vista (la hoja del celular y el grupo B de «Comparar»). */
  plegable?: { abierto: boolean; onCambio: (abierto: boolean) => void }
  filtro: Filtro
  onCambio: (f: Filtro) => void
  /** Las sucursales principales del mes (del perfil): null mientras llega o si no hay perfil. */
  sucursales: string[] | null
  /** Si el archivo del mes trae la venta online de cada cliente: sin eso, el canal va con «Acá va». */
  hayCanal?: boolean
  /** «Sobre N de M clientes VIP (x%), como estaban en…»; null mientras se calcula. */
  sobre: string | null
  /** Lo que hay que saber para leer el grupo (su estado, un mes viejo). */
  aviso?: string | null
  cargando?: boolean
  etiqueta?: string
  /** «Copiar link»: en la fila de arriba (la del grupo B no lo lleva: el link de arriba ya trae los dos). */
  conLink?: boolean
  /** Lo que hace «Limpiar» (por defecto, deja el filtro vacío) y su texto. */
  onLimpiar?: () => void
  textoLimpiar?: string
  id?: string
  /** Lo que traía el link y no existe («quintil=9»): se saca del filtro y se dice. */
  ignorados?: string[]
  /** «Comparar con otro grupo»: abre la ventana de comparar (sin él, no va el botón). */
  onComparar?: () => void
  /** Adentro de una ventana: sin su caja. */
  sinCaja?: boolean
  /** Sin el título (la hoja del celular ya se llama así: se leía dos veces seguidas). */
  sinTitulo?: boolean
  /** Buscar a un cliente por su documento (pedido de Fidelidad, punto 4): abre su ficha. Solo en la fila de arriba. */
  onDocumento?: (idCliente: number) => void
  /** Si el sexo y la edad se pueden usar; si no, el «Acá va» del perfil (va en el title y, en la hoja, escrito). */
  persona?: { habilitado: boolean; motivo: string | null }
}) {
  const { t } = useTranslation();
  const [copiado, setCopiado] = useState<"si" | "no" | null>(null);
  const abierto = !plegable || plegable.abierto;
  // Los cortes elegidos, uno por chip (solo con el filtro plegable).
  const elegidos = plegable ? partesDelFiltro(t as unknown as Traducir, filtro, sucursales ?? []) : [];
  const porQuePersona = (conLink || sinTitulo) && !persona.habilitado ? (persona.motivo ?? t("clientesVip.filtro.acaVaSexoYEdad")) : null;
  const poner = <K extends keyof Filtro>(k: K, v: Filtro[K]) => onCambio({ ...filtro, [k]: v });
  // La sucursal elegida, con su nombre como viene en el perfil (el link puede traerla escrita de otra forma).
  const lista = [...(sucursales ?? [])].sort((a, b) => a.localeCompare(b, "es"));
  const claveSucursal = filtro.sucursal ? claveDeSucursal(filtro.sucursal) : null;
  const sucursalElegida = claveSucursal ? (lista.find((s) => claveDeSucursal(s) === claveSucursal) ?? filtro.sucursal) : "";
  const fuera = !!filtro.sucursal && !lista.some((s) => claveDeSucursal(s) === claveSucursal);
  const vacio = esVacio(filtro);

  async function copiar() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopiado("si");
    } catch {
      setCopiado("no");
    }
    setTimeout(() => setCopiado(null), 2500);
  }

  const clase = (elegido: boolean, ancho = "") => `${CONTROL} ${ancho} ${elegido ? ELEGIDO : SIN_ELEGIR}`;
  const nombre = etiqueta ?? t("clientesVip.filtro.etiqueta");
  return (
    <section id={id} aria-label={nombre} className={sinCaja ? "" : `${CAJA} scroll-mt-20 px-3 py-3 sm:px-4`}>
      <div className={`flex flex-wrap items-center gap-x-3 gap-y-2 ${sinTitulo ? "justify-end" : "justify-between"}`}>
        {plegable ? (
          <span className="flex min-w-0 flex-wrap items-center gap-2">
            <button type="button" onClick={() => plegable.onCambio(!plegable.abierto)} aria-expanded={plegable.abierto} aria-controls={`${id}-campos`}
                    title={nombre}
                    className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border bg-white px-3 text-sm font-medium hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:bg-slate-900 dark:hover:bg-slate-800 lg:min-h-[36px] ${elegidos.length ? ELEGIDO : "border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200"}`}>
              <Filter size={14} aria-hidden /> {t("clientesVip.filtro.filtrar")}
              {elegidos.length > 0 && (
                <span className="rounded-full bg-[#0047BA] px-1.5 text-[11px] font-semibold tabular-nums text-white dark:bg-[#7AA2F7] dark:text-slate-900">{elegidos.length}</span>
              )}
              <ChevronDown size={14} aria-hidden className={`transition-transform motion-reduce:transition-none ${plegable.abierto ? "rotate-180" : ""}`} />
            </button>
            {elegidos.map((p) => (
              <button key={p.corte} type="button" onClick={() => onCambio({ ...filtro, [p.corte]: null })}
                      aria-label={t("clientesVip.filtro.sacarUno", { cual: p.texto })} title={t("clientesVip.filtro.sacarUno", { cual: p.texto })}
                      className="inline-flex min-h-[44px] max-w-full items-center gap-1 rounded-full border border-[#2a78d6] bg-[#2a78d6]/10 pl-3 pr-2 text-xs font-medium text-slate-800 hover:bg-[#2a78d6]/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:border-[#5ea2ee] dark:bg-[#3987e5]/15 dark:text-slate-100 dark:hover:bg-[#3987e5]/25 lg:min-h-[30px]">
                <span className="truncate">{p.texto}</span> <X size={13} aria-hidden className="shrink-0" />
              </button>
            ))}
          </span>
        ) : !sinTitulo && (
          <span className="flex items-center gap-1.5 text-sm font-medium text-slate-700 dark:text-slate-200">
            <Filter size={14} aria-hidden /> {nombre}
          </span>
        )}
        <span className="flex flex-wrap items-center justify-end gap-2">
          {(!vacio || onLimpiar) && (
            <button type="button" onClick={onLimpiar ?? (() => onCambio(SIN_FILTRO))}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
              <X size={13} aria-hidden /> {textoLimpiar ?? t("clientesVip.filtro.limpiar")}
            </button>
          )}
          {onComparar && (
            <button type="button" onClick={onComparar}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
              <GitCompareArrows size={13} aria-hidden /> {t("clientesVip.comparar.abrir")}
            </button>
          )}
          {conLink && (
            <button type="button" onClick={copiar}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
              {copiado === "si" ? <Check size={13} aria-hidden /> : <Link2 size={13} aria-hidden />}
              {copiado === "si" ? t("clientesVip.filtro.copiado") : t("clientesVip.filtro.copiar")}
            </button>
          )}
        </span>
      </div>
      {/* Los desplegables se abren y se cierran con animación (Animado: alto y opacidad, 200 ms); sin `plegable`, van
          siempre a la vista. */}
      <Animado abierto={abierto} id={`${id}-campos`}>
      <div className="grid grid-cols-2 gap-2 pt-2 sm:flex sm:flex-wrap sm:items-center">
        <select value={sucursalElegida ?? ""} onChange={(e) => poner("sucursal", e.target.value || null)}
                aria-label={t("clientesVip.filtro.sucursal")} title={sucursales || filtro.sucursal ? t("clientesVip.filtro.sucursal") : t("clientesVip.filtro.sinSucursales")}
                disabled={!sucursales && !filtro.sucursal} className={clase(!!filtro.sucursal)}>
          <option value="">{t("clientesVip.filtro.sucursalTodas")}</option>
          {fuera && <option value={filtro.sucursal!}>{filtro.sucursal}</option>}
          {lista.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select value={filtro.canal ?? ""} onChange={(e) => poner("canal", (e.target.value || null) as Canal | null)}
                aria-label={t("clientesVip.filtro.canal")} title={hayCanal ? t("clientesVip.filtro.canal") : t("clientesVip.filtro.sinCanal")}
                disabled={!hayCanal && !filtro.canal} className={clase(!!filtro.canal)}>
          <option value="">{t("clientesVip.filtro.canalTodos")}</option>
          {(Object.keys(CANALES) as Canal[]).map((c) => <option key={c} value={c}>{nombreDelValor(t, "canal", c)}</option>)}
        </select>
        <select value={filtro.estado ?? ""} onChange={(e) => poner("estado", e.target.value || null)}
                aria-label={t("clientesVip.filtro.estado")} title={t("clientesVip.filtro.estado")} className={clase(!!filtro.estado, "col-span-2")}>
          <option value="">{t("clientesVip.filtro.estadoTodos")}</option>
          {Object.keys(ESTADOS).map((k) => <option key={k} value={k}>{nombreDelValor(t, "estado", k)}</option>)}
        </select>
        {/* Sexo y edad (etapa 6): apagados mientras el perfil diga «Acá va», con ese texto en el title. */}
        <select value={filtro.sexo ?? ""} onChange={(e) => poner("sexo", e.target.value || null)}
                aria-label={t("clientesVip.filtro.sexo")} title={persona.habilitado ? t("clientesVip.filtro.sexo") : (persona.motivo ?? t("clientesVip.filtro.acaVaSexoYEdad"))}
                disabled={!persona.habilitado} aria-describedby={porQuePersona ? `${id}-persona` : undefined}
                className={`${clase(!!filtro.sexo)} sm:order-last disabled:opacity-60`}>
          <option value="">{t("clientesVip.filtro.sexoTodos")}</option>
          {Object.keys(SEXOS).map((k) => <option key={k} value={k}>{nombreDelValor(t, "sexo", k)}</option>)}
        </select>
        <select value={filtro.edad ?? ""} onChange={(e) => poner("edad", e.target.value || null)}
                aria-label={t("clientesVip.filtro.edad")} title={persona.habilitado ? t("clientesVip.filtro.edad") : (persona.motivo ?? t("clientesVip.filtro.acaVaSexoYEdad"))}
                disabled={!persona.habilitado} aria-describedby={porQuePersona ? `${id}-persona` : undefined}
                className={`${clase(!!filtro.edad)} sm:order-last disabled:opacity-60`}>
          <option value="">{t("clientesVip.filtro.edadTodas")}</option>
          {Object.keys(EDADES).map((k) => <option key={k} value={k}>{nombreDelValor(t, "edad", k)}</option>)}
        </select>
        <select value={filtro.quintil ?? ""} onChange={(e) => poner("quintil", e.target.value !== "" ? Number(e.target.value) : null)}
                aria-label={t("clientesVip.filtro.quintil")} title={t("clientesVip.filtro.quintil")}
                className={clase(filtro.quintil !== null, "col-span-2")}>
          <option value="">{t("clientesVip.filtro.quintilTodos")}</option>
          {QUINTILES.map((q) => <option key={q} value={q}>{quintilEn(t, q)}</option>)}
        </select>
        <select value={filtro.tipo ?? ""} onChange={(e) => poner("tipo", e.target.value || null)}
                aria-label={t("clientesVip.filtro.tipo")} title={t("clientesVip.filtro.tipo")}
                className={clase(!!filtro.tipo, "col-span-2")}>
          <option value="">{t("clientesVip.filtro.tipoTodos")}</option>
          {Object.keys(TIPOS).map((k) => <option key={k} value={k}>{nombreDelValor(t, "tipo", k)}</option>)}
        </select>
        {onDocumento && <BuscarPorDocumento onEncontrado={onDocumento} id={`${id}-documento`} />}
      </div>
      </Animado>
      <div className="mt-2 space-y-0.5 text-xs leading-relaxed">
        <p role="status" aria-live="polite" className="flex items-center gap-1.5 font-medium text-slate-700 dark:text-slate-200">
          {cargando && <Loader2 size={12} className="animate-spin" aria-hidden />}
          {sobre ?? t("clientesVip.filtro.calculando")}
        </p>
        {ignorados.length > 0 && (
          <p role="alert" className="text-amber-800 dark:text-amber-300">
            {t(ignorados.length === 1 ? "clientesVip.filtro.ignorado" : "clientesVip.filtro.ignorados", { cuales: ignorados.join(", ") })}
          </p>
        )}
        {aviso && <p className={NOTA}>{aviso}</p>}
        {sucursalYOtro(filtro) && <p className={NOTA}>{t("clientesVip.filtro.sucursalYOtro")}</p>}
        {abierto && !hayCanal && <p className={NOTA}>{t("clientesVip.filtro.sinCanal")}</p>}
        {copiado === "no" && <p role="alert" className="text-red-700 dark:text-red-400">{t("clientesVip.filtro.noCopio")}</p>}
        {/* Por qué el sexo y la edad están apagados, escrito (una vez por pantalla: en la fila del grupo B ya lo dice la
            de arriba). */}
        {abierto && porQuePersona && <p id={`${id}-persona`} className={NOTA}>{porQuePersona}</p>}
      </div>
    </section>
  );
}
