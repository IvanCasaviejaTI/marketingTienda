"use client";
// La carga del archivo mensual de Clientes VIP: el navegador lo lee (en un
// Web Worker, lib/clientes-vip/lector.worker.ts), muestra qué trae y sube solo
// el resumen, en tandas. Ver lib/clientes-vip/resumen.ts.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga… nos complica que
// tenga que pasarte a vos las cosas para que las subas». Si el lector no
// reconoce alguna columna o tiene dudas, se pregunta cuál es cada dato
// (ElegirColumnas) y se vuelve a leer con ese mapa; lo elegido queda guardado
// en la computadora para la próxima vez que venga el mismo formato.
//
// Y: «el excel puede contener más de una página, debe leerlas todas… es
// necesario que confirmes si se leyó todo, antes de darle a cargar». Antes del
// botón «Cargar», la revisión dice cada hoja (o cada CSV del zip) con todas
// sus filas contadas, cuáles no se leyeron y por qué, y «Se leyeron las N
// hojas del libro» bien visible (lib/clientes-vip/confirmar.ts). Lo que se
// leyó de una forma que podía ser otra («15.000», «03/11/2026») se muestra con
// un ejemplo y se puede cambiar.
//
// Las herramientas (22/12/2026): va adentro de una ventana (components/ui/Ventana.tsx, la pone MarcoVip) y avisa
// cuándo está subiendo, para que la ventana no se cierre a mitad de camino. Mientras lee el archivo o prepara el
// detalle, no: eso pasa entero en la computadora, así que se puede cortar (con «Cancelar», la X, Escape o «atrás»; al
// cerrar se corta el lector). Antes se trababa también al leer: con el archivo equivocado había que esperar un minuto.
// Elegir las columnas es un paso adentro, nunca otra ventana arriba.
//
// Arriba, una sola pregunta: «¿Qué vas a cargar?» (las etapas 5 y 6 traían una cada una; quedó una con todas las
// cargas). Marcada, la de siempre (las compras del mes de los VIP); debajo, «Otros datos»: los de la etapa 5 (el costo
// por artículo y el gasto total con lo de afuera, en CargarExterno) y los de la etapa 6 (sexo y edad, cédulas, la
// venta de la tienda, la de todos los clientes, Loyalty y el catálogo de marca propia, en OtraCarga), cada uno con lo
// que es o con quién lo pasa y las columnas que espera. Desde un «Acá va», desde Datos o desde una herramienta se abre
// ya con su tipo elegido.
//
// La etapa 5 (23/12/2026): en la carga del mes, la venta de cada día por canal va en /terminar (dias_canal) y antes de
// «Cargar» se dice lo del costo: si la columna parece el costo de una unidad (no se usa), cuántas líneas no traen costo
// y si el archivo no trae el margen ni el costo de cada línea (ese mes queda sin margen por artículo). Si el archivo
// parece el del costo por artículo, lo dice y lleva a esa carga.
//
// La etapa 6 (22/12/2026): la carga del mes suma la columna opcional de la cédula (filasConCedula: el servidor la pasa
// a HMAC y no la guarda) y, si el servidor no tiene la clave de las cédulas (cedulas.sin_clave), lo dice al terminar.
//
// Lo que encontraron las pruebas y las revisiones (23/12/2026):
//  - la pregunta va siempre en el mismo lugar del árbol (arriba, en todas las cargas): al cambiar de opción el foco se
//    queda en la opción (antes el radio se desmontaba y el foco caía a la página);
//  - se ve solo mientras se elige el archivo: mientras sube, no se puede cambiar de carga (tocarla desmontaba la carga
//    y la ventana se destrababa con la subida andando);
//  - en el celular es un desplegable con la ayuda de la opción elegida debajo: la carga de siempre («Elegir archivo»)
//    se ve sin bajar (antes, abajo de todas las opciones);
//  - los textos de la carga del mes, en es, en y pt (clientesVip.carga): antes, fijos en castellano.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { FileUp, Loader2, CheckCircle2, AlertTriangle } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { filasParaSubir, type FilaDescartada, type Resumen } from "@/lib/clientes-vip/resumen";
import { QUIEN_PASA, TIPOS_DE_ARCHIVO, type TipoDeArchivo } from "@/lib/clientes-vip/etapa6";
import type { ParteDetalle } from "@/lib/clientes-vip/detalle";
import type { MensajeDelLector, PedidoAlLector } from "@/lib/clientes-vip/lector.worker";
import type { Eleccion } from "@/lib/clientes-vip/leer";
import { COLUMNAS, DE_LA_PROMOCION, paraRecordar, type Lectura, type Mapa, type PedidoDeColumnas } from "@/lib/clientes-vip/columnas";
import {
  avisoDeColumnasCorridas, confirmarLectura, deDondeLaVenta, fechasLeidas, laVentaDeCadaDia, leidoComo, soloNoSonCompras, todoBien,
} from "@/lib/clientes-vip/confirmar";
import { mesLargo, numero, plata } from "@/lib/clientes-vip/tipos";
import { cargaTrabada } from "@/lib/clientes-vip/herramientas";
import ElegirColumnas, { SIN_LA_COLUMNA } from "./ElegirColumnas";
import OtraCarga from "./OtraCarga";
import CargarExterno from "./CargarExterno";
import { pareceDeCostos } from "@/lib/clientes-vip/etapa5";
import type { TipoExterno } from "@/lib/clientes-vip/externos";
import type { ModoDeCarga } from "./ProveedorVip";

