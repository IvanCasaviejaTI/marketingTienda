"use client";
// La sección «Acciones» de Clientes VIP (etapa 4, Carolina Andreani y Emilia Perdomo, Fidelidad, 22/12/2026:
// «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes siguiente»).
//
// Cada acción con lo que se hizo, el grupo, cuántos recibieron y cuántos de control, el estado (esperando el mes,
// medida o anulada) y su resultado: la venta por cliente por mes de los que recibieron contra el control, con su rango
// del 95% y «Estimación», y la regla al pie. Si el grupo era chico para ver un efecto, lo dice. Se baja la lista que
// quedó guardada (CSV para Salesforce), se corrige mientras no tiene resultado y se anula. La cuenta la hace el servidor
// cuando se carga el mes siguiente al fin (backend/app/services/clientes_vip_acciones.py): acá se muestra lo guardado.
// Una ya medida se corrige registrándola de nuevo con la misma lista (/rehacer), no con el grupo de hoy.
// El escenario «con acción» de la predicción, con lo que rindieron las medidas, está en Gestion.tsx (EscenarioConAccion).
// Ninguna respuesta trae ids de cliente: solo el CSV de cada acción.
//
// Las herramientas (22/12/2026): es la herramienta Acciones (/clientes-vip/acciones). Una acción nueva se registra desde
// el grupo, en Qué hacer: lo dice con el link.
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Ban, ChevronDown, ChevronUp, ClipboardPlus, Download, Loader2, Pencil } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import {
  CANALES_DE_ACCION, aMediasEn, avisosDelResultado, conSigno, decimalesDelRango, estadoEn, fechaCorta, faltaEnLaAccion,
  mesesEnPalabras, pesos, pesosConSigno, rangoEn, rendimientoEn, ventanasDeAccion, veredictoEn, type Accion,
  type AccionesVip, type CanalDeAccion, type Comparacion, type Proporcion,
} from "@/lib/clientes-vip/acciones";
import { numero } from "@/lib/clientes-vip/tipos";
import { Estimacion, NoSeFiltra, Plegable, Seccion } from "./Gestion";
import { CAJA, TITULO } from "./Piezas";
import { ESTADO_DE_ACCION, tono } from "./aspecto";

const NOTA = "text-slate-500 dark:text-slate-400";
const BOTON = "inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800";

/** Guarda una descarga con el nombre que manda el servidor (lo expone con Access-Control-Expose-Headers). */
export async function guardarDescarga(r: Response, porDefecto: string): Promise<void> {
  if (!r.ok) throw new Error(String(r.status));
  const blob = await r.blob();
  const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? porDefecto;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** La lista de una acción (la que quedó guardada al registrar), para Salesforce. */
export function bajarListaDeAccion(id: number): Promise<void> {
  return clientesVipApi.listaDeAccion(id).then((r) => guardarDescarga(r, `vip_accion_${id}.csv`));
}

/** El estado de una acción: ícono y palabra, como en la tarjeta de Acciones de la entrada (22/12/2026). El aspecto
 *  vive en un solo lugar (components/clientes-vip/aspecto.tsx, ESTADO_DE_ACCION) y «medida» toma el color de Accionar
 *  con tono("acciones"): si cambia en lib/clientes-vip/aspecto.ts, cambia acá también. */
function EstadoDeLaAccion({ a, texto }: { a: Accion; texto: string }) {
  const { icono: Icono, color } = ESTADO_DE_ACCION[a.estado];
  return (
    <span {...tono("acciones")}
          className="inline-flex shrink-0 items-center gap-1 rounded-full border border-slate-200 bg-white px-2 py-0.5 text-xs font-medium text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100">
      <Icono size={14} aria-hidden className={`shrink-0 ${color}`} />{texto}
    </span>
  );
}

/** Una medida: los dos grupos y la diferencia con su rango. En el celular, una debajo de la otra. */
function Fila({ titulo, r, c, diferencia, nota }: { titulo: ReactNode; r: string; c: string; diferencia: ReactNode; nota?: ReactNode }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <div role="row" className="grid grid-cols-2 gap-x-4 gap-y-1 py-2.5 md:grid-cols-[minmax(0,1.4fr)_6.5rem_6.5rem_minmax(0,1.6fr)] md:items-start">
      <div role="rowheader" className="col-span-2 text-sm text-slate-700 dark:text-slate-200 md:col-span-1">
        {titulo}
        {nota && <span className={`mt-0.5 block text-xs leading-snug ${NOTA}`}>{nota}</span>}
      </div>
      <div role="cell" className="tabular-nums text-sm text-slate-800 dark:text-slate-100 md:text-right">
        <span className={`text-xs md:hidden ${NOTA}`}>{t("clientesVip.acciones.medidas.recibieron")} </span>{r}
      </div>
      <div role="cell" className="tabular-nums text-sm text-slate-800 dark:text-slate-100 md:text-right">
        <span className={`text-xs md:hidden ${NOTA}`}>{t("clientesVip.acciones.medidas.control")} </span>{c}
      </div>
      <div role="cell" className="col-span-2 text-sm text-slate-700 dark:text-slate-200 md:col-span-1">
        <span className={`block text-xs md:hidden ${NOTA}`}>{t("clientesVip.acciones.medidas.diferencia")}</span>{diferencia}
      </div>
    </div>
  );
}

