"use client";
// «Buscar gemelos» (productos relacionados, Ivan, 03/12/2026, pedido de
// Santiago de pricing): un producto de Tienda Inglesa y el mismo producto en
// las otras cadenas, para guardarlos juntos en una lista relacionada.
//
// 1. Si se empieza desde otra cadena (Buscar precios o una lista), primero
//    el producto de Tienda que es ese (Doña Tina lo propone; se puede elegir
//    otro o buscarlo a mano).
// 2. Se busca en las cadenas: cada candidato con su porcentaje (nombre,
//    marca, tamaño, código de barras, precio) y lo que vio Doña Tina en las
//    fotos. Vienen tildados los sugeridos, uno por cadena.
// 3. Se guarda en una lista relacionada; la relación queda con su código
//    (R-000123). El servidor: backend/app/api/routes/relacionados.py.
import { useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, Check, ExternalLink, Loader2, Search, Sparkles, X } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import {
  relacionadosApi, watchlistApi,
  type GemelosResponse, type ProductoTi, type PublicacionGemelo, type TiParaResponse, type WatchlistItem,
} from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import {
  alternar, claveCandidato, elegidosIniciales, motivos, porTienda, tonoCoincidencia, type CandidatoGemelo,
} from "@/lib/precios/relacionados";
import { CadenaBadge } from "@/components/precios/cadenaConfig";
import { DonaTinaTrabajando } from "@/components/DonaTinaTrabajando";
import FotoCadena from "@/components/precios/FotoCadena";

export type OrigenGemelos =
  | { tipo: "ti"; ti: ProductoTi }
  | { tipo: "competencia"; producto: PublicacionGemelo }
  | { tipo: "item"; item: WatchlistItem };

export interface DestinoGemelos {
  watchlistId: number;
  nombre: string;
}

export interface Guardado {
  watchlistId: number;
  codigo: string;
}

const NUEVA = -1;

function publicacionDeItem(it: WatchlistItem): PublicacionGemelo {
  return {
    tienda: it.tienda, nombre: it.nombre, precio: it.precio_actual, precio_lista: it.precio_lista ?? null,
    moneda: it.moneda, sku: it.sku, barcode: it.barcode ?? null, url: it.url, sucursal_id: it.sucursal_id,
    sucursal_nombre: it.sucursal_nombre, termino: it.termino_busqueda,
  };
}

export function PildoraCoincidencia({ pct, titulo }: { pct: number | null | undefined; titulo?: string }) {
  if (pct === null || pct === undefined) return null;
  const tono = tonoCoincidencia(pct);
  const clases = tono === "alto"
    ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-400"
    : tono === "medio"
      ? "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400"
      : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300";
  return (
    <span title={titulo} className={`inline-flex items-center text-[10.5px] font-bold px-1.5 py-0.5 rounded-full tabular-nums shrink-0 ${clases}`}>
      {pct} %
    </span>
  );
}

function PrecioTi({ ti }: { ti: ProductoTi }) {
  if (ti.precio === null) return null;
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <span className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(ti.oferta ?? ti.precio, ti.moneda)}</span>
      {ti.oferta !== null && ti.oferta < ti.precio && (
        <span className="text-[11px] text-slate-400 line-through">{fMoneyByCurrency(ti.precio, ti.moneda)}</span>
      )}
    </span>
  );
}