/** Lo que dice la carga del mes del costo antes de «Cargar» (etapa 5). */
function AvisosDelCosto({ r }: { r: Resumen }) {
  const { t } = useTranslation();
  const avisos: string[] = [];
  if (r.costoNoUsado) avisos.push(t("clientesVip.carga.costoNoUsado"));
  if (r.lineasSinCosto > 0) avisos.push(t("clientesVip.carga.lineasSinCosto", { count: r.lineasSinCosto, n: numero(r.lineasSinCosto) }));
  if (!r.margenPorArticulo && r.lectura?.mapa.sku) avisos.push(t("clientesVip.carga.sinMargenPorArticulo"));
  if (!avisos.length) return null;
  return (
    <ul className="mt-3 space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200" role="note">
      {avisos.map((a) => <li key={a}>{a}</li>)}
    </ul>
  );
}

/** Las opciones de «¿Qué vas a cargar?», en orden: la del mes, las de la etapa 5 y las de la etapa 6. El gasto total
 *  es una sola opción (por cliente o por segmento se elige adentro, en CargarExterno). */
type OpcionDeCarga = "mes" | "costos" | "billetera" | TipoDeArchivo;
const OTRAS_CARGAS: readonly OpcionDeCarga[] = ["costos", "billetera", ...TIPOS_DE_ARCHIVO];

function opcionDe(modo: ModoDeCarga): OpcionDeCarga {
  return modo === "billetera_cliente" || modo === "billetera_segmento" ? "billetera" : modo;
}

function esExterno(modo: ModoDeCarga): modo is TipoExterno {
  return modo === "costos" || modo === "billetera_cliente" || modo === "billetera_segmento";
}

const POR_TANDA = 5000;

/** Los mapas que eligió quien carga, por la firma de las columnas del archivo (ver Lectura). */
const RECORDADOS = "clientesVip.columnas";
const MAX_RECORDADOS = 20;

function recordados(): Record<string, Mapa> {
  try {
    const r = JSON.parse(localStorage.getItem(RECORDADOS) ?? "{}");
    return r && typeof r === "object" ? r : {};
  } catch {
    return {};
  }
}

/** Guarda el mapa con que se leyó el archivo, si lo eligió quien carga y con él entró alguna compra. */
function recordar(lectura: Lectura | null, compras: number) {
  const guardar = paraRecordar(lectura, compras);
  if (!guardar) return;
  try {
    const r = recordados();
    delete r[guardar.firma];
    r[guardar.firma] = guardar.mapa;
    const firmas = Object.keys(r);
    for (const f of firmas.slice(0, Math.max(0, firmas.length - MAX_RECORDADOS))) delete r[f];
    localStorage.setItem(RECORDADOS, JSON.stringify(r));
  } catch {
    // Sin dónde guardar (navegación privada): la próxima vez se vuelve a preguntar.
  }
}

/** Para «Cambiar columnas»: lo que se leyó, con lo elegido ya puesto. */
function pedidoDe(l: Lectura): PedidoDeColumnas {
  return { archivo: l.archivo, columnas: l.columnas, sugerido: l.mapa, faltan: [], dudas: {}, sinCabecera: l.sinCabecera };
}

type Paso =
  | { tipo: "elegir" }
  | { tipo: "leyendo"; nombre: string; leido: number; total: number; filas: number; releyendo?: string }
  | { tipo: "columnas"; archivo: File; pedido: PedidoDeColumnas; cambiar: boolean; eleccion: Eleccion }
  | { tipo: "comprimiendo"; nombre: string; partes: number }
  | { tipo: "revisar"; archivo: File; resumen: Resumen; detalle: ParteDetalle[]; eleccion: Eleccion }
  | { tipo: "subiendo"; hecho: number; total: number }
  | { tipo: "listo"; clientes: number; meses: string[]; avisoCedulas: string | null }
  | { tipo: "error"; mensaje: string };

const ROTULO_BOTON = "rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800";

