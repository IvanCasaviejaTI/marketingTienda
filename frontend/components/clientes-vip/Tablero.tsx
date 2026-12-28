"use client";
// Las piezas del tablero de Clientes VIP (28/12/2026, tercera vuelta). Ivan: «no todo tiene que ser listas y palabras,
// las cosas en tarjetas con números y algunos colores están buenas para distinguir. Basate en la estética de Looker
// Studio», y: «no se ven las divisiones de las diferentes secciones; ese es el contraste que debería lograr con los
// colores y el diseño». Lo que va acá lo usan todas las herramientas:
//
//  - Indicador: la tarjeta de un número (etiqueta chica, número grande, chip de variación, un renglón de contexto, la
//    rayita de color arriba y, si el dato mensual ya está en pantalla, su minigráfico).
//  - Chip: el estado o el tipo de algo, con su color (lib/clientes-vip/tablero.ts: un solo lugar, siempre con el mismo
//    significado) y su palabra. El color nunca va solo.
//  - Animado: lo que se abre y se cierra lo hace con una animación de alto y opacidad de 200 ms (grid-template-rows de
//    0fr a 1fr, en globals.css), sin saltos del resto de la página y sin animación si la persona pidió menos
//    movimiento. Cerrado, lo de adentro no recibe el foco ni lo lee el lector de pantalla (visibility: hidden).
//  - EncabezadoDeSeccion: el título de una sección con la rayita del color de su familia y aire arriba, para que se vea
//    dónde termina una y empieza la otra.
//  - BarraPartida, Medidor y FilaDeBarra: los gráficos chicos (divs y SVG propios, sin librerías).
//
// Las reglas de dataviz: el color va en las marcas (la rayita, el punto, la barra), nunca en el texto de los números
// (va en tinta); las marcas son finas, con la punta redondeada y 2 px de separación entre partes; cada valor está
// también escrito (el gráfico no es la única forma de leerlo) y dice su valor al pasar el mouse o con el foco.
import { useId, useState, type CSSProperties, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ChevronDown, Info } from "lucide-react";
import {
  chipDeVariacion, lineaDelMinigrafico, matizDelEstado, variablesDelMatiz, type EscalaDivergente, type Matiz,
} from "@/lib/clientes-vip/tablero";

/** La tarjeta del tablero: blanca, con borde definido y sombra leve, para que se despegue del fondo gris de la sección
 *  (el mismo aspecto que CAJA, de Piezas.tsx). */
