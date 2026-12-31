"use client";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslation } from "react-i18next";
import { ArrowDown, ArrowLeft, ArrowLeftRight, ArrowUp, ExternalLink, Loader2, RotateCcw } from "lucide-react";
import { CadenaBadge } from "@/components/precios/cadenaConfig";
import AvisoDeHistoria from "@/components/ui/AvisoDeHistoria";
import { watchlistApi, type ProductoDelAviso, type ProductosDelAviso } from "@/lib/api";
import { fMoneyByCurrency, fNum } from "@/lib/format";
import { diaCorto, rangoDelAviso } from "@/lib/precios/cambios";
import { cambio } from "@/lib/precios/relacionados";

/**
 * La lista del aviso único de los cambios de precio (Ivan, 28/12/2026: «una
 * notificación única que yo al cliquear me lleva a una lista de productos
 * formada por esa notificación»): los productos que cambiaron y nada más, de
 * cuánto a cuánto. La abre la campanita con `?aviso=<de>-<hasta>`; al abrir
 * el aviso queda leído y el próximo chequeo arma uno nuevo. Los productos los
 * trae el servidor por páginas (backend/app/services/aviso_de_precios.py).
 */
export default function CambiosDePrecioPage() {
  return <Suspense fallback={null}><DelLink /></Suspense>;
}

/** Con otro aviso, arranca de cero (la página 1). */
function DelLink() {
  const aviso = useSearchParams().get("aviso");
  return <CambiosDePrecio key={aviso} rango={rangoDelAviso(aviso)} />;
}

function CambiosDePrecio({ rango }: { rango: { de: number; hasta: number } | null }) {
  const { t } = useTranslation();
  const [pagina, setPagina] = useState(1);
  const [intento, setIntento] = useState(0);
  const [traido, setTraido] = useState<{ pedido: string; datos: ProductosDelAviso | null } | null>(null);
  const de = rango?.de, hasta = rango?.hasta;
  const pedido = `${pagina}:${intento}`;

  useEffect(() => {
    if (de === undefined || hasta === undefined) return;
    let vivo = true;
    watchlistApi.productosDelAviso(de, hasta, pagina)
      .then(({ data }) => { if (vivo) setTraido({ pedido, datos: data }); })
      .catch(() => { if (vivo) setTraido({ pedido, datos: null }); });
    return () => { vivo = false; };
  }, [de, hasta, pagina, pedido]);

  const cargando = rango !== null && traido?.pedido !== pedido;
  const datos = traido?.datos ?? null;
  const fallo = !cargando && traido !== null && !datos;
  const vacio = !rango || (!cargando && datos?.total === 0);

  function irA(n: number) {
    setPagina(n);
    window.scrollTo({ top: 0 });
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6 animate-fade-in">
      <div>
        <Link href="/precios/listas" className="inline-flex min-h-[40px] items-center gap-1.5 text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300 md:min-h-0 md:mb-2">
          <ArrowLeft size={14} aria-hidden /> {t("precios.cambios.lista.verListas")}
        </Link>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{t("precios.cambios.lista.titulo")}</h1>
        {datos && datos.total > 0 && <Resumen datos={datos} />}
        <AvisoDeHistoria texto={datos?.aviso_historia} className="mt-3" />
      </div>

      {vacio ? (
        <p className="card p-10 text-center text-sm text-slate-500 dark:text-slate-400">{t("precios.cambios.lista.vacio")}</p>
      ) : fallo ? (
        <div className="card py-8 flex flex-col items-center gap-2 text-center">
          <p className="text-sm text-slate-500 dark:text-slate-400">{t("precios.cambios.lista.error")}</p>
          <button
            type="button"
            onClick={() => setIntento((n) => n + 1)}
            className="flex min-h-[40px] items-center gap-1.5 text-xs px-3 rounded-lg bg-brand-600/10 text-brand-700 dark:text-brand-300 hover:bg-brand-600/20 transition-colors"
          >
            <RotateCcw size={13} aria-hidden /> {t("precios.listas.reintentarProductos")}
          </button>
        </div>
      ) : !datos ? (
        <div role="status" className="card py-10 flex items-center justify-center gap-2 text-sm text-slate-500 dark:text-slate-400">
          <Loader2 size={16} className="animate-spin" aria-hidden /> {t("precios.listas.cargandoProductos")}
        </div>
      ) : (
        <div className={`card overflow-hidden transition-opacity ${cargando ? "opacity-60" : ""}`} aria-busy={cargando}>
          <ul className="divide-y divide-slate-100 dark:divide-slate-800">
            {datos.productos.map((p) => <Renglon key={p.id} p={p} />)}
          </ul>
          {datos.paginas > 1 && (
            <nav
              aria-label={t("precios.relacionados.paginas")}
              className="flex items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 dark:border-slate-800 sm:px-5"
            >
              <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
                {t("precios.relacionados.mostrando", {
                  desde: fNum((datos.pagina - 1) * datos.por_pagina + 1),
                  hasta: fNum(Math.min(datos.pagina * datos.por_pagina, datos.total)),
                  total: fNum(datos.total),
                })}
              </span>
              <span className="flex gap-2">
                <BotonDePagina onClick={() => irA(datos.pagina - 1)} disabled={cargando || datos.pagina === 1}>
                  {t("precios.relacionados.anterior")}
                </BotonDePagina>
                <BotonDePagina onClick={() => irA(datos.pagina + 1)} disabled={cargando || datos.pagina === datos.paginas}>
                  {t("precios.relacionados.siguiente")}
                </BotonDePagina>
              </span>
            </nav>
          )}
        </div>
      )}
    </div>
  );
}

