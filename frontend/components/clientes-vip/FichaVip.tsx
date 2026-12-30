"use client";
// La ficha de un cliente VIP (30/12/2026). Se abre al tocar un cliente en cualquier parte de Clientes VIP (la lista, los
// más expuestos, la búsqueda por documento). Ivan: «cada uno de los clientes tiene que estar detallado al 100%» y, el
// mismo día, «el perfil de los clientes está feo, está como entreverado: mucho texto, mucha info, mucha cosa repetida».
// Quedó así, con cada dato una sola vez:
//   arriba (fijo): el número de cliente con su estado (un solo estado, con el color de la sección) y quién es, en una
//   línea de datos chicos; cuatro números grandes: lo que gastó en 12 meses, el margen, la compra promedio y el puesto
//   entre los VIP.
//   pestañas: «Resumen» (las alertas, una por renglón con su plata, que se abren para ver el motivo; el gráfico de lo que
//   compró cada mes con el estado de cada mes en color y su ritmo en datos chicos; Loyalty y Salesforce), «Compras» (qué
//   categorías subieron, bajaron o dejó; los años superpuestos; los que gastan parecido; si compró con promoción, del
//   Ecosistema etapa 4, con su «Acá va» mientras no llega el dato; productos) y «Qué ofrecerle»
//   (todo junto: lo de cada alerta, las ofertas del mes, lo de Valentina y las acciones en las que estuvo).
// A 1440×900 lo importante se ve sin bajar; lo demás, a un toque. En el celular es una hoja a pantalla completa.
// Las alertas y sus números salen del servidor (backend/app/services/clientes_vip_alertas.py); lo que se arma acá, en
// lib/clientes-vip/ficha.ts y lib/clientes-vip/alertas.ts (probado).
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ArrowRight, ChevronDown, Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import Ventana from "@/components/ui/Ventana";
import type {
  ClienteVip, LoQueVeValentina, LoyaltyDeLaFichaVip, MesDeCliente, PerfilDelCliente, PersonaDeLaFichaVip, PromoDelClienteVip,
  SalesforceDeLaFichaVip,
} from "@/lib/clientes-vip/tipos";
import { ejeDePlata, mesLargo, numero, plata } from "@/lib/clientes-vip/tipos";
import { mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { fechaCorta, type AccionDelCliente } from "@/lib/clientes-vip/acciones";
import {
  MATIZ_DEL_CLIENTE, MATIZ_DE_LA_ALERTA, despuesDeLaAccion, enTitulo, motivoEn, pesos, ritmoDe, type AlertasDelCliente,
  type CategoriaDelCliente, type Ritmo,
} from "@/lib/clientes-vip/alertas";
import {
  PESTANAS_DE_LA_FICHA, contraLosParecidos, indicadoresDeLaFicha, mesesDelGrafico, ofrecerPorLasAlertas, pestanaConLaTecla,
  quienEsDeLaFicha, renglonesDeAlertas, ritmoEnDatos, tramoDelPromedio, type ConAlertas, type PestanaDeLaFicha,
} from "@/lib/clientes-vip/ficha";
import { promoEnLaFicha } from "@/lib/clientes-vip/promo";
import type { Matiz } from "@/lib/clientes-vip/tablero";
import QueOfrecerle, { usePedidoDelCliente, useValentinaEnOfrecer } from "./QueOfrecerle";
import { Estimacion } from "./Gestion";
import GraficoPorAnios from "./GraficoPorAnios";
import MesesDelCliente from "./MesesDelCliente";
import { Animado, BotonDeAyuda, Chip, ChipDeVariacion, Indicador, NOTA, TEXTO_2, TINTA, VerMas, matiz } from "./Tablero";

const K = "clientesVip.alertas";
const F = `${K}.ficha`;
const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";
/** Los estados que se explican con una frase al lado (los demás los explica el gráfico: su promedio y el último mes). */
const CON_FRASE = new Set(["su_pausa", "nuevo", "sin_compras"]);

type DatosDeLaFicha = {
  cliente: ClienteVip | null; perfil?: PerfilDelCliente | null; valentina: LoQueVeValentina | null; meses: MesDeCliente[]
  acciones?: AccionDelCliente[]; alertas?: AlertasDelCliente
  persona?: PersonaDeLaFichaVip | null; loyalty?: LoyaltyDeLaFichaVip | null; salesforce?: SalesforceDeLaFichaVip | null
  /** Ecosistema, etapa 4: si compró con promoción (o el «Acá va»). */
  promo?: PromoDelClienteVip
};

function useT(): { t: Traducir; idioma: string } {
  const { t, i18n } = useTranslation();
  return { t: t as unknown as Traducir, idioma: i18n.language };
}

/** Una parte de una pestaña, con su título (la primera, sin la raya de arriba). */
function Parte({ titulo, derecha, children, id }: { titulo: ReactNode; derecha?: ReactNode; children: ReactNode; id: string }) {
  return (
    <section aria-labelledby={id} className="mt-6 border-t border-slate-200 pt-5 first:mt-0 first:border-t-0 first:pt-0 dark:border-slate-700">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <h3 id={id} className={`text-sm font-semibold ${TINTA}`}>{titulo}</h3>
        {derecha}
      </div>
      {children}
    </section>
  );
}

export function FichaCliente({ id, ultimoMes, onCerrar }: { id: number; ultimoMes: string; onCerrar: () => void }) {
  const { t, idioma } = useT();
  const [datos, setDatos] = useState<DatosDeLaFicha | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pestana, setPestana] = useState<PestanaDeLaFicha>("resumen");
  const pestanas = useRef<HTMLDivElement>(null);
  const base = useId();
  // La etapa 5 del cliente sale a la vez (no espera a la ficha): sus ofertas y el estado de la lista de cada mes.
  const e5 = usePedidoDelCliente(id);
  const valentinaEnOfrecer = useValentinaEnOfrecer(id);

  useEffect(() => {
    clientesVipApi.cliente(id).then(({ data }) => setDatos(data))
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el cliente.")));
  }, [id]);

  const a = datos?.alertas && !datos.alertas.aca_va ? datos.alertas as ConAlertas : null;
  const r = ritmoDe(datos?.meses ?? [], ultimoMes);
  const quien = datos ? quienEsDeLaFicha(t, idioma, datos.cliente, datos.perfil, datos.persona) : [];
  const irA = (p: PestanaDeLaFicha) => {
    setPestana(p);
    pestanas.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };

  const titulo = (
    <span className="inline-flex flex-wrap items-center gap-x-2.5 gap-y-1">
      {t(`${F}.titulo`, { id })}
      {a && (
        <Chip m={MATIZ_DEL_CLIENTE[a.estado]} className="!text-sm">
          {t(`${K}.estado.${a.estado}`)}{a.estado === "alerta" && a.desde ? ` · ${t(`${F}.desde`, { mes: mesEn(a.desde, idioma) })}` : ""}
        </Chip>
      )}
    </span>
  );
  // Quién es, en una línea: a la vista solo el dato; el lector de pantalla dice de qué es cada uno.
  const bajada = quien.length ? (
    <span aria-label={t(`${F}.quienEs`)}>
      {quien.map((d, i) => (
        <span key={d.clave} title={d.titulo} className="inline">
          <span className="sr-only">{d.etiqueta}: </span>{d.texto}
          {i < quien.length - 1 && <span aria-hidden className="mx-1.5 text-slate-300 dark:text-slate-600">·</span>}
        </span>
      ))}
    </span>
  ) : undefined;

  return (
    // Arriba del botón de Valentina (en el celular tapaba el final de la ficha): lo hace el marco común.
    <Ventana titulo={titulo} bajada={bajada} onCerrar={onCerrar} ancho="grande" hoja arriba>
      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      {!datos && !error && <div className="flex justify-center py-10"><Loader2 className="animate-spin text-slate-400" size={20} /></div>}
      {datos && (
        <>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            {indicadoresDeLaFicha(t, r, a).map((x) => (
              <Indicador key={x.clave} compacto acento="azul" etiqueta={x.etiqueta} valor={x.valor} contexto={x.contexto} ayuda={x.ayuda} />
            ))}
          </div>
          <div ref={pestanas} role="tablist" aria-label={t(`${F}.pestanasEtiqueta`)}
               className="mt-5 flex scroll-mt-2 gap-1 border-b border-slate-200 dark:border-slate-700">
            {PESTANAS_DE_LA_FICHA.map((p) => (
              <button key={p} type="button" role="tab" id={`${base}-tab-${p}`} aria-selected={pestana === p}
                      aria-controls={pestana === p ? `${base}-panel-${p}` : undefined}
                      tabIndex={pestana === p ? 0 : -1} onClick={() => setPestana(p)}
                      onKeyDown={(e) => {
                        const otra = pestanaConLaTecla(pestana, e.key);
                        if (!otra) return;
                        e.preventDefault();
                        setPestana(otra);
                        document.getElementById(`${base}-tab-${otra}`)?.focus();
                      }}
                      className={`-mb-px min-h-[44px] flex-1 whitespace-nowrap rounded-t-md border-b-2 px-3 text-sm font-medium transition-colors sm:flex-none md:min-h-[36px] ${FOCO} ${pestana === p
                        ? "border-[#2a78d6] text-slate-900 dark:border-[#5ea2ee] dark:text-slate-50"
                        : "border-transparent text-slate-500 hover:bg-slate-50 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800/60 dark:hover:text-slate-200"}`}>
                {t(`${F}.pestanas.${p}`)}
              </button>
            ))}
          </div>
          <div role="tabpanel" id={`${base}-panel-${pestana}`} aria-labelledby={`${base}-tab-${pestana}`} tabIndex={0}
               className="pt-4 focus-visible:outline-none motion-safe:animate-[fadeIn_150ms_ease-out]" key={pestana}>
            {pestana === "resumen" && (
              <Resumen datos={datos} a={a} r={r} ultimoMes={ultimoMes} estados={e5.r?.datos?.estados ?? null}
                       acaVa={datos.alertas?.aca_va ? textoServidor(t, datos.alertas.aca_va, datos.alertas.aca_va_clave) : null}
                       onOfrecer={() => irA("ofrecer")} />
            )}
            {pestana === "compras" && <Compras datos={datos} a={a} r={r} ultimoMes={ultimoMes} id={id} />}
            {pestana === "ofrecer" && (
              <>
                <PorSusAlertas a={a} />
                <QueOfrecerle id={id} gastoDeLaFicha={r.gastoPorMes} />
                {datos.valentina && <LoQueVe v={datos.valentina} sinProxima={valentinaEnOfrecer} />}
                {/* Un servidor de antes no manda las acciones: entonces no va el bloque. */}
                {datos.acciones && <AccionesDelCliente acciones={datos.acciones} meses={datos.meses} ultimoMes={ultimoMes} />}
              </>
            )}
          </div>
        </>
      )}
    </Ventana>
  );
}