/** La diferencia con su signo y su rango. `conSignoDe(x)`: la diferencia con «+» o «−»; `formato(x)`: los bordes del
 *  rango. Los negativos con el signo menos de verdad y el «$» pegado al número (no se corta en el celular). */
function diferenciaDe(t: Traducir, m: Comparacion | Proporcion, conSignoDe: (x: number) => string,
                      formato: (x: number) => string): ReactNode {
  if (m.diferencia === null) return "—";
  return (
    <>
      <span className="whitespace-nowrap font-medium tabular-nums">{conSignoDe(m.diferencia)}</span>
      <span className={`block text-xs ${NOTA}`}>{m.desde !== null ? rangoEn(t, m.desde, m.hasta, formato) : t("clientesVip.acciones.veredicto.muyChico")}</span>
    </>
  );
}

function Resultado({ a, t, idioma }: { a: Accion; t: Traducir; idioma: string }) {
  const [abierto, setAbierto] = useState(false);
  const r = a.resultado!;
  const v = r.venta;
  const avisos = avisosDelResultado(t, idioma, a);
  // Los días y los puntos, con 2 decimales si con 1 la estimación queda pegada a un borde del rango.
  const df = decimalesDelRango(r.frecuencia.diferencia, r.frecuencia.desde, r.frecuencia.hasta);
  const dias = (x: number) => conSigno(x, df);
  const pct = (x: number) => `${numero(x, 1)}%`;
  const puntosCon = (m: Proporcion) => {
    const d = decimalesDelRango(m.diferencia, m.desde, m.hasta);
    return {
      signo: (x: number) => t("clientesVip.acciones.medidas.puntos", { n: conSigno(x, d, true) }),
      rango: (x: number) => t("clientesVip.acciones.medidas.puntos", { n: conSigno(x, d) }),
    };
  };
  const siguieron = puntosCon(r.siguieron);
  const riesgoP = r.riesgo.falta ? null : puntosCon(r.riesgo);
  const fuerte = v.veredicto === "rindio" ? "text-[#1f5fae] dark:text-[#7db4f0]" : v.veredicto === "menos" ? "text-red-700 dark:text-red-400" : "text-slate-800 dark:text-slate-100";
  return (
    <div className="mt-3 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
      <div className="flex items-start justify-between gap-3">
        <p className={`text-sm font-medium leading-relaxed ${fuerte}`}>{veredictoEn(t, v)}</p>
        <Estimacion />
      </div>
      {v.total && (
        <p className={`mt-1 text-xs ${NOTA}`}>
          {t("clientesVip.acciones.total", { total: pesos(v.total.total), k: numero(r.k), rango: rangoEn(t, v.total.desde, v.total.hasta, pesos) })}
        </p>
      )}
      {avisos.length > 0 && (
        <ul className="mt-2 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
          {avisos.map((x) => <li key={x}>{x}</li>)}
        </ul>
      )}
      <button type="button" onClick={() => setAbierto(!abierto)} aria-expanded={abierto}
              className={`mt-2 inline-flex items-center gap-1 text-xs hover:text-slate-800 dark:hover:text-slate-200 ${NOTA}`}>
        {abierto ? <ChevronUp size={13} aria-hidden /> : <ChevronDown size={13} aria-hidden />}
        {t(abierto ? "clientesVip.acciones.ocultarDetalle" : "clientesVip.acciones.verDetalle")}
      </button>
      {abierto && (
        <div role="table" aria-label={a.nombre} className="mt-2">
          {/* `relative`: el encabezado vacío para lectores de pantalla no se escapa (como en Grupos para accionar). */}
          <div role="row" className={`relative hidden grid-cols-[minmax(0,1.4fr)_6.5rem_6.5rem_minmax(0,1.6fr)] gap-4 pb-1 text-xs md:grid ${NOTA}`}>
            <span role="columnheader">{t("clientesVip.acciones.medidas.medida")}</span>
            <span role="columnheader" className="text-right">{t("clientesVip.acciones.medidas.recibieron")}</span>
            <span role="columnheader" className="text-right">{t("clientesVip.acciones.medidas.control")}</span>
            <span role="columnheader">{t("clientesVip.acciones.medidas.diferencia")}</span>
          </div>
          <div className="divide-y divide-slate-200 border-t border-slate-200 dark:divide-slate-700/80 dark:border-slate-700">
            <Fila titulo={<strong className="font-semibold">{t("clientesVip.acciones.medidas.venta")}</strong>}
                  r={pesos(v.r)} c={pesos(v.c)} diferencia={diferenciaDe(t, v, pesosConSigno, pesos)} />
            <Fila titulo={t("clientesVip.acciones.medidas.frecuencia")} r={numero(r.frecuencia.r, 1)} c={numero(r.frecuencia.c, 1)}
                  diferencia={diferenciaDe(t, r.frecuencia, (x) => conSigno(x, df, true), dias)} />
            <Fila titulo={t("clientesVip.acciones.medidas.siguieron", { mes: mesEn(r.mes, idioma) })}
                  r={r.siguieron.r === null ? "—" : pct(r.siguieron.r)} c={r.siguieron.c === null ? "—" : pct(r.siguieron.c)}
                  diferencia={diferenciaDe(t, r.siguieron, siguieron.signo, siguieron.rango)} />
            {r.riesgo.falta || !riesgoP ? (
              <Fila titulo={t("clientesVip.acciones.medidas.riesgo", { mes: mesEn(r.riesgo.mes, idioma) })} r="—" c="—"
                    diferencia={<span className={`text-xs ${NOTA}`}>{t(r.riesgo.falta && r.riesgo.sin_detalle ? "clientesVip.acciones.aviso.riesgoSinDetalle" : "clientesVip.acciones.aviso.riesgoFalta", { mes: mesEn(r.riesgo.mes, idioma) })}</span>} />
            ) : (
              <Fila titulo={t("clientesVip.acciones.medidas.riesgo", { mes: mesEn(r.riesgo.mes, idioma) })}
                    r={r.riesgo.r === null ? "—" : pct(r.riesgo.r)} c={r.riesgo.c === null ? "—" : pct(r.riesgo.c)}
                    diferencia={diferenciaDe(t, r.riesgo, riesgoP.signo, riesgoP.rango)}
                    nota={r.riesgo.antes ? t("clientesVip.acciones.medidas.riesgoAntes", {
                      mes: mesEn(r.riesgo.antes.mes, idioma), r: numero(r.riesgo.antes.r, 1), c: numero(r.riesgo.antes.c, 1) }) : undefined} />
            )}
          </div>
          <p className={`mt-2 text-xs ${NOTA}`}>
            {t("clientesVip.acciones.medidas.principal")}{" "}
            {t("clientesVip.acciones.medidaEl", { fecha: fechaCorta(r.medida), meses: mesesEnPalabras(t, idioma, r.despues) })}
          </p>
        </div>
      )}
    </div>
  );
}

