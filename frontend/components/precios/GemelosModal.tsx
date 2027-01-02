"use client";
// «Buscar gemelos» (productos relacionados, Ivan, 03/12/2026, pedido de
// Santiago de pricing): un producto de Tienda Inglesa y el mismo producto en
// las otras cadenas, para guardarlos juntos en una lista relacionada.
//
// 1. Si se empieza desde otra cadena (Buscar precios o una lista), primero
//    el producto de Tienda que es ese (Valentina lo propone; se puede elegir
//    otro o buscarlo a mano).
// 2. Se busca en las cadenas: cada candidato con su porcentaje (nombre,
//    marca, tamaño, código de barras, precio) y lo que vio Valentina en las
//    fotos. Vienen tildados los sugeridos, uno por cadena.
// 3. Se guarda en una lista relacionada; la relación queda con su código
//    (R-000123). El servidor: backend/app/api/routes/relacionados.py.
//
// Antes de buscar se elige qué (Ivan, 09/12/2026, por non food): el mismo
// producto (lo de siempre, viene marcado) o un «Equivalente de otra marca»
// (los aires acondicionados), con lo que Valentina tiene que tener en cuenta.
// Los equivalentes se guardan como los de «Buscar parecido»: a mano y sin ir
// a la ficha de cadenas.
//
// Antes de ir a las cadenas (02/01/2027, con la base viva de productos): lo
// que la base ya dio por el mismo producto que ese SKU (una persona, o una
// búsqueda de Valentina) aparece apenas se sabe cuál es el de Tienda,
// tildado, con de dónde salió, la foto, el precio, si está disponible y
// desde cuándo no cambia. Se puede guardar sin esperar la búsqueda, que
// sigue igual para encontrar los nuevos; lo que trae repetido no aparece dos
// veces (lib/precios/sugerencias.ts). Nada se guarda sin tocar «Guardar».
import { useEffect, useMemo, useRef, useState } from "react";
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
  claveCandidato, elegidosIniciales, motivos, porTienda, propuestosDescartados, tonoCoincidencia,
  TOPE_INDICACIONES, veredicto, type CandidatoGemelo, type ModoGemelos,
} from "@/lib/precios/relacionados";
import {
  alLlegarLaBusqueda, alternarConLaBase, claveDeLaBase, conLaBaseTildada, juntarConLaBase, publicacionDeLaBase,
  type OfrecidoDeLaBase, type SugerenciaDeLaBase,
} from "@/lib/precios/sugerencias";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { CadenaBadge } from "@/components/precios/cadenaConfig";
import { fraseDeLaQueNoRespondio, sinPorQue } from "@/lib/precios/soporte";
import ValentinaTrabajando from "@/components/ValentinaTrabajando";
import FotoCadena from "@/components/precios/FotoCadena";
import DatosDeLaBase from "@/components/precios/DatosDeLaBase";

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
  const { user } = useCurrentUser();
  const puedeIA = hasPermission(user, "ai.precios");
  const incluir = useMemo<PublicacionGemelo | null>(
    () => (origen.tipo === "competencia" ? origen.producto : origen.tipo === "item" ? publicacionDeItem(origen.item) : null),
    [origen],
  );
  // «preparar»: qué buscar (el mismo producto o un equivalente de otra marca).
  const [paso, setPaso] = useState<"preparar" | "ti" | "buscando" | "elegir">(origen.tipo === "ti" ? "preparar" : "ti");
  const [modo, setModo] = useState<ModoGemelos>("mismo");
  const [indicaciones, setIndicaciones] = useState("");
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
  // Lo que la base viva de productos ya conoce de ese producto de Tienda (02/01/2027). Las respuestas (la de la base y
  // la de las cadenas) pueden llegar en cualquier orden: cada una mira lo que ya llegó de la otra.
  const [deLaBase, setDeLaBase] = useState<SugerenciaDeLaBase[]>([]);
  const deLaBaseRef = useRef<SugerenciaDeLaBase[]>([]);
  const resRef = useRef<GemelosResponse | null>(null);
  useEffect(() => { deLaBaseRef.current = deLaBase; }, [deLaBase]);
  useEffect(() => { resRef.current = res; }, [res]);
  const equivalentes = (res?.modo ?? modo) === "equivalente";
  // La base arriba y, abajo, lo que la búsqueda encontró y la base no tenía. Con equivalentes, la base no: ahí no se
  // busca el mismo producto.
  const juntos = useMemo(
    () => juntarConLaBase(equivalentes ? [] : deLaBase, res?.candidatos ?? []),
    [equivalentes, deLaBase, res],
  );
  const baseVisible = useMemo(() => juntos.deLaBase.map((o) => o.s), [juntos]);
  // Se puede guardar lo de la base sin esperar a las cadenas (antes de buscar o mientras busca).
  const guardarYa = juntos.deLaBase.length > 0 && (paso === "preparar" || paso === "ti" || paso === "buscando");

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

  // Lo que ya conoce la base viva (02/01/2027), apenas se sabe cuál es el de Tienda: antes de ir a las cadenas. Viene
  // tildado (salvo en una cadena donde ya hay algo tildado). Si tarda o falla, el modal sigue como siempre.
  const tiSku = ti?.sku ?? null;
  const destinoId = destino?.watchlistId ?? null;
  useEffect(() => {
    if (!tiSku) return;
    let vivo = true;
    relacionadosApi.deLaBase(tiSku, destinoId)
      .then(({ data }) => {
        if (!vivo) return;
        setDeLaBase(data.productos);
        const llego = resRef.current;
        const candidatos = llego && llego.modo !== "equivalente" ? juntarConLaBase(data.productos, llego.candidatos).candidatos : [];
        setElegidos((antes) => conLaBaseTildada(antes, data.productos, candidatos));
      })
      .catch(() => { /* sin lo de la base: la búsqueda en las cadenas sigue igual */ });
    return () => { vivo = false; setDeLaBase([]); };
  }, [tiSku, destinoId]);

  // Paso 2: buscar en las cadenas.
  useEffect(() => {
    if (paso !== "buscando" || !ti) return;
    let vivo = true;
    setSegundos(0);
    const reloj = setInterval(() => setSegundos((s) => s + 1), 1000);
    relacionadosApi.gemelos(ti.sku, modo === "mismo" ? incluir : null, [], { modo, indicaciones })
      .then(({ data }) => {
        if (!vivo) return;
        setRes(data);
        if (data.modo === "equivalente") setElegidos(elegidosIniciales(data.candidatos));
        else {
          // Queda lo tildado de la base; lo que la búsqueda trajo repetido de la base no cuenta aparte.
          const base = deLaBaseRef.current;
          setElegidos((antes) => alLlegarLaBusqueda(antes, base, juntarConLaBase(base, data.candidatos).candidatos));
        }
        setPaso("elegir");
      })
      .catch((e) => vivo && setError(extractErrorDetail(e, t("precios.relacionados.errorBuscar"))))
      .finally(() => clearInterval(reloj));
    return () => { vivo = false; clearInterval(reloj); };
  }, [paso, ti, incluir, modo, indicaciones, t]);

  // Paso 3: a qué lista (las propias y activas, primero las relacionadas). También antes, si ya hay algo de la base
  // para guardar sin esperar.
  useEffect(() => {
    if ((paso !== "elegir" && !guardarYa) || destino || listas) return;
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
  }, [paso, guardarYa, destino, listas]);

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
    if (!ti) return;
    // Un equivalente se guarda como los de «Buscar parecido»: a mano y sin ir a la ficha de cadenas. Lo de la base
    // que la persona dejó tildado va primero (con equivalentes no hay: juntos no lo trae).
    const productos = [
      ...juntos.deLaBase.filter((o) => elegidos.has(claveDeLaBase(o.s))).map(publicacionDeLaBase),
      ...juntos.candidatos
        .filter((c) => elegidos.has(claveCandidato(c)))
        .map((c) => ({
          tienda: c.tienda, nombre: c.nombre, precio: c.precio, precio_lista: c.precio_lista, moneda: c.moneda, sku: c.sku,
          barcode: c.barcode, marca: c.marca, url: c.url, sucursal_id: c.sucursal_id, sucursal_nombre: c.sucursal_nombre,
          termino: c.termino, como: equivalentes ? "a_mano" : c.como, imagen: c.imagen, foto: equivalentes ? null : c.foto,
          // Lo que había dicho Valentina: si la persona lo guarda igual, ella lo aprende.
          ia: equivalentes ? null : c.ia, por_que: equivalentes ? null : c.por_que,
        })),
    ];
    const itemIds = origen.tipo === "item" ? [origen.item.id] : [];
    if (!productos.length && !itemIds.length) {
      toast.error(t("precios.relacionados.elegiUno"));
      return;
    }
    setGuardando(true);
    try {
      const pedido = {
        ti_sku: ti.sku,
        watchlist_id: listaId === NUEVA ? null : listaId,
        nueva_lista: listaId === NUEVA ? nuevaLista.trim() : null,
        productos,
        item_ids: itemIds,
        ...(equivalentes ? { parecido: true } : {}),
        // Los que propuso Valentina y la persona destildó (para que aprenda). Lo de la base que destildó no: puede
        // ser que no lo quiera en esta lista; para decir que no es, está «No es» en Relacionadas.
        ...(equivalentes || !res ? {} : { descartados: propuestosDescartados(juntos.candidatos, elegidos) }),
      };
      const { data } = await relacionadosApi.guardar(pedido);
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

  const grupos = res ? porTienda(juntos.candidatos) : [];
  const cuantos = juntos.deLaBase.filter((o) => elegidos.has(claveDeLaBase(o.s))).length
    + juntos.candidatos.filter((c) => elegidos.has(claveCandidato(c))).length;
  const tildar = (clave: string) => setElegidos((e) => alternarConLaBase(e, baseVisible, juntos.candidatos, clave));
  const hayParaElegir = !!res && (juntos.candidatos.length > 0 || juntos.deLaBase.length > 0);
  const loDeLaBase = juntos.deLaBase.length > 0 && (
    <LoDeLaBase ofrecidos={juntos.deLaBase} elegidos={elegidos} onTildar={tildar} buscando={paso !== "elegir"} />
  );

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
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {t(equivalentes ? "precios.relacionados.equivalente.ayudaModal" : "precios.relacionados.ayudaModal")}
            </p>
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

          {/* Antes de buscar, desde un producto de Tienda: qué buscar */}
          {paso === "preparar" && ti && (
            <div className="space-y-4">
              <div className="flex items-center gap-3 rounded-xl bg-brand-50/60 dark:bg-brand-950/30 px-3 py-2.5">
                <FotoCadena src={ti.foto_chica} alt={ti.nombre} className="w-12 h-12" />
                <div className="min-w-0 flex-1">
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">Tienda Inglesa · SKU {ti.sku}</p>
                  <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">{ti.nombre}</p>
                </div>
                <PrecioTi ti={ti} />
              </div>
              <ElegirModo modo={modo} onModo={setModo} indicaciones={indicaciones} onIndicaciones={setIndicaciones} puedeIA={puedeIA} />
              {loDeLaBase}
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
              <ElegirModo modo={modo} onModo={setModo} indicaciones={indicaciones} onIndicaciones={setIndicaciones} puedeIA={puedeIA} />
              {loDeLaBase}
            </div>
          )}

          {/* Paso 2: buscando (lo de la base, arriba, ya se puede guardar) */}
          {paso === "buscando" && !error && (
            <div className="space-y-4">
              {loDeLaBase}
              <div className={`flex flex-col items-center text-center gap-3 ${loDeLaBase ? "py-3" : "py-8"}`}>
                <ValentinaTrabajando tamano={loDeLaBase ? 48 : 72} />
                <p className="text-sm text-slate-700 dark:text-slate-200 max-w-md">
                  {t(equivalentes ? "precios.relacionados.equivalente.buscando" : "precios.relacionados.buscando", { nombre: ti?.nombre ?? "" })}
                </p>
                <p className="text-xs text-slate-400 tabular-nums">{t("precios.relacionados.tarda", { s: segundos })}</p>
              </div>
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

              {equivalentes && (res.frases ?? []).length > 0 && (
                <p className="text-xs text-slate-600 dark:text-slate-300">
                  {t("precios.relacionados.equivalente.buscadoCon", { frases: (res.frases ?? []).map((f) => `«${f}»`).join(", ") })}
                </p>
              )}

              {loDeLaBase}

              {juntos.candidatos.length === 0 && (
                loDeLaBase ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">{t("precios.relacionados.base.nadaNuevo")}</p>
                ) : (
                  <p className="text-sm text-slate-500 text-center py-6">
                    {t(equivalentes ? "precios.relacionados.equivalente.noEncontre" : "precios.relacionados.noEncontre")}
                  </p>
                )
              )}
              {loDeLaBase && juntos.candidatos.length > 0 && (
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-200">{t("precios.relacionados.base.loNuevo")}</p>
              )}

              {grupos.map((g) => (
                <div key={g.tienda} className="space-y-1.5">
                  <CadenaBadge tienda={g.tienda} />
                  {g.candidatos.map((c) => (
                    <FilaCandidato
                      key={claveCandidato(c)}
                      c={c}
                      modo={equivalentes ? "equivalente" : "mismo"}
                      tildado={elegidos.has(claveCandidato(c))}
                      onTildar={() => tildar(claveCandidato(c))}
                    />
                  ))}
                </div>
              ))}

              <div className="text-[11px] text-slate-400 space-y-0.5">
                {res.sin_encontrar.length > 0 && <p>{t("precios.relacionados.noEsta", { cadenas: res.sin_encontrar.join(", ") })}</p>}
                {/* Las que dijeron por qué, con su frase («Electrohogar no deja entrar al servidor de la
                    plataforma», 29/12/2026); las demás, «no contestaron». */}
                {(res.no_respondieron ?? []).map((c) => (
                  <p key={c.cadena} className="text-amber-600 dark:text-amber-400">{fraseDeLaQueNoRespondio(c)}.</p>
                ))}
                {sinPorQue(res.sin_tiempo, res.no_respondieron).length > 0 && (
                  <p>{t("precios.relacionados.noContestaron", { cadenas: sinPorQue(res.sin_tiempo, res.no_respondieron).join(", ") })}</p>
                )}
                {res.ia === "sin_permiso" && <p>{t(equivalentes ? "precios.relacionados.equivalente.sinIa" : "precios.relacionados.sinIa")}</p>}
                {res.ia === "fallo" && <p>{t(equivalentes ? "precios.relacionados.equivalente.iaFallo" : "precios.relacionados.iaFallo")}</p>}
                {res.usage?.cost_usd > 0 && <p>{t("precios.relacionados.costo", { usd: res.usage.cost_usd.toFixed(3) })}</p>}
              </div>
            </div>
          )}
        </div>

        <div className="border-t border-slate-100 dark:border-slate-800 px-5 py-3 flex flex-wrap items-center gap-2 justify-end">
          {((paso === "elegir" && hayParaElegir) || guardarYa) && (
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
                disabled={guardando || (cuantos === 0 && (origen.tipo !== "item" || paso !== "elegir"))
                  || (listaId === NUEVA && !destino && !nuevaLista.trim())}
                // Antes de buscar, lo principal es buscar: guardar lo de la base va al costado.
                className={`${paso === "preparar" || paso === "ti" ? "btn-ghost" : "btn-primary"} text-sm flex items-center gap-2 disabled:opacity-40`}
                title={paso === "elegir" ? undefined : t("precios.relacionados.base.guardarYaAyuda")}
              >
                {guardando ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
                {paso === "elegir"
                  ? t("precios.relacionados.guardar", { count: cuantos })
                  : t(paso === "buscando" ? "precios.relacionados.base.guardarSinEsperar" : "precios.relacionados.base.guardarSinBuscar", { count: cuantos })}
              </button>
            </>
          )}
          {paso === "preparar" && (
            <button
              // El de siempre (el mismo producto) arranca con Enter.
              autoFocus
              onClick={() => { setError(null); setPaso("buscando"); }}
              disabled={!ti}
              className="btn-primary text-sm flex items-center gap-2 disabled:opacity-40"
            >
              <Search size={15} /> {t(modo === "equivalente" ? "precios.relacionados.equivalente.buscar" : "precios.relacionados.boton")}
            </button>
          )}
          {paso === "ti" && (
            <button
              onClick={() => { setError(null); setPaso("buscando"); }}
              disabled={!ti}
              className="btn-primary text-sm flex items-center gap-2 disabled:opacity-40"
            >
              <Search size={15} />
              {t(modo === "equivalente" ? "precios.relacionados.equivalente.buscarDeEste" : "precios.relacionados.buscarGemelosDeEste")}
            </button>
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
            {propuesta === "ficha" ? t("precios.relacionados.porLaFicha") : propuesta === "ia" ? t("precios.relacionados.proponeValentina") : propuesta === "codigo" ? t("precios.relacionados.mismoCodigo") : t("precios.relacionados.elMasParecido")}
          </p>
        )}
      </div>
      <PildoraCoincidencia pct={pct} />
      <PrecioTi ti={p} />
      <span className={`w-4 h-4 rounded-full border-2 shrink-0 ${elegida ? "border-brand-600 bg-brand-600" : "border-slate-300 dark:border-slate-600"}`} />
    </button>
  );
}