// ---------------------------------------------------------------------------
// Resumen
// ---------------------------------------------------------------------------

function Resumen({ datos, a, r, ultimoMes, estados, acaVa, onOfrecer }: {
  datos: DatosDeLaFicha; a: ConAlertas | null; r: Ritmo; ultimoMes: string
  estados: { mes: string; estado: string | null }[] | null; acaVa: string | null | undefined; onOfrecer: () => void
}) {
  const { t, idioma } = useT();
  const grafico = mesesDelGrafico(datos.meses, ultimoMes, a?.historia, estados);
  const tramo = a ? tramoDelPromedio(grafico, a.mes, a.promedio) : null;
  const ritmo = ritmoEnDatos(t, idioma, r, a?.pausa ?? 0, datos.cliente?.venta_esperada ?? null);
  return (
    <div className="space-y-6">
      {a && a.alertas.length > 0 && <SusAlertas a={a} onOfrecer={onOfrecer} />}
      {a && !a.alertas.length && CON_FRASE.has(a.estado) && (
        <p {...matiz(MATIZ_DEL_CLIENTE[a.estado])} className={`border-l-[3px] border-[color:var(--m-marca)] pl-3 text-sm ${TEXTO_2}`}>
          {t(`${F}.explica.${a.estado}`, { promedio: pesos(a.promedio), ahora: pesos(a.ahora), mes: mesEn(a.mes, idioma), n: a.pausa })}
        </p>
      )}
      {!a && acaVa && <p className={`rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm dark:border-slate-700 dark:bg-slate-800/50 ${TEXTO_2}`}>{acaVa}</p>}
      <MesesDelCliente meses={grafico} promedio={tramo && a ? { valor: a.promedio, ...tramo } : null}
                       debajo={
                         <ul className={`flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs ${TEXTO_2}`} aria-label={t(`${F}.ritmo`)}>
                           {ritmo.map((d, i) => (
                             <li key={d.clave} className="inline-flex items-center gap-1.5">
                               {d.texto}
                               {d.clave === "esperado" && <Estimacion />}
                               {i < ritmo.length - 1 && <span aria-hidden className="text-slate-300 dark:text-slate-600">·</span>}
                             </li>
                           ))}
                         </ul>
                       } />
      <LoyaltyYSalesforce loyalty={datos.loyalty ?? null} salesforce={datos.salesforce ?? null} hayPersona={!!datos.persona} />
    </div>
  );
}

