"use client";
// Comparar dos grupos lado a lado (etapa 3, Emilia, 21/12/2026: «por ejemplo Ecommerce contra Salón»). El grupo A es
// el filtro general; el B se elige acá, con la misma fila (por defecto, el contrario del primer corte). Venta,
// clientes que compraron, frecuencia, ticket y riesgo de cada uno, con su variación contra los mismos clientes un año
// antes; la probabilidad de abandono de Valentina y la venta esperada van como «Estimación», sin variación. Si los
// grupos comparten clientes, lo dice. Lo arma el servidor en una consulta (/clientes-vip/gestion/comparar, unos 50 ms).
//
// Revisión del 22/12/2026: sin filtro arriba, A son todos los VIP y no se compara nada hasta elegir B (antes B era
// Salón y se comparaba todos contra Salón); con un botón para comparar los dos canales. Si la comparación falla, la
// fila del grupo B no se queda «calculando»; un servidor de antes (sin la ruta) no muestra «Not Found»; y lo que manda
// el servidor (el grupo, «sobre cuántos», los avisos) va en el idioma de la pantalla.
//
// Las herramientas (22/12/2026, Ivan: «la comparación de dos grupos estaría buena que se abra en un modal»): va adentro
// de una ventana (components/ui/Ventana.tsx) que se abre desde la fila del filtro o desde el Perfil, y queda en el link
// (comparar=1). Se pide al abrirla y la respuesta queda guardada en el proveedor por la clave del pedido: abrir dos
// veces lo mismo es un solo pedido. «Comparar Ecommerce contra Salón» cambia A solo acá (antes cambiaba el filtro de
// todo el informe, tapado por la ventana) y lo dice, con la vuelta al filtro. Adentro no hay cajas: líneas.
import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Loader2 } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  avisosDelGrupo, claveDelFiltro, esServidorViejo, estadoDelError, esVacio, mesEn, sobreDelGrupoB, sobreEn, textoDelFiltroEn,
  textoDelGrupo, type Filtro, type LadoComparado, type Medida, type Traducir,
} from "@/lib/clientes-vip/filtro";
import { claveDeLaComparacion } from "@/lib/clientes-vip/herramientas";
import { puntos } from "@/lib/clientes-vip/gestion";
import { mesCorto, numero, plata } from "@/lib/clientes-vip/tipos";
import { Estimacion } from "./Gestion";
import FiltroGeneral from "./FiltroGeneral";
import { Cambio } from "./Piezas";
import { useVip, type RespuestaDeComparar } from "./ProveedorVip";

const NOTA = "text-slate-500 dark:text-slate-400";

function Celda({ valor, debajo }: { valor: ReactNode; debajo?: ReactNode }) {
  return (
    <td className="px-2 py-2 text-right align-top">
      <span className="block whitespace-nowrap tabular-nums font-medium text-slate-800 dark:text-slate-100">{valor}</span>
      {/* Lo de abajo se parte si no entra (en el celular, las dos columnas son angostas). */}
      {debajo && <span className="mt-0.5 block text-xs leading-snug">{debajo}</span>}
    </td>
  );
}

