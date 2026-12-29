"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { ListChecks, Lock } from "lucide-react";
import { toast } from "sonner";
import { calendarioApi, entregasApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { Tarjeta } from "@/lib/calendario/entregas";
import { useVistaEntregas } from "@/store/entregas";
import { useCatalogoDeTipos } from "@/store/tiposDeTarea";
import { usePermissionGuard } from "@/hooks/usePermissionGuard";
import { hoyIso } from "@/lib/calendario/fechas";
import {
  armarMisTareas, avisosDeFalla, contarPendientes, pendientesPorMundo, resumenEnPartes, textoDelVacio, vacioQueSeMuestra,
  type TareaDeMisTareas,
} from "@/lib/calendario/mis-tareas";
import { PERMISOS_CALENDARIO } from "@/lib/calendario/permisos";
import type { EstadoTarea } from "@/lib/calendario/tipos";
import { mundoEfectivo, mundosDe, useMundoElegido } from "@/lib/mundos";
import { Aviso, Boton, LINEA, RECUADRO, TEXTO, TEXTO_SUAVE } from "@/components/calendario/entregas/ui";
import { COLUMNAS_DE_MIS_TAREAS } from "@/components/calendario/mis-tareas/Fila";
import { Lista } from "@/components/calendario/mis-tareas/Lista";
import { useAtrasCierraLaTarjeta } from "@/components/calendario/mis-tareas/useAtrasCierraLaTarjeta";

/**
 * Mis tareas: lo que la persona tiene asignado en el mundo en el que está.
 * Si tiene pendientes en otro mundo se le avisa, con el link para pasar: no
 * se mezclan, pero tampoco se le esconden.
 *
 * Es la otra mitad del pedido de Ivan (12/11/2026): quien lidera asigna las
 * tareas en la ficha de cada acción, y cada uno necesita "poder ver qué tarea
 * es la que tiene asignada" sin recorrer el calendario acción por acción.
 *
 * Desde el 02/12/2026 (Ivan: «toda esta vista no aprovecha el tamaño total de
 * la pantalla y además el diseño está super IA»): a todo el ancho, una fila
 * por tarea y agrupada por a quién le toca (lib/calendario/mis-tareas.ts),
 * con las piezas del mismo sistema que la tarjeta (entregas/ui.tsx). La lista
 * la pintan components/calendario/mis-tareas/Lista.tsx y Fila.tsx.
 */

/** Lo que tarda una tarea recién tildada en irse a "Hechas": lo justo para ver el tilde. */
const MS_DE_SALIDA = 700;

function Esqueleto() {
  return (
    <div className="animate-fade-in" role="status" aria-label="Cargando tus tareas…">
      <div className="mb-4 space-y-2">
        <div className="skeleton h-7 w-40 rounded" />
        <div className="skeleton h-4 w-72 rounded" />
      </div>
      <div className={RECUADRO}>
        <div className={`h-10 border-b bg-slate-100 dark:bg-slate-800 ${LINEA}`} />
        {[0, 1, 2].map((i) => (
          <div key={i} className={`grid min-h-[56px] items-start gap-x-3 border-b px-4 py-3 last:border-b-0 ${LINEA} ${COLUMNAS_DE_MIS_TAREAS}`}>
            <div className="skeleton h-5 w-5 rounded-sm" />
            <div className="space-y-2">
              <div className="skeleton h-4 w-2/3 rounded" />
              <div className="skeleton h-3 w-1/3 rounded" />
            </div>
            <div className="skeleton hidden h-4 w-3/4 rounded 2xl:block" />
            <div className="skeleton hidden h-4 w-3/4 rounded xl:block" />
            <div className="skeleton hidden h-4 w-1/2 rounded xl:block" />
            <div className="skeleton ml-auto h-4 w-12 rounded" />
          </div>
        ))}
      </div>
      <span className="sr-only">Cargando tus tareas…</span>
    </div>
  );
}

function VacioDeMisTareas({ titulo, bajada }: { titulo: string; bajada: string }) {
  return (
    <div className="card mb-4 flex flex-col items-center gap-2 px-6 py-10 text-center">
      <ListChecks className="h-8 w-8 text-slate-300 dark:text-slate-600" aria-hidden />
      <p className={`text-base font-semibold ${TEXTO}`}>{titulo}</p>
      <p className={`max-w-md text-sm ${TEXTO_SUAVE}`}>{bajada}</p>
    </div>
  );
}

export default function MisTareasPage() {
  const { allowed, checked, user } = usePermissionGuard({ permission: PERMISOS_CALENDARIO.verMisTareas });
  const [tareas, setTareas] = useState<TareaDeMisTareas[] | null>(null);
  const [verHechas, setVerHechas] = useState(false);
  // Las recién tildadas se quedan un instante en su lugar, con el tilde, antes de irse a "Hechas".
  const [saliendo, setSaliendo] = useState<Set<string>>(() => new Set());
  const relojes = useRef(new Map<string, number>());
  const elegido = useMundoElegido(s => s.elegido);
  const elegir = useMundoElegido(s => s.elegir);
  const mundo = mundoEfectivo(user, elegido);
  const abrir = useVistaEntregas(s => s.abrir);
  useAtrasCierraLaTarjeta();
  const { tipos } = useCatalogoDeTipos();
  // Las entregas: lo que espera MI decisión y lo que me devolvieron con cambios.
  const [entregas, setEntregas] = useState<{ paraRevisar: Tarjeta[]; conCambios: Tarjeta[] }>({ paraRevisar: [], conCambios: [] });
  const cambiosEnEntregas = useVistaEntregas(s => s.cambios);
  // Lo que no se pudo traer queda avisado arriba, fijo, hasta que ande: un
  // cartel que se va solo no alcanza, y sin esto la pantalla decía «Estás al día».
  const [falloTareas, setFalloTareas] = useState(false);
  const [falloEntregas, setFalloEntregas] = useState(false);
  const [cargando, setCargando] = useState(false);

  const cargar = useCallback(async () => {
    setCargando(true);
    try {
      try {
        const { data } = await calendarioApi.misTareas();
        setTareas(data as TareaDeMisTareas[]);
        setFalloTareas(false);
      } catch {
        // Si ya había tareas se dejan las de antes; si no, la lista vacía para salir del esqueleto.
        setTareas(prev => prev ?? []);
        setFalloTareas(true);
      }
      try {
        const { data } = await entregasApi.misEntregas();
        setEntregas(data);
        setFalloEntregas(false);
      } catch {
        // La página igual sirve con las tareas, pero se avisa que faltan las piezas.
        setFalloEntregas(true);
      }
    } finally {
      setCargando(false);
    }
  }, []);

  // Se vuelve a traer después de entregar o decidir algo desde la vista de entregas.
  useEffect(() => { if (allowed) void cargar(); }, [allowed, cargar, cambiosEnEntregas]);

  useEffect(() => {
    const pendientes = relojes.current;
    return () => { pendientes.forEach(id => window.clearTimeout(id)); };
  }, []);

  async function cambiarEstado(t: TareaDeMisTareas, estado: EstadoTarea) {
    setTareas(prev => prev?.map(x => (x.id === t.id ? { ...x, estado } : x)) ?? null);
    try {
      await calendarioApi.cambiarTarea(t.id, { estado });
    } catch (e) {
      // Lo que dice el servidor, si lo dice (H-197): «Esta tarea ya no existe:
      // la borró otra persona.» explica; «No se pudo guardar» solo, no.
      toast.error(extractErrorDetail(e, "No se pudo guardar el cambio."));
      void cargar();
    }
  }

  /** El tilde: lo mismo que antes, más un momento para verlo y la opción de deshacer. */
  function tildar(t: TareaDeMisTareas) {
    const hecha = t.estado === "hecha";
    const antes = t.estado;
    void cambiarEstado(t, hecha ? "pendiente" : "hecha");
    if (hecha) return;
    setSaliendo(s => new Set(s).add(t.id));
    window.clearTimeout(relojes.current.get(t.id));
    relojes.current.set(t.id, window.setTimeout(() => {
      relojes.current.delete(t.id);
      setSaliendo(s => { const n = new Set(s); n.delete(t.id); return n; });
    }, MS_DE_SALIDA));
    toast.success(`Hecha: ${t.titulo}`, {
      action: { label: "Deshacer", onClick: () => void cambiarEstado({ ...t, estado: "hecha" }, antes) },
    });
  }

  if (checked && !allowed) {
    return (
      <div className="flex h-64 flex-col items-center justify-center gap-3">
        <Lock className="h-6 w-6 text-slate-500 dark:text-slate-400" aria-hidden />
        <p className={`text-sm ${TEXTO_SUAVE}`}>No tenés acceso al calendario.</p>
      </div>
    );
  }
  if (!allowed || tareas === null) return <Esqueleto />;

  const hoy = hoyIso();
  const grupos = armarMisTareas({
    tareas, paraRevisar: entregas.paraRevisar, conCambios: entregas.conCambios,
    usuarioId: user?.id ?? null, mundo: mundo?.clave ?? null, saliendo,
  });
  const { pendientes, vencidas, vencenHoy, estaSemana } = contarPendientes(grupos, hoy);
  const abiertas = grupos.teToca.length + grupos.esperando.length;
  // Lo pendiente en los otros mundos a los que entra, contado por mundo.
  const porMundo = pendientesPorMundo(tareas, entregas.paraRevisar, entregas.conCambios);
  const enOtros = mundosDe(user)
    .filter(m => m.clave !== mundo?.clave)
    .map(m => ({ mundo: m, pendientes: porMundo[m.clave] ?? 0 }))
    .filter(x => x.pendientes > 0);
  // Con una falla no va ninguna frase de vacío: no sabemos si de verdad no hay nada.
  const vacio = vacioQueSeMuestra({
    falloTareas, falloEntregas, cantidadDelMundo: abiertas + grupos.hechas.length, cantidadAbiertas: abiertas,
  });
  const avisos = avisosDeFalla({ falloTareas, falloEntregas });
  const resumen = resumenEnPartes({ falloTareas, falloEntregas, pendientes, vencidas, vencenHoy, estaSemana, nombreMundo: mundo?.nombre });
  const nombreDeTipo = (clave: string | null) => (clave && tipos?.find(t => t.clave === clave)?.nombre) || null;

  return (
    <div className="animate-fade-in pb-6">
      <header className="mb-4 flex flex-wrap items-end justify-between gap-x-8 gap-y-2">
        <div className="min-w-0">
          <h1 className={`text-2xl font-semibold leading-tight ${TEXTO}`}>Mis tareas</h1>
          <p className={`mt-1 text-sm ${TEXTO_SUAVE}`}>
            {resumen.map((p, i) => (
              <Fragment key={p.texto}>
                {i > 0 && <span aria-hidden> · </span>}
                <span className={p.vencida ? "font-semibold text-red-700 dark:text-red-400" : p.hoy ? "font-semibold text-amber-700 dark:text-amber-400" : ""}>{p.texto}</span>
              </Fragment>
            ))}
          </p>
        </div>
        {/* Un dato, no una alarma: sin caja de color. */}
        {enOtros.length > 0 && (
          <p className={`text-sm ${TEXTO_SUAVE}`}>
            También tenés pendientes en{" "}
            {enOtros.map(({ mundo: m, pendientes: n }, i) => (
              <Fragment key={m.clave}>
                {i > 0 && <span aria-hidden> · </span>}
                <button
                  type="button"
                  onClick={() => elegir(m.clave)}
                  title={`Pasar a ${m.nombre}`}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-sm font-semibold text-brand-700 underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-brand-300 md:min-h-0"
                >
                  <span aria-hidden className="h-2 w-2 shrink-0 rounded-[1px]" style={{ backgroundColor: m.color }} />
                  {m.nombre} ({n})
                </button>
              </Fragment>
            ))}
          </p>
        )}
      </header>

      {avisos.length > 0 && (
        <Aviso tono="atencion" role="alert" className="mb-4">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            {/* basis-56: sin un ancho mínimo el texto se apretaba al lado del botón. */}
            <div className={`min-w-0 grow basis-56 space-y-0.5 font-semibold ${TEXTO}`}>
              {avisos.map(aviso => <p key={aviso}>{aviso}</p>)}
            </div>
            <Boton onClick={() => void cargar()} cargando={cargando}>
              {cargando ? "Probando…" : "Probar de nuevo"}
            </Boton>
          </div>
        </Aviso>
      )}

      {/* Sin nada abierto, una tarjeta con un ícono y una frase (H-144: era una
          caja de punta cuadrada de borde a borde con una línea pegada a la
          izquierda), como los vacíos de Colocación. El renglón de arriba ya no
          lo repite. */}
      {vacio && <VacioDeMisTareas {...textoDelVacio(vacio, mundo?.nombre)} />}

      {/* Con una falla y nada para mostrar, solo el aviso: una caja vacía no dice nada. */}
      {abiertas + grupos.hechas.length > 0 && <Lista
        grupos={grupos}
        hoy={hoy}
        nombreDeTipo={nombreDeTipo}
        verHechas={verHechas}
        onVerHechas={setVerHechas}
        onTildar={tildar}
        onEstado={cambiarEstado}
        onAbrir={id => abrir(id, "ver")}
      />}
    </div>
  );
}
