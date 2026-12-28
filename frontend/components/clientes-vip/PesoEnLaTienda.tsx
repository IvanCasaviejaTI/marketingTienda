"use client";
// El peso de los VIP en la venta de la tienda (etapa 6, tarjeta #15 de Fidelidad, 22/12/2026). Tres lugares, con un
// solo pedido guardado en el proveedor (GET /tienda/peso, una vez por mes y vuelta):
//  - el cuarto indicador del Resumen (antes un «Acá va» fijo), con el link a Análisis › ¿Cómo nos fue?;
//  - la tarjeta «Peso en la tienda» de ¿Cómo nos fue?: el % del mes (o, si la tienda vino con IVA, «entre X% y Y%» con
//    «Estimación» y la regla al pie), la variación en puntos contra el mismo mes del año anterior (el rango, siempre
//    en orden) y la frase; si un año vino con IVA y el otro no, el aviso en lugar de la frase;
//  - la ventana «Peso por categoría y sucursal», con lo que no cruza en una nota debajo de cada tabla.
// Sin la venta de la tienda, el «Acá va» del servidor. Con el filtro general, la nota: no se filtra (la venta de la
// tienda viene sin cliente). Textos en clientesVip.etapa6.peso (es, en y pt); lo del servidor, tal cual.
//
// Lo que encontraron la prueba y la revisión (23/12/2026):
//  - si un año vino con IVA y el otro sin IVA, no hay variación (el servidor ya no la arma): el aviso va en su lugar,
//    también en el indicador del Resumen (antes la variación y, abajo, «No se compara…»);
//  - el indicador del Resumen, con el filtro puesto, dice que es de todos los VIP (estaba al lado de tres filtrados);
//  - la variación, como la de los otros tres indicadores («▼ 1,8 puntos vs nov 25»);
//  - «Estimación», también si el rango sale solo del año anterior;
//  - si falla el pedido, el error con «Reintentar» (antes, adentro de una caja de «Acá va», como si faltara un dato).
import { Loader2, Table2 } from "lucide-react";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { mesEn } from "@/lib/clientes-vip/filtro";
import { mesCorto, numero, plata, type CruceVip, type PesoEnLaTiendaVip } from "@/lib/clientes-vip/tipos";
import { enOrden, pesoDelMes, textoDeLaVariacion, textoDelPeso } from "@/lib/clientes-vip/etapa6";
import type { Gestion } from "@/lib/clientes-vip/gestion";
import { CAJA, TITULO } from "./Piezas";
import { NoSeFiltra } from "./Gestion";
import EnlaceVip from "./EnlaceVip";
import { AcaVaDelServidor, AlPie, BOTON_CHICO, EstadoDelCalculo, FUERTE, LINK, NOTA, RotuloEstimacion, TEXTO } from "./Etapa6Piezas";
import { useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.peso";

type FilaDelPeso = PesoEnLaTiendaVip["meses"][number];

/** Si el peso del mes es una estimación: la tienda de este mes vino con IVA o el rango de la variación sale del año
 *  anterior (con IVA). Antes miraba solo el de este mes. Pura. */
function esEstimacion(fila: FilaDelPeso): boolean {
  return !!fila.rango || !!fila.variacion_puntos?.rango;
}

/** La variación en puntos como la de los otros indicadores: «▼ 1,8 puntos vs nov 25» y, si hay, el rango. */
function VariacionDelPeso({ fila, anterior }: { fila: FilaDelPeso; anterior: string }) {
  const { t } = useVip();
  const v = fila.variacion_puntos;
  if (!v) return null;
  const sube = v.valor >= 0;
  const [a, b] = v.rango ? enOrden(v.rango) : [null, null];
  return (
    <p className="mt-1 text-xs tabular-nums">
      <span className={sube ? "text-emerald-700 dark:text-emerald-400" : "text-red-700 dark:text-red-400"}>
        <span aria-hidden>{sube ? "▲" : "▼"}</span> {t("clientesVip.etapa6.puntos", { n: numero(Math.abs(v.valor), 1) })}
      </span>
      <span className={NOTA}> {t(`${K}.vs`, { mes: mesCorto(anterior) })}</span>
      {a !== null && b !== null && <span className={`block ${NOTA}`}>{t("clientesVip.etapa6.entre", { a: numero(a, 1), b: numero(b, 1) })}</span>}
    </p>
  );
}

/** El cuarto indicador del Resumen: el peso del mes del informe, o el «Acá va» del servidor. */
export function IndicadorDelPeso({ g }: { g: Gestion }) {
  const { t, hay, e6 } = useVip();
  const p = e6.peso;
  const d = p.datos;
  if (!d && !p.error) {
    return (
      <div className={`${CAJA} flex min-w-0 items-center gap-2 p-4 text-sm ${NOTA}`} role="status">
        <Loader2 size={14} className="animate-spin" aria-hidden /> {t(`${K}.titulo`)}
      </div>
    );
  }
  if (!d) {
    // Un error no es un dato que falta: el error, con «Reintentar».
    return (
      <div className={`${CAJA} flex min-w-0 flex-col gap-2 p-4`}>
        <p className={`text-xs ${NOTA}`}>{t(`${K}.titulo`)}</p>
        <EstadoDelCalculo que="error" error={p.error} onReintentar={e6.reintentarPeso} />
      </div>
    );
  }
  if (d.aca_va) return <AcaVaDelServidor compacto titulo={t(`${K}.titulo`)} texto={d.aca_va} clave={d.aca_va_clave} />;
  const fila = pesoDelMes(d.meses, g.mes);
  if (!fila) {
    return <AcaVaDelServidor compacto titulo={t(`${K}.titulo`)} texto={t(`${K}.sinElMes`, { mes: mesCorto(g.mes), hasta: mesCorto(d.meses[d.meses.length - 1].mes) })} />;
  }
  return (
    <div className={`${CAJA} flex min-w-0 flex-col p-4`}>
      <div className="flex items-start justify-between gap-2">
        <p className={`text-xs ${NOTA}`}>{t(`${K}.indicador`, { mes: mesCorto(g.mes) })}</p>
        {esEstimacion(fila) && <RotuloEstimacion />}
      </div>
      <p className={`mt-1 text-xl font-semibold sm:text-2xl ${FUERTE}`}>{textoDelPeso(t, fila)}</p>
      {fila.aviso ? <p className="mt-1 text-xs leading-snug text-amber-800 dark:text-amber-300">{t(`${K}.noSeCompara`)}</p>
        : <VariacionDelPeso fila={fila} anterior={g.anterior} />}
      {/* Al lado de tres indicadores filtrados: este es de todos los VIP (antes no lo decía). */}
      {hay && <p className={`mt-1 text-xs leading-snug ${NOTA}`}>{t(`${K}.deTodos`)}</p>}
      <EnlaceVip a="analisis" ancla="como-nos-fue" className={`mt-auto pt-2 text-xs ${LINK}`}>{t("clientesVip.pagina.irA", { parte: t("clientesVip.pagina.partes.como-nos-fue") })}</EnlaceVip>
    </div>
  );
}

/** La tarjeta «Peso en la tienda» de Análisis › ¿Cómo nos fue? */
export function TarjetaDelPeso({ g }: { g: Gestion }) {
  const v = useVip();
  const { t, idioma, hay, e6 } = v;
  const p = e6.peso;
  const d = p.datos;
  const titulo = t(`${K}.titulo`);
  if (!d) {
    return (
      <section className={`${CAJA} flex min-w-0 flex-col p-5`}>
        <h3 className={TITULO}>{titulo}</h3>
        {p.error ? <div className="mt-3"><EstadoDelCalculo que="error" error={p.error} onReintentar={e6.reintentarPeso} /></div>
          : <p role="status" className={`mt-3 flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden />{t("clientesVip.etapa6.trayendo")}</p>}
      </section>
    );
  }
  if (d.aca_va) return <AcaVaDelServidor titulo={titulo} texto={d.aca_va} clave={d.aca_va_clave} />;
  const fila = pesoDelMes(d.meses, g.mes);
  if (!fila) {
    return <AcaVaDelServidor titulo={titulo} texto={t(`${K}.sinElMes`, { mes: mesEn(g.mes, idioma), hasta: mesEn(d.meses[d.meses.length - 1].mes, idioma) })} />;
  }
  const variacion = textoDeLaVariacion(t, fila.variacion_puntos);
  // El detalle por categoría y sucursal es el del mes que devolvió el servidor: el botón, solo si es el de este informe.
  const hayDetalle = d.mes === g.mes && !!d.detalle;
  return (
    <section className={`${CAJA} flex min-w-0 flex-col p-5`} aria-labelledby="peso-titulo">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 id="peso-titulo" className={TITULO}>{titulo}</h3>
          <p className={`mt-0.5 text-xs leading-relaxed ${NOTA}`}>{t(`${K}.sub`, { mes: mesEn(g.mes, idioma) })}</p>
        </div>
        {esEstimacion(fila) && <RotuloEstimacion />}
      </div>
      <p className={`mt-4 text-3xl font-semibold ${FUERTE}`}>{textoDelPeso(t, fila)}</p>
      <p className={`mt-1 text-sm ${NOTA}`}>
        {t(fila.con_iva ? `${K}.deLaTiendaConIva` : `${K}.deLaTienda`, { vip: plata(fila.venta_vip), tienda: plata(fila.venta_tienda) })}
      </p>
      {/* Si un año vino con IVA y el otro sin IVA, no se compara: el aviso va en lugar de la variación y de la frase. */}
      {fila.aviso ? <p className="mt-3 text-sm text-amber-800 dark:text-amber-300">{textoServidor(t, fila.aviso, fila.aviso_clave)}</p> : (
        <>
          {variacion && <p className={`mt-3 text-sm tabular-nums ${TEXTO}`}>{t(`${K}.contraElAnio`, { variacion })}</p>}
          {fila.frase && <p className={`mt-1 text-sm leading-relaxed ${TEXTO}`}>{fila.frase}</p>}
        </>
      )}
      {hay && <NoSeFiltra enLinea className="mt-3" motivo={t(`${K}.noSeFiltra`)} />}
      {hayDetalle && (
        <div className="mt-4">
          <button type="button" onClick={() => v.setViendoPeso(true)} className={BOTON_CHICO}>
            <Table2 size={14} aria-hidden /> {t(`${K}.verDetalle`)}
          </button>
        </div>
      )}
      {(esEstimacion(fila) || d.regla) && (
        <AlPie>
          {d.regla && <p>{textoServidor(t, d.regla, d.regla_clave)}</p>}
          {d.aviso && <p>{d.aviso}</p>}
        </AlPie>
      )}
    </section>
  );
}

/** Una tabla del detalle (por categoría o por sucursal), de mayor a menor, con lo que no cruza en una nota debajo. En
 *  el celular, cada fila es un bloque. */
function TablaDelCruce({ titulo, cruce }: { titulo: string; cruce: CruceVip }) {
  const { t } = useVip();
  const filas = [...cruce.filas].sort((a, b) => (b.pct ?? -1) - (a.pct ?? -1));
  const noVip = cruce.no_cruzan.vip;
  const noTienda = cruce.no_cruzan.tienda;
  return (
    <section className="min-w-0">
      <h3 className={`text-sm font-semibold ${FUERTE}`}>{titulo}</h3>
      <div className={`mt-2 hidden grid-cols-[minmax(0,1fr)_7rem_9rem] gap-3 border-b border-slate-200 pb-1.5 text-xs md:grid dark:border-slate-700 ${NOTA}`}>
        <span>{t(`${K}.col.valor`)}</span><span className="text-right">{t(`${K}.col.vip`)}</span><span className="text-right">{t(`${K}.col.peso`)}</span>
      </div>
      <ul className="divide-y divide-slate-100 dark:divide-slate-800">
        {filas.map((f) => (
          <li key={f.valor} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-0.5 py-2 text-sm md:grid-cols-[minmax(0,1fr)_7rem_9rem]">
            <span className={`min-w-0 break-words ${TEXTO}`}>{f.valor}</span>
            <span className={`hidden text-right tabular-nums md:block ${NOTA}`}>{plata(f.vip)}</span>
            <span className={`text-right tabular-nums font-medium ${FUERTE}`}>{textoDelPeso(t, f)}</span>
            <span className={`col-span-2 text-xs md:hidden ${NOTA}`}>{t(`${K}.ventaVip`, { plata: plata(f.vip) })}</span>
          </li>
        ))}
      </ul>
      {(noVip.length > 0 || noTienda.length > 0) && (
        <div className={`mt-2 space-y-1 text-xs leading-relaxed ${NOTA}`}>
          {noVip.length > 0 && <p>{t(`${K}.noCruzanVip`, { lista: noVip.map((x) => `${x.valor} (${x.pct_de_la_venta_vip === null ? "—" : `${numero(x.pct_de_la_venta_vip, 1)}%`})`).join(", ") })}</p>}
          {noTienda.length > 0 && <p>{t(`${K}.noCruzanTienda`, { lista: noTienda.map((x) => `${x.valor} (${x.pct_de_la_venta_tienda === null ? "—" : `${numero(x.pct_de_la_venta_tienda, 1)}%`})`).join(", ") })}</p>}
        </div>
      )}
    </section>
  );
}

/** Lo de adentro de la ventana «Peso por categoría y sucursal». */
export function PesoPorCategoria() {
  const { t, idioma, e6 } = useVip();
  const d = e6.peso.datos;
  const det = d?.detalle;
  if (!d || !det || !d.mes) return <p className={`text-sm ${NOTA}`}>{t("clientesVip.etapa6.trayendo")}</p>;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className={`text-sm ${TEXTO}`}>{t(`${K}.ventana.bajada`, { mes: mesEn(d.mes, idioma) })}</p>
        {d.es_estimacion && <RotuloEstimacion />}
      </div>
      <TablaDelCruce titulo={t(`${K}.ventana.categoria`)} cruce={det.categoria} />
      {det.sucursal ? <TablaDelCruce titulo={t(`${K}.ventana.sucursal`)} cruce={det.sucursal} />
        : <p className={`text-sm ${NOTA}`}>{t(`${K}.ventana.sinSucursal`)}</p>}
      {d.regla && <AlPie><p>{textoServidor(t, d.regla, d.regla_clave)}</p></AlPie>}
    </div>
  );
}
