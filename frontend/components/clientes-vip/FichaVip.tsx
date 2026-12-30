"use client";
// La ficha de un cliente VIP, completa (30/12/2026). Ivan: «cada uno de los clientes tiene que estar detallado al 100%»,
// «hay que basarse en el comportamiento de cada uno de esos clientes». Se abre al tocar un cliente en cualquier parte de
// Clientes VIP y contesta, en este orden:
//   cómo está (un solo estado, con el motivo de cada alerta y qué ofrecerle) · quién es · cuánto vale y cuánto deja de
//   gastar · su ritmo · su venta mes a mes con los años superpuestos · qué categorías subieron, bajaron o dejó · cómo
//   compran los que gastan parecido · qué ofrecerle · las acciones que se le hicieron y si volvió · Loyalty y Salesforce.
//
// Antes tenía tres medidas de riesgo juntas (un estado, un puntaje de 0 a 100 y la probabilidad de Valentina) y un
// recuadro que explicaba cómo leerlas: Ivan pidió una sola, con su motivo. La probabilidad queda para el análisis de
// Valentina. Los números salen del servidor (backend/app/services/clientes_vip_alertas.py) y de los meses del cliente;
// lo que se calcula acá, en lib/clientes-vip/alertas.ts.
import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import Ventana from "@/components/ui/Ventana";
import type {
  ClienteVip, LoQueVeValentina, LoyaltyDeLaFichaVip, MesDeCliente, PerfilDelCliente, PersonaDeLaFichaVip, SalesforceDeLaFichaVip,
} from "@/lib/clientes-vip/tipos";
import { ejeDePlata, mesLargo, numero, plata } from "@/lib/clientes-vip/tipos";
import { canalDeLaFicha, etiquetaEn, mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { fechaCorta, type AccionDelCliente } from "@/lib/clientes-vip/acciones";
import {
  MATIZ_DEL_CLIENTE, MATIZ_DE_LA_ALERTA, despuesDeLaAccion, enTitulo, motivoEn, nombreDelMes, pesos, queHacerEn, ritmoDe,
  type AlertasDelCliente, type CategoriaDelCliente,
} from "@/lib/clientes-vip/alertas";
import type { Matiz } from "@/lib/clientes-vip/tablero";
import QueOfrecerle, { usePedidoDelCliente, useValentinaEnOfrecer } from "./QueOfrecerle";
import { Estimacion } from "./Gestion";
import GraficoPorAnios from "./GraficoPorAnios";
import { Animado, Chip, NOTA, TEXTO_2, TINTA, VerMas, matiz } from "./Tablero";

const K = "clientesVip.alertas";
const F = `${K}.ficha`;
type ConAlertas = Exclude<AlertasDelCliente, { aca_va: string }>;

type DatosDeLaFicha = {
  cliente: ClienteVip | null; perfil?: PerfilDelCliente | null; valentina: LoQueVeValentina | null; meses: MesDeCliente[]
  acciones?: AccionDelCliente[]; alertas?: AlertasDelCliente
  persona?: PersonaDeLaFichaVip | null; loyalty?: LoyaltyDeLaFichaVip | null; salesforce?: SalesforceDeLaFichaVip | null
};

function useT(): { t: Traducir; idioma: string } {
  const { t, i18n } = useTranslation();
  return { t: t as unknown as Traducir, idioma: i18n.language };
}

/** Una parte de la ficha, con su título. */
function Parte({ titulo, derecha, children, id }: { titulo: string; derecha?: ReactNode; children: ReactNode; id: string }) {
  return (
    <section aria-labelledby={id} className="mt-6 border-t border-slate-200 pt-5 dark:border-slate-700">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 id={id} className={`text-sm font-semibold ${TINTA}`}>{titulo}</h3>
        {derecha}
      </div>
      {children}
    </section>
  );
}

/** Un dato con su etiqueta y, si hace falta, una nota. */
function Dato({ etiqueta, children, nota, estimacion = false }: { etiqueta: string; children: ReactNode; nota?: ReactNode; estimacion?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className={`text-xs ${NOTA}`}>{etiqueta}</dt>
      <dd className={`mt-0.5 break-words font-medium tabular-nums ${TINTA}`}>{children}</dd>
      {nota && <dd className={`text-xs leading-snug ${NOTA}`}>{nota}</dd>}
      {estimacion && <dd className="mt-0.5"><Estimacion /></dd>}
    </div>
  );
}

export function FichaCliente({ id, ultimoMes, onCerrar }: { id: number; ultimoMes: string; onCerrar: () => void }) {
  const { t, idioma } = useT();
  const [datos, setDatos] = useState<DatosDeLaFicha | null>(null);
  const [error, setError] = useState<string | null>(null);
  // La etapa 5 del cliente sale a la vez (no espera a la ficha).
  usePedidoDelCliente(id);
  const valentinaEnOfrecer = useValentinaEnOfrecer(id);

  useEffect(() => {
    clientesVipApi.cliente(id).then(({ data }) => setDatos(data))
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el cliente.")));
  }, [id]);

  const a = datos?.alertas && !datos.alertas.aca_va ? datos.alertas as ConAlertas : null;
  return (
    // Arriba del botón de Valentina (en el celular tapaba el final de la ficha): lo hace el marco común.
    <Ventana titulo={t(`${F}.titulo`, { id })} onCerrar={onCerrar} ancho="grande"
             bajada={a?.puesto ? t(`${F}.puestoLargo`, { n: numero(a.puesto), de: numero(a.de) }) : undefined}>
      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      {!datos && !error && <div className="flex justify-center py-10"><Loader2 className="animate-spin text-slate-400" size={20} /></div>}
      {datos && (
        <>
          <ComoEsta a={a} acaVa={datos.alertas?.aca_va ? textoServidor(t, datos.alertas.aca_va, datos.alertas.aca_va_clave) : null} />
          <QuienEs datos={datos} a={a} />
          <CuantoVale datos={datos} a={a} ultimoMes={ultimoMes} />
          <SuRitmo datos={datos} a={a} ultimoMes={ultimoMes} />
          {datos.meses.length > 0 && (
            <Parte id={`anios-${id}`} titulo={t(`${F}.mesAMes`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.hastaElMes`, { mes: mesEn(ultimoMes, idioma) })}</span>}>
              <GraficoPorAnios meses={datos.meses.map((m) => ({ mes: m.mes, valor: Math.max(0, m.venta) }))} hasta={ultimoMes}
                               formato={pesos} eje={ejeDePlata(Math.max(0, ...datos.meses.map((m) => m.venta)))} etiqueta={t(`${F}.ventaDelCliente`)} />
            </Parte>
          )}
          {a && <QueCompra a={a} />}
          {a?.parecidos && <LosParecidos a={a} datos={datos} ultimoMes={ultimoMes} />}
          <QueOfrecerle id={id} />
          {datos.valentina && <LoQueVe v={datos.valentina} sinProxima={valentinaEnOfrecer} />}
          {/* Un servidor de antes no manda las acciones: entonces no va el bloque. */}
          {datos.acciones && <AccionesDelCliente acciones={datos.acciones} meses={datos.meses} ultimoMes={ultimoMes} />}
          <LoyaltyYSalesforce loyalty={datos.loyalty ?? null} salesforce={datos.salesforce ?? null} hayPersona={!!datos.persona} />
          <Parte id={`productos-${id}`} titulo={t(`${F}.productos`)}>
            <p className={`text-sm leading-relaxed ${TEXTO_2}`}>{t(`${F}.productosTexto`)}</p>
          </Parte>
        </>
      )}
    </Ventana>
  );
}

/** Cómo está: un solo estado y, si está en alerta, cada motivo con su plata y qué ofrecerle. */
function ComoEsta({ a, acaVa }: { a: ConAlertas | null; acaVa: string | null | undefined }) {
  const { t, idioma } = useT();
  if (!a) return acaVa ? <p className={`rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-700 dark:bg-slate-800/50 ${TEXTO_2}`}>{acaVa}</p> : null;
  const enAlerta = a.alertas.length > 0;
  return (
    <section aria-label={t(`${F}.comoEsta`)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <Chip m={MATIZ_DEL_CLIENTE[a.estado]} className="!text-sm">{t(`${K}.estado.${a.estado}`)}</Chip>
        <span className={`text-sm ${TEXTO_2}`}>
          {enAlerta && a.desde ? t(`${F}.desde`, { mes: mesEn(a.desde, idioma) }) : t(`${F}.explica.${a.estado}`, { promedio: pesos(a.promedio), ahora: pesos(a.ahora), mes: mesEn(a.mes, idioma), n: a.pausa })}
        </span>
      </div>
      {enAlerta && (
        <>
          <ul className="mt-3 space-y-2.5">
            {a.alertas.map((x) => (
              <li key={x.tipo} {...matiz(MATIZ_DE_LA_ALERTA[x.tipo])}
                  className="relative overflow-hidden rounded-lg border border-slate-200 bg-white py-3 pl-4 pr-3 dark:border-slate-700 dark:bg-slate-900">
                <span aria-hidden className="absolute inset-y-0 left-0 w-1 bg-[color:var(--m-marca)]" />
                <div className="flex flex-wrap items-baseline justify-between gap-x-4">
                  <p className="text-sm font-semibold text-[color:var(--m-texto)]">{t(`${K}.tipo.${x.tipo}`)}</p>
                  {!!x.plata && <p className={`text-sm font-semibold tabular-nums ${TINTA}`}>{t(`${F}.porMes`, { plata: pesos(x.plata) })}</p>}
                </div>
                <p className={`mt-1 text-sm leading-relaxed ${TINTA}`}>{motivoEn(t, idioma, x.tipo, x.datos, x.motivo)}</p>
                <p className={`mt-1 text-sm leading-relaxed ${TEXTO_2}`}><span className={NOTA}>{t(`${F}.queOfrecer`)} </span>{queHacerEn(t, x.tipo, x.datos, a.categoria_principal)}</p>
              </li>
            ))}
          </ul>
          <p className={`mt-2 text-xs ${NOTA}`}>{t(`${K}.sigueSiendoVip`)}</p>
        </>
      )}
      <Historia a={a} />
    </section>
  );
}

/** Cómo estuvo en cada mes guardado: un cuadradito por mes, con el color de la alerta que mandaba. */
function Historia({ a }: { a: ConAlertas }) {
  const { t, idioma } = useT();
  const meses = a.historia.slice(-12);
  if (meses.length < 2) return null;
  return (
    <div className="mt-4">
      <p className={`text-xs ${NOTA}`}>{t(`${F}.historia`)}</p>
      <ul className="mt-1.5 flex flex-wrap gap-1">
        {meses.map((m) => {
          const tipo = m.tipos[0];
          const texto = `${mesEn(m.mes, idioma)}: ${tipo ? m.tipos.map((x) => t(`${K}.tipo.${x}`)).join(", ") : t(`${F}.sinAlertas`)}`;
          return (
            <li key={m.mes} {...matiz(tipo ? MATIZ_DE_LA_ALERTA[tipo] : "gris")} title={texto} className="flex w-9 flex-col items-center gap-1">
              <span role="img" aria-label={texto} className={`h-5 w-full rounded ${tipo ? "bg-[color:var(--m-marca)]" : "border border-slate-200 bg-slate-100 dark:border-slate-700 dark:bg-slate-800"}`} />
              <span aria-hidden className={`text-[10px] leading-none ${NOTA}`}>{nombreDelMes(Number(m.mes.slice(5)) - 1, idioma, true)}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function QuienEs({ datos, a }: { datos: DatosDeLaFicha; a: ConAlertas | null }) {
  const { t, idioma } = useT();
  const { cliente: c, perfil: p, persona } = datos;
  const edad = persona?.edad_aproximada;
  if (!c) return null;
  return (
    <Parte id="ficha-quien" titulo={t(`${F}.quienEs`)}>
      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        <Dato etiqueta={t(`${F}.sexo`)}>{persona?.sexo ? etiquetaEn(t, persona.sexo) : "—"}</Dato>
        <Dato etiqueta={t(`${F}.edad`)} nota={persona?.tramo ? t(`${F}.tramo`, { tramo: etiquetaEn(t, persona.tramo) }) : undefined}>
          {edad ? t(`${F}.edadEntre`, { desde: edad.desde, hasta: edad.hasta }) : "—"}
        </Dato>
        <Dato etiqueta={t(`${F}.sucursal`)}>{p?.sucursal ?? c.sucursal ?? "—"}</Dato>
        <Dato etiqueta={t(`${F}.canal`)}>{canalDeLaFicha(p ?? null, c.parte_ecommerce)}</Dato>
        <Dato etiqueta={t(`${F}.puesto`)} nota={a?.puesto ? t(`${F}.puestoNota`) : undefined}>{a?.puesto ? t(`${F}.puestoDe`, { n: numero(a.puesto), de: numero(a.de) }) : "—"}</Dato>
        <Dato etiqueta={t(`${F}.tipo`)}>{p?.tipo ? etiquetaEn(t, p.tipo) : "—"}</Dato>
        <Dato etiqueta={t(`${F}.ultimaCompra`)}>{c.ultimo_mes ? mesEn(c.ultimo_mes, idioma) : "—"}</Dato>
      </dl>
    </Parte>
  );
}

function CuantoVale({ datos, a, ultimoMes }: { datos: DatosDeLaFicha; a: ConAlertas | null; ultimoMes: string }) {
  const { t, idioma } = useT();
  const r = ritmoDe(datos.meses, ultimoMes);
  const c = datos.cliente;
  const pierde = a ? (a.alertas.length ? a.plata : Math.max(0, a.promedio - a.ahora)) : 0;
  return (
    <Parte id="ficha-vale" titulo={t(`${F}.cuantoVale`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.doceMeses`, { mes: mesEn(ultimoMes, idioma) })}</span>}>
      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        <Dato etiqueta={t(`${F}.gasto`)} nota={t(`${F}.porMes`, { plata: pesos(r.gastoPorMes) })}>{pesos(r.gastoPorMes * 12)}</Dato>
        <Dato etiqueta={t(`${F}.margen`)} nota={r.margenPct === null ? undefined : t(`${F}.margenPct`, { pct: numero(r.margenPct, 1) })}>{pesos(r.margen)}</Dato>
        <Dato etiqueta={t(`${F}.ticket`)}>{r.ticketPromedio === null ? "—" : pesos(r.ticketPromedio)}</Dato>
        {pierde > 0
          ? <Dato etiqueta={t(`${F}.dejaDeGastar`)} nota={t(`${F}.dejaDeGastarNota`)} estimacion>{t(`${F}.porMes`, { plata: pesos(pierde) })}</Dato>
          : c ? <Dato etiqueta={t(`${F}.esperado`)} estimacion>{pesos(c.venta_esperada)}</Dato> : null}
      </dl>
    </Parte>
  );
}

function SuRitmo({ datos, a, ultimoMes }: { datos: DatosDeLaFicha; a: ConAlertas | null; ultimoMes: string }) {
  const { t, idioma } = useT();
  const r = ritmoDe(datos.meses, ultimoMes);
  const uno = (n: number | null) => (n === null ? "—" : numero(n, 1));
  const pausa = Math.max(r.pausaMasLarga, a?.pausa ?? 0);
  return (
    <Parte id="ficha-ritmo" titulo={t(`${F}.ritmo`)}>
      <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-4">
        <Dato etiqueta={t(`${F}.diasPorMes`)}>{uno(r.dias)}</Dato>
        <Dato etiqueta={t(`${F}.comprasPorMes`)}>{uno(r.tickets)}</Dato>
        <Dato etiqueta={t(`${F}.mesesConCompra`)}>{t(`${F}.nDe`, { n: r.mesesConCompra, de: r.de })}</Dato>
        <Dato etiqueta={t(`${F}.pausaMasLarga`)}>{pausa === 0 ? t(`${F}.ninguna`) : pausa === 1 ? t(`${K}.unMes`) : t(`${K}.nMeses`, { n: pausa })}</Dato>
        <div className="col-span-2 sm:col-span-4">
          <dt className={`text-xs ${NOTA}`}>{t(`${F}.mesesFuertes`)}</dt>
          <dd className={`mt-0.5 font-medium ${TINTA}`}>{r.mesesFuertes.length ? r.mesesFuertes.map((k) => nombreDelMes(k, idioma)).join(", ") : t(`${F}.parejo`)}</dd>
        </div>
      </dl>
    </Parte>
  );
}

const QUE: { que: CategoriaDelCliente["que"]; m: Matiz }[] = [
  { que: "dejo", m: "rojo" }, { que: "bajo", m: "naranja" }, { que: "subio", m: "verde" }, { que: "nueva", m: "azul" }, { que: "igual", m: "gris" },
];
const A_LA_VISTA = 6;

/** Qué compra: cada categoría con lo que gastaba por mes y lo de ahora, con las que cayeron arriba; y las subcategorías
 *  que llevaba seguido y dejó. */
function QueCompra({ a }: { a: ConAlertas }) {
  const { t, idioma } = useT();
  const [todas, setTodas] = useState(false);
  const orden = new Map(QUE.map((x, i) => [x.que, i]));
  // Las que se movieron, primero y por la plata del cambio; las que siguen igual, por lo que gasta.
  const filas = a.categorias.filter((c) => Math.max(c.antes, c.ahora) >= 100).sort((x, y) =>
    Number(x.que === "igual") - Number(y.que === "igual") || (x.que === "igual" ? y.ahora - x.ahora : Math.abs(y.ahora - y.antes) - Math.abs(x.ahora - x.antes))
    || (orden.get(x.que) ?? 9) - (orden.get(y.que) ?? 9));
  if (!filas.length) return null;
  const tope = Math.max(...filas.map((c) => Math.max(c.antes, c.ahora)));
  const fila = (c: CategoriaDelCliente) => {
    const m = QUE.find((x) => x.que === c.que)?.m ?? "gris";
    return (
      <li key={c.nombre} {...matiz(m)} className="grid gap-x-4 gap-y-1 py-2.5 sm:grid-cols-[minmax(0,1.1fr)_minmax(0,1.4fr)]">
        <div className="flex min-w-0 items-center justify-between gap-2 sm:justify-start">
          <span className={`min-w-0 break-words text-sm font-medium ${TINTA}`}>{enTitulo(c.nombre)}</span>
          <Chip m={m}>{t(`${F}.que.${c.que}`)}</Chip>
        </div>
        <div className="min-w-0">
          <span aria-hidden className="relative block h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800">
            <span className="absolute inset-y-0 left-0 rounded-full bg-slate-300 dark:bg-slate-600" style={{ width: `${(100 * c.antes) / tope}%` }} />
            <span className="absolute inset-y-0 left-0 rounded-full bg-[color:var(--m-marca)]" style={{ width: `${(100 * Math.min(c.ahora, tope)) / tope}%` }} />
          </span>
          <p className={`mt-1 text-xs tabular-nums ${TEXTO_2}`}>
            {t(`${F}.antesAhora`, { antes: pesos(c.antes), ahora: pesos(c.ahora) })}
            {c.anio !== null && <span className={NOTA}> · {t(`${F}.mismoMesesAntes`, { plata: pesos(c.anio) })}</span>}
          </p>
        </div>
      </li>
    );
  };
  return (
    <Parte id="ficha-compra" titulo={t(`${F}.queCompra`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.queCompraNota`, { mes: mesEn(a.mes, idioma) })}</span>}>
      <ul className="divide-y divide-slate-200 dark:divide-slate-700/80">{filas.slice(0, A_LA_VISTA).map(fila)}</ul>
      {filas.length > A_LA_VISTA && (
        <>
          <Animado abierto={todas} id="ficha-categorias-resto"><ul className="divide-y divide-slate-200 border-t border-slate-200 dark:divide-slate-700/80 dark:border-slate-700/80">{filas.slice(A_LA_VISTA).map(fila)}</ul></Animado>
          <VerMas className="mt-1" abierto={todas} onCambio={setTodas} controla="ficha-categorias-resto" abrir={t(`${F}.verLasCategorias`, { n: filas.length })} cerrar={t("clientesVip.tablero.verMenos")} />
        </>
      )}
      {a.dejo_de_comprar.length > 0 && (
        <div className="mt-4">
          <p className={`text-sm font-medium ${TINTA}`}>{t(`${F}.dejoDeLlevar`)}</p>
          <ul className="mt-1.5 space-y-1 text-sm">
            {a.dejo_de_comprar.map((x) => (
              <li key={`${x.categoria}|${x.nombre}`} className="flex flex-wrap justify-between gap-x-3">
                <span className={`min-w-0 break-words ${TEXTO_2}`}>{enTitulo(x.nombre)}</span>
                <span className={`text-xs tabular-nums ${NOTA}`}>{t(`${F}.dejoFila`, { plata: pesos(x.por_mes), mes: mesEn(x.ultimo, idioma) })}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {a.no_vinieron.length > 0 && <p className={`mt-3 text-xs ${NOTA}`}>{t(`${K}.noVinieron`, { lista: a.no_vinieron.map(enTitulo).join(", ") })}</p>}
    </Parte>
  );
}

/** El cliente al lado de los que gastan parecido (el mismo quinto de gasto de 12 meses). */
function LosParecidos({ a, datos, ultimoMes }: { a: ConAlertas; datos: DatosDeLaFicha; ultimoMes: string }) {
  const { t } = useT();
  const p = a.parecidos;
  if (!p) return null;
  const r = ritmoDe(datos.meses, ultimoMes);
  // Por mes del año (con los meses sin compras en cero), como la mediana de los parecidos.
  const suyo = { dias: ((r.dias ?? 0) * r.mesesConCompra) / 12, gasto: r.gastoPorMes };
  const filas = [
    { k: "gasto", el: pesos(suyo.gasto), ellos: pesos(p.gasto) },
    { k: "dias", el: numero(suyo.dias, 1), ellos: numero(p.dias, 1) },
  ];
  return (
    <Parte id="ficha-parecidos" titulo={t(`${F}.parecidos`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.parecidosNota`, { n: numero(p.clientes) })}</span>}>
      <table className="w-full max-w-md text-sm tabular-nums">
        <thead><tr className={`text-xs ${NOTA}`}><th className="py-1 text-left font-normal">{t(`${F}.porMesTitulo`)}</th><th className="py-1 text-right font-normal">{t(`${F}.esteCliente`)}</th><th className="py-1 text-right font-normal">{t(`${F}.losParecidos`)}</th></tr></thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {filas.map((f) => <tr key={f.k}><td className={`py-1.5 ${TEXTO_2}`}>{t(`${F}.fila.${f.k}`)}</td><td className={`py-1.5 text-right font-medium ${TINTA}`}>{f.el}</td><td className={`py-1.5 text-right ${TEXTO_2}`}>{f.ellos}</td></tr>)}
        </tbody>
      </table>
    </Parte>
  );
}

/** Las acciones de Fidelidad en las que estuvo (etapa 4): cuál, cuándo, de qué lado y qué pasó después. */
function AccionesDelCliente({ acciones, meses, ultimoMes }: { acciones: AccionDelCliente[]; meses: MesDeCliente[]; ultimoMes: string }) {
  const { t } = useT();
  return (
    <Parte id="ficha-acciones" titulo={t("clientesVip.acciones.ficha.titulo")}>
      {acciones.length ? (
        <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
          {acciones.map((a) => {
            const d = despuesDeLaAccion(meses, a.desde.slice(0, 7), ultimoMes);
            return (
              <li key={a.id} className="py-1.5">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                  <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">
                    {a.nombre}
                    <span className={`text-xs ${NOTA}`}> · {t(`clientesVip.acciones.canal.${a.canal}`)} · {t("clientesVip.acciones.fechas", { desde: fechaCorta(a.desde), hasta: fechaCorta(a.hasta) })}</span>
                  </span>
                  <span className={`whitespace-nowrap text-xs ${a.control ? NOTA : "font-medium text-slate-800 dark:text-slate-100"}`}>
                    {t(a.control ? "clientesVip.acciones.ficha.control" : "clientesVip.acciones.ficha.recibio")}
                  </span>
                </div>
                <p className={`text-xs ${NOTA}`}>{d ? t(d.con ? `${F}.volvio` : `${F}.noVolvio`, { con: d.con, de: d.de, ahora: pesos(d.porMes), antes: pesos(d.antes) }) : t(`${F}.sinMesesDespues`)}</p>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className={`text-sm ${NOTA}`}>{t("clientesVip.acciones.ficha.ninguna")}</p>
      )}
    </Parte>
  );
}

/** Loyalty y Salesforce (etapa 6). Sin dato de una, esa línea no va (o va su «Acá va»); sin ninguna, nada. */
function LoyaltyYSalesforce({ loyalty, salesforce, hayPersona }: {
  loyalty: LoyaltyDeLaFichaVip | null; salesforce: SalesforceDeLaFichaVip | null; hayPersona: boolean
}) {
  const { t, idioma } = useT();
  const E = "clientesVip.etapa6.ficha";
  const mes = (m: string | null | undefined) => (m ? mesEn(m, idioma) : "—");
  const filas: { clave: string; titulo: string; texto: string }[] = [];
  if (loyalty) {
    filas.push({
      clave: "loyalty", titulo: t(`${E}.loyalty`),
      texto: loyalty.socio
        ? t(`${E}.loyaltyTexto`, {
            ganados: numero(loyalty.puntos_ganados), canjeados: numero(loyalty.puntos_canjeados), canjes: numero(loyalty.canjes),
            desde: mes(loyalty.desde), hasta: mes(loyalty.hasta) }) + (loyalty.ultimo_canje ? ` · ${t(`${E}.ultimoCanje`, { mes: mes(loyalty.ultimo_canje) })}` : "")
        : loyalty.texto ?? t(`${E}.sinMovimientos`, { desde: mes(loyalty.desde), hasta: mes(loyalty.hasta) }),
    });
  }
  if (salesforce) {
    const texto = salesforce.socio ? t(salesforce.marca_vip ? `${E}.socioConMarca` : `${E}.socioSinMarca`)
      : textoServidor(t, salesforce.aca_va, salesforce.aca_va_clave) ?? salesforce.texto ?? null;
    if (texto) filas.push({ clave: "salesforce", titulo: t(`${E}.salesforce`), texto });
  } else if (hayPersona || loyalty) {
    filas.push({ clave: "salesforce", titulo: t(`${E}.salesforce`), texto: t(`${E}.salesforceAcaVa`) });
  }
  if (!filas.length) return null;
  return (
    <dl className="mt-6 divide-y divide-slate-200 border-y border-slate-200 text-sm dark:divide-slate-700/80 dark:border-slate-700">
      {filas.map((f) => (
        <div key={f.clave} className="grid gap-x-4 gap-y-0.5 py-2.5 sm:grid-cols-[8rem_minmax(0,1fr)]">
          <dt className={`text-xs sm:pt-0.5 ${NOTA}`}>{f.titulo}</dt>
          <dd className={`min-w-0 ${TINTA}`}>{f.texto}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Lo que Valentina (Escuadrón Lechuza) ve de este cliente en su análisis del mes. Su probabilidad de abandono no va: el
 *  estado de un cliente es uno solo, con su motivo (Ivan, 30/12/2026). */
function LoQueVe({ v, sinProxima = false }: { v: LoQueVeValentina; sinProxima?: boolean }) {
  const pct = (x: number | null) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
  const filas = ([
    // Con «Qué ofrecerle» (etapa 5), la próxima categoría y el potencial van ahí, al lado de las ofertas.
    ["Próxima categoría", !sinProxima && v.proxima_categoria ? `${v.proxima_categoria}${v.probabilidad_proxima !== null ? ` (${pct(v.probabilidad_proxima)})` : ""}` : null],
    ["Potencial por mes", !sinProxima && v.potencial_mensual !== null ? plata(v.potencial_mensual) : null],
    ["Descubrió", v.descubrio],
    ["Dejó", v.dejo],
    ["Frecuencia", v.frecuencia],
    ["Mix", v.mix],
  ] as [string, string | null][]).filter(([, x]) => x);
  if (!filas.length && !v.accion) return null;
  return (
    <div className="mt-6 rounded-xl border border-slate-200 p-4 dark:border-slate-700">
      <p className={`text-xs ${NOTA}`}>Lo que ve Valentina · análisis de {mesLargo(v.mes)}</p>
      <dl className="mt-2 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
        {filas.map(([k, x]) => (
          <div key={k}><dt className={`text-xs ${NOTA}`}>{k}</dt><dd className="text-slate-800 dark:text-slate-200">{x}</dd></div>
        ))}
      </dl>
      {v.accion && <p className="mt-3 text-sm text-slate-800 dark:text-slate-200"><span className={`text-xs ${NOTA}`}>Qué haría: </span>{v.accion}</p>}
    </div>
  );
}