/** La confirmación de que se leyó todo el libro (o todo el CSV), antes de «Cargar». */
function SeLeyoTodo({ r }: { r: Resumen }) {
  const c = confirmarLectura(r);
  const bien = todoBien(r);
  const color = bien
    ? "border-emerald-300 bg-emerald-50 dark:border-emerald-800 dark:bg-emerald-950/40"
    : "border-amber-300 bg-amber-50 dark:border-amber-700 dark:bg-amber-950/40";
  return (
    <div className={`rounded-xl border p-4 ${color}`} role="status">
      <p className={`flex items-start gap-2 text-base font-semibold ${bien ? "text-emerald-900 dark:text-emerald-200" : "text-amber-900 dark:text-amber-200"}`}>
        {bien ? <CheckCircle2 size={20} className="mt-0.5 shrink-0" /> : <AlertTriangle size={20} className="mt-0.5 shrink-0" />}
        <span>{c.titulo}</span>
      </p>
      {c.partes.length > 0 && (
        <ul className="mt-2 ml-7 space-y-1 text-sm">
          {c.partes.map((p) => (
            <li key={p.nombre} className={p.leida ? "text-slate-700 dark:text-slate-200" : "font-medium text-amber-900 dark:text-amber-200"}>
              <span className="font-medium">«{p.nombre}»</span>: {p.texto}
            </li>
          ))}
        </ul>
      )}
      {c.total && <p className="mt-2 ml-7 text-sm font-medium text-slate-800 dark:text-slate-100">{c.total}</p>}
    </div>
  );
}

/** Una fila que no entra, dicha en el idioma de la pantalla. */
function motivo(t: (k: string, o?: Record<string, unknown>) => string, d: FilaDescartada): string {
  if (d.motivo === "columnasDeMas") {
    const [n, de] = d.dato.split(":");
    return t("clientesVip.carga.motivo.columnasDeMas", { n, de });
  }
  return t(`clientesVip.carga.motivo.${d.motivo}`, { dato: d.dato });
}

/** Las filas que no entran, con su número y el porqué, para saber cuál
 *  corregir en el archivo (H-088, 26/11/2026: con una fecha «30/13/2019» se
 *  rebotaba la carga entera sin decir qué fila era). El pie con los totales,
 *  una fila vacía o un título no son compras: se dicen sin alarma. */
function FilasQueNoEntran({ r }: { r: Resumen }) {
  const { t } = useTranslation();
  const resto = r.descartadas - r.primerasDescartadas.length;
  const soloNoCompras = soloNoSonCompras(r);
  return (
    <div className={`mt-3 text-sm ${soloNoCompras ? "text-slate-600 dark:text-slate-300" : "text-amber-700 dark:text-amber-400"}`}>
      <p>{t("clientesVip.carga.noEntran", { count: r.descartadas, n: numero(r.descartadas) })}</p>
      <ul className="mt-1 pl-5 list-disc space-y-0.5">
        {r.primerasDescartadas.map((d) => (
          <li key={`${d.archivo}|${d.fila}`}>
            {d.archivo
              ? t("clientesVip.carga.filaDe", { fila: numero(d.fila), archivo: d.archivo })
              : t("clientesVip.carga.fila", { fila: numero(d.fila) })}
            {": "}
            {motivo(t, d)}
          </li>
        ))}
        {resto > 0 && <li>{t("clientesVip.carga.yMas", { count: resto, n: numero(resto) })}</li>}
      </ul>
      {!soloNoCompras && <p className="mt-1">{t(r.filas.length ? "clientesVip.carga.queHacer" : "clientesVip.carga.ningunaSirve")}</p>}
    </div>
  );
}

/** Los datos que el archivo no trae y qué se hizo en su lugar (sin ticket, cómo se cuentan las compras; sin la
 *  promoción de cada línea, Ecosistema etapa 4, la compra con promoción queda en «Acá va»). */
function LoQueNoTrae({ l }: { l: Lectura }) {
  const { t } = useTranslation();
  const faltan = COLUMNAS.filter((c) => !l.mapa[c] && SIN_LA_COLUMNA[c]);
  const sinPromocion = !DE_LA_PROMOCION.some((c) => l.mapa[c]);
  if (!faltan.length && !sinPromocion) return null;
  return (
    <div className="mt-3 text-sm text-slate-600 dark:text-slate-300">
      <p>{t("clientesVip.carga.loQueNoTrae")}</p>
      <ul className="mt-1 pl-5 list-disc space-y-0.5">
        {faltan.map((c) => <li key={c}>{SIN_LA_COLUMNA[c]}</li>)}
        {sinPromocion && <li>{t("clientesVip.carga.sinPromocion")}</li>}
      </ul>
    </div>
  );
}

/** Lo que trae el archivo de la promoción de cada línea (Ecosistema, etapa 4): cuántas líneas con promoción, por cuánto
 *  y su descuento. Si trae la columna y ninguna línea dice una promoción, lo dice (puede ser la columna equivocada). */
