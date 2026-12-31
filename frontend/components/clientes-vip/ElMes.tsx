"use client";
// Clientes VIP · El mes (29/12/2026): la etapa 1 del «Ecosistema conectado». Ivan (28/12/2026): «que se conecte todo
// entre sí: que sepa que este mes hubo X acciones de X cosas…». Lo que pasó en el mes elegido en el marco, sin cargar
// nada a mano, con la estética de tablero de la sección:
//
//  - Una tarjeta por fuente (las que la persona ve: Calendario, competencia, cambios de precio y acciones VIP), con su
//    color, su número y un renglón; tocarla la oculta o la vuelve a mostrar (el filtro por fuente: aria-pressed). Los
//    colores siguen a la fuente, nunca al orden (ocultar una no cambia los de las demás).
//  - La línea de tiempo (SVG propio, sin librerías): los días en el eje, un carril por fuente con su nombre y su color;
//    cada evento es una barra del primer al último día (en el primer renglón libre de su carril) y los precios, una
//    columna por día con la cantidad de cambios (escala desde cero, el día con más lleva su número). Los fines de
//    semana con fondo gris y hoy, si es de este mes, con una raya. Pasar el mouse dice qué es; tocar lleva a la lista.
//  - La lista de los eventos, en tarjetas (una por fuente) con renglones que se distinguen (fondo alternado, raya y
//    resaltado al pasar el mouse, como el resto de la sección): fechas, título, tipo, canales, quién, las categorías
//    (o «sin categoría»), los productos (o «sin productos»: nada inventado) y lo propio de cada fuente. Es también la
//    tabla de la línea de tiempo: todo lo que dice el dibujo está escrito acá.
//
// Lo puro (los carriles, las columnas, las marcas del eje, el resumen de cada fuente) está en lib/clientes-vip/el-mes.ts
// con sus pruebas; los textos, en clientesVip.elMes.
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent as EventoDePuntero, type ReactNode } from "react";
import { AlertTriangle, ExternalLink, Loader2 } from "lucide-react";
import { ecosistemaApi } from "@/lib/api";
import AvisoDeHistoria from "@/components/ui/AvisoDeHistoria";
import { extractErrorDetail } from "@/lib/errors";
import { mesEn, type Traducir } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";
import {
  A_LA_VISTA, MEDIDAS, aLaVista, altoDeColumna, diaDe, finesDeSemana, fuentesDe, marcasDelEje, mesDeLaVista, ordenDeLaLista,
  productosEnUnaLinea, resumenDeFuente, resumenParaLeer, textoDeFechas, ubicarCarriles, visibles,
  type ElMesVip, type EventoDelMes, type Fuente, type InfoDeFuente,
} from "@/lib/clientes-vip/el-mes";
import { useVip } from "./ProveedorVip";
import CruceVip from "./CruceVip";
import { Chip, EncabezadoDeSeccion, NOTA, TARJETA, TEXTO_2, TINTA, VerMas } from "./Tablero";

const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";

/** El color de cada fuente, en clases (los mismos hex que COLOR_DE_FUENTE, validados con dataviz): el fondo de la
 *  rayita y la muestra, y el relleno de las marcas del dibujo. */
const PINTURA: Record<Fuente, { fondo: string; relleno: string }> = {
  calendario: { fondo: "bg-[#2a78d6] dark:bg-[#3987e5]", relleno: "fill-[#2a78d6] dark:fill-[#3987e5]" },
  competencia: { fondo: "bg-[#eb6834] dark:bg-[#d95926]", relleno: "fill-[#eb6834] dark:fill-[#d95926]" },
  precios: { fondo: "bg-[#1baf7a] dark:bg-[#199e70]", relleno: "fill-[#1baf7a] dark:fill-[#199e70]" },
  vip: { fondo: "bg-[#eda100] dark:bg-[#c98500]", relleno: "fill-[#eda100] dark:fill-[#c98500]" },
};

/** La muestra de color de una fuente, al lado de su nombre (el nombre va siempre: el color no dice nada solo). */
function Muestra({ fuente }: { fuente: Fuente }) {
  return <span aria-hidden className={`inline-block h-2.5 w-2.5 shrink-0 rounded-[3px] ${PINTURA[fuente].fondo}`} />;
}

// ---------------------------------------------------------------------------
// El pedido
// ---------------------------------------------------------------------------

type Pedido = { mes: string; datos: ElMesVip | null; error: string | null };