/** Las alertas: una por renglón, con su nombre y lo que deja de gastar; al tocarla se abre el motivo (y un toque lleva a
 *  qué ofrecerle). Lo que explica la plata y que estar en alerta no saca a nadie de VIP, detrás de ⓘ. */
function SusAlertas({ a, onOfrecer }: { a: ConAlertas; onOfrecer: () => void }) {
  const { t, idioma } = useT();
  const [abierta, setAbierta] = useState<string | null>(null);
  const [ayuda, setAyuda] = useState(false);
  const base = useId();
  const renglones = renglonesDeAlertas(t, a);
  return (
    <section aria-labelledby={`${base}-titulo`}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-0.5">
          <h3 id={`${base}-titulo`} className={`text-sm font-semibold ${TINTA}`}>{t(`${F}.susAlertas`)}</h3>
          <BotonDeAyuda abierto={ayuda} onCambio={setAyuda} controla={`${base}-ayuda`} etiqueta={t(`${F}.queQuiereDecir`)} />
        </div>
        <Estimacion />
      </div>
      <Animado abierto={ayuda} id={`${base}-ayuda`}>
        <div className={`space-y-1 pb-2 text-xs leading-relaxed ${TEXTO_2}`}>
          <p>{t(`${K}.queEsLaPlata`)}</p>
          <p>{t(`${K}.sigueSiendoVip`)}</p>
        </div>
      </Animado>
      <ul className="mt-1.5 divide-y divide-slate-200 overflow-hidden rounded-lg border border-slate-200 dark:divide-slate-700 dark:border-slate-700">
        {a.alertas.map((x, i) => {
          const abierto = abierta === x.tipo;
          const cuerpo = `${base}-${x.tipo}`;
          return (
            <li key={x.tipo} {...matiz(MATIZ_DE_LA_ALERTA[x.tipo])} className="relative bg-white dark:bg-slate-900">
              <span aria-hidden className="absolute inset-y-0 left-0 w-1 bg-[color:var(--m-marca)]" />
              <button type="button" aria-expanded={abierto} aria-controls={cuerpo} onClick={() => setAbierta(abierto ? null : x.tipo)}
                      className={`flex min-h-[44px] w-full items-center gap-3 py-2 pl-4 pr-2.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60 md:min-h-[40px] ${FOCO}`}>
                <span className={`min-w-0 flex-1 text-sm font-medium ${TINTA}`}>{renglones[i].titulo}</span>
                {renglones[i].numero && <span className={`shrink-0 text-sm font-semibold tabular-nums ${TINTA}`}>{renglones[i].numero}</span>}
                <ChevronDown size={16} aria-hidden className={`shrink-0 text-slate-400 transition-transform duration-200 motion-reduce:transition-none ${abierto ? "rotate-180" : ""}`} />
              </button>
              <Animado abierto={abierto} id={cuerpo}>
                <div className="pb-2.5 pl-4 pr-3">
                  <p className={`text-sm leading-relaxed ${TEXTO_2}`}>{motivoEn(t, idioma, x.tipo, x.datos, x.motivo)}</p>
                  <button type="button" onClick={onOfrecer}
                          className={`mt-1 inline-flex min-h-[44px] items-center gap-1 rounded text-sm font-medium text-[#2a78d6] hover:underline dark:text-[#5ea2ee] md:min-h-[28px] ${FOCO}`}>
                    {t(`${F}.verQueOfrecerle`)}<ArrowRight size={14} aria-hidden />
                  </button>
                </div>
              </Animado>
            </li>
          );
        })}
      </ul>
    </section>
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
    <dl className="divide-y divide-slate-200 border-t border-slate-200 text-xs dark:divide-slate-700/80 dark:border-slate-700">
      {filas.map((f) => (
        <div key={f.clave} className="grid gap-x-4 gap-y-0.5 py-2 sm:grid-cols-[6.5rem_minmax(0,1fr)]">
          <dt className={NOTA}>{f.titulo}</dt>
          <dd className={`min-w-0 ${TEXTO_2}`}>{f.texto}</dd>
        </div>
      ))}
    </dl>
  );
}