function LaPromocion({ r }: { r: Resumen }) {
  const { t } = useTranslation();
  const p = r.promocion;
  if (!p || !r.filas.length) return null;
  const texto = !p.lineas ? t("clientesVip.carga.promocionNinguna")
    : `${t("clientesVip.carga.promocion", { count: p.lineas, n: numero(p.lineas), venta: plata(p.venta) })} ${p.descuento === null
      ? t("clientesVip.carga.promocionSinMonto") : t("clientesVip.carga.promocionDescuento", { plata: plata(p.descuento) })}`;
  return <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{texto}</p>;
}

/** Lo que se leyó de una forma que podía ser otra: los números como «15.000» y las fechas como
 *  «03/11/2026», con un ejemplo y un botón para leerlo de la otra forma. */
function LoQuePodiaSerOtraCosa({ r, onCambiar }: { r: Resumen; onCambiar: (cambio: Eleccion) => void }) {
  const { t } = useTranslation();
  const numeros = r.numeros.map(leidoComo);
  const fechas = r.fechas ? fechasLeidas(r.fechas, r.filasPorMes) : null;
  if (!numeros.length && !fechas && !r.mezclas.length) return null;
  return (
    <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50 dark:border-sky-900 dark:bg-sky-950/40 p-4 text-sm">
      <p className="font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.carga.revisaComoLoLei")}</p>
      <ul className="mt-2 space-y-3">
        {numeros.map((n) => (
          <li key={n.campo} className="text-slate-700 dark:text-slate-200">
            <p>{n.texto}</p>
            <button className={`mt-1 ${ROTULO_BOTON}`} onClick={() => onCambiar({ decimales: { [n.campo]: n.decimal } })}>
              {n.cambiar}
            </button>
          </li>
        ))}
        {fechas && (
          <li className="text-slate-700 dark:text-slate-200">
            <p>{fechas.texto}</p>
            {fechas.meses && <p className="mt-0.5">{fechas.meses}</p>}
            {fechas.cambiar && <button className={`mt-1 ${ROTULO_BOTON}`} onClick={() => onCambiar({ fechas: fechas.orden })}>{fechas.cambiar}</button>}
          </li>
        )}
        {r.mezclas.map((m) => (
          <li key={m.campo} className="text-amber-800 dark:text-amber-300">
            {t("clientesVip.carga.mezcla", { campo: t(`clientesVip.carga.campo.${m.campo}`), ejemplo: m.ejemplo })}
          </li>
        ))}
      </ul>
    </div>
  );
}

async function conReintento<T>(fn: () => Promise<T>, veces = 3): Promise<T> {
  for (let i = 1; ; i++) {
    try {
      return await fn();
    } catch (err) {
      const estado = (err as { response?: { status?: number } })?.response?.status;
      // Un 4xx no se arregla reintentando (datos, permisos, base llena).
      if (i >= veces || (estado && estado < 500)) throw err;
      await new Promise((r) => setTimeout(r, 1500 * i));
    }
  }
}

/** «¿Qué vas a cargar?», la única pregunta de la ventana: la carga del mes (la de siempre, arriba) o uno de los otros
 *  datos (el costo y el gasto total de la etapa 5; los de la etapa 6, cada uno con quién lo pasa y las columnas que
 *  espera). */