/** Lo que ya se trajo, por mes, para ir y volver entre herramientas sin pedirlo de nuevo enseguida. */
const GUARDADOS = new Map<string, { cuando: number; datos: ElMesVip }>();
const VIGENCIA_MS = 5 * 60_000;

/** Lo guardado de un mes si todavía vale. */
function fresco(mes: string): ElMesVip | null {
  const g = GUARDADOS.get(mes);
  return g && Date.now() - g.cuando < VIGENCIA_MS ? g.datos : null;
}

function usePedidoDelMes(mes: string | null, t: Traducir) {
  const [r, setR] = useState<Pedido | null>(null);
  const [vuelta, setVuelta] = useState(0);
  // Lo guardado se usa directo (sin pasar por el estado): al volver a la herramienta se ve enseguida.
  const guardado = mes && vuelta === 0 ? fresco(mes) : null;
  useEffect(() => {
    if (!mes || (vuelta === 0 && fresco(mes))) return;
    let vigente = true;
    ecosistemaApi.mes(mes)
      .then((x) => {
        GUARDADOS.set(mes, { cuando: Date.now(), datos: x.data });
        if (vigente) setR({ mes, datos: x.data, error: null });
      })
      .catch((e) => { if (vigente) setR({ mes, datos: null, error: extractErrorDetail(e, t("clientesVip.elMes.noSeTrajo")) }); });
    return () => { vigente = false; };
  }, [mes, vuelta, t]);
  return {
    r: guardado && mes ? { mes, datos: guardado, error: null } : r,
    reintentar: () => { if (mes) GUARDADOS.delete(mes); setVuelta((v) => v + 1); },
  };
}

// ---------------------------------------------------------------------------
// La herramienta
// ---------------------------------------------------------------------------

export default function ElMes() {
  const { t, idioma, mes, ultimoMes, tablero, errorTablero, hay } = useVip();
  const cual = mesDeLaVista({ mes, ultimoMes, tableroListo: !!tablero || !!errorTablero });
  const { r, reintentar } = usePedidoDelMes(cual, t);
  const [ocultas, setOcultas] = useState<ReadonlySet<Fuente>>(() => new Set());
  const [elegido, setElegido] = useState<string | null>(null);

  // Tocar un evento en la línea de tiempo lleva a su renglón de la lista (que queda resaltado).
  useEffect(() => {
    if (!elegido) return;
    const el = document.getElementById(`evento-${elegido}`);
    if (!el) return;
    const quieto = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ behavior: quieto ? "auto" : "smooth", block: "center" });
  }, [elegido]);

  if (!cual || !r) {
    return (
      <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-500" role="status">
        <Loader2 className="animate-spin text-slate-400" size={20} aria-hidden /> {t("clientesVip.elMes.cargando")}
      </div>
    );
  }
  if (!r.datos) {
    return (
      <div role="alert" className={`${TARJETA} flex flex-wrap items-center gap-3 p-5 text-sm text-red-700 dark:text-red-400`}>
        <AlertTriangle size={16} aria-hidden /> <span className="min-w-0 flex-1">{r.error}</span>
        <button type="button" onClick={reintentar} className={`btn-secondary min-h-[44px] px-4 text-sm md:min-h-[36px] ${FOCO}`}>
          {t("clientesVip.elMes.reintentar")}
        </button>
      </div>
    );
  }

  const d = r.datos;
  const viejo = r.mes !== cual;
  const fuentes = fuentesDe(d);
  const aLaVistaFuentes = fuentes.filter((f) => !ocultas.has(f));
  const eventos = visibles(d.eventos, ocultas);
  const nombreDelMes = mesEn(d.mes, idioma).replace(/^./, (c) => c.toUpperCase());
  const cambiar = (f: Fuente) => setOcultas((antes) => {
    const nuevas = new Set(antes);
    if (nuevas.has(f)) nuevas.delete(f);
    else nuevas.add(f);
    return nuevas;
  });

  return (
    <div className={`space-y-6 transition-opacity ${viejo ? "opacity-60" : ""}`} aria-busy={viejo}>
      <EncabezadoDeSeccion id="el-mes" titulo={t("clientesVip.elMes.titulo", { mes: nombreDelMes })} etiquetaDeAyuda={t("clientesVip.elMes.queEs")}
        sub={(
          <>
            <p>{t("clientesVip.elMes.ayuda")}</p>
            <p className="mt-1.5">{t("clientesVip.elMes.ayudaCategorias")}</p>
          </>
        )} />
      {hay && <p className={`text-sm ${TEXTO_2}`}>{t("clientesVip.elMes.filtroNoAplica")}</p>}

      <div role="group" aria-label={t("clientesVip.elMes.filtrar")}
           className={`grid grid-cols-2 gap-3 ${fuentes.length >= 4 ? "lg:grid-cols-4" : fuentes.length === 3 ? "lg:grid-cols-3" : ""}`}>
        {fuentes.map((f) => (
          <TarjetaDeFuente key={f} fuente={f} info={d.fuentes[f] as InfoDeFuente} eventos={d.eventos} oculta={ocultas.has(f)}
                           onCambiar={() => cambiar(f)} t={t} />
        ))}
      </div>
      {ocultas.size > 0 && (
        <button type="button" onClick={() => setOcultas(new Set())} className={`text-sm font-medium text-[#1d5fb0] underline underline-offset-2 dark:text-[#7cb3f0] ${FOCO}`}>
          {t("clientesVip.elMes.verTodas")}
        </button>
      )}

      <LineaDeTiempo d={d} eventos={eventos} fuentes={aLaVistaFuentes} elegido={elegido} onElegir={setElegido} t={t}
                     idioma={idioma} nombreDelMes={nombreDelMes} />

      {/* La etapa 2: esas acciones cruzadas con lo que compraron los VIP (sigue a las fuentes a la vista). */}
      <CruceVip mes={cual} ocultas={ocultas} t={t} idioma={idioma} />

      <section aria-labelledby="el-mes-lista" className="space-y-4">
        <h3 id="el-mes-lista" className={`text-base font-semibold ${TINTA}`}>{t("clientesVip.elMes.lista.titulo")}</h3>
        {aLaVistaFuentes.length === 0 && <p className={`text-sm ${NOTA}`}>{t("clientesVip.elMes.linea.nada")}</p>}
        {aLaVistaFuentes.map((f) => (
          <ListaDeUnaFuente key={f} fuente={f} d={d} elegido={elegido} t={t} idioma={idioma} />
        ))}
      </section>
    </div>
  );
}