function FilaCandidato({ c, modo, tildado, onTildar }: {
  c: CandidatoGemelo; modo: ModoGemelos; tildado: boolean; onTildar: () => void;
}) {
  const { t } = useTranslation();
  const oferta = c.precio !== null && c.precio_lista !== null && c.precio_lista > c.precio;
  const dijo = veredicto(c, modo);
  const equivalente = modo === "equivalente";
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
          {/* Con equivalentes el porcentaje no dice nada: la marca y el nombre son otros. */}
          {!equivalente && <PildoraCoincidencia pct={c.coincidencia} titulo={motivos(c.detalle).join(" · ")} />}
          {c.como === "ficha" && (
            <span className="text-[10.5px] font-medium text-emerald-700 dark:text-emerald-400" title={t("precios.relacionados.deLaFichaAyuda")}>
              {t("precios.relacionados.deLaFicha")}
            </span>
          )}
          {dijo && (
            <span
              className={`text-[10.5px] font-medium ${dijo.tono === "si" ? "text-emerald-700 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}
              title={c.por_que ?? undefined}
            >
              {t(dijo.clave)}{dijo.por_que ? `: ${dijo.por_que}` : ""}
            </span>
          )}
          {/* «Otra foto» solo importa si es el mismo producto. */}
          {!equivalente && c.foto === "distinta" && c.ia !== false && (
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

/** Lo que ya conoce la base viva de productos de este producto de Tienda (02/01/2027): uno por cadena, primero lo
 *  que confirmó una persona. Con el borde punteado, como en Relacionadas: todavía no está en ninguna lista. */
function LoDeLaBase({ ofrecidos, elegidos, onTildar, buscando }: {
  ofrecidos: OfrecidoDeLaBase[];
  elegidos: Set<string>;
  onTildar: (clave: string) => void;
  /** Todavía no llegó la búsqueda en las cadenas: se puede guardar sin esperarla. */
  buscando: boolean;
}) {
  const { t } = useTranslation();
  return (
    <div className="space-y-1.5">
      <div>
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
          {t("precios.relacionados.base.yaConoce", { count: ofrecidos.length })}
        </p>
        <p className="text-xs text-slate-600 dark:text-slate-300">
          {t(buscando ? "precios.relacionados.base.yaConoceAyuda" : "precios.relacionados.base.yaConoceAyudaDespues")}
        </p>
      </div>
      {ofrecidos.map((o) => (
        <FilaDeLaBase key={o.s.id} o={o} tildado={elegidos.has(claveDeLaBase(o.s))} onTildar={() => onTildar(claveDeLaBase(o.s))} />
      ))}
    </div>
  );
}

function FilaDeLaBase({ o, tildado, onTildar }: { o: OfrecidoDeLaBase; tildado: boolean; onTildar: () => void }) {
  const { t } = useTranslation();
  // Si la búsqueda también lo trajo, su precio es el de ahora en la sucursal de referencia.
  const precio = o.vivo ? o.vivo.precio : o.s.precio;
  const moneda = o.vivo?.moneda ?? o.s.moneda;
  const url = o.vivo?.url ?? o.s.url;
  return (
    <label
      className={`flex items-center gap-3 rounded-xl border border-dashed px-3 py-2 cursor-pointer transition-colors ${
        tildado ? "border-brand-500 bg-brand-50/60 dark:bg-brand-950/30" : "border-slate-300 dark:border-slate-700 hover:border-brand-300 dark:hover:border-brand-700"
      }`}
    >
      <input type="checkbox" checked={tildado} onChange={onTildar} className="accent-brand-600 w-4 h-4 shrink-0" />
      <FotoCadena src={o.vivo?.imagen ?? o.s.imagen} alt={o.s.nombre} className="w-11 h-11" />
      <div className="min-w-0 flex-1 space-y-0.5">
        <div className="flex items-center gap-1.5 flex-wrap">
          <CadenaBadge tienda={o.s.tienda} />
          {o.vivo && <PildoraCoincidencia pct={o.vivo.coincidencia} titulo={motivos(o.vivo.detalle).join(" · ")} />}
        </div>
        <p className="text-sm text-slate-800 dark:text-slate-100 line-clamp-2 leading-snug">{o.s.nombre}</p>
        <DatosDeLaBase s={o.s} />
      </div>
      <div className="text-right shrink-0">
        {precio === null
          ? <p className="text-xs text-slate-400">{t("precios.relacionados.base.sinPrecio")}</p>
          : <p className="text-sm font-bold text-slate-900 dark:text-slate-100">{fMoneyByCurrency(precio, moneda)}</p>}
      </div>
      <a
        href={/^https?:\/\//i.test(url) ? url : undefined}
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

function ElegirModo({ modo, onModo, indicaciones, onIndicaciones, puedeIA }: {
  modo: ModoGemelos;
  onModo: (m: ModoGemelos) => void;
  indicaciones: string;
  onIndicaciones: (texto: string) => void;
  /** Con Valentina, ella arma las búsquedas y dice cuáles sirven; sin ella, se busca con lo que se escriba. */
  puedeIA: boolean;
}) {
  const { t } = useTranslation();
  const opciones: { valor: ModoGemelos; titulo: string; ayuda: string }[] = [
    { valor: "mismo", titulo: t("precios.relacionados.equivalente.mismo"), ayuda: t("precios.relacionados.equivalente.mismoAyuda") },
    { valor: "equivalente", titulo: t("precios.relacionados.equivalente.otraMarca"), ayuda: t("precios.relacionados.equivalente.otraMarcaAyuda") },
  ];
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-slate-800 dark:text-slate-100 mb-2">{t("precios.relacionados.equivalente.queBuscar")}</legend>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        {opciones.map((o) => (
          <label
            key={o.valor}
            className={`flex items-start gap-2.5 rounded-xl border px-3 py-2 cursor-pointer transition-colors ${
              modo === o.valor
                ? "border-brand-500 bg-brand-50/70 dark:bg-brand-950/40"
                : "border-slate-200 dark:border-slate-700 hover:border-brand-300 dark:hover:border-brand-700"
            }`}
          >
            <input
              type="radio"
              name="gemelos-modo"
              value={o.valor}
              checked={modo === o.valor}
              onChange={() => onModo(o.valor)}
              className="accent-brand-600 w-4 h-4 mt-0.5 shrink-0"
            />
            <span className="min-w-0">
              <span className="block text-sm font-semibold text-slate-800 dark:text-slate-100">{o.titulo}</span>
              <span className="block text-xs text-slate-600 dark:text-slate-300 mt-0.5">{o.ayuda}</span>
            </span>
          </label>
        ))}
      </div>
      {modo === "equivalente" && (
        <div className="pt-1">
          <label htmlFor="gemelos-indicaciones" className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            {t("precios.relacionados.equivalente.indicaciones")}
          </label>
          <textarea
            id="gemelos-indicaciones"
            autoFocus
            value={indicaciones}
            onChange={(e) => onIndicaciones(e.target.value)}
            maxLength={TOPE_INDICACIONES}
            rows={3}
            placeholder={t("precios.relacionados.equivalente.ejemplo")}
            className="input text-sm w-full mt-1 resize-y"
          />
          <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-1">
            {t(puedeIA ? "precios.relacionados.equivalente.indicacionesAyuda" : "precios.relacionados.equivalente.indicacionesSinIa")}
          </p>
        </div>
      )}
    </fieldset>
  );
}