function QueArchivoEs({ tipo, onTipo }: { tipo: OpcionDeCarga; onTipo: (t: OpcionDeCarga) => void }) {
  const { t } = useTranslation();
  const K = "clientesVip.etapa6.otraCarga";
  const nombre = (x: OpcionDeCarga) => x === "mes" || x === "costos" || x === "billetera"
    ? t(`clientesVip.carga.que.${x}.nombre`) : t(`${K}.tipo.${x}.nombre`);
  const ayuda = (x: OpcionDeCarga) => x === "mes" || x === "costos" || x === "billetera"
    ? t(`clientesVip.carga.que.${x}.que`) : `${t(`${K}.quien.${QUIEN_PASA[x]}`)} · ${t(`${K}.tipo.${x}.columnas`)}`;
  const opcion = (valor: OpcionDeCarga) => (
    <label key={valor} className={`flex min-h-[44px] cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2 text-sm ${tipo === valor
      ? "border-[#2a78d6] bg-[#2a78d6]/5 dark:border-[#5ea2ee] dark:bg-[#3987e5]/10" : "border-slate-200 dark:border-slate-700"}`}>
      <input type="radio" name="que-archivo" className="mt-1" checked={tipo === valor} onChange={() => onTipo(valor)} />
      <span className="min-w-0">
        <span className="block font-medium text-slate-900 dark:text-slate-100">{nombre(valor)}</span>
        <span className="block text-xs leading-snug text-slate-500 dark:text-slate-400">{ayuda(valor)}</span>
      </span>
    </label>
  );
  return (
    <>
      {/* Celular: un desplegable y, debajo, la ayuda de la elegida (la carga de siempre queda a la vista). */}
      <div className="md:hidden">
        <label htmlFor="que-archivo-cel" className="mb-1.5 block text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.carga.que.titulo")}</label>
        <select id="que-archivo-cel" value={tipo} onChange={(e) => onTipo(e.target.value as OpcionDeCarga)}
                aria-describedby="que-archivo-cel-ayuda"
                className="block min-h-[44px] w-full rounded-md border border-slate-300 bg-white px-3 text-base text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100">
          <option value="mes">{nombre("mes")}</option>
          <optgroup label={t(`${K}.otros`)}>
            {OTRAS_CARGAS.map((x) => <option key={x} value={x}>{nombre(x)}</option>)}
          </optgroup>
        </select>
        <p id="que-archivo-cel-ayuda" className="mt-1.5 text-xs leading-snug text-slate-500 dark:text-slate-400">{ayuda(tipo)}</p>
      </div>
      <fieldset className="hidden space-y-2 md:block">
        <legend className="mb-2 text-sm font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.carga.que.titulo")}</legend>
        {opcion("mes")}
        <p className="pt-2 text-xs font-semibold text-slate-600 dark:text-slate-300">{t(`${K}.otros`)}</p>
        <div className="grid gap-2 md:grid-cols-2">
          {OTRAS_CARGAS.map(opcion)}
        </div>
      </fieldset>
    </>
  );
}

