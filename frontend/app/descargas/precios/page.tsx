"use client";
// «Descargar todo»: los precios de la competencia de la semana (02/12/2026).
//
// Ivan: «tener un botón que diga descargar todo y que eso de manera online ya
// convierta todas las partes en Excels únicos y permita su descarga», y que el
// Excel unido no pase por el Storage: que viva en el navegador y desaparezca
// al recargar la página.
//
// Es PÚBLICA: quien recibe los precios en pricing puede no tener usuario. Por eso está fuera
// de (dashboard), que es donde se pide entrar (su layout pregunta /auth/me), y
// de (auth). Lo que la cuida es el link: «m» es el link firmado del manifiesto
// de la semana (backend/scripts/subir_precios.py, vence a los 7 días) y solo
// se acepta del Storage de la plataforma, igual que cada parte que trae.
//
// Todo pasa en este navegador: las partes se bajan directo del Storage, se
// unen en memoria (lib/precios/unir.ts) y el Excel se entrega como Blob. No
// se guarda nada en ningún lado y, al recargar, no queda nada.
//
// Lo bajado y lo armado quedan mientras la pestaña esté abierta
// (lib/precios/descarga.ts): cada «Descargar todo» baja ~160 MB del Storage
// del proyecto de producción, que en el plan gratis tiene un tope de 5 GB de
// transferencia por mes compartido con la base. Así, «guardalo desde acá», una
// cadena después de «todo» y el reintento después de un corte o de Cancelar
// no vuelven a bajar lo que ya está.
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertTriangle, BarChart3, CheckCircle2, Clock, Download, FileSpreadsheet, Link2Off, Loader2, X } from "lucide-react";
import { Descargas, PEDILE_LOS_NUEVOS, explicar, leerLaSemana, type Listo, type Semana } from "@/lib/precios/descarga";
import type { CadenaDeLaSemana } from "@/lib/precios/unir";

const ZONA = "America/Montevideo";
const MB = 1024 * 1024;

