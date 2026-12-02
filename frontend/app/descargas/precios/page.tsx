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
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AlertTriangle, BarChart3, CheckCircle2, Clock, Download, FileSpreadsheet, Link2Off, Loader2, X } from "lucide-react";
import {
  ManifiestoInvalido, TIPO_XLSX, armarExcel, crc32DePiezas, leerManifiesto, linkDelStorage, medida, venceElLink, zipDeTodo,
  type CadenaDeLaSemana, type ExcelListo, type Manifiesto, type ParteBajada,
} from "@/lib/precios/unir";

const ZONA = "America/Montevideo";
const MB = 1024 * 1024;
/** Después de entregar el archivo, cuánto queda en memoria por si la descarga no arrancó sola. */
const GUARDAR_HASTA_MS = 2 * 60 * 1000;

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
// Bajar del Storage
// ---------------------------------------------------------------------------

/** El Storage dijo que no: el link venció (o lo tocaron). */
class LinkVencido extends Error {}
/** El archivo ya no está: el lunes siguiente se borra la semana anterior. */
class YaNoEsta extends Error {}
class SinConexion extends Error {}

/** Un archivo del Storage, entero en memoria, avisando lo que va llegando. */
async function bajar(url: string, senal: AbortSignal, alAvanzar: (bytes: number) => void): Promise<Uint8Array<ArrayBuffer>> {
  let r: Response;
  try {
    // no-store: que no quede ni en la caché del navegador.
    r = await fetch(url, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: senal });
  } catch (e) {
    if (senal.aborted) throw e;
    throw new SinConexion();
  }
  if (r.status === 400 || r.status === 401 || r.status === 403) throw new LinkVencido();
  if (r.status === 404) throw new YaNoEsta();
  if (!r.ok || !r.body) throw new Error(`El Storage contestó ${r.status}`);
  const largo = Number(r.headers.get("content-length")) || 0;
  let datos = new Uint8Array(largo);
  let n = 0;
  const lector = r.body.getReader();
  try {
    for (;;) {
      const { done, value } = await lector.read();
      if (done) break;
      if (n + value.byteLength > datos.byteLength) {
        // Sin el largo (o llegó más de lo dicho): se agranda.
        const mayor = new Uint8Array(Math.max(datos.byteLength * 2, n + value.byteLength, MB));
        mayor.set(datos.subarray(0, n));
        datos = mayor;
      }
      datos.set(value, n);
      n += value.byteLength;
      alAvanzar(value.byteLength);
    }
  } catch (e) {
    if (senal.aborted) throw e;
    throw new SinConexion();
  }
  return n === datos.byteLength ? datos : datos.slice(0, n);
}

// ---------------------------------------------------------------------------
// Lo que muestra la página
// ---------------------------------------------------------------------------

type Semana =
  | { tipo: "leyendo" }
  | { tipo: "sin-link" }
  | { tipo: "vencida"; vence: Date | null }
  | { tipo: "error"; mensaje: string }
  | { tipo: "lista"; manifiesto: Manifiesto };

type Trabajo =
  | { tipo: "nada" }
  | { tipo: "trabajando"; texto: string; hechos: number; total: number }
  | { tipo: "hecho"; nombre: string; bytes: number; url: string | null }
  | { tipo: "error"; mensaje: string };

const PEDILE_LOS_NUEVOS = "Pedile los nuevos a Valentina respondiendo su mail.";

