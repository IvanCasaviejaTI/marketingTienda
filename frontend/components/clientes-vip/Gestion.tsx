"use client";
// El informe del mes de Clientes VIP para la gerencia (etapa 1, 20/12/2026).
// Emilia (dueña de Clientes VIP): «corto, al grano», en tres preguntas —
// ¿Cómo nos fue? ¿Qué lo explica? ¿Qué podemos hacer? — y lo demás en el
// Detalle. Carolina: el glosario, el panel de calidad de los datos y el riesgo
// explicado en la ficha. Lo que la base no tiene va en un recuadro «Acá va»
// que dice qué falta y quién lo pasa, sin inventar números (uno por dato que
// falta). Lo estimado lleva la etiqueta «Estimación».
//
// Etapa 4 (22/12/2026): cada grupo para accionar (y el grupo del filtro, en sus
// predicciones) tiene «Registrar acción», y la Predicción muestra el escenario
// con acción con lo que rindieron las acciones medidas (antes, dos «Acá va»).
//
// Las herramientas (22/12/2026): cada parte vive en su herramienta, así que los
// links de adentro (los «Ver el detalle» del Resumen, «Ver acciones», «La lista
// entera») llevan a la herramienta con el mes y el filtro (EnlaceVip), no a un
// ancla de la misma página.
//
// La etapa 5 (23/12/2026): «Margen: ¿por qué cambió?» pasa a ser el margen por artículo (MargenPorArticulo, que entra
// por `margen` en QueLoExplica; esta tarjeta queda para cuando no hay margen por artículo o el servidor es uno de
// antes, sin el pie de promociones), el cierre del año de la Predicción sale de /escenarios (CierreDelAnio, por
// `cierreDelServidor`) y la celda «Acá va» de las oportunidades pasa a ser el link a Oportunidades.
//
// Etapa 6 (22/12/2026): el cuarto indicador del Resumen y la tarjeta «Peso en la tienda» de ¿Cómo nos fue? los pone
// quien llama (PesoEnLaTienda.tsx, con el pedido guardado en el proveedor); cada grupo para accionar (y el grupo del
// filtro) suma «Cómo se compone», que abre su ventana.
//
// Las herramientas vuelven, con menos ruido (28/12/2026, segunda vuelta; Ivan: «mucha info junta… más como botones que
// como modales abiertos»): cada respuesta del Resumen termina en un botón a su herramienta (BotonAHerramienta) y, en
// cada pregunta, queda a la vista lo principal y lo secundario va en desplegables cerrados con un renglón de resumen
// (TarjetaPlegada: el mismo contenido de la tarjeta, plegado; su estado vive en el proveedor y un link con su ancla lo
// abre). ¿Cómo nos fue?: la venta contra el año anterior, el peso en la tienda y la venta por mes. ¿Qué lo explica?: la
// descomposición y el aporte de cada categoría. ¿Qué podemos hacer?: los grupos para accionar. Nada se borró.
//
// Los gráficos siguen el método de dataviz: un solo eje, colores en orden fijo
// y validados en claro y oscuro (azul este año y naranja el anterior; azul lo
// que suma y rojo lo que resta), leyenda, tooltip, y cada valor también
// escrito en la tarjeta o en su tabla. Las notas van en slate-500 (claro) y
// slate-400 (oscuro): con el gris más claro no llegaban a 4,5:1.
//
// Estética de tablero (28/12/2026, tercera vuelta; Ivan: «no todo tiene que ser listas y palabras, las cosas en tarjetas
// con números y algunos colores están buenas para distinguir. Basate en la estética de Looker Studio» y, mirando ¿Qué
// podemos hacer?: «no se ven las divisiones de las diferentes secciones»). No cambia qué se muestra: cambia la forma.
//  - El Resumen: los cuatro indicadores son tarjetas de número con su rayita de color y el minigráfico de los meses del
//    año; cada pregunta lleva el color de su familia y dos o tres números clave, además de su frase y su botón.
//  - ¿Cómo nos fue?: los números de «La venta contra el año anterior», también como fila de indicadores.
//  - ¿Qué lo explica?: los tres factores, como indicadores con su barra en un eje con el cero común.
//  - ¿Qué podemos hacer?: cada grupo para accionar es su tarjeta (el acento dice el tipo: riesgo, frecuencia, categoría
//    dejada o descubierta), con los clientes y la venta en juego en grande y los botones al pie; nada de una caja
//    gigante con filas adentro.
//  - Todo lo que se abre y se cierra lo hace con animación (Tablero.tsx, Animado), con la flecha que gira.
// Las piezas, en Tablero.tsx; los colores y los números de cada tarjeta, en lib/clientes-vip/tablero.ts (probado).
import { useEffect, useId, useState, useSyncExternalStore, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import { CartesianGrid, ErrorBar, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  ArrowRight, CheckCircle2, ChevronDown, ClipboardPlus, Download, FilterX, Loader2, PieChart, Sparkles, TrendingDown, TriangleAlert, Undo2, UserMinus, X,
  type LucideIcon,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { clientesVipApi } from "@/lib/api";
import type { Aporte, Efectos, Eventos, Expuesto, Gestion, Grupo, PrediccionesDelGrupo, PuntoAnual, Reparto } from "@/lib/clientes-vip/gestion";
import { claveDelFiltro, esAcaVa, nombreDeLaLista, textoDelGrupo, type Filtro, type Traducir } from "@/lib/clientes-vip/filtro";
import {
  ausentesEnPalabras, noSeFiltra, bandaPlegada, barrasDivergentes, cierreDelAnio, conEsperada, dondeCambio, ejeRedondo,
  errorPromedio, fechasDelEvento, firmaDeAvisos, fraseComoNosFue, fraseDeEventos, fraseQueHacemos, fraseQueLoExplica, lasQueMasMovieron,
  fuenteDelMargen, margenPct, medicionEnPalabras, parteDeLaVariacion, periodoDePrueba, plataConSigno, porcentaje, puntos, puntosDelMargen,
  queLoExplica, resumenDelGrupo, seccionDelInforme, serieAnual, titular, variacionDelMes, canalesDelInforme,
} from "@/lib/clientes-vip/gestion";
import type { Prediccion } from "@/lib/clientes-vip/tipos";
import { escenarioConAccion, escenarioEn, nombreDelSegmento, pesos, pesosConSigno, type AccionesVip } from "@/lib/clientes-vip/acciones";
import { ejeDePlata, mesCorto, mesLargo, numero, plata, variacion } from "@/lib/clientes-vip/tipos";
import { CAJA, Cambio, EncabezadoDeCaja, TITULO } from "./Piezas";
// Los botones de cada grupo, iguales a los de Selección (antes, más chicos y con otro radio).
import { BOTON_CHICO, ROTULO_ESTIMACION } from "./Etapa6Piezas";
import EnlaceVip from "./EnlaceVip";
import { ICONO, tono } from "./aspecto";
import { useVip } from "./ProveedorVip";
import type { HerramientaDelMenu } from "@/lib/clientes-vip/herramientas";
import {
  MATIZ_DEL_GRUPO, coberturaDelDato, cuentaDeLaDescomposicion, escalaDivergente, frasesDelResumen, indicadoresDeLosFactores, matizDeLaProbabilidad, miniIndicadoresDelResumen,
  serieDelAnio, tipoDeGrupo, type MiniIndicador as DatoChico, type TipoDeGrupo,
} from "@/lib/clientes-vip/tablero";
import {
  Animado, BarraDesdeElCero, BotonDeAyuda, Chip, ChipDeEstado, ChipDeVariacion, EncabezadoDeSeccion, Indicador, Medidor, MiniIndicador, Minigrafico, TARJETA, VerMas,
  matiz,
} from "./Tablero";

// Los colores de los datos (paleta de dataviz, validada contra el blanco y el slate-900 de las tarjetas).
const COLOR = {
  este: { claro: "#2a78d6", oscuro: "#3987e5" },
  anterior: { claro: "#eb6834", oscuro: "#d95926" },
};
const SUMA = "bg-[#2a78d6] dark:bg-[#3987e5]";
const RESTA = "bg-[#e34948] dark:bg-[#e66767]";
// Las notas con contenido (contra qué se compara, de dónde sale un número).
const NOTA = "text-slate-500 dark:text-slate-400";
/** Una cajita adentro de una tarjeta (un número con su nota): con borde y fondo que se ven sobre el blanco. */
const SUBCAJA = "rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800/50";

/** Si la pantalla está en modo oscuro (la clase `dark` de <html>), para los colores de los gráficos. */
export function useOscuro(): boolean {
  const [oscuro, setOscuro] = useState(false);
  useEffect(() => {
    const html = document.documentElement;
    const mirar = () => setOscuro(html.classList.contains("dark"));
    mirar();
    const o = new MutationObserver(mirar);
    o.observe(html, { attributes: true, attributeFilter: ["class"] });
    return () => o.disconnect();
  }, []);
  return oscuro;
}

// ---------------------------------------------------------------------------
// Las piezas
// ---------------------------------------------------------------------------

/** Lo inferido o estimado: bien visible. Sin `texto`, «Estimación» en el idioma de la pantalla. El mismo rótulo que el
 *  de la etapa 6 (Etapa6Piezas, ROTULO_ESTIMACION): antes eran dos, la pastilla en mayúsculas espaciadas y el de borde. */
export function Estimacion({ texto }: { texto?: string }) {
  const { t } = useTranslation();
  return <span className={ROTULO_ESTIMACION}>{texto ?? t("clientesVip.estimacion")}</span>;
}

/** Para registrar una acción a un grupo (etapa 4): la clave y el nombre del grupo, cuántos son y el filtro con que se
 *  arma (el mismo que «Bajar lista»). */
export type GrupoAAccionar = { clave: string; nombre: string; clientes: number | null }
export type AlRegistrar = (grupo: GrupoAAccionar, filtro: Filtro | null) => void
/** Etapa 6: abrir «Cómo se compone» de un grupo (los mismos parámetros que «Bajar lista»). */
export type AlComponer = (grupo: GrupoAAccionar, filtro: Filtro | null) => void

/** El escenario «con acción» de la predicción (etapa 4): lo que sumaría mandarle a cada grupo una acción como las que
 *  ya se midieron y rindieron (al grupo entero, sin control), como techo. Si todavía no hay ninguna medida, si las
 *  medidas no mostraron efecto o si eran muy chicas, lo dice. Un segmento del filtro (`filtro`) usa solo lo de ese
 *  mismo segmento. */
export function EscenarioConAccion({ grupos, acciones }: {
  grupos: { clave: string; clientes: number | null; filtro?: string }[]; acciones: AccionesVip | null | undefined
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  if (!acciones || acciones.preparando) return null;
  const e = escenarioConAccion(grupos, acciones.rendimiento);
  return (
    <div className={`mt-3 ${SUBCAJA}`}>
      <div className="flex items-start justify-between gap-3">
        <p className={`text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.titulo")}</p>
        {e.estado === "listo" && <Estimacion />}
      </div>
      {e.estado === "listo" && (
        <p className="mt-0.5 text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{pesos(e.total)}</p>
      )}
      <p className={`mt-0.5 text-xs leading-relaxed ${NOTA}`}>{escenarioEn(t, e)}</p>
      {e.estado === "listo" && (
        <>
          <ul className={`mt-1 space-y-0.5 text-xs ${NOTA}`}>
            {e.porTipo.map((x) => (
              <li key={x.tipo}>{t("clientesVip.acciones.escenario.porTipo", {
                tipo: t(`clientesVip.acciones.tipo.${x.tipo}`), efecto: pesosConSigno(x.efecto), clientes: numero(x.clientes) })}</li>
            ))}
          </ul>
          {e.fuera.length > 0 && (
            <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.fuera", {
              tipos: e.fuera.map((x) => t(`clientesVip.acciones.tipo.${x}`)).join(", ") })}</p>
          )}
          <p className={`mt-1 text-xs ${NOTA}`}>{t("clientesVip.acciones.escenario.techo")}</p>
        </>
      )}
      {e.estado !== "listo" && acciones.acciones.length > 0 && (
        <EnlaceVip a="acciones" className="mt-1 inline-block text-xs font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">
          {t("clientesVip.acciones.verAcciones")}
        </EnlaceVip>
      )}
    </div>
  );
}

/** El botón «Registrar acción» de un grupo. */
function BotonRegistrar({ onClick, nombre }: { onClick: () => void; nombre: string }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <button type="button" onClick={onClick} title={t("clientesVip.acciones.registrar.botonTitulo")}
            aria-label={`${t("clientesVip.acciones.registrar.boton")}: ${nombre}`}
            className={BOTON_CHICO}>
      <ClipboardPlus size={14} aria-hidden />
      {t("clientesVip.acciones.registrar.boton")}
    </button>
  );
}

/** «Cómo se compone» de un grupo (etapa 6): abre la ventana con su sexo, edad, quintil, canal y tipo. */
function BotonComponer({ onClick, nombre }: { onClick: () => void; nombre: string }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  return (
    <button type="button" onClick={onClick} aria-label={`${t("clientesVip.etapa6.composicion.boton")}: ${nombre}`}
            className={BOTON_CHICO}>
      <PieChart size={14} aria-hidden />
      {t("clientesVip.etapa6.composicion.boton")}
    </button>
  );
}

/** El lugar de un bloque que todavía no tiene datos: qué falta, quién lo pasa y qué llega con eso. */
export function AcaVa({ titulo, falta, quien, cuando, children, compacto = false, marca = "Acá va", pie, despues }: {
  titulo: string; falta?: string; quien?: string; cuando?: string; children?: ReactNode; compacto?: boolean
  /** La marca, traducida (la etapa 5 pasa la de su idioma). */
  marca?: string
  /** En lugar de «Falta… Lo tiene que pasar…» (la etapa 5: falta, quién y cómo, traducidos). */
  pie?: ReactNode
  /** Lo que va al final (el botón de carga). */
  despues?: ReactNode
}) {
  return (
    <div className={`rounded-2xl border-[1.5px] border-dashed border-slate-300 dark:border-slate-700 ${compacto ? "p-4" : "p-5"} min-w-0`}>
      <span className="inline-block rounded-full border border-slate-300 px-2 py-0.5 text-xs font-semibold text-slate-500 dark:border-slate-600 dark:text-slate-400">
        {marca}
      </span>
      <h3 className={`${compacto ? "text-sm font-medium text-slate-700 dark:text-slate-200" : TITULO} mt-2`}>{titulo}</h3>
      {children && <div className="mt-1 text-sm text-slate-600 dark:text-slate-300">{children}</div>}
      <p className={`mt-2 text-xs leading-relaxed ${NOTA}`}>
        {pie ?? <>Falta {falta}.{quien ? ` Lo tiene que pasar ${quien}.` : ""}{cuando ? ` ${cuando}` : ""}</>}
      </p>
      {despues}
    </div>
  );
}

export function Tarjeta({ titulo, sub, estimacion = false, children, className = "", id, pie }: {
  titulo: string; sub?: ReactNode; estimacion?: boolean; children: ReactNode; className?: string; id?: string
  /** Una línea al pie, siempre abajo de todo (así las tarjetas de una fila quedan parejas). */
  pie?: ReactNode
}) {
  return (
    <section id={id} className={`${CAJA} flex min-w-0 flex-col p-5 ${className}`}>
      <EncabezadoDeCaja titulo={titulo} sub={sub} derecha={estimacion ? <Estimacion /> : undefined} />
      <div className="mt-4 flex-1">{children}</div>
      {pie && <div className={`mt-4 space-y-1 border-t border-slate-200 pt-3 text-xs leading-relaxed dark:border-slate-700 ${NOTA}`}>{pie}</div>}
    </section>
  );
}

/** Una sección del informe. Pantalla limpia (28/12/2026): nivel 2 (lo de una herramienta) con el título grande; nivel
 *  3 (adentro de otra, como las de Oportunidades), más chica. La frase, en un renglón en el nivel 2 (repite lo que ya
 *  dice el Resumen: entera al pasar el mouse) y en dos como mucho en el nivel 3. `tituloOculto`: el título ya lo dice la
 *  cabecera de la herramienta («Clientes VIP › ¿Cómo nos fue?», el h1): acá no se repite y queda como nombre de la
 *  sección para lectores de pantalla (aria-label). */
export function Seccion({ id, titulo, frase, children, nivel = 2, tituloOculto = false }: {
  id: string; titulo: string; frase?: string | null; children: ReactNode; nivel?: 2 | 3; tituloOculto?: boolean
}) {
  const H = nivel === 2 ? "h2" : "h3";
  return (
    <section id={id} {...(tituloOculto ? { "aria-label": titulo } : { "aria-labelledby": `${id}-titulo` })}
             className={`scroll-mt-20 space-y-5 ${nivel === 2 ? "border-t-2 border-slate-300 pt-8 first:border-t-0 first:pt-0 dark:border-slate-700" : ""}`}>
      {(!tituloOculto || frase) && (
        <div>
          {!tituloOculto && (
            <div className="flex items-center gap-2.5">
              <span aria-hidden className={`w-1 shrink-0 rounded-full bg-[color:var(--vip-acento,#64748b)] ${nivel === 2 ? "h-6" : "h-5"}`} />
              <H id={`${id}-titulo`} className={`${nivel === 2 ? "text-xl" : "text-base"} font-semibold leading-tight text-slate-900 dark:text-slate-50`}>{titulo}</H>
            </div>
          )}
          {frase && (
            <p title={frase} className={`${tituloOculto ? "" : "mt-1.5 "}${nivel === 2 ? "line-clamp-1" : "line-clamp-2"} max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300`}>{frase}</p>
          )}
        </div>
      )}
      {children}
    </section>
  );
}

/** Un bloque cerrado de entrada: el título con un renglón de resumen y la flecha; al abrirlo, lo de adentro. La
 *  herramienta puede abrirlo (un link con su ancla: lleva `data-vip-plegable`). Es un botón con aria-expanded y su
 *  panel (aria-controls), que se abre y se cierra con animación (Tablero.tsx, Animado); el renglón mide 48 px. `plano`:
 *  lo de adentro va directo sobre la caja (el contenido de una tarjeta), sin otra caja adentro. Lo de adentro se dibuja
 *  recién la primera vez que se abre. */
export function Desplegable({ id, titulo, resumen, abierto, onCambio, children, plano = false, derecha, className = "" }: {
  id: string; titulo: string; resumen?: string | null; abierto: boolean; onCambio: (abierto: boolean) => void; children: ReactNode
  plano?: boolean
  /** A la derecha del título (el rótulo «Estimación»). */
  derecha?: ReactNode
  className?: string
}) {
  // Un botón con aria-expanded y su panel (antes, un <details>: el navegador lo abría de golpe, sin animación; Ivan,
  // 28/12/2026: «se mueve raro, es como que no tiene animación ninguna»). El panel se abre y se cierra con Animado; la
  // rayita de la izquierda es del color de la familia de la herramienta, y la flecha gira.
  const panel = `${id}-panel`;
  return (
    <section id={id} data-vip-plegable className={`${TARJETA} scroll-mt-20 overflow-hidden ${className}`}>
      <button type="button" onClick={() => onCambio(!abierto)} aria-expanded={abierto} aria-controls={panel}
              className="flex min-h-[48px] w-full items-center gap-3 px-4 py-3 text-left hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6] dark:hover:bg-slate-800/60 sm:px-5">
        <span aria-hidden className="h-5 w-1 shrink-0 rounded-full bg-[color:var(--vip-acento,#94a3b8)]" />
        <span className="min-w-0 flex-1">
          <span className="block text-[0.95rem] font-semibold leading-tight text-slate-900 dark:text-slate-50">{titulo}</span>
          {resumen ? <span className={`mt-0.5 block text-sm leading-snug ${NOTA}`}>{resumen}</span> : null}
        </span>
        {derecha}
        <ChevronDown size={18} aria-hidden className={`shrink-0 text-slate-500 transition-transform duration-200 motion-reduce:transition-none dark:text-slate-400 ${abierto ? "rotate-180" : ""}`} />
      </button>
      <Animado abierto={abierto} id={panel}>
        {plano
          ? <div className="border-t border-slate-200 p-4 dark:border-slate-700 sm:p-5">{children}</div>
          : <div className="space-y-4 border-t border-slate-200 bg-slate-100/80 p-3 dark:border-slate-700 dark:bg-slate-950/50 sm:p-4">{children}</div>}
      </Animado>
    </section>
  );
}

/** Un Desplegable con su estado en el proveedor (por su id): queda como se dejó al ir a otra herramienta y volver, y un
 *  link con su ancla lo abre (useAncla). */
export function Plegable(p: {
  id: string; titulo: string; resumen?: string | null; children: ReactNode; plano?: boolean; derecha?: ReactNode; className?: string
}) {
  const { abiertos, cambiarAbierto } = useVip();
  return <Desplegable {...p} abierto={abiertos.has(p.id)} onCambio={cambiarAbierto(p.id)} />;
}

/** Una tarjeta secundaria: cerrada de entrada, con su título y un renglón de resumen. Adentro, lo mismo que la tarjeta:
 *  lo que explica (a la vista: quien la abrió quiere leerla), el contenido y el pie. */
export function TarjetaPlegada({ id, titulo, resumen, sub, estimacion = false, children, pie, className }: {
  id: string; titulo: string; resumen?: string | null; sub?: ReactNode; estimacion?: boolean; children: ReactNode; pie?: ReactNode
  className?: string
}) {
  return (
    <Plegable id={id} titulo={titulo} resumen={resumen} plano className={className} derecha={estimacion ? <Estimacion /> : undefined}>
      {sub && <div className={`mb-4 max-w-4xl text-xs leading-relaxed ${NOTA}`}>{sub}</div>}
      {children}
      {pie && <div className={`mt-4 space-y-1 border-t border-slate-200 pt-3 text-xs leading-relaxed dark:border-slate-700 ${NOTA}`}>{pie}</div>}
    </Plegable>
  );
}

/** La marca «Acá va» adentro de una línea (para lo que falta en una tarjeta que sí tiene datos). */
export function AcaVaEnLinea() {
  return (
    <span className="mr-1.5 inline-block rounded-full border border-dashed border-slate-300 px-1.5 py-px text-[10px] font-semibold uppercase tracking-wide text-slate-500 dark:border-slate-600 dark:text-slate-400">
      Acá va
    </span>
  );
}

/** Un bloque que no se puede filtrar (etapa 3): en su lugar, el aviso con el motivo que manda el servidor. No se
 *  muestra lo de todos los VIP como si fuera del grupo. `enLinea`: una línea adentro de una tarjeta. */
export function NoSeFiltra({ titulo, motivo, className = "", enLinea = false }: {
  titulo?: string; motivo: string; className?: string; enLinea?: boolean
}) {
  if (enLinea) {
    return (
      <p className={`flex items-start gap-1.5 text-xs leading-relaxed ${NOTA} ${className}`}>
        <FilterX size={13} className="mt-0.5 shrink-0" aria-hidden /> <span>{motivo}</span>
      </p>
    );
  }
  return (
    <section className={`${CAJA} flex min-w-0 flex-col p-5 ${className}`}>
      {titulo && <h3 className={TITULO}>{titulo}</h3>}
      <p className={`flex items-start gap-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300 ${titulo ? "mt-2" : ""}`}>
        <FilterX size={15} className="mt-0.5 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden />
        <span>{motivo} Sacá el filtro para verlo.</span>
      </p>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Barras de variación: lo que suma (azul) y lo que resta (rojo), con el valor escrito
// ---------------------------------------------------------------------------

export type FilaDeBarra = { clave: string; nombre: ReactNode; valor: number; texto: string; detalle?: string; ayuda: string[] };

export function BarrasDeVariacion({ grupos, etiqueta }: {
  grupos: { titulo?: string; filas: FilaDeBarra[] }[]; etiqueta: string
}) {
  // Una sola escala para todos los grupos: así se comparan entre sí.
  const todas = grupos.flatMap((g) => g.filas);
  const { cero, barras } = barrasDivergentes(todas.map((f) => f.valor));
  let i = 0;
  // El estilo del gráfico de aporte (28/12/2026): filas de alto parejo, la barra con la punta redondeada apoyada en el
  // cero, el valor en una línea y el secundario, chico, en su columna (de ancho fijo: así el cero queda en el mismo
  // lugar en todas las filas). En el celular el secundario va en la ayuda (al tocar la fila).
  const columnas = "grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_5.25rem] sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_5.5rem_6.25rem]";
  return (
    <div className="space-y-4" role="list" aria-label={etiqueta}>
      {grupos.map((g, k) => (
        <div key={g.titulo ?? k}>
          {g.titulo && <p className="mb-1 text-sm font-semibold text-slate-700 dark:text-slate-200">{g.titulo}</p>}
          {g.filas.map((f) => {
            const b = barras[i++];
            return (
              // En el celular el nombre va en dos líneas (no se corta) y la ayuda se abre al tocar la fila.
              <div key={f.clave} role="listitem" tabIndex={0} aria-label={f.ayuda.join(". ")}
                   className={`group relative grid min-h-[44px] items-center gap-x-3 rounded-md px-2 text-sm outline-none hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:hover:bg-slate-800/60 sm:min-h-[36px] ${columnas}`}>
                <span className="line-clamp-2 break-words font-medium leading-snug text-slate-800 dark:text-slate-100 sm:line-clamp-1">{f.nombre}</span>
                <span className="relative block self-stretch">
                  {cero > 0 && cero < 100 && (
                    <span aria-hidden className="absolute inset-y-0 w-px bg-slate-300 dark:bg-slate-600" style={{ left: `${cero}%` }} />
                  )}
                  <span aria-hidden className={`absolute top-1/2 h-3.5 -translate-y-1/2 ${b.negativa ? `rounded-l-[4px] ${RESTA}` : `rounded-r-[4px] ${SUMA}`} transition-opacity group-hover:opacity-80`}
                        style={{ left: `${b.inicio}%`, width: `${Math.max(b.ancho, b.ancho > 0 ? 0.8 : 0)}%` }} />
                </span>
                <span className="whitespace-nowrap text-right font-semibold tabular-nums text-slate-900 dark:text-slate-50">{f.texto}</span>
                <span className={`hidden truncate text-xs tabular-nums sm:block ${NOTA}`}>{f.detalle ?? ""}</span>
                <span role="tooltip" className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden w-max max-w-[16rem] -translate-x-1/2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600 shadow-pop group-hover:block group-focus:block dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
                  {f.ayuda.map((linea, j) => <span key={j} className={`block ${j === 0 ? "font-semibold text-slate-900 dark:text-slate-100" : ""}`}>{linea}</span>)}
                  {f.detalle && <span className="block sm:hidden">{f.detalle}</span>}
                </span>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

function filaDeAporte(a: Aporte, g: Gestion): FilaDeBarra {
  // Las dos medidas: puntos de la variación (lo que se suma) y parte de la variación total (la de la especificación).
  const parte = parteDeLaVariacion(a.diferencia, g.resumen.venta.diferencia, g.resumen.venta.antes);
  return {
    clave: a.valor, nombre: a.valor, valor: a.diferencia ?? 0, texto: plataConSigno(a.diferencia),
    detalle: a.puntos === null ? undefined : puntos(a.puntos),
    ayuda: [a.valor, `${mesCorto(g.mes)}: ${plata(a.venta)} · ${mesCorto(g.anterior)}: ${plata(a.venta_antes)}`,
            `Diferencia ${plataConSigno(a.diferencia)} (${porcentaje(a.variacion)})`,
            `Aporte a la variación total: ${puntos(a.puntos, 2)}`, ...(parte ? [`${parte}.`] : [])],
  };
}

// ---------------------------------------------------------------------------
// Este año contra el anterior, mes a mes
// ---------------------------------------------------------------------------

function Leyenda({ items }: { items: { nombre: string; color: string; punteada?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
      {items.map((x) => (
        <span key={x.nombre} className="inline-flex items-center gap-1.5">
          <span aria-hidden className="inline-block h-0.5 w-4 rounded-full"
                style={x.punteada ? { backgroundImage: `linear-gradient(90deg, ${x.color} 60%, transparent 60%)`, backgroundSize: "6px 2px" } : { background: x.color }} />
          {x.nombre}
        </span>
      ))}
    </div>
  );
}

function GloboAnual({ active, payload, formato, anio, colores }: {
  active?: boolean; payload?: { payload: PuntoAnual }[]; formato: (v: number) => string; anio: number
  colores: { este: string; anterior: string }
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const filas: [string, number | null, string][] = [[String(anio), p.este, colores.este], [String(anio - 1), p.anterior, colores.anterior]];
  const esperada = p.este === null && p.esperada !== null && p.esperada !== undefined ? p.esperada : null;
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-pop dark:border-slate-700 dark:bg-slate-900">
      <p className="mb-1 text-slate-500 dark:text-slate-400">{p.nombre}</p>
      {filas.filter(([n, v]) => !(esperada !== null && n === String(anio) && v === null)).map(([n, v, c]) => (
        <p key={n} className="flex items-center gap-2 tabular-nums">
          <span aria-hidden className="inline-block h-0.5 w-3 rounded-full" style={{ background: c }} />
          <strong className="font-semibold text-slate-900 dark:text-slate-100">{v === null ? "—" : formato(v)}</strong>
          <span className="text-slate-500 dark:text-slate-400">{n}</span>
        </p>
      ))}
      {esperada !== null && (
        <p className="tabular-nums text-slate-600 dark:text-slate-300">
          <strong className="font-semibold text-slate-900 dark:text-slate-100">{formato(esperada)}</strong> esperada (estimación)
          {p.rango ? <span className="block text-slate-500 dark:text-slate-400">entre {formato(esperada - p.rango[0])} y {formato(esperada + p.rango[1])}</span> : null}
        </p>
      )}
    </div>
  );
}

export function GraficoAnual({ puntos: datosReales, mes, formato, eje, desdeCero, etiqueta, columna, esperada, ultimoMes }: {
  puntos: PuntoAnual[]; mes: string; formato: (v: number) => string; eje: (v: number) => string
  desdeCero: boolean; etiqueta: string; columna: string
  /** La venta esperada del mes que viene (la predicción): va como un tramo punteado, con su rango. */
  esperada?: Prediccion | null; ultimoMes?: string
}) {
  const oscuro = useOscuro();
  const anio = Number(mes.slice(0, 4));
  const colores = { este: oscuro ? COLOR.este.oscuro : COLOR.este.claro, anterior: oscuro ? COLOR.anterior.oscuro : COLOR.anterior.claro };
  const superficie = oscuro ? "#0f172a" : "#ffffff";
  const datos = esperada && ultimoMes ? conEsperada(datosReales, esperada, ultimoMes) : datosReales;
  const hayEsperada = datos.some((p) => p.esperada !== undefined && p.esperada !== null);
  // El mes elegido lleva su punto y su valor escrito (la etiqueta directa de la serie que importa).
  const elegido = datos.findIndex((p) => p.mes === mes);
  const [verTabla, setVerTabla] = useState(false);
  const idTabla = useId();
  // Sin el cero (el margen): rayas en números redondos (cada 0,5 o 1 punto), con el dominio justo en ellas.
  const valores = datos.flatMap((p) => [p.este, p.anterior]).filter((v): v is number => v !== null);
  const redondo = desdeCero ? null : ejeRedondo(valores);
  const dominio: [number | "auto", number | "auto"] = desdeCero ? [0, "auto"] : redondo ? redondo.dominio : ["auto", "auto"];
  const porDia = new Set<string>();
  return (
    <div>
      <Leyenda items={[{ nombre: String(anio), color: colores.este }, { nombre: String(anio - 1), color: colores.anterior },
                       ...(hayEsperada ? [{ nombre: "Esperada (estimación)", color: colores.este, punteada: true }] : [])]} />
      <div className="mt-2 h-56" role="img" aria-label={etiqueta}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={datos} margin={{ top: 22, right: 14, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke={oscuro ? "#1e293b" : "#e2e8f0"} />
            <XAxis dataKey="nombre" tickLine={false} axisLine={{ stroke: oscuro ? "#334155" : "#cbd5e1" }} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" interval="preserveStartEnd" minTickGap={2} />
            <YAxis tickFormatter={eje} tickLine={false} axisLine={false} width={56} tick={{ fontSize: 11 }}
                   className="[&_text]:fill-slate-400" domain={dominio} ticks={redondo?.rayas} interval={redondo ? 0 : "preserveEnd"} />
            <Tooltip content={<GloboAnual formato={formato} anio={anio} colores={colores} />}
                     cursor={{ stroke: oscuro ? "#475569" : "#94a3b8", strokeWidth: 1 }} />
            <Line dataKey="anterior" stroke={colores.anterior} strokeWidth={2} dot={false} isAnimationActive={false}
                  activeDot={{ r: 4, stroke: superficie, strokeWidth: 2 }} strokeLinecap="round" strokeLinejoin="round" />
            {hayEsperada && (
              <Line dataKey="esperada" stroke={colores.este} strokeWidth={2} strokeDasharray="5 4" isAnimationActive={false}
                    connectNulls={false} activeDot={false}
                    dot={(p: { cx?: number; cy?: number; index?: number; payload?: PuntoAnual }) => (
                      <circle key={`x${p.index}`} cx={p.cx} cy={p.cy} r={p.payload?.este === null ? 3.5 : 0}
                              fill={superficie} stroke={colores.este} strokeWidth={2} />
                    )}>
                <ErrorBar dataKey="rango" width={6} strokeWidth={1.5} stroke={colores.este} direction="y" />
              </Line>
            )}
            <Line dataKey="este" stroke={colores.este} strokeWidth={2} isAnimationActive={false} strokeLinecap="round" strokeLinejoin="round"
                  activeDot={{ r: 4, stroke: superficie, strokeWidth: 2 }}
                  dot={(p: { cx?: number; cy?: number; index?: number }) => (
                    <circle key={`p${p.index}`} cx={p.cx} cy={p.cy} r={p.index === elegido ? 4 : 0} fill={colores.este} stroke={superficie} strokeWidth={2} />
                  )}
                  label={(p: { x?: number; y?: number; index?: number; value?: number }) => (
                    <text key={`e${p.index}`} x={p.x} y={(p.y ?? 0) - 10} textAnchor={p.index !== undefined && p.index > 8 ? "end" : "middle"}
                          stroke={superficie} strokeWidth={4} paintOrder="stroke" strokeLinejoin="round"
                          className="fill-slate-700 text-[11px] font-semibold dark:fill-slate-200">
                      {p.index === elegido && p.value !== undefined && p.value !== null ? formato(p.value) : ""}
                    </text>
                  )} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <VerMas className="mt-3" abierto={verTabla} onCambio={setVerTabla} controla={idTabla} abrir="Ver los números" cerrar="Ocultar los números" />
      <Animado abierto={verTabla} id={idTabla}>
        <div className="overflow-x-auto pt-3">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className={NOTA}><th className="py-1 text-left font-normal">Mes</th><th className="py-1 text-right font-normal">{anio}</th>
                <th className="py-1 text-right font-normal">{anio - 1}</th><th className="py-1 text-right font-normal">{columna}</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {datosReales.filter((p) => p.este !== null || p.anterior !== null).map((p) => {
                // La venta, como la tarjeta: por día si los meses tienen distinta cantidad de días (un febrero bisiesto).
                const v = desdeCero && p.este !== null && p.anterior !== null ? variacionDelMes(p.mes, p.este, p.anterior) : null;
                if (v?.porDia) porDia.add(p.nombre);
                return (
                  <tr key={p.mes} className="text-slate-600 dark:text-slate-300">
                    <td className="py-1">{p.nombre}</td>
                    <td className="py-1 text-right">{p.este === null ? "—" : formato(p.este)}</td>
                    <td className="py-1 text-right">{p.anterior === null ? "—" : formato(p.anterior)}</td>
                    <td className="py-1 text-right">{p.este === null || p.anterior === null ? "—"
                      : desdeCero ? `${porcentaje(v?.variacion)}${v?.porDia ? "*" : ""}` : puntos(p.este - p.anterior)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {porDia.size > 0 && (
            <p className={`mt-1 text-[11px] ${NOTA}`}>* {[...porDia].join(", ")}: por día (los dos años tienen distinta cantidad de días).</p>
          )}
        </div>
      </Animado>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Resumen
// ---------------------------------------------------------------------------

const BOTON_BASE = "group inline-flex min-h-[44px] items-center gap-2 rounded-lg border px-3.5 py-2 text-sm font-semibold transition-colors motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";
// El de una respuesta del Resumen, en el color de la familia de su herramienta (el elemento de arriba lleva tono()).
const BOTON_PRINCIPAL = "border-[color:var(--vip-acento)] bg-[color:color-mix(in_srgb,var(--vip-acento)_10%,transparent)] text-slate-900 hover:bg-[color:color-mix(in_srgb,var(--vip-acento)_18%,transparent)] dark:text-slate-50";
const BOTON_COMUN = "border-slate-300 bg-white text-slate-800 shadow-sm hover:border-slate-400 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800";

/** El botón que lleva a una herramienta (Ivan, 28/12/2026: «más como botones»): su ícono, su nombre y la flecha, de 44
 *  px, con el mes y el filtro de ahora. `ver`: «Ver ¿Cómo nos fue?» (al pie de una respuesta del Resumen, a lo ancho);
 *  sin él, solo el nombre (la fila de las demás herramientas). */
export function BotonAHerramienta({ a, ver = false }: { a: HerramientaDelMenu; ver?: boolean }) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const Icono = ICONO[a];
  const nombre = t(`clientesVip.herramientas.menu.${a}`);
  return (
    <EnlaceVip a={a} className={`${BOTON_BASE} ${ver ? `w-full justify-between ${BOTON_PRINCIPAL}` : BOTON_COMUN}`}>
      <span className="flex min-w-0 items-center gap-2">
        <Icono size={16} strokeWidth={1.75} aria-hidden className={`shrink-0 ${ver ? "text-[color:var(--vip-acento)]" : "text-slate-500 dark:text-slate-400"}`} />
        <span className="min-w-0">{ver ? t("clientesVip.pagina.ver", { parte: nombre }) : nombre}</span>
      </span>
      <ArrowRight size={15} aria-hidden className="shrink-0 transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none motion-reduce:group-hover:translate-x-0" />
    </EnlaceVip>
  );
}

/** La respuesta a una de las tres preguntas: su tarjeta, con el color de la familia de su herramienta (la rayita de
 *  arriba, el ícono y el botón), dos o tres números clave, la frase acortada a lo esencial (entera al pasar el mouse) y
 *  el botón que lleva a la herramienta. */
function Respuesta({ n, pregunta, a, frase, entera, datos, estimacion = false }: {
  n: number; pregunta: string; frase: string; entera: string; datos: DatoChico[]; estimacion?: boolean
  /** La herramienta donde está el detalle: la tarjeta termina en su botón. */
  a: HerramientaDelMenu
}) {
  const Icono = ICONO[a];
  return (
    <div {...tono(a)} className={`${TARJETA} relative flex min-w-0 flex-col overflow-hidden px-4 pb-4 pt-5`}>
      <span aria-hidden className="absolute inset-x-0 top-0 h-1 bg-[color:var(--vip-acento)]" />
      <div className="flex items-start justify-between gap-2">
        <h3 className="flex min-w-0 items-center gap-2 text-base font-semibold leading-tight text-slate-900 dark:text-slate-50">
          <Icono size={18} strokeWidth={1.75} aria-hidden className="shrink-0 text-[color:var(--vip-acento)]" />
          <span>{n}. {pregunta}</span>
        </h3>
        {estimacion && <Estimacion />}
      </div>
      {datos.length > 0 && (
        <div className={`mt-3 grid gap-2 ${datos.length >= 3 ? "grid-cols-3" : "grid-cols-2"}`}>
          {datos.map((d) => <MiniIndicador key={d.clave} etiqueta={d.etiqueta} valor={d.valor} m={d.matiz} />)}
        </div>
      )}
      <p title={entera} className="mt-3 text-sm leading-relaxed text-slate-700 dark:text-slate-300">{frase}</p>
      <div className="mt-auto pt-4"><BotonAHerramienta a={a} ver /></div>
    </div>
  );
}

/** El minigráfico de un indicador del Resumen: los meses del año hasta el del informe (lo que ya trae `g.serie`). */
function SerieDelAnio({ g, de, formato, etiqueta }: {
  g: Gestion; de: (m: Gestion["serie"][number]) => number; formato: (v: number) => string; etiqueta: string
}) {
  const meses = serieDelAnio(g.serie, g.mes);
  if (meses.length < 2) return null;
  return <Minigrafico valores={meses.map(de)} nombres={meses.map((m) => mesCorto(m.mes))} textos={meses.map((m) => formato(de(m)))} etiqueta={etiqueta} />;
}

export function Resumen({ g, peso }: { g: Gestion
  /** Etapa 6: el cuarto indicador, el peso de los VIP en la tienda (sin él, el «Acá va» de antes). */
  peso?: ReactNode }) {
  const r = g.resumen;
  const a = r.acumulado;
  const anio = Number(g.mes.slice(0, 4));
  const periodo = a.desde && a.desde !== a.hasta ? `${mesCorto(a.desde)} a ${mesCorto(a.hasta)}` : mesCorto(a.hasta);
  const notaAcum = a.variacion === null ? `${periodo}. Sin ${anio - 1} para comparar.`
    : a.meses_comparados < a.meses ? `${periodo}. La variación compara los ${a.meses_comparados} meses que hay de ${anio - 1}.`
    : `${periodo}, contra los mismos meses de ${anio - 1}${a.por_dia ? ", por día" : ""}.`;
  const pctMargen = a.venta > 0 ? (100 * a.margen) / a.venta : null;
  // Etapa 5: si el margen del mes sale del costo por artículo cargado (el archivo no lo traía), se dice al lado.
  const deLosCostos = fuenteDelMargen(r.margen, g.mes, g.anterior);
  const datos = miniIndicadoresDelResumen(g);
  const frases = frasesDelResumen(g);
  return (
    <Seccion id="resumen" titulo="Resumen">
      <p className="max-w-4xl text-lg font-medium leading-snug text-slate-900 dark:text-slate-50 sm:text-xl">{titular(g)}</p>
      {/* Los cuatro indicadores: la venta, el margen y el peso, en el azul de «entender»; los clientes, en el de
          «conocer». Cada uno con los meses del año al lado del número. */}
      <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-4">
        <Indicador acento="azul" etiqueta={`Venta acumulada ${anio}`} valor={plata(a.venta)} contexto={notaAcum}
                   variacion={<ChipDeVariacion v={a.variacion} contra={`vs ${anio - 1}`} />}
                   serie={<SerieDelAnio g={g} de={(m) => m.venta} formato={plata} etiqueta={`Venta de cada mes de ${anio}`} />} />
        <Indicador acento="azul" etiqueta={`Margen ${anio}, en pesos`} valor={plata(a.margen)}
                   contexto={pctMargen === null ? deLosCostos ?? undefined : `${numero(pctMargen, 1)}% de la venta, sin IVA.${deLosCostos ? ` ${deLosCostos}` : ""}`}
                   variacion={<ChipDeVariacion v={a.variacion_margen} contra={`vs ${anio - 1}`} />}
                   serie={<SerieDelAnio g={g} de={(m) => m.margen} formato={plata} etiqueta={`Margen de cada mes de ${anio}`} />} />
        {/* Etapa 6: el peso de los VIP en la venta de la tienda (o el «Acá va» del servidor), con el link a Análisis. */}
        {peso ?? (
          <AcaVa compacto titulo="Peso de los VIP en la venta de la tienda" falta="la venta total de la tienda, por mes y por categoría"
                 quien="inteligencia comercial (Power BI)" />
        )}
        <Indicador acento="magenta" etiqueta={`Clientes activos · ${mesCorto(g.mes)}`} valor={numero(r.clientes.ahora)}
                   contexto="Los VIP que compraron al menos una vez en el mes."
                   variacion={<ChipDeVariacion v={r.clientes.variacion} contra={`vs ${mesCorto(g.anterior)}`} />}
                   serie={<SerieDelAnio g={g} de={(m) => m.clientes} formato={(v) => numero(v)} etiqueta={`Clientes activos de cada mes de ${anio}`} />} />
      </div>
      <div className="grid gap-3 lg:grid-cols-3">
        <Respuesta n={1} pregunta="¿Cómo nos fue?" a="analisis" frase={frases.analisis.corta} entera={frases.analisis.entera} datos={datos.analisis} />
        <Respuesta n={2} pregunta="¿Qué lo explica?" a="que-lo-explica" frase={frases["que-lo-explica"].corta} entera={frases["que-lo-explica"].entera} datos={datos["que-lo-explica"]} />
        {/* Sale del modelo de Valentina y de cuentas de la plataforma: es una estimación, y lo dice. */}
        <Respuesta n={3} pregunta="¿Qué podemos hacer?" a="que-hacer" estimacion frase={frases["que-hacer"].corta} entera={frases["que-hacer"].entera} datos={datos["que-hacer"]} />
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Cómo nos fue?
// ---------------------------------------------------------------------------

/** El canal (pedido de Fidelidad, 22/12/2026, punto 1): solo Tienda Inglesa y E-commerce, con su parte calculada entre
 *  los dos (canalesDelInforme). Sin «Sin clasificar», sin Smart y sin el bloque de marca propia. */
function Canal({ g }: { g: Gestion }) {
  const filas = canalesDelInforme(g.canales ?? []);
  return (
    <TarjetaPlegada id="por-canal" titulo="Canal" resumen={filas.length ? "Tienda Inglesa y E-commerce" : "el archivo no lo trae"}
                    sub={`${mesLargo(g.mes)} contra ${mesLargo(g.anterior)}${g.por_dia ? ", por día" : ""}: cuánto vendió Tienda Inglesa y cuánto E-commerce, qué parte de la venta de los dos es cada uno y su margen.`}>
      {filas.length ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className={`text-xs ${NOTA}`}>
                <th className="py-1.5 text-left font-normal" />
                <th className="py-1.5 pl-2 text-right font-normal">{mesCorto(g.mes)}</th>
                <th className="py-1.5 pl-2 text-right font-normal">Variación</th>
                <th className="py-1.5 pl-2 text-right font-normal">Parte</th>
                <th className="hidden py-1.5 pl-2 text-right font-normal sm:table-cell">Margen</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {filas.map((f) => (
                <tr key={f.valor}>
                  <td className="py-2 pr-2 text-slate-700 dark:text-slate-200">{f.valor}</td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(f.venta)}</td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right"><Cambio v={f.variacion} /></td>
                  <td className="whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                    {f.peso === null ? "—" : `${numero(f.peso, 1)}%`}
                    {f.peso !== null && f.peso_antes !== null && <span className={`block text-[11px] ${NOTA}`}>{puntos(f.peso - f.peso_antes)}</span>}
                  </td>
                  <td className="hidden whitespace-nowrap py-2 pl-2 text-right tabular-nums text-slate-700 dark:text-slate-300 sm:table-cell">
                    {f.margen_pct === null ? "—" : `${numero(f.margen_pct, 1)}%`}
                    {f.margen_pct !== null && f.margen_pct_antes !== null && <span className={`block text-[11px] ${NOTA}`}>{puntos(f.margen_pct - f.margen_pct_antes)}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-sm text-slate-500">Los archivos de estos meses no traen el canal de cada compra.</p>
      )}
      {/* Con el filtro (etapa 3): de dónde sale el canal del grupo, y por qué el margen va «—». */}
      {filas.length > 0 && g.notas?.canales && <p className={`mt-3 text-xs leading-relaxed ${NOTA}`}>{g.notas.canales}</p>}
    </TarjetaPlegada>
  );
}

export function ComoNosFue({ g, onVerSucursales, esperada, peso, tienda, tituloOculto = false, abajo }: {
  g: Gestion; onVerSucursales?: () => void
  /** El título ya lo dice la cabecera de la herramienta. */
  tituloOculto?: boolean
  /** Lo que sigue a los desplegables, en la misma pila («Todas las sucursales»). */
  abajo?: ReactNode
  /** La venta esperada del mes que viene (la predicción), para el tramo punteado del gráfico. */
  esperada?: Prediccion | null
  /** Etapa 6: la tarjeta «Peso en la tienda» (va al lado de la venta contra el año anterior). */
  peso?: ReactNode
  /** Etapa 6: la venta de la tienda del mes y del mismo mes del año anterior, si está (la fila «Total de la tienda»).
   *  `sinComparar`: un año vino con IVA y el otro no (en lugar del año anterior y la variación, lo dice). */
  tienda?: { nombre: string; ahora: number; antes: number | null; variacion: number | null; sinComparar?: string | null } | null
}) {
  const v = g.resumen.venta;
  const anio = Number(g.mes.slice(0, 4));
  const venta = serieAnual(g.serie, g.mes, (m) => m.venta);
  const margen = serieAnual(g.serie, g.mes, margenPct);
  const m = g.resumen.margen;
  const cambioDelMargen = puntosDelMargen(m);
  const deLosCostos = fuenteDelMargen(m, g.mes, g.anterior);
  const total = v.diferencia ?? 0;
  const movieron = lasQueMasMovieron(g.sucursales, 5);
  const sucursales = total >= 0 && movieron.sumaron.length ? movieron.sumaron : movieron.restaron;
  const categorias = lasQueMasMovieron(g.categorias, 5);
  const ejeVenta = ejeDePlata(Math.max(0, ...g.serie.map((s) => s.venta), esperada?.hasta ?? 0));
  const perdieron = g.sucursales.filter((s) => (s.diferencia ?? 0) < 0).length;
  const ganaron = g.sucursales.filter((s) => (s.diferencia ?? 0) > 0).length;
  const acum = g.resumen.acumulado;
  const anteriorDeLaTabla = `${mesCorto(g.anterior)}${g.por_dia ? `, a ${g.dias.mes} días` : ""}`;
  const noVinoCategoria = ausentesEnPalabras(g, "categoria");
  const noVinoSucursal = ausentesEnPalabras(g, "sucursal");
  // Cada renglón de «La venta contra el año anterior» es un indicador: el número de ahora, la variación en su chip y,
  // de contexto, el del año anterior (la tabla de antes decía lo mismo en cuatro renglones).
  const contexto = (antes: number | null, formato: (x: number | null) => string) => `${anteriorDeLaTabla}: ${formato(antes)}`;
  return (
    <Seccion id="como-nos-fue" titulo="¿Cómo nos fue?" frase={fraseComoNosFue(g)} tituloOculto={tituloOculto}>
      {/* A la vista, lo principal: la venta contra el año anterior, el peso en la tienda y la venta por mes. */}
      <div className="space-y-3">
        <EncabezadoDeSeccion titulo="La venta contra el año anterior"
                             sub={`${mesLargo(g.mes)} contra ${mesLargo(g.anterior)}, mismos clientes, sin IVA${g.por_dia ? `; lo de ${mesLargo(g.anterior)}, llevado a los ${g.dias.mes} días de ahora` : ""}.`} />
        <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-4">
          <Indicador etiqueta={`Venta · ${mesCorto(g.mes)}`} valor={plata(v.ahora)} contexto={contexto(v.antes, plata)}
                     variacion={<ChipDeVariacion v={v.variacion} contra={`vs ${mesCorto(g.anterior)}`} />} />
          <Indicador etiqueta={`Margen · ${mesCorto(g.mes)}`} valor={plata(m.ahora)} contexto={contexto(m.antes, plata)}
                     variacion={<ChipDeVariacion v={m.variacion} contra={`vs ${mesCorto(g.anterior)}`} />} />
          <Indicador acento="magenta" etiqueta={`Clientes activos · ${mesCorto(g.mes)}`} valor={numero(g.resumen.clientes.ahora)}
                     contexto={contexto(g.resumen.clientes.antes, (x) => numero(x))}
                     variacion={<ChipDeVariacion v={g.resumen.clientes.variacion} contra={`vs ${mesCorto(g.anterior)}`} />} />
          {tienda?.sinComparar ? (
            <Indicador acento="gris" etiqueta={tienda.nombre} valor={plata(tienda.ahora)} contexto={tienda.sinComparar} />
          ) : tienda ? (
            <Indicador acento="gris" etiqueta={tienda.nombre} valor={plata(tienda.ahora)} contexto={contexto(tienda.antes, plata)}
                       variacion={<ChipDeVariacion v={tienda.variacion} contra={`vs ${mesCorto(g.anterior)}`} />} />
          ) : (
            <Indicador acento="gris" etiqueta="Total de la tienda" valor="—" contexto="Falta la venta de la tienda: ver el Resumen." />
          )}
        </div>
        {acum.variacion !== null && (
          <p className={`text-sm ${NOTA}`}>
            En el año ({acum.meses_comparados} {acum.meses_comparados === 1 ? "mes comparable" : "meses comparables"}): {plata(acum.venta_comparable)} contra {plata(acum.venta_antes)} ({porcentaje(acum.variacion)}).
          </p>
        )}
      </div>

      {/* El peso en la tienda y la venta por mes, cada uno en su tarjeta. */}
      <div className="grid gap-4 lg:grid-cols-3">
        {peso}
        <Tarjeta className={peso ? "lg:col-span-2" : "lg:col-span-3"} titulo={`Venta VIP por mes, ${anio - 1} y ${anio}`} sub="Sin IVA. Pasá o tocá un mes para ver los dos años.">
          <GraficoAnual puntos={venta} mes={g.mes} formato={plata} eje={ejeVenta} desdeCero columna="Variación"
                        esperada={esperada} ultimoMes={g.ultimo_mes}
                        etiqueta={`Venta de los clientes VIP por mes, ${anio} contra ${anio - 1}`} />
        </Tarjeta>
      </div>

      {/* Lo demás, cerrado, con un renglón que dice lo que hay adentro. */}
      <div className="space-y-3">
        <EncabezadoDeSeccion titulo="Más detalle" />
        <TarjetaPlegada id="margen-porcentual" titulo="Margen porcentual: cambio contra el año anterior"
                        resumen={m.pct === null ? null : `${numero(m.pct, 1)}% de la venta${cambioDelMargen === null ? "" : `, ${puntos(cambioDelMargen)} contra ${mesCorto(g.anterior)}`}`}
                        sub={`${m.pct === null ? "Margen sobre la venta, sin IVA." : `En ${mesLargo(g.mes)} fue ${numero(m.pct, 1)}% de la venta${cambioDelMargen === null ? "" : ` (${puntos(cambioDelMargen)} contra ${mesCorto(g.anterior)})`}.`}${deLosCostos ? ` ${deLosCostos}` : ""}`}>
          <GraficoAnual puntos={margen} mes={g.mes} formato={(x) => `${numero(x, 1)}%`} eje={(x) => `${numero(x, 1)}%`} desdeCero={false}
                        columna="Cambio" etiqueta={`Margen sobre la venta por mes, ${anio} contra ${anio - 1}`} />
        </TarjetaPlegada>

        {noSeFiltra(g, "sucursales") ? (
          <TarjetaPlegada id="por-sucursal" titulo={`${dondeCambio(total)} Por sucursal`} resumen="no se filtra">
            <NoSeFiltra enLinea motivo={`${noSeFiltra(g, "sucursales")!} Sacá el filtro para verlo.`} />
          </TarjetaPlegada>
        ) : (
        <TarjetaPlegada id="por-sucursal" titulo={`${dondeCambio(total)} Por sucursal`}
                 resumen={g.hay_anterior && g.sucursales.length ? `de ${g.sucursales.length} sucursales, ${perdieron} vendieron menos y ${ganaron} más` : null}
                 sub={total >= 0 && movieron.sumaron.length
                   ? `Las ${sucursales.length} sucursales que más sumaron contra ${mesLargo(g.anterior)}, en pesos y en puntos de la variación total.`
                   : `Las ${sucursales.length || 5} sucursales con más venta perdida contra ${mesLargo(g.anterior)}, en pesos y en puntos de la variación total.`}
                 pie={g.hay_anterior && g.sucursales.length ? (
                   <>
                     <span className="block">
                       De {g.sucursales.length} sucursales, {perdieron} vendieron menos y {ganaron} más.{" "}
                       {onVerSucursales && <button type="button" onClick={onVerSucursales} className="underline underline-offset-2">Ver todas</button>}
                     </span>
                     {noVinoSucursal && <span className="block">{noVinoSucursal}</span>}
                     {g.cuadra && !g.cuadra.sucursal && <span className="block">Las sucursales no suman la venta del mes: los puntos de cada una no suman la variación total.</span>}
                   </>
                 ) : undefined}>
          {sucursales.length ? (
            <BarrasDeVariacion etiqueta={total >= 0 ? "Las sucursales que más venta sumaron" : "Las sucursales que más venta perdieron"}
                               grupos={[{ filas: sucursales.map((s) => filaDeAporte(s, g)) }]} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "Ninguna sucursal cambió su venta." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </TarjetaPlegada>
        )}

        {noSeFiltra(g, "categorias") ? (
          <TarjetaPlegada id="por-categoria" titulo={`${dondeCambio(total)} Por categoría`} resumen="no se filtra">
            <NoSeFiltra enLinea motivo={`${noSeFiltra(g, "categorias")!} Sacá el filtro para verlo.`} />
          </TarjetaPlegada>
        ) : (
        <TarjetaPlegada id="por-categoria" titulo={`${dondeCambio(total)} Por categoría`}
                 resumen={categorias.restaron.length || categorias.sumaron.length ? "las que más restaron y las que más sumaron" : null}
                 sub="Las 5 que más restaron y las 5 que más sumaron, en pesos y en puntos de la variación total."
                 pie={noVinoCategoria || (g.cuadra && !g.cuadra.categoria) || g.filtro ? (
                   <>
                     {g.filtro && g.definiciones.filtro?.categorias && <span className="block">{g.definiciones.filtro.categorias}</span>}
                     {noVinoCategoria && <span className="block">{noVinoCategoria}</span>}
                     {g.cuadra && !g.cuadra.categoria && <span className="block">Las categorías no suman la venta del mes: los puntos de cada una no suman la variación total.</span>}
                   </>
                 ) : undefined}>
          {categorias.restaron.length || categorias.sumaron.length ? (
            <BarrasDeVariacion etiqueta="Las categorías que más restaron y más sumaron" grupos={[
              { titulo: "Restaron", filas: categorias.restaron.map((c) => filaDeAporte(c, g)) },
              { titulo: "Sumaron", filas: categorias.sumaron.map((c) => filaDeAporte(c, g)) },
            ].filter((x) => x.filas.length)} />
          ) : (
            <p className="text-sm text-slate-500">{g.hay_anterior ? "No hay categorías cargadas para este mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
          )}
        </TarjetaPlegada>
        )}

        {g.canales && <Canal g={g} />}
        {abajo}
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Qué lo explica?
// ---------------------------------------------------------------------------

/** La descomposición de la variación (clientes × compras por cliente × gasto por compra), como indicadores: el total
 *  y, al lado, los tres factores, cada uno con su efecto en pesos, sus puntos, de cuánto a cuánto pasó y su barra (roja
 *  si resta, azul si suma) en un mismo eje con el cero común: así se ve cuál pesa más y para qué lado. */
function Descomposicion({ g }: { g: Gestion }) {
  const d = g.descomposicion;
  if (!d) return null;
  const factores = indicadoresDeLosFactores(d.factores);
  const escala = escalaDivergente(factores.map((f) => f.valor));
  // Ivan (29/12/2026): con «Clientes activos −$ 10 M» al lado de «Variación de la venta −$ 33,5 M» no se entendía que
  // las tres tarjetas son las partes de la caída. Ahora cada una dice su porqué en palabras y abajo va la cuenta.
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 lg:grid-cols-4" role="group" aria-label="Las tres partes de lo que cambió la venta">
        <Indicador etiqueta="Cuánto cambió la venta" valor={plataConSigno(d.total)}
                   variacion={<ChipDeVariacion v={d.variacion} contra={`vs ${mesCorto(g.anterior)}`} />}
                   contexto={`${mesCorto(g.mes)}: ${plata(d.venta)} · ${mesCorto(g.anterior)}: ${plata(d.venta_antes)}`} />
        {factores.map((f) => (
          <Indicador key={f.factor} acento={f.matiz} etiqueta={f.porque} valor={f.efecto}
                     variacion={<ChipDeVariacion v={d.factores.find((x) => x.factor === f.factor)?.puntos} puntos />}
                     contexto={`${f.nombre}: ${f.ahora} en ${mesCorto(g.mes)} · ${f.antes} en ${mesCorto(g.anterior)} (${f.variacion})`}
                     ayuda={`${f.porque}: ${f.efecto} (${f.puntos}) de los ${plataConSigno(d.total)}. ${f.nombre}: ${f.ahora} en ${mesCorto(g.mes)} y ${f.antes} en ${mesCorto(g.anterior)} (${f.variacion}).`}>
            <span className="relative mt-3 block">
              <span aria-hidden className="absolute -inset-y-1 w-px bg-slate-300 dark:bg-slate-600" style={{ left: `${escala.cero}%` }} />
              <BarraDesdeElCero valor={f.valor} escala={escala} />
            </span>
          </Indicador>
        ))}
      </div>
      <p className={`${TARJETA} px-4 py-3 text-sm text-slate-700 dark:text-slate-200`}>
        <span className="font-semibold tabular-nums text-slate-900 dark:text-slate-50">{cuentaDeLaDescomposicion(d.total, factores.map((f) => f.valor))}</span>
        <span className="text-slate-500 dark:text-slate-400"> · las tres partes suman lo que cambió la venta</span>
      </p>
    </div>
  );
}

const NOMBRE_CORTO: Record<keyof Efectos, string> = { clientes: "Clientes", compras_por_cliente: "Compras", gasto_por_compra: "Gasto" };

/** La misma descomposición para las categorías que más se movieron: ¿la compran menos clientes, menos veces o gastan menos? */
export function PorCategoria({ g }: { g: Gestion }) {
  const total = g.resumen.venta.diferencia ?? 0;
  const { restaron, sumaron } = lasQueMasMovieron(g.categorias.filter((c) => c.factores), 5);
  const filas = total >= 0 ? [...sumaron, ...restaron].slice(0, 6) : [...restaron, ...sumaron].slice(0, 6);
  const claves: (keyof Efectos)[] = ["clientes", "compras_por_cliente", "gasto_por_compra"];
  const columnas = "md:grid-cols-[minmax(0,1.4fr)_6rem_6rem_6rem_6rem]";
  return (
    <Tarjeta titulo="Por categoría: ¿menos clientes, menos compras o menos gasto?"
             sub="Las que más se movieron, con la misma descomposición: clientes que la compraron, cuántas veces la compró cada uno y cuánto gastó en ella cada vez. En negrita, lo que más pesó.">
      {filas.length ? (
        <div role="table" aria-label="La variación de cada categoría, repartida en clientes, compras y gasto" className="text-sm">
          <div role="row" className={`hidden gap-3 pb-1.5 text-xs md:grid ${columnas} ${NOTA}`}>
            <span role="columnheader">Categoría</span>
            <span role="columnheader" className="text-right">Diferencia</span>
            {claves.map((k) => <span key={k} role="columnheader" className="text-right">{NOMBRE_CORTO[k]}</span>)}
          </div>
          <div className="divide-y divide-slate-200 dark:divide-slate-700/80">
            {filas.map((c) => {
              const f = c.factores as Efectos;
              const mayor = claves.reduce((a, b) => (Math.abs(f[b]) > Math.abs(f[a]) ? b : a));
              return (
                <div key={c.valor} role="row" className={`grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-2 md:items-center ${columnas}`}>
                  <span role="cell" className="min-w-0 break-words text-slate-700 dark:text-slate-200">{c.valor}</span>
                  <span role="cell" className="whitespace-nowrap text-right tabular-nums font-medium text-slate-800 dark:text-slate-100">{plataConSigno(c.diferencia)}</span>
                  {/* En el celular, los tres efectos van en una línea abajo del nombre. */}
                  <span className={`col-span-2 flex flex-wrap gap-x-3 text-xs md:contents md:text-sm ${NOTA}`}>
                    {claves.map((k) => (
                      <span key={k} role="cell" className={`whitespace-nowrap tabular-nums md:text-right ${k === mayor ? "font-semibold text-slate-800 dark:text-slate-100" : ""}`}>
                        <span className="md:hidden">{NOMBRE_CORTO[k]} </span>{plataConSigno(f[k])}
                      </span>
                    ))}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <p className="text-sm text-slate-500">{g.hay_anterior ? "Faltan los clientes y las compras de cada categoría en los totales del mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
      )}
    </Tarjeta>
  );
}

const NOMBRE_DEL_EFECTO = { volumen: "Volumen de venta", mezcla: "Mezcla de categorías", tasa: "Margen de cada categoría" } as const;
const QUE_ES_EL_EFECTO = {
  volumen: "Se vendió más o menos, con el margen y la mezcla de antes.",
  mezcla: "Se vendió más de las categorías que dejan más margen, o de las que dejan menos.",
  tasa: "Cada categoría dejó más o menos margen por peso vendido.",
} as const;

/** Por qué cambió el margen en pesos, con lo que hay por categoría (precio y costo por separado necesitan el margen de
 *  cada artículo: eso es MargenPorArticulo, de la etapa 5). */
export function MargenPorCategoria({ g }: { g: Gestion }) {
  const mc = g.margen_por_categoria;
  const tasa = mc ? [...mc.categorias].filter((c) => c.margen_pct !== null && c.margen_pct_antes !== null && c.tasa)
    .sort((a, b) => Math.abs(b.tasa) - Math.abs(a.tasa)).slice(0, 3) : [];
  const parcial = mc && Math.abs(mc.venta - g.resumen.venta.ahora) > 0.01 * g.resumen.venta.ahora;
  return (
    <Tarjeta titulo="Margen: ¿por qué cambió?"
             sub={mc ? `El margen de las categorías pasó de ${numero(mc.pct_antes, 1)}% a ${numero(mc.pct, 1)}% de la venta (${plataConSigno(mc.total)}). Volumen, mezcla y el margen de cada categoría suman esa diferencia.`
               : "El margen en pesos, repartido en volumen, mezcla de categorías y el margen de cada una."}>
      {mc ? (
        <>
          <BarrasDeVariacion etiqueta="Lo que explica la diferencia del margen" grupos={[{
            filas: mc.efectos.map((e) => ({
              clave: e.efecto, nombre: NOMBRE_DEL_EFECTO[e.efecto], valor: e.pesos, texto: plataConSigno(e.pesos),
              ayuda: [NOMBRE_DEL_EFECTO[e.efecto], QUE_ES_EL_EFECTO[e.efecto], `Efecto en el margen: ${plataConSigno(e.pesos)}`],
            })),
          }]} />
          {tasa.length > 0 && (
            <div className="mt-4">
              <p className={`text-xs ${NOTA}`}>Donde más cambió el margen de la categoría</p>
              <ul className="mt-1.5 divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
                {tasa.map((c) => (
                  <li key={c.valor} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                    <span className="text-slate-700 dark:text-slate-300">{c.valor}</span>
                    <span className="whitespace-nowrap tabular-nums text-slate-600 dark:text-slate-300">
                      de {numero(c.margen_pct_antes, 1)}% a {numero(c.margen_pct, 1)}% · {plataConSigno(c.tasa)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {parcial && (
            <p className={`mt-3 text-xs ${NOTA}`}>La cuenta es con lo que suman las categorías del archivo ({plata(mc.venta)} de {plata(g.resumen.venta.ahora)}; sin las que no vinieron).</p>
          )}
        </>
      ) : (
        <p className="text-sm text-slate-500">{g.hay_anterior ? "Faltan las categorías en los totales del mes." : `Falta ${mesLargo(g.anterior)} para comparar.`}</p>
      )}
    </Tarjeta>
  );
}

/** Las acciones comerciales de Tienda Inglesa que el Calendario tiene en el mes (Ivan, 21/12/2026: «se supone que la
 *  aplicación debe conectarse con todo»), por tipo, con el descuento que dice cada nombre y, si se cargó la venta por
 *  día, lo que vendieron los VIP esos días contra lo esperado (una estimación, con la regla al pie). */
export function EventosComerciales({ e }: { e: Eventos }) {
  const { t } = useTranslation();
  const medidas = e.grupos.some((gr) => gr.eventos.some((ev) => ev.medicion));
  const cubre = e.venta_por_dia?.cubre;
  // Abiertos, los dos primeros tipos con acciones (los más grandes); los demás, a un clic.
  const abiertos = new Set(e.grupos.filter((gr) => gr.eventos.length > 0).slice(0, 2).map((gr) => gr.clave));
  return (
    <Tarjeta id="eventos-comerciales" titulo="Eventos comerciales: ¿valieron la pena?" className="lg:col-span-2" estimacion={medidas}
             sub={fraseDeEventos(e)}
             pie={e.falta ? <p><AcaVaEnLinea />{e.falta}</p> : (
               <>
                 <p><span className="font-medium text-slate-600 dark:text-slate-300">Cómo se estima.</span> {e.regla}</p>
                 <p>{e.regla_categoria}</p>
                 {cubre !== null && cubre !== undefined && cubre < 99 && (
                   <p>La venta por día suma el {numero(cubre, 1)}% de la venta VIP del mes: el resto son compras sin el día en la fecha.</p>
                 )}
                 {/* Etapa 5: cada día, con su base y sus eventos, está en Días y canal (el mismo cálculo). */}
                 <p><EnlaceVip a="dias" ancla="cada-dia" className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.dias.irADias")}</EnlaceVip></p>
               </>
             )}>
      {e.grupos.length ? (
        <div className="space-y-2">
          {e.grupos.map((gr) => {
            return (
              <details key={gr.clave} open={abiertos.has(gr.clave)} className="group rounded-xl border border-slate-200 dark:border-slate-700">
                <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm [&::-webkit-details-marker]:hidden">
                  <ChevronDown size={14} className="shrink-0 text-slate-500 transition group-open:rotate-180" aria-hidden />
                  <span className="min-w-0 flex-1 font-medium text-slate-800 dark:text-slate-100">{gr.banda}</span>
                  <span className={`shrink-0 text-right text-xs ${NOTA}`}>{resumenDelGrupo(gr, e.anterior.mes)}</span>
                </summary>
                {gr.eventos.length > 0 && (
                  <ul className="divide-y divide-slate-200 border-t border-slate-200 px-3 text-sm dark:divide-slate-700/80 dark:border-slate-700">
                    {gr.eventos.map((ev) => (
                      <li key={ev.nombre} className="py-2">
                        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                          <span className="min-w-0 break-words text-slate-800 dark:text-slate-100">
                            {ev.nombre}
                            {ev.categoria && <span className={`ml-2 text-xs ${NOTA}`}>→ {ev.categoria}</span>}
                          </span>
                          {ev.descuento && (
                            <span className="whitespace-nowrap rounded-md bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                              {ev.descuento}
                            </span>
                          )}
                        </div>
                        <p className={`mt-0.5 text-xs ${NOTA}`}>{fechasDelEvento(ev.tramos)}</p>
                        {ev.medicion && <p className="mt-1 text-xs text-slate-700 dark:text-slate-200">{medicionEnPalabras(ev.medicion, ev.categoria)}</p>}
                        {!ev.medicion && ev.sin_medir && <p className={`mt-1 text-xs ${NOTA}`}>{ev.sin_medir}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </details>
            );
          })}
        </div>
      ) : (
        <p className="text-sm text-slate-500">Cuando el Calendario tenga acciones comerciales en este mes, van acá.</p>
      )}
    </Tarjeta>
  );
}

export function QueLoExplica({ g, etapa2, porTipo, tituloOculto = false }: {
  g: Gestion
  /** El título ya lo dice la cabecera de la herramienta. */
  tituloOculto?: boolean
  /** La etapa 2 (productos y subcategorías, components/clientes-vip/Explicacion.tsx): la cascada, los artículos, el
   *  LMDI por categoría y los nuevos y dejados. */
  etapa2?: ReactNode
  /** La pestaña «Por lo que compran» de la venta por tipo de cliente (también de la etapa 2). */
  porTipo?: ReactNode
}) {
  const d = g.descomposicion;
  const conVariacion = g.segmentos.filter((s) => s.diferencia !== null);
  const [pestanaTipo, setPestanaTipo] = useState<"estado" | "compran">("estado");
  return (
    <Seccion id="que-lo-explica" titulo="¿Qué lo explica?" frase={fraseQueLoExplica(g)} tituloOculto={tituloOculto}>
      {/* A la vista, lo principal: la descomposición y, de la etapa 2, el aporte de cada categoría. Lo demás, cerrado. */}
      <div className="space-y-3">
        <EncabezadoDeSeccion titulo="¿Por qué cambió la venta?"
                             sub="En tres partes: cuántos clientes compraron, cuántas veces vino cada uno y cuánto gastó en cada compra." />
        {d ? <Descomposicion g={g} /> : <p className={`${TARJETA} p-4 text-sm text-slate-600 dark:text-slate-300`}>{queLoExplica(g)}</p>}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Pedido de Fidelidad (22/12/2026): sin «Por categoría: ¿menos clientes, menos compras o menos gasto?» (punto 8)
            ni «Margen: ¿por qué cambió?» (punto 6). PorCategoria y MargenPorCategoria quedan exportadas. */}

        {/* Con un servidor de antes (durante un despliegue), lo que faltaba. */}
        {/* Sin «Eventos comerciales: ¿valieron la pena?» (pedido de Fidelidad, punto 7). */}

        {etapa2}

        <TarjetaPlegada className="lg:col-span-2" id="por-tipo-de-cliente" titulo="Venta por tipo de cliente"
                 resumen={porTipo ? "por estado y por lo que compran" : "por estado"}
                 sub={pestanaTipo === "estado"
                   ? "Cada cliente con su estado de hoy. El estado sale de cómo viene comprando cada uno: muestra quién bajó, no por qué. Diferencia contra el mismo mes del año anterior, en pesos y en puntos."
                   : "Cada cliente según en qué gasta: frescos, rotisería, almacén y limpieza, electro y no alimentos, o mixto. Los mismos clientes, agrupados por su tipo de este mes."}
                 pie={pestanaTipo === "estado"
                   ? "No es la misma cuenta que «Estado», en el Perfil: acá, cuánto cambió la venta del mes contra el mismo mes del año anterior; allá, cuántos clientes hay en cada estado y cuánto compraron en los últimos 12 meses."
                   : undefined}>
          {porTipo && (
            <div className="mb-3 inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="tablist" aria-label="Venta por tipo de cliente">
              {([["estado", "Por estado"], ["compran", "Por lo que compran"]] as const).map(([k, n]) => (
                <button key={k} type="button" role="tab" aria-selected={pestanaTipo === k} onClick={() => setPestanaTipo(k)}
                        className={`rounded-md px-2.5 py-1 text-xs ${pestanaTipo === k ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>{n}</button>
              ))}
            </div>
          )}
          {porTipo && pestanaTipo === "compran" ? porTipo : conVariacion.length ? (
            <BarrasDeVariacion etiqueta="La diferencia de venta por estado del cliente" grupos={[{
              filas: conVariacion.map((s) => ({
                clave: s.segmento, nombre: s.segmento, valor: s.diferencia ?? 0, texto: plataConSigno(s.diferencia),
                detalle: s.puntos === null ? undefined : puntos(s.puntos),
                ayuda: [s.segmento, `${mesCorto(g.mes)}: ${plata(s.venta)} de ${numero(s.clientes)} clientes`,
                        `${mesCorto(g.anterior)}: ${plata(s.venta_antes)} de ${numero(s.clientes_antes)} clientes`],
              })),
            }]} />
          ) : (
            <p className="text-sm text-slate-500">Falta {mesLargo(g.anterior)} para comparar.</p>
          )}
        </TarjetaPlegada>
      </div>
    </Seccion>
  );
}

// ---------------------------------------------------------------------------
// ¿Qué podemos hacer?
// ---------------------------------------------------------------------------

export function TablaDeExpuestos({ filas: todas, onAbrir, compacta = false, primeros }: {
  filas: Expuesto[]; onAbrir: (id: number) => void; compacta?: boolean
  /** Cuántos se ven de entrada (el resto, con «Ver los N»). */
  primeros?: number
}) {
  const [todos, setTodos] = useState(false);
  const filas = primeros && !todos ? todas.slice(0, primeros) : todas;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className={`text-left text-xs ${NOTA}`}>
            <th className="py-2 font-normal">Cliente</th>
            <th className="py-2 text-right font-normal">Venta expuesta</th>
            {!compacta && <th className="hidden py-2 text-right font-normal sm:table-cell">Compra por trimestre</th>}
            {!compacta && <th className="hidden py-2 text-right font-normal sm:table-cell">Prob. de abandono</th>}
            <th className="py-2 pl-4 font-normal">Acción</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {filas.map((e) => (
            <tr key={e.id_cliente}>
              <td className="py-2 pr-3">
                <button type="button" onClick={() => onAbrir(e.id_cliente)} className="tabular-nums font-medium text-slate-800 underline-offset-2 hover:underline dark:text-slate-200">
                  {e.id_cliente}
                </button>
              </td>
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(e.venta_expuesta)}</td>
              {!compacta && <td className="hidden whitespace-nowrap py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(e.venta_trimestral)}</td>}
              {!compacta && <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{Math.round(e.riesgo_abandono * 100)}%</td>}
              <td className="py-2 pl-4 text-slate-600 dark:text-slate-300">{e.accion || accionPorEstado(e.segmento)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {primeros && todas.length > primeros && (
        <button type="button" onClick={() => setTodos(!todos)} className={`mt-2 text-xs hover:text-slate-800 dark:hover:text-slate-200 ${NOTA}`}>
          {todos ? "Ver menos" : `Ver los ${todas.length}`}
        </button>
      )}
    </div>
  );
}

function accionPorEstado(segmento: string): string {
  if (segmento === "Perdido") return "Una oferta para que vuelva.";
  if (segmento === "En riesgo" || segmento === "Bajando") return "Contacto personal o un beneficio en lo que más compra.";
  return "Un beneficio en lo que más compra.";
}

/** Los clientes con más venta expuesta, como tarjetas (Ivan, 28/12/2026: «¿por qué tiene que ser todo en lista? ¿no
 *  podemos crear cuadros con datos generalizados?»): los primeros en una grilla —el número de cliente, la venta
 *  expuesta en grande, la probabilidad de abandono con su barra y su color (rojo desde el umbral de alto riesgo, ámbar
 *  desde la mitad) y la acción en una línea— y, con «Ver los N», la tabla entera (que se abre con animación). Tocar una
 *  tarjeta abre la ficha del cliente. */
export function TarjetasDeExpuestos({ filas, onAbrir, alto = 0.3, primeros = 10 }: {
  filas: Expuesto[]; onAbrir: (id: number) => void
  /** Desde qué probabilidad es «alto riesgo» (la del informe). */
  alto?: number; primeros?: number
}) {
  const { t } = useTranslation();
  const [todos, setTodos] = useState(false);
  const idTabla = useId();
  return (
    <div>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {filas.slice(0, primeros).map((e, i) => {
          const m = matizDeLaProbabilidad(e.riesgo_abandono, alto);
          const pct = Math.round(e.riesgo_abandono * 100);
          const accion = e.accion || accionPorEstado(e.segmento);
          return (
            <li key={e.id_cliente} className="min-w-0">
              <button type="button" onClick={() => onAbrir(e.id_cliente)} {...matiz(m)}
                      aria-label={t("clientesVip.herramientas.clientes.abrirFicha", { id: e.id_cliente })}
                      className={`${TARJETA} relative flex h-full w-full min-w-0 flex-col overflow-hidden py-3 pl-4 pr-3 text-left transition-shadow hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] motion-reduce:transition-none`}>
                <span aria-hidden className="absolute inset-y-0 left-0 w-1 bg-[color:var(--m-marca)]" />
                <span className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold tabular-nums text-slate-900 underline-offset-2 group-hover:underline dark:text-slate-50">
                    <span className={`mr-1.5 text-xs font-medium ${NOTA}`}>{i + 1}.</span>{e.id_cliente}
                  </span>
                  <ChipDeEstado estado={e.segmento} />
                </span>
                <span className="mt-2.5 block text-xl font-semibold leading-none text-slate-900 dark:text-slate-50">{plata(e.venta_expuesta)}</span>
                <span className={`mt-1 block text-xs leading-snug ${NOTA}`}>{t("clientesVip.tablero.clientes.expuestaDe", { plata: plata(e.venta_trimestral) })}</span>
                <span className="mt-2.5 flex items-baseline justify-between gap-2 text-xs">
                  <span className={NOTA}>{t("clientesVip.tablero.clientes.probabilidad")}</span>
                  <span className="font-semibold tabular-nums text-[color:var(--m-texto)]">{pct}%</span>
                </span>
                <Medidor pct={pct} m={m} etiqueta={`${t("clientesVip.tablero.clientes.probabilidad")}: ${pct}%`} className="mt-1" />
                <span title={accion} className="mt-2.5 line-clamp-2 text-sm leading-snug text-slate-700 dark:text-slate-300">{accion}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {filas.length > primeros && (
        <>
          <VerMas className="mt-3" abierto={todos} onCambio={setTodos} controla={idTabla}
                  abrir={t("clientesVip.tablero.clientes.verLos", { n: filas.length })} cerrar={t("clientesVip.tablero.verMenos")} />
          <Animado abierto={todos} id={idTabla}>
            <div className="pt-3"><TablaDeExpuestos filas={filas} onAbrir={onAbrir} /></div>
          </Animado>
        </>
      )}
    </div>
  );
}

export function QueHacemos({ g, informe, prediccion, onAbrirCliente, etapa2, filtro = null, acciones = null, onRegistrar,
                             onComponer, sucursales = [], cierreDelServidor, tituloOculto = false }: {
  g: Gestion
  /** El título ya lo dice la cabecera de la herramienta. */
  tituloOculto?: boolean
  /** El cierre del año de /escenarios (etapa 5, CierreDelAnio): en lugar del que calculaba el navegador. Con filtro,
   *  el link a la ventana con el de todos los VIP. */
  cierreDelServidor?: ReactNode
  /** La etapa 2: lo que casi todos los VIP compran todos los meses y las categorías dejadas y descubiertas. */
  etapa2?: ReactNode
  informe: { mes: string; analisis: string } | null
  prediccion: { suya: Prediccion | null; rapida: Prediccion | null }
  onAbrirCliente: (id: number) => void
  /** El filtro general (etapa 3): las listas se bajan con él y la predicción es la del grupo. */
  filtro?: Filtro | null
  /** Las acciones (etapa 4): lo que rindieron las medidas arma el escenario «con acción» de la predicción. */
  acciones?: AccionesVip | null
  /** Registrar una acción a un grupo (etapa 4): abre el diálogo. */
  onRegistrar?: AlRegistrar
  /** Cómo se compone un grupo (etapa 6): abre su ventana. */
  onComponer?: AlComponer
  /** Las sucursales del mes (del perfil): el nombre de un segmento con una sucursal se escribe como el que guarda el
   *  servidor («Ciudad de la Costa», no la clave «ciudad de la costa»). */
  sucursales?: string[]
}) {
  const { t } = useTranslation();
  // Lo que escribió Valentina es de todos los VIP: con el filtro no va (no es del grupo).
  const queHaria = informe && !g.filtro ? seccionDelInforme(informe.analisis, "Qué haría") : null;
  const p = prediccion.suya?.venta ? prediccion.suya : prediccion.rapida;
  const errorMedio = errorPromedio(g.aciertos);
  const periodo = periodoDePrueba(g.aciertos);
  // La proyección es del mes que sigue al último cargado: se compara con ese.
  const ultimo = g.serie.find((s) => s.mes === g.ultimo_mes);
  const cierre = cierreDelAnio(g.serie, p, g.ultimo_mes);
  return (
    <Seccion id="que-hacemos" titulo="¿Qué podemos hacer?" frase={fraseQueHacemos(g)} tituloOculto={tituloOculto}>
      {/* A la vista, lo principal: los grupos para accionar, cada uno en su tarjeta. Lo demás, cerrado. */}
      <GruposParaAccionar g={g} filtro={filtro} onRegistrar={onRegistrar} onComponer={onComponer} />

      <div className="space-y-3">
        <EncabezadoDeSeccion titulo={t("clientesVip.tablero.masDetalle")} />
        <TarjetaPlegada id="que-haria" titulo="Qué haría" estimacion
                 resumen={g.expuestos.length ? `los ${Math.min(5, g.expuestos.length)} clientes con más venta expuesta${queHaria ? " y lo que dice Valentina" : ""}` : null}
                 sub="Los clientes con más venta expuesta: lo que compran por trimestre × su probabilidad de abandono (de Valentina).">
          {g.filtro && informe && (
            <NoSeFiltra enLinea className="mb-3" motivo="Lo que Valentina escribió en su informe es de todos los VIP: no se filtra." />
          )}
          {queHaria && (
            <div className="mb-4 rounded-xl bg-slate-50 p-3 text-sm leading-relaxed text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-1 [&_ol]:list-decimal [&_ol]:pl-5 [&_p]:my-1 [&_strong]:text-slate-900 dark:[&_strong]:text-slate-100 [&_ul]:list-disc [&_ul]:pl-5">
              <p className={`mb-1 text-xs ${NOTA}`}>Valentina, en su informe de {mesLargo(informe!.mes)}:</p>
              <ReactMarkdown>{queHaria}</ReactMarkdown>
            </div>
          )}
          {g.expuestos.length ? (
            <>
              <TablaDeExpuestos filas={g.expuestos.slice(0, 5)} onAbrir={onAbrirCliente} compacta />
              <p className={`mt-2 text-xs ${NOTA}`}>
                Entre los {g.expuestos.length}: {plata(g.expuestos.reduce((s, e) => s + e.venta_expuesta, 0))} por trimestre expuestos. La lista entera, en{" "}
                <EnlaceVip a="clientes" className="font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.herramientas.nombre.clientes")}</EnlaceVip>.
              </p>
            </>
          ) : (
            <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente (lo hace con su análisis del mes).</p>
          )}
        </TarjetaPlegada>

        {g.predicciones ? <PrediccionesDelGrupoTarjeta g={g} p={g.predicciones} filtro={filtro} acciones={acciones} onRegistrar={onRegistrar} onComponer={onComponer}
                                                       sucursales={sucursales} extra={cierreDelServidor} /> : (
        <TarjetaPlegada id="prediccion" titulo="Predicción" estimacion
                 resumen={p?.venta ? `venta esperada de ${mesLargo(p.mes)}: ${plata(p.venta)}` : null}
                 sub={prediccion.suya?.venta ? "De Valentina, con su margen de error. Sin acciones: la tendencia de hoy." : "Cálculo rápido de la plataforma: Valentina todavía no analizó este mes."}>
          {p?.venta ? (
            <>
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <p className={`text-xs ${NOTA}`}>Venta esperada de {mesLargo(p.mes)}</p>
                  <p className="text-2xl font-semibold text-slate-900 dark:text-slate-100">{plata(p.venta)}</p>
                  {p.desde && p.hasta ? <p className={`text-xs tabular-nums ${NOTA}`}>entre {plata(p.desde)} y {plata(p.hasta)}</p> : null}
                </div>
                <div className="flex flex-col items-end gap-0.5">
                  {ultimo && <Cambio v={variacion(p.venta, ultimo.venta)} contra={`vs ${mesCorto(ultimo.mes)}`} />}
                  {p.contra_anio_anterior !== undefined && <Cambio v={p.contra_anio_anterior ?? null} contra="vs el mismo mes del año pasado" />}
                </div>
              </div>
              {(p.como || p.margen_error) && (
                <p className={`mt-2 text-xs ${NOTA}`}>
                  {p.como ? `Cómo: ${p.como}.` : ""}{p.margen_error ? ` Valentina estima que su método erra un ${numero(p.margen_error, 1)}% en promedio.` : ""}
                </p>
              )}
              {cierreDelServidor ?? (cierre && (
                <div className={`mt-4 ${SUBCAJA}`}>
                  <p className={`text-xs ${NOTA}`}>Cierre de {cierre.anio}</p>
                  <p className="mt-0.5 flex flex-wrap items-baseline gap-x-2">
                    <span className="text-lg font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(cierre.total)}</span>
                    {cierre.variacion !== null && <Cambio v={Math.round(cierre.variacion * 10) / 10} contra={`vs ${cierre.anio - 1}`} />}
                  </p>
                  <p className={`text-xs leading-relaxed ${NOTA}`}>
                    {cierre.total_desde !== null && cierre.total_hasta !== null ? `Entre ${plata(cierre.total_desde)} y ${plata(cierre.total_hasta)}. ` : ""}
                    Lo vendido hasta {mesLargo(g.ultimo_mes)} ({plata(cierre.vendido)}) más {mesLargo(p.mes)} esperado
                    {cierre.con_tendencia.length ? ` y ${cierre.con_tendencia.length === 1 ? "el mes que falta" : `los ${cierre.con_tendencia.length} meses que faltan`}, con la tendencia del año` : ""}.
                    {cierre.anterior !== null ? ` ${cierre.anio - 1} cerró en ${plata(cierre.anterior)}.` : ""}
                  </p>
                </div>
              ))}
              {/* Etapa 4: el escenario con acción, con lo que rindieron las acciones medidas (antes, «Acá va»). */}
              <EscenarioConAccion grupos={g.grupos} acciones={acciones} />
            </>
          ) : (
            <p className="text-sm text-slate-500">Hace falta al menos un mes cargado.</p>
          )}
          <dl className="mt-4 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
            <div className={SUBCAJA}>
              <dt className={`text-xs ${NOTA}`}>Clientes en riesgo de abandono</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {g.valentina.con_probabilidad ? numero(g.valentina.riesgo_alto.clientes) : "—"}
              </dd>
              <dd className={`text-xs ${NOTA}`}>
                {g.valentina.con_probabilidad
                  ? `${Math.round(100 * g.definiciones.riesgo_alto)}% o más de probabilidad · ${plata(g.valentina.riesgo_alto.venta_3m)} en los últimos 3 meses`
                  : "Valentina todavía no la publicó"}
              </dd>
            </div>
            <div className={SUBCAJA}>
              <dt className={`text-xs ${NOTA}`}>Cuánto acertó (predicciones ya cumplidas)</dt>
              <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                {errorMedio === null ? "—" : `erró ${numero(errorMedio, 1)}% en promedio`}
              </dd>
              <dd className={`text-xs ${NOTA}`}>
                {periodo ? `De ${periodo}. ${g.aciertos.slice(-3).map((a) => `${mesCorto(a.mes)}: ${porcentaje(a.error)}`).join(" · ")}`
                  : "Todavía no hay predicciones cumplidas para comparar"}
              </dd>
            </div>
          </dl>
          {g.valentina.proxima.length > 0 && (
            <div className="mt-4">
              <p className={`text-xs ${NOTA}`}>Próxima categoría que van a comprar (según Valentina)</p>
              <ul className="mt-1.5 divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
                {g.valentina.proxima.slice(0, 4).map((x) => (
                  <li key={x.categoria} className="flex justify-between gap-3 py-1.5">
                    <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">{x.categoria}</span>
                    <span className="whitespace-nowrap tabular-nums text-slate-500">{numero(x.clientes)} clientes · {plata(x.potencial_mensual)}/mes</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </TarjetaPlegada>
        )}

        {etapa2}

        <TarjetaPlegada id="crecer-y-recuperar" titulo="Oportunidades de crecimiento y recuperación" estimacion
                 resumen={`para recuperar, ${plata(g.recuperar.venta)} por trimestre${g.valentina.potencial.clientes ? `; para crecer, ${plata(g.valentina.potencial.mensual)} por mes` : ""}`}
                 sub="Con lo que hay hoy: lo que Valentina ve que cada cliente podría sumar y lo que bajaron los que compran menos.">
          <dl className="grid grid-cols-1 gap-3 text-sm md:grid-cols-3">
            <div className={SUBCAJA}>
              <dt className={`text-xs ${NOTA}`}>Para crecer, por mes</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{g.valentina.potencial.clientes ? plata(g.valentina.potencial.mensual) : "—"}</dd>
              <dd className={`text-xs ${NOTA}`}>
                {g.valentina.potencial.clientes ? `${numero(g.valentina.potencial.clientes)} clientes que podrían comprar más (la brecha contra clientes parecidos)` : "Valentina todavía no publicó el potencial de cada cliente"}
              </dd>
            </div>
            <div className={SUBCAJA}>
              <dt className={`text-xs ${NOTA}`}>Para recuperar, por trimestre</dt>
              <dd className="mt-0.5 text-xl font-semibold text-slate-900 dark:text-slate-100">{plata(g.recuperar.venta)}</dd>
              <dd className={`text-xs ${NOTA}`}>{numero(g.recuperar.clientes)} clientes «Bajando» o «En riesgo»: lo que compraban de más en los 3 meses anteriores</dd>
            </div>
            {/* Etapa 5: lo que compran de menos, el techo, la billetera, la primera compra y los puentes están en
                Oportunidades (sin números acá: no se pide /oportunidades). */}
            <div className={`${SUBCAJA} text-sm leading-relaxed`}>
              <p className={NOTA}>{t("clientesVip.oportunidades.desdeQueHacer")}</p>
              <EnlaceVip a="oportunidades" className="mt-1 inline-flex min-h-[44px] items-center text-sm font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee] md:min-h-0">
                {t("clientesVip.oportunidades.verOportunidades")}
              </EnlaceVip>
            </div>
          </dl>
        </TarjetaPlegada>
      </div>
    </Seccion>
  );
}

/** Las predicciones de un grupo del filtro general (etapa 3, Emilia): la probabilidad de abandono, la venta esperada
 *  y la próxima categoría, y la lista para Salesforce (con la columna del grupo de control). Todo es estimación. */
function PrediccionesDelGrupoTarjeta({ g, p, filtro, acciones, onRegistrar, onComponer, sucursales = [], extra }: {
  g: Gestion; p: PrediccionesDelGrupo; filtro: Filtro | null; acciones?: AccionesVip | null; onRegistrar?: AlRegistrar
  onComponer?: AlComponer; sucursales?: string[]
  /** Etapa 5: el link al cierre del año de todos los VIP (se pide recién al abrir su ventana). */
  extra?: ReactNode
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const [bajando, setBajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pct = (x: number | null) => (x === null ? "—" : `${numero(100 * x, 1)}%`);
  const conAnalisis = p.con_analisis > 0;
  async function bajar() {
    setBajando(true);
    setError(null);
    try {
      await bajarLista("segmento", g.mes, filtro);
    } catch {
      setError(t("clientesVip.filtro.predicciones.noSeBajo"));
    } finally {
      setBajando(false);
    }
  }
  return (
    <TarjetaPlegada id="prediccion" titulo={t("clientesVip.filtro.predicciones.titulo")} estimacion
             resumen={p.venta_esperada ? `${t("clientesVip.filtro.predicciones.esperada", { mes: mesLargo(p.venta_esperada.mes) })}: ${plata(p.venta_esperada.total)}` : null}
             sub={t("clientesVip.filtro.predicciones.sub", { texto: textoDelGrupo(t, g.filtro, sucursales), n: numero(p.de) })}
             pie={<>
               {noSeFiltra(g, "aciertos") && <span className="block">{noSeFiltra(g, "aciertos")} {t("clientesVip.filtro.predicciones.totalAparte")}</span>}
               <span className="block">{t("clientesVip.filtro.predicciones.control")}</span>
             </>}>
      <dl className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
        <div className={SUBCAJA}>
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.probabilidad")}</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{conAnalisis ? pct(p.probabilidad_promedio) : "—"}</dd>
          <dd className={`text-xs ${NOTA}`}>
            {conAnalisis
              ? t("clientesVip.filtro.predicciones.conAnalisis", { n: numero(p.con_analisis), de: numero(p.de), mes: p.analisis ? mesLargo(p.analisis) : "—" })
              : t("clientesVip.filtro.predicciones.sinAnalisis")}
          </dd>
        </div>
        <div className={SUBCAJA}>
          <dt className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.alto", { umbral: numero(100 * p.umbral_alto) })}</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{conAnalisis ? numero(p.alto_riesgo) : "—"}</dd>
          {conAnalisis && (
            <dd className={`text-xs ${NOTA}`}>
              {t("clientesVip.filtro.predicciones.altoDe", { pct: numero((100 * p.alto_riesgo) / p.con_analisis, 1), n: numero(p.con_analisis) })}
            </dd>
          )}
        </div>
        <div className={`${SUBCAJA} sm:col-span-2`}>
          <dt className={`text-xs ${NOTA}`}>
            {p.venta_esperada ? t("clientesVip.filtro.predicciones.esperada", { mes: mesLargo(p.venta_esperada.mes) }) : t("clientesVip.filtro.predicciones.esperadaSinMes")}
          </dt>
          {p.venta_esperada ? (
            <>
              <dd className="mt-0.5 text-xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{plata(p.venta_esperada.total)}</dd>
              <dd className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.esperadaDe", { n: numero(p.venta_esperada.clientes) })}</dd>
              {/* Los grupos no suman la «Predicción» de todos (se arma de otra forma): se dice acá. */}
              <dd className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.esperadaNoSuma")}</dd>
            </>
          ) : (
            <dd className={`mt-0.5 text-xs ${NOTA}`}>{p.venta_esperada_motivo ?? "—"}</dd>
          )}
        </div>
      </dl>
      {p.proximas.length > 0 && (
        <div className="mt-4">
          <p className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.proximas")}</p>
          <ul className="mt-1.5 divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
            {p.proximas.slice(0, 4).map((x) => (
              <li key={x.categoria} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                <span className="min-w-0 break-words text-slate-700 dark:text-slate-300">{x.categoria}</span>
                <span className="whitespace-nowrap tabular-nums text-slate-500">
                  {t("clientesVip.filtro.predicciones.proxima", { n: numero(x.clientes), plata: plata(x.potencial_mensual) })}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2">
        <button type="button" onClick={bajar} disabled={bajando || !p.de}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
          {bajando ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Download size={14} aria-hidden />}
          {t("clientesVip.filtro.predicciones.bajar")}
        </button>
        {/* Sin el filtro (un servidor de antes no lo manda), el segmento no se puede armar: no va. */}
        {onRegistrar && p.de > 0 && filtro && (
          <BotonRegistrar nombre={textoDelGrupo(t, g.filtro, sucursales)}
                          onClick={() => onRegistrar({ clave: "segmento", nombre: nombreDelSegmento(t, g.filtro, sucursales), clientes: p.de }, filtro)} />
        )}
        {onComponer && p.de > 0 && filtro && (
          <BotonComponer nombre={textoDelGrupo(t, g.filtro, sucursales)}
                         onClick={() => onComponer({ clave: "segmento", nombre: nombreDelSegmento(t, g.filtro, sucursales), clientes: p.de }, filtro)} />
        )}
        <span className={`text-xs ${NOTA}`}>{t("clientesVip.filtro.predicciones.queTrae", { n: numero(p.de) })}</span>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-400">{error}</p>}
      {/* Etapa 4: si se le manda una acción al segmento entero, con lo que rindieron las acciones a ese mismo segmento
          (lo de otro segmento no dice nada de este). */}
      <EscenarioConAccion grupos={[{ clave: "segmento", clientes: p.de, filtro: filtro ? claveDelFiltro(filtro) : "" }]}
                          acciones={acciones} />
      {extra}
    </TarjetaPlegada>
  );
}

const DE_CATEGORIA = (clave: string) => clave.startsWith("dejaron:") || clave.startsWith("descubrieron:");

const ICONO_DEL_GRUPO: Record<TipoDeGrupo, LucideIcon> = {
  riesgo: UserMinus, frecuencia: TrendingDown, dejaron: Undo2, descubrieron: Sparkles, otro: PieChart,
};

/** Un grupo para accionar, en su tarjeta (Ivan, 28/12/2026: «no se ven las divisiones de las diferentes secciones»): el
 *  acento de la izquierda y el ícono dicen el tipo (riesgo en rojo, frecuencia en ámbar, categoría dejada en naranja y
 *  descubierta en verde: lib/clientes-vip/tablero.ts), los clientes y la venta en juego van en grande, la acción
 *  posible en una línea (entera al pasar el mouse) y los botones, al pie. La regla del grupo, detrás de ⓘ. `chica`: la
 *  de una categoría (van de a tres por renglón; su regla va una sola vez, en el encabezado de su sección). */
function TarjetaDeGrupo({ gr, chica = false, bajando, onBajar, onRegistrar, onComponer }: {
  gr: Grupo; chica?: boolean; bajando: string | null; onBajar: (gr: Grupo) => void; onRegistrar?: (gr: Grupo) => void
  onComponer?: (gr: Grupo) => void
}) {
  const { t } = useTranslation();
  const tipo = tipoDeGrupo(gr.clave);
  const m = MATIZ_DEL_GRUPO[tipo];
  const Icono = ICONO_DEL_GRUPO[tipo];
  const [verRegla, setVerRegla] = useState(false);
  const idRegla = useId();
  const conRegla = !chica && !!gr.regla && !gr.falta;
  const numeroGrande = `font-semibold leading-none ${chica ? "text-xl" : "text-3xl"}`;
  return (
    <article {...matiz(m)} aria-label={gr.nombre} className={`${TARJETA} relative flex min-w-0 flex-col overflow-hidden`}>
      <span aria-hidden className="absolute inset-y-0 left-0 w-1.5 bg-[color:var(--m-marca)]" />
      <div className={`flex-1 pl-5 pr-4 ${chica ? "pb-3 pt-3.5" : "pb-4 pt-4"}`}>
        <div className="flex items-start justify-between gap-2">
          <h4 className={`flex min-w-0 items-center gap-2 font-semibold leading-tight text-slate-900 dark:text-slate-50 ${chica ? "text-sm" : "text-base"}`}>
            <Icono size={chica ? 16 : 18} strokeWidth={1.75} aria-hidden className="shrink-0 text-[color:var(--m-marca)]" />
            <span className="min-w-0 break-words">{gr.nombre}</span>
            {conRegla && <BotonDeAyuda abierto={verRegla} onCambio={setVerRegla} controla={idRegla} etiqueta={t("clientesVip.tablero.grupos.regla")} />}
          </h4>
          {!chica && <Chip m={m} punto={false}>{t(`clientesVip.tablero.grupos.tipo.${tipo}`)}</Chip>}
        </div>
        {conRegla && (
          <Animado abierto={verRegla} id={idRegla}>
            <p className="pt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{gr.regla}</p>
          </Animado>
        )}
        {gr.falta && <p className={`mt-2 text-sm leading-snug ${NOTA}`}>{gr.falta}</p>}
        <dl className={`grid grid-cols-2 gap-3 ${chica ? "mt-2.5" : "mt-4"}`}>
          <div className="min-w-0">
            <dt className={`text-xs font-medium ${NOTA}`}>Clientes</dt>
            <dd className={`mt-1 text-slate-900 dark:text-slate-50 ${numeroGrande}`}>{gr.clientes === null ? "—" : numero(gr.clientes)}</dd>
          </div>
          <div className="min-w-0">
            <dt className={`text-xs font-medium ${NOTA}`}>{tipo === "descubrieron" ? "Venta ganada" : "Venta en juego"}</dt>
            <dd className={`mt-1 text-[color:var(--m-texto)] ${numeroGrande}`}>
              {gr.venta_en_juego === null ? (gr.clientes ? <span className={`text-sm font-normal ${NOTA}`}>sin dato</span> : "—") : plata(gr.venta_en_juego)}
            </dd>
          </div>
        </dl>
        <p title={gr.accion} className={`line-clamp-2 text-sm leading-snug text-slate-700 dark:text-slate-300 ${chica ? "mt-2.5" : "mt-4"}`}>{gr.accion}</p>
      </div>
      {gr.clientes ? (
        <div className="flex flex-wrap gap-2 border-t border-slate-200 bg-slate-50 py-2.5 pl-5 pr-4 dark:border-slate-700 dark:bg-slate-800/50">
          <button type="button" onClick={() => onBajar(gr)} disabled={bajando !== null} title="Bajar la lista para Salesforce"
                  aria-label={`Bajar lista: ${gr.nombre}`}
                  className={BOTON_CHICO}>
            {bajando === gr.clave ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
            Bajar lista
          </button>
          {/* Etapa 4: registrar la acción que se le hace a este grupo, con su grupo de control. */}
          {onRegistrar ? <BotonRegistrar nombre={gr.nombre} onClick={() => onRegistrar(gr)} /> : null}
          {/* Etapa 6: cómo se compone el grupo (sexo, edad, quintil, canal y tipo), en su ventana. */}
          {onComponer ? <BotonComponer nombre={gr.nombre} onClick={() => onComponer(gr)} /> : null}
        </div>
      ) : null}
    </article>
  );
}

/** Los grupos de una categoría (las que dejaron o las que descubrieron): su encabezado (con su regla detrás de ⓘ), los
 *  primeros en una grilla de tarjetas chicas y el resto con «Ver los N», que se abre con animación. */
function GruposDeCategoria({ id, titulo, grupos, nota, ...resto }: {
  id: string; titulo: string; grupos: Grupo[]; nota?: ReactNode
  bajando: string | null; onBajar: (gr: Grupo) => void; onRegistrar?: (gr: Grupo) => void; onComponer?: (gr: Grupo) => void
}) {
  const { t } = useTranslation();
  const [todos, setTodos] = useState(false);
  if (!grupos.length) return null;
  const regla = grupos.find((x) => !x.falta)?.regla;
  const grilla = "grid gap-3 sm:grid-cols-2 lg:grid-cols-3";
  return (
    <section aria-labelledby={`${id}-titulo`} className="space-y-3">
      <EncabezadoDeSeccion nivel={3} id={`${id}-titulo`} titulo={`${titulo} (${grupos.length})`} sub={regla} etiquetaDeAyuda={t("clientesVip.tablero.grupos.regla")} />
      <div className={grilla}>
        {grupos.slice(0, GRUPOS_A_LA_VISTA).map((gr) => <TarjetaDeGrupo key={gr.clave} gr={gr} chica {...resto} />)}
      </div>
      {grupos.length > GRUPOS_A_LA_VISTA && (
        <>
          <Animado abierto={todos} id={`${id}-resto`}>
            <div className={grilla}>
              {grupos.slice(GRUPOS_A_LA_VISTA).map((gr) => <TarjetaDeGrupo key={gr.clave} gr={gr} chica {...resto} />)}
            </div>
          </Animado>
          <VerMas abierto={todos} onCambio={setTodos} controla={`${id}-resto`}
                  abrir={t("clientesVip.tablero.grupos.verLos", { n: grupos.length })} cerrar={t("clientesVip.tablero.verMenos")} />
        </>
      )}
      {nota}
    </section>
  );
}

/** Cuántos grupos de categoría se ven de entrada (un renglón de la grilla en la notebook). */
const GRUPOS_A_LA_VISTA = 3;

/** Baja la lista de un grupo (CSV para Salesforce) y la guarda con el nombre que manda el servidor (lo expone con
 *  Access-Control-Expose-Headers); si el navegador no lo deja leer, con uno que dice el grupo, el filtro y el mes
 *  (antes todas bajaban como «vip_grupo.csv»). */
async function bajarLista(clave: string, mes: string, filtro: Filtro | null): Promise<void> {
  const r = await clientesVipApi.grupo(clave, mes, filtro);
  if (!r.ok) throw new Error(String(r.status));
  const blob = await r.blob();
  const nombre = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? nombreDeLaLista(clave, mes, filtro);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** Los grupos para accionar. Cada bloque es SU tarjeta, con aire entre una y otra: los dos grupos fijos (alto riesgo de
 *  abandono y bajaron la frecuencia) arriba, de a dos; las categorías que dejaron y las que descubrieron, cada una en su
 *  sección con su encabezado, en tarjetas más chicas. Antes era una sola caja con filas separadas por una raya que casi
 *  no se veía. */
function GruposParaAccionar({ g, filtro = null, onRegistrar, onComponer }: {
  g: Gestion; filtro?: Filtro | null; onRegistrar?: AlRegistrar; onComponer?: AlComponer
}) {
  const { t: t0 } = useTranslation();
  const t = t0 as unknown as Traducir;
  const [verComo, setVerComo] = useState(false);
  const [bajando, setBajando] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fijos = g.grupos.filter((x) => !DE_CATEGORIA(x.clave));
  const dejaron = g.grupos.filter((x) => x.clave.startsWith("dejaron:"));
  const descubrieron = g.grupos.filter((x) => x.clave.startsWith("descubrieron:"));
  const sinClasificar = g.valentina.dejaron?.sin_clasificar ?? 0;
  const sinClasificarDescubrieron = g.valentina.descubrieron?.sin_clasificar ?? 0;
  const deHoy = g.mes !== g.ultimo_mes;

  async function bajar(gr: Grupo) {
    setBajando(gr.clave);
    setError(null);
    try {
      // Con el filtro, la lista es solo de los del grupo (como estaban en el mes del informe).
      await bajarLista(gr.clave, g.mes, g.filtro ? filtro : null);
    } catch {
      setError(`No se pudo bajar la lista de «${gr.nombre}». Probá de nuevo.`);
    } finally {
      setBajando(null);
    }
  }

  // Registrar una acción a un grupo: con el filtro, la lista es la del grupo con el filtro (como «Bajar lista»).
  const registrar = onRegistrar
    ? (gr: Grupo) => onRegistrar({ clave: gr.clave, nombre: g.filtro ? `${gr.nombre} (${g.filtro.texto})` : gr.nombre, clientes: gr.clientes },
                                 g.filtro ? filtro : null)
    : undefined;
  // Cómo se compone: los mismos parámetros que «Bajar lista» (con el filtro, el grupo con el filtro).
  const componer = onComponer
    ? (gr: Grupo) => onComponer({ clave: gr.clave, nombre: g.filtro ? `${gr.nombre} (${g.filtro.texto})` : gr.nombre, clientes: gr.clientes },
                                g.filtro ? filtro : null)
    : undefined;

  const acciones = { bajando, onBajar: bajar, onRegistrar: registrar, onComponer: componer };
  const notaChica = `text-sm leading-relaxed ${NOTA}`;

  return (
    <div className="space-y-7">
      <section aria-labelledby="grupos-titulo" className="space-y-3">
        <EncabezadoDeSeccion id="grupos-titulo" titulo="Grupos para accionar" derecha={<Estimacion />}
                             sub={`Con reglas simples. La venta en juego es una estimación. Un cliente puede estar en más de un grupo.${g.filtro ? ` Solo los del grupo (${g.filtro.texto}): las listas se bajan con el filtro.` : ""}${deHoy ? ` Los grupos de Valentina son los de hoy (su análisis de ${g.valentina.mes ? mesLargo(g.valentina.mes) : "este mes"}); «Bajaron la frecuencia», de ${mesLargo(g.mes)}.` : ""}`} />
        {/* Los grupos fijos (riesgo y frecuencia): una tarjeta cada uno, de a dos. */}
        <div className="grid gap-3 md:grid-cols-2">
          {fijos.map((gr) => <TarjetaDeGrupo key={gr.clave} gr={gr} {...acciones} />)}
        </div>
      </section>

      <GruposDeCategoria id="grupos-dejaron" titulo={t("clientesVip.tablero.grupos.dejaron")} grupos={dejaron} {...acciones}
                         nota={sinClasificar > 0 ? (
                           <p className={notaChica}>
                             Otros {numero(sinClasificar)} {sinClasificar === 1 ? "cliente tiene" : "clientes tienen"} en «dejó» algo que no es una categoría del archivo (una subcategoría, un producto): no arman grupo y se ven en la ficha de cada uno.
                           </p>
                         ) : undefined} />

      <GruposDeCategoria id="grupos-descubrieron" titulo={t("clientesVip.tablero.grupos.descubrieron")} grupos={descubrieron} {...acciones}
                         nota={sinClasificarDescubrieron > 0 ? (
                           <p className={notaChica}>
                             Otros {numero(sinClasificarDescubrieron)} {sinClasificarDescubrieron === 1 ? "cliente tiene" : "clientes tienen"} en «descubrió» algo que no es una categoría del archivo: no arman grupo.
                           </p>
                         ) : undefined} />

      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      <div className="space-y-3">
        {/* Cómo se arma cada lista y el grupo de control, a un clic (menos ruido): el link a Acciones queda a la vista. */}
        <Desplegable plano id="como-se-arman" titulo={t("clientesVip.tablero.grupos.comoSeArman")} abierto={verComo} onCambio={setVerComo}>
          <p className="max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            Cada lista trae el id de cliente, el grupo y la columna «control»: 1 para los que no reciben la acción (más o menos la mitad, por un sorteo fijo con su número), 0 para el resto.
            Cada acción nueva a un grupo lleva su propio sorteo, así los dos lados arrancan parejos y no arrastra el efecto de la anterior: después de registrar una, «Bajar lista» trae el sorteo de la próxima, y la lista de una acción ya registrada se baja desde «Acciones».
            Al mes siguiente se compara cuánto compraron unos y otros: así se sabe si la acción rindió. Queda anotado quién bajó cada lista.
          </p>
        </Desplegable>
        {/* Etapa 4: el resultado de cada acción ya está (antes, «Acá va»). */}
        <p className={notaChica}>
          {t("clientesVip.acciones.enGrupos")}{" "}
          <EnlaceVip a="acciones" className="font-medium text-[#0047BA] underline-offset-2 hover:underline dark:text-[#7AA2F7]">{t("clientesVip.acciones.verAcciones")}</EnlaceVip>
        </p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// El Detalle
// ---------------------------------------------------------------------------

export function TodasLasSucursales({ g }: { g: Gestion }) {
  const motivo = noSeFiltra(g, "sucursales");
  if (motivo) return <NoSeFiltra enLinea motivo={`${motivo} Sacá el filtro para verlas.`} />;
  const filas = [...g.sucursales].sort((a, b) => (a.diferencia ?? 0) - (b.diferencia ?? 0));
  const noVino = ausentesEnPalabras(g, "sucursal");
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className={`text-left text-xs ${NOTA}`}>
            <th className="py-2 font-normal">Sucursal</th>
            <th className="py-2 text-right font-normal">{mesCorto(g.mes)}</th>
            <th className="hidden py-2 text-right font-normal sm:table-cell">{mesCorto(g.anterior)}</th>
            <th className="py-2 text-right font-normal">Diferencia</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Variación</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Puntos</th>
            <th className="hidden py-2 text-right font-normal lg:table-cell">Clientes</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {filas.map((s) => (
            <tr key={s.valor}>
              <td className="py-2 pr-3 text-slate-800 dark:text-slate-200">{s.valor}</td>
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta)}</td>
              <td className="hidden whitespace-nowrap py-2 text-right tabular-nums text-slate-500 sm:table-cell">{plata(s.venta_antes)}</td>
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plataConSigno(s.diferencia)}</td>
              <td className="hidden py-2 text-right md:table-cell"><Cambio v={s.variacion} /></td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{s.puntos === null ? "—" : numero(s.puntos, 2)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 lg:table-cell">{numero(s.clientes)}</td>
            </tr>
          ))}
          {!filas.length && <tr><td colSpan={7} className="py-6 text-center text-slate-500">No hay sucursales cargadas para este mes.</td></tr>}
        </tbody>
      </table>
      {noVino && <p className={`mt-2 text-xs ${NOTA}`}>{noVino}</p>}
    </div>
  );
}

export function SucursalPrincipal({ g }: { g: Gestion }) {
  const total = g.sucursal_principal.reduce((s, x) => s + x.clientes, 0) || 1;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className={`text-left text-xs ${NOTA}`}>
            <th className="py-2 font-normal">Sucursal principal</th>
            <th className="py-2 text-right font-normal">Clientes</th>
            <th className="hidden py-2 text-right font-normal sm:table-cell">Parte</th>
            <th className="py-2 text-right font-normal">Venta 12 meses</th>
            <th className="hidden py-2 text-right font-normal md:table-cell">Bajando, en riesgo o perdidos</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {g.sucursal_principal.map((s) => (
            <tr key={s.sucursal ?? "—"}>
              <td className="py-2 pr-3 text-slate-800 dark:text-slate-200">{s.sucursal ?? "Sin dato"}</td>
              <td className="py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{numero(s.clientes)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 sm:table-cell">{numero((100 * s.clientes) / total, 1)}%</td>
              <td className="whitespace-nowrap py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(s.venta_12m)}</td>
              <td className="hidden py-2 text-right tabular-nums text-slate-500 md:table-cell">{numero(s.bajando)} ({numero((100 * s.bajando) / (s.clientes || 1), 0)}%)</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const NOMBRES_DEL_FILTRO: Record<string, string> = {
  como_se_lee: "Cómo se lee el filtro", quienes: "Quiénes entran", estado: "Un grupo por estado",
  sucursal: "Sucursal principal", canal: "Canal principal", quintil: "Quintil de gasto", tipo: "Tipo de cliente",
  esperada: "Venta esperada de un grupo", categorias: "Categorías con filtro", sexo_y_edad: "Sexo y edad",
};

export function Glosario({ g }: { g: Gestion }) {
  const d = g.definiciones;
  const pesoMinimo = d.peso_minimo ?? 0.005;
  const terminos: [string, string][] = [
    ["Clientes VIP", "Los 10.000 clientes con más venta del año anterior (sin cuentas atípicas). Se comparan los mismos clientes; si las cargas de cada año traen listas distintas, lo avisa la calidad de los datos."],
    ["Venta y margen", "Sin IVA, como vienen en el archivo. El margen en % es margen sobre venta."],
    ["Contra el año anterior", "El mismo mes del año anterior. Si los meses tienen distinta cantidad de días (un febrero bisiesto), se compara la venta por día."],
    ["Clientes activos", "Los VIP que compraron al menos una vez en el mes."],
    ["Compras por cliente y gasto por compra", "Compras (tickets) del mes sobre clientes activos, y venta sobre compras."],
    ["Descomposición (LMDI)", "Reparte la variación de la venta en clientes activos, compras por cliente y gasto por compra; los tres efectos suman exactamente la variación total. Para cada categoría, lo mismo con los clientes que la compraron, cuántas compras la incluyeron y cuánto se gastó en ella."],
    ["Puntos de la variación", "La diferencia de una sucursal, categoría o factor sobre la venta del año anterior × 100. Si las sucursales o las categorías suman la venta del mes, sus puntos suman la variación total en %; si no la suman (una que no vino en el archivo), la tarjeta lo avisa."],
    ["Parte de la variación", "La diferencia de una sucursal o categoría sobre la variación total (la medida de la especificación: «es el 145% de la caída»). Va en la ayuda de cada barra; no se muestra cuando la variación total es casi cero, porque ahí la cuenta explota."],
    ["No vino en el archivo", `Una categoría o sucursal que pesaba ${numero(100 * pesoMinimo, 1)}% o más de la venta VIP y este mes no tiene venta. No se cuenta como venta perdida: puede faltar en el archivo. Al revés, una categoría que pesa eso este mes y no vino en el archivo del mismo mes del año anterior no se cuenta como venta ganada (una sucursal nueva, sí).`],
    ["Margen: volumen, mezcla y margen de cada categoría", "Volumen: se vendió más o menos. Mezcla: se vendió más de las categorías que dejan más margen o de las que dejan menos. Margen de cada categoría: cada una dejó más o menos por peso vendido. Los tres suman la diferencia del margen."],
    ["Puntaje de riesgo (0 a 100)", d.riesgo],
    ["Probabilidad de abandono", "La estima el modelo de Valentina para cada cliente: qué tan probable es que deje de comprar en los próximos meses. No es lo mismo que el puntaje ni que el estado."],
    ["Venta expuesta", "Lo que el cliente compra por trimestre (el mayor de los últimos 3 meses y los 3 anteriores) × su probabilidad de abandono. Es una estimación."],
    ["Alto riesgo de abandono", `Probabilidad de abandono de ${Math.round(100 * d.riesgo_alto)}% o más.`],
    ["Bajaron la frecuencia", `Vienen ${d.menos_dias_por_mes} días o más por mes menos que hace un año, en promedio de los últimos ${d.meses_frecuencia} meses contra los mismos del año anterior. Necesita los ${2 * d.meses_frecuencia} meses cargados y un mes que ya terminó (el que está en curso trae menos días).`],
    ["Categoría dejada", "Según el último análisis de Valentina: la compraba seguido y hace 3 meses que no la compra. Cuenta solo si nombra una categoría del archivo (lo demás, como una subcategoría, se ve en la ficha). La venta en juego es lo que compraba de ella por trimestre (de sus 3 categorías principales de cada mes: es un piso)."],
    ["Categoría descubierta", "Según el último análisis de Valentina: la compra desde hace poco y antes no la compraba. Cuenta solo si nombra una categoría del archivo. La venta ganada es lo que compra de ella por trimestre (un piso)."],
    ["Grupo de control", "Más o menos la mitad de cada lista, que no recibe la acción: cada cliente cae siempre del mismo lado, por un sorteo fijo con su número (si la lista cambia, nadie cambia de lado). Sirve para medir si la acción rindió."],
    ["Estimación", "Lo que no es un dato del archivo sino un cálculo o un modelo (la proyección y el cierre del año, la venta expuesta, la venta en juego, el potencial)."],
  ];
  const delFiltro = d.filtro ? Object.entries(d.filtro) : [];
  return (
    <div className="space-y-5 text-sm">
      {delFiltro.length > 0 && (
        <div>
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">El filtro general (arriba de todo): sucursal principal, canal, estado, quintil de gasto y tipo</p>
          <dl className="mt-2 divide-y divide-slate-200 dark:divide-slate-700/80">
            {delFiltro.map(([k, x]) => (
              <div key={k} className="grid gap-1 py-2 sm:grid-cols-[13rem_1fr]">
                <dt className="font-medium text-slate-800 dark:text-slate-200">{NOMBRES_DEL_FILTRO[k] ?? k}</dt>
                <dd className="text-slate-600 dark:text-slate-300">{x}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <div>
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Estado del cliente (microsegmento): se mira en este orden y la primera regla que se cumple decide</p>
        <dl className="mt-2 divide-y divide-slate-200 dark:divide-slate-700/80">
          {d.segmentos.map((s) => (
            <div key={s.segmento} className="grid gap-1 py-2 sm:grid-cols-[9rem_1fr]">
              <dt className="font-medium text-slate-800 dark:text-slate-200">{s.segmento}</dt>
              <dd className="text-slate-600 dark:text-slate-300">{s.regla}</dd>
            </div>
          ))}
        </dl>
      </div>
      <dl className="divide-y divide-slate-200 dark:divide-slate-700/80">
        {terminos.map(([t, x]) => (
          <div key={t} className="grid gap-1 py-2 sm:grid-cols-[13rem_1fr]">
            <dt className="font-medium text-slate-800 dark:text-slate-200">{t}</dt>
            <dd className="text-slate-600 dark:text-slate-300">{x}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Dónde se recuerda, en este navegador, que la banda de calidad quedó minimizada (con la firma de sus avisos). */
const BANDA_PLEGADA = "clientes-vip:banda-de-calidad-plegada";
// Si el navegador no deja guardar (modo privado, almacenamiento bloqueado), se recuerda mientras la página está abierta.
let bandaEnMemoria: string | null = null;
const oyentesDeLaBanda = new Set<() => void>();
function suscribirBanda(avisar: () => void) {
  oyentesDeLaBanda.add(avisar);
  return () => { oyentesDeLaBanda.delete(avisar); };
}
function leerBanda(): string | null {
  try { return localStorage.getItem(BANDA_PLEGADA); } catch { return bandaEnMemoria; }
}
function guardarBanda(firma: string | null) {
  bandaEnMemoria = firma;
  try {
    if (firma) localStorage.setItem(BANDA_PLEGADA, firma);
    else localStorage.removeItem(BANDA_PLEGADA);
  } catch { /* sin almacenamiento: queda en memoria */ }
  oyentesDeLaBanda.forEach((avisar) => avisar());
}

/** La banda de arriba (siempre a la vista): hasta cuándo hay datos y si algo vino mal. */
/** `onVer`: lleva al panel, en Datos; sin él (ya se está en Datos, o no llegó el tablero), no va el botón. */
export function BandaDeCalidad({ g, onVer }: { g: Gestion; onVer?: () => void }) {
  const avisos = g.calidad.avisos;
  const carga = g.calidad.ultima_carga;
  const fecha = carga?.fecha ? new Date(carga.fecha).toLocaleDateString("es-UY", { day: "numeric", month: "numeric", year: "numeric" }) : null;
  const hay = avisos.length > 0;
  // Minimizar la banda (Ivan, 21/12/2026). Se recuerda en este navegador con la firma de los avisos: si cambian, se
  // abre sola. Si el navegador no deja guardar, se pliega igual mientras se mira la página.
  const guardada = useSyncExternalStore(suscribirBanda, leerBanda, () => null);
  const plegada = bandaPlegada(guardada, g.mes, avisos);
  const plegar = (si: boolean) => guardarBanda(si ? firmaDeAvisos(g.mes, avisos) : null);
  const { t } = useTranslation();
  const [ver, setVer] = useState(false);
  // Ivan (28/12/2026): «ocultame las alertas por completo si te pongo ocultar». Oculta, no está (vuelve sola si los
  // avisos cambian); sin avisos, tampoco (lo de la calidad sigue en el Detalle).
  if (!hay || plegada) return null;
  // Compacta (28/12/2026, tercera vuelta): una línea con el conteo y dos botones; «Ver» abre el detalle (con animación)
  // y «Ocultar» la saca del todo.
  return (
    <div role="status" className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-sm shadow-card dark:border-amber-700/70 dark:bg-amber-950/40">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p className="flex min-w-0 items-center gap-2 text-slate-800 dark:text-slate-100">
          <TriangleAlert size={16} aria-hidden className="shrink-0 text-amber-600 dark:text-amber-400" />
          <span className="min-w-0">
            <strong className="font-semibold">Calidad de los datos: {avisos.length} {avisos.length === 1 ? "aviso" : "avisos"}</strong>
            <span className="text-slate-600 dark:text-slate-300">
              {" "}· datos hasta {mesLargo(g.ultimo_mes)}
              {fecha ? ` · última carga ${fecha}` : ""}
              {noSeFiltra(g, "calidad") ? " · del archivo entero (no cambia con el filtro)" : ""}
            </span>
          </span>
        </p>
        <span className="flex items-center gap-1">
          <button type="button" onClick={() => setVer(!ver)} aria-expanded={ver} aria-controls="vip-avisos-de-calidad"
                  className="inline-flex min-h-[44px] items-center gap-1 rounded-md px-2 text-sm font-medium text-slate-800 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:text-slate-100 dark:hover:bg-amber-900/40 md:min-h-[32px]">
            {ver ? t("clientesVip.tablero.calidad.cerrar") : t("clientesVip.tablero.calidad.ver")}
            <ChevronDown size={14} aria-hidden className={`transition-transform duration-200 motion-reduce:transition-none ${ver ? "rotate-180" : ""}`} />
          </button>
          <button type="button" onClick={() => plegar(true)}
            className="inline-flex min-h-[44px] items-center gap-1 rounded-md px-2 text-sm font-medium text-slate-800 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:text-slate-100 dark:hover:bg-amber-900/40 md:min-h-[32px]">
            <X size={14} aria-hidden /> Ocultar
          </button>
        </span>
      </div>
      <Animado abierto={ver} id="vip-avisos-de-calidad">
        <ul className="mt-1 space-y-1 pb-1 pl-6 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {avisos.slice(0, 3).map((a, i) => <li key={i} className="list-disc">{a.texto}</li>)}
          {avisos.length > 3 && <li className="list-none text-slate-600 dark:text-slate-400">y {avisos.length - 3} más en el panel.</li>}
        </ul>
        {onVer && <button type="button" onClick={onVer} className="mb-1 ml-6 min-h-[44px] text-sm font-medium text-slate-800 underline underline-offset-2 dark:text-slate-100 md:min-h-[32px]">Ver el panel</button>}
      </Animado>
    </div>
  );
}

export function PanelDeCalidad({ g, informe }: { g: Gestion; informe: { mes: string; analisis: string } | null }) {
  const noSe = informe ? seccionDelInforme(informe.analisis, "Lo que no sé todavía") : null;
  const carga = g.calidad.ultima_carga;
  const controles = g.calidad.controles ?? [];
  const { t } = useTranslation();
  // El sexo y la edad se cargan aparte: lo que trae el perfil del mes (ya pedido al entrar), si no hay filtro (con el
  // filtro es del grupo, y la cobertura es del archivo entero).
  const { perfil, hay } = useVip();
  const pp = !hay ? perfil?.datos?.perfil : null;
  const persona = pp ? { sexo: esAcaVa(pp.sexo) ? null : pp.sexo, edad: esAcaVa(pp.edad) ? null : pp.edad } : null;
  return (
    <div className="space-y-5 text-sm">
      {noSeFiltra(g, "calidad") && <NoSeFiltra enLinea motivo={noSeFiltra(g, "calidad")!} />}
      <div>
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Avisos de {mesLargo(g.mes)}</p>
        {g.calidad.avisos.length ? (
          <ul className="mt-2 space-y-1.5">
            {g.calidad.avisos.map((a, i) => (
              <li key={i} className="flex gap-2 text-slate-700 dark:text-slate-300">
                <TriangleAlert size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" /> <span>{a.texto}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 flex items-center gap-2 text-slate-600 dark:text-slate-300"><CheckCircle2 size={14} className="text-emerald-600 dark:text-emerald-400" /> Nada raro: están las categorías y sucursales de siempre, el mes vino entero, ningún campo vino vacío y no hay saltos.</p>
        )}
      </div>
      <div>
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Cobertura de cada dato en {mesLargo(g.mes)}: cuántos clientes lo traen</p>
        {/* Un medidor por dato: el nombre, la barra y el número. El sexo y la fecha de nacimiento no vienen en el archivo
            del mes: se cargan aparte («Sexo y edad») y, si esa carga está, se dice cuántos clientes lo tienen y de dónde
            sale; si no, que se cargan aparte (antes decía «no viene en el archivo», como si no hubiera forma). */}
        <ul className="mt-2 divide-y divide-slate-200 dark:divide-slate-700/80">
          {g.calidad.cobertura.map((c) => {
            const x = coberturaDelDato(c, persona);
            return (
              <li key={c.campo} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_auto]">
                <span className="text-slate-800 dark:text-slate-200">{c.campo}</span>
                {x.tipo === "numero" ? (
                  <>
                    <Medidor className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto" pct={x.pct} m={x.pct >= 95 ? "verde" : x.pct >= 60 ? "ambar" : "rojo"}
                             etiqueta={`${c.campo}: ${x.pct}%`} />
                    <span className="text-right tabular-nums text-slate-700 dark:text-slate-300">
                      {numero(x.conDato)} de {numero(x.total)} ({x.pct}%)
                      {x.aparte && <span className={`block text-xs ${NOTA}`}>{t("clientesVip.tablero.cobertura.deLaCarga")}</span>}
                    </span>
                  </>
                ) : (
                  <span className={`text-right sm:col-span-2 ${NOTA}`}>
                    {x.tipo === "nota" ? x.texto : x.tipo === "aparte" ? t("clientesVip.tablero.cobertura.aparte") : "no viene en el archivo"}
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      </div>
      {controles.length > 0 && (
        <div>
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Controles del mes: lo que hicieron los clientes (no es un dato que falte)</p>
          <table className="mt-2 w-full text-sm">
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {controles.map((c) => (
                <tr key={c.control}>
                  <td className="py-1.5 pr-3 text-slate-700 dark:text-slate-300">{c.control}</td>
                  <td className="py-1.5 text-right tabular-nums text-slate-500">{numero(c.clientes)} de {numero(c.de)} ({c.de ? numero((100 * c.clientes) / c.de, 0) : 0}%)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className={`text-xs leading-relaxed ${NOTA}`}>
        <AcaVaEnLinea />las cuentas excluidas (las atípicas) y las diferencias contra Power BI: faltan la lista de cuentas excluidas y el total de Power BI (inteligencia comercial).
        {g.eventos && !g.eventos.venta_por_dia && " Y la venta por día de este mes: la carga la guarda desde el 21/12/2026; hay que volver a cargar el archivo del mes."}
      </p>
      <p className={`text-xs ${NOTA}`}>
        {carga ? `Última carga: ${carga.archivo}${carga.fecha ? `, el ${new Date(carga.fecha).toLocaleDateString("es-UY")}` : ""}. ` : ""}
        Datos de {mesLargo(g.primer_mes)} a {mesLargo(g.ultimo_mes)}.
      </p>
      {noSe && (
        <div className="rounded-xl bg-slate-50 p-3 text-slate-700 dark:bg-slate-800/60 dark:text-slate-300 [&_li]:my-0.5 [&_p]:my-1 [&_ul]:list-disc [&_ul]:pl-5">
          <p className={`mb-1 text-xs ${NOTA}`}>Lo que Valentina dice que todavía no sabe ({mesLargo(informe!.mes)}):</p>
          <ReactMarkdown>{noSe}</ReactMarkdown>
        </div>
      )}
    </div>
  );
}
