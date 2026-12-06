"use client";

import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import { ClipboardList, Loader2, Lock, PackagePlus, RefreshCw, X } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { packagingApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  COLUMNAS_PACKAGING, TIPO_TRABAJO_LABEL, type PackagingEstado, type SolicitudPackaging, type UsuarioAsignablePackaging,
  type SolicitudPackagingInput,
} from "@/lib/packaging";

const GRUPOS = [
  { nombre: "Piso 13", cantidad: 2 },
  { nombre: "Mia", cantidad: 1 },
  { nombre: "Comercial", cantidad: 2 },
  { nombre: "Ings", cantidad: 1 },
  { nombre: "Finalizados", cantidad: 1 },
];
const CAMPO = "mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/15 dark:border-white/10 dark:bg-navy-900 dark:text-slate-100";

function nombreManual(manual: SolicitudPackaging["manual"]) {
  return manual === "premium" ? "Manual premium" : "Manual básico";
}

function CampoDetalle({ titulo, valor }: { titulo: string; valor: string | null }) {
  if (!valor) return null;
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">{titulo}</dt>
      <dd className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-800 dark:text-slate-200">{valor}</dd>
    </div>
  );
}

export default function TableroPackagingPage() {
  const { user } = useCurrentUser();
  const puedeVer = hasPermission(user, "packaging.tablero.view");
  const puedeVerPedido = hasPermission(user, "packaging.pedido.view");
  const puedeCrear = hasPermission(user, "packaging.pedido.create");
  const puedeGestionar = hasPermission(user, "packaging.tablero.manage");
  const [solicitudes, setSolicitudes] = useState<SolicitudPackaging[]>([]);
  const [usuarios, setUsuarios] = useState<UsuarioAsignablePackaging[]>([]);
  const [seleccionada, setSeleccionada] = useState<SolicitudPackaging | null>(null);
  const [edicion, setEdicion] = useState<SolicitudPackagingInput | null>(null);
  const [errorEdicion, setErrorEdicion] = useState<string | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actualizando, setActualizando] = useState<number | null>(null);
  const [arrastrada, setArrastrada] = useState<number | null>(null);
  const [etapaMovil, setEtapaMovil] = useState<PackagingEstado>("diseno");

  const traer = useCallback(async () => {
    try {
      const { data } = await packagingApi.solicitudes();
      setSolicitudes(data);
      setError(null);
    } catch (e) {
      setError(extractErrorDetail(e, "No se pudo cargar el tablero de Packaging."));
    } finally {
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    if (!puedeVer) return;
    let vivo = true;
    packagingApi.solicitudes()
      .then(({ data }) => {
        if (vivo) {
          setSolicitudes(data);
          setError(null);
        }
      })
      .catch((e) => {
        if (vivo) setError(extractErrorDetail(e, "No se pudo cargar el tablero de Packaging."));
      })
      .finally(() => {
        if (vivo) setCargando(false);
      });
    if (puedeGestionar) {
      packagingApi.usuarios()
        .then(({ data }) => { if (vivo) setUsuarios(data); })
        .catch((e) => { if (vivo) toast.error(extractErrorDetail(e, "No se pudo cargar la lista de personas asignables.")); });
    }
    return () => { vivo = false; };
  }, [puedeVer, puedeGestionar]);

  const porEstado = useMemo(() => {
    const grupos: Record<PackagingEstado, SolicitudPackaging[]> = {
      diseno: [], legales: [], mia: [], pendiente_validacion: [], a_proveedor: [], ings: [], finalizados: [],
    };
    for (const solicitud of solicitudes) grupos[solicitud.estado].push(solicitud);
    return grupos;
  }, [solicitudes]);

  const actualizar = useCallback(async (
    solicitud: SolicitudPackaging,
    cambio: { estado?: PackagingEstado; asignado_a_id?: number | null },
  ) => {
    if (!puedeGestionar || actualizando === solicitud.id) return;
    setActualizando(solicitud.id);
    try {
      const { data } = await packagingApi.actualizar(solicitud.id, cambio);
      setSolicitudes((actuales) => actuales.map((item) => item.id === data.id ? data : item));
      setSeleccionada((actual) => actual?.id === data.id ? data : actual);
      if (cambio.estado) {
        const columna = COLUMNAS_PACKAGING.find((c) => c.estado === cambio.estado);
        toast.success(`Pedido movido a ${columna?.titulo ?? "la nueva etapa"}.`);
      } else {
        toast.success(cambio.asignado_a_id == null ? "Se quitó la asignación." : "Pedido asignado.");
      }
    } catch (e) {
      toast.error(extractErrorDetail(e, "No se pudo actualizar el pedido."));
    } finally {
      setActualizando(null);
    }
  }, [actualizando, puedeGestionar]);

  async function guardarEdicion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!seleccionada || !edicion || !puedeGestionar) return;
    setActualizando(seleccionada.id);
    setErrorEdicion(null);
    try {
      const { data } = await packagingApi.actualizar(seleccionada.id, {
        ...edicion,
        producto: edicion.producto.trim(),
        detalle_trabajo: edicion.detalle_trabajo?.trim() || null,
        troquel: edicion.troquel?.trim() || null,
        legales: edicion.legales?.trim() || null,
        codigo_ean: edicion.codigo_ean?.trim() || null,
        referencias: edicion.referencias?.trim() || null,
      });
      setSolicitudes((actuales) => actuales.map((item) => item.id === data.id ? data : item));
      setSeleccionada(data);
      setEdicion(null);
      toast.success("Datos del pedido actualizados.");
    } catch (e) {
      setErrorEdicion(extractErrorDetail(e, "No se pudieron guardar los datos del pedido."));
    } finally {
      setActualizando(null);
    }
  }

  if (user && !puedeVer) {
    return (
      <div className="mx-auto mt-10 max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-white/10 dark:bg-navy-900">
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver el tablero de Packaging.</p>
        <p className="mt-1 text-xs text-slate-500">Pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  return (
    <div className="w-full space-y-5 animate-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
            <ClipboardList size={20} />
          </span>
          <div>
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Tablero de Packaging</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">Seguimiento de pedidos de diseño, legales, comercial y proveedor.</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => void traer()} className="btn-secondary flex min-h-10 items-center gap-2 text-sm" aria-label="Actualizar tablero">
            <RefreshCw size={15} /> Actualizar
          </button>
          {puedeCrear && puedeVerPedido && (
            <Link href="/packaging/pedido" className="btn-primary flex min-h-10 items-center gap-2 text-sm">
              <PackagePlus size={15} /> Nuevo pedido
            </Link>
          )}
        </div>
      </div>

      {cargando && (
        <div className="flex min-h-56 items-center justify-center text-slate-400" role="status">
          <Loader2 size={24} className="animate-spin" />
          <span className="sr-only">Cargando tablero…</span>
        </div>
      )}
      {error && (
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/30 dark:text-red-300">
          <p>{error}</p>
          <button type="button" onClick={() => void traer()} className="mt-2 font-semibold underline">Reintentar</button>
        </div>
      )}

      {!cargando && !error && (
        <>
        <div className="mb-3 grid grid-cols-2 gap-2 md:hidden" role="tablist" aria-label="Etapas del tablero de Packaging">
          {COLUMNAS_PACKAGING.map((columna) => {
            const activa = etapaMovil === columna.estado;
            const cantidad = porEstado[columna.estado].length;
            return (
              <button
                key={columna.estado}
                type="button"
                role="tab"
                aria-selected={activa}
                onClick={() => setEtapaMovil(columna.estado)}
                className={`flex min-h-11 items-center justify-between gap-2 rounded-xl border px-3 text-left text-xs font-semibold transition ${activa ? "border-brand-600 bg-brand-600 text-white" : "border-slate-300 bg-white text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"}`}
              >
                <span className="flex min-w-0 items-center gap-2">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${activa ? "bg-white" : columna.color}`} aria-hidden />
                  <span className="truncate">{columna.titulo}</span>
                </span>
                <span className={`tabular-nums ${activa ? "text-white/80" : "text-slate-500 dark:text-slate-400"}`}>{cantidad}</span>
              </button>
            );
          })}
        </div>
        <div className="pb-3 md:overflow-x-auto">
          <div className="grid grid-cols-1 gap-3 md:min-w-[1640px] md:grid-cols-7 md:gap-3">
            {GRUPOS.map((grupo, indice) => (
              <div
                key={`${grupo.nombre}-${indice}`}
                style={{ gridColumn: `span ${grupo.cantidad} / span ${grupo.cantidad}` }}
                className="hidden rounded-xl border border-slate-200 bg-slate-100 px-3 py-2 text-xs font-bold uppercase tracking-wider text-slate-600 dark:border-white/10 dark:bg-white/5 dark:text-slate-300 md:block"
              >
                {grupo.nombre}
              </div>
            ))}
            {COLUMNAS_PACKAGING.map((columna) => {
              const tarjetas = porEstado[columna.estado];
              return (
                <section
                  key={columna.estado}
                  aria-label={`${columna.titulo}, ${tarjetas.length} pedidos`}
                  onDragOver={(event) => { if (puedeGestionar) event.preventDefault(); }}
                  onDrop={(event) => {
                    event.preventDefault();
                    const id = arrastrada ?? Number(event.dataTransfer.getData("text/plain"));
                    const solicitud = solicitudes.find((item) => item.id === id);
                    setArrastrada(null);
                    if (solicitud && solicitud.estado !== columna.estado) void actualizar(solicitud, { estado: columna.estado });
                  }}
                  className={`${etapaMovil === columna.estado ? "" : "hidden md:block"} min-h-[65vh] min-w-0 rounded-2xl border border-slate-200 border-t-4 ${columna.fondo} ${columna.borde} dark:border-white/10 md:min-w-[13rem]`}
                >
                  <header className="sticky top-0 z-10 rounded-t-xl border-b border-slate-200 bg-white/90 p-3 backdrop-blur dark:border-white/10 dark:bg-navy-900/90">
                    <div className="flex items-center justify-between gap-2">
                      <h2 className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100">
                        <span className={`h-2 w-2 rounded-full ${columna.color}`} aria-hidden />
                        {columna.titulo}
                      </h2>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600 dark:bg-white/10 dark:text-slate-300">{tarjetas.length}</span>
                    </div>
                  </header>
                  <div className="space-y-2 p-2">
                    {tarjetas.map((solicitud) => (
                      <article
                        key={solicitud.id}
                        draggable={puedeGestionar}
                        onDragStart={(event) => {
                          if (!puedeGestionar) return;
                          setArrastrada(solicitud.id);
                          event.dataTransfer.setData("text/plain", String(solicitud.id));
                          event.dataTransfer.effectAllowed = "move";
                        }}
                        onDragEnd={() => setArrastrada(null)}
                        onClick={() => { setSeleccionada(solicitud); setEdicion(null); }}
                        role="button"
                        tabIndex={0}
                        aria-label={`Abrir el pedido de ${solicitud.producto}`}
                        onKeyDown={(event) => {
                          if (event.target !== event.currentTarget) return;
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            setSeleccionada(solicitud);
                            setEdicion(null);
                          }
                        }}
                        className={`cursor-pointer rounded-xl border border-slate-200 bg-white p-3 shadow-card transition hover:-translate-y-0.5 hover:shadow-card-hover focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-600 dark:border-white/10 dark:bg-navy-900 ${arrastrada === solicitud.id ? "opacity-50" : ""}`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="min-w-0 break-words text-sm font-semibold text-slate-900 dark:text-slate-100">{solicitud.producto}</h3>
                          {solicitud.tiene_octogonos && (
                            <span className="shrink-0 rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-500/15 dark:text-amber-300">
                              {solicitud.cantidad_octogonos} oct.
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{TIPO_TRABAJO_LABEL[solicitud.tipo_trabajo]} · {nombreManual(solicitud.manual)}</p>
                        <p className="mt-2 truncate text-xs text-slate-500 dark:text-slate-400">
                          {solicitud.asignado_a ? `Asignado a ${solicitud.asignado_a}` : "Sin asignar"}
                        </p>
                        {puedeGestionar && (
                          <div className="mt-3 space-y-2" onClick={(event) => event.stopPropagation()}>
                            <select
                              aria-label={`Mover ${solicitud.producto} a otra etapa`}
                              value={solicitud.estado}
                              disabled={actualizando === solicitud.id}
                              onChange={(event) => void actualizar(solicitud, { estado: event.target.value as PackagingEstado })}
                              className="min-h-11 w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-xs text-slate-700 dark:border-white/10 dark:bg-navy-900 dark:text-slate-200"
                            >
                              {COLUMNAS_PACKAGING.map((item) => <option key={item.estado} value={item.estado}>{item.titulo}</option>)}
                            </select>
                            <select
                              aria-label={`Asignar ${solicitud.producto}`}
                              value={solicitud.asignado_a_id ?? ""}
                              disabled={actualizando === solicitud.id}
                              onChange={(event) => void actualizar(solicitud, { asignado_a_id: event.target.value ? Number(event.target.value) : null })}
                              className="min-h-11 w-full rounded-lg border border-slate-200 bg-white px-2 py-2 text-xs text-slate-700 dark:border-white/10 dark:bg-navy-900 dark:text-slate-200"
                            >
                              <option value="">Sin asignar</option>
                              {usuarios.map((persona) => <option key={persona.id} value={persona.id}>{persona.nombre}</option>)}
                            </select>
                          </div>
                        )}
                      </article>
                    ))}
                    {tarjetas.length === 0 && <p className="px-2 py-6 text-center text-xs text-slate-400">No hay pedidos en esta etapa.</p>}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
        </>
      )}

      {!cargando && !error && solicitudes.length === 0 && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-white/15 dark:bg-navy-900">
          <p className="text-sm font-medium text-slate-700 dark:text-slate-200">Todavía no hay pedidos de Packaging.</p>
          {puedeCrear && puedeVerPedido && <Link href="/packaging/pedido" className="btn-primary mt-4 inline-flex min-h-10 items-center gap-2 text-sm"><PackagePlus size={15} /> Crear el primero</Link>}
        </div>
      )}

      {seleccionada && (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/50 p-3" onMouseDown={(event) => { if (event.target === event.currentTarget) { setSeleccionada(null); setEdicion(null); } }}>
          <section role="dialog" aria-modal="true" aria-labelledby="packaging-detalle-titulo" className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-5 shadow-panel dark:border-white/10 dark:bg-navy-900 sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-brand-600 dark:text-brand-300">
                  {COLUMNAS_PACKAGING.find((c) => c.estado === seleccionada.estado)?.titulo}
                </p>
                <h2 id="packaging-detalle-titulo" className="mt-1 text-xl font-semibold text-slate-900 dark:text-slate-100">{seleccionada.producto}</h2>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                  {TIPO_TRABAJO_LABEL[seleccionada.tipo_trabajo]} · {nombreManual(seleccionada.manual)}
                </p>
              </div>
              <button type="button" onClick={() => { setSeleccionada(null); setEdicion(null); }} className="boton-icono" aria-label="Cerrar detalle"><X size={18} /></button>
            </div>
            {edicion ? (
              <form onSubmit={guardarEdicion} className="mt-5 space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Producto / marca
                    <input className={CAMPO} required maxLength={180} value={edicion.producto}
                      onChange={(event) => setEdicion({ ...edicion, producto: event.target.value })} />
                  </label>
                  <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Tipo de trabajo
                    <select className={CAMPO} value={edicion.tipo_trabajo}
                      onChange={(event) => setEdicion({ ...edicion, tipo_trabajo: event.target.value as SolicitudPackagingInput["tipo_trabajo"] })}>
                      {Object.entries(TIPO_TRABAJO_LABEL).map(([valor, nombre]) => <option key={valor} value={valor}>{nombre}</option>)}
                    </select>
                  </label>
                </div>
                {edicion.tipo_trabajo === "otros" && (
                  <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
                    Detalle del trabajo
                    <textarea className={CAMPO} rows={3} maxLength={3000} required value={edicion.detalle_trabajo ?? ""}
                      onChange={(event) => setEdicion({ ...edicion, detalle_trabajo: event.target.value })} />
                  </label>
                )}
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Troquel (molde) o enlace
                    <textarea className={CAMPO} rows={3} maxLength={3000} value={edicion.troquel ?? ""}
                      onChange={(event) => setEdicion({ ...edicion, troquel: event.target.value })} />
                  </label>
                  <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Información legal
                    <textarea className={CAMPO} rows={3} maxLength={5000} value={edicion.legales ?? ""}
                      onChange={(event) => setEdicion({ ...edicion, legales: event.target.value })} />
                  </label>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="flex min-h-10 items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-200">
                      <input type="checkbox" checked={edicion.tiene_octogonos}
                        onChange={(event) => setEdicion({
                          ...edicion,
                          tiene_octogonos: event.target.checked,
                          cantidad_octogonos: event.target.checked ? edicion.cantidad_octogonos : null,
                        })} />
                      Tiene octógonos
                    </label>
                    {edicion.tiene_octogonos && (
                      <label className="mt-2 block text-sm font-medium text-slate-700 dark:text-slate-200">
                        Cantidad
                        <input className={CAMPO} type="number" min={1} step={1} required value={edicion.cantidad_octogonos ?? ""}
                          onChange={(event) => setEdicion({ ...edicion, cantidad_octogonos: event.target.value ? Number(event.target.value) : null })} />
                      </label>
                    )}
                  </div>
                  <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Código EAN
                    <input className={CAMPO} maxLength={32} value={edicion.codigo_ean ?? ""}
                      onChange={(event) => setEdicion({ ...edicion, codigo_ean: event.target.value })} />
                  </label>
                </div>
                <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
                  Referencias, competencia y lineamientos
                  <textarea className={CAMPO} rows={4} maxLength={5000} value={edicion.referencias ?? ""}
                    onChange={(event) => setEdicion({ ...edicion, referencias: event.target.value })} />
                </label>
                <fieldset>
                  <legend className="text-sm font-medium text-slate-700 dark:text-slate-200">Manual</legend>
                  <div className="mt-2 flex gap-4">
                    {(["basico", "premium"] as const).map((manual) => (
                      <label key={manual} className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
                        <input type="radio" name="packaging-manual" required checked={edicion.manual === manual}
                          onChange={() => setEdicion({ ...edicion, manual })} />
                        {manual === "basico" ? "Básico" : "Premium"}
                      </label>
                    ))}
                  </div>
                </fieldset>
                {errorEdicion && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{errorEdicion}</p>}
                <div className="flex justify-end gap-2">
                  <button type="button" onClick={() => { setEdicion(null); setErrorEdicion(null); }} className="btn-secondary min-h-10 px-4 text-sm">Cancelar</button>
                  <button type="submit" disabled={actualizando === seleccionada.id} className="btn-primary min-h-10 px-4 text-sm">
                    {actualizando === seleccionada.id ? "Guardando…" : "Guardar datos"}
                  </button>
                </div>
              </form>
            ) : (
              <>
                <dl className="mt-6 grid gap-5 sm:grid-cols-2">
                  <CampoDetalle titulo="Troquel (molde)" valor={seleccionada.troquel} />
                  <CampoDetalle titulo="Información legal" valor={seleccionada.legales} />
                  <CampoDetalle titulo="Octógonos" valor={seleccionada.tiene_octogonos ? `Sí, ${seleccionada.cantidad_octogonos}` : "No"} />
                  <CampoDetalle titulo="Código EAN" valor={seleccionada.codigo_ean} />
                  <CampoDetalle titulo="Referencias y lineamientos" valor={seleccionada.referencias} />
                  <CampoDetalle titulo="Detalle del trabajo" valor={seleccionada.detalle_trabajo} />
                  <CampoDetalle titulo="Ingresado por" valor={seleccionada.creado_por} />
                  <CampoDetalle titulo="Asignado a" valor={seleccionada.asignado_a ?? "Sin asignar"} />
                </dl>
                {puedeGestionar && (
                  <button
                    type="button"
                    onClick={() => {
                      setErrorEdicion(null);
                      setEdicion({
                        producto: seleccionada.producto,
                        tipo_trabajo: seleccionada.tipo_trabajo,
                        detalle_trabajo: seleccionada.detalle_trabajo,
                        troquel: seleccionada.troquel,
                        legales: seleccionada.legales,
                        tiene_octogonos: seleccionada.tiene_octogonos,
                        cantidad_octogonos: seleccionada.cantidad_octogonos,
                        codigo_ean: seleccionada.codigo_ean,
                        referencias: seleccionada.referencias,
                        manual: seleccionada.manual,
                      });
                    }}
                    className="btn-secondary mt-5 min-h-10 px-4 text-sm"
                  >
                    Editar datos
                  </button>
                )}
              </>
            )}
            {puedeGestionar && !edicion && (
              <div className="mt-6 grid gap-3 border-t border-slate-200 pt-4 dark:border-white/10 sm:grid-cols-2">
                <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                  Etapa
                  <select
                    value={seleccionada.estado}
                    disabled={actualizando === seleccionada.id}
                    onChange={(event) => void actualizar(seleccionada, { estado: event.target.value as PackagingEstado })}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm dark:border-white/10 dark:bg-navy-900"
                  >
                    {COLUMNAS_PACKAGING.map((item) => <option key={item.estado} value={item.estado}>{item.titulo}</option>)}
                  </select>
                </label>
                <label className="text-sm font-medium text-slate-700 dark:text-slate-200">
                  Persona asignada
                  <select
                    value={seleccionada.asignado_a_id ?? ""}
                    disabled={actualizando === seleccionada.id}
                    onChange={(event) => void actualizar(seleccionada, { asignado_a_id: event.target.value ? Number(event.target.value) : null })}
                    className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm dark:border-white/10 dark:bg-navy-900"
                  >
                    <option value="">Sin asignar</option>
                    {usuarios.map((persona) => <option key={persona.id} value={persona.id}>{persona.nombre}</option>)}
                  </select>
                </label>
              </div>
            )}
            <div className="mt-5 flex justify-end">
              <button type="button" onClick={() => { setSeleccionada(null); setEdicion(null); }} className="btn-secondary min-h-10 px-4 text-sm">Cerrar</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
