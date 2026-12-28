"use client";
// «Otros datos» (Datos, etapa 6, 22/12/2026): lo que suma la etapa 6, una fila por pieza (sexo y
// edad, cédulas, la venta de la tienda, la de todos los clientes, la regla, Loyalty, marca propia y la conexión a
// Salesforce). Cada fila dice su estado como puntito y palabra (Falta en gris; Cargado en verde; Parcial o Calculando
// en ámbar), quién lo pasa, la última carga (fecha en hora de Montevideo, filas y archivo), la cobertura en una línea
// y, si falta, el «Acá va» tal cual. La acción: «Cargar» abre Cargar archivo ya en ese tipo (solo con permiso de
// carga); la regla lleva a Selección › La regla; Salesforce, a Loyalty › En Salesforce. Abajo, cerrado, el historial
// de otras cargas: se pide recién cuando se abre.
//
// Lo pide al abrirse Datos (GET /etapa6/estado y GET /marca-propia/estado), una vez por vuelta (useEtapa6). La
// conexión a Marketing Cloud queda apagada hasta que Ivan carga sus variables en el servidor: la fila lo dice. Nada de
// la pantalla escribe en Marketing Cloud. Textos en clientesVip.etapa6.otrosDatos (es, en y pt).
//
// Lo que encontraron la prueba y la revisión (23/12/2026): sin números de tarjeta de la pizarra (quien mira no los
// conoce); los meses en palabras; la línea del catálogo de marca propia dice que el % es la parte de la venta que tiene
// el dato (y solo con el catálogo cargado); la regla deducida es «Deducida», en gris, con qué se usa mientras tanto (no
// «Parcial» al lado de un «Acá va»); y un cálculo que falló dice «Falló», con el motivo.
import { useEffect } from "react";
import { ArrowRight, FileUp } from "lucide-react";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { accionDeLaPieza, avisoDeLaPieza, coberturaEnUnaLinea, estadoDeLaPieza, fechaEnMontevideo, pct, piezasEnOrden } from "@/lib/clientes-vip/etapa6";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { numero, type PiezaEtapa6Vip } from "@/lib/clientes-vip/tipos";
import { CAJA } from "./Piezas";
import { AcaVaDelServidor, BOTON_CHICO, EstadoDelCalculo, FUERTE, NOTA, PuntoYPalabra, TEXTO } from "./Etapa6Piezas";
import { useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.otrosDatos";

function Fila({ p }: { p: PiezaEtapa6Vip }) {
  const v = useVip();
  const { t, idioma, carga, e6 } = v;
  const estado = estadoDeLaPieza(t, p.estado, p.clave);
  const accion = accionDeLaPieza(p.clave, carga);
  const cobertura = coberturaEnUnaLinea(t, p, idioma);
  const aviso = avisoDeLaPieza(p);
  const u = p.ultima;
  const fecha = fechaEnMontevideo(u?.fecha, idioma);
  const mp = p.clave === "marca_propia" ? e6.marcaPropia.datos : null;
  // Sin la conexión a Marketing Cloud, lo dice con sus palabras (lo prende Ivan); el texto del servidor nombra las
  // variables del servidor, que no le sirven a quien mira.
  const sinConectar = p.clave === "salesforce" && p.configurada === false;
  const reglaDeducida = p.clave === "regla" && p.estado === "parcial";
  const acaVa = sinConectar ? t(`${K}.sinConectar`) : reglaDeducida ? null : textoServidor(t, p.aca_va, p.aca_va_clave);
  const calculo = (p.calculo ?? null) as { error?: string | null } | null;
  return (
    <li className="grid gap-x-6 gap-y-2 py-4 md:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_auto] md:items-start">
      <div className="min-w-0">
        <p className={`text-sm font-semibold ${FUERTE}`}>{t(`${K}.nombre.${p.clave}`)}</p>
        <p className={`mt-0.5 text-xs ${NOTA}`}>{t(`${K}.quien.${p.clave}`)}</p>
        <div className="mt-1.5"><PuntoYPalabra color={estado.color} palabra={estado.palabra} /></div>
      </div>
      <div className={`min-w-0 space-y-1 text-sm ${TEXTO}`}>
        {u && (
          <p className="break-words">{t(`${K}.ultima`, { fecha: fecha ?? "—", filas: numero(u.filas), archivo: u.archivo })}</p>
        )}
        {/* La marca propia ya dice cuántos artículos en su línea (con la cobertura de la venta): no se repite. */}
        {cobertura && !(mp?.cobertura && mp.articulos > 0) && <p>{cobertura}</p>}
        {mp && mp.cobertura && mp.articulos > 0 && (
          <p>{t(`${K}.marcaPropia`, { n: numero(mp.articulos), mes: mesEn(mp.cobertura.mes, idioma), antes: pct(mp.cobertura.antes_pct), despues: pct(mp.cobertura.despues_pct) })}</p>
        )}
        {reglaDeducida && <p>{t(`${K}.reglaDeducida`)}</p>}
        {p.estado === "fallo" && <p className="text-red-700 dark:text-red-400">{t(`${K}.fallo`, { error: calculo?.error ?? "—" })}</p>}
        {aviso && <p className="text-amber-800 dark:text-amber-300">{t(`${K}.cambioLaClave`)}</p>}
        {acaVa && <AcaVaDelServidor enLinea texto={acaVa} />}
        {!u && !acaVa && !reglaDeducida && p.estado !== "cargado" && <p className={NOTA}>{t(`${K}.sinCarga`)}</p>}
      </div>
      <div className="md:pt-0.5">
        {accion?.tipo === "cargar" && (
          <button type="button" onClick={() => v.setCargando(accion.carga)} className={BOTON_CHICO}>
            <FileUp size={14} aria-hidden /> {t(`${K}.cargar`)}
          </button>
        )}
        {accion?.tipo === "ir" && (
          <button type="button" onClick={() => v.irAHerramienta(accion.herramienta, { ancla: accion.ancla })} className={BOTON_CHICO}>
            {t(`${K}.ir.${p.clave}`)} <ArrowRight size={14} aria-hidden />
          </button>
        )}
      </div>
    </li>
  );
}

function Historial() {
  const { t, idioma, e6 } = useVip();
  const h = e6.historial;
  return (
    <details className={`${CAJA} p-5`} onToggle={(e) => { if (e.currentTarget.open) e6.abrirHistorial(); }}>
      <summary className={`cursor-pointer text-sm font-semibold ${FUERTE}`}>{t(`${K}.historial`)}</summary>
      <div className="mt-3">
        {!h.datos && !h.error && <EstadoDelCalculo que="cargando" />}
        {h.error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{h.error}</p>}
        {h.datos && !h.datos.cargas.length && <p className={`text-sm ${NOTA}`}>{t(`${K}.historialVacio`)}</p>}
        {h.datos && h.datos.cargas.length > 0 && (
          <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
            {h.datos.cargas.map((c) => (
              <li key={c.id} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 py-2">
                <span className={`min-w-0 break-words ${TEXTO}`}>
                  {t(`${K}.nombre.${c.tipo}`, { defaultValue: c.tipo })} <span className={NOTA}>· {c.archivo}</span>
                </span>
                <span className={`text-xs ${NOTA}`}>
                  {t(`${K}.estadoCarga.${c.estado}`)} · {t(`${K}.filas`, { n: numero(c.filas) })}
                  {c.terminada || c.creada ? ` · ${fechaEnMontevideo(c.terminada ?? c.creada, idioma)}` : ""}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

export default function OtrosDatos() {
  const { t, e6 } = useVip();
  const e = e6.estado;
  // «Qué falta» y la marca propia se piden cuando este bloque se dibuja (no al abrir Datos, que hoy no lo muestra).
  const { abrirOtrosDatos } = e6;
  useEffect(() => { abrirOtrosDatos(); }, [abrirOtrosDatos]);
  return (
    <div className="space-y-3">
      {!e.datos && !e.error && <EstadoDelCalculo que="cargando" />}
      {!e.datos && e.error && <EstadoDelCalculo que="error" error={e.error} onReintentar={e6.reintentarEstado} />}
      {e.datos && (
        <div className={`${CAJA} px-5 transition-opacity ${e.alDia ? "" : "opacity-60"}`}>
          <ul className="divide-y divide-slate-200 dark:divide-slate-700/80" aria-label={t(`${K}.titulo`)}>
            {piezasEnOrden(e.datos.piezas).map((p) => <Fila key={p.clave} p={p} />)}
          </ul>
        </div>
      )}
      <Historial />
    </div>
  );
}
