"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Layers, Lock, PackagePlus } from "lucide-react";
import { toast } from "sonner";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { packagingApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { preguntar } from "@/store/preguntas";
import {
  COLUMNAS_PACKAGING, pedidoDelLink, preguntaParaBorrar, type PackagingEstado, type SolicitudPackaging,
  type SolicitudPackagingInput, type UsuarioAsignablePackaging,
} from "@/lib/packaging";
import { TableroPorAreas } from "@/components/packaging/TableroPorAreas";
import { FichaPedido } from "@/components/packaging/FichaPedido";
import { claseDeBoton } from "@/components/calendario/entregas/ui";

/** Cada cuántos segundos pregunta si cambió algo (en vivo, como el de las agencias). */
const SEGUNDOS_ENTRE_CAMBIOS = 6;

/**
 * El tablero de Packaging (06/12/2026). Ivan: «el diseño debe ser igual al
 * trello que ya tenemos (…) los tableros que hicimos en la sección de
 * tableros»: las mismas tarjetas (TarjetaPedido) y la misma ficha
 * (FichaPedido) que las agencias. Las columnas, agrupadas por área como en el
 * boceto de Mia (08/12/2026, TableroPorAreas). Se arrastra de una etapa a
 * otra o se usa «Mover a…», y se actualiza solo, sin botón.
 *
 * 29/12/2026 (Ivan): cada pedido tiene su menú (clic derecho, mantener
 * apretado o «⋯»): abrir, mover, asignar, copiar el link y borrar. El link
 * («?pedido=12») abre la ficha de ese pedido al entrar.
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
  const leyendo = useRef(false);
  const generacionLocal = useRef(0);
  const mutacionesPendientes = useRef(0);
  // El pedido que pide abrir el link («Copiar link del pedido»): se abre con la primera carga.
  const pedidoPorAbrir = useRef<number | null>(null);

  const traer = useCallback(async () => {
    if (leyendo.current || mutacionesPendientes.current > 0) return;
    leyendo.current = true;
    const generacion = generacionLocal.current;
    try {
      const { data } = await packagingApi.solicitudes();
      if (generacion !== generacionLocal.current || mutacionesPendientes.current > 0) return;
      setSolicitudes(data);
      const delLink = pedidoPorAbrir.current;
      if (delLink != null) {
        pedidoPorAbrir.current = null;
        const pedido = data.find((item) => item.id === delLink);
        if (pedido) setSeleccionada(pedido);
        else toast.error("Ese pedido ya no está en el tablero: puede que lo hayan borrado.");
        // Que la dirección quede la del tablero: al recargar no se vuelve a abrir.
        const url = new URL(window.location.href);
        url.searchParams.delete("pedido");
        window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
      } else {
        setSeleccionada((actual) => actual ? data.find((item) => item.id === actual.id) ?? actual : actual);
      }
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
    pedidoPorAbrir.current = pedidoDelLink(window.location.search);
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

  /** Borrar un pedido (desde su menú): antes pregunta, diciendo qué se va con él. */
  const borrar = useCallback(async (solicitud: SolicitudPackaging) => {
    if (!puedeGestionar) return;
    const pregunta = preguntaParaBorrar(solicitud);
    if (!(await preguntar({ ...pregunta, si: "Borrar el pedido", no: "Volver", peligro: true }))) return;
    generacionLocal.current += 1;
    mutacionesPendientes.current += 1;
    setActualizando(solicitud.id);
    const sacarlo = () => {
      setSolicitudes((actuales) => actuales.filter((item) => item.id !== solicitud.id));
      setSeleccionada((actual) => actual?.id === solicitud.id ? null : actual);
    };
    try {
      await packagingApi.borrar(solicitud.id);
      sacarlo();
      toast.success("Listo: se borró el pedido con sus archivos y sus comentarios.");
    } catch (e) {
      if ((e as { response?: { status?: number } })?.response?.status === 404) {
        // Otra persona lo borró antes: ya no está.
        sacarlo();
        toast.success("Ese pedido ya estaba borrado.");
      } else {
        toast.error(extractErrorDetail(e, "No se pudo borrar el pedido."));
      }
    } finally {
      mutacionesPendientes.current = Math.max(0, mutacionesPendientes.current - 1);
      setActualizando(null);
    }
  }, [puedeGestionar]);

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
            <span className="hidden md:inline"> Con clic derecho en un pedido (o «⋯») tenés más opciones.</span>
            <span className="md:hidden"> Mantené apretado un pedido (o tocá «⋯») para ver más opciones.</span>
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
        <TableroPorAreas
          porEstado={porEstado}
          usuarioId={user?.id ?? null}
          puedeGestionar={puedeGestionar}
          usuarios={usuarios}
          actualizando={actualizando}
          onAbrir={setSeleccionada}
          onMover={(solicitud, estado) => void actualizar(solicitud, { estado })}
          onAsignar={(solicitud, id) => void actualizar(solicitud, { asignado_a_id: id })}
          onBorrar={(solicitud) => void borrar(solicitud)}
        />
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
          key={seleccionada.id}
          solicitud={seleccionada}
          usuarioId={user?.id ?? null}
          puedeGestionar={puedeGestionar}
          usuarios={usuarios}
          ocupado={actualizando === seleccionada.id}
          onCerrar={cerrarFicha}
          onMover={(estado) => void actualizar(seleccionada, { estado })}
          onAsignar={(id) => void actualizar(seleccionada, { asignado_a_id: id })}
          onGuardar={guardar}
          onCambioEntregas={() => void traer()}
        />
      )}
    </div>
  );
}