/** Corregir lo que se hizo. Si todavía espera, se corrige; si ya está medida, se anula y se registra de nuevo con la
 *  misma lista (los mismos clientes y el mismo control, los que se cargaron en Salesforce) y se mide otra vez. */
function Corregir({ a, t, onListo, onCancelar }: { a: Accion; t: Traducir; onListo: () => void; onCancelar: () => void }) {
  const [x, setX] = useState({ nombre: a.nombre, que: a.que, canal: a.canal as CanalDeAccion, desde: a.desde, hasta: a.hasta });
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const falta = faltaEnLaAccion(x);
  const medida = a.estado === "medida";
  async function guardar() {
    if (falta) return;
    setGuardando(true);
    setError(null);
    try {
      if (medida) await clientesVipApi.rehacerAccion(a.id, x);
      else await clientesVipApi.corregirAccion(a.id, x);
      onListo();
    } catch (e) {
      setError(extractErrorDetail(e, t("clientesVip.acciones.noSeGuardo")));
      setGuardando(false);
    }
  }
  return (
    <div className="mt-3 space-y-3 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
      <p className={TITULO}>{t(medida ? "clientesVip.acciones.corregirMedidaTitulo" : "clientesVip.acciones.corregirTitulo")}</p>
      <p className={`text-xs leading-relaxed ${NOTA}`}>{t(medida ? "clientesVip.acciones.corregirMedidaAyuda" : "clientesVip.acciones.corregirAyuda")}</p>
      <CamposDeLaAccion valores={x} onCambio={setX} t={t} />
      {falta && <p className="text-xs text-amber-800 dark:text-amber-300">{t(`clientesVip.acciones.registrar.falta.${falta}`)}</p>}
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={guardar} disabled={!!falta || guardando} className="btn-primary px-4 py-2">
          {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}{t("clientesVip.acciones.guardar")}
        </button>
        <button type="button" onClick={onCancelar} className="btn-secondary px-4 py-2">{t("clientesVip.acciones.cancelar")}</button>
      </div>
    </div>
  );
}

