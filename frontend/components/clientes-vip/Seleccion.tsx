"use client";
// Clientes VIP · Selección (etapa 6, tarjeta #15 de Fidelidad, 22/12/2026): quiénes serían VIP hoy con la regla de
// Fidelidad, quiénes entran, quiénes salen y cuánto de la caída de la venta viene de haberlos elegido en su mejor
// momento. Tres partes, con salto desde la barra: La regla, Hoy y La caída; al pie, sobre qué se calcula.
//
// Lo pide al abrirse (GET /tienda/seleccion, guardado en el proveedor) y, mientras calcula, lo vuelve a mirar cada
// 20 s, solo mientras se está acá (useEtapa6). Cómo se ve en cada estado:
//  - «Acá va»: la herramienta entera; dice qué falta y quién lo pasa y, con permiso, «Cargar archivo» abre la ventana
//    ya en «Venta de todos los clientes» (o «Cargar la regla», si lo que falta es la regla);
//  - calculando: el mensaje con el ícono de espera, sin rojo; falló: el mensaje con «Reintentar»;
//  - desactualizado: lo anterior más tenue, con el aviso arriba.
// La selección es de todos los clientes: con el filtro general, una línea lo dice. «Bajar lista» avisa antes si la
// lista es de un cálculo viejo (X-Lista-Desactualizada) y, si el cálculo no se pudo hacer (409), muestra el «Acá va» y
// no baja nada. «Registrar acción» de los que saldrían usa el grupo no_calificarian en la ventana de siempre.
// La caída (D = A + B + C) va como una barra partida, con cada parte y su rango escritos (dataviz: un solo color por
// parte, en el orden fijo, con 2 px entre tramos y la leyenda con los valores); si alguna parte va para el otro lado
// (la tienda creció), cada una dice en palabras si suma a la caída o la achica. Textos en clientesVip.etapa6.seleccion
// (es, en y pt); lo del servidor (aca_va, mensaje, regla, aviso, supuesto) tal cual.
//
// Lo que encontraron la prueba y la revisión (23/12/2026): los meses en palabras (nada de «2024-T4» ni de S, L y P),
// cada parte de la caída dice si suma a la caída o la achica (antes «+$ 282,7 M» se leía como que el grupo ganó), los
// montos alineados a la derecha y sin cortarse en el celular, un lado con menos de 10 clientes dice solo cuántos son,
// el «no cruza» una sola vez, un recálculo que falló encima de uno anterior se ve (tenue, con el aviso y «Volver a
// calcular»), y la ventana de la regla dice siempre por qué «Guardar» está apagado (también si toca más de 4
// trimestres o si los meses mínimos no entran) y entiende «10/2024» en Firefox y Safari.
import { useEffect, useState, type ReactNode } from "react";
import { ClipboardPlus, Download, Loader2, Pencil } from "lucide-react";
import { clientesVipEtapa6Api } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import Ventana from "@/components/ui/Ventana";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { plataConSigno } from "@/lib/clientes-vip/gestion";
import { numero, plata, type LadoDeSeleccionVip, type SeleccionVip } from "@/lib/clientes-vip/tipos";
import {
  enOrden, falloConLoAnterior, ladoDeLaParte, leerMesEscrito, loQueFaltaEnLaRegla, partesDeLaCaida, pct, queHacerConLaLista,
  queMostrar, sinCortes, ventanaEnMeses, type ClaveDeLaParte,
} from "@/lib/clientes-vip/etapa6";
import { CAJA } from "./Piezas";
import { NoSeFiltra, Seccion } from "./Gestion";
import { AcaVaDelServidor, AlPie, BOTON_CHICO, Cifra, EstadoDelCalculo, FUERTE, NOTA, RotuloEstimacion, TEXTO } from "./Etapa6Piezas";
import { useAncla, useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.seleccion";

/** Los colores de las partes de la caída (dataviz: los primeros tres del orden categórico, validados en claro y en
 *  oscuro); B y C juntas llevan el de B. */
const COLOR: Record<ClaveDeLaParte, string> = {
  A: "bg-[#2a78d6] dark:bg-[#3987e5]",
  B: "bg-[#eb6834] dark:bg-[#d95926]",
  C: "bg-[#1baf7a] dark:bg-[#199e70]",
  BC: "bg-[#eb6834] dark:bg-[#d95926]",
};

/** Baja un archivo que ya llegó, con el nombre que manda el servidor. */
function guardarArchivo(blob: Blob, nombre: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

type EstadoDeLaLista =
  | { paso: "bajando" }
  | { paso: "avisar"; blob: Blob; nombre: string }
  | { paso: "acaVa"; texto: string }
  | { paso: "error" };

/** «Bajar lista» de los que entran o salen: si la lista es de un cálculo viejo, avisa antes («Bajar igual»); si el
 *  cálculo no se pudo hacer (409), el «Acá va» y no se baja nada. */
function BajarLista({ quien }: { quien: "entran" | "salen" }) {
  const { t } = useVip();
  const [e, setE] = useState<EstadoDeLaLista | null>(null);
  async function bajar() {
    setE({ paso: "bajando" });
    try {
      const r = await clientesVipEtapa6Api.listaDeSeleccion(quien);
      const que = queHacerConLaLista(r.status, r.headers.get("X-Lista-Desactualizada"));
      if (que === "acaVa") {
        const cuerpo = await r.json().catch(() => null) as { detail?: unknown } | null;
        setE({ paso: "acaVa", texto: typeof cuerpo?.detail === "string" ? cuerpo.detail : t(`${K}.hoy.noSeBajo`) });
        return;
      }
      if (que === "error") { setE({ paso: "error" }); return; }
      const blob = await r.blob();
      const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? `vip_seleccion_${quien}.csv`;
      if (que === "avisar") { setE({ paso: "avisar", blob, nombre }); return; }
      guardarArchivo(blob, nombre);
      setE(null);
    } catch {
      setE({ paso: "error" });
    }
  }
  return (
    <>
      <button type="button" onClick={bajar} disabled={e?.paso === "bajando"} className={BOTON_CHICO}
              aria-label={t(`${K}.hoy.bajarDe.${quien}`)}>
        {e?.paso === "bajando" ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Download size={14} aria-hidden />}
        {t(`${K}.hoy.bajarLista`)}
      </button>
      {e?.paso === "avisar" && (
        <div role="alert" className="basis-full rounded-md border border-amber-300 p-3 text-sm text-amber-900 dark:border-amber-600/60 dark:text-amber-200">
          <p>{t(`${K}.hoy.desactualizada`)}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" onClick={() => { guardarArchivo(e.blob, e.nombre); setE(null); }} className={BOTON_CHICO}>{t(`${K}.hoy.bajarIgual`)}</button>
            <button type="button" onClick={() => setE(null)} className={BOTON_CHICO}>{t(`${K}.hoy.cancelar`)}</button>
          </div>
        </div>
      )}
      {e?.paso === "acaVa" && <p role="alert" className={`basis-full text-sm ${TEXTO}`}>{e.texto}</p>}
      {e?.paso === "error" && <p role="alert" className="basis-full text-sm text-red-700 dark:text-red-400">{t(`${K}.hoy.noSeBajo`)}</p>}
    </>
  );
}

function LaRegla({ d }: { d: SeleccionVip }) {
  const { t, idioma, carga, setEditandoRegla } = useVip();
  const r = d.regla;
  const cargada = d.regla_cargada;
  const fecha = cargada?.cargada ? new Intl.DateTimeFormat(idioma.startsWith("es") ? "es-UY" : idioma, {
    timeZone: "America/Montevideo", day: "numeric", month: "long", year: "numeric" }).format(new Date(cargada.cargada)) : null;
  return (
    <Seccion id="regla" titulo={t(`${K}.regla.titulo`)} frase={t(`${K}.regla.frase`)}>
      <div className={`${CAJA} p-5`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className={`text-xs ${NOTA}`}>
              {r?.origen === "cargada" ? t(`${K}.regla.cargada`) : t(`${K}.regla.deducida`)}
              {r?.origen === "cargada" && fecha ? ` · ${t(`${K}.regla.cargadaEl`, { fecha })}` : ""}
            </p>
            {r?.texto && <p className={`mt-1 text-base ${FUERTE}`}>{r.texto}</p>}
          </div>
          {carga && (
            <button type="button" onClick={() => setEditandoRegla(true)} className={BOTON_CHICO}>
              <Pencil size={14} aria-hidden /> {t(cargada ? `${K}.regla.cambiar` : `${K}.regla.cargar`)}
            </button>
          )}
        </div>
        {r?.aviso_ventana && <p className="mt-3 text-sm text-amber-800 dark:text-amber-300">{r.aviso_ventana}</p>}
        <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          {r?.origen === "cargada" && r.elegidos !== undefined && (
            <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.regla.elige`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{t(`${K}.regla.clientes`, { n: numero(r.elegidos) })}</dd></div>
          )}
          {r?.origen === "cargada" && r.vip_que_elige_pct !== undefined && (
            <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.regla.vipQueElige`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{pct(r.vip_que_elige_pct)}</dd></div>
          )}
          {r?.origen === "cargada" && r.elegidos_que_son_vip_pct !== undefined && (
            <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.regla.elegidosQueSonVip`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{pct(r.elegidos_que_son_vip_pct)}</dd></div>
          )}
          {r?.coincidencia !== undefined && (
            <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.regla.coincidencia`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{pct(100 * r.coincidencia)}</dd></div>
          )}
        </dl>
        <AlPie><p>{t(r?.origen === "cargada" ? `${K}.regla.pieCargada` : `${K}.regla.pieDeducida`)}</p></AlPie>
      </div>
    </Seccion>
  );
}

function Lado({ titulo, lado, ventanas, children }: {
  titulo: string; lado: LadoDeSeleccionVip; ventanas: { entonces: string; hoy: string }; children?: ReactNode
}) {
  const { t } = useVip();
  // La regla de «menos de 10» de la etapa: con pocos, la venta sería la de esas personas.
  const pocos = lado.clientes > 0 && lado.clientes < 10;
  return (
    <div className={`${CAJA} flex min-w-0 flex-col p-5`}>
      <Cifra titulo={titulo} valor={t(`${K}.regla.clientes`, { n: numero(lado.clientes) })}>
        {pocos ? <p>{t(`${K}.hoy.pocos`)}</p> : (
          <>
            <p>{t(`${K}.hoy.ventaEn`, { ventana: ventanas.entonces, plata: sinCortes(plata(lado.venta_entonces)) })}</p>
            <p>{t(`${K}.hoy.ventaEn`, { ventana: ventanas.hoy, plata: sinCortes(plata(lado.venta_hoy)) })}</p>
          </>
        )}
      </Cifra>
      {children && <div className="mt-auto flex flex-wrap gap-2 pt-4">{children}</div>}
    </div>
  );
}

function Hoy({ d }: { d: SeleccionVip }) {
  const v = useVip();
  const { t, idioma } = v;
  const h = d.hoy;
  if (!h) return null;
  const ventanas = { entonces: ventanaEnMeses(t, h.ventana_entonces, idioma), hoy: ventanaEnMeses(t, h.ventana_hoy, idioma) };
  const registrar = () => v.setRegistrando({
    clave: "no_calificarian", nombre: t(`${K}.hoy.grupoSalen`), clientes: h.saldrian.clientes,
    mes: v.g?.mes ?? v.ultimoMes ?? "", filtro: null,
  });
  return (
    <Seccion id="hoy" titulo={t(`${K}.hoy.titulo`)} frase={t(`${K}.hoy.frase`, { hoy: ventanas.hoy, entonces: ventanas.entonces })}>
      <div className="grid gap-3 sm:grid-cols-3">
        <Lado titulo={t(`${K}.hoy.seguirian`)} lado={h.seguirian} ventanas={ventanas} />
        <Lado titulo={t(`${K}.hoy.saldrian`)} lado={h.saldrian} ventanas={ventanas}>
          {h.saldrian.clientes > 0 && <BajarLista quien="salen" />}
          {h.saldrian.clientes > 0 && (
            <button type="button" onClick={registrar} className={BOTON_CHICO} title={t("clientesVip.acciones.registrar.botonTitulo")}>
              <ClipboardPlus size={14} aria-hidden /> {t("clientesVip.acciones.registrar.boton")}
            </button>
          )}
        </Lado>
        <Lado titulo={t(`${K}.hoy.entrarian`)} lado={h.entrarian} ventanas={ventanas}>
          {h.entrarian.clientes > 0 && <BajarLista quien="entran" />}
        </Lado>
      </div>
      <div className={`space-y-1 text-xs leading-relaxed ${NOTA}`}>
        {(h.umbral_entonces !== null || h.umbral_hoy !== null) && (
          <p>{t(`${K}.hoy.umbrales`, { entonces: sinCortes(plata(h.umbral_entonces)), ventanaEntonces: ventanas.entonces, hoy: sinCortes(plata(h.umbral_hoy)) })}</p>
        )}
        {h.aviso_tope && <p className="text-amber-800 dark:text-amber-300">{h.aviso_tope}</p>}
        <p>{textoServidor(t, h.regla, h.regla_clave)}</p>
      </div>
    </Seccion>
  );
}

function LaCaida({ d }: { d: SeleccionVip }) {
  const { t, idioma } = useVip();
  const c = d.caida;
  if (!c) return null;
  const { partes, partida, juntas } = partesDeLaCaida(c);
  const nombre = (k: ClaveDeLaParte) => t(`${K}.caida.parte.${k}`);
  // Los montos sin signo y, si alguna parte va para el otro lado, cada una dice en palabras si suma a la caída o la
  // achica (antes, «+» y «−» que se leían al revés). Sin cortarse entre el «$» y el número.
  const monto = (x: number) => sinCortes(plata(Math.abs(x)));
  const rango = (r: [number, number] | null) => {
    if (!r) return null;
    // Un rango que cruza el cero (de achicar a sumar) se dice con su signo.
    const cruza = r[0] < 0 !== r[1] < 0;
    const f = (x: number) => sinCortes(cruza ? plataConSigno(x) : plata(Math.abs(x)));
    const [a, b] = cruza ? enOrden(r) : enOrden([Math.abs(r[0]), Math.abs(r[1])]);
    return t(`${K}.caida.rango`, { a: f(a), b: f(b) });
  };
  const ventana = (x: string | undefined) => ventanaEnMeses(t, x, idioma);
  const h = c.horizonte_trimestres;
  return (
    <section id="caida" aria-labelledby="caida-titulo" className="scroll-mt-20 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id="caida-titulo" className={`text-lg font-semibold ${FUERTE}`}>{t(`${K}.caida.titulo`)}</h2>
          <p className="mt-1 max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t(`${K}.caida.frase`)}</p>
        </div>
        <RotuloEstimacion />
      </div>
      <div className={`${CAJA} p-5`}>
        <p className={`text-base ${FUERTE}`}>
          {t(c.D >= 0 ? `${K}.caida.cayo` : `${K}.caida.crecio`, {
            plata: plata(Math.abs(c.D)), vs: plata(c.V_S), S: ventana(c.ventanas.S), vl: plata(c.V_L), L: ventana(c.ventanas.L) })}
        </p>
        {partes.length > 0 && partida && (
          // La barra partida: un tramo por parte, del ancho de su parte de la caída (2 px entre tramos). Cada tramo dice
          // su nombre, su monto y su parte al pasar el mouse; la leyenda de abajo los repite escritos.
          <div role="img" aria-label={partes.map((p) => `${nombre(p.clave)}: ${plata(p.valor)} (${pct(p.ancho, 0)})`).join("; ")}
               className="mt-4 flex h-6 w-full gap-0.5">
            {partes.filter((p) => p.ancho > 0).map((p) => (
              <span key={p.clave} title={`${nombre(p.clave)}: ${plata(p.valor)} (${pct(p.ancho, 0)})`}
                    className={`block h-full rounded ${COLOR[p.clave]}`} style={{ width: `${p.ancho}%` }} />
            ))}
          </div>
        )}
        {/* Cada parte: el nombre a la izquierda y el monto a la derecha, en la misma fila (también a 390 px: antes, los
            montos con rango bajaban a otra línea, al medio). */}
        <ul className="mt-4 space-y-2.5" aria-label={t(`${K}.caida.partes`)}>
          {partes.map((p) => (
            <li key={p.clave} className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 text-sm">
              <span className={`flex min-w-0 items-start gap-2 ${TEXTO}`}>
                <span aria-hidden className={`mt-1 inline-block h-2.5 w-2.5 shrink-0 rounded-sm ${COLOR[p.clave]}`} />
                <span className="min-w-0 break-words">
                  {nombre(p.clave)}
                  {!partida && <span className={`block text-xs ${NOTA}`}>{t(`${K}.caida.lado.${ladoDeLaParte(c.D, p.valor)}`)}</span>}
                </span>
              </span>
              <span className="text-right tabular-nums">
                <span className={`whitespace-nowrap font-semibold ${FUERTE}`}>{monto(p.valor)}</span>
                {partida && <span className={`whitespace-nowrap ${NOTA}`}> · {pct(p.ancho, 0)}</span>}
                {p.rango && <span className={`block text-xs ${NOTA}`}>{rango(p.rango)}</span>}
              </span>
            </li>
          ))}
        </ul>
        {!partida && partes.length > 0 && <p className={`mt-3 text-xs ${NOTA}`}>{t(`${K}.caida.conSigno`)}</p>}
        <p className={`mt-4 text-sm ${TEXTO}`}>
          {c.ventanas.P ? t(`${K}.caida.ventanasConP`, { S: ventana(c.ventanas.S), L: ventana(c.ventanas.L), P: ventana(c.ventanas.P) })
            : t(`${K}.caida.ventanas`, { S: ventana(c.ventanas.S), L: ventana(c.ventanas.L) })}
        </p>
        {h !== undefined && h > 0 && (
          <p className={`mt-1 text-xs ${NOTA}`}>{t(h === 1 ? `${K}.caida.horizonteUno` : `${K}.caida.horizonte`, { h })}</p>
        )}
        {/* Sin P (el archivo no llega tan atrás): B y C van juntas y el «Acá va» dice cuántos trimestres faltan. */}
        {c.aca_va && <div className="mt-4"><AcaVaDelServidor enLinea texto={c.aca_va} clave={c.aca_va_clave} /></div>}
        {juntas && !c.aca_va && <p className={`mt-3 text-xs ${NOTA}`}>{t(`${K}.caida.juntas`)}</p>}
        {(c.dejaron !== undefined || c.siguen_menos !== undefined) && (
          <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-slate-100 pt-3 dark:border-slate-800">
            {c.dejaron !== undefined && (
              <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.caida.dejaron`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{numero(c.dejaron)}</dd></div>
            )}
            {c.siguen_menos !== undefined && (
              <div><dt className={`text-xs ${NOTA}`}>{t(`${K}.caida.siguenMenos`)}</dt><dd className={`mt-0.5 text-lg font-semibold ${FUERTE}`}>{numero(c.siguen_menos)}</dd></div>
            )}
          </dl>
        )}
        <AlPie>
          <p>{textoServidor(t, c.regla, c.regla_clave)}</p>
          <p>{textoServidor(t, c.supuesto, c.supuesto_clave)}</p>
        </AlPie>
      </div>
    </section>
  );
}

function SobreQue({ d }: { d: SeleccionVip }) {
  const { t, idioma } = useVip();
  const q = d.calidad;
  if (!q) return null;
  const tri = q.trimestres;
  return (
    <div className={`space-y-1 border-t border-slate-200 pt-4 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>
      <p className={`text-sm font-semibold ${TEXTO}`}>{t(`${K}.sobreQue.titulo`)}</p>
      <p>{t(`${K}.sobreQue.vip`, { n: numero(q.vip_en_el_archivo), de: numero(q.vip), pct: pct(q.pct) })}</p>
      {tri.length > 0 && <p>{t(`${K}.sobreQue.trimestres`, { n: tri.length, ventana: ventanaEnMeses(t, `${tri[0]} a ${tri[tri.length - 1]}`, idioma) })}</p>}
      <p>{t(`${K}.sobreQue.resumen`, { total: q.clientes_total === null ? "—" : numero(q.clientes_total), resumen: numero(q.clientes_en_el_resumen), tope: numero(q.tope) })}</p>
      {/* El «no cruza» ya va arriba, en el «Acá va»: no se repite. */}
      {q.aviso && q.aviso !== d.aca_va && <p className="text-amber-800 dark:text-amber-300">{q.aviso}</p>}
    </div>
  );
}

export default function Seleccion() {
  const v = useVip();
  const { t, carga, hay, e6 } = v;
  const s = e6.seleccion;
  const d = s.datos;
  const que = !d && s.error ? "error" : queMostrar(d);
  useAncla(!!d?.hoy || !!d?.regla);
  const hayLoCalculado = !!d && !!(d.regla || d.hoy || d.caida);
  // El último cálculo falló y quedó lo anterior: tenue, con el aviso arriba y «Volver a calcular» (quien carga).
  const conLoAnterior = falloConLoAnterior(d, hayLoCalculado);
  const tenue = que === "desactualizado" || conLoAnterior;

  return (
    <div className="space-y-10">
      {hay && <NoSeFiltra enLinea motivo={t(`${K}.noSeFiltra`)} />}
      {que === "aca_va" && d?.aca_va && (
        <AcaVaDelServidor titulo={t(`${K}.acaVa.titulo`)} texto={d.aca_va} clave={d.aca_va_clave}>
          <p className={`basis-full text-sm ${NOTA}`}>{t(`${K}.acaVa.quien`)}</p>
          {carga && (d.regla?.aca_va
            ? <button type="button" onClick={() => v.setEditandoRegla(true)} className={BOTON_CHICO}><Pencil size={14} aria-hidden /> {t(`${K}.regla.cargar`)}</button>
            : <button type="button" onClick={() => v.setCargando("todos")} className={BOTON_CHICO}>{t("clientesVip.etapa6.cargarArchivo")}</button>)}
        </AcaVaDelServidor>
      )}
      {que !== "aca_va" && que !== "listo" && (
        <EstadoDelCalculo que={que} mensaje={d?.mensaje} error={s.error} onReintentar={e6.reintentarSeleccion}
                          onVolverACalcular={carga ? () => e6.recalcular("seleccion") : undefined} />
      )}
      {/* Un error al volver a mirar: lo de antes queda a la vista. */}
      {d && s.error && que !== "error" && <EstadoDelCalculo que="error" error={s.error} onReintentar={e6.reintentarSeleccion} />}
      {d && hayLoCalculado && que !== "aca_va" && (
        <div className={`space-y-10 transition-opacity ${tenue ? "opacity-60" : ""}`} aria-busy={que === "desactualizado"}>
          {d.regla && <LaRegla d={d} />}
          <Hoy d={d} />
          <LaCaida d={d} />
        </div>
      )}
      {d && que !== "cargando" && <SobreQue d={d} />}
    </div>
  );
}

/** La ventana «Regla de selección» (chica): la carga Fidelidad, desde Selección › La regla (solo con permiso de carga).
 *  Al guardar, vuelve con «calculando» y Selección se vuelve a pedir sola. */
export function VentanaDeLaRegla({ onCerrar, onOcupado, intentoDeCerrar }: {
  onCerrar: () => void; onOcupado?: (si: boolean) => void; intentoDeCerrar?: number
}) {
  const v = useVip();
  const { t } = v;
  const antes = v.e6.seleccion.datos?.regla_cargada ?? null;
  const [x, setX] = useState({
    desde: antes?.desde ?? "", hasta: antes?.hasta ?? "", criterio: (antes?.criterio ?? "top") as "top" | "monto",
    n: antes?.n ? String(antes.n) : "", monto: antes?.monto_min ? String(antes.monto_min) : "", meses: String(antes?.meses_min ?? 0),
  });
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffectOcupado(guardando, onOcupado);
  const n = x.n.trim() ? Number(x.n.replace(/\./g, "")) : null;
  const monto = Number(x.monto.replace(/\./g, "").replace(",", "."));
  const mm = Number(x.meses);
  // Siempre dice por qué «Guardar» está apagado (lib/clientes-vip/etapa6.ts, las mismas cuentas que el servidor).
  const loQueFalta = loQueFaltaEnLaRegla(x);
  const falta = loQueFalta ? t(`${K}.ventana.${loQueFalta.clave}`, loQueFalta.valores) : null;

  async function guardar() {
    if (falta) return;
    setGuardando(true);
    setError(null);
    try {
      await clientesVipEtapa6Api.guardarRegla({
        desde: leerMesEscrito(x.desde) ?? x.desde, hasta: leerMesEscrito(x.hasta) ?? x.hasta, criterio: x.criterio, meses_min: mm,
        ...(x.criterio === "top" ? { n } : { monto_min: monto }),
      });
      v.e6.despuesDeOtraCarga("regla");
      onCerrar();
    } catch (e) {
      setError(extractErrorDetail(e, t(`${K}.ventana.noSeGuardo`)));
    } finally {
      setGuardando(false);
    }
  }

  const CAMPO = "mt-1 block w-full min-h-[44px] rounded-md border border-slate-300 bg-white px-3 text-base text-slate-900 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 md:min-h-[40px] md:text-sm";
  const ETIQUETA = `block text-sm ${TEXTO}`;
  const BOTON = "min-h-[44px] px-4 py-2 md:min-h-[40px]";
  return (
    <Ventana titulo={t(`${K}.ventana.titulo`)} onCerrar={onCerrar} ancho="chica" bloqueada={guardando}
             avisoBloqueada={t(`${K}.ventana.esperar`)} intentoDeCerrar={intentoDeCerrar}
             pie={<>
               <button type="button" onClick={onCerrar} className={`btn-secondary ${BOTON} flex-1 md:flex-none`}>{t(`${K}.ventana.cancelar`)}</button>
               <button type="button" onClick={guardar} disabled={!!falta || guardando} className={`btn-primary ${BOTON} flex-1 md:flex-none`}>
                 {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}
                 {t(guardando ? `${K}.ventana.guardando` : `${K}.ventana.guardar`)}
               </button>
             </>}>
      <div className="space-y-4">
        <p className={`text-sm ${NOTA}`}>{t(`${K}.ventana.bajada`)}</p>
        <div className="grid grid-cols-2 gap-3">
          <label className={ETIQUETA}>{t(`${K}.ventana.desde`)}
            <input type="month" value={x.desde} onChange={(e) => setX({ ...x, desde: e.target.value })} className={CAMPO}
                   placeholder="10/2024" aria-describedby={falta ? "regla-falta" : undefined} />
          </label>
          <label className={ETIQUETA}>{t(`${K}.ventana.hasta`)}
            <input type="month" value={x.hasta} onChange={(e) => setX({ ...x, hasta: e.target.value })} className={CAMPO}
                   placeholder="09/2025" aria-describedby={falta ? "regla-falta" : undefined} />
          </label>
        </div>
        <fieldset>
          <legend className={ETIQUETA}>{t(`${K}.ventana.criterio`)}</legend>
          <div className="mt-1 space-y-1">
            {(["top", "monto"] as const).map((c) => (
              <label key={c} className={`flex min-h-[44px] items-center gap-2 text-sm md:min-h-[36px] ${TEXTO}`}>
                <input type="radio" name="criterio-regla" checked={x.criterio === c} onChange={() => setX({ ...x, criterio: c })} />
                {t(`${K}.ventana.${c}`)}
              </label>
            ))}
          </div>
        </fieldset>
        {x.criterio === "top" ? (
          <label className={ETIQUETA}>{t(`${K}.ventana.n`)}
            <input inputMode="numeric" value={x.n} onChange={(e) => setX({ ...x, n: e.target.value })} className={CAMPO} />
          </label>
        ) : (
          <label className={ETIQUETA}>{t(`${K}.ventana.montoMin`)}
            <input inputMode="decimal" value={x.monto} onChange={(e) => setX({ ...x, monto: e.target.value })} className={CAMPO} />
          </label>
        )}
        <label className={ETIQUETA}>{t(`${K}.ventana.mesesMin`)}
          <input type="number" min={0} max={12} value={x.meses} onChange={(e) => setX({ ...x, meses: e.target.value })} className={CAMPO}
                 aria-describedby={falta ? "regla-falta" : undefined} />
        </label>
        {/* Por qué «Guardar» está apagado: siempre (antes, solo con «desde» o «hasta» escritos), atado a los campos y
            anunciado al cambiar. */}
        <p id="regla-falta" role="status" aria-live="polite" className="min-h-[1.25rem] text-sm text-amber-800 dark:text-amber-300">{falta ?? ""}</p>
        <p className={`text-xs leading-relaxed ${NOTA}`}>{t(`${K}.ventana.nota`)}</p>
        {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      </div>
    </Ventana>
  );
}

/** Avisa si está trabajando (la ventana no se cierra con «atrás» mientras guarda). */
function useEffectOcupado(si: boolean, onOcupado?: (si: boolean) => void) {
  useEffect(() => { onOcupado?.(si); }, [si, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);
}
