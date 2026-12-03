"use client";
// La pestaña «Relacionadas» de Listas de monitoreo (productos relacionados,
// Ivan, 03/12/2026, pedido de Santiago de pricing): cada producto de Tienda
// Inglesa con su código (R-000123) y, al costado, el mismo producto en las
// otras cadenas: precio, si está de oferta, de cuánto a cuánto cambió, cuánto
// más caro o barato que Tienda, cuánto coincide y si Doña Tina vio que la
// foto es otra (para reclamarle al proveedor). Lo que la lista tiene sin
// producto de Tienda queda abajo, para relacionarlo.
import { useState } from "react";
import {
  ArrowDown, ArrowUp, Camera, ExternalLink, Loader2, RefreshCw, Trash2,
} from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { relacionadosApi, watchlistApi, type Relacion, type WatchlistConItems, type WatchlistItem } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import { cambio, coincideBusqueda, estaDeOferta } from "@/lib/precios/relacionados";
import { diferenciaConTi, textoDiferencia } from "@/lib/precios/soloEste";
import { preguntar } from "@/store/preguntas";
import { CadenaBadge } from "@/components/precios/cadenaConfig";
import FotoCadena from "@/components/precios/FotoCadena";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import { PildoraCoincidencia } from "@/components/precios/GemelosModal";

function fecha(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString(locale, { day: "2-digit", month: "2-digit" });
}

function Diferencia({ it, rel }: { it: WatchlistItem; rel: Relacion }) {
  const { t } = useTranslation();
  const precioTi = rel.ti_oferta ?? rel.ti_precio;
  const dif = diferenciaConTi(it.precio_actual, it.moneda, precioTi, rel.ti_moneda, null);
  if (dif === null) return null;
  const r = Math.round(dif);
  return (
    <span
      title={r > 0 ? t("precios.solo.ti.masCara", { pct: r }) : r < 0 ? t("precios.solo.ti.masBarata", { pct: Math.abs(r) }) : t("precios.solo.ti.igual")}
      className={`text-[10px] font-bold px-1.5 py-0.5 rounded-full tabular-nums ${
        r > 0
          ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400"
          : r < 0
            ? "bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-400"
            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
      }`}
    >
      {textoDiferencia(dif)} <span className="font-medium opacity-70">{t("precios.solo.ti.vsTi")}</span>
    </span>
  );
}

