"use client";

import { Fragment, useState, type DragEvent } from "react";
import {
  AREAS_PACKAGING, COLUMNAS_PACKAGING, columnaPackaging, grillaDelTablero,
  type PackagingEstado, type SolicitudPackaging, type UsuarioAsignablePackaging,
} from "@/lib/packaging";
import { TarjetaPedido } from "@/components/packaging/TarjetaPedido";

const GRILLA = grillaDelTablero();

function areaDe(estado: PackagingEstado) {
  return AREAS_PACKAGING.find((a) => a.etapas.includes(estado)) ?? AREAS_PACKAGING[0];
}

const CONTADOR = "rounded-full bg-white px-2 py-0.5 text-xs font-bold tabular-nums text-slate-700 ring-1 ring-slate-300 dark:bg-slate-800 dark:text-slate-200 dark:ring-slate-700";

/**
 * Las columnas del tablero de Packaging, como el boceto de Mia (Escritorio/Mia,
 * 08/12/2026): arriba el área y debajo sus etapas, como celdas combinadas de
 * una planilla. Piso 13 va arriba de Diseño y Legales; Comercial, arriba de
 * Pendiente de validación y A proveedor; Mia, Ings y Finalizados (más ancha)
 * ocupan las dos filas del encabezado. Cada área es una caja de su color y
 * sus dos etapas se separan con una raya. En el teléfono se ve una etapa por
 * vez. Las tarjetas, la ficha y el arrastrar son los de siempre; cada
 * tarjeta tiene su menú (clic derecho, mantener apretado o «⋯»).
 */
