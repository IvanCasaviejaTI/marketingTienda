"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Layers, Lock, PackagePlus } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { packagingApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  COLUMNAS_PACKAGING, type PackagingEstado, type SolicitudPackaging, type SolicitudPackagingInput,
  type UsuarioAsignablePackaging,
} from "@/lib/packaging";
import { TarjetaPedido } from "@/components/packaging/TarjetaPedido";
import { FichaPedido } from "@/components/packaging/FichaPedido";
import { claseDeBoton } from "@/components/calendario/entregas/ui";

/** Cada cuántos segundos pregunta si cambió algo (en vivo, como el de las agencias). */
const SEGUNDOS_ENTRE_CAMBIOS = 6;

/**
 * El tablero de Packaging (06/12/2026). Ivan: «el diseño debe ser igual al
 * trello que ya tenemos (…) los tableros que hicimos en la sección de
 * tableros». Es el de las agencias: su encabezado, las columnas como cajas
 * apoyadas con la línea de su color arriba (y debajo del nombre, quién
 * trabaja esa etapa), el fondo propio del tablero, las mismas tarjetas
 * (TarjetaPedido) y la misma ficha (FichaPedido). Se arrastra de una etapa a
 * otra o se usa «Mover a…», y se actualiza solo, sin botón.
 */