function BotonDePagina(props: { onClick: () => void; disabled: boolean; children: React.ReactNode }) {
  return (
    <button
      type="button"
      {...props}
      className="min-h-[40px] rounded-lg border border-slate-200 px-3 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-default disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[32px]"
    />
  );
}

/** «420 productos de tus listas cambiaron de precio el 28/12.» y cuántos subieron y bajaron. */
function Resumen({ datos }: { datos: ProductosDelAviso }) {
  const { t } = useTranslation();
  const { total, suben, bajan, otros, desde, ultimo } = datos;
  const resumen = t("precios.cambios.lista.resumen", { count: total, cuantos: fNum(total) });
  return (
    <>
      <p className="mt-0.5 text-sm text-slate-600 dark:text-slate-300">
        {desde && ultimo && desde !== ultimo
          ? t("precios.cambios.lista.entre", { resumen, desde: diaCorto(desde), hasta: diaCorto(ultimo) })
          : t("precios.cambios.lista.elDia", { resumen, dia: diaCorto(ultimo ?? desde ?? "") })}
      </p>
      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold">
        {suben > 0 && (
          <span className="inline-flex items-center gap-1 text-rose-700 dark:text-rose-300">
            <ArrowUp size={14} aria-hidden /> {t("precios.cambios.lista.suben", { count: suben, cuantos: fNum(suben) })}
          </span>
        )}
        {bajan > 0 && (
          <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-300">
            <ArrowDown size={14} aria-hidden /> {t("precios.cambios.lista.bajan", { count: bajan, cuantos: fNum(bajan) })}
          </span>
        )}
        {otros > 0 && (
          <span className="inline-flex items-center gap-1 text-slate-600 dark:text-slate-300">
            <ArrowLeftRight size={14} aria-hidden /> {t("precios.cambios.lista.otros", { count: otros, cuantos: fNum(otros) })}
          </span>
        )}
      </p>
    </>
  );
}

function Renglon({ p }: { p: ProductoDelAviso }) {
  const { t } = useTranslation();
  const sentido = cambio({ precio_actual: p.precio, moneda: p.moneda, antes: p.antes });
  const Flecha = sentido === "moneda" ? ArrowLeftRight : sentido === "baja" ? ArrowDown : ArrowUp;
  return (
    <li className="flex items-center gap-3 px-4 py-3 sm:px-5">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-slate-800 dark:text-slate-200">{p.nombre}</p>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
          <CadenaBadge tienda={p.tienda} />
          {p.sucursal_nombre && <span>{p.sucursal_nombre}</span>}
          <span className="hidden sm:inline">{p.lista}</span>
        </p>
      </div>
      <div className="shrink-0 text-right tabular-nums">
        {p.precio !== null && (
          <p className="flex items-center justify-end gap-1 text-sm font-bold text-slate-900 dark:text-slate-100">
            {sentido && (
              <Flecha
                size={14}
                aria-hidden
                className={sentido === "moneda" ? "text-slate-500 dark:text-slate-400" : sentido === "baja" ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}
              />
            )}
            {fMoneyByCurrency(p.precio, p.moneda)}
          </p>
        )}
        {p.antes && (
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            {t("precios.cambios.antes", { precio: fMoneyByCurrency(p.antes.precio, p.antes.moneda) })}
          </p>
        )}
        {p.precio_hoy !== null && (
          <p className="text-[11px] font-medium text-amber-700 dark:text-amber-300">
            {t("precios.cambios.lista.hoy", { precio: fMoneyByCurrency(p.precio_hoy, p.moneda_hoy) })}
          </p>
        )}
      </div>
      {/^https?:\/\//i.test(p.url) ? (
        <a
          href={p.url}
          target="_blank"
          rel="noopener noreferrer"
          title={t("precios.viewInStore")}
          aria-label={`${t("precios.viewInStore")}: ${p.nombre}`}
          className="flex h-10 w-8 shrink-0 items-center justify-center text-slate-400 transition-colors hover:text-brand-600 dark:hover:text-brand-400"
        >
          <ExternalLink size={14} aria-hidden />
        </a>
      ) : <span className="w-8 shrink-0" />}
    </li>
  );
}