export default function GemelosModal({
  origen, destino, onClose, onGuardado,
}: {
  origen: OrigenGemelos;
  /** La lista donde se guarda, si ya está decidida (desde una lista). */
  destino?: DestinoGemelos;
  onClose: () => void;
  onGuardado?: (g: Guardado) => void;
}) {
  const { t } = useTranslation();
  const incluir = useMemo<PublicacionGemelo | null>(
    () => (origen.tipo === "competencia" ? origen.producto : origen.tipo === "item" ? publicacionDeItem(origen.item) : null),
    [origen],
  );
  const [paso, setPaso] = useState<"ti" | "buscando" | "elegir">(origen.tipo === "ti" ? "buscando" : "ti");
  const [ti, setTi] = useState<ProductoTi | null>(origen.tipo === "ti" ? origen.ti : null);
  const [tiPara, setTiPara] = useState<TiParaResponse | null>(null);
  const [q, setQ] = useState("");
  const [buscadosTi, setBuscadosTi] = useState<ProductoTi[] | null>(null);
  const [buscandoTi, setBuscandoTi] = useState(false);
  const [res, setRes] = useState<GemelosResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [segundos, setSegundos] = useState(0);
  const [elegidos, setElegidos] = useState<Set<string>>(new Set());
  const [listas, setListas] = useState<{ id: number; nombre: string; relacionada: boolean }[] | null>(null);
  const [listaId, setListaId] = useState<number>(destino?.watchlistId ?? NUEVA);
  const [nuevaLista, setNuevaLista] = useState(t("precios.relacionados.listaPorDefecto"));
  const [guardando, setGuardando] = useState(false);

  // Escape cierra solo este (no el detalle del producto que está abajo).
  useEffect(() => {
    const alApretar = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopImmediatePropagation();
      onClose();
    };
    window.addEventListener("keydown", alApretar, true);
    return () => window.removeEventListener("keydown", alApretar, true);
  }, [onClose]);

  // Paso 1: el de Tienda para el de la otra cadena.
  useEffect(() => {
    if (origen.tipo === "ti" || !incluir) return;
    let vivo = true;
    relacionadosApi.tiPara(incluir)
      .then(({ data }) => {
        if (!vivo) return;
        setTiPara(data);
        setTi(data.elegido ?? null);
      })
      .catch((e) => vivo && setError(extractErrorDetail(e, t("precios.relacionados.errorTi"))));
    return () => { vivo = false; };
  }, [origen.tipo, incluir, t]);

  // Paso 2: buscar en las cadenas.
  useEffect(() => {
    if (paso !== "buscando" || !ti) return;
    let vivo = true;
    setSegundos(0);
    const reloj = setInterval(() => setSegundos((s) => s + 1), 1000);
    relacionadosApi.gemelos(ti.sku, incluir)
      .then(({ data }) => {
        if (!vivo) return;
        setRes(data);
        setElegidos(elegidosIniciales(data.candidatos));
        setPaso("elegir");
      })
      .catch((e) => vivo && setError(extractErrorDetail(e, t("precios.relacionados.errorBuscar"))))
      .finally(() => clearInterval(reloj));
    return () => { vivo = false; clearInterval(reloj); };
  }, [paso, ti, incluir, t]);

  // Paso 3: a qué lista (las propias y activas, primero las relacionadas).
  useEffect(() => {
    if (paso !== "elegir" || destino || listas) return;
    watchlistApi.listar()
      .then(({ data }) => {
        const propias = data
          .filter((l) => l.es_propia && l.estado === "activa")
          .map((l) => ({ id: l.id, nombre: l.nombre, relacionada: l.tipo === "relacionada" }))
          .sort((a, b) => Number(b.relacionada) - Number(a.relacionada));
        setListas(propias);
        const primera = propias.find((l) => l.relacionada);
        if (primera) setListaId(primera.id);
      })
      .catch(() => setListas([]));
  }, [paso, destino, listas]);

  async function buscarTi(e?: React.FormEvent) {
    e?.preventDefault();
    if (!q.trim()) return;
    setBuscandoTi(true);
    try {
      const { data } = await relacionadosApi.tiBuscar(q.trim());
      setBuscadosTi(data.items);
    } catch (err) {
      toast.error(extractErrorDetail(err, t("precios.relacionados.errorTi")));
    } finally {
      setBuscandoTi(false);
    }
  }

  async function guardar() {
    if (!ti || !res) return;
    const productos = res.candidatos
      .filter((c) => elegidos.has(claveCandidato(c)))
      .map((c) => ({
        tienda: c.tienda, nombre: c.nombre, precio: c.precio, precio_lista: c.precio_lista, moneda: c.moneda, sku: c.sku,
        barcode: c.barcode, marca: c.marca, url: c.url, sucursal_id: c.sucursal_id, sucursal_nombre: c.sucursal_nombre,
        termino: c.termino, como: c.como, imagen: c.imagen, foto: c.foto,
      }));
    const itemIds = origen.tipo === "item" ? [origen.item.id] : [];
    if (!productos.length && !itemIds.length) {
      toast.error(t("precios.relacionados.elegiUno"));
      return;
    }
    setGuardando(true);
    try {
      const { data } = await relacionadosApi.guardar({
        ti_sku: ti.sku,
        watchlist_id: listaId === NUEVA ? null : listaId,
        nueva_lista: listaId === NUEVA ? nuevaLista.trim() : null,
        productos,
        item_ids: itemIds,
      });
      const codigo = data.relacion.codigo;
      toast.success(t("precios.relacionados.guardada", { codigo, lista: data.lista_nombre }), {
        action: {
          label: t("precios.relacionados.verla"),
          onClick: () => { window.location.href = `/precios/listas?tab=relacionadas&codigo=${encodeURIComponent(codigo)}`; },
        },
      });
      onGuardado?.({ watchlistId: data.watchlist_id, codigo: data.relacion.codigo });
      onClose();
    } catch (e) {
      toast.error(extractErrorDetail(e, t("precios.relacionados.errorGuardar")));
    } finally {
      setGuardando(false);
    }
  }

  const grupos = res ? porTienda(res.candidatos) : [];
  const cuantos = res ? res.candidatos.filter((c) => elegidos.has(claveCandidato(c))).length : 0;

  return createPortal(
    <div className="fixed inset-0 z-[80] bg-black/50 flex items-center justify-center p-2 sm:p-4" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="gemelos-titulo"
        className="bg-white dark:bg-slate-900 rounded-2xl shadow-xl w-full max-w-3xl max-h-[92vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-slate-100 dark:border-slate-800">
          <div className="min-w-0">
            <p id="gemelos-titulo" className="text-sm font-semibold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
              <Sparkles size={15} className="text-brand-500" /> {t("precios.relacionados.boton")}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{t("precios.relacionados.ayudaModal")}</p>
          </div>
          <button onClick={onClose} aria-label={t("common.close")} className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 shrink-0">
            <X size={18} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          {error && (
            <div className="flex items-start gap-2 text-sm text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 rounded-xl px-3 py-2.5">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" /> {error}
            </div>
          )}

          {/* Paso 1: el producto de Tienda Inglesa */}
          {paso === "ti" && !error && (
            <div className="space-y-3">
              {incluir && (
                <div className="flex items-center gap-2 flex-wrap text-xs text-slate-500 dark:text-slate-400">
                  <CadenaBadge tienda={incluir.tienda} />
                  <span className="font-medium text-slate-700 dark:text-slate-200">{incluir.nombre}</span>
                  <span>{incluir.precio === null ? t("precios.relacionados.noEnSucursal") : fMoneyByCurrency(incluir.precio, incluir.moneda)}</span>
                </div>
              )}
              <p className="text-sm font-medium text-slate-800 dark:text-slate-100">{t("precios.relacionados.cualEsDeTienda")}</p>
              {!tiPara ? (
                <div className="flex items-center gap-2 text-sm text-slate-500 py-6 justify-center">
                  <Loader2 size={16} className="animate-spin" /> {t("precios.relacionados.buscandoTi")}
                </div>
              ) : (
                <div className="space-y-1.5">
                  {tiPara.opciones.length === 0 && (
                    <p className="text-xs text-slate-500">{t("precios.relacionados.sinOpcionesTi")}</p>
                  )}
                  {[...tiPara.opciones, ...(buscadosTi ?? []).filter((b) => !tiPara.opciones.some((o) => o.sku === b.sku))].map((o) => (
                    <OpcionTi
                      key={o.sku}
                      p={o}
                      pct={"coincidencia" in o ? (o as { coincidencia: number }).coincidencia : null}
                      elegida={ti?.sku === o.sku}
                      propuesta={tiPara.elegido?.sku === o.sku ? tiPara.como : null}
                      onElegir={() => setTi(o)}
                    />
                  ))}
                  {tiPara.ia === "sin_permiso" && (
                    <p className="text-[11px] text-slate-400">{t("precios.relacionados.sinIaTi")}</p>
                  )}
                </div>
              )}
              <form onSubmit={buscarTi} className="flex gap-2">
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder={t("precios.relacionados.buscarEnTienda")}
                  className="input text-xs flex-1"
                />
                <button type="submit" disabled={buscandoTi || !q.trim()} className="btn-ghost text-xs flex items-center gap-1.5 disabled:opacity-40">
                  {buscandoTi ? <Loader2 size={13} className="animate-spin" /> : <Search size={13} />} {t("precios.search")}
                </button>
              </form>
              {buscadosTi && buscadosTi.length === 0 && <p className="text-xs text-slate-400">{t("precios.relacionados.nadaEnTienda")}</p>}
            </div>
          )}

          {/* Paso 2: buscando */}
          {paso === "buscando" && !error && (
            <div className="flex flex-col items-center text-center gap-3 py-8">
              <DonaTinaTrabajando size={84} />
              <p className="text-sm text-slate-700 dark:text-slate-200 max-w-md">
                {t("precios.relacionados.buscando", { nombre: ti?.nombre ?? "" })}
              </p>
              <p className="text-xs text-slate-400 tabular-nums">{t("precios.relacionados.tarda", { s: segundos })}</p>
            </div>
          )}

          {/* Paso 3: elegir */}
          {paso === "elegir" && res && (
            <div className="space-y-4">
              <div className="flex items-center gap-3 rounded-xl bg-brand-50/60 dark:bg-brand-950/30 px-3 py-2.5">
                <FotoCadena src={res.ti.foto_chica} alt={res.ti.nombre} className="w-12 h-12" />
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">Tienda Inglesa · SKU {res.ti.sku}</p>
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{res.ti.nombre}</p>
                </div>
                <PrecioTi ti={res.ti} />
              </div>

              {res.candidatos.length === 0 && (
                <p className="text-sm text-slate-500 text-center py-6">{t("precios.relacionados.noEncontre")}</p>
              )}

              {grupos.map((g) => (
                <div key={g.tienda} className="space-y-1.5">
                  <CadenaBadge tienda={g.tienda} />
                  {g.candidatos.map((c) => (
                    <FilaCandidato
                      key={claveCandidato(c)}
                      c={c}
                      tildado={elegidos.has(claveCandidato(c))}
                      onTildar={() => setElegidos((e) => alternar(e, res.candidatos, claveCandidato(c)))}
                    />
                  ))}
                </div>
              ))}

              <div className="text-[11px] text-slate-400 space-y-0.5">
                {res.sin_encontrar.length > 0 && <p>{t("precios.relacionados.noEsta", { cadenas: res.sin_encontrar.join(", ") })}</p>}
                {res.sin_tiempo.length > 0 && <p>{t("precios.relacionados.noContestaron", { cadenas: res.sin_tiempo.join(", ") })}</p>}
                {res.ia === "sin_permiso" && <p>{t("precios.relacionados.sinIa")}</p>}
                {res.ia === "fallo" && <p>{t("precios.relacionados.iaFallo")}</p>}
                {res.usage?.cost_usd > 0 && <p>{t("precios.relacionados.costo", { usd: res.usage.cost_usd.toFixed(3) })}</p>}
              </div>
            </div>
          )}
        </div>

        <div className="border-t border-slate-100 dark:border-slate-800 px-5 py-3 flex flex-wrap items-center gap-2 justify-end">
          {paso === "ti" && (
            <button
              onClick={() => { setError(null); setPaso("buscando"); }}
              disabled={!ti}
              className="btn-primary text-sm flex items-center gap-2 disabled:opacity-40"
            >
              <Search size={15} /> {t("precios.relacionados.buscarGemelosDeEste")}
            </button>
          )}
          {paso === "elegir" && res && res.candidatos.length > 0 && (
            <>
              {destino ? (
                <span className="text-xs text-slate-500 mr-auto">{t("precios.relacionados.seGuardaEn", { lista: destino.nombre })}</span>
              ) : (
                <div className="flex items-center gap-2 mr-auto flex-wrap">
                  <label className="text-xs text-slate-500" htmlFor="gemelos-lista">{t("precios.relacionados.guardarEn")}</label>
                  <select
                    id="gemelos-lista"
                    value={listaId}
                    onChange={(e) => setListaId(Number(e.target.value))}
                    className="input text-xs py-1.5"
                  >
                    {(listas ?? []).map((l) => <option key={l.id} value={l.id}>{l.nombre}</option>)}
                    <option value={NUEVA}>{t("precios.relacionados.nuevaLista")}</option>
                  </select>
                  {listaId === NUEVA && (
                    <input
                      value={nuevaLista}
                      onChange={(e) => setNuevaLista(e.target.value)}
                      maxLength={120}
                      className="input text-xs py-1.5 w-48"
                      aria-label={t("precios.relacionados.nombreLista")}
                    />
                  )}
                </div>
              )}
              <button
                onClick={guardar}
                disabled={guardando || (cuantos === 0 && origen.tipo !== "item") || (listaId === NUEVA && !destino && !nuevaLista.trim())}
                className="btn-primary text-sm flex items-center gap-2 disabled:opacity-40"
              >
                {guardando ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
                {t("precios.relacionados.guardar", { count: cuantos })}
              </button>
            </>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

function OpcionTi({
  p, pct, elegida, propuesta, onElegir,
}: {
  p: ProductoTi;
  pct: number | null;
  elegida: boolean;
  propuesta: string | null;
  onElegir: () => void;
}) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      onClick={onElegir}
      className={`w-full flex items-center gap-3 rounded-xl border px-3 py-2 text-left transition-colors ${
        elegida
          ? "border-brand-500 bg-brand-50/70 dark:bg-brand-950/40"
          : "border-slate-200 dark:border-slate-700 hover:border-brand-300 dark:hover:border-brand-700"
      }`}
    >
      <FotoCadena src={p.foto_chica} alt={p.nombre} className="w-10 h-10" />
      <div className="min-w-0 flex-1">
        <p className="text-[11px] text-slate-500 dark:text-slate-400">SKU {p.sku}</p>
        <p className="text-sm text-slate-800 dark:text-slate-100 truncate">{p.nombre}</p>
        {propuesta && (
          <p className="text-[11px] font-medium text-brand-600 dark:text-brand-400">
            {propuesta === "ficha" ? t("precios.relacionados.porLaFicha") : propuesta === "ia" ? t("precios.relacionados.proponeDonaTina") : propuesta === "codigo" ? t("precios.relacionados.mismoCodigo") : t("precios.relacionados.elMasParecido")}
          </p>
        )}
      </div>
      <PildoraCoincidencia pct={pct} />
      <PrecioTi ti={p} />
      <span className={`w-4 h-4 rounded-full border-2 shrink-0 ${elegida ? "border-brand-600 bg-brand-600" : "border-slate-300 dark:border-slate-600"}`} />
    </button>
  );
}

function FilaCandidato({ c, tildado, onTildar }: { c: CandidatoGemelo; tildado: boolean; onTildar: () => void }) {
  const { t } = useTranslation();
  const oferta = c.precio !== null && c.precio_lista !== null && c.precio_lista > c.precio;
  return (
    <label
      className={`flex items-center gap-3 rounded-xl border px-3 py-2 cursor-pointer transition-colors ${
        tildado ? "border-brand-500 bg-brand-50/60 dark:bg-brand-950/30" : "border-slate-200 dark:border-slate-700 hover:border-brand-300 dark:hover:border-brand-700"
      }`}
    >
      <input type="checkbox" checked={tildado} onChange={onTildar} className="accent-brand-600 w-4 h-4 shrink-0" />
      <FotoCadena src={c.imagen} alt={c.nombre} className="w-11 h-11" />
      <div className="min-w-0 flex-1">
        <p className="text-sm text-slate-800 dark:text-slate-100 line-clamp-2 leading-snug">{c.nombre}</p>
        <div className="flex items-center gap-1.5 flex-wrap mt-0.5">
          <PildoraCoincidencia pct={c.coincidencia} titulo={motivos(c.detalle).join(" · ")} />
          {c.como === "ficha" && (
            <span className="text-[10.5px] font-medium text-emerald-700 dark:text-emerald-400" title={t("precios.relacionados.deLaFichaAyuda")}>
              {t("precios.relacionados.deLaFicha")}
            </span>
          )}
          {c.ia === true && (
            <span className="text-[10.5px] font-medium text-emerald-700 dark:text-emerald-400">{t("precios.relacionados.esElMismo")}</span>
          )}
          {c.ia === false && (
            <span className="text-[10.5px] font-medium text-rose-600 dark:text-rose-400" title={c.por_que ?? undefined}>
              {t("precios.relacionados.noEsElMismo")}{c.por_que ? `: ${c.por_que}` : ""}
            </span>
          )}
          {/* «Otra foto» solo importa si es el mismo producto. */}
          {c.foto === "distinta" && c.ia !== false && (
            <span className="text-[10.5px] font-semibold px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950/50 dark:text-amber-400" title={[t("precios.relacionados.otraFotoAyuda"), c.por_que].filter(Boolean).join(": ")}>
              {t("precios.relacionados.otraFoto")}
            </span>
          )}
          {c.sucursales > 1 && <span className="text-[10.5px] text-slate-400">{t("precios.relacionados.sucursales", { count: c.sucursales })}</span>}
        </div>
      </div>
      <div className="text-right shrink-0">
        {c.precio === null
          ? <p className="text-xs text-slate-400">{t("precios.relacionados.noEnSucursal")}</p>
          : <p className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(c.precio, c.moneda)}</p>}
        {oferta && <p className="text-[11px] text-slate-400 line-through">{fMoneyByCurrency(c.precio_lista!, c.moneda)}</p>}
      </div>
      <a
        href={/^https?:\/\//i.test(c.url) ? c.url : undefined}
        target="_blank"
        rel="noopener noreferrer"
        onClick={(e) => e.stopPropagation()}
        className="text-slate-400 hover:text-brand-600 dark:hover:text-brand-400 shrink-0"
        title={t("precios.viewInStore")}
      >
        <ExternalLink size={14} />
      </a>
    </label>
  );
}
