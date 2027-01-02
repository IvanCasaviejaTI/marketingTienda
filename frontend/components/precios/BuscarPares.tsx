"use client";
// «Buscar pares de una lista de SKUs» (Ivan, 09/12/2026), en Listas de
// monitoreo › Relacionadas: se pegan SKUs de Tienda Inglesa (o se suman con
// el buscador de productos de Tienda), se ven con su foto, nombre y precio
// (los que no están en el catálogo, marcados) y «Buscar pares» arma una lista
// relacionada con sus pares en las otras cadenas. Lo que ya se sabe se copia
// al instante; lo demás se busca en vivo, sin Valentina. De a UN SKU por
// pedido, con el avance, Cancelar y Retomar; al final, el resumen y el botón
// para abrir la lista. La cuenta: lib/precios/pares.ts; el servidor:
// backend/app/services/pares_de_skus.py.
//
// Debajo de cada producto, lo que la base viva de productos conoce y la
// búsqueda no sumó (02/01/2027): con de dónde salió, la foto, el precio, si
// está disponible y desde cuándo no cambia. Entra a la lista solo si la
// persona toca «Es el mismo»; «No es» queda en la base y no se vuelve a
// proponer.
import { useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, Check, ChevronDown, ListPlus, Loader2, Plus, RotateCcw, Search, X } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { relacionadosApi, type ListaLiviana, type ProductoTi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import {
  comoQuedo, conLoDeLaBase, conRespuesta, empezar, esperaTras429, leerSkus, nombrePorDefecto, pedido, siguiente,
  sinUnaDeLaBase, terminada, TOPE_SKUS, type Corrida, type ResultadoDelSku,
} from "@/lib/precios/pares";
import { paraGuardar, type SugerenciaDeLaBase } from "@/lib/precios/sugerencias";
import { CADENA_CONFIG, CadenaBadge } from "@/components/precios/cadenaConfig";
import FotoCadena from "@/components/precios/FotoCadena";
import DatosDeLaBase from "@/components/precios/DatosDeLaBase";

/** Un SKU de la lista: su producto de Tienda, o null si no está en el catálogo. */
interface Fila {
  sku: string;
  producto: ProductoTi | null;
}

type Estado = "lista" | "buscando" | "cortada" | "cancelada" | "terminada";

const P = "precios.relacionados.pares";
/** Si el servidor pide esperar (429), se espera y se vuelve a mandar el mismo, hasta esto. */
const INTENTOS_SI_PIDE_ESPERAR = 6;
/** Si no contestó a tiempo (o se cortó la conexión), se espera esto y se prueba una vez más. */
const REINTENTO_MS = 3000;
const esperar = (ms: number) => new Promise((listo) => setTimeout(listo, ms));

function PrecioTi({ p }: { p: ProductoTi }) {
  if (p.precio === null) return null;
  return (
    <span className="shrink-0 text-right">
      <span className="block text-sm font-bold text-slate-900 dark:text-slate-100 tabular-nums">
        {fMoneyByCurrency(p.oferta ?? p.precio, p.moneda)}
      </span>
      {p.oferta !== null && p.oferta < p.precio && (
        <span className="block text-[11px] text-slate-400 line-through tabular-nums">{fMoneyByCurrency(p.precio, p.moneda)}</span>
      )}
    </span>
  );
}

export default function BuscarPares({ listas, onGuardado, onAbrir }: {
  /** Las listas de la persona: sus relacionadas activas se sugieren en «Lista». */
  listas: ListaLiviana[] | null;
  /** Al terminar, cancelar o cortarse: la página vuelve a pedir esa lista. */
  onGuardado: (watchlistId: number) => void;
  /** «Abrir la lista». */
  onAbrir: (watchlistId: number) => void;
}) {
  const { t } = useTranslation();
  const [abierto, setAbierto] = useState(false);
  const [texto, setTexto] = useState("");
  const [filas, setFilas] = useState<Fila[]>([]);
  const [agregando, setAgregando] = useState(false);
  const [aviso, setAviso] = useState<{ noSonSkus: string[]; sobran: number } | null>(null);
  const [q, setQ] = useState("");
  const [encontrados, setEncontrados] = useState<ProductoTi[] | null>(null);
  const [buscandoEnTienda, setBuscandoEnTienda] = useState(false);
  const [lista, setLista] = useState(() => nombrePorDefecto());
  const [corrida, setCorrida] = useState<Corrida | null>(null);
  const [estado, setEstado] = useState<Estado>("lista");
  const [esperandoAlServidor, setEsperandoAlServidor] = useState<"esperando" | "reintentando" | null>(null);
  const [cancelando, setCancelando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [porSku, setPorSku] = useState<Record<string, ResultadoDelSku>>({});
  // La propuesta de la base que se está guardando («<sku>|<id>»): mientras tanto, esa no se toca.
  const [ocupada, setOcupada] = useState<string | null>(null);
  const cancelar = useRef(false);
  const montado = useRef(true);
  useEffect(() => {
    montado.current = true;
    return () => {
      montado.current = false;
      cancelar.current = true;
    };
  }, []);
  // La búsqueda dura minutos: al terminar se avisa con lo que la página sabe en ese momento.
  const avisarGuardado = useRef(onGuardado);
  useEffect(() => {
    avisarGuardado.current = onGuardado;
  }, [onGuardado]);

  const propias = useMemo(
    () => (listas ?? []).filter((l) => l.es_propia && l.estado === "activa" && l.tipo === "relacionada").map((l) => l.nombre),
    [listas],
  );
  const productos = useMemo(() => new Map(filas.flatMap((f) => (f.producto ? [[f.sku, f.producto] as const] : []))), [filas]);
  const buscables = productos.size;
  const noEstan = filas.length - buscables;
  const corriendo = estado === "buscando";
  const etiqueta = (cadena: string) => CADENA_CONFIG[cadena]?.label ?? cadena;

  async function agregar() {
    const leidos = leerSkus(texto, filas.map((f) => f.sku));
    setAviso(leidos.noSonSkus.length || leidos.sobran ? { noSonSkus: leidos.noSonSkus, sobran: leidos.sobran } : null);
    if (!leidos.skus.length) {
      if (!leidos.noSonSkus.length) setTexto("");
      return;
    }
    setAgregando(true);
    try {
      const { data } = await relacionadosApi.paresProductos(leidos.skus);
      const delCatalogo = new Map(data.items.map((p) => [p.sku, p]));
      setFilas((antes) => [
        ...antes,
        ...leidos.skus.filter((s) => !antes.some((f) => f.sku === s)).map((sku) => ({ sku, producto: delCatalogo.get(sku) ?? null })),
      ]);
      setTexto("");
    } catch (e) {
      toast.error(extractErrorDetail(e, t(`${P}.errorVer`)));
    } finally {
      setAgregando(false);
    }
  }

  async function buscarEnTienda(e?: React.FormEvent) {
    e?.preventDefault();
    const consulta = q.trim();
    if (!consulta) return;
    if (consulta.length < 2 && !/^\d+$/.test(consulta)) {
      toast.error(t(`${P}.dosLetras`));
      return;
    }
    setBuscandoEnTienda(true);
    try {
      const { data } = await relacionadosApi.tiBuscar(consulta);
      setEncontrados(data.items);
    } catch (err) {
      toast.error(extractErrorDetail(err, t("precios.relacionados.errorTi")));
    } finally {
      setBuscandoEnTienda(false);
    }
  }

  function sumar(p: ProductoTi) {
    if (filas.some((f) => f.sku === p.sku)) return;
    if (filas.length >= TOPE_SKUS) {
      toast.error(t(`${P}.sobran`, { count: 1, tope: TOPE_SKUS }));
      return;
    }
    setFilas((antes) => [...antes, { sku: p.sku, producto: p }]);
  }

  function quitar(sku: string) {
    setFilas((antes) => antes.filter((f) => f.sku !== sku));
    setPorSku(({ [sku]: _quitado, ...resto }) => resto);
  }

  /** Manda los SKUs que faltan, de a uno. Si el servidor pide esperar, espera;
   *  si uno no contesta a tiempo, lo prueba una vez más; si igual falla, lo de
   *  antes ya quedó guardado y se retoma desde ese. Cancelar corta después del
   *  que se está buscando (el servidor lo termina igual). */
  async function correr(desde: Corrida) {
    cancelar.current = false;
    setCancelando(false);
    setError(null);
    setEstado("buscando");
    let actual = desde;
    setCorrida(actual);
    let intento = 0;
    let reintentado = false;
    while (!terminada(actual) && !cancelar.current) {
      const sku = siguiente(actual)!;
      try {
        const { data } = await relacionadosApi.pares(pedido(actual, sku));
        intento = 0;
        reintentado = false;
        actual = conRespuesta(actual, data);
        if (!montado.current) return;
        setEsperandoAlServidor(null);
        setCorrida(actual);
        setPorSku((antes) => ({ ...antes, [sku]: data }));
      } catch (e) {
        const respuesta = (e as { response?: { status?: number; headers?: Record<string, string> } })?.response;
        if (cancelar.current) break;
        if (respuesta?.status === 429 && intento < INTENTOS_SI_PIDE_ESPERAR) {
          intento += 1;
          setEsperandoAlServidor("esperando");
          await esperar(esperaTras429(respuesta.headers?.["retry-after"], intento));
          continue;
        }
        // Si no contestó a tiempo o se cortó la conexión, una vez más: lo que
        // ya contestaron las cadenas queda un rato en memoria y va más rápido.
        if (!reintentado && (!respuesta || (respuesta.status ?? 0) >= 500)) {
          reintentado = true;
          setEsperandoAlServidor("reintentando");
          await esperar(REINTENTO_MS);
          continue;
        }
        if (!montado.current) return;
        setEsperandoAlServidor(null);
        setError(extractErrorDetail(e, t(`${P}.error`)));
        setEstado("cortada");
        if (actual.listaId) avisarGuardado.current(actual.listaId);
        return;
      }
    }
    if (!montado.current) return;
    setEsperandoAlServidor(null);
    setEstado(terminada(actual) ? "terminada" : "cancelada");
    if (actual.listaId) avisarGuardado.current(actual.listaId);
  }

  function buscarPares() {
    const skus = filas.filter((f) => f.producto).map((f) => f.sku);
    if (!skus.length || !lista.trim() || corriendo) return;
    setPorSku({});
    void correr(empezar(skus, lista, noEstan));
  }

  function descartar() {
    setCorrida(null);
    setEstado("lista");
    setError(null);
    setPorSku({});
  }

  function empezarOtra() {
    descartar();
    setFilas([]);
    setAviso(null);
    setEncontrados(null);
    setQ("");
    setLista(nombrePorDefecto());
  }

  /** Lo de la base que la persona dijo que es («Es el mismo»: se suma a su relación, como lo que se elige en
   *  «Buscar gemelos») o que no es («No es»: queda en la base). Sale de lo propuesto y se ve en la cuenta. */
  async function responderALaBase(x: ResultadoDelSku, s: SugerenciaDeLaBase, esElMismo: boolean) {
    const listaId = x.watchlist_id;
    const relacionId = x.relacion_id;
    if (listaId === null || (!esElMismo && relacionId === null)) return;
    setOcupada(`${x.sku}|${s.id}`);
    try {
      if (esElMismo) await relacionadosApi.guardar({ ti_sku: x.sku, watchlist_id: listaId, productos: [paraGuardar(s)] });
      else await relacionadosApi.noEs(relacionId!, s.id);
      if (!montado.current) return;
      setPorSku((antes) => (antes[x.sku] ? { ...antes, [x.sku]: sinUnaDeLaBase(antes[x.sku], s.id, esElMismo) } : antes));
      toast.success(t(esElMismo ? `${P}.sumadaDeLaBase` : "precios.relacionados.base.descartada"));
      // Si ya terminó de buscar, la página vuelve a pedir la lista (mientras busca, lo hace al final).
      if (esElMismo && !corriendo) avisarGuardado.current(listaId);
    } catch (e) {
      toast.error(extractErrorDetail(e, t(esElMismo ? "precios.relacionados.base.errorSumar" : "precios.relacionados.base.errorNoEs")));
    } finally {
      if (montado.current) setOcupada(null);
    }
  }

  /** Cómo le fue a un SKU, al lado del producto: «2 pares confirmados · 1 para revisar». */
  function comoLeFue(x: ResultadoDelSku): string {
    if (x.estado === "no_esta") return t(`${P}.noEsta`);
    const quedo = comoQuedo(x);
    if (x.estado === "ya_estaba" && !x.sumadas) return t(`${P}.filaYaEstaba`);
    if (quedo.sinPar) return t(`${P}.filaSinPar`);
    const partes = [
      quedo.confirmados > 0 ? t(`${P}.confirmados`, { count: quedo.confirmados }) : null,
      quedo.revisar > 0 ? t(`${P}.revisar`, { count: quedo.revisar }) : null,
      x.estado === "copiado" ? t(`${P}.filaCopiado`) : null,
    ];
    return partes.filter(Boolean).join(" · ");
  }

  const total = corrida?.skus.length ?? 0;
  const hechos = corrida?.hechos ?? 0;
  const enCurso = corrida ? productos.get(corrida.skus[Math.min(hechos, total - 1)]) : undefined;
  // El resumen de la corrida, con lo que la persona hizo con lo de la base en cada producto.
  const resumen = corrida ? conLoDeLaBase(corrida.resumen, Object.values(porSku)) : undefined;

  return (
    <div className="card overflow-hidden">
      <button
        type="button"
        onClick={() => setAbierto(!abierto)}
        aria-expanded={abierto}
        aria-controls="buscar-pares"
        className="w-full flex items-center gap-2.5 px-4 sm:px-5 py-3 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60 transition-colors"
      >
        <ListPlus size={16} className="text-brand-500 shrink-0" aria-hidden />
        <span className="flex-1 min-w-0">
          <span className="block text-sm font-semibold text-slate-800 dark:text-slate-100">{t(`${P}.titulo`)}</span>
          <span className="block text-xs text-slate-500 dark:text-slate-400">{t(`${P}.subtitulo`)}</span>
        </span>
        {corriendo && (
          <span className="text-xs font-semibold text-brand-700 dark:text-brand-300 tabular-nums shrink-0">
            {Math.min(hechos + 1, total)} / {total}
          </span>
        )}
        <ChevronDown size={16} aria-hidden className={`text-slate-400 shrink-0 transition-transform ${abierto ? "rotate-180" : ""}`} />
      </button>

      {abierto && (
        <div id="buscar-pares" className="border-t border-slate-100 dark:border-slate-800 px-4 sm:px-5 py-4 space-y-4">
          {/* Los SKUs: pegados o con el buscador */}
          <div className="space-y-2">
            <label htmlFor="pares-skus" className="block text-xs font-medium text-slate-600 dark:text-slate-300">
              {t(`${P}.pegar`, { tope: TOPE_SKUS })}
            </label>
            <div className="flex items-start gap-2 flex-wrap sm:flex-nowrap">
              <textarea
                id="pares-skus"
                value={texto}
                onChange={(e) => setTexto(e.target.value)}
                rows={3}
                disabled={corriendo}
                placeholder={"306915\n34888\n620576"}
                className="input text-sm font-mono w-full flex-1 min-w-0 resize-y disabled:opacity-60"
              />
              <button
                type="button"
                onClick={() => void agregar()}
                disabled={corriendo || agregando || !texto.trim()}
                className="btn-ghost text-sm flex items-center gap-1.5 shrink-0 disabled:opacity-40"
              >
                {agregando ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
                {t(`${P}.agregar`)}
              </button>
            </div>
            {aviso && (
              <div className="text-xs text-amber-700 dark:text-amber-400 space-y-0.5">
                {aviso.noSonSkus.length > 0 && <p>{t(`${P}.noSonSkus`, { lista: aviso.noSonSkus.slice(0, 10).join(", ") })}</p>}
                {aviso.sobran > 0 && <p>{t(`${P}.sobran`, { count: aviso.sobran, tope: TOPE_SKUS })}</p>}
              </div>
            )}
            <form onSubmit={buscarEnTienda} className="flex gap-2">
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                disabled={corriendo}
                placeholder={t(`${P}.buscarEnTienda`)}
                aria-label={t(`${P}.buscarEnTienda`)}
                className="input text-sm flex-1 min-w-0 disabled:opacity-60"
              />
              <button type="submit" disabled={corriendo || buscandoEnTienda || !q.trim()} className="btn-ghost text-sm flex items-center gap-1.5 shrink-0 disabled:opacity-40">
                {buscandoEnTienda ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
                {t(`${P}.buscar`)}
              </button>
            </form>
            {encontrados && (
              encontrados.length === 0 ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">{t(`${P}.nadaEnTienda`)}</p>
              ) : (
                <ul className="rounded-xl border border-slate-200 dark:border-slate-700 divide-y divide-slate-100 dark:divide-slate-800 max-h-64 overflow-y-auto">
                  {encontrados.map((p) => {
                    const yaEsta = filas.some((f) => f.sku === p.sku);
                    return (
                      <li key={p.sku} className="flex items-center gap-2.5 px-3 py-1.5">
                        <FotoCadena src={p.foto_chica} alt={p.nombre} className="w-9 h-9" />
                        <span className="min-w-0 flex-1">
                          <span className="block text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">SKU {p.sku}</span>
                          <span className="text-xs text-slate-800 dark:text-slate-100 line-clamp-2 break-words">{p.nombre}</span>
                        </span>
                        <PrecioTi p={p} />
                        <button
                          type="button"
                          onClick={() => sumar(p)}
                          disabled={yaEsta || corriendo}
                          className="text-xs font-semibold px-2 py-1 rounded-lg text-brand-700 hover:bg-brand-50 dark:text-brand-300 dark:hover:bg-brand-500/10 disabled:text-slate-400 disabled:hover:bg-transparent shrink-0"
                        >
                          {yaEsta ? t(`${P}.yaEsta`) : t(`${P}.sumar`)}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )
            )}
          </div>

          {/* Los productos de Tienda que se van a buscar */}
          <div className="space-y-1.5">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">{t(`${P}.productos`, { count: buscables })}</span>
              {noEstan > 0 && <span className="text-xs text-amber-700 dark:text-amber-400">{t(`${P}.noEstan`, { count: noEstan })}</span>}
              <span className="flex-1" />
              {filas.length > 0 && !corriendo && (
                <button type="button" onClick={() => { setFilas([]); setPorSku({}); }} className="text-xs text-slate-500 hover:text-rose-600 dark:text-slate-400 dark:hover:text-rose-400">
                  {t(`${P}.quitarTodos`)}
                </button>
              )}
            </div>
            {filas.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400 py-2">{t(`${P}.vacia`)}</p>
            ) : (
              <ul className="rounded-xl border border-slate-200 dark:border-slate-700 divide-y divide-slate-100 dark:divide-slate-800 max-h-80 overflow-y-auto">
                {filas.map((f) => {
                  const res = porSku[f.sku];
                  const quedo = res ? comoQuedo(res) : null;
                  const deLaBase = res?.de_la_base ?? [];
                  return (
                    <li key={f.sku} className={`px-3 py-1.5 ${f.producto ? "" : "bg-amber-50/70 dark:bg-amber-950/20"}`}>
                    <div className="flex items-center gap-2.5">
                      {f.producto ? (
                        <FotoCadena src={f.producto.foto_chica} alt={f.producto.nombre} className="w-10 h-10" />
                      ) : (
                        <span className="w-10 h-10 shrink-0 rounded-lg bg-amber-100 dark:bg-amber-900/40 flex items-center justify-center text-amber-700 dark:text-amber-400">
                          <AlertTriangle size={15} aria-hidden />
                        </span>
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="block text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">SKU {f.sku}</span>
                        {f.producto ? (
                          <span className="text-xs text-slate-800 dark:text-slate-100 line-clamp-2 break-words" title={f.producto.nombre}>{f.producto.nombre}</span>
                        ) : (
                          <span className="block text-xs font-semibold text-amber-700 dark:text-amber-400">{t(`${P}.noEsta`)}</span>
                        )}
                        {res && quedo && (
                          <span className={`block text-[11px] font-medium ${quedo.revisar > 0 || quedo.sinPar ? "text-amber-700 dark:text-amber-400" : "text-emerald-700 dark:text-emerald-400"}`}>
                            {comoLeFue(res)}
                          </span>
                        )}
                      </span>
                      {f.producto && <PrecioTi p={f.producto} />}
                      {!corriendo && (
                        <button
                          type="button"
                          onClick={() => quitar(f.sku)}
                          aria-label={t(`${P}.quitar`, { sku: f.sku })}
                          title={t(`${P}.quitar`, { sku: f.sku })}
                          className="text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 shrink-0 p-1"
                        >
                          <X size={14} />
                        </button>
                      )}
                    </div>
                    {res && deLaBase.length > 0 && (
                      <OfrecidoPorLaBase
                        ofrecidos={deLaBase}
                        ocupada={ocupada?.startsWith(`${f.sku}|`) ? ocupada.slice(f.sku.length + 1) : null}
                        sinRelacion={res.relacion_id === null}
                        onResponder={(s, esElMismo) => void responderALaBase(res, s, esElMismo)}
                      />
                    )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* A qué lista, y el botón */}
          <div className="flex items-center gap-2 flex-wrap">
            <label htmlFor="pares-lista" className="text-xs font-medium text-slate-600 dark:text-slate-300" title={t(`${P}.listaAyuda`)}>
              {t(`${P}.lista`)}
            </label>
            <input
              id="pares-lista"
              list="pares-listas"
              value={lista}
              onChange={(e) => setLista(e.target.value)}
              maxLength={120}
              disabled={corriendo || !!corrida}
              title={t(`${P}.listaAyuda`)}
              className="input text-sm py-1.5 flex-1 min-w-[10rem] max-w-xs disabled:opacity-60"
            />
            <datalist id="pares-listas">
              {propias.map((n) => <option key={n} value={n} />)}
            </datalist>
            <button
              type="button"
              onClick={buscarPares}
              disabled={corriendo || !!corrida || buscables === 0 || !lista.trim()}
              className="btn-primary text-sm flex items-center gap-2 disabled:opacity-40"
            >
              <Search size={15} /> {t(`${P}.boton`)}
            </button>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">{t(`${P}.comoBusca`)}</p>

          {/* El avance */}
          {corriendo && corrida && (
            <div role="status" className="rounded-xl bg-brand-50/70 dark:bg-brand-950/30 px-3 py-2.5 space-y-2">
              <div className="flex items-center gap-2 flex-wrap text-sm text-slate-800 dark:text-slate-100">
                <Loader2 size={15} className="animate-spin text-brand-600 shrink-0" />
                <span className="font-semibold tabular-nums">{t(`${P}.buscando`, { n: Math.min(hechos + 1, total), total })}</span>
                {enCurso && <span className="min-w-0 flex-1 truncate text-xs text-slate-600 dark:text-slate-300">{enCurso.nombre}</span>}
                <button
                  type="button"
                  onClick={() => { cancelar.current = true; setCancelando(true); }}
                  disabled={cancelando}
                  className="ml-auto text-xs font-semibold px-2.5 py-1 rounded-lg text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 disabled:opacity-60"
                >
                  {cancelando ? t(`${P}.cancelando`) : t(`${P}.cancelar`)}
                </button>
              </div>
              <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden" aria-hidden>
                <div className="h-full bg-brand-600 transition-[width]" style={{ width: `${total ? Math.round((hechos / total) * 100) : 0}%` }} />
              </div>
              {esperandoAlServidor && <p className="text-xs text-slate-600 dark:text-slate-300">{t(`${P}.${esperandoAlServidor}`)}</p>}
            </div>
          )}

          {/* Se cortó o se canceló: lo hecho quedó guardado y se sigue desde ahí */}
          {(estado === "cortada" || estado === "cancelada") && corrida && (
            <div role={estado === "cortada" ? "alert" : "status"} className={`rounded-xl px-3 py-2.5 space-y-2 text-sm ${
              estado === "cortada"
                ? "bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                : "bg-slate-50 text-slate-800 dark:bg-slate-800/60 dark:text-slate-100"
            }`}>
              <p>
                {estado === "cortada"
                  ? t(`${P}.cortada`, { n: hechos + 1, total })
                  : t(`${P}.cancelada`, { n: hechos + 1, total, lista: corrida.lista })}
              </p>
              {estado === "cortada" && error && <p className="text-xs">{error}</p>}
              <div className="flex items-center gap-2 flex-wrap">
                <button type="button" onClick={() => void correr(corrida)} className="btn-primary text-xs flex items-center gap-1.5">
                  <RotateCcw size={13} />
                  {estado === "cortada" ? t(`${P}.retomar`, { n: hechos + 1 }) : t(`${P}.seguir`, { n: hechos + 1 })}
                </button>
                <button type="button" onClick={descartar} className="text-xs px-2 py-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/10">
                  {t(`${P}.descartar`)}
                </button>
              </div>
            </div>
          )}

          {/* El resumen */}
          {estado === "terminada" && corrida && resumen && (
            <div role="status" className="rounded-xl bg-emerald-50/80 dark:bg-emerald-950/30 px-3 py-3 space-y-1.5 text-sm text-slate-800 dark:text-slate-100">
              <p className="font-semibold">{corrida.listaId ? t(`${P}.listo`, { lista: corrida.lista }) : t(`${P}.listoSinLista`)}</p>
              {corrida.listaId && (
                <p className="text-base font-bold">
                  {[
                    t(`${P}.confirmados`, { count: resumen.confirmados }),
                    t(`${P}.revisar`, { count: resumen.revisar }),
                    t(`${P}.sinPar`, { count: resumen.sinPar }),
                  ].join(", ")}
                </p>
              )}
              <ul className="text-xs text-slate-600 dark:text-slate-300 space-y-0.5">
                {resumen.copiados > 0 && <li>{t(`${P}.resumenCopiados`, { count: resumen.copiados })}</li>}
                {resumen.yaEstaban > 0 && <li>{t(`${P}.resumenYaEstaban`, { count: resumen.yaEstaban })}</li>}
                {resumen.noEstan > 0 && <li>{t(`${P}.resumenNoEstan`, { count: resumen.noEstan })}</li>}
                {resumen.noContestaron.length > 0 && (
                  <li>{t(`${P}.noContestaron`, { cadenas: resumen.noContestaron.map(etiqueta).join(", ") })}</li>
                )}
                {resumen.deLaBase > 0 && (
                  <li className="font-medium text-slate-800 dark:text-slate-100">{t(`${P}.resumenDeLaBase`, { count: resumen.deLaBase })}</li>
                )}
                {resumen.revisar > 0 && <li>{t(`${P}.comoSigueRevisar`)}</li>}
                {resumen.sinPar > 0 && <li>{t(`${P}.comoSigueSinPar`)}</li>}
              </ul>
              <div className="flex items-center gap-2 flex-wrap pt-1">
                {corrida.listaId && (
                  <button type="button" onClick={() => onAbrir(corrida.listaId!)} className="btn-primary text-sm">
                    {t(`${P}.abrir`)}
                  </button>
                )}
                <button type="button" onClick={empezarOtra} className="text-xs px-2 py-1.5 rounded-lg hover:bg-black/5 dark:hover:bg-white/10">
                  {t(`${P}.otra`)}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Lo que la base viva conoce de un producto y su relación no tiene (02/01/2027), debajo del producto: uno por
 *  cadena, primero lo que confirmó una persona. Con el borde punteado: no está en la lista hasta «Es el mismo». */
function OfrecidoPorLaBase({ ofrecidos, ocupada, sinRelacion, onResponder }: {
  ofrecidos: SugerenciaDeLaBase[];
  /** El id del que se está guardando (mientras tanto, los de este producto esperan). */
  ocupada: string | null;
  /** Sin relación todavía no se puede decir «No es» (es de la relación). */
  sinRelacion: boolean;
  onResponder: (s: SugerenciaDeLaBase, esElMismo: boolean) => void;
}) {
  const { t } = useTranslation();
  return (
    <div className="mt-1.5 sm:ml-[3.125rem] space-y-1">
      <p className="text-[11px] font-semibold text-slate-600 dark:text-slate-300" title={t("precios.relacionados.base.ayuda")}>
        {t(`${P}.deLaBase`, { count: ofrecidos.length })}
      </p>
      {ofrecidos.map((s) => (
        <div key={s.id} className="flex items-center gap-2 rounded-lg border border-dashed border-slate-300 dark:border-slate-700 px-2 py-1.5 flex-wrap sm:flex-nowrap">
          <FotoCadena src={s.imagen} alt={s.nombre} className="w-9 h-9" />
          <span className="min-w-0 flex-1 space-y-0.5">
            <span className="flex items-center gap-1.5 min-w-0">
              <CadenaBadge tienda={s.tienda} />
              <a
                href={/^https?:\/\//i.test(s.url) ? s.url : undefined}
                target="_blank"
                rel="noopener noreferrer"
                className="text-xs text-slate-800 dark:text-slate-100 hover:text-brand-600 dark:hover:text-brand-400 truncate"
                title={s.nombre}
              >
                {s.nombre}
              </a>
            </span>
            <DatosDeLaBase s={s} />
          </span>
          <span className="text-sm font-bold text-slate-900 dark:text-slate-100 tabular-nums shrink-0">
            {s.precio === null ? <span className="text-xs font-normal text-slate-400">{t("precios.relacionados.base.sinPrecio")}</span> : fMoneyByCurrency(s.precio, s.moneda)}
          </span>
          <span className="flex items-center gap-1 shrink-0 ml-auto">
            <button
              type="button"
              onClick={() => onResponder(s, true)}
              disabled={!!ocupada}
              className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-1 rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50"
              title={t("precios.relacionados.base.esElMismoAyuda")}
            >
              {ocupada === s.id ? <Loader2 size={12} className="animate-spin" /> : <Check size={12} aria-hidden />}
              {t("precios.relacionados.base.esElMismo")}
            </button>
            <button
              type="button"
              onClick={() => onResponder(s, false)}
              disabled={!!ocupada || sinRelacion}
              className="inline-flex items-center gap-1 text-[11px] font-medium px-2 py-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50"
              title={t("precios.relacionados.base.noEsAyuda")}
            >
              <X size={12} aria-hidden />
              {t("precios.relacionados.base.noEs")}
            </button>
          </span>
        </div>
      ))}
    </div>
  );
}