/** El manifiesto de la semana, desde «m». Nunca falla: devuelve qué mostrar. */
async function leerLaSemana(m: string | null, senal: AbortSignal): Promise<Semana> {
  const link = linkDelStorage(m);
  if (!link) return { tipo: "sin-link" };
  const venceElManifiesto = venceElLink(link);
  if (venceElManifiesto && venceElManifiesto.getTime() < Date.now()) return { tipo: "vencida", vence: venceElManifiesto };
  try {
    const datos = await bajar(link.href, senal, () => {});
    const manifiesto = leerManifiesto(JSON.parse(new TextDecoder().decode(datos)));
    if (manifiesto.vence.getTime() < Date.now()) return { tipo: "vencida", vence: manifiesto.vence };
    return { tipo: "lista", manifiesto };
  } catch (e) {
    if (e instanceof LinkVencido || e instanceof YaNoEsta) return { tipo: "vencida", vence: venceElManifiesto };
    if (e instanceof SinConexion) {
      return { tipo: "error", mensaje: "No se pudo traer la lista de esta semana. Revisá la conexión y recargá la página." };
    }
    const motivo = e instanceof ManifiestoInvalido ? ` (${e.message})` : "";
    return { tipo: "error", mensaje: `El link no trae la lista de esta semana como se espera${motivo}. ${PEDILE_LOS_NUEVOS}` };
  }
}

/** Qué decirle a la persona cuando algo falló a mitad de camino. */
function explicar(e: unknown, vence: Date): string {
  if (e instanceof LinkVencido || vence.getTime() < Date.now()) {
    return `Los links de esta semana ya no andan (duran 7 días). ${PEDILE_LOS_NUEVOS}`;
  }
  if (e instanceof YaNoEsta) {
    return `Estos archivos ya no están: cada lunes se cambian por los de la semana nueva. ${PEDILE_LOS_NUEVOS}`;
  }
  if (e instanceof SinConexion) return "Se cortó la conexión mientras bajaba. Probá de nuevo.";
  if (e instanceof RangeError || (e instanceof Error && /memory|allocation/i.test(e.message))) {
    return "Tu navegador se quedó sin memoria para armar el archivo. Cerrá otras pestañas y probá de nuevo, o bajá las cadenas de a una.";
  }
  const detalle = e instanceof Error ? e.message : String(e);
  return `No se pudo armar: ${detalle.charAt(0).toLowerCase()}${detalle.slice(1)}. Probá de nuevo; si vuelve a pasar, avisale a Valentina respondiendo su mail.`;
}