// ---------------------------------------------------------------------------
// La tarjeta de cada fuente (y el filtro)
// ---------------------------------------------------------------------------

function TarjetaDeFuente({ fuente, info, eventos, oculta, onCambiar, t }: {
  fuente: Fuente; info: InfoDeFuente; eventos: readonly EventoDelMes[]; oculta: boolean; onCambiar: () => void; t: Traducir
}) {
  const r = resumenDeFuente(fuente, eventos);
  const nombre = t(`clientesVip.elMes.fuente.${fuente}`);
  const grande = r.fuente === "precios" ? r.cambios : r.n;
  const unidad = t(`clientesVip.elMes.unidad.${fuente}`);
  let contexto: string;
  if (r.fuente === "calendario") {
    contexto = r.tipos.length ? r.tipos.map((x) => `${x.tipo} ${numero(x.n)}`).join(" · ") : t("clientesVip.elMes.vacio.calendario");
  } else if (r.fuente === "competencia") {
    contexto = r.n
      ? t("clientesVip.elMes.resumen.competencia", { cadenas: numero(r.cadenas), fuertes: numero(r.fuertes) })
      : t(info.dias_leidos ? "clientesVip.elMes.vacio.competencia" : "clientesVip.elMes.vacio.competenciaSinDias");
  } else if (r.fuente === "precios") {
    contexto = r.n
      ? t("clientesVip.elMes.resumen.precios", { suben: numero(r.suben), bajan: numero(r.bajan), dias: numero(r.n) })
      : t(info.listas === 0 ? "clientesVip.elMes.vacio.preciosSinListas" : "clientesVip.elMes.vacio.precios");
  } else {
    contexto = r.n
      ? t("clientesVip.elMes.resumen.vip", { medidas: numero(r.medidas), esperando: numero(r.esperando), clientes: numero(r.recibieron) })
      : t("clientesVip.elMes.vacio.vip");
  }
  const error = info.estado === "error";
  return (
    <button type="button" onClick={onCambiar} aria-pressed={!oculta}
            title={t(oculta ? "clientesVip.elMes.mostrar" : "clientesVip.elMes.ocultar", { fuente: nombre })}
            className={`${TARJETA} relative flex min-w-0 flex-col overflow-hidden px-4 pb-3.5 pt-5 text-left transition-[opacity,box-shadow] hover:shadow-card-hover motion-reduce:transition-none ${FOCO} ${oculta ? "opacity-55" : ""}`}>
      <span aria-hidden className={`absolute inset-x-0 top-0 h-1 ${PINTURA[fuente].fondo}`} />
      <span className="flex items-center justify-between gap-2">
        <span className={`flex min-w-0 items-center gap-2 text-sm font-medium leading-snug ${TEXTO_2}`}>
          <Muestra fuente={fuente} /> <span className="min-w-0">{nombre}</span>
        </span>
        <span className={`shrink-0 text-xs ${NOTA}`}>{oculta ? t("clientesVip.elMes.oculta") : ""}</span>
      </span>
      <span className="mt-2 flex items-baseline gap-1.5">
        <span className={`text-2xl font-semibold leading-none tracking-tight ${TINTA}`}>{error ? "—" : numero(grande)}</span>
        <span className={`text-xs ${NOTA}`}>{unidad}</span>
      </span>
      {error ? (
        <span className="mt-2 flex items-start gap-1.5 text-xs leading-snug text-amber-800 dark:text-amber-300">
          <AlertTriangle size={13} aria-hidden className="mt-px shrink-0" /> {info.error}
        </span>
      ) : (
        <span title={contexto} className={`mt-2 line-clamp-2 text-xs leading-snug ${TEXTO_2}`}>{contexto}</span>
      )}
    </button>
  );
}