export default function CompararGrupos({ mes, a, b, bElegido, onCambiarB, onVolverB, onCompararCanales, sucursales, hayCanal,
  version, aEsDeLaComparacion = false, onVolverAlFiltro, persona }: {
  /** El mes que se mira (null: el último). */
  mes: string | null
  /** El grupo A: el filtro general o, con «Ecommerce contra Salón», ese (solo en la comparación). */
  a: Filtro
  /** El grupo B que se compara (el elegido o el de por defecto). */
  b: Filtro
  /** Si B lo eligió alguien (está en el link) o es el de por defecto. */
  bElegido: boolean
  onCambiarB: (f: Filtro) => void
  onVolverB: () => void
  /** Sin grupos: compara Ecommerce (A, solo acá: el filtro del informe no cambia) contra Salón (B). */
  onCompararCanales?: () => void
  sucursales: string[] | null
  hayCanal: boolean
  version: number
  /** A no es el filtro del informe sino el de «Ecommerce contra Salón»: lo dice, con la vuelta al filtro. */
  aEsDeLaComparacion?: boolean
  onVolverAlFiltro?: () => void
  /** Si el sexo y la edad se pueden usar en el grupo B (etapa 6: vs_sexo y vs_edad). */
  persona?: { habilitado: boolean; motivo: string | null }
}) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const { comparaciones, guardarComparacion } = useVip();
  const claveA = claveDelFiltro(a);
  const claveB = claveDelFiltro(b);
  const nada = esVacio(a) && esVacio(b);
  const iguales = claveA === claveB;
  const pedido = claveDeLaComparacion(mes, claveA, claveB, version);
  const guardada = comparaciones.get(pedido);
  // Lo último que se vio queda a la vista (más tenue) mientras llega la comparación con otro grupo B (se guarda al
  // leerlo, durante el render: el patrón de React para lo que sale de otra cosa).
  const [ultima, setUltima] = useState<{ pedido: string; r: RespuestaDeComparar } | null>(null);
  if (guardada && ultima?.r !== guardada) setUltima({ pedido, r: guardada });
  const r = guardada ? { pedido, ...guardada } : ultima ? { pedido: ultima.pedido, ...ultima.r } : null;

  useEffect(() => {
    // Ya guardada (y sin error): no se pide de nuevo. Con error, al abrir la ventana otra vez se vuelve a probar.
    if (nada || iguales || (guardada && !guardada.error)) return;
    let vigente = true;
    clientesVipApi.comparar(mes, a, b)
      .then(({ data }) => { guardarComparacion(pedido, { datos: data, error: null, espera: false }); })
      .catch((e) => {
        if (!vigente) return;
        // Un servidor de antes (Vercel publica antes que Render): sin la ruta, no «Not Found».
        const error = esServidorViejo(e)
          ? t(esVacio(a) && esVacio(b) ? "clientesVip.filtro.servidorViejoSinFiltro" : "clientesVip.filtro.servidorViejo")
          : extractErrorDetail(e, "No se pudieron comparar los dos grupos.");
        guardarComparacion(pedido, { datos: null, error, espera: estadoDelError(e) === 409 });
      });
    return () => { vigente = false; };
    // Los grupos entran por su clave (van en `pedido`); lo guardado se mira al abrir y al cambiar el pedido.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nada, iguales, pedido]);

  const alDia = r?.pedido === pedido;
  const d = r?.datos ?? null;
  // 409: el perfil del mes todavía se arma (se dice sin rojo: no es un error de nadie).
  const colorDelError = r?.espera ? "text-amber-800 dark:text-amber-300" : "text-red-700 dark:text-red-400";
  const sobreB = sobreDelGrupoB({ nada, iguales, alDia, sobre: d && alDia ? sobreEn(t, idioma, d.b, !esVacio(b)) : null,
                                  error: alDia ? r?.error ?? null : null }, t("clientesVip.comparar.noSeCalculo"));
  const cargando = !nada && !iguales && !alDia;
  // «vs nov 25» sin cortes: en el celular la columna es angosta y el «25» quedaba solo en otro renglón.
  const contra = d ? t("clientesVip.comparar.contra", { mes: mesCorto(d.anterior) }).replace(/ /g, "\u00a0") : "";

  const medida = (m: Medida, formato: (x: number | null) => string) => (
    <Celda valor={formato(m.ahora)} debajo={<Cambio v={m.variacion} contra={contra} />} />
  );
  const fila = (titulo: ReactNode, celda: (l: LadoComparado) => ReactNode) => d && (
    <tr className="border-t border-slate-100 dark:border-slate-800">
      <th scope="row" className="py-2 pr-2 text-left align-top text-sm font-normal text-slate-700 dark:text-slate-200">{titulo}</th>
      {celda(d.lados.A)}
      {celda(d.lados.B)}
    </tr>
  );
  const pct = (x: number | null) => (x === null ? "—" : `${numero(x, 1)}%`);

  return (
    <div id="comparar" className="space-y-3">
        <p className="max-w-3xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          {d ? t("clientesVip.comparar.frase", { mes: mesEn(d.mes, idioma), anterior: mesEn(d.anterior, idioma) }) : t("clientesVip.comparar.fraseSinMes")}
        </p>
        {aEsDeLaComparacion ? (
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-700 dark:text-slate-200">
            <span>{t("clientesVip.comparar.aSoloAca", { grupo: textoDelFiltroEn(t, a, sucursales ?? []) })}</span>
            {onVolverAlFiltro && (
              <button type="button" onClick={onVolverAlFiltro} className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">
                {t("clientesVip.comparar.volverAlFiltro")}
              </button>
            )}
          </p>
        ) : (
          <p className={`text-xs ${NOTA}`}>
            {t("clientesVip.comparar.aEsElFiltro")}{!bElegido && !esVacio(a) ? ` ${t("clientesVip.comparar.bPorDefecto")}` : ""}
          </p>
        )}
        {/* Sin cajas adentro de la ventana (Lucía: nunca una tarjeta dentro de otra): el grupo B y la tabla, separados
            por una línea. */}
        <div className="border-t border-slate-200 pt-3 dark:border-slate-800">
          <FiltroGeneral id="filtro-grupo-b" sinCaja filtro={b} onCambio={onCambiarB} sucursales={sucursales} hayCanal={hayCanal}
                         etiqueta={t("clientesVip.filtro.grupoB")} conLink={false} cargando={cargando && !!r} persona={persona}
                         sobre={sobreB}
                         onLimpiar={bElegido ? onVolverB : undefined}
                         textoLimpiar={bElegido ? t("clientesVip.comparar.volverAlDeSiempre") : undefined} />
        </div>

        <div className="border-t border-slate-200 pt-4 dark:border-slate-800">
          {nada || iguales ? (
            <div className={`flex flex-wrap items-center gap-x-3 gap-y-2 text-sm ${NOTA}`}>
              <p>{nada ? t(hayCanal && onCompararCanales ? "clientesVip.comparar.elegirAlgo" : "clientesVip.comparar.elegirAlgoSinCanal")
                       : t("clientesVip.comparar.iguales")}</p>
              {nada && hayCanal && onCompararCanales && (
                <button type="button" onClick={onCompararCanales}
                        className="min-h-[44px] rounded-md border border-slate-300 px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px]">
                  {t("clientesVip.comparar.compararCanales")}
                </button>
              )}
            </div>
          ) : !d ? (
            <p className={`flex items-center gap-2 text-sm ${r?.error && alDia ? colorDelError : NOTA}`} role={r?.error && alDia ? "alert" : "status"}>
              {!(r?.error && alDia) && <Loader2 size={14} className="animate-spin" aria-hidden />}
              {r?.error && alDia ? r.error : t("clientesVip.comparar.comparando")}
            </p>
          ) : (
            <div className={`transition-opacity ${cargando ? "opacity-60" : ""}`} aria-busy={cargando}>
              {r?.error && alDia && <p role="alert" className={`mb-3 text-sm ${colorDelError}`}>{r.error}</p>}
              <table className="w-full table-fixed text-sm">
                <colgroup><col className="w-[34%] sm:w-[30%]" /><col /><col /></colgroup>
                <thead>
                  <tr className="align-bottom">
                    <th scope="col" className={`pb-2 pr-2 text-left text-xs font-normal ${NOTA}`}>{t("clientesVip.comparar.medida")}</th>
                    {([["A", d.a], ["B", d.b]] as const).map(([lado, info]) => (
                      <th key={lado} scope="col" className="px-2 pb-2 text-right align-bottom">
                        <span className="block text-xs font-semibold text-slate-900 dark:text-slate-100">
                          {lado === "A" ? t("clientesVip.comparar.grupoA") : t("clientesVip.comparar.grupoB")} · <span className="font-normal break-words">{textoDelGrupo(t, info, sucursales ?? [])}</span>
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {fila(t("clientesVip.comparar.clientesDelGrupo"), (l) => <Celda valor={numero(l.clientes_del_grupo)} />)}
                  {fila(t("clientesVip.comparar.venta"), (l) => medida(l.venta, plata))}
                  {fila(t("clientesVip.comparar.clientes"), (l) => medida(l.clientes, (x) => numero(x)))}
                  {fila(t("clientesVip.comparar.frecuencia"), (l) => medida(l.frecuencia, (x) => numero(x, 2)))}
                  {fila(t("clientesVip.comparar.ticket"), (l) => medida(l.ticket, plata))}
                  {fila(t("clientesVip.comparar.riesgo"), (l) => (
                    <Celda valor={l.riesgo.ahora ? pct(l.riesgo.ahora.pct) : "—"}
                           debajo={<span className={NOTA}>
                             {l.riesgo.ahora && <span className="block">{t("clientesVip.comparar.deTantos", { n: numero(l.riesgo.ahora.clientes), de: numero(l.riesgo.ahora.de) })}</span>}
                             {l.riesgo.puntos !== null && <span className="block">{puntos(l.riesgo.puntos)} {contra}</span>}
                           </span>} />
                  ))}
                  {fila(<span className="flex flex-wrap items-center gap-1.5">{t("clientesVip.comparar.probabilidad")} <Estimacion /></span>, (l) => (
                    <Celda valor={l.riesgo.valentina.probabilidad_promedio === null ? "—" : pct(100 * l.riesgo.valentina.probabilidad_promedio)}
                           debajo={<span className={NOTA}>{l.riesgo.valentina.con_analisis
                             ? t("clientesVip.comparar.conAnalisis", { n: numero(l.riesgo.valentina.con_analisis) })
                             : t("clientesVip.comparar.sinAnalisis")}</span>} />
                  ))}
                  {fila(<span className="flex flex-wrap items-center gap-1.5">{t("clientesVip.comparar.esperada")} <Estimacion /></span>, (l) => (
                    <Celda valor={l.venta_esperada ? plata(l.venta_esperada.total) : "—"} />
                  ))}
                </tbody>
              </table>
              <div className={`mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>
                <p className="font-medium text-slate-600 dark:text-slate-300">
                  A: {sobreEn(t, idioma, d.a, !esVacio(a))}. B: {sobreEn(t, idioma, d.b, !esVacio(b))}.
                </p>
                {d.aviso_comparten && <p className="text-amber-800 dark:text-amber-300">{d.aviso_comparten}</p>}
                {avisosDelGrupo(t, idioma, d.a) && <p>{avisosDelGrupo(t, idioma, d.a)}</p>}
                {avisosDelGrupo(t, idioma, d.b) && avisosDelGrupo(t, idioma, d.b) !== avisosDelGrupo(t, idioma, d.a) && <p>B: {avisosDelGrupo(t, idioma, d.b)}</p>}
                {Math.abs(d.factor_dias - 1) > 1e-9 && <p>{t("clientesVip.comparar.porDia", { factor: numero(d.factor_dias, 3) })}</p>}
                {!d.riesgo_antes_disponible && <p>{t("clientesVip.comparar.sinRiesgoAntes")}</p>}
                {!d.lados.A.venta_esperada && <p>{t("clientesVip.comparar.esperadaSoloUltimo")}</p>}
                {Object.values(d.definiciones).map((x) => <p key={x}>{x}</p>)}
              </div>
            </div>
          )}
        </div>
    </div>
  );
}