export function TableroPorAreas({
  porEstado, usuarioId, puedeGestionar, usuarios, actualizando, onAbrir, onMover, onAsignar, onBorrar,
}: {
  porEstado: Record<PackagingEstado, SolicitudPackaging[]>;
  usuarioId: number | null;
  puedeGestionar: boolean;
  usuarios: UsuarioAsignablePackaging[];
  actualizando: number | null;
  onAbrir: (solicitud: SolicitudPackaging) => void;
  onMover: (solicitud: SolicitudPackaging, estado: PackagingEstado) => void;
  onAsignar: (solicitud: SolicitudPackaging, id: number | null) => void;
  onBorrar: (solicitud: SolicitudPackaging) => void;
}) {
  const [arrastrada, setArrastrada] = useState<number | null>(null);
  const [encima, setEncima] = useState<PackagingEstado | null>(null);
  const [etapaMovil, setEtapaMovil] = useState<PackagingEstado | null>(null);

  const todas = COLUMNAS_PACKAGING.flatMap((c) => porEstado[c.estado]);
  const arrastrando = arrastrada != null ? todas.find((s) => s.id === arrastrada) ?? null : null;
  const sePuedeSoltar = (estado: PackagingEstado) => puedeGestionar && !!arrastrando && arrastrando.estado !== estado;

  /** Lo que hace falta para soltar una tarjeta en una etapa (su encabezado o su lista). */
  function destino(estado: PackagingEstado) {
    return {
      onDragOver: (event: DragEvent<HTMLElement>) => {
        if (!sePuedeSoltar(estado)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        if (encima !== estado) setEncima(estado);
      },
      onDragLeave: (event: DragEvent<HTMLElement>) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setEncima((e) => (e === estado ? null : e));
      },
      onDrop: (event: DragEvent<HTMLElement>) => {
        event.preventDefault();
        const id = arrastrada ?? Number(event.dataTransfer.getData("text/plain"));
        const solicitud = todas.find((item) => item.id === id);
        setArrastrada(null);
        setEncima(null);
        if (solicitud && solicitud.estado !== estado) onMover(solicitud, estado);
      },
    };
  }

  function lista(estado: PackagingEstado) {
    const c = columnaPackaging(estado);
    const items = porEstado[estado];
    if (items.length === 0) {
      return (
        <p className="rounded-xl border border-dashed border-slate-400 bg-white/60 px-3 py-6 text-center text-sm text-slate-600 dark:border-slate-600 dark:bg-slate-900/40 dark:text-slate-400">
          {sePuedeSoltar(estado) ? `Soltá acá: pasa a ${c.titulo}` : "Nada por acá."}
        </p>
      );
    }
    return (
      <ul className="space-y-2">
        {items.map((solicitud, i) => (
          <TarjetaPedido
            key={solicitud.id}
            solicitud={solicitud}
            usuarioId={usuarioId}
            orden={i}
            arrastrandose={arrastrada === solicitud.id}
            puedeGestionar={puedeGestionar}
            usuarios={usuarios}
            ocupado={actualizando === solicitud.id}
            onAbrir={() => onAbrir(solicitud)}
            onMover={(nuevo) => onMover(solicitud, nuevo)}
            onAsignar={(id) => onAsignar(solicitud, id)}
            onBorrar={() => onBorrar(solicitud)}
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
    );
  }

  /** El borde de la lista mientras se arrastra: punteado, y del color del área si está encima. */
  function marcaDeDestino(estado: PackagingEstado) {
    if (!sePuedeSoltar(estado)) return "";
    return encima === estado
      ? `ring-2 ring-inset ${columnaPackaging(estado).destino}`
      : "outline-dashed outline-2 -outline-offset-4 outline-slate-400 dark:outline-slate-500";
  }

  // En el teléfono se ve una etapa: la elegida o la primera que tiene algo.
  const etapaVisible: PackagingEstado = etapaMovil
    ?? COLUMNAS_PACKAGING.find((c) => porEstado[c.estado].length > 0)?.estado
    ?? "diseno";
  const visible = columnaPackaging(etapaVisible);
  const areaVisible = areaDe(etapaVisible);

  return (
    <>
      {/* Teléfono: no entran siete columnas, se elige cuál ver. */}
      <div className="md:hidden">
        <div className="segmentado mb-3 overflow-x-auto" role="tablist" aria-label="Etapa del tablero">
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
        <section
          aria-labelledby="pk-movil-titulo"
          className={`rounded-2xl border border-t-4 border-slate-300 p-2 shadow-card dark:border-slate-700 ${visible.fondo} ${visible.borde}`}
        >
          <h2 id="pk-movil-titulo" className="mb-2 flex items-center gap-2 border-b border-slate-300 px-1.5 pb-2 pt-1 dark:border-slate-700">
            <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${visible.color}`} aria-hidden />
            <span className="min-w-0 text-sm font-bold leading-tight text-slate-900 dark:text-slate-100">
              {areaVisible.etapas.length > 1 ? `${areaVisible.nombre} · ${visible.titulo}` : visible.titulo}
            </span>
            <span className={`ml-auto ${CONTADOR}`}>{porEstado[etapaVisible].length}</span>
          </h2>
          {lista(etapaVisible)}
        </section>
      </div>

      {/* Notebook: las cinco áreas con sus etapas. Si no entra, se desliza de costado. */}
      <div className="hidden overflow-x-auto rounded-3xl md:block">
        <div className="bg-slate-200/70 p-3 dark:bg-slate-800/50" style={{ minWidth: `${GRILLA.minimoRem + 1.5}rem` }}>
          <div className="grid" style={{ gridTemplateColumns: GRILLA.columnas, gridTemplateRows: "auto auto 1fr" }}>
            {GRILLA.areas.map((area) => {
              const c = columnaPackaging(area.etapas[0]);
              const total = area.etapas.reduce((n, e) => n + porEstado[e].length, 0);
              const columnas = `${area.desde} / span ${area.ocupa}`;
              const sola = area.ocupa === 1;
              return (
                <Fragment key={area.nombre}>
                  {/* La caja del área, de arriba abajo, detrás de su encabezado y sus etapas. */}
                  <div
                    aria-hidden
                    className={`rounded-2xl border border-t-4 border-slate-300 shadow-card dark:border-slate-700 ${c.fondo} ${c.borde}`}
                    style={{ gridColumn: columnas, gridRow: "1 / 4" }}
                  />
                  <div
                    className={`relative flex items-center justify-center gap-2 px-3 pb-2 pt-3 ${sola ? "border-b border-slate-300 dark:border-slate-700" : ""}`}
                    style={{ gridColumn: columnas, gridRow: sola ? "1 / 3" : "1" }}
                    {...(sola ? destino(area.etapas[0]) : {})}
                  >
                    <h2 id={sola ? `pk-col-${area.etapas[0]}` : undefined} className="text-base font-bold leading-tight text-slate-900 dark:text-slate-100">
                      {area.nombre}
                    </h2>
                    <span className={CONTADOR} aria-label={`${total} pedidos en ${area.nombre}`}>{total}</span>
                  </div>
                </Fragment>
              );
            })}

            {COLUMNAS_PACKAGING.map((c) => {
              const area = areaDe(c.estado);
              const enGrupo = area.etapas.length > 1;
              // La raya entre las dos etapas de un área, como en el boceto.
              const conRaya = enGrupo && area.etapas.indexOf(c.estado) > 0;
              const raya = "before:absolute before:left-0 before:top-0 before:border-l-2 before:border-dashed before:border-slate-300 dark:before:border-slate-600";
              const rayaEncabezado = conRaya ? `${raya} before:bottom-0` : "";
              const rayaLista = conRaya ? `${raya} before:bottom-3` : "";
              const columna = `${GRILLA.etapas[c.estado]}`;
              return (
                <Fragment key={c.estado}>
                  {enGrupo && (
                    <div
                      className={`relative flex items-center justify-center gap-2 border-b border-slate-300 px-2 py-2 dark:border-slate-700 ${rayaEncabezado}`}
                      style={{ gridColumn: columna, gridRow: "2" }}
                      {...destino(c.estado)}
                    >
                      <h3 id={`pk-col-${c.estado}`} className="text-center text-sm font-semibold leading-tight text-slate-800 dark:text-slate-200">
                        {c.titulo}
                      </h3>
                      <span className={CONTADOR}>{porEstado[c.estado].length}</span>
                    </div>
                  )}
                  <section
                    aria-labelledby={`pk-col-${c.estado}`}
                    className={`relative min-h-[14rem] rounded-xl p-2 transition-shadow ${rayaLista} ${marcaDeDestino(c.estado)}`}
                    style={{ gridColumn: columna, gridRow: "3" }}
                    {...destino(c.estado)}
                  >
                    {lista(c.estado)}
                  </section>
                </Fragment>
              );
            })}
          </div>
        </div>
      </div>
    </>
  );
}
