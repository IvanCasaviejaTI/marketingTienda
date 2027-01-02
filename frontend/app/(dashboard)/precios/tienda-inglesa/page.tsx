"use client";
// Productos de Tienda Inglesa (03/12/2026). Ivan: Santiago, de pricing,
// necesita sacar las fotos de los productos; que se vean en la plataforma, sin
// guardar nada en Supabase («que se levanten con internet») y sin cargar todo
// de una («de a 15 productos, así no matamos la red»).
// Se busca por nombre, por SKU o pegando una lista de SKUs de un Excel. Las
// fotos chicas (300×200) se piden recién cuando se ven; la grande (1200×900)
// al abrir un producto. El servidor: backend/app/services/productos_ti.py.
// La ficha (07/12/2026): el número de cada producto en las otras cadenas, en
// el detalle y entera en Excel (backend/app/services/fichas.py).
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Download, FileSpreadsheet, ImageOff, Loader2, Lock, PackageSearch, Search, Upload, X } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { fichasApi, productosTiApi, type BusquedaProductosTi, type FilaFicha, type ProductoTi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { fMoneyByCurrency } from "@/lib/format";
import { COMO_EN_LA_FICHA, deDondeSale, linkWeb, nombreDeGrupo, pegar, sonSkus, textoBajarFotos } from "@/lib/precios/productosTi";
import BuscarGemelos from "@/components/precios/BuscarGemelos";
import ValentinaEnListasYProductos from "@/components/precios/ValentinaEnListasYProductos";

// Con responseType "blob", el error del servidor también llega como Blob.
async function detalleDelError(e: unknown, porDefecto: string): Promise<string> {
  const data = (e as { response?: { data?: unknown } })?.response?.data;
  if (data instanceof Blob) {
    try {
      const detalle = JSON.parse(await data.text())?.detail;
      if (typeof detalle === "string" && detalle.trim()) return detalle;
    } catch { /* no era JSON */ }
    return porDefecto;
  }
  return extractErrorDetail(e, porDefecto);
}

function guardar(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Precio({ p, grande = false }: { p: ProductoTi; grande?: boolean }) {
  const tamano = grande ? "text-xl" : "text-sm";
  if (p.precio === null && p.oferta === null) {
    return <span className="text-xs text-slate-500 dark:text-slate-400">Sin precio</span>;
  }
  if (p.oferta !== null) {
    return (
      <span className="flex flex-wrap items-baseline gap-x-1.5">
        <span className={`${tamano} font-semibold tabular-nums text-emerald-700 dark:text-emerald-400`}>
          {fMoneyByCurrency(p.oferta, p.moneda)}
        </span>
        {p.precio !== null && (
          <span className="text-xs tabular-nums text-slate-500 line-through dark:text-slate-400">
            {fMoneyByCurrency(p.precio, p.moneda)}
          </span>
        )}
        <span className="badge-green">Oferta</span>
      </span>
    );
  }
  return (
    <span className={`${tamano} font-semibold tabular-nums text-slate-900 dark:text-slate-100`}>
      {fMoneyByCurrency(p.precio as number, p.moneda)}
    </span>
  );
}

function Foto({ src, alt, className }: { src: string | null; alt: string; className: string }) {
  const [rota, setRota] = useState(false);
  if (!src || rota) {
    return (
      <div className={`${className} flex items-center justify-center text-slate-400`}>
        <ImageOff size={22} aria-label="Sin foto" />
      </div>
    );
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element -- la foto viene directo del servidor de fotos de Tienda Inglesa
    <img src={src} alt={alt} loading="lazy" decoding="async" onError={() => setRota(true)} className={`${className} object-contain`} />
  );
}

function Tarjeta({ p, abrir }: { p: ProductoTi; abrir: () => void }) {
  return (
    <button
      type="button"
      onClick={abrir}
      className="card group flex flex-col overflow-hidden text-left transition-shadow hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-600"
    >
      <div className="bg-white">
        <Foto src={p.foto_chica} alt={p.nombre} className="aspect-[3/2] w-full" />
      </div>
      <div className="flex flex-1 flex-col gap-1 border-t border-slate-100 p-3 dark:border-slate-800">
        <span className="text-[11px] tabular-nums text-slate-500 dark:text-slate-400">SKU {p.sku}</span>
        <span className="line-clamp-2 text-sm leading-snug text-slate-800 group-hover:text-brand-600 dark:text-slate-100 dark:group-hover:text-brand-400">
          {p.nombre}
        </span>
        <div className="mt-auto pt-1"><Precio p={p} /></div>
      </div>
    </button>
  );
}

// El número del producto en cada cadena (Ivan, 07/12/2026: «el número que
// tenga cada uno de los lugares… para distinguir sus propios productos»).
function EnOtrasCadenas({ sku }: { sku: string }) {
  const [filas, setFilas] = useState<FilaFicha[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let vigente = true;
    fichasApi.de([sku])
      .then(({ data }) => { if (vigente) setFilas(data.fichas[sku] ?? []); })
      .catch(() => { if (vigente) setError(true); });
    return () => { vigente = false; };
  }, [sku]);

  return (
    <div className="border-t border-slate-100 px-4 py-3 dark:border-slate-800">
      <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">En otras cadenas</p>
      {error ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">No se pudo traer la ficha. Probá de nuevo en un rato.</p>
      ) : filas === null ? (
        <Loader2 size={16} className="mt-2 animate-spin text-slate-400" aria-label="Cargando" />
      ) : filas.length === 0 ? (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Todavía no está relacionado con ninguna cadena.</p>
      ) : (
        <ul className="mt-1 divide-y divide-slate-100 dark:divide-slate-800">
          {filas.map((f) => (
            <li key={f.grupo} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 py-1.5 text-sm">
              <span className="w-full shrink-0 text-xs text-slate-500 sm:w-44 dark:text-slate-400">{nombreDeGrupo(f.grupo)}</span>
              <span className="font-semibold tabular-nums text-slate-900 dark:text-slate-100">{f.codigo}</span>
              <a
                href={linkWeb(f.url)}
                target="_blank"
                rel="noopener noreferrer"
                className="min-w-0 flex-1 truncate text-slate-700 hover:text-brand-600 dark:text-slate-200 dark:hover:text-brand-400"
                title={f.nombre}
              >
                {f.nombre}
              </a>
              <span
                className={f.confirmada
                  ? "text-[11px] text-emerald-700 dark:text-emerald-400"
                  : "rounded-full bg-amber-100 px-1.5 py-0.5 text-[11px] font-semibold text-amber-700 dark:bg-amber-950/50 dark:text-amber-400"}
              >
                {COMO_EN_LA_FICHA[f.como] ?? f.como}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Detalle({ p, cerrar }: { p: ProductoTi; cerrar: () => void }) {
  const [bajando, setBajando] = useState(false);

  useEffect(() => {
    const alApretar = (e: KeyboardEvent) => { if (e.key === "Escape") cerrar(); };
    window.addEventListener("keydown", alApretar);
    return () => window.removeEventListener("keydown", alApretar);
  }, [cerrar]);

  const bajar = async () => {
    setBajando(true);
    try {
      const { data } = await productosTiApi.foto(p.sku);
      guardar(data, `${p.sku}.jpg`);
    } catch (e) {
      toast.error(await detalleDelError(e, "No se pudo bajar la foto."));
    } finally {
      setBajando(false);
    }
  };

  // Sobre todo lo demás (como el visor de fotos de Colocación): dentro de la
  // página, la barra de arriba quedaba por encima del fondo oscuro.
  return createPortal(
    <div
      className="fixed inset-0 z-[70] flex animate-fade-in items-center justify-center bg-slate-900/60 p-4"
      onClick={cerrar}
      role="dialog"
      aria-modal="true"
      aria-label={p.nombre}
    >
      <div className="card relative max-h-[95vh] w-full max-w-3xl overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <button type="button" onClick={cerrar} className="btn-ghost absolute right-2 top-2 z-10 !p-1.5" aria-label="Cerrar">
          <X size={18} />
        </button>
        <div className="bg-white">
          <Foto src={p.foto_grande} alt={p.nombre} className="max-h-[65vh] w-full aspect-[4/3]" />
        </div>
        <div className="flex flex-wrap items-end justify-between gap-3 border-t border-slate-100 p-4 dark:border-slate-800">
          <div className="min-w-0 space-y-1">
            <p className="text-xs tabular-nums text-slate-500 dark:text-slate-400">SKU {p.sku}</p>
            <p className="text-base font-semibold text-slate-900 dark:text-slate-100">{p.nombre}</p>
            <Precio p={p} grande />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {/* Productos relacionados: el mismo producto en las otras cadenas (solo con Listas de monitoreo). */}
            <BuscarGemelos origen={{ tipo: "ti", ti: p }} estilo="boton" />
            {p.foto_grande && (
              <button type="button" onClick={bajar} disabled={bajando} className="btn-primary flex items-center gap-2">
                {bajando ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
                Bajar foto
              </button>
            )}
          </div>
        </div>
        <EnOtrasCadenas sku={p.sku} />
      </div>
    </div>,
    document.body,
  );
}

export default function ProductosTiendaInglesaPage() {
  const { user } = useCurrentUser();
  const puede = hasPermission(user, "precios.productos_ti");
  const esAdmin = hasPermission(user, "platform.admin");
  // Valentina (15/12/2026), la de Precios: con el permiso de su IA y el de esta pantalla.
  const conValentina = puede && hasPermission(user, "ai.precios");
  const [bajandoFicha, setBajandoFicha] = useState(false);
  const [cargandoFicha, setCargandoFicha] = useState(false);
  const [q, setQ] = useState("");
  const [busqueda, setBusqueda] = useState<BusquedaProductosTi | null>(null);
  const [buscado, setBuscado] = useState("");
  const [items, setItems] = useState<ProductoTi[]>([]);
  const [cargando, setCargando] = useState(false);
  const [cargandoMas, setCargandoMas] = useState(false);
  const [bajandoZip, setBajandoZip] = useState(false);
  const [abierto, setAbierto] = useState<ProductoTi | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Sin catálogo (503) y buscando por nombre: por SKU sí se puede, en la web de Tienda.
  const [sugerirSku, setSugerirSku] = useState(false);
  const entrada = useRef<HTMLInputElement>(null);
  const pedido = useRef(0);

  if (user && !puede) {
    return (
      <div className="card mx-auto mt-10 max-w-lg p-8 text-center">
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver los productos de Tienda Inglesa.</p>
        <p className="mt-1 text-xs text-slate-500">Es el permiso «Productos Tienda Inglesa»: pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  const buscar = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const texto = q.trim();
    if (!texto) return;
    const este = ++pedido.current;
    setCargando(true);
    setError(null);
    setSugerirSku(false);
    try {
      const { data } = await productosTiApi.buscar(texto, 1);
      if (este !== pedido.current) return;
      setBusqueda(data);
      setItems(data.items);
      setBuscado(texto);
    } catch (err) {
      if (este !== pedido.current) return;
      setBusqueda(null);
      setItems([]);
      setError(extractErrorDetail(err, "No se pudo buscar. Probá de nuevo."));
      const estado = (err as { response?: { status?: number } })?.response?.status;
      setSugerirSku(estado === 503 && !sonSkus(texto));
    } finally {
      if (este === pedido.current) setCargando(false);
    }
  };

  const verMas = async () => {
    if (!busqueda) return;
    const este = pedido.current;
    setCargandoMas(true);
    try {
      const { data } = await productosTiApi.buscar(buscado, busqueda.pagina + 1);
      if (este !== pedido.current) return;
      setBusqueda(data);
      setItems((ya) => [...ya, ...data.items]);
    } catch (err) {
      toast.error(extractErrorDetail(err, "No se pudieron traer más."));
    } finally {
      setCargandoMas(false);
    }
  };

  const bajarFotos = async () => {
    setBajandoZip(true);
    try {
      const { data } = await productosTiApi.fotos(buscado);
      guardar(data, "fotos-tienda-inglesa.zip");
    } catch (err) {
      toast.error(await detalleDelError(err, "No se pudieron bajar las fotos."));
    } finally {
      setBajandoZip(false);
    }
  };

  const bajarFicha = async () => {
    setBajandoFicha(true);
    try {
      const { data } = await fichasApi.excel();
      guardar(data, `ficha-de-cadenas-${new Date().toISOString().slice(0, 10)}.xlsx`);
    } catch (err) {
      toast.error(await detalleDelError(err, "No se pudo bajar la ficha."));
    } finally {
      setBajandoFicha(false);
    }
  };

  // Solo administradores: el ficha.jsonl de la corrida masiva.
  const cargarFicha = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const archivo = e.target.files?.[0];
    e.target.value = "";
    if (!archivo) return;
    setCargandoFicha(true);
    try {
      const { data } = await fichasApi.cargar(archivo);
      toast.success(`Ficha cargada: ${data.cargadas.toLocaleString("es-UY")} números de cadenas. `
        + `Hay ${data.skus.toLocaleString("es-UY")} productos con ficha.`);
    } catch (err) {
      toast.error(extractErrorDetail(err, "No se pudo cargar la ficha."));
    } finally {
      setCargandoFicha(false);
    }
  };

  const alPegar = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const pegado = e.clipboardData.getData("text");
    if (!/[\r\n\t]/.test(pegado)) return; // texto común: que lo pegue el navegador
    e.preventDefault();
    const input = e.currentTarget;
    const { valor, cursor } = pegar(q, input.selectionStart ?? q.length, input.selectionEnd ?? q.length, pegado);
    setQ(valor);
    requestAnimationFrame(() => entrada.current?.setSelectionRange(cursor, cursor));
  };

  const total = busqueda?.total ?? 0;
  const faltan = busqueda?.cantidad_no_encontrados ?? 0;
  const sinRespuesta = busqueda?.sin_respuesta ?? [];
  const origen = busqueda ? deDondeSale(busqueda.origen, busqueda.actualizado) : { texto: "", aviso: false };

  return (
    <div className="mx-auto max-w-6xl space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Productos Tienda Inglesa</h1>
          <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
            Todo el catálogo del e-commerce con su precio y su foto. Se actualiza solo cada 6 horas.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {esAdmin && (
            <label className={`btn-ghost flex cursor-pointer items-center gap-2 ${cargandoFicha ? "pointer-events-none opacity-60" : ""}`}>
              {cargandoFicha ? <Loader2 size={16} className="animate-spin" /> : <Upload size={16} />}
              {cargandoFicha ? "Cargando la ficha…" : "Cargar la ficha"}
              <input type="file" accept=".jsonl,.json,.txt" className="sr-only" onChange={cargarFicha} disabled={cargandoFicha} />
            </label>
          )}
          <button
            type="button"
            onClick={bajarFicha}
            disabled={bajandoFicha}
            className="btn-secondary flex items-center gap-2"
            title="El número de cada producto en GDU, Ta-Ta, El Dorado y las demás cadenas"
          >
            {bajandoFicha ? <Loader2 size={16} className="animate-spin" /> : <FileSpreadsheet size={16} />}
            {bajandoFicha ? "Armando el Excel…" : "Bajar la ficha (Excel)"}
          </button>
        </div>
      </div>

      <form onSubmit={buscar} className="flex gap-2">
        <div className="relative flex-1">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            ref={entrada}
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onPaste={alPegar}
            placeholder="Nombre, SKU o una lista de SKUs pegada de un Excel"
            className="input w-full pl-9"
            aria-label="Buscar productos de Tienda Inglesa"
            autoFocus
          />
        </div>
        <button type="submit" disabled={cargando || !q.trim()} className="btn-primary flex items-center gap-2">
          {cargando ? <Loader2 size={16} className="animate-spin" /> : <Search size={16} />}
          Buscar
        </button>
      </form>

      {error && (
        <div className="card border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          {error}
          {sugerirSku && (
            <p className="mt-1.5 text-red-600 dark:text-red-300/90">
              Mientras tanto, por SKU sí se puede buscar (uno o una lista pegada): sale de la web de Tienda, con nombre y
              foto, sin precio.
            </p>
          )}
        </div>
      )}

      {cargando && (
        <div className="space-y-3">
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Buscando… Si es la primera búsqueda en un rato, tarda unos segundos más (se trae el catálogo).
          </p>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {Array.from({ length: 10 }).map((_, i) => (
              <div key={i} className="card animate-pulse overflow-hidden">
                <div className="aspect-[3/2] bg-slate-100 dark:bg-slate-800" />
                <div className="space-y-2 p-3">
                  <div className="h-2.5 w-1/3 rounded bg-slate-100 dark:bg-slate-800" />
                  <div className="h-3 w-5/6 rounded bg-slate-100 dark:bg-slate-800" />
                  <div className="h-3 w-1/2 rounded bg-slate-100 dark:bg-slate-800" />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {!cargando && !busqueda && !error && (
        <div className="card flex flex-col items-center gap-3 p-10 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-600/10">
            <PackageSearch size={22} className="text-brand-600" />
          </div>
          <p className="max-w-md text-sm text-slate-500 dark:text-slate-400">
            Buscá por nombre (por ejemplo «leche conaprole»), por SKU (370) o pegá una columna de SKUs copiada de un
            Excel. Se muestran de a 15; las fotos se pueden bajar de a una o todas juntas en un ZIP.
          </p>
        </div>
      )}

      {!cargando && busqueda && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600 dark:text-slate-300">
              <span className="font-semibold tabular-nums">{total.toLocaleString("es-UY")}</span>{" "}
              {total === 1 ? "producto" : "productos"}
              {!origen.aviso && (
                <span className="text-slate-400 dark:text-slate-500"> · {origen.texto}</span>
              )}
            </p>
            {total > 0 && (
              <button type="button" onClick={bajarFotos} disabled={bajandoZip} className="btn-secondary flex items-center gap-2">
                {bajandoZip ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
                {bajandoZip ? "Armando el ZIP…" : textoBajarFotos(total)}
              </button>
            )}
          </div>

          {/* El feed no contesta (29/12/2026): de dónde sale lo que se ve y de cuándo. */}
          {origen.aviso && (
            <div className="card border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
              {origen.texto}
            </div>
          )}

          {faltan > 0 && (
            <div className="card border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
              {faltan === 1 ? "Este SKU no está" : `Estos ${faltan} SKUs no están`}{" "}
              {busqueda.origen === "web" ? "en la web de Tienda" : "en el catálogo del e-commerce"}:{" "}
              <span className="tabular-nums">{busqueda.no_encontrados.join(", ")}</span>
              {faltan > busqueda.no_encontrados.length && " …"}
            </div>
          )}

          {sinRespuesta.length > 0 && (
            <div className="card border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
              La web de Tienda no contestó por {sinRespuesta.length === 1 ? "este SKU" : `estos ${sinRespuesta.length} SKUs`}{" "}
              (no quiere decir que no estén; probá de nuevo en un rato):{" "}
              <span className="tabular-nums">{sinRespuesta.join(", ")}</span>
            </div>
          )}

          {total === 0 && faltan === 0 && sinRespuesta.length === 0 && (
            <div className="card p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              No hay productos con «{buscado}».
            </div>
          )}

          {items.length > 0 && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {items.map((p) => <Tarjeta key={p.sku} p={p} abrir={() => setAbierto(p)} />)}
            </div>
          )}

          {items.length > 0 && (
            <div className="flex flex-col items-center gap-2 pb-6">
              <p className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
                Mostrando {items.length.toLocaleString("es-UY")} de {total.toLocaleString("es-UY")}
              </p>
              {items.length < total && (
                <button type="button" onClick={verMas} disabled={cargandoMas} className="btn-secondary flex items-center gap-2">
                  {cargandoMas && <Loader2 size={16} className="animate-spin" />}
                  Ver 15 más
                </button>
              )}
            </div>
          )}
        </>
      )}

      {/* Le cuenta lo buscado y los SKUs que se ven: los precios los lee ella del catálogo. */}
      {conValentina && (
        <ValentinaEnListasYProductos pantalla="productos_ti"
          contexto={{ buscado: buscado.slice(0, 500), skus: items.slice(0, 30).map((p) => p.sku) }} />
      )}
      {abierto && <Detalle p={abierto} cerrar={() => setAbierto(null)} />}
    </div>
  );
}
