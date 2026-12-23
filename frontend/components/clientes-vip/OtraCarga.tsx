"use client";
// Las cargas nuevas de la etapa 6 (22/12/2026), adentro de la ventana «Cargar archivo»: sexo y edad, cédulas, la venta
// de la tienda, la de todos los clientes, Loyalty y el catálogo de marca propia. Pasos: elegir el archivo (con las
// opciones de cada tipo) → leyendo (en el lector aparte, lector.worker.ts, con el avance y «Cancelar») → revisar (los
// avisos y lo que no entra; si faltan columnas, cuáles) → «Subir», el único botón principal → subiendo (la ventana queda
// trabada) → listo. Los errores del servidor (400 con el número de fila, 409, 503 y 507) van tal cual.
//
// Se lee en la computadora y se sube solo lo necesario (lib/clientes-vip/otras-cargas.ts): de la fecha de nacimiento,
// el año; de la venta de todos los clientes, el resumen por trimestre. Si el archivo de sexo y edad trae la cédula, al
// terminar ofrece subirla también («Cédulas», con el mismo flujo). Textos en clientesVip.etapa6.otraCarga (es, en y
// pt); los avisos de la lectura y lo que manda el servidor, tal cual.
//
// Lo que encontraron la prueba y la revisión (23/12/2026):
//  - el foco no se pierde: «¿Qué vas a cargar?» lo pone CargarArchivo, siempre en el mismo lugar (antes, al cambiar de
//    opción, el radio se desmontaba y el foco caía a la página); al pasar de un paso a otro («Subir», «Elegir otro»,
//    «Probar de nuevo»), el foco va al título del paso nuevo, y el avance y el «Listo» se anuncian (role=status);
//  - «Listo» ofrece «Cargar otro archivo» y «Cerrar» (antes, ningún botón);
//  - las cédulas dicen «Con cédula: N de los M clientes VIP»; un archivo equivocado dice qué falta con palabras y en
//    el idioma de la pantalla; lo que ya dice un aviso no se repite como contador; lo que es solo información va sin
//    el triángulo de advertencia.
import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, FileUp, Info, Loader2 } from "lucide-react";
import { clientesVipEtapa6Api } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { tandas, type OtraCargaLeida } from "@/lib/clientes-vip/otras-cargas";
import type { MensajeDelLector, PedidoAlLector } from "@/lib/clientes-vip/lector.worker";
import { TOPE_POR_DEFECTO, topeValido, type TipoDeArchivo } from "@/lib/clientes-vip/etapa6";
import { numero } from "@/lib/clientes-vip/tipos";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { cargaTrabada } from "@/lib/clientes-vip/herramientas";
import { BOTON_CHICO, FUERTE, NOTA, TEXTO } from "./Etapa6Piezas";
import { useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.otraCarga";

type Paso =
  | { tipo: "elegir" }
  | { tipo: "leyendo"; nombre: string; leido: number; total: number }
  | { tipo: "revisar"; archivo: string; r: OtraCargaLeida }
  | { tipo: "subiendo"; hecho: number; total: number }
  | { tipo: "listo"; archivo: string; r: OtraCargaLeida; resultado: Record<string, unknown> }
  | { tipo: "error"; mensaje: string };

/** Lo que pasa a «documentos» cuando el archivo de sexo y edad trae la cédula. */
function cedulasDe(r: OtraCargaLeida): OtraCargaLeida | null {
  if (!r.documentos?.length) return null;
  return {
    tipo: "documentos", filas: r.documentos, opciones: { columnas: ["id_cliente", "cedula"] }, cierre: {},
    filasDelArchivo: r.documentos.length, contadores: { clientes: r.documentos.length }, avisos: [], columnas: {},
  };
}

/** Los contadores que ya dice un aviso (no se repiten: «Fecha de nacimiento que no se leyó: 12» y «12 fechas… no se
 *  pudieron leer»). */
const YA_LO_DICE_UN_AVISO = new Set(["fecha_no_leida", "mes_no_leido", "filas_de_total", "sin_categoria"]);

export default function OtraCarga({ tipo, onEnElegir, onOcupado, onCerrar }: {
  tipo: TipoDeArchivo
  /** Si está en el paso de elegir (la ventana muestra «¿Qué vas a cargar?» solo ahí). */
  onEnElegir?: (si: boolean) => void
  onOcupado?: (si: boolean) => void
  /** «Cerrar» en el «Listo». */
  onCerrar?: () => void
}) {
  const v = useVip();
  const { t } = v;
  const [paso, setPaso] = useState<Paso>({ tipo: "elegir" });
  // Al cambiar de paso (no al abrir), el foco va al título del paso nuevo: el botón que se tocó ya no está.
  const titulo = useRef<HTMLElement | null>(null);
  const primerPaso = useRef(true);
  useEffect(() => {
    if (primerPaso.current) { primerPaso.current = false; return; }
    if (paso.tipo !== "elegir") titulo.current?.focus();
  }, [paso.tipo]);
  const enfocar = (el: HTMLElement | null) => { titulo.current = el; };
  const [opciones, setOpciones] = useState({ reemplazar: false, conIva: false, tope: String(TOPE_POR_DEFECTO) });
  const [arrastrando, setArrastrando] = useState(false);
  const lector = useRef<Worker | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const ocupado = cargaTrabada(paso.tipo);
  useEffect(() => { onOcupado?.(ocupado); }, [ocupado, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);
  useEffect(() => { onEnElegir?.(paso.tipo === "elegir"); }, [paso.tipo, onEnElegir]);
  useEffect(() => () => lector.current?.terminate(), []);

  const tope = topeValido(opciones.tope);
  const opcionesDelTipo = (): Record<string, unknown> =>
    tipo === "persona" ? { reemplazar: opciones.reemplazar }
      : tipo === "tienda" ? { con_iva: opciones.conIva }
      : tipo === "todos" ? { tope: tope ?? TOPE_POR_DEFECTO } : {};

  function cancelar() { lector.current?.terminate(); lector.current = null; setPaso({ tipo: "elegir" }); }

  function leer(archivo: File) {
    lector.current?.terminate();
    const w = new Worker(new URL("../../lib/clientes-vip/lector.worker.ts", import.meta.url));
    lector.current = w;
    setPaso({ tipo: "leyendo", nombre: archivo.name, leido: 0, total: archivo.size });
    w.onmessage = (e: MessageEvent<MensajeDelLector>) => {
      const m = e.data;
      if (m.tipo === "avance") setPaso({ tipo: "leyendo", nombre: archivo.name, leido: m.leido, total: m.total });
      else if (m.tipo === "otraLista") { setPaso({ tipo: "revisar", archivo: archivo.name, r: m.leida }); w.terminate(); }
      else if (m.tipo === "error") {
        // Si faltan columnas, con palabras y en el idioma de la pantalla (antes «id_cliente», solo en castellano).
        const mensaje = m.faltan?.length ? t(`${K}.faltanColumnas`, {
          columnas: m.faltan.map((f) => f.split(" o ").map((c) => t(`${K}.columna.${c}`, { defaultValue: c })).join(t(`${K}.o`))).join(t(`${K}.y`)),
          tipo: t(`${K}.tipo.${tipo}.nombre`),
        }) : m.mensaje;
        setPaso({ tipo: "error", mensaje });
        w.terminate();
      }
    };
    w.onerror = () => setPaso({ tipo: "error", mensaje: t(`${K}.noLeyo`) });
    const pedido: PedidoAlLector = { archivo, otra: { tipo, opciones: opcionesDelTipo() } };
    w.postMessage(pedido);
  }

  async function subir(archivo: string, r: OtraCargaLeida) {
    const lotes = tandas(r.filas);
    setPaso({ tipo: "subiendo", hecho: 0, total: lotes.length + 2 });
    try {
      const { data: c } = await clientesVipEtapa6Api.empezar({
        tipo: r.tipo, archivo, filas_archivo: r.filasDelArchivo, filas: r.filas.length, opciones: r.opciones });
      setPaso({ tipo: "subiendo", hecho: 1, total: lotes.length + 2 });
      for (let i = 0; i < lotes.length; i++) {
        await clientesVipEtapa6Api.tanda(c.id, lotes[i].desde, lotes[i].filas);
        setPaso({ tipo: "subiendo", hecho: i + 2, total: lotes.length + 2 });
      }
      const { data: resultado } = await clientesVipEtapa6Api.terminar(c.id, r.cierre);
      setPaso({ tipo: "listo", archivo, r, resultado });
      v.e6.despuesDeOtraCarga(r.tipo as TipoDeArchivo);
    } catch (e) {
      // 400 (con el número de fila), 409, 503 y 507: el texto del servidor, tal cual.
      setPaso({ tipo: "error", mensaje: extractErrorDetail(e, t(`${K}.noSubio`)) });
    }
  }

  const CASILLA = `flex min-h-[44px] items-start gap-2 text-sm md:min-h-0 ${TEXTO}`;
  // Lo que se anuncia (lector de pantalla) al pasar de paso: leyendo, subiendo y el «Listo». El error va con role=alert.
  const anuncio = paso.tipo === "leyendo" ? t(`${K}.leyendo`, { nombre: paso.nombre })
    : paso.tipo === "subiendo" ? t(`${K}.subiendo`, { hecho: paso.hecho, total: paso.total })
    : paso.tipo === "listo" ? t(`${K}.listo`, { tipo: t(`${K}.tipo.${paso.r.tipo}.nombre`) }) : "";
  return (
    <section aria-label={t(`${K}.tipo.${tipo}.nombre`)} className="space-y-4">
      <p role="status" aria-live="polite" className="sr-only">{anuncio}</p>
      {paso.tipo === "elegir" && (
        <>
          {/* Las opciones de cada tipo, antes de leer (cambian lo que se lee). */}
          {tipo === "persona" && (
            <label className={CASILLA}>
              <input type="checkbox" className="mt-0.5" checked={opciones.reemplazar} onChange={(e) => setOpciones({ ...opciones, reemplazar: e.target.checked })} />
              <span>{t(`${K}.reemplazar`)}<span className={`block text-xs ${NOTA}`}>{t(`${K}.reemplazarAyuda`)}</span></span>
            </label>
          )}
          {tipo === "tienda" && (
            <label className={CASILLA}>
              <input type="checkbox" className="mt-0.5" checked={opciones.conIva} onChange={(e) => setOpciones({ ...opciones, conIva: e.target.checked })} />
              <span>{t(`${K}.conIva`)}<span className={`block text-xs ${NOTA}`}>{t(`${K}.conIvaAyuda`)}</span></span>
            </label>
          )}
          {tipo === "todos" && (
            <label className={`block text-sm ${TEXTO}`}>
              {t(`${K}.tope`)}
              <input inputMode="numeric" value={opciones.tope} onChange={(e) => setOpciones({ ...opciones, tope: e.target.value })}
                     className="mt-1 block min-h-[44px] w-40 rounded-md border border-slate-300 bg-white px-3 text-base text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 md:min-h-[40px] md:text-sm" />
              <span className={`mt-1 block text-xs ${tope === null ? "text-amber-800 dark:text-amber-300" : NOTA}`}>{t(tope === null ? `${K}.topeInvalido` : `${K}.topeAyuda`)}</span>
            </label>
          )}
          <div onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }} onDragLeave={() => setArrastrando(false)}
               onDrop={(e) => { e.preventDefault(); setArrastrando(false); const f = e.dataTransfer.files?.[0]; if (f && tope !== null) leer(f); }}
               className={`rounded-md border-2 border-dashed px-6 py-8 text-center transition-colors ${arrastrando ? "border-slate-500 bg-slate-50 dark:bg-slate-800" : "border-slate-200 dark:border-slate-700"}`}>
            <FileUp size={20} className="mx-auto mb-2 text-slate-400" aria-hidden />
            <p className={`text-sm ${TEXTO}`}>{t(`${K}.arrastrar`)}</p>
            <button type="button" onClick={() => input.current?.click()} disabled={tope === null} className="btn-primary mx-auto mt-2 min-h-[44px] text-sm md:min-h-[40px]">{t(`${K}.elegir`)}</button>
            <input ref={input} type="file" accept=".xlsx,.xlsm,.csv,.txt,.tsv,.zip" className="hidden"
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) leer(f); e.target.value = ""; }} />
            <p className={`mt-3 text-xs ${NOTA}`}>{t(`${K}.seLeeAca`)}</p>
          </div>
        </>
      )}

      {paso.tipo === "leyendo" && (
        <div className="py-2">
          <p ref={enfocar} tabIndex={-1} className={`flex items-center gap-2 text-sm outline-none ${TEXTO}`}><Loader2 size={15} className="animate-spin" aria-hidden />{t(`${K}.leyendo`, { nombre: paso.nombre })}</p>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div className="h-full bg-slate-700 transition-[width] duration-150 dark:bg-slate-300" style={{ width: `${Math.min(100, (100 * paso.leido) / Math.max(1, paso.total))}%` }} />
          </div>
          <button type="button" onClick={cancelar} className={`mt-3 ${BOTON_CHICO}`}>{t(`${K}.cancelar`)}</button>
        </div>
      )}

      {paso.tipo === "revisar" && (() => {
        const r = paso.r;
        const contadores = Object.entries(r.contadores).filter(([k, n]) => n > 0 && !(YA_LO_DICE_UN_AVISO.has(k) && r.avisos.length));
        return (
          <div className="space-y-4">
            <p ref={enfocar} tabIndex={-1} className={`text-base font-semibold outline-none ${FUERTE}`}>{t(`${K}.revisar`, { tipo: t(`${K}.tipo.${r.tipo}.nombre`) })}</p>
            <p className={`text-sm ${TEXTO}`}>{t(`${K}.filas`, { leidas: numero(r.filasDelArchivo), sube: numero(r.filas.length), archivo: paso.archivo })}</p>
            {Object.keys(r.columnas).length > 0 && (
              <p className={`text-xs ${NOTA}`}>{t(`${K}.columnas`, { columnas: Object.entries(r.columnas).map(([c, n]) => `${c} ← «${n}»`).join(", ") })}</p>
            )}
            {contadores.length > 0 && (
              <ul className={`space-y-0.5 text-sm ${TEXTO}`}>
                {contadores.map(([k, n]) => <li key={k}>{t(`${K}.contador.${k}`, { defaultValue: k })}: {numero(n)}</li>)}
              </ul>
            )}
            {r.avisos.length > 0 && (
              <ul className="space-y-1 text-sm text-amber-900 dark:text-amber-200">
                {r.avisos.map((a) => <li key={a} className="flex items-start gap-1.5"><AlertTriangle size={14} className="mt-0.5 shrink-0" aria-hidden /><span>{a}</span></li>)}
              </ul>
            )}
            {/* Solo información (qué hace la carga con lo que ya estaba): sin el triángulo. */}
            {(r.notas ?? []).length > 0 && (
              <ul className={`space-y-1 text-sm ${TEXTO}`}>
                {(r.notas ?? []).map((a) => <li key={a} className="flex items-start gap-1.5"><Info size={14} className="mt-0.5 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden /><span>{a}</span></li>)}
              </ul>
            )}
            {!r.filas.length && <p className="text-sm text-amber-800 dark:text-amber-300">{t(`${K}.ningunaFila`)}</p>}
            <div className="flex flex-wrap gap-2">
              {r.filas.length > 0 && (
                <button type="button" onClick={() => subir(paso.archivo, r)} className="btn-primary min-h-[44px] px-4 text-sm md:min-h-[40px]">{t(`${K}.subir`)}</button>
              )}
              <button type="button" onClick={() => setPaso({ tipo: "elegir" })} className={BOTON_CHICO}>{t(`${K}.otro`)}</button>
            </div>
          </div>
        );
      })()}

      {paso.tipo === "subiendo" && (
        <div className="py-2">
          <p ref={enfocar} tabIndex={-1} className={`flex items-center gap-2 text-sm outline-none ${TEXTO}`}><Loader2 size={15} className="animate-spin" aria-hidden />{t(`${K}.subiendo`, { hecho: paso.hecho, total: paso.total })}</p>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
            <div className="h-full bg-slate-700 transition-[width] duration-150 dark:bg-slate-300" style={{ width: `${(100 * paso.hecho) / paso.total}%` }} />
          </div>
          <p className={`mt-2 text-xs ${NOTA}`}>{t(`${K}.noCierres`)}</p>
        </div>
      )}

      {paso.tipo === "listo" && (() => {
        const x = paso.resultado;
        const cob = (x.cobertura ?? null) as Record<string, unknown> | null;
        const cedulas = paso.r.tipo === "persona" ? cedulasDe(paso.r) : null;
        return (
          <div className="flex items-start gap-3">
            <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" aria-hidden />
            <div className={`min-w-0 space-y-1.5 text-sm ${TEXTO}`}>
              <p ref={enfocar} tabIndex={-1} className={`font-semibold outline-none ${FUERTE}`}>{t(`${K}.listo`, { tipo: t(`${K}.tipo.${paso.r.tipo}.nombre`) })}</p>
              {paso.r.tipo === "persona" && (
                <>
                  {typeof x.aviso === "string" && <p>{x.aviso}</p>}
                  {typeof x.clientes_vip === "number" && (
                    <p>{t(`${K}.coberturaPersona`, { sexo: numero(Number(x.con_sexo)), edad: numero(Number(x.con_anio)), de: numero(x.clientes_vip) })}</p>
                  )}
                </>
              )}
              {paso.r.tipo === "loyalty" && cob && (
                <p>{t(`${K}.coberturaLoyalty`, { n: numero(Number(cob.meses_de_esta_carga)), total: numero(Number(cob.meses_en_total)),
                  desde: cob.desde ? mesEn(String(cob.desde), v.idioma) : "—", hasta: cob.hasta ? mesEn(String(cob.hasta), v.idioma) : "—" })}</p>
              )}
              {paso.r.tipo === "documentos" && typeof x.clientes_vip === "number" && (
                <p>{t(`${K}.coberturaDocumentos`, { n: numero(Number(x.clientes_vip_con_cedula)), de: numero(x.clientes_vip) })}</p>
              )}
              <p className={NOTA}>{t(`${K}.despues.${paso.r.tipo}`)}</p>
              <div className="flex flex-wrap gap-2 pt-2">
                {cedulas && (
                  <button type="button" onClick={() => setPaso({ tipo: "revisar", archivo: paso.archivo, r: cedulas })} className={BOTON_CHICO}>
                    {t(`${K}.subirCedulas`, { n: numero(cedulas.filas.length) })}
                  </button>
                )}
                {/* Seguir (otro archivo: Loyalty de otro año, que es lo que pide «¿Se quedan?») o cerrar. */}
                <button type="button" onClick={() => setPaso({ tipo: "elegir" })} className={BOTON_CHICO}>{t(`${K}.cargarOtro`)}</button>
                {onCerrar && <button type="button" onClick={onCerrar} className={BOTON_CHICO}>{t(`${K}.cerrar`)}</button>}
              </div>
            </div>
          </div>
        );
      })()}

      {paso.tipo === "error" && (
        <div className="flex items-start gap-3">
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-red-600" aria-hidden />
          <div className="text-sm">
            <p ref={enfocar} tabIndex={-1} role="alert" className={`outline-none ${TEXTO}`}>{paso.mensaje}</p>
            <button type="button" onClick={() => setPaso({ tipo: "elegir" })} className={`mt-3 ${BOTON_CHICO}`}>{t(`${K}.probar`)}</button>
          </div>
        </div>
      )}
    </section>
  );
}