export const TARJETA = "rounded-xl border border-slate-300/90 bg-white shadow-card dark:border-slate-700 dark:bg-slate-900";
export const TINTA = "text-slate-900 dark:text-slate-50";
export const TEXTO_2 = "text-slate-600 dark:text-slate-300";
export const NOTA = "text-slate-500 dark:text-slate-400";
const FOCO = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:focus-visible:ring-[#5ea2ee]";

/** Lo que lleva el elemento que toma un matiz: la marca (globals.css elige claro u oscuro) y sus colores. Adentro, las
 *  clases usan var(--m-fondo), var(--m-texto), var(--m-borde) y var(--m-marca). */
export function matiz(m: Matiz): { "data-vip-matiz": ""; style: CSSProperties } {
  return { "data-vip-matiz": "", style: variablesDelMatiz(m) as CSSProperties };
}

// ---------------------------------------------------------------------------
// Abrir y cerrar con animación
// ---------------------------------------------------------------------------

/** Lo de adentro se abre y se cierra con una animación de alto y opacidad (≈200 ms). Lo de adentro se dibuja recién la
 *  primera vez que se abre (lo que pide datos al montarse no los pide antes) y queda: al volver a abrir no se pide de
 *  nuevo. Cerrado, no se ve, no recibe el foco y no lo lee el lector de pantalla. Cuando termina de abrirse deja de
 *  recortar (`data-asentado`): un globo de ayuda de adentro puede salirse de la caja. */
export function Animado({ abierto, children, id, className = "" }: {
  abierto: boolean; children: ReactNode; id?: string; className?: string
}) {
  // Se guarda durante el render (el patrón de React para lo que sale de una prop): sin efectos.
  const [visto, setVisto] = useState(abierto);
  if (abierto && !visto) setVisto(true);
  const [estado, setEstado] = useState({ abierto, asentado: abierto });
  if (estado.abierto !== abierto) setEstado({ abierto, asentado: false });
  return (
    <div id={id} className={`vip-plegado ${className}`} data-abierto={abierto} data-asentado={abierto && estado.asentado}
         onTransitionEnd={(e) => {
           if (e.target === e.currentTarget && e.propertyName === "grid-template-rows" && abierto) setEstado({ abierto, asentado: true });
         }}>
      <div className="vip-plegado-adentro">{visto && children}</div>
    </div>
  );
}

/** El botón «Ver los N» / «Ver menos» de una lista que sigue: con la flecha que gira y aria-expanded. */
export function VerMas({ abierto, onCambio, abrir, cerrar, controla, className = "" }: {
  abierto: boolean; onCambio: (abierto: boolean) => void; abrir: string; cerrar: string; controla?: string; className?: string
}) {
  return (
    <button type="button" onClick={() => onCambio(!abierto)} aria-expanded={abierto} aria-controls={controla}
            className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px] ${FOCO} ${className}`}>
      {abierto ? cerrar : abrir}
      <ChevronDown size={15} aria-hidden className={`shrink-0 transition-transform duration-200 motion-reduce:transition-none ${abierto ? "rotate-180" : ""}`} />
    </button>
  );
}

// ---------------------------------------------------------------------------
// Chips
// ---------------------------------------------------------------------------

/** Un chip con color: el estado de un cliente, el tipo de una oferta, un nivel. Lleva siempre su palabra (y el punto
 *  del color, que es la marca): el color no dice nada solo. */
export function Chip({ m, children, punto = true, titulo, className = "" }: {
  m: Matiz; children: ReactNode; punto?: boolean; titulo?: string; className?: string
}) {
  return (
    <span {...matiz(m)} title={titulo}
          className={`inline-flex max-w-full items-center gap-1.5 whitespace-nowrap rounded-full border border-[color:var(--m-borde)] bg-[color:var(--m-fondo)] px-2 py-0.5 text-xs font-medium text-[color:var(--m-texto)] ${className}`}>
      {punto && <span aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-[color:var(--m-marca)]" />}
      <span className="truncate">{children}</span>
    </span>
  );
}

/** El chip de una variación: ▲ verde si sube y ▼ rojo si baja, con el signo y el número escritos (no depende del
 *  color), y contra qué se compara al lado. Sin dato, lo dice. */
export function ChipDeVariacion({ v, contra, puntos = false, alReves = false, sinDato = "sin dato" }: {
  v: number | null | undefined; contra?: string; puntos?: boolean; alReves?: boolean; sinDato?: string
}) {
  const c = chipDeVariacion(v, { puntos, alReves });
  if (!c) return <span className={`text-xs ${NOTA}`}>{sinDato}{contra ? ` ${contra}` : ""}</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
      <span {...matiz(c.matiz)}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded-md bg-[color:var(--m-fondo)] px-1.5 py-0.5 text-xs font-semibold tabular-nums text-[color:var(--m-texto)]">
        <span aria-hidden className="text-[0.7em]">{c.flecha}</span>{c.texto}
      </span>
      {contra && <span className={`text-xs ${NOTA}`}>{contra}</span>}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Ayuda (ⓘ): lo que explica una tarjeta, a un clic
// ---------------------------------------------------------------------------

/** El botón ⓘ: abre y cierra el texto que lo explica (que va en `AyudaTexto`, con el mismo `id`). */
export function BotonDeAyuda({ abierto, onCambio, controla, etiqueta }: {
  abierto: boolean; onCambio: (abierto: boolean) => void; controla: string; etiqueta: string
}) {
  return (
    <button type="button" onClick={() => onCambio(!abierto)} aria-expanded={abierto} aria-controls={controla} aria-label={etiqueta} title={etiqueta}
            className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200 md:h-7 md:w-7 ${FOCO} ${abierto ? "bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200" : ""}`}>
      <Info size={15} aria-hidden />
    </button>
  );
}

// ---------------------------------------------------------------------------
// El encabezado de una sección
// ---------------------------------------------------------------------------

/** El título de una sección: la rayita del color de su familia (var(--vip-acento), que pone la herramienta), el título
 *  con peso y, si hay, lo que explica detrás de ⓘ y algo a la derecha (un rótulo, un selector). */