// ---------------------------------------------------------------------------
// Compras
// ---------------------------------------------------------------------------

function Compras({ datos, a, r, ultimoMes, id }: { datos: DatosDeLaFicha; a: ConAlertas | null; r: Ritmo; ultimoMes: string; id: number }) {
  const { t, idioma } = useT();
  return (
    <>
      {a && <QueCompra a={a} />}
      {datos.meses.length > 0 && (
        <Parte id={`anios-${id}`} titulo={t(`${F}.mesAMes`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.hastaElMes`, { mes: mesEn(ultimoMes, idioma) })}</span>}>
          <GraficoPorAnios meses={datos.meses.map((m) => ({ mes: m.mes, valor: Math.max(0, m.venta) }))} hasta={ultimoMes} alto="h-48"
                           formato={pesos} eje={ejeDePlata(Math.max(0, ...datos.meses.map((m) => m.venta)))} etiqueta={t(`${F}.ventaDelCliente`)} />
        </Parte>
      )}
      {a?.parecidos && <LosParecidos p={a.parecidos} r={r} />}
      <ConPromocion p={datos.promo} />
      <AcaVaPlegado titulo={t(`${F}.productos`)} texto={t(`${F}.productosTexto`)} />
    </>
  );
}

/** Ecosistema, etapa 4: si compró con promoción, el descuento que usó y qué parte de su compra fue con promoción, de
 *  los meses que vinieron con el dato. Sin el dato, un renglón con «Acá va» (como Productos). Un servidor de antes no
 *  la manda: no va. */
function ConPromocion({ p }: { p: DatosDeLaFicha["promo"] }) {
  const { t, idioma } = useT();
  const [regla, setRegla] = useState(false);
  const id = useId();
  const x = promoEnLaFicha(t, idioma, p);
  if (!x) return null;
  if (x.tipo === "acaVa") return <AcaVaPlegado titulo={t("clientesVip.promo.titulo")} texto={x.texto} />;
  return (
    <Parte id={`${id}-promo`} titulo={t("clientesVip.promo.titulo")} derecha={<span className={`text-xs ${NOTA}`}>{x.periodo}</span>}>
      <dl className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
        {x.filas.map((f) => (
          <div key={f.clave} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 py-2">
            <dt className={TEXTO_2}>{f.etiqueta}</dt>
            <dd className="text-right">
              <span className={`font-semibold tabular-nums ${TINTA}`}>{f.valor}</span>
              {f.nota && <span className={`block text-xs ${NOTA}`}>{f.nota}</span>}
            </dd>
          </div>
        ))}
      </dl>
      <VerMas className="mt-1" abierto={regla} onCambio={setRegla} controla={`${id}-regla`} abrir={t("clientesVip.promo.comoSeCalcula")} cerrar={t("clientesVip.tablero.verMenos")} />
      <Animado abierto={regla} id={`${id}-regla`}><p className={`pt-1 text-xs leading-relaxed ${NOTA}`}>{x.regla}</p></Animado>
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
  if (!filas.length && !a.dejo_de_comprar.length) return null;
  const tope = Math.max(1, ...filas.map((c) => Math.max(c.antes, c.ahora)));
  const fila = (c: CategoriaDelCliente) => {
    const m = QUE.find((x) => x.que === c.que)?.m ?? "gris";
    return (
      <li key={c.nombre} {...matiz(m)} className="grid items-center gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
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
            {t(`${F}.antesAhoraCorto`, { antes: pesos(c.antes), ahora: pesos(c.ahora) })}
            {c.anio !== null && <span className={NOTA}> · {t(`${F}.haceUnAnio`, { plata: pesos(c.anio) })}</span>}
          </p>
        </div>
      </li>
    );
  };
  return (
    <Parte id="ficha-compra" titulo={t(`${F}.queCompra`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.queCompraNota`, { mes: mesEn(a.mes, idioma) })}</span>}>
      {filas.length > 0 && <ul className="divide-y divide-slate-200 dark:divide-slate-700/80">{filas.slice(0, A_LA_VISTA).map(fila)}</ul>}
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

/** El cliente al lado de los que gastan parecido (el mismo quinto de gasto de 12 meses): lo de ellos y cuánto más o menos
 *  es él (su número ya está arriba, en el encabezado y en el ritmo). */
function LosParecidos({ p, r }: { p: NonNullable<ConAlertas["parecidos"]>; r: Ritmo }) {
  const { t } = useT();
  return (
    <Parte id="ficha-parecidos" titulo={t(`${F}.parecidos`)} derecha={<span className={`text-xs ${NOTA}`}>{t(`${F}.parecidosNota`, { n: numero(p.clientes) })}</span>}>
      <ul className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
        {contraLosParecidos(r, p).map((f) => (
          <li key={f.clave} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2">
            <span className={TEXTO_2}>{t(`${F}.fila.${f.clave}`)}</span>
            <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
              <span className={`tabular-nums ${TINTA}`}>{t(`${F}.losParecidosValor`, { valor: f.ellos })}</span>
              <ChipDeVariacion v={f.variacion} contra={t(`${F}.esteCliente`)} />
            </span>
          </li>
        ))}
      </ul>
    </Parte>
  );
}

/** Lo que todavía es «Acá va» (Productos y promociones, que llega con los tickets de Marketing Cloud; y, sin el dato, la
 *  compra con promoción): cerrado, un renglón con la marca; al tocarlo, qué falta. */
function AcaVaPlegado({ titulo, texto }: { titulo: string; texto: string }) {
  const { t } = useT();
  const [ver, setVer] = useState(false);
  const id = useId();
  return (
    <section className="mt-6 border-t border-slate-200 pt-3 first:mt-0 first:border-t-0 first:pt-0 dark:border-slate-700">
      <h3>
        <button type="button" aria-expanded={ver} aria-controls={id} onClick={() => setVer(!ver)}
                className={`flex min-h-[44px] w-full items-center justify-between gap-3 rounded-md text-left md:min-h-[36px] ${FOCO}`}>
          <span className="inline-flex flex-wrap items-center gap-2">
            <span className={`text-sm font-semibold ${TINTA}`}>{titulo}</span>
            <Chip m="gris" punto={false}>{t("clientesVip.etapa5.acaVa")}</Chip>
          </span>
          <ChevronDown size={16} aria-hidden className={`shrink-0 text-slate-400 transition-transform duration-200 motion-reduce:transition-none ${ver ? "rotate-180" : ""}`} />
        </button>
      </h3>
      <Animado abierto={ver} id={id}>
        <p className={`pb-1 pt-1 text-sm leading-relaxed ${TEXTO_2}`}>{texto}</p>
      </Animado>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Qué ofrecerle
// ---------------------------------------------------------------------------

/** Lo que se le ofrece por cada alerta (antes iba adentro de cada alerta, lejos de las ofertas del mes). */
function PorSusAlertas({ a }: { a: ConAlertas | null }) {
  const { t } = useT();
  const lista = ofrecerPorLasAlertas(t, a);
  if (!lista.length) return null;
  return (
    <Parte id="ficha-por-alertas" titulo={t(`${F}.porSusAlertas`)}>
      <ul className="space-y-2 text-sm">
        {lista.map((x) => (
          <li key={x.tipo} className="flex flex-wrap items-start gap-x-2.5 gap-y-1">
            <Chip m={MATIZ_DE_LA_ALERTA[x.tipo]}>{t(`${K}.tipo.${x.tipo}`)}</Chip>
            <span className={`min-w-0 flex-1 basis-60 ${TINTA}`}>{x.texto}</span>
          </li>
        ))}
      </ul>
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
    <Parte id="ficha-valentina" titulo={`Lo que ve Valentina · análisis de ${mesLargo(v.mes)}`}>
      {v.accion && <p className={`text-sm ${TINTA}`}><span className={`text-xs ${NOTA}`}>Qué haría: </span>{v.accion}</p>}
      {filas.length > 0 && (
        <dl className="mt-2 grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          {filas.map(([k, x]) => (
            <div key={k}><dt className={`text-xs ${NOTA}`}>{k}</dt><dd className={TEXTO_2}>{x}</dd></div>
          ))}
        </dl>
      )}
    </Parte>
  );
}