/** Los campos de qué se hizo (registrar y corregir usan los mismos). */
export function CamposDeLaAccion({ valores, onCambio, t, idPrefijo = "accion" }: {
  valores: { nombre: string; que: string; canal: CanalDeAccion; desde: string; hasta: string }
  onCambio: (v: { nombre: string; que: string; canal: CanalDeAccion; desde: string; hasta: string }) => void
  t: Traducir; idPrefijo?: string
}) {
  const id = (k: string) => `${idPrefijo}-${k}`;
  const etiqueta = "mb-1 block text-xs font-medium text-slate-600 dark:text-slate-300";
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <label htmlFor={id("nombre")} className={etiqueta}>{t("clientesVip.acciones.registrar.nombre")}</label>
        <input id={id("nombre")} className="campo" maxLength={120} value={valores.nombre} placeholder={t("clientesVip.acciones.registrar.nombreAyuda")}
               onChange={(e) => onCambio({ ...valores, nombre: e.target.value })} />
      </div>
      <div className="sm:col-span-2">
        <label htmlFor={id("que")} className={etiqueta}>{t("clientesVip.acciones.registrar.que")}</label>
        <textarea id={id("que")} className="campo h-auto min-h-[4.5rem] py-2" maxLength={600} rows={3} value={valores.que}
                  onChange={(e) => onCambio({ ...valores, que: e.target.value })} />
      </div>
      <div>
        <label htmlFor={id("canal")} className={etiqueta}>{t("clientesVip.acciones.registrar.canal")}</label>
        <select id={id("canal")} className="campo" value={valores.canal} onChange={(e) => onCambio({ ...valores, canal: e.target.value as CanalDeAccion })}>
          {CANALES_DE_ACCION.map((c) => <option key={c} value={c}>{t(`clientesVip.acciones.canal.${c}`)}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={id("desde")} className={etiqueta}>{t("clientesVip.acciones.registrar.desde")}</label>
          <input id={id("desde")} type="date" min="2020-01-01" max="2100-12-31" className="campo" value={valores.desde}
                 onChange={(e) => onCambio({ ...valores, desde: e.target.value })} />
        </div>
        <div>
          <label htmlFor={id("hasta")} className={etiqueta}>{t("clientesVip.acciones.registrar.hasta")}</label>
          <input id={id("hasta")} type="date" min="2020-01-01" max="2100-12-31" className="campo" value={valores.hasta}
                 onChange={(e) => onCambio({ ...valores, hasta: e.target.value })} />
        </div>
      </div>
    </div>
  );
}

/** «Se mide con marzo y abril (contra enero y febrero), cuando termine abril y esté cargado.» */
export function CuandoSeMide({ desde, hasta, t, idioma }: { desde: string; hasta: string; t: Traducir; idioma: string }) {
  const v = ventanasDeAccion(desde, hasta);
  if (!v) return null;
  return (
    <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>
      {t("clientesVip.acciones.registrar.ventanas", {
        despues: mesesEnPalabras(t, idioma, v.despues), antes: mesesEnPalabras(t, idioma, v.antes), cierre: mesEn(v.cierre, idioma) })}
    </p>
  );
}

function Anular({ a, t, onListo, onCancelar }: { a: Accion; t: Traducir; onListo: () => void; onCancelar: () => void }) {
  const [motivo, setMotivo] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function anular() {
    setGuardando(true);
    setError(null);
    try {
      await clientesVipApi.anularAccion(a.id, motivo.trim());
      onListo();
    } catch (e) {
      setError(extractErrorDetail(e, t("clientesVip.acciones.noSeAnulo")));
      setGuardando(false);
    }
  }
  return (
    <div className="mt-3 space-y-2 rounded-xl border border-slate-200 p-3 dark:border-slate-700">
      <label htmlFor={`anular-${a.id}`} className="block text-xs font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.acciones.motivo")}</label>
      <input id={`anular-${a.id}`} className="campo" maxLength={300} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      <p className={`text-xs ${NOTA}`}>{t("clientesVip.acciones.motivoAyuda")}</p>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={anular} disabled={motivo.trim().length < 3 || guardando}
                className="inline-flex items-center gap-1.5 rounded-xl bg-red-700 px-4 py-2 text-sm font-semibold text-white hover:bg-red-800 disabled:opacity-50">
          {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}{t("clientesVip.acciones.confirmarAnular")}
        </button>
        <button type="button" onClick={onCancelar} className="btn-secondary px-4 py-2">{t("clientesVip.acciones.cancelar")}</button>
      </div>
    </div>
  );
}