export default function TableroPackagingPage() {
  const { user } = useCurrentUser();
  const puedeVer = hasPermission(user, "packaging.tablero.view");
  const puedeVerPedido = hasPermission(user, "packaging.pedido.view");
  const puedeCrear = hasPermission(user, "packaging.pedido.create");
  const puedeGestionar = hasPermission(user, "packaging.tablero.manage");
  const [solicitudes, setSolicitudes] = useState<SolicitudPackaging[]>([]);
  const [usuarios, setUsuarios] = useState<UsuarioAsignablePackaging[]>([]);
  const [seleccionada, setSeleccionada] = useState<SolicitudPackaging | null>(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actualizando, setActualizando] = useState<number | null>(null);
  const [arrastrada, setArrastrada] = useState<number | null>(null);
  const [encima, setEncima] = useState<PackagingEstado | null>(null);
  const [etapaMovil, setEtapaMovil] = useState<PackagingEstado | null>(null);
  const leyendo = useRef(false);
  const generacionLocal = useRef(0);
  const mutacionesPendientes = useRef(0);

  const traer = useCallback(async () => {
    if (leyendo.current || mutacionesPendientes.current > 0) return;
    leyendo.current = true;
    const generacion = generacionLocal.current;
    try {
      const { data } = await packagingApi.solicitudes();
      if (generacion !== generacionLocal.current || mutacionesPendientes.current > 0) return;
      setSolicitudes(data);
      setSeleccionada((actual) => actual ? data.find((item) => item.id === actual.id) ?? actual : actual);
      setError(null);
    } catch (e) {
      setError(extractErrorDetail(e, "No se pudo cargar el tablero de Packaging."));
    } finally {
      leyendo.current = false;
      setCargando(false);
    }
  }, []);

  useEffect(() => {
    if (!puedeVer) return;
    let vivo = true;
    const cargaInicial = window.setTimeout(() => { if (vivo) void traer(); }, 0);
    let ultima = 0;
    const revisar = () => {
      if (!vivo || document.visibilityState !== "visible" || Date.now() - ultima < 1000) return;
      ultima = Date.now();
      void traer();
    };
    const intervalo = window.setInterval(revisar, SEGUNDOS_ENTRE_CAMBIOS * 1000);
    document.addEventListener("visibilitychange", revisar);
    window.addEventListener("focus", revisar);
    return () => {
      vivo = false;
      window.clearTimeout(cargaInicial);
      window.clearInterval(intervalo);
      document.removeEventListener("visibilitychange", revisar);
      window.removeEventListener("focus", revisar);
    };
  }, [puedeVer, traer]);

  useEffect(() => {
    if (!puedeVer || !puedeGestionar) return;
    let vivo = true;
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
    generacionLocal.current += 1;
    mutacionesPendientes.current += 1;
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
      mutacionesPendientes.current = Math.max(0, mutacionesPendientes.current - 1);
      setActualizando(null);
    }
  }, [actualizando, puedeGestionar]);

  async function guardar(datos: SolicitudPackagingInput): Promise<boolean> {
    if (!seleccionada || !puedeGestionar) return false;
    generacionLocal.current += 1;
    mutacionesPendientes.current += 1;
    setActualizando(seleccionada.id);
    try {
      const { data } = await packagingApi.actualizar(seleccionada.id, datos);
      setSolicitudes((actuales) => actuales.map((item) => item.id === data.id ? data : item));
      setSeleccionada(data);
      toast.success("Listo: se guardaron los datos del pedido.");
      return true;
    } catch (e) {
      toast.error(extractErrorDetail(e, "No se pudieron guardar los datos del pedido."));
      return false;
    } finally {
      mutacionesPendientes.current = Math.max(0, mutacionesPendientes.current - 1);
      setActualizando(null);
    }
  }

  const cerrarFicha = useCallback(() => setSeleccionada(null), []);

  if (user && !puedeVer) {
    return (
      <div className="mx-auto mt-10 max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center dark:border-white/10 dark:bg-navy-900">
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver el tablero de Packaging.</p>
        <p className="mt-1 text-xs text-slate-500">Pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  // En el teléfono se ve una etapa: la elegida o la primera que tiene algo.
  const etapaVisible: PackagingEstado = etapaMovil
    ?? COLUMNAS_PACKAGING.find((c) => porEstado[c.estado].length > 0)?.estado
    ?? "diseno";

  return (
    <div className="animate-fade-in">
      <header className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-3">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm shadow-brand-600/30">
          <Layers className="h-6 w-6" />
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">Tablero de Packaging</h1>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            Cada pedido pasa por las etapas de izquierda a derecha.{puedeGestionar ? " Arrastralo, o usá «Mover», para pasarlo a otra." : ""}
          </p>
        </div>
        {puedeCrear && puedeVerPedido && (
          <Link href="/packaging/pedido" className={claseDeBoton("primario", "rounded-lg")}>
            <PackagePlus className="h-4 w-4" aria-hidden /> Nuevo pedido
          </Link>
        )}
      </header>

      {cargando && (
        <div className="grid gap-3 md:grid-cols-7" role="status" aria-label="Cargando el tablero…">
          {COLUMNAS_PACKAGING.map((c) => <div key={c.estado} className="skeleton h-72 rounded-2xl" />)}
        </div>
      )}
      {error && (
        <p role="alert" className="mb-3 border-l-[3px] border-red-600 py-0.5 pl-3 text-sm text-slate-700 dark:border-red-400 dark:text-slate-300">
          {error} Se vuelve a intentar solo en unos segundos.
        </p>
      )}

      {!cargando && (!error || solicitudes.length > 0) && (
        <>
          {/* En el teléfono no entran siete columnas: se elige cuál ver. */}
          <div className="segmentado mb-3 overflow-x-auto md:hidden" role="tablist" aria-label="Etapa del tablero">
            {COLUMNAS_PACKAGING.map((c) => (
              <button
                key={c.estado}
                type="button"
                role="tab"
                aria-selected={etapaVisible === c.estado}
                onClick={() => setEtapaMovil(c.estado)}
                className="segmento !min-h-[48px] shrink-0 flex-col !gap-0 !px-2.5 text-xs leading-tight"
              >
                <span className="flex items-center gap-1 font-bold tabular-nums">
                  <span className={`h-1.5 w-1.5 rounded-full ${c.color}`} aria-hidden />
                  {porEstado[c.estado].length}
                </span>
                <span className="whitespace-nowrap">{c.titulo}</span>
              </button>
            ))}
          </div>

          {/* El fondo propio del tablero, como cada tablero de las agencias. */}
          <div className="flex gap-3 rounded-3xl bg-slate-200/70 p-2 dark:bg-slate-800/50 sm:p-3 md:overflow-x-auto">
            {COLUMNAS_PACKAGING.map((c) => {
              const lista = porEstado[c.estado];
              const arrastrando = arrastrada != null ? solicitudes.find((item) => item.id === arrastrada) ?? null : null;
              const sePuedeSoltar = !!arrastrando && arrastrando.estado !== c.estado;
              return (
                <section
                  key={c.estado}
                  aria-labelledby={`pk-col-${c.estado}`}
                  onDragOver={(event) => {
                    if (!puedeGestionar || !sePuedeSoltar) return;
                    event.preventDefault();
                    event.dataTransfer.dropEffect = "move";
                    if (encima !== c.estado) setEncima(c.estado);
                  }}
                  onDragLeave={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setEncima((e) => (e === c.estado ? null : e));
                  }}
                  onDrop={(event) => {
                    event.preventDefault();
                    const id = arrastrada ?? Number(event.dataTransfer.getData("text/plain"));
                    const solicitud = solicitudes.find((item) => item.id === id);
                    setArrastrada(null);
                    setEncima(null);
                    if (solicitud && solicitud.estado !== c.estado) void actualizar(solicitud, { estado: c.estado });
                  }}
                  className={`flex min-w-0 flex-1 flex-col rounded-2xl border border-t-4 p-2 shadow-card transition-[box-shadow,background-color] md:min-w-[12.5rem] ${c.fondo} ${c.borde} ${
                    etapaVisible === c.estado ? "" : "hidden md:flex"
                  } ${sePuedeSoltar ? `border-dashed ${encima === c.estado ? `ring-2 ring-inset ${c.destino} border-transparent` : "border-slate-400 dark:border-slate-500"}` : "border-slate-300 dark:border-slate-700"}`}
                >
                  <div className="mb-2 border-b border-slate-300 px-1.5 pb-2 pt-1 dark:border-slate-700">
                    <h2 id={`pk-col-${c.estado}`} className="flex items-center gap-2">
                      <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${c.color}`} aria-hidden />
                      <span className="min-w-0 text-sm font-bold leading-tight text-slate-900 dark:text-slate-100">{c.titulo}</span>
                      <span className="ml-auto rounded-full bg-white px-2 py-0.5 text-xs font-bold tabular-nums text-slate-700 ring-1 ring-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:ring-slate-700">
                        {lista.length}
                      </span>
                    </h2>
                    <p className="mt-0.5 pl-[1.125rem] text-xs text-slate-600 dark:text-slate-400">{c.grupo}</p>
                  </div>
                  {lista.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-slate-400 bg-white/60 px-3 py-6 text-center text-sm text-slate-600 dark:border-slate-600 dark:bg-slate-900/40 dark:text-slate-400">
                      {sePuedeSoltar ? `Soltá acá: pasa a ${c.titulo}` : "Nada por acá."}
                    </p>
                  ) : (
                    <ul className="space-y-2">
                      {lista.map((solicitud, i) => (
                        <TarjetaPedido
                          key={solicitud.id}
                          solicitud={solicitud}
                          usuarioId={user?.id ?? null}
                          orden={i}
                          arrastrandose={arrastrada === solicitud.id}
                          puedeMover={puedeGestionar}
                          ocupado={actualizando === solicitud.id}
                          onAbrir={() => setSeleccionada(solicitud)}
                          onMover={(estado) => void actualizar(solicitud, { estado })}
                          onDragStart={(event) => {
                            if (!puedeGestionar) { event.preventDefault(); return; }
                            setArrastrada(solicitud.id);
                            event.dataTransfer.setData("text/plain", String(solicitud.id));
                            event.dataTransfer.effectAllowed = "move";
                          }}
                          onDragEnd={() => { setArrastrada(null); setEncima(null); }}
                        />
                      ))}
                    </ul>
                  )}
                </section>
              );
            })}
          </div>
        </>
      )}

      {!cargando && !error && solicitudes.length === 0 && (
        <div className="mt-4 rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center dark:border-slate-700 dark:bg-slate-900">
          <p className="text-sm font-medium text-slate-700 dark:text-slate-200">Todavía no hay pedidos de Packaging.</p>
          {puedeCrear && puedeVerPedido && (
            <Link href="/packaging/pedido" className={claseDeBoton("primario", "mt-4 rounded-lg")}>
              <PackagePlus className="h-4 w-4" aria-hidden /> Crear el primero
            </Link>
          )}
        </div>
      )}

      {seleccionada && (
        <FichaPedido
          solicitud={seleccionada}
          usuarioId={user?.id ?? null}
          puedeGestionar={puedeGestionar}
          usuarios={usuarios}
          ocupado={actualizando === seleccionada.id}
          onCerrar={cerrarFicha}
          onMover={(estado) => void actualizar(seleccionada, { estado })}
          onAsignar={(id) => void actualizar(seleccionada, { asignado_a_id: id })}
          onGuardar={guardar}
        />
      )}
    </div>
  );
}