export default function CargarArchivo({
  mesesCargados, onCerrar, onCargado, onOcupado, inicial = "mes", onCargadoExterno,
}: {
  mesesCargados: string[]; onCerrar: () => void; onCargado: () => void
  /** Si está subiendo (la ventana no se cierra mientras tanto). */
  onOcupado?: (ocupado: boolean) => void
  /** Con qué carga se abre: la del mes o (desde un «Acá va», Datos o una herramienta) uno de los otros datos. */
  inicial?: ModoDeCarga
  /** Después de cargar el costo o el gasto total (con su tipo): se vuelven a pedir los de la etapa 5. */
  onCargadoExterno?: (tipo: string) => void
}) {
  const { t } = useTranslation();
  const [tipo, setTipo] = useState<ModoDeCarga>(inicial);
  // La otra carga (el costo, el gasto total o uno de los datos de la etapa 6) dice si está subiendo y si está eligiendo
  // el archivo (solo ahí se ve la pregunta).
  const [otraOcupada, setOtraOcupada] = useState(false);
  const alOtraOcupada = useCallback((si: boolean) => setOtraOcupada(si), []);
  const [otraEnElegir, setOtraEnElegir] = useState(true);
  const alOtraEnElegir = useCallback((si: boolean) => setOtraEnElegir(si), []);
  const [paso, setPaso] = useState<Paso>({ tipo: "elegir" });
  const [arrastrando, setArrastrando] = useState(false);
  const lector = useRef<Worker | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const ocupado = cargaTrabada(paso.tipo);
  // Con otra carga, la traba la dice su flujo (CargarExterno u OtraCarga).
  const trabada = tipo === "mes" ? ocupado : otraOcupada;
  // Cortar la lectura: el lector se para y se vuelve a elegir el archivo.
  const cancelar = () => { lector.current?.terminate(); lector.current = null; setPaso({ tipo: "elegir" }); };
  // Cambiar de carga: la del mes vuelve a empezar (si estaba en las columnas de un archivo que era el del costo, al
  // volver no queda a medias) y la otra arranca eligiendo el archivo.
  const elegir = (x: OpcionDeCarga) => {
    if (x !== "mes") cancelar();
    setOtraOcupada(false);
    setOtraEnElegir(true);
    setTipo(x === "billetera" ? "billetera_cliente" : x);
  };
  const botonCancelar = (
    <button type="button" onClick={cancelar}
            className="mt-3 min-h-[44px] rounded-md border border-slate-300 px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[40px]">
      {t("clientesVip.herramientas.cancelarLectura")}
    </button>
  );

  useEffect(() => () => lector.current?.terminate(), []);
  useEffect(() => { onOcupado?.(trabada); }, [trabada, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);

  /** `eleccion`: lo que eligió quien carga (las columnas; cómo leer los números y las fechas). Sin
   *  columnas elegidas, el lector las reconoce o usa las que se acuerda. */
  function leer(archivo: File, eleccion: Eleccion = {}) {
    // El Excel tal como sale del sistema, con una hoja o varias (Ivan, 15/12/2026: «las chicas quisieron
    // subirlo y no pudieron»), el CSV, el .txt o el .zip que lo trae: qué es lo dice el lector por sus
    // primeros bytes (un .xls viejo de verdad, un PDF… avisan qué hacer).
    lector.current?.terminate();
    const w = new Worker(new URL("../../lib/clientes-vip/lector.worker.ts", import.meta.url));
    lector.current = w;
    setPaso({ tipo: "leyendo", nombre: archivo.name, leido: 0, total: archivo.size, filas: 0 });
    w.onmessage = (e: MessageEvent<MensajeDelLector>) => {
      const m = e.data;
      if (m.tipo === "avance") setPaso({ tipo: "leyendo", nombre: archivo.name, leido: m.leido, total: m.total, filas: m.filas, releyendo: m.releyendo });
      else if (m.tipo === "comprimiendo") setPaso({ tipo: "comprimiendo", nombre: archivo.name, partes: m.partes });
      else if (m.tipo === "columnas") { setPaso({ tipo: "columnas", archivo, pedido: m.pedido, cambiar: false, eleccion }); w.terminate(); }
      else if (m.tipo === "listo") {
        // Lo elegido se recuerda solo si con eso entró alguna compra (si no, seguro está mal).
        if (eleccion.mapa) recordar(m.resumen.lectura, m.resumen.filas.length);
        setPaso({ tipo: "revisar", archivo, resumen: m.resumen, detalle: m.detalle, eleccion });
        w.terminate();
      }
      else if (m.tipo === "error") { setPaso({ tipo: "error", mensaje: m.mensaje }); w.terminate(); }
    };
    w.onerror = () => setPaso({ tipo: "error", mensaje: t("clientesVip.etapa6.otraCarga.noLeyo") });
    const pedido: PedidoAlLector = eleccion.mapa ? { archivo, ...eleccion } : { archivo, ...eleccion, recordados: recordados() };
    w.postMessage(pedido);
  }

  async function subir(archivo: File, r: Resumen, detalle: ParteDetalle[]) {
    const total = Math.ceil(r.filas.length / POR_TANDA) + detalle.length + 1;
    setPaso({ tipo: "subiendo", hecho: 0, total });
    try {
      const { data: carga } = await conReintento(() => clientesVipApi.empezar({
        archivo: archivo.name, meses: r.meses, filas_archivo: r.filasArchivo, filas: r.filas.length,
      }));
      // Etapa 6: la cédula de cada cliente (si el archivo la trae) va en su primera fila; el servidor la pasa a HMAC.
      // Ecosistema, etapa 4: si trae la promoción, cada fila lleva la venta con promoción y el descuento.
      const filas = filasParaSubir(r.filas, r.cedulas ?? [], r.promo ?? []);
      let avisoCedulas: string | null = null;
      for (let i = 0, n = 0; i < filas.length; i += POR_TANDA, n++) {
        const tanda = filas.slice(i, i + POR_TANDA);
        const { data } = await conReintento(() => clientesVipApi.tanda(carga.id, tanda));
        if (data.cedulas?.sin_clave && data.cedulas.aviso) avisoCedulas = data.cedulas.aviso;
        setPaso({ tipo: "subiendo", hecho: n + 1, total });
      }
      // El detalle para Valentina (lo que pidió Emilia), en partes comprimidas.
      const base = Math.ceil(r.filas.length / POR_TANDA);
      for (let i = 0; i < detalle.length; i++) {
        await conReintento(() => clientesVipApi.detalle(carga.id, detalle[i]));
        setPaso({ tipo: "subiendo", hecho: base + i + 1, total });
      }
      const { data } = await conReintento(() => clientesVipApi.terminar(carga.id, {
        dimensiones: r.dimensiones, clientes: r.clientes, venta: r.venta, dias: r.dias, dias_categoria: r.diasCategoria,
        dias_canal: r.diasCanal,
      }));
      setPaso({ tipo: "listo", clientes: data.clientes, meses: r.meses, avisoCedulas });
      onCargado();
    } catch (err) {
      setPaso({ tipo: "error", mensaje: extractErrorDetail(err, t("clientesVip.etapa6.otraCarga.noSubio")) });
    }
  }

  // «¿Qué vas a cargar?» va arriba mientras se elige el archivo, en el mismo lugar para todas las cargas (así el foco no
  // se pierde al cambiar de opción). Otra carga: su flujo (con otro tipo vuelve a empezar: la `key` lo arma de nuevo y
  // su lector se corta al desmontarse).
  const enElegir = tipo === "mes" ? paso.tipo === "elegir" : otraEnElegir;
  return (
    <section aria-label={t("clientesVip.carga.aria")}>
      {enElegir && <div className="mb-5"><QueArchivoEs tipo={opcionDe(tipo)} onTipo={elegir} /></div>}
      {esExterno(tipo) ? (
        <CargarExterno key={opcionDe(tipo)} modo={tipo} onOcupado={alOtraOcupada} onEnElegir={alOtraEnElegir}
                       onCargado={() => onCargadoExterno?.(tipo)} onCerrar={onCerrar} />
      ) : tipo !== "mes" ? (
        <OtraCarga key={tipo} tipo={tipo} onOcupado={alOtraOcupada} onEnElegir={alOtraEnElegir} onCerrar={onCerrar} />
      ) : <>
      <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">{t("clientesVip.carga.intro")}</p>

      {paso.tipo === "elegir" && (
        <div
          onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }}
          onDragLeave={() => setArrastrando(false)}
          onDrop={(e) => { e.preventDefault(); setArrastrando(false); const f = e.dataTransfer.files?.[0]; if (f) leer(f); }}
          className={`rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${arrastrando ? "border-slate-500 bg-slate-50 dark:bg-slate-800" : "border-slate-200 dark:border-slate-700"}`}
        >
          <FileUp size={22} className="mx-auto text-slate-400 mb-3" />
          <p className="text-sm text-slate-600 dark:text-slate-300">{t("clientesVip.etapa6.otraCarga.arrastrar")}</p>
          <button onClick={() => input.current?.click()} className="mx-auto mt-2 btn-primary text-sm">{t("clientesVip.etapa6.otraCarga.elegir")}</button>
          <input ref={input} type="file" accept=".xlsx,.xlsm,.xls,.xlsb,.csv,.txt,.tsv,.zip" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) leer(f); e.target.value = ""; }} />
        </div>
      )}

      {paso.tipo === "leyendo" && (
        <div className="py-4">
          <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
            <Loader2 size={15} className="animate-spin" /> {t(paso.releyendo ? "clientesVip.carga.leyendoDeNuevo" : "clientesVip.carga.leyendo", { nombre: paso.nombre })}
          </div>
          <div className="mt-3 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
            <div className="h-full bg-slate-700 dark:bg-slate-300 transition-[width] duration-300" style={{ width: `${Math.min(100, (100 * paso.leido) / Math.max(1, paso.total))}%` }} />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {paso.releyendo ? `${t("clientesVip.carga.porque", { motivo: paso.releyendo })} ` : ""}{t("clientesVip.carga.filasLeidas", { n: numero(paso.filas) })}
          </p>
          {botonCancelar}
        </div>
      )}

      {/* El archivo del costo por artículo en la carga del mes (la prueba de Fidelidad, 23/12/2026): pedía cliente, fecha
          y venta sin decir que era el otro archivo. */}
      {paso.tipo === "columnas" && pareceDeCostos(paso.pedido.columnas.map((c) => c.nombre)) && (
        <div role="note" className="mb-3 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200">
          <p>{t("clientesVip.carga.esDeCostos")}</p>
          <button type="button" onClick={() => elegir("costos")} className="mt-1 font-medium underline underline-offset-2">{t("clientesVip.carga.que.costos.nombre")}</button>
        </div>
      )}
      {paso.tipo === "columnas" && (
        <ElegirColumnas key={`${paso.cambiar}|${paso.pedido.archivo}|${paso.pedido.columnas.map((c) => c.clave).join("|")}`}
                        nombreArchivo={paso.archivo.name} pedido={paso.pedido}
                        cambiar={paso.cambiar} onLeer={(mapa) => leer(paso.archivo, { ...paso.eleccion, mapa })} onOtro={() => setPaso({ tipo: "elegir" })} />
      )}

      {paso.tipo === "comprimiendo" && (
        <div className="py-4">
          <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
            <Loader2 size={15} className="animate-spin" /> {t("clientesVip.carga.preparando")} {paso.partes > 0 ? t("clientesVip.carga.partes", { n: paso.partes }) : ""}
          </div>
          {botonCancelar}
        </div>
      )}

      {paso.tipo === "revisar" && (() => {
        const r = paso.resumen;
        const pisa = r.meses.filter((m) => mesesCargados.includes(m));
        const hayFilas = r.filas.length > 0;
        const venta = deDondeLaVenta(r.lectura?.venta ?? null);
        const corridas = avisoDeColumnasCorridas(r);
        const cambiar = (cambio: Eleccion) => leer(paso.archivo, {
          ...paso.eleccion, ...cambio, decimales: { ...paso.eleccion.decimales, ...cambio.decimales },
        });
        return (
          <div>
            <SeLeyoTodo r={r} />
            {corridas && (
              <div className="mt-4 flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 dark:border-red-800 dark:bg-red-950/40 p-4 text-sm font-medium text-red-800 dark:text-red-300" role="alert">
                <AlertTriangle size={18} className="mt-0.5 shrink-0" /> <span>{corridas}</span>
              </div>
            )}
            {hayFilas && <dl className="mt-4 grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
              <div><dt className="text-slate-500">{t("clientesVip.carga.meses")}</dt><dd className="font-medium text-slate-900 dark:text-slate-100">{r.meses.length > 1
                ? t("clientesVip.carga.aMes", { desde: mesLargo(r.meses[0]), hasta: mesLargo(r.meses[r.meses.length - 1]) }) : mesLargo(r.meses[0])}</dd></div>
              <div><dt className="text-slate-500">{t("clientesVip.carga.clientes")}</dt><dd className="font-medium text-slate-900 dark:text-slate-100">{numero(r.clientes)}</dd></div>
              <div><dt className="text-slate-500">{t("clientesVip.carga.venta")}</dt><dd className="font-medium text-slate-900 dark:text-slate-100">{plata(r.venta)}</dd></div>
              {/* Las mismas que dice arriba («… de compras»): las que entran, sin los nombres ni las que no son compras. */}
              <div><dt className="text-slate-500">{t("clientesVip.carga.filasDeCompras")}</dt><dd className="font-medium text-slate-900 dark:text-slate-100">{numero(r.filasArchivo - r.descartadas)}</dd></div>
            </dl>}
            {venta && <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">{venta}</p>}
            {hayFilas && <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{laVentaDeCadaDia(r)}</p>}
            <LaPromocion r={r} />
            <LoQuePodiaSerOtraCosa r={r} onCambiar={cambiar} />
            {r.descartadas > 0 && <FilasQueNoEntran r={r} />}
            {r.lectura && <LoQueNoTrae l={r.lectura} />}
            <AvisosDelCosto r={r} />
            {pisa.length > 0 && (
              <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
                {pisa.length === 1 ? t("clientesVip.carga.pisaUno", { mes: mesLargo(pisa[0]) }) : t("clientesVip.carga.pisaVarios", { n: pisa.length })}
              </p>
            )}
            <div className="mt-5 flex flex-wrap gap-2">
              {hayFilas && <button onClick={() => subir(paso.archivo, r, paso.detalle)} className="btn-primary text-sm">{r.meses.length === 1 ? t("clientesVip.carga.cargarMes") : t("clientesVip.carga.cargarMeses", { n: r.meses.length })}</button>}
              {r.lectura && (
                <button onClick={() => setPaso({ tipo: "columnas", archivo: paso.archivo, pedido: pedidoDe(r.lectura!), cambiar: true, eleccion: paso.eleccion })}
                        className="px-3 py-2 rounded-lg text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">{t("clientesVip.carga.cambiarColumnas")}</button>
              )}
              <button onClick={() => setPaso({ tipo: "elegir" })}
                      className={hayFilas ? "px-3 py-2 rounded-lg text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800" : "btn-primary text-sm"}>{t("clientesVip.etapa6.otraCarga.otro")}</button>
            </div>
          </div>
        );
      })()}

      {paso.tipo === "subiendo" && (
        <div className="py-4">
          <div className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
            <Loader2 size={15} className="animate-spin" /> {t("clientesVip.carga.subiendo")}
          </div>
          <div className="mt-3 h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
            <div className="h-full bg-slate-700 dark:bg-slate-300 transition-[width] duration-300" style={{ width: `${(100 * paso.hecho) / paso.total}%` }} />
          </div>
          <p className="mt-2 text-xs text-slate-500">{t("clientesVip.etapa6.otraCarga.noCierres")}</p>
        </div>
      )}

      {paso.tipo === "listo" && (
        <div className="flex items-start gap-3 py-2">
          <CheckCircle2 size={18} className="text-emerald-600 mt-0.5 shrink-0" />
          <div className="text-sm text-slate-700 dark:text-slate-200">
            <p className="font-medium">{t("clientesVip.carga.listo", { n: numero(paso.clientes), mes: mesLargo(paso.meses[paso.meses.length - 1]) })}</p>
            <p className="text-slate-500 dark:text-slate-400 mt-0.5">{t("clientesVip.carga.valentina")}</p>
            {/* Etapa 6: el servidor no tiene la clave de las cédulas: las compras entraron, las cédulas no. */}
            {paso.avisoCedulas && <p className="mt-2 text-amber-800 dark:text-amber-300">{paso.avisoCedulas}</p>}
            <button onClick={onCerrar} className="mt-3 btn-primary text-sm">{t("clientesVip.carga.verTablero")}</button>
          </div>
        </div>
      )}

      {paso.tipo === "error" && (
        <div className="flex items-start gap-3 py-2">
          <AlertTriangle size={18} className="text-red-600 mt-0.5 shrink-0" />
          <div className="text-sm">
            <p className="text-slate-700 dark:text-slate-200">{paso.mensaje}</p>
            <button onClick={() => setPaso({ tipo: "elegir" })} className="mt-3 btn-primary text-sm">{t("clientesVip.etapa6.otraCarga.probar")}</button>
          </div>
        </div>
      )}
      </>}
    </section>
  );
}