// ---------------------------------------------------------------------------
// La línea de tiempo
// ---------------------------------------------------------------------------

// El alto de la fila de los días, de cada renglón, el grueso de cada barra, lo más alto de una columna de los precios y
// el aire entre carriles (las mismas medidas con que ubicarCarriles arma el dibujo).
const { eje: EJE, renglon: RENGLON, barra: BARRA, altoPrecios: ALTO_PRECIOS, entre: ENTRE } = MEDIDAS;

type Flotante = { x: number; y: number; e: EventoDelMes };

function LineaDeTiempo({ d, eventos, fuentes, elegido, onElegir, t, idioma, nombreDelMes }: {
  d: ElMesVip; eventos: EventoDelMes[]; fuentes: Fuente[]; elegido: string | null; onElegir: (id: string) => void
  t: Traducir; idioma: string; nombreDelMes: string
}) {
  const caja = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState(0);
  const [flotante, setFlotante] = useState<Flotante | null>(null);
  useLayoutEffect(() => {
    const el = caja.current;
    if (!el) return;
    setAncho(el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([x]) => setAncho(Math.floor(x.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const dias = d.dias;
  const arriba = ancho < 560;           // en el celular, el nombre del carril va arriba de sus barras
  const izq = arriba ? 2 : 132;
  const paso = Math.max(1, (Math.max(ancho, 280) - izq - 6) / dias);
  const x = (dia: number) => izq + (dia - 1) * paso;
  const hoy = d.hoy.slice(0, 7) === d.mes ? diaDe(d.hoy) : null;
  const marcas = marcasDelEje(dias, paso);
  if (hoy && !marcas.includes(hoy)) marcas.push(hoy);

  // Cada carril con su lugar (lib/clientes-vip/el-mes.ts).
  const { carriles, alto: altoTotal } = ubicarCarriles(fuentes, eventos, arriba);
  const cuantos = fuentes.map((f) => ({ nombre: t(`clientesVip.elMes.fuente.${f}`), n: eventos.filter((e) => e.fuente === f).length }));

  const mover = (ev: EventoDePuntero, e: EventoDelMes) => {
    const r = caja.current?.getBoundingClientRect();
    if (r) setFlotante({ x: ev.clientX - r.left, y: ev.clientY - r.top, e });
  };
  const marcasDelEvento = (e: EventoDelMes, extra: ReactNode) => (
    <g key={e.id} className="cursor-pointer" onPointerEnter={(ev) => mover(ev, e)} onPointerMove={(ev) => mover(ev, e)}
       onPointerLeave={() => setFlotante(null)} onClick={() => onElegir(e.id)}>
      {extra}
    </g>
  );

  return (
    <div className={`${TARJETA} p-4`}>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className={`text-[0.95rem] font-semibold ${TINTA}`}>{t("clientesVip.elMes.linea.titulo")}</h3>
        <p className={`text-xs ${NOTA}`}>{t("clientesVip.elMes.linea.tocar")}</p>
      </div>
      <div ref={caja} className="relative w-full" onPointerLeave={() => setFlotante(null)}>
        {ancho > 0 && fuentes.length > 0 && (
          <svg width={ancho} height={altoTotal} role="img" className="block select-none"
               aria-label={`${t("clientesVip.elMes.linea.aria", { mes: nombreDelMes })}. ${resumenParaLeer(nombreDelMes, cuantos)}`}>
            {/* Los fines de semana, con un fondo apenas gris. */}
            {finesDeSemana(d.mes).map((dia) => (
              <rect key={`fds-${dia}`} x={x(dia)} y={EJE} width={paso} height={altoTotal - EJE}
                    className="fill-slate-100 dark:fill-slate-800/50" />
            ))}
            {/* Los días. */}
            {marcas.map((dia) => (
              <text key={`dia-${dia}`} x={x(dia) + paso / 2} y={15} textAnchor="middle" fontSize={11}
                    className={dia === hoy ? "fill-slate-900 font-semibold dark:fill-slate-50" : "fill-slate-500 dark:fill-slate-400"}>
                {dia}
              </text>
            ))}
            <line x1={izq} x2={x(dias) + paso} y1={EJE} y2={EJE} strokeWidth={1} className="stroke-slate-200 dark:stroke-slate-700" />
            {hoy && (
              <line x1={x(hoy) + paso / 2} x2={x(hoy) + paso / 2} y1={EJE} y2={altoTotal} strokeWidth={1}
                    className="stroke-slate-500 dark:stroke-slate-400" />
            )}

            {carriles.map((c, i) => {
              const nombre = t(`clientesVip.elMes.fuente.${c.f}`);
              const n = eventos.filter((e) => e.fuente === c.f).length;
              const ocultos = c.renglones?.ocultos ?? 0;
              const cuenta = ocultos
                ? t(ocultos === 1 ? "clientesVip.elMes.linea.masUno" : "clientesVip.elMes.linea.mas", { n: numero(n), mas: numero(ocultos) })
                : numero(c.f === "precios" ? (c.precios?.columnas.reduce((s, k) => s + k.cambios, 0) ?? 0) : n);
              const adentro = c.arranque + c.rotulo;
              return (
                <g key={c.f}>
                  {i > 0 && <line x1={0} x2={ancho} y1={c.arranque - ENTRE / 2} y2={c.arranque - ENTRE / 2} strokeWidth={1}
                                  className="stroke-slate-200 dark:stroke-slate-700" />}
                  {/* El nombre del carril (con su muestra): a la izquierda o, en el celular, arriba. */}
                  <g transform={`translate(${arriba ? izq : 0}, ${c.arranque + (arriba ? 12 : 10)})`}>
                    <rect x={0} y={-8} width={9} height={9} rx={2} className={PINTURA[c.f].relleno} />
                    <text x={14} y={0} fontSize={12} className="fill-slate-800 font-medium dark:fill-slate-100">
                      {nombre}
                      {arriba && <tspan className="fill-slate-500 font-normal dark:fill-slate-400">{` · ${cuenta}`}</tspan>}
                    </text>
                    {!arriba && <text x={14} y={13} fontSize={11} className="fill-slate-500 dark:fill-slate-400">{cuenta}</text>}
                  </g>

                  {c.renglones?.eventos.map((u) => {
                    const ancho_ = Math.max(4, (u.d1 - u.d0 + 1) * paso - 2);
                    const yb = adentro + u.renglon * RENGLON + (RENGLON - BARRA) / 2;
                    const es = u.e.id === elegido;
                    return marcasDelEvento(u.e, (
                      <>
                        <rect x={x(u.d0)} y={adentro + u.renglon * RENGLON} width={Math.max(ancho_ + 2, 12)} height={RENGLON} fill="transparent" />
                        <rect x={x(u.d0) + 1} y={yb} width={ancho_} height={BARRA} rx={Math.min(4, ancho_ / 2)} className={PINTURA[c.f].relleno} />
                        {es && <rect x={x(u.d0) - 0.5} y={yb - 1.5} width={ancho_ + 3} height={BARRA + 3} rx={5} fill="none" strokeWidth={1.5}
                                     className="stroke-slate-900 dark:stroke-white" />}
                      </>
                    ));
                  })}

                  {c.precios && (() => {
                    const base = adentro + ALTO_PRECIOS + 12;
                    const ancho_ = Math.max(3, Math.min(paso - 2, 18));
                    const mayor = c.precios.columnas.reduce<null | (typeof c.precios.columnas)[number]>((m, k) => (!m || k.cambios > m.cambios ? k : m), null);
                    return (
                      <>
                        <line x1={izq} x2={x(dias) + paso} y1={base} y2={base} strokeWidth={1} className="stroke-slate-300 dark:stroke-slate-600" />
                        {c.precios.columnas.map((k) => {
                          const h = altoDeColumna(k.cambios, c.precios!.maximo, ALTO_PRECIOS);
                          const x0 = x(k.dia) + (paso - ancho_) / 2;
                          const radio = Math.min(4, ancho_ / 2, h);
                          const camino = `M${x0},${base} V${base - h + radio} Q${x0},${base - h} ${x0 + radio},${base - h} H${x0 + ancho_ - radio} Q${x0 + ancho_},${base - h} ${x0 + ancho_},${base - h + radio} V${base} Z`;
                          return marcasDelEvento(k.e, (
                            <>
                              <rect x={x(k.dia)} y={adentro} width={paso} height={ALTO_PRECIOS + 12} fill="transparent" />
                              <path d={camino} className={PINTURA.precios.relleno} />
                              {k.e.id === elegido && <path d={camino} fill="none" strokeWidth={1.5} className="stroke-slate-900 dark:stroke-white" />}
                            </>
                          ));
                        })}
                        {mayor && (
                          <text x={x(mayor.dia) + paso / 2} y={base - altoDeColumna(mayor.cambios, c.precios.maximo, ALTO_PRECIOS) - 4}
                                textAnchor="middle" fontSize={10} className="fill-slate-600 dark:fill-slate-300">
                            {numero(mayor.cambios)}
                          </text>
                        )}
                      </>
                    );
                  })()}
                </g>
              );
            })}
          </svg>
        )}
        {ancho > 0 && fuentes.length === 0 && <p className={`py-6 text-sm ${NOTA}`}>{t("clientesVip.elMes.linea.nada")}</p>}
        {flotante && <Globo f={flotante} ancho={ancho} t={t} idioma={idioma} />}
      </div>
      <p className={`mt-2 text-xs leading-relaxed ${NOTA}`}>
        {t("clientesVip.elMes.linea.leyenda")}{fuentes.includes("precios") ? ` ${t("clientesVip.elMes.linea.leyendaPrecios")}` : ""}
      </p>
    </div>
  );
}

/** Lo que dice un evento al pasar el mouse: la fecha, la fuente (con su rayita de color), el título y lo suyo. */
function Globo({ f, ancho, t, idioma }: { f: Flotante; ancho: number; t: Traducir; idioma: string }) {
  const e = f.e;
  const izquierda = Math.max(4, Math.min(f.x + 12, ancho - 264));
  return (
    <div aria-hidden className="pointer-events-none absolute z-10 w-64 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-card-hover dark:border-slate-700 dark:bg-slate-900"
         style={{ left: izquierda, top: f.y + 14 }}>
      <div className={`flex items-center gap-1.5 ${NOTA}`}>
        <span className={`inline-block h-0.5 w-3 rounded ${PINTURA[e.fuente].fondo}`} />
        {t(`clientesVip.elMes.fuente.${e.fuente}`)} · {textoDeFechas(e.desde, e.hasta, idioma)}
      </div>
      <p className={`mt-1 line-clamp-3 text-sm font-semibold leading-snug ${TINTA}`}>{tituloDe(e, t)}</p>
      <p className={`mt-0.5 line-clamp-2 ${TEXTO_2}`}>{subtituloDe(e, t)}</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// La lista
// ---------------------------------------------------------------------------

/** El título de un evento: el suyo o, en los cambios de precio, los números en el idioma de la pantalla. */
function tituloDe(e: EventoDelMes, t: Traducir): string {
  if (e.fuente === "precios") return t("clientesVip.elMes.precios.titulo", { n: numero(e.numeros.cambios ?? 0) });
  return e.titulo;
}

/** El renglón de abajo del título: el tipo, los canales, quién y el detalle (o, en los precios, cuántos suben y bajan
 *  y en cuántas cadenas). */
function subtituloDe(e: EventoDelMes, t: Traducir): string {
  if (e.fuente === "precios") {
    return t("clientesVip.elMes.precios.detalle", {
      suben: numero(e.numeros.suben ?? 0), bajan: numero(e.numeros.bajan ?? 0), cadenas: numero(e.numeros.cadenas ?? 0),
    });
  }
  const canales = e.canales.length ? e.canales.map((c) => t(`clientesVip.elMes.canal.${c}`)).join(", ")
    : e.fuente === "calendario" ? t("clientesVip.elMes.lista.sinCanal") : null;
  return [e.tipo, canales, e.quien].filter(Boolean).join(" · ");
}

function ListaDeUnaFuente({ fuente, d, elegido, t, idioma }: {
  fuente: Fuente; d: ElMesVip; elegido: string | null; t: Traducir; idioma: string
}) {
  const [abierta, setAbierta] = useState(false);
  const info = d.fuentes[fuente] as InfoDeFuente;
  const lista = ordenDeLaLista(fuente, d.eventos);
  const titulo = `el-mes-lista-${fuente}`;
  let vacio = t(`clientesVip.elMes.vacio.${fuente}`);
  if (fuente === "precios" && info.listas === 0) vacio = t("clientesVip.elMes.vacio.preciosSinListas");
  if (fuente === "competencia" && !info.dias_leidos) vacio = t("clientesVip.elMes.vacio.competenciaSinDias");
  if (fuente === "calendario" && info.limitado && !lista.length) vacio = t("clientesVip.elMes.vacio.calendarioLimitado");
  return (
    <section aria-labelledby={titulo} className={`${TARJETA} overflow-hidden`}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <h4 id={titulo} className={`flex items-center gap-2 text-[0.95rem] font-semibold ${TINTA}`}>
          <Muestra fuente={fuente} /> {t(`clientesVip.elMes.fuenteLarga.${fuente}`)}
        </h4>
        <span className={`text-xs ${NOTA}`}>
          {numero(lista.length)}{fuente === "competencia" && lista.length > 1 ? ` · ${t("clientesVip.elMes.lista.porFuerza")}` : ""}
        </span>
      </div>
      {info.aviso && <AvisoDeHistoria texto={info.aviso} className="mx-4 mt-3" />}
      {info.estado === "error" ? (
        <p role="alert" className="flex items-start gap-2 px-4 py-4 text-sm text-amber-800 dark:text-amber-300">
          <AlertTriangle size={15} aria-hidden className="mt-0.5 shrink-0" /> {info.error}
        </p>
      ) : !lista.length ? (
        <p className={`px-4 py-4 text-sm ${TEXTO_2}`}>{vacio}</p>
      ) : (
        <ul>
          {lista.map((e, i) => aLaVista(i, abierta, e.id === elegido) && (
            <FilaDeEvento key={e.id} e={e} par={i % 2 === 1} elegido={e.id === elegido} t={t} idioma={idioma} />
          ))}
        </ul>
      )}
      {lista.length > A_LA_VISTA && (
        <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-700">
          <VerMas abierto={abierta} onCambio={setAbierta} abrir={t("clientesVip.elMes.lista.verLos", { n: numero(lista.length) })}
                  cerrar={t("clientesVip.elMes.lista.verMenos")} />
        </div>
      )}
    </section>
  );
}

const POR: Record<string, string> = {
  "productos": "porProductos", "el texto": "porTexto", "Valentina": "porValentina", "el nombre": "porNombre",
  "el catálogo de Tienda": "porCatalogo", "toda la tienda": "porTodaLaTienda", "la cadena": "porCadena", "la marca": "porMarca",
};

function FilaDeEvento({ e, par, elegido, t, idioma }: { e: EventoDelMes; par: boolean; elegido: boolean; t: Traducir; idioma: string }) {
  const productos = productosEnUnaLinea(e);
  const fondo = elegido ? "bg-blue-50 ring-2 ring-inset ring-[#2a78d6] dark:bg-slate-700/60 dark:ring-[#5ea2ee]"
    : par ? "bg-slate-100/80 dark:bg-slate-800/60" : "bg-white dark:bg-slate-900";
  const por = e.categorias_por ? POR[e.categorias_por] : null;
  return (
    <li id={`evento-${e.id}`}
        className={`grid gap-x-4 gap-y-1 border-b border-slate-200 px-4 py-3 transition-colors last:border-b-0 hover:bg-blue-50 dark:border-slate-700/70 dark:hover:bg-slate-700/60 md:grid-cols-[6.5rem_minmax(0,1fr)_auto] ${fondo}`}>
      <div className="text-sm">
        <span className={`font-medium tabular-nums ${TINTA}`}>{textoDeFechas(e.desde, e.hasta, idioma)}</span>
        {e.empieza_antes && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.elMes.lista.empezo", { fecha: fechaCorta(e.inicio, idioma) })}</span>}
        {e.sigue_despues && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.elMes.lista.sigue", { fecha: fechaCorta(e.fin, idioma) })}</span>}
      </div>
      <div className="min-w-0">
        <p className={`break-words text-sm font-medium leading-snug ${TINTA}`}>{tituloDe(e, t)}</p>
        <p className={`mt-0.5 break-words text-xs leading-snug ${TEXTO_2}`}>{subtituloDe(e, t)}</p>
        {e.detalle && e.fuente !== "precios" && <p className={`mt-0.5 break-words text-xs leading-snug ${NOTA}`}>{e.detalle}</p>}
        {e.fuente === "precios" && !!e.numeros.por_cadena?.length && (
          <p className={`mt-0.5 text-xs leading-snug ${NOTA}`}>
            {t("clientesVip.elMes.precios.cadenas", { cadenas: e.numeros.por_cadena.slice(0, 4).map((c) => `${c.cadena} ${numero(c.suben + c.bajan)}`).join(" · ") })}
          </p>
        )}
        <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
          {e.categorias.length ? e.categorias.map((c) => <Chip key={c} m="gris" punto={false}>{c}</Chip>)
            : <span className={`text-xs ${NOTA}`}>{t("clientesVip.elMes.lista.sinCategoria")}</span>}
          {por && e.categorias.length > 0 && <span className={`text-xs ${NOTA}`}>{t(`clientesVip.elMes.lista.${por}`)}</span>}
          {e.descuento && <Chip m="azul" punto={false} titulo={t("clientesVip.elMes.lista.descuento")}>{e.descuento}</Chip>}
        </div>
        <p className={`mt-1 break-words text-xs leading-snug ${NOTA}`}>
          {productos
            ? <>
                <span className="font-medium">{t(e.fuente === "precios" ? "clientesVip.elMes.lista.masCambiaron" : "clientesVip.elMes.lista.productos")}</span>{" "}
                {productos.nombres.join("; ")}
                {productos.mas > 0 && ` ${t(productos.nombres.length ? "clientesVip.elMes.lista.yMas" : "clientesVip.elMes.lista.soloCuantos", { n: numero(productos.mas) })}`}
              </>
            : t("clientesVip.elMes.lista.sinProductos")}
        </p>
      </div>
      <div className="flex flex-wrap items-start gap-2 md:flex-col md:items-end">
        <LoDeLaFuente e={e} t={t} />
      </div>
    </li>
  );
}

/** Lo propio de cada fuente, a la derecha del renglón. */
function LoDeLaFuente({ e, t }: { e: EventoDelMes; t: Traducir }) {
  if (e.fuente === "competencia") {
    const f = e.numeros.fuerza;
    return (
      <>
        {f && (
          <Chip m={f.nivel === "fuerte" ? "rojo" : f.nivel === "media" ? "ambar" : "gris"} titulo={f.por_que || undefined}>
            {t(`clientesVip.elMes.fuerza.${f.nivel}`)}
          </Chip>
        )}
        {!!e.numeros.dias_visto && <span className={`text-xs ${NOTA}`}>{t("clientesVip.elMes.lista.vistoDias", { n: numero(e.numeros.dias_visto) })}</span>}
        {e.link && (
          <a href={e.link} target="_blank" rel="noopener noreferrer"
             className={`inline-flex min-h-[44px] items-center gap-1 text-xs font-medium text-[#1d5fb0] underline underline-offset-2 dark:text-[#7cb3f0] md:min-h-0 ${FOCO}`}>
            {t("clientesVip.elMes.lista.verEnLaWeb")} <ExternalLink size={12} aria-hidden />
          </a>
        )}
      </>
    );
  }
  if (e.fuente === "precios") {
    return (
      <span className={`whitespace-nowrap text-xs tabular-nums ${TEXTO_2}`}>
        ▲ {numero(e.numeros.suben ?? 0)} · ▼ {numero(e.numeros.bajan ?? 0)}
      </span>
    );
  }
  if (e.fuente === "vip") {
    return (
      <>
        <Chip m={e.numeros.estado === "medida" ? "violeta" : "ambar"}>{t(`clientesVip.elMes.vipEstado.${e.numeros.estado ?? "esperando"}`)}</Chip>
        <span className={`text-xs tabular-nums ${NOTA}`}>
          {t("clientesVip.elMes.lista.recibieron", { n: numero(e.numeros.recibieron ?? 0), control: numero(e.numeros.control ?? 0) })}
        </span>
      </>
    );
  }
  return e.numeros.piezas ? <span className={`text-xs ${NOTA}`}>{t("clientesVip.elMes.lista.piezas", { n: numero(e.numeros.piezas) })}</span> : null;
}

function fechaCorta(fecha: string, idioma: string): string {
  const [a, m, dd] = fecha.split("-").map(Number);
  try {
    return new Intl.DateTimeFormat(idioma || "es", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
      .format(new Date(Date.UTC(a, m - 1, dd)));
  } catch {
    return fecha;
  }
}