/** «2026-12-07» → «lunes 7 de diciembre». */
function diaLargo(fecha: string): string {
  return new Intl.DateTimeFormat("es-UY", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" })
    .format(new Date(`${fecha}T12:00:00Z`)).replace(",", "");
}

/** Un momento en hora de Uruguay: «lunes 14 de diciembre a las 4:12». */
function momentoLargo(d: Date): string {
  const dia = new Intl.DateTimeFormat("es-UY", { weekday: "long", day: "numeric", month: "long", timeZone: ZONA })
    .format(d).replace(",", "");
  const partes = new Intl.DateTimeFormat("es-UY", { hour: "numeric", minute: "2-digit", hourCycle: "h23", timeZone: ZONA })
    .formatToParts(d);
  const parte = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? "0";
  return `${dia} a las ${Number(parte("hour"))}:${parte("minute").padStart(2, "0")}`;
}

const miles = (n: number) => n.toLocaleString("es-UY");
const megas = (bytes: number) => Math.max(1, Math.round(bytes / MB));

// ---------------------------------------------------------------------------
// Lo que muestra la página (lo que pasa por abajo está en lib/precios/descarga.ts)
// ---------------------------------------------------------------------------

type Trabajo =
  | { tipo: "nada" }
  | { tipo: "trabajando"; texto: string; hechos: number; total: number }
  | { tipo: "hecho"; nombre: string; bytes: number; url: string }
  | { tipo: "error"; mensaje: string };

function DescargarPrecios() {
  const m = useSearchParams().get("m");
  const [semana, setSemana] = useState<Semana>({ tipo: "leyendo" });
  const [trabajo, setTrabajo] = useState<Trabajo>({ tipo: "nada" });
  const control = useRef<AbortController | null>(null);
  /** Lo bajado y lo armado de esta semana: queda mientras la pestaña esté abierta. */
  const descargas = useRef<Descargas | null>(null);
  /** El link (blob:) del último archivo entregado: queda hasta el próximo, o hasta salir de la página. */
  const entregado = useRef<string | null>(null);

  useEffect(() => {
    const c = new AbortController();
    descargas.current = null;
    leerLaSemana(m, c.signal).then((s) => {
      if (c.signal.aborted) return;
      descargas.current = s.tipo === "lista" ? new Descargas(s.manifiesto) : null;
      setSemana(s);
    });
    return () => c.abort();
  }, [m]);

  /** El link del archivo entregado se suelta (lo armado sigue en la pestaña). */
  const soltar = useCallback(() => {
    if (entregado.current) URL.revokeObjectURL(entregado.current);
    entregado.current = null;
  }, []);

  // Al salir de la página no queda nada: se corta lo que esté bajando y se suelta lo entregado.
  useEffect(() => () => { control.current?.abort(); soltar(); }, [soltar]);

  const entregar = useCallback(({ blob, nombre }: Listo) => {
    soltar();
    const url = URL.createObjectURL(blob);
    entregado.current = url;
    const a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    // El link no vence: si la descarga no arrancó sola, «guardalo desde acá» sirve mientras la pestaña esté abierta.
    setTrabajo({ tipo: "hecho", nombre, bytes: blob.size, url });
  }, [soltar]);

  const descargar = useCallback(async (cuales: CadenaDeLaSemana[], todo: boolean) => {
    const d = descargas.current;
    if (!d) return;
    soltar();
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    let ultimo = { texto: "", cuando: 0 };
    try {
      const listo = await d.descargar(cuales, todo, c.signal, (a) => {
        // Se redibuja cuando cambia el texto o cada décima de segundo, no con cada pedacito que llega.
        const ahora = performance.now();
        if (c.signal.aborted || (a.texto === ultimo.texto && ahora - ultimo.cuando < 100)) return;
        ultimo = { texto: a.texto, cuando: ahora };
        setTrabajo({ tipo: "trabajando", ...a });
      });
      if (!c.signal.aborted) entregar(listo); // si canceló justo al final, no se entrega
    } catch (e) {
      if (c.signal.aborted) return;
      setTrabajo({ tipo: "error", mensaje: explicar(e, d.manifiesto.vence, d.queda()) });
    } finally {
      if (control.current === c) control.current = null;
    }
  }, [entregar, soltar]);

  const cancelar = () => {
    control.current?.abort();
    control.current = null;
    setTrabajo({ tipo: "nada" });
  };

  if (semana.tipo === "leyendo") {
    return (
      <p role="status" className="flex items-center gap-2 text-sm text-slate-500 dark:text-slate-400">
        <Loader2 size={16} className="animate-spin" /> Buscando los precios de esta semana…
      </p>
    );
  }
  if (semana.tipo !== "lista") {
    // «Vencieron», solo si la fecha ya pasó (lo decide leerLaSemana).
    const aviso =
      semana.tipo === "no-sirve"
        ? { Icono: Link2Off, titulo: "Este link no sirve",
          texto: "Abrí el link del mail de Valentina tal cual, sin cortarlo. Si sigue sin andar, pedile uno nuevo respondiendo su mail." }
        : semana.tipo === "vencida"
          ? { Icono: Clock, titulo: "Estos links ya vencieron",
            texto: `Funcionaban hasta el ${momentoLargo(semana.vence)}: duran 7 días. ${PEDILE_LOS_NUEVOS}` }
          : semana.tipo === "ya-no-esta"
            ? { Icono: Clock, titulo: "Estos precios ya no están",
              texto: `Cada lunes se cambian por los de la semana nueva. ${PEDILE_LOS_NUEVOS}` }
            : { Icono: AlertTriangle, titulo: "No se pudo abrir", texto: semana.mensaje };
    return (
      <div className="card p-6">
        <aviso.Icono size={22} className="text-slate-400" />
        <h1 className="mt-3 text-xl font-bold text-slate-900 dark:text-slate-100">{aviso.titulo}</h1>
        <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{aviso.texto}</p>
      </div>
    );
  }

  const { manifiesto } = semana;
  const ocupado = trabajo.tipo === "trabajando";
  const pesoTotal = manifiesto.cadenas.reduce((n, c) => n + c.mb * MB, 0);
  const filasTotal = manifiesto.cadenas.reduce((n, c) => n + c.filas, 0);
  const porciento = trabajo.tipo === "trabajando" && trabajo.total > 0 ? Math.min(99, Math.floor((trabajo.hechos / trabajo.total) * 100)) : 0;

  return (
    <>
      <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100">Precios de la competencia</h1>
      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
        Precios del {diaLargo(manifiesto.fecha)} · {manifiesto.cadenas.length} cadenas · {miles(filasTotal)} filas, una por producto y sucursal
      </p>

      <section className="card mt-6 p-5 sm:p-6">
        <button type="button" onClick={() => descargar(manifiesto.cadenas, true)} disabled={ocupado}
          className="btn-primary w-full py-3.5 text-base">
          <Download size={18} /> Descargar todo
        </button>
        <p className="mt-2 text-center text-xs text-slate-500 dark:text-slate-400">
          Un .zip con un Excel por cadena · ~{megas(pesoTotal)} MB
        </p>

        {trabajo.tipo === "trabajando" && (
          <div className="mt-5" role="status" aria-live="polite">
            <div className="flex items-center justify-between gap-3">
              <p className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-200">
                <Loader2 size={16} className="shrink-0 animate-spin text-brand-500" /> {trabajo.texto}
              </p>
              <button type="button" onClick={cancelar} className="btn-ghost shrink-0 text-xs">
                <X size={14} /> Cancelar
              </button>
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
              role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={porciento} aria-label="Avance">
              <div className="h-full rounded-full bg-brand-500 transition-[width] duration-200" style={{ width: `${porciento}%` }} />
            </div>
            <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
              {/* Sin nada que bajar (ya estaba en la pestaña), no hay MB que contar. */}
              {trabajo.total > 0 && `${megas(trabajo.hechos)} de ~${megas(trabajo.total)} MB. `}No cierres esta pestaña hasta que termine.
            </p>
          </div>
        )}
        {trabajo.tipo === "hecho" && (
          <div role="status" className="mt-5 flex gap-3 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-200">
            <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <div>
              <p className="font-semibold">Listo: «{trabajo.nombre}» ({megas(trabajo.bytes)} MB)</p>
              <p className="mt-0.5">
                Se está guardando en tus descargas. Si no arrancó,{" "}
                <a href={trabajo.url} download={trabajo.nombre} className="font-semibold underline">guardalo desde acá</a>.
              </p>
            </div>
          </div>
        )}
        {trabajo.tipo === "error" && (
          <div role="alert" className="mt-5 flex gap-3 rounded-xl bg-red-50 p-4 text-sm text-red-800 dark:bg-red-900/30 dark:text-red-200">
            <AlertTriangle size={18} className="mt-0.5 shrink-0" />
            <p>{trabajo.mensaje}</p>
          </div>
        )}
      </section>

      <div className="mt-4 flex gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-900/20 dark:text-amber-200">
        <AlertTriangle size={18} className="mt-0.5 shrink-0" />
        <p>
          <strong>Es pesado: ~{megas(pesoTotal)} MB.</strong> Conviene una computadora con buena conexión. Todo se arma
          acá, en tu navegador: no se guarda nada en ningún lado y, si recargás la página, se borra. Bajalo una vez y
          compartí el archivo, no el link: cada descarga completa gasta esos ~{megas(pesoTotal)} MB de un tope de 5 GB
          por mes que la plataforma comparte con su base.
        </p>
      </div>
      <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
        <Clock size={14} className="shrink-0" /> Los links funcionan hasta el {momentoLargo(manifiesto.vence)}.
      </p>

      <h2 className="mt-8 text-sm font-semibold text-slate-700 dark:text-slate-200">O una cadena sola</h2>
      <ul className="card mt-2 divide-y divide-slate-100 dark:divide-slate-800">
        {manifiesto.cadenas.map((c) => {
          const sucursales = c.partes.reduce((n, p) => n + p.sucursales.length, 0);
          return (
            <li key={c.cadena} className="flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="min-w-0">
                <p className="font-semibold text-slate-900 dark:text-slate-100">{c.cadena}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {miles(sucursales)} {sucursales === 1 ? "sucursal" : "sucursales"} · {miles(c.filas)} filas · ~{megas(c.mb * MB)} MB
                  {c.partes.length > 1 && ` · ${c.partes.length} hojas de precios`}
                </p>
              </div>
              <button type="button" onClick={() => descargar([c], false)} disabled={ocupado} className="btn-secondary">
                <FileSpreadsheet size={16} /> Descargar {c.cadena}
              </button>
            </li>
          );
        })}
      </ul>
      <p className="mt-3 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
        Excel no admite más de 1.048.576 filas por hoja: las cadenas grandes vienen en varias hojas («Precios 1»,
        «Precios 2»…) y la hoja «Sucursales» dice en cuál está cada sucursal.
        {manifiesto.faltan.length > 0 && ` Esta semana no llegaron: ${manifiesto.faltan.join(", ")}.`}
      </p>
    </>
  );
}

export default function DescargarPreciosPage() {
  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10 dark:bg-slate-950 sm:py-16">
      <div className="mx-auto w-full max-w-2xl animate-fade-in">
        <div className="mb-8 flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-brand-500">
            <BarChart3 size={16} className="text-white" />
          </div>
          <span className="font-bold text-slate-800 dark:text-slate-100">Core Tienda</span>
        </div>
        <Suspense fallback={null}>
          <DescargarPrecios />
        </Suspense>
      </div>
    </main>
  );
}