function DescargarPrecios() {
  const m = useSearchParams().get("m");
  const [semana, setSemana] = useState<Semana>({ tipo: "leyendo" });
  const [trabajo, setTrabajo] = useState<Trabajo>({ tipo: "nada" });
  const control = useRef<AbortController | null>(null);
  const entregado = useRef<{ url: string; reloj: ReturnType<typeof setTimeout> } | null>(null);

  useEffect(() => {
    const c = new AbortController();
    leerLaSemana(m, c.signal).then((s) => { if (!c.signal.aborted) setSemana(s); });
    return () => c.abort();
  }, [m]);

  /** El Excel (o el .zip) entregado se suelta de la memoria. */
  const soltar = useCallback(() => {
    if (!entregado.current) return;
    clearTimeout(entregado.current.reloj);
    URL.revokeObjectURL(entregado.current.url);
    entregado.current = null;
  }, []);

  // Al salir de la página no queda nada: se corta lo que esté bajando y se suelta lo entregado.
  useEffect(() => () => { control.current?.abort(); soltar(); }, [soltar]);

  const entregar = useCallback((blob: Blob, nombre: string) => {
    soltar();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = nombre;
    document.body.appendChild(a);
    a.click();
    a.remove();
    // Un rato después se suelta: la descarga ya tiene su copia.
    const reloj = setTimeout(() => {
      soltar();
      setTrabajo((t) => (t.tipo === "hecho" ? { ...t, url: null } : t));
    }, GUARDAR_HASTA_MS);
    entregado.current = { url, reloj };
    setTrabajo({ tipo: "hecho", nombre, bytes: blob.size, url });
  }, [soltar]);

  const descargar = useCallback(async (manifiesto: Manifiesto, cuales: CadenaDeLaSemana[], todo: boolean) => {
    soltar();
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    const total = cuales.reduce((n, x) => n + x.partes.reduce((s, p) => s + p.mb * MB, 0), 0);
    let hechos = 0;
    let ultimo = { texto: "", cuando: 0 };
    // Se redibuja cuando cambia el texto o cada décima de segundo, no con cada pedacito que llega.
    const avisar = (texto: string, bytes: number) => {
      hechos += bytes;
      const ahora = performance.now();
      if (texto === ultimo.texto && ahora - ultimo.cuando < 100) return;
      ultimo = { texto, cuando: ahora };
      setTrabajo({ tipo: "trabajando", texto, hechos, total });
    };
    const armar = async (cadena: CadenaDeLaSemana) => {
      const partes: ParteBajada[] = [];
      for (const [k, p] of cadena.partes.entries()) {
        const texto = cadena.partes.length > 1
          ? `Uniendo ${cadena.cadena}: parte ${k + 1} de ${cadena.partes.length}…`
          : `Bajando ${cadena.cadena}…`;
        avisar(texto, 0);
        partes.push({ datos: await bajar(p.url, c.signal, (b) => avisar(texto, b)), filas: p.filas, sucursales: p.sucursales });
      }
      return armarExcel(cadena.cadena, manifiesto.fecha, partes);
    };
    try {
      let listo: Blob;
      let nombre: string;
      if (todo) {
        const excels: ExcelListo<Blob>[] = [];
        for (const cadena of cuales) {
          const piezas = await armar(cadena);
          const crc = await crc32DePiezas(piezas);
          // En un Blob, y las partes bajadas se sueltan antes de la cadena que sigue.
          excels.push({ nombre: cadena.archivo, tamano: medida(piezas), crc, contenido: new Blob(piezas, { type: TIPO_XLSX }) });
        }
        avisar("Armando el .zip…", 0);
        listo = new Blob(zipDeTodo(excels), { type: "application/zip" });
        nombre = `Precios competencia ${manifiesto.fecha}.zip`;
      } else {
        listo = new Blob(await armar(cuales[0]), { type: TIPO_XLSX });
        nombre = cuales[0].archivo;
      }
      if (!c.signal.aborted) entregar(listo, nombre); // si canceló justo al final, no se entrega
    } catch (e) {
      if (c.signal.aborted) return;
      setTrabajo({ tipo: "error", mensaje: explicar(e, manifiesto.vence) });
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
    const aviso =
      semana.tipo === "sin-link"
        ? { Icono: Link2Off, titulo: "Este link no sirve",
          texto: "Abrí el link del mail de Valentina tal cual, sin cortarlo. Si sigue sin andar, pedile uno nuevo respondiendo su mail." }
        : semana.tipo === "vencida"
          ? { Icono: Clock, titulo: "Estos links ya vencieron",
            texto: `${semana.vence ? `Funcionaban hasta el ${momentoLargo(semana.vence)}: duran 7 días. ` : "Duran 7 días. "}${PEDILE_LOS_NUEVOS}` }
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
        <button type="button" onClick={() => descargar(manifiesto, manifiesto.cadenas, true)} disabled={ocupado}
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
              {megas(trabajo.hechos)} de ~{megas(trabajo.total)} MB. No cierres esta pestaña hasta que termine.
            </p>
          </div>
        )}
        {trabajo.tipo === "hecho" && (
          <div role="status" className="mt-5 flex gap-3 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-200">
            <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
            <div>
              <p className="font-semibold">Listo: «{trabajo.nombre}» ({megas(trabajo.bytes)} MB)</p>
              <p className="mt-0.5">
                Se está guardando en tus descargas.{" "}
                {trabajo.url
                  ? <>Si no arrancó, <a href={trabajo.url} download={trabajo.nombre} className="font-semibold underline">guardalo desde acá</a>.</>
                  : "Si no se guardó, volvé a tocar el botón."}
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
          acá, en tu navegador: no se guarda nada en ningún lado y, si recargás la página, se borra.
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
              <button type="button" onClick={() => descargar(manifiesto, [c], false)} disabled={ocupado} className="btn-secondary">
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