function FilaPar({ it, rel, puedeBorrar, onBorrar }: { it: WatchlistItem; rel: Relacion; puedeBorrar: boolean; onBorrar: () => void }) {
  const { t, i18n } = useTranslation();
  const oferta = estaDeOferta({ precio_actual: it.precio_actual, precio_lista: it.precio_lista ?? null });
  const movio = cambio({ precio_actual: it.precio_actual, antes: it.antes ?? null });
  const como = it.como ? t(`precios.relacionados.como.${it.como}`) : null;
  return (
    <div className="flex items-center gap-2.5 py-2">
      <FotoCadena src={it.imagen} alt={it.nombre} className="w-10 h-10" />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 flex-wrap">
          <CadenaBadge tienda={it.tienda} />
          <a
            href={/^https?:\/\//i.test(it.url ?? "") ? it.url : undefined}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-slate-700 dark:text-slate-200 hover:text-brand-600 dark:hover:text-brand-400 truncate max-w-[16rem] sm:max-w-xs"
            title={it.nombre}
          >
            {it.nombre}
          </a>
        </div>
        <div className="flex items-center gap-1.5 flex-wrap mt-1">
          <PildoraCoincidencia pct={it.coincidencia} titulo={como ? t("precios.relacionados.coincideAyuda", { como }) : undefined} />
          {como && <span className="text-[10.5px] text-slate-400">{como}</span>}
          {it.foto_distinta === true && (
            <span className="inline-flex items-center gap-1 text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400" title={t("precios.relacionados.otraFotoAyuda")}>
              <Camera size={10} /> {t("precios.relacionados.otraFoto")}
            </span>
          )}
          {it.sucursal_nombre && <span className="text-[10.5px] text-slate-400 truncate">{it.sucursal_nombre}</span>}
          <span className="text-[10.5px] text-slate-400">
            {it.ultimo_chequeo ? t("precios.relacionados.chequeado", { fecha: fecha(it.ultimo_chequeo, i18n.language) }) : t("precios.listas.neverChecked")}
          </span>
        </div>
      </div>
      <div className="text-right shrink-0 space-y-0.5">
        <div className="flex items-center gap-1 justify-end">
          {movio && (
            <span
              className={`inline-flex items-center text-[10px] ${movio === "baja" ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}
              title={t("precios.relacionados.antes", { precio: fMoneyByCurrency(it.antes!.precio, it.antes!.moneda), fecha: fecha(it.antes!.desde, i18n.language) })}
            >
              {movio === "baja" ? <ArrowDown size={11} /> : <ArrowUp size={11} />}
              <span className="line-through opacity-70">{fMoneyByCurrency(it.antes!.precio, it.antes!.moneda)}</span>
            </span>
          )}
          <span className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(it.precio_actual, it.moneda)}</span>
        </div>
        <div className="flex items-center gap-1 justify-end">
          {oferta && (
            <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full" title={fMoneyByCurrency(it.precio_lista!, it.moneda)}>
              {t("precios.relacionados.oferta")}
            </span>
          )}
          <Diferencia it={it} rel={rel} />
        </div>
      </div>
      {puedeBorrar && (
        <button
          onClick={onBorrar}
          className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors shrink-0"
          title={t("precios.listas.unfollow")}
        >
          <Trash2 size={13} />
        </button>
      )}
    </div>
  );
}

export default function Relacionadas({
  lista, filtro, puedeIA, onCambio, onRecargar,
}: {
  lista: WatchlistConItems;
  filtro: string;
  puedeIA: boolean;
  /** La lista con lo nuevo (después de actualizar, revisar fotos o borrar). */
  onCambio: (lista: WatchlistConItems) => void;
  /** Volver a pedir todas las listas (después de guardar una relación). */
  onRecargar: () => void;
}) {
  const { t } = useTranslation();
  const [ocupada, setOcupada] = useState<{ id: number; que: "actualizar" | "fotos" | "borrar" } | null>(null);
  const relaciones = lista.relaciones ?? [];
  const activa = lista.estado === "activa";
  const propia = lista.es_propia;
  const visibles = relaciones.filter((r) => coincideBusqueda(filtro, r, lista.items));
  const sueltos = lista.items.filter((it) => !it.relacion_id);

  function conRelacion(relacion: Relacion, items: WatchlistItem[]) {
    onCambio({
      ...lista,
      relaciones: relaciones.map((r) => (r.id === relacion.id ? relacion : r)),
      items: [...lista.items.filter((it) => it.relacion_id !== relacion.id), ...items],
    });
  }

  async function actualizar(rel: Relacion) {
    setOcupada({ id: rel.id, que: "actualizar" });
    try {
      const { data } = await relacionadosApi.actualizar(rel.id);
      conRelacion(data.relacion, data.items);
      toast.success(data.al_dia ? t("precios.relacionados.yaAlDia") : t("precios.relacionados.actualizada", { codigo: rel.codigo }));
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorActualizar")));
    } finally {
      setOcupada(null);
    }
  }

  async function revisarFotos(rel: Relacion) {
    setOcupada({ id: rel.id, que: "fotos" });
    try {
      const { data } = await relacionadosApi.revisarFotos(rel.id);
      conRelacion(data.relacion, data.items);
      if (data.ia === "fallo") toast.error(t("precios.relacionados.iaFallo"));
      else {
        const distintas = data.resultados.filter((r) => r.foto === "distinta").length;
        const noSon = data.resultados.filter((r) => !r.mismo).length;
        toast.success(t("precios.relacionados.fotosRevisadas", { count: distintas }));
        if (noSon) toast.warning(t("precios.relacionados.noSonTodos", { count: noSon }));
      }
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorFotos")));
    } finally {
      setOcupada(null);
    }
  }

  async function borrar(rel: Relacion) {
    const cuantos = lista.items.filter((it) => it.relacion_id === rel.id).length;
    if (!(await preguntar({
      texto: t("precios.relacionados.borrarPregunta", { codigo: rel.codigo }),
      detalle: t("precios.relacionados.borrarDetalle", { count: cuantos }),
      si: t("precios.relacionados.borrar"),
      peligro: true,
    }))) return;
    setOcupada({ id: rel.id, que: "borrar" });
    try {
      await relacionadosApi.borrar(rel.id);
      onCambio({
        ...lista,
        relaciones: relaciones.filter((r) => r.id !== rel.id),
        items: lista.items.filter((it) => it.relacion_id !== rel.id),
      });
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorBorrar")));
    } finally {
      setOcupada(null);
    }
  }

  async function sacarItem(itemId: number) {
    try {
      await watchlistApi.eliminarItem(itemId);
      onCambio({ ...lista, items: lista.items.filter((it) => it.id !== itemId) });
    } catch {
      toast.error(t("precios.listas.itemDeleteError"));
    }
  }

  if (relaciones.length === 0 && sueltos.length === 0) {
    return <p className="text-xs text-slate-400 text-center py-6">{t("precios.relacionados.vacia")}</p>;
  }

  return (
    <div className="divide-y divide-slate-100 dark:divide-slate-800">
      {filtro.trim() && visibles.length === 0 && (
        <p className="text-xs text-slate-400 text-center py-5">{t("precios.relacionados.sinResultados")}</p>
      )}
      {visibles.map((rel) => {
        const pares = lista.items.filter((it) => it.relacion_id === rel.id);
        const ocupadaAca = ocupada?.id === rel.id ? ocupada.que : null;
        const ti = { sku: rel.ti_sku, nombre: rel.ti_nombre, moneda: rel.ti_moneda, precio: rel.ti_precio, oferta: rel.ti_oferta,
                     foto_chica: rel.ti_foto, foto_grande: null, gtin: rel.ti_gtin, marca: rel.ti_marca };
        return (
          <div key={rel.id} className="px-4 sm:px-5 py-4 flex flex-col lg:flex-row gap-3 lg:gap-5">
            {/* Tienda Inglesa */}
            <div className="lg:w-64 shrink-0 flex lg:flex-col gap-3">
              <FotoCadena src={rel.ti_foto} alt={rel.ti_nombre} className="w-16 h-16 lg:w-24 lg:h-24" />
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-[10.5px] font-bold font-mono px-1.5 py-0.5 rounded bg-brand-600/10 text-brand-700 dark:text-brand-300" title={t("precios.relacionados.codigoAyuda")}>
                    {rel.codigo}
                  </span>
                  <span className="text-[10.5px] text-slate-500 dark:text-slate-400 tabular-nums">SKU {rel.ti_sku}</span>
                </div>
                <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 leading-snug">{rel.ti_nombre}</p>
                {rel.ti_precio !== null && (
                  <div className="flex items-baseline gap-1.5 flex-wrap">
                    <span className="text-base font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(rel.ti_oferta ?? rel.ti_precio, rel.ti_moneda)}</span>
                    {rel.ti_oferta !== null && rel.ti_oferta < rel.ti_precio && (
                      <>
                        <span className="text-[11px] text-slate-400 line-through">{fMoneyByCurrency(rel.ti_precio, rel.ti_moneda)}</span>
                        <span className="text-[10px] font-bold bg-red-50 text-red-600 dark:bg-red-950 dark:text-red-400 px-1.5 py-0.5 rounded-full">{t("precios.relacionados.oferta")}</span>
                      </>
                    )}
                  </div>
                )}
                <div className="flex items-center gap-1 flex-wrap pt-1">
                  {activa && (
                    <button
                      onClick={() => actualizar(rel)}
                      disabled={!!ocupadaAca}
                      className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                      title={t("precios.relacionados.actualizarAyuda")}
                    >
                      {ocupadaAca === "actualizar" ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
                      {t("precios.relacionados.actualizar")}
                    </button>
                  )}
                  {propia && activa && puedeIA && pares.length > 0 && (
                    <button
                      onClick={() => revisarFotos(rel)}
                      disabled={!!ocupadaAca}
                      className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                      title={t("precios.relacionados.fotosAyuda")}
                    >
                      {ocupadaAca === "fotos" ? <Loader2 size={12} className="animate-spin" /> : <Camera size={12} />}
                      {t("precios.relacionados.revisarFotos")}
                    </button>
                  )}
                  {propia && activa && (
                    <BuscarGemelos
                      origen={{ tipo: "ti", ti }}
                      destino={{ watchlistId: lista.id, nombre: lista.nombre }}
                      onGuardado={onRecargar}
                      className="!px-2 !py-1 !rounded-lg"
                    />
                  )}
                  {propia && (
                    <button
                      onClick={() => borrar(rel)}
                      disabled={!!ocupadaAca}
                      className="text-slate-300 hover:text-red-500 dark:text-slate-600 dark:hover:text-red-400 transition-colors px-1 disabled:opacity-40"
                      title={t("precios.relacionados.borrar")}
                    >
                      {ocupadaAca === "borrar" ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
                    </button>
                  )}
                </div>
              </div>
            </div>

            {/* Las otras cadenas */}
            <div className="flex-1 min-w-0 divide-y divide-slate-50 dark:divide-slate-800/70 lg:border-l lg:border-slate-100 lg:dark:border-slate-800 lg:pl-5">
              {pares.length === 0 && <p className="text-xs text-slate-400 py-3">{t("precios.relacionados.sinPares")}</p>}
              {pares.map((it) => (
                <FilaPar key={it.id} it={it} rel={rel} puedeBorrar={propia} onBorrar={() => sacarItem(it.id)} />
              ))}
            </div>
          </div>
        );
      })}

      {sueltos.length > 0 && !filtro.trim() && (
        <div className="px-4 sm:px-5 py-4 space-y-1">
          <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wide">{t("precios.relacionados.sinTienda")}</p>
          {sueltos.map((it) => (
            <div key={it.id} className="flex items-center gap-2.5 py-1.5">
              <CadenaBadge tienda={it.tienda} />
              <span className="text-xs text-slate-700 dark:text-slate-200 truncate flex-1 min-w-0">{it.nombre}</span>
              <span className="text-xs font-bold text-slate-900 dark:text-slate-100 shrink-0">{fMoneyByCurrency(it.precio_actual, it.moneda)}</span>
              {propia && activa && (
                <BuscarGemelos origen={{ tipo: "item", item: it }} destino={{ watchlistId: lista.id, nombre: lista.nombre }} onGuardado={onRecargar} />
              )}
              <a
                href={/^https?:\/\//i.test(it.url ?? "") ? it.url : undefined}
                target="_blank"
                rel="noopener noreferrer"
                className="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 shrink-0"
                title={t("precios.viewInStore")}
              >
                <ExternalLink size={13} />
              </a>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