export function EncabezadoDeSeccion({ titulo, sub, derecha, id, nivel = 2, etiquetaDeAyuda, className = "" }: {
  titulo: ReactNode; sub?: ReactNode; derecha?: ReactNode; id?: string; nivel?: 2 | 3
  /** Lo que dice el botón ⓘ (sin esto, «Qué muestra y cómo se calcula», en el idioma de la pantalla). */
  etiquetaDeAyuda?: string; className?: string
}) {
  const { t } = useTranslation();
  const [ver, setVer] = useState(false);
  const idAyuda = useId();
  const H = nivel === 2 ? "h2" : "h3";
  return (
    <div className={`min-w-0 ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <div className="flex min-w-0 items-center gap-2.5">
          <span aria-hidden className="h-5 w-1 shrink-0 rounded-full bg-[color:var(--vip-acento,#64748b)]" />
          <H id={id} className={`min-w-0 text-base font-semibold leading-tight ${TINTA}`}>{titulo}</H>
          {sub && <BotonDeAyuda abierto={ver} onCambio={setVer} controla={idAyuda} etiqueta={etiquetaDeAyuda ?? t("clientesVip.pagina.queMuestra")} />}
        </div>
        {derecha}
      </div>
      {sub && (
        <Animado abierto={ver} id={idAyuda}>
          <div className={`max-w-4xl pl-3.5 pt-1.5 text-sm leading-relaxed ${TEXTO_2}`}>{sub}</div>
        </Animado>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// El minigráfico de un indicador
// ---------------------------------------------------------------------------

/** La línea chica de un indicador: los meses que ya están en pantalla, en el color del acento de la tarjeta, con el
 *  último punto marcado. El número va escrito al lado (el minigráfico muestra la forma); cada mes dice su valor al
 *  pasar el mouse y el lector de pantalla lee de cuánto a cuánto fue. */
export function Minigrafico({ valores, nombres, textos, etiqueta, ancho = 96, alto = 30 }: {
  valores: number[]
  /** El nombre de cada punto («mar 26») y su valor ya escrito («$ 175 M»). */
  nombres: string[]; textos: string[]
  etiqueta: string; ancho?: number; alto?: number
}) {
  const l = lineaDelMinigrafico(valores, ancho, alto);
  if (!l) return null;
  const paso = ancho / valores.length;
  return (
    <svg width={ancho} height={alto} viewBox={`0 0 ${ancho} ${alto}`} role="img" className="shrink-0 overflow-visible"
         aria-label={`${etiqueta}: de ${textos[0]} (${nombres[0]}) a ${textos[textos.length - 1]} (${nombres[nombres.length - 1]})`}>
      <path d={l.area} className="fill-[color:var(--acento)] opacity-10" />
      <path d={l.trazo} fill="none" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className="stroke-[color:var(--acento)]" />
      <circle cx={l.ultimo.x} cy={l.ultimo.y} r={3.5} strokeWidth={2} className="fill-[color:var(--acento)] stroke-white dark:stroke-slate-900" />
      {valores.map((_, i) => (
        <rect key={i} x={i * paso} y={0} width={paso} height={alto} fill="transparent">
          <title>{`${nombres[i]}: ${textos[i]}`}</title>
        </rect>
      ))}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// El indicador
// ---------------------------------------------------------------------------

/** El acento de una tarjeta: un matiz con sentido (riesgo en rojo, crecimiento en verde…) o el color de la familia de
 *  la herramienta (`tono`). */
export type Acento = Matiz | "tono";

/** Las variables del acento: --acento es la marca del matiz o el tono de la familia. */
function acentoDe(a: Acento): { "data-vip-matiz"?: ""; style: CSSProperties } {
  if (a === "tono") return { style: { "--acento": "var(--vip-acento, #64748b)" } as CSSProperties };
  const m = matiz(a);
  return { ...m, style: { ...m.style, "--acento": "var(--m-marca)" } as CSSProperties };
}

/** La tarjeta de un número: la etiqueta chica arriba, el número grande, el chip de la variación, un renglón de contexto
 *  (entero al pasar el mouse) y la rayita del acento arriba. `serie`: su minigráfico. `compacto`: para grillas de
 *  muchas. Con `onClick` es un botón (los estados de Clientes filtran la lista): `activo` lo marca. */
export function Indicador({ etiqueta, valor, variacion, contexto, acento = "tono", serie, compacto = false, derecha, onClick, activo, ayuda, children, className = "" }: {
  etiqueta: ReactNode; valor: ReactNode
  /** El chip de la variación (ChipDeVariacion), o lo que vaya en su lugar. */
  variacion?: ReactNode
  contexto?: string | null
  acento?: Acento
  serie?: ReactNode; compacto?: boolean
  /** A la derecha de la etiqueta (el rótulo «Estimación»). */
  derecha?: ReactNode
  onClick?: () => void; activo?: boolean
  /** Lo que se lee al pasar el mouse por la tarjeta. */
  ayuda?: string
  children?: ReactNode; className?: string
}) {
  const cuerpo = (
    <>
      <span aria-hidden className="absolute inset-x-0 top-0 h-1 bg-[color:var(--acento)]" />
      <span className="flex items-start justify-between gap-2">
        <span className={`min-w-0 text-sm font-medium leading-snug ${TEXTO_2}`}>{etiqueta}</span>
        {derecha}
      </span>
      <span className={`flex items-end justify-between gap-3 ${compacto ? "mt-1" : "mt-2"}`}>
        <span className={`min-w-0 font-semibold leading-none tracking-tight ${compacto ? "text-xl" : "text-2xl sm:text-[1.75rem]"} ${TINTA}`}>{valor}</span>
        {serie}
      </span>
      {variacion && <span className={`block ${compacto ? "mt-1.5" : "mt-2.5"}`}>{variacion}</span>}
      {contexto && <span title={contexto} className={`${compacto ? "mt-1" : "mt-1.5"} line-clamp-1 text-xs leading-snug ${NOTA}`}>{contexto}</span>}
      {children}
    </>
  );
  const clases = `${TARJETA} relative flex min-w-0 flex-col overflow-hidden text-left ${compacto ? "px-3.5 pb-3 pt-4" : "px-4 pb-4 pt-5"} ${className}`;
  if (onClick) {
    return (
      <button type="button" onClick={onClick} aria-pressed={activo} title={ayuda} {...acentoDe(acento)}
              className={`${clases} transition-shadow hover:shadow-card-hover motion-reduce:transition-none ${FOCO} ${activo ? "ring-2 ring-[color:var(--acento)]" : ""}`}>
        {cuerpo}
      </button>
    );
  }
  return <div title={ayuda} {...acentoDe(acento)} className={clases}>{cuerpo}</div>;
}

/** Un número chico con su etiqueta y el punto de su color (los dos o tres números clave de una tarjeta de pregunta). */
export function MiniIndicador({ etiqueta, valor, m }: { etiqueta: string; valor: string; m: Matiz }) {
  return (
    <span {...matiz(m)} className="flex min-w-0 flex-col rounded-lg border border-[color:var(--m-borde)] bg-[color:var(--m-fondo)] px-2.5 py-2">
      <span className={`text-lg font-semibold leading-none tabular-nums ${TINTA}`}>{valor}</span>
      <span className="mt-1.5 flex items-center gap-1.5 text-[0.8rem] leading-tight text-[color:var(--m-texto)]">
        <span aria-hidden className="h-1.5 w-1.5 shrink-0 rounded-full bg-[color:var(--m-marca)]" />
        <span className="min-w-0">{etiqueta}</span>
      </span>
    </span>
  );
}

// ---------------------------------------------------------------------------
// Gráficos chicos
// ---------------------------------------------------------------------------

/** Un medidor: cuánto de 100, con el color de su matiz sobre un riel del mismo matiz más claro. */
export function Medidor({ pct, m, etiqueta, className = "" }: { pct: number; m: Matiz; etiqueta: string; className?: string }) {
  const v = Math.max(0, Math.min(100, pct));
  return (
    <span {...matiz(m)} role="img" aria-label={etiqueta} title={etiqueta}
          className={`block h-1.5 overflow-hidden rounded-full bg-[color:var(--m-borde)] ${className}`}>
      <span className="block h-full rounded-full bg-[color:var(--m-marca)]" style={{ width: `${v}%` }} />
    </span>
  );
}

export type ParteDeLaBarra = { clave: string; nombre: string; valor: number; texto: string }

/** Los colores de las partes de una barra partida: identidad, en el orden fijo de la paleta de dataviz (azul, naranja,
 *  aqua y amarillo, validados juntos contra la tarjeta en claro y en oscuro; nunca se saltea ni se repite uno). El
 *  número de adentro va en blanco, salvo sobre el amarillo. Más de cuatro partes no entran: la quinta en adelante va en
 *  gris («lo demás»). */
export const COLORES_DE_LAS_PARTES: readonly { fondo: string; tinta: string }[] = [
  { fondo: "bg-[#2a78d6] dark:bg-[#3987e5]", tinta: "text-white" },
  { fondo: "bg-[#eb6834] dark:bg-[#d95926]", tinta: "text-white" },
  { fondo: "bg-[#1baf7a] dark:bg-[#199e70]", tinta: "text-white" },
  { fondo: "bg-[#eda100] dark:bg-[#c98500]", tinta: "text-slate-950" },
];
const LO_DEMAS = { fondo: "bg-slate-400 dark:bg-slate-500", tinta: "text-white" };

/** Un todo partido en pocas partes (el canal, el sexo): una barra alta con 2 px entre partes, la parte de cada una
 *  escrita adentro si entra, y abajo la leyenda con el nombre, la parte y el número de cada una (nada queda solo en el
 *  color ni solo en el gráfico). */
export function BarraPartida({ partes, etiqueta }: { partes: ParteDeLaBarra[]; etiqueta: string }) {
  const total = partes.reduce((s, p) => s + Math.max(0, p.valor), 0);
  if (!(total > 0)) return null;
  const pct = (p: ParteDeLaBarra) => (100 * Math.max(0, p.valor)) / total;
  const color = (i: number) => COLORES_DE_LAS_PARTES[i] ?? LO_DEMAS;
  return (
    <div>
      <div role="img" aria-label={`${etiqueta}: ${partes.map((p) => `${p.nombre} ${Math.round(pct(p))}%`).join(", ")}`} className="flex h-7 gap-0.5">
        {partes.map((p, i) => p.valor > 0 && (
          <span key={p.clave} title={`${p.nombre}: ${p.texto}`}
                className={`flex min-w-[3px] items-center rounded-[4px] ${color(i).fondo}`} style={{ flexGrow: p.valor, flexBasis: 0 }}>
            {pct(p) >= 12 && <span className={`px-2 text-xs font-semibold tabular-nums ${color(i).tinta}`}>{Math.round(pct(p))}%</span>}
          </span>
        ))}
      </div>
      <ul className="mt-3 space-y-2">
        {partes.map((p, i) => (
          <li key={p.clave} className="flex items-baseline justify-between gap-3 text-sm">
            <span className={`flex min-w-0 items-center gap-2 ${TEXTO_2}`}>
              <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[3px] ${color(i).fondo}`} />
              <span className="min-w-0 break-words">{p.nombre}</span>
            </span>
            <span className={`shrink-0 whitespace-nowrap tabular-nums ${TINTA}`}>{p.texto}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const SUMA = "bg-[#2a78d6] dark:bg-[#3987e5]";
const RESTA = "bg-[#e34948] dark:bg-[#e66767]";
const NEUTRA = "bg-slate-400 dark:bg-slate-500";

/** La barra de una fila en un eje con el cero común: roja hacia la izquierda si resta, azul hacia la derecha si suma
 *  (gris para lo que no es una categoría), con la punta redondeada y apoyada en el cero. `fina`: la de una
 *  subcategoría. */
export function BarraDesdeElCero({ valor, escala, neutra = false, fina = false }: {
  valor: number; escala: EscalaDivergente; neutra?: boolean; fina?: boolean
}) {
  const b = escala.barra(valor);
  const color = neutra ? NEUTRA : b.negativa ? RESTA : SUMA;
  return (
    <span aria-hidden className={`relative block w-full ${fina ? "h-2" : "h-3.5"}`}>
      <span className={`absolute inset-y-0 ${b.negativa ? "rounded-l-[4px]" : "rounded-r-[4px]"} ${color}`}
            style={{ left: `${b.inicio}%`, width: `${b.ancho}%` }} />
    </span>
  );
}

/** El estado de un cliente («Creciendo», «En riesgo»…), con su color: el mismo en toda la sección. */
export function ChipDeEstado({ estado, texto, titulo }: { estado: string; texto?: string; titulo?: string }) {
  return <Chip m={matizDelEstado(estado)} titulo={titulo}>{texto ?? estado}</Chip>;
}