function TarjetaDeAccion({ a, onCambio }: { a: Accion; onCambio: () => void }) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const [modo, setModo] = useState<"ver" | "corregir" | "anular">("ver");
  const [bajando, setBajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function bajar() {
    setBajando(true);
    setError(null);
    try {
      await bajarListaDeAccion(a.id);
    } catch {
      setError(t("clientesVip.acciones.noSeBajo"));
    } finally {
      setBajando(false);
    }
  }
  const listo = () => { setModo("ver"); onCambio(); };
  return (
    <li className={`${CAJA} min-w-0 p-4 ${a.estado === "anulada" ? "opacity-75" : ""}`}>
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0">
          <h3 className={`${TITULO} break-words`}>{a.nombre}</h3>
          <p className={`mt-0.5 text-xs ${NOTA}`}>
            {t(`clientesVip.acciones.canal.${a.canal}`)} · {t("clientesVip.acciones.fechas", { desde: fechaCorta(a.desde), hasta: fechaCorta(a.hasta) })}
          </p>
        </div>
        <EstadoDeLaAccion a={a} texto={estadoEn(t, idioma, a)} />
      </div>
      <p className="mt-2 break-words text-sm text-slate-700 dark:text-slate-300">{a.que}</p>
      <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>
        <span className="text-slate-700 dark:text-slate-200">{a.grupo.nombre}</span>
        {a.grupo.mes ? ` · ${t("clientesVip.acciones.grupoDe", { mes: mesEn(a.grupo.mes, idioma) })}` : ""}
        {" · "}{t("clientesVip.acciones.cuantos", { r: numero(a.recibieron), c: numero(a.control) })}
      </p>
      {a.estado === "esperando" && <CuandoSeMide desde={a.desde} hasta={a.hasta} t={t} idioma={idioma} />}
      {a.estado === "esperando" && aMediasEn(t, idioma, a.espera).map((x) => (
        <p key={x} className="mt-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">{x}</p>
      ))}
      {a.estado === "anulada" && a.anulada && (
        <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.anuladaEl", { fecha: fechaCorta(a.anulada.cuando), motivo: a.anulada.motivo ?? "—" })}</p>
      )}
      {a.estado === "esperando" && a.superpuesta.length > 0 && (
        <p className="mt-1 text-xs text-amber-900 dark:text-amber-200">{t("clientesVip.acciones.aviso.superpuesta")}</p>
      )}
      {a.resultado && a.estado !== "anulada" && <Resultado a={a} t={t} idioma={idioma} />}
      {modo === "corregir" && <Corregir a={a} t={t} onListo={listo} onCancelar={() => setModo("ver")} />}
      {modo === "anular" && <Anular a={a} t={t} onListo={listo} onCancelar={() => setModo("ver")} />}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {a.estado !== "anulada" && (
          <button type="button" onClick={bajar} disabled={bajando} className={BOTON} title={t("clientesVip.acciones.bajarTitulo")}>
            {bajando ? <Loader2 size={13} className="animate-spin" aria-hidden /> : <Download size={13} aria-hidden />}
            {t("clientesVip.acciones.bajar")}
          </button>
        )}
        {(a.puede_editar || a.puede_rehacer) && modo === "ver" && (
          <button type="button" onClick={() => setModo("corregir")} className={BOTON}>
            <Pencil size={13} aria-hidden />{t("clientesVip.acciones.corregir")}
          </button>
        )}
        {a.puede_anular && modo === "ver" && (
          <button type="button" onClick={() => setModo("anular")} className={BOTON}>
            <Ban size={13} aria-hidden />{t("clientesVip.acciones.anular")}
          </button>
        )}
        <span className={`text-xs ${NOTA}`}>
          {a.creada_por ? t("clientesVip.acciones.registradaPor", { quien: a.creada_por, fecha: fechaCorta(a.creada) })
            : t("clientesVip.acciones.registrada", { fecha: fechaCorta(a.creada) })}
        </span>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-400">{error}</p>}
    </li>
  );
}

/** La sección. `datos`: lo que manda /clientes-vip/acciones (null mientras llega). */
export default function Acciones({ datos, error, filtrado, onRecargar, onNueva }: {
  datos: AccionesVip | null; error: string | null; filtrado: boolean; onRecargar: () => void
  /** «Registrar una acción» (abre la ventana para elegir a quién se le hizo). Sin él, no va el botón. */
  onNueva?: () => void
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const rendimiento = rendimientoEn(t, datos?.rendimiento);
  return (
    <Seccion id="acciones" titulo={t("clientesVip.acciones.titulo")} frase={t("clientesVip.acciones.frase")} tituloOculto>
      {/* Registrar lo que se hizo, a quién y cuándo (Ivan, 28/12/2026: «llevar registro de las acciones tomadas y con
          quién se tomaron»). También desde cada grupo de «¿Qué podemos hacer?». */}
      {onNueva && (
        <button type="button" onClick={onNueva} aria-haspopup="dialog"
                className="btn-primary inline-flex min-h-[44px] items-center gap-2 px-4 text-sm md:min-h-[40px]">
          <ClipboardPlus size={16} aria-hidden /> {t("clientesVip.acciones.nueva")}
        </button>
      )}
      {filtrado && <NoSeFiltra enLinea motivo={t("clientesVip.acciones.noSeFiltra")} />}
      {error ? (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}{" "}
          <button type="button" onClick={onRecargar} className="font-medium underline underline-offset-2">{t("clientesVip.acciones.reintentar")}</button>
        </p>
      ) : !datos ? (
        <p className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden />{t("clientesVip.acciones.cargando")}</p>
      ) : datos.preparando ? (
        <p className={`${CAJA} p-5 text-sm text-slate-600 dark:text-slate-300`}>{t("clientesVip.acciones.preparando")}</p>
      ) : !datos.acciones.length ? (
        <p className={`${CAJA} p-5 text-sm text-slate-600 dark:text-slate-300`}>{t("clientesVip.acciones.vacio")}</p>
      ) : (
        <>
          {rendimiento && (
            <div className={`${CAJA} flex flex-wrap items-start justify-between gap-3 p-4`}>
              <div className="min-w-0 text-sm text-slate-700 dark:text-slate-200">
                <p>{rendimiento}</p>
                {datos.rendimiento.todas?.distintas && <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.rendimientoDistintas")}</p>}
                {!!datos.rendimiento.juntas && (
                  <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.rendimientoJuntas", { n: numero(datos.rendimiento.juntas) })}</p>
                )}
              </div>
              <Estimacion />
            </div>
          )}
          <ul className="grid gap-3 lg:grid-cols-2">
            {datos.acciones.map((a) => <TarjetaDeAccion key={a.id} a={a} onCambio={onRecargar} />)}
          </ul>
        </>
      )}
      {/* Cómo se mide (la regla): cerrado, a un clic (28/12/2026: nada de párrafos explicativos largos a la vista). */}
      <Plegable plano id="como-se-mide" titulo={t("clientesVip.tablero.acciones.comoSeMide")}>
        <div className="max-w-4xl space-y-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          <p>{t("clientesVip.acciones.regla")}</p>
          <p>{t("clientesVip.acciones.reglaMeses")}</p>
        </div>
      </Plegable>
    </Seccion>
  );
}
