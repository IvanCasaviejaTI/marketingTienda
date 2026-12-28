"use client";
// La etapa 2 del informe de Clientes VIP (Emilia y Carolina, Fidelidad de Clientes, 21/12/2026): los productos y
// las subcategorías. Qué categoría, subcategoría y artículo sumó o restó; clientes, visitas y gasto por categoría;
// los artículos nuevos y dejados; lo que casi todos los VIP compran todos los meses; el tipo de cliente por lo que
// compra; las categorías que dejaron y descubrieron; y en «Dónde compran», bajar a subcategoría y a producto.
//
// Lo arma un trabajo aparte en el servidor después de cada carga (unos minutos) y la pantalla lo pide ya armado
// (backend/app/services/vip_resumenes/). Mientras se arma, lo dice. Cada bloque dice de dónde sale cada número
// («Mismos clientes», «Todos los VIP del archivo», «Compras (tickets), no clientes») y lo estimado lleva la
// etiqueta «Estimación». Sin promociones (Emilia, 21/12/2026). Lo puro y probado: lib/clientes-vip/explicacion.ts.
import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { ChevronDown, ChevronRight, Loader2, RefreshCw, TriangleAlert } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import {
  avisoDelMes, calculadoEl, cascadaPorCategoria, cascadaPorSubcategoria, categoriaPorNombre, contraElegida, contraEnPalabras,
  disponible, errorDeLaExplicacion, esInforme, filas, fraseDeLaExplicacion, fraseDeLosEfectos, hayQueEsperar, motivo,
  noVinoEnPalabras, nombreDeCategoria, nombreDeSubcategoria, pieDeLosArticulos, resumenDeLaAlerta, textoDeLaParte, textoPorDia,
  type Articulos, type Comparacion, type Contra, type DondeProductos, type EstadoDeLaExplicacion,
  type Explicacion, type ExplicacionEnCamino,
} from "@/lib/clientes-vip/explicacion";
import { escalaDivergente, filasDelAporte, textosDelAporte, type EscalaDivergente, type FilaDeAporte } from "@/lib/clientes-vip/tablero";
import { plataConSigno, porcentaje, puntos } from "@/lib/clientes-vip/gestion";
import { claveDelFiltro, type Filtro } from "@/lib/clientes-vip/filtro";
import { mesCorto, mesLargo, numero, plata } from "@/lib/clientes-vip/tipos";
import { AcaVaEnLinea, BarrasDeVariacion, Estimacion, Tarjeta, TarjetaPlegada } from "./Gestion";
import { Animado, BarraDesdeElCero, ChipDeVariacion, Indicador } from "./Tablero";
import { useT } from "./Etapa5Comun";

const NOTA = "text-slate-500 dark:text-slate-400";
const SUMA = "bg-[#2a78d6] dark:bg-[#3987e5]";
const RESTA = "bg-[#e34948] dark:bg-[#e66767]";
const MEDIO = "bg-slate-400 dark:bg-slate-500";
const ESPERA_MS = 20_000;

// ---------------------------------------------------------------------------
// Pedirla al servidor (y esperar mientras se arma)
// ---------------------------------------------------------------------------

export type VistaDeLaExplicacion = {
  mes: string | null
  informe: Explicacion | null
  enCamino: ExplicacionEnCamino | null
  estado: EstadoDeLaExplicacion | null
  error: string | null
  cargando: boolean
  recargar: () => void
  /** Mientras llega la del filtro nuevo (etapa 3), se sigue viendo la de antes del mismo mes: `viejo` dice que lo
   *  que se ve es de otro filtro (la página la pone más tenue). */
  viejo: boolean
  /** Contra qué se compara en TODOS los bloques de la etapa 2 (el selector de «¿Qué lo explica?»). */
  contra: Contra
  elegirContra: (c: Contra) => void
}

/** La etapa 2 del mes `mes`. Si todavía se arma, mira el estado cada 20 segundos y la vuelve a pedir cuando está. Si
 *  no se pudo traer por algo que pasa solo (la API de antes durante un despliegue, una caída), vuelve a probar. Con
 *  el filtro general (etapa 3), la del grupo: cada respuesta queda con el pedido (mes y filtro) que contesta.
 *
 *  `activo` (las herramientas, 22/12/2026): la llama el proveedor de Clientes VIP y se pide recién cuando está abierta
 *  una herramienta que la usa. Mientras no, no pide ni espera, pero lo que llegó queda: al volver, si el pedido es el
 *  mismo (mes, filtro y vuelta), no se pide de nuevo. */
export function useExplicacion(mes: string | null, version: number, filtro: Filtro | null = null, activo = true): VistaDeLaExplicacion {
  const claveFiltro = filtro ? claveDelFiltro(filtro) : "";
  const pedido = mes ? `${mes}|${claveFiltro}` : null;
  const [x, setX] = useState<{ pedido: string; mes: string; dato: Explicacion | ExplicacionEnCamino } | null>(null);
  const [estado, setEstado] = useState<EstadoDeLaExplicacion | null>(null);
  const [error, setError] = useState<{ pedido: string; texto: string; reintentar: boolean } | null>(null);
  const [vuelta, setVuelta] = useState(0);
  // La comparación elegida vale para el mes en que se eligió.
  const [elegida, setElegida] = useState<{ mes: string; contra: Contra } | null>(null);
  const recargar = useCallback(() => setVuelta((v) => v + 1), []);
  // El último pedido hecho (con su vuelta): al volver a una herramienta que la usa, si es el mismo, no se repite. La
  // respuesta vale si es la del último pedido: salir de la herramienta antes de que conteste no la tira (antes se
  // descartaba y, al volver, se pedía de nuevo: dos pedidos por ir y venir rápido, revisión del 22/12/2026).
  const hecho = useRef<string | null>(null);

  useEffect(() => {
    if (!mes || !pedido || !activo) return;
    const este = `${pedido}|${version}|${vuelta}`;
    if (hecho.current === este) return;
    const anterior = hecho.current;
    hecho.current = este;
    const vigente = () => hecho.current === este;
    // Sale un instante después: si en el mismo paso el pedido cambia otra vez (Next dibuja un momento la dirección de
    // antes al cerrar con «atrás» una ventana en la que cambió el filtro), el del medio no sale.
    let salio = false;
    const pedir = setTimeout(() => {
      salio = true;
      clientesVipApi.explicacion(mes, filtro)
        .then(({ data }) => {
          if (!vigente()) return;
          // Un servidor de antes no conoce el filtro y contesta la de todos: no se muestra como si fuera del grupo.
          if (filtro && claveFiltro && esInforme(data) && !data.filtro) {
            setError({ pedido, texto: "El filtro todavía no está en el servidor (se está publicando): se vuelve a probar solo.", reintentar: true });
            return;
          }
          setX({ pedido, mes, dato: data });
          setError(null);
        })
        .catch((e) => { if (vigente()) setError({ pedido, ...errorDeLaExplicacion(e) }); });
      clientesVipApi.explicacionEstado().then(({ data }) => { if (vigente()) setEstado(data); }).catch(() => undefined);
    }, 0);
    // Una vez que salió, el pedido sigue aunque se salga de la herramienta (el proveedor no se desmonta); si no llegó a
    // salir, se corta y queda como hecho el de antes (si se vuelve a él en el mismo paso, no se pide de nuevo).
    return () => {
      if (salio) return;
      clearTimeout(pedir);
      if (hecho.current === este) hecho.current = anterior;
    };
    // El filtro entra por su clave (`pedido`): el mismo filtro escrito igual no vuelve a pedir.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pedido, version, vuelta, activo]);

  // Lo que pasa solo (la API de antes contesta «Not Found», la tabla todavía sin migrar, una caída): se vuelve a probar.
  const reintentar = !!error && error.pedido === pedido && error.reintentar;
  useEffect(() => {
    if (!mes || !reintentar || !activo) return;
    const t = setTimeout(() => setVuelta((v) => v + 1), ESPERA_MS);
    return () => clearTimeout(t);
  }, [mes, reintentar, vuelta, activo]);

  // La del pedido de ahora; mientras llega la de otro filtro del mismo mes, la de antes (`viejo`), si no falló.
  const alDia = !!x && x.pedido === pedido;
  const fallo = !!error && error.pedido === pedido;
  const dato = x && (alDia || (x.mes === mes && !fallo)) ? x.dato : null;
  const viejo = !!dato && !alDia;
  const esperar = !viejo && hayQueEsperar(dato, estado);
  useEffect(() => {
    if (!mes || !esperar || !activo) return;
    const t = setTimeout(() => {
      clientesVipApi.explicacionEstado().then(({ data }) => {
        // Se vuelve a pedir el mes cuando llegó (o llegó su versión nueva), o cuando dejó de armarse sin llegar
        // (falló): así se ve el mensaje nuevo. Si no, se sigue mirando.
        const llego = data.listos.includes(mes) && (!esInforme(dato) || !!estado?.desactualizados.includes(mes));
        const termino = !esInforme(dato) && !hayQueEsperar(null, data);
        if (llego || termino) setVuelta((v) => v + 1);
        setEstado(data);
      }).catch(() => setVuelta((v) => v + 1));
    }, ESPERA_MS);
    return () => clearTimeout(t);
  }, [mes, esperar, estado, dato, activo]);

  const informe = esInforme(dato) ? dato : null;
  const elegirContra = useCallback((c: Contra) => { if (mes) setElegida({ mes, contra: c }); }, [mes]);
  return {
    mes, informe, enCamino: dato && !esInforme(dato) ? dato : null, estado,
    error: fallo ? error!.texto : null, cargando: !!mes && !alDia && !fallo, recargar, viejo,
    contra: informe ? contraElegida(informe, elegida) : "anio_anterior", elegirContra,
  };
}

// ---------------------------------------------------------------------------
// Las piezas
// ---------------------------------------------------------------------------

/** De dónde sale el número: «Mismos clientes», «Todos los VIP del archivo», «Compras (tickets), no clientes». */
export function Rotulo({ texto }: { texto: string }) {
  return (
    <span className="inline-flex shrink-0 items-center rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300">
      {texto}
    </span>
  );
}

function Rotulos({ textos, estimacion = false }: { textos: string[]; estimacion?: boolean }) {
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {textos.map((t) => <Rotulo key={t} texto={t} />)}
      {estimacion && <Estimacion />}
    </span>
  );
}

function SinDatos({ children }: { children: ReactNode }) {
  return <p className="text-sm text-slate-500 dark:text-slate-400">{children}</p>;
}

/** El aviso de arriba de las herramientas que usan la etapa 2 (Análisis, Qué hacer y Perfil; lo pone el marco): se está armando, espera a que baje la memoria, se está recalculando o falló. «Rearmar» se
 *  ofrece solo a quien lo puede apretar (`puedeRearmar`: el permiso de carga). */
export function AvisoDeLaExplicacion({ v, puedeRearmar = false }: { v: VistaDeLaExplicacion; puedeRearmar?: boolean }) {
  if (!v.mes) return null;
  const texto = v.error ? `${v.error} Lo de la etapa 1 ya está.` : avisoDelMes(v.mes, v.informe ?? v.enCamino, v.estado, puedeRearmar);
  if (!texto) return null;
  const armando = v.enCamino && ["armandose", "esperando_turno", "pendiente", "esperando_memoria"].includes(v.enCamino.estado);
  return (
    <div role="status" className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50/70 px-4 py-2.5 text-sm text-slate-700 dark:border-amber-700/60 dark:bg-amber-900/20 dark:text-slate-200">
      {armando ? <Loader2 size={16} className="mt-0.5 shrink-0 animate-spin text-amber-600" aria-hidden /> : <TriangleAlert size={16} className="mt-0.5 shrink-0 text-amber-600" aria-hidden />}
      <span>{texto}</span>
    </div>
  );
}

function EnCamino({ v, titulo }: { v: VistaDeLaExplicacion; titulo: string }) {
  return (
    <Tarjeta titulo={titulo} className="lg:col-span-2">
      {v.cargando ? (
        <p className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden /> Trayendo los productos y las subcategorías…</p>
      ) : (
        <SinDatos>{v.error ?? v.enCamino?.mensaje ?? "Todavía no está."}</SinDatos>
      )}
    </Tarjeta>
  );
}

/** «Contra el año anterior | Contra el mes anterior»: vale para todos los bloques. */
function ElegirContra({ inf, contra, onCambio }: { inf: Explicacion; contra: Contra; onCambio: (c: Contra) => void }) {
  const opciones: [Contra, string][] = [["anio_anterior", "Contra el año anterior"], ["mes_anterior", "Contra el mes anterior"]];
  return (
    <div className="inline-flex gap-1 rounded-lg border border-slate-300 bg-white p-1 shadow-card dark:border-slate-600 dark:bg-slate-900" role="tablist" aria-label="Contra qué se compara">
      {opciones.map(([c, nombre]) => {
        const comp = inf.comparaciones[c];
        return (
          <button key={c} type="button" role="tab" aria-selected={contra === c} disabled={!disponible(comp)}
                  title={disponible(comp) ? undefined : motivo(comp)}
                  onClick={() => onCambio(c)}
                  className={`min-h-[44px] rounded-md px-3 text-sm font-medium disabled:opacity-40 md:min-h-[32px] ${contra === c ? "bg-slate-800 text-white dark:bg-slate-100 dark:text-slate-900" : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"}`}>
            {nombre}{disponible(comp) ? ` (${mesCorto(comp.mes)})` : ""}
          </button>
        );
      })}
    </div>
  );
}

/** Una línea chica con la serie de los últimos meses (los meses sin datos, cortados). */
function Serie({ valores, etiqueta }: { valores: (number | null)[]; etiqueta: string }) {
  const nums = valores.filter((x): x is number => x !== null);
  if (nums.length < 2) return <span className={`text-xs ${NOTA}`}>—</span>;
  const max = Math.max(...nums), min = Math.min(...nums);
  const w = 84, h = 22;
  const x = (i: number) => (i / (valores.length - 1)) * w;
  const y = (v: number) => (max === min ? h / 2 : h - 2 - ((v - min) / (max - min)) * (h - 4));
  const tramos: string[] = [];
  let actual = "";
  valores.forEach((v, i) => {
    if (v === null) { if (actual) tramos.push(actual); actual = ""; return; }
    actual += `${actual ? " L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  });
  if (actual) tramos.push(actual);
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`${etiqueta}: de ${numero(nums[0])} a ${numero(nums[nums.length - 1])}`} className="overflow-visible">
      {tramos.map((d, i) => <path key={i} d={d} fill="none" strokeWidth={1.5} className="stroke-[#2a78d6] dark:stroke-[#3987e5]" />)}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// El aporte de cada categoría: barras que salen de un cero común
// ---------------------------------------------------------------------------

type Ruta = { cat?: number; sub?: number; todaLaCategoria?: boolean }

/** Las columnas de cada fila del gráfico: el nombre, la barra, el valor principal y, desde la notebook, el secundario.
 *  Las mismas en las categorías y en sus subcategorías: así las barras quedan en el mismo eje. */
const COLUMNAS_DEL_APORTE = "grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_5.25rem] sm:grid-cols-[minmax(0,13rem)_minmax(0,1fr)_5.5rem] lg:grid-cols-[minmax(0,14rem)_minmax(0,1fr)_5.5rem_13.5rem]";

/** Una fila del gráfico de aporte: el nombre a la izquierda, la barra que sale del cero (roja si resta, azul si suma,
 *  gris si no es una categoría), el valor principal a la derecha en una línea y el secundario, chico, al lado (o al
 *  pasar el mouse, en el celular). Todas del mismo alto. Si se puede abrir es un botón con aria-expanded y la flecha
 *  que gira. `nivel` 1: una subcategoría (con sangría y la barra más fina). */
function FilaDelAporte({ f, escala, variacion, nivel = 0, abierta, onAbrir, controla, queAbre, par = false }: {
  f: FilaDeAporte; escala: EscalaDivergente; variacion: number; nivel?: 0 | 1
  abierta?: boolean; onAbrir?: () => void; controla?: string; queAbre?: string
  /** Renglón par: fondo gris suave (Ivan, 28/12/2026: «ni siquiera se distinguen los renglones uno de otro»). */
  par?: boolean
}) {
  const { principal, secundario } = textosDelAporte(f, variacion);
  const ayuda = `${f.nombre}: ${principal}${secundario ? ` (${secundario})` : ""}`;
  const contenido = (
    <>
      <span className={`flex min-w-0 items-center gap-1.5 ${nivel ? "pl-5 text-slate-600 dark:text-slate-300" : "font-medium text-slate-800 dark:text-slate-100"}`}>
        {onAbrir
          ? <ChevronRight size={14} aria-hidden className={`shrink-0 text-slate-400 transition-transform duration-200 motion-reduce:transition-none ${abierta ? "rotate-90" : ""}`} />
          : <span aria-hidden className="w-3.5 shrink-0" />}
        <span className="truncate">{f.nombre}</span>
      </span>
      <span className="relative block self-stretch">
        <span aria-hidden className="absolute inset-y-0 w-px bg-slate-300 dark:bg-slate-600" style={{ left: `${escala.cero}%` }} />
        <span className="absolute inset-x-0 top-1/2 -translate-y-1/2 transition-opacity group-hover:opacity-80">
          <BarraDesdeElCero valor={f.valor} escala={escala} neutra={f.tipo !== "aporte"} fina={nivel === 1} />
        </span>
      </span>
      <span className={`whitespace-nowrap text-right tabular-nums ${nivel ? "text-slate-700 dark:text-slate-200" : "font-semibold text-slate-900 dark:text-slate-50"}`}>{principal}</span>
      <span className={`hidden truncate text-xs tabular-nums lg:block ${NOTA}`}>{secundario ?? ""}</span>
    </>
  );
  // Cada renglón se distingue del de al lado: fondo alternado, una raya abajo y el renglón entero resaltado al pasar el
  // mouse (abierto, queda resaltado en azul suave).
  const fondo = abierta ? "bg-blue-50 dark:bg-slate-700/60" : par ? "bg-slate-100/80 dark:bg-slate-800/60" : "bg-white dark:bg-slate-900";
  const clases = `group grid h-11 w-full items-center gap-x-3 border-b border-slate-200 px-2 text-left text-sm transition-colors hover:bg-blue-50 dark:border-slate-700/70 dark:hover:bg-slate-700/60 sm:h-9 ${fondo} ${COLUMNAS_DEL_APORTE}`;
  return onAbrir ? (
    <button type="button" onClick={onAbrir} aria-expanded={abierta} aria-controls={controla} title={ayuda}
            aria-label={`${ayuda}. ${queAbre ?? ""}`}
            className={`${clases} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#2a78d6]`}>
      {contenido}
    </button>
  ) : (
    <div title={ayuda} className={clases}>{contenido}</div>
  );
}

/** Una subcategoría, adentro de su categoría: su fila y, al tocarla, sus artículos (se piden recién ahí). */
function SubcategoriaDelAporte({ f, escala, variacion, inf, comp, contra, cat, par }: {
  f: FilaDeAporte; escala: EscalaDivergente; variacion: number; inf: Explicacion; comp: Comparacion; contra: Contra; cat: number
  par: boolean
}) {
  const t = useT();
  const [abierta, setAbierta] = useState(false);
  const id = useId();
  if (f.tipo !== "aporte" || f.indice === undefined) return <FilaDelAporte f={f} escala={escala} variacion={variacion} nivel={1} par={par} />;
  return (
    <>
      <FilaDelAporte f={f} escala={escala} variacion={variacion} nivel={1} par={par} abierta={abierta} onAbrir={() => setAbierta(!abierta)}
                     controla={id} queAbre={t("clientesVip.tablero.aporte.abrirArticulos", { nombre: f.nombre })} />
      <Animado abierto={abierta} id={id}>
        <div className="mx-2 mb-2 ml-7 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900">
          <ArticulosAPedido inf={inf} comp={comp} contra={contra} ruta={{ cat, sub: f.indice }} />
        </div>
      </Animado>
    </>
  );
}

/** Una categoría del gráfico: su fila y, al abrirla (con animación; Ivan, 28/12/2026: «el abrir una de las categorías
 *  se mueve raro, es como que no tiene animación ninguna»), sus subcategorías con sangría y barras más finas en el mismo
 *  eje, y el link a los artículos de la categoría entera. Antes, tocar una barra cambiaba el gráfico por otro. */
function CategoriaDelAporte({ f, escala, variacion, inf, comp, contra, par }: {
  f: FilaDeAporte; escala: EscalaDivergente; variacion: number; inf: Explicacion; comp: Comparacion; contra: Contra; par: boolean
}) {
  const t = useT();
  const [abierta, setAbierta] = useState(false);
  const [articulos, setArticulos] = useState(false);
  const id = useId();
  if (f.tipo !== "aporte" || f.indice === undefined) return <FilaDelAporte f={f} escala={escala} variacion={variacion} par={par} />;
  const cat = f.indice;
  const subs = comp.subcategorias;
  const exacta = disponible(subs) && subs.fuente === "exacta";
  const barras = cascadaPorSubcategoria(inf, comp, cat);
  const filasDeAdentro = barras ? filasDelAporte(barras, f.valor) : null;
  return (
    <>
      <FilaDelAporte f={f} escala={escala} variacion={variacion} par={par} abierta={abierta} onAbrir={() => setAbierta(!abierta)} controla={id}
                     queAbre={t("clientesVip.tablero.aporte.abrir", { nombre: f.nombre })} />
      <Animado abierto={abierta} id={id}>
        <div role="group" aria-label={t("clientesVip.tablero.aporte.subcategorias", { nombre: f.nombre })}
             className="mb-2 ml-3 border-b border-l-4 border-slate-200 border-l-[#2a78d6]/60 bg-slate-50 pb-1 dark:border-slate-700 dark:border-l-[#5ea2ee]/60 dark:bg-slate-800/40">
          {filasDeAdentro ? (
            <>
              {filasDeAdentro.map((x, i) => (
                <SubcategoriaDelAporte key={x.clave} f={x} escala={escala} variacion={variacion} inf={inf} comp={comp} contra={contra} cat={cat} par={i % 2 === 1} />
              ))}
              <div className="flex flex-wrap items-center justify-between gap-2 px-2 pb-1 pl-7 pt-1.5">
                <Rotulos textos={[exacta ? "Mismos clientes" : "Todos los VIP del archivo"]} estimacion={!exacta} />
                <button type="button" onClick={() => setArticulos(!articulos)} aria-expanded={articulos} aria-controls={`${id}-articulos`}
                        className="inline-flex min-h-[44px] items-center gap-1 text-sm font-medium text-[#0047BA] underline-offset-2 hover:underline dark:text-[#7AA2F7] sm:min-h-[32px]">
                  {t(articulos ? "clientesVip.tablero.aporte.cerrarArticulos" : "clientesVip.tablero.aporte.articulosDeLaCategoria")}
                  <ChevronDown size={14} aria-hidden className={`transition-transform duration-200 motion-reduce:transition-none ${articulos ? "rotate-180" : ""}`} />
                </button>
              </div>
              <Animado abierto={articulos} id={`${id}-articulos`}>
                <div className="mx-2 mb-2 ml-7 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900">
                  <ArticulosAPedido inf={inf} comp={comp} contra={contra} ruta={{ cat, todaLaCategoria: true }} />
                </div>
              </Animado>
            </>
          ) : (
            <div className="px-2 py-2 pl-7"><SinDatos>{motivo(disponible(subs) ? null : subs, t("clientesVip.tablero.aporte.sinSubcategorias"))}</SinDatos></div>
          )}
        </div>
      </Animado>
    </>
  );
}

function ArticulosAPedido({ inf, comp, contra, ruta }: { inf: Explicacion; comp: Comparacion; contra: Contra; ruta: Ruta }) {
  const [r, setR] = useState<{ clave: string; a: Articulos | null; error: string | null } | null>(null);
  const cat = inf.categorias[ruta.cat!];
  const sub = ruta.sub !== undefined ? inf.subcategorias[ruta.sub] : null;
  const clave = `${inf.mes}|${contra}|${cat?.[0]}|${sub?.[1] ?? ""}`;
  useEffect(() => {
    if (!cat) return;
    let vigente = true;
    clientesVipApi.articulos({ mes: inf.mes, contra, categoria: cat[0], subcategoria: sub?.[1] ?? null })
      .then(({ data }) => { if (vigente) setR({ clave, a: data, error: null }); })
      .catch((e) => { if (vigente) setR({ clave, a: null, error: extractErrorDetail(e, "No se pudieron traer los artículos.") }); });
    return () => { vigente = false; };
  }, [clave, cat, sub, contra, inf.mes]);
  if (!r || r.clave !== clave) return <p className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden /> Armando los artículos…</p>;
  if (r.error) return <p className="text-sm text-red-700 dark:text-red-400">{r.error}</p>;
  const a = r.a!;
  if (!disponible(a)) return <SinDatos>{motivo(a)}</SinDatos>;
  const fila = (x: unknown[]) => Object.fromEntries(a.columnas.map((c, i) => [c, x[i]])) as Record<string, string | number | boolean | null>;
  const barra = (x: unknown[]) => {
    const f = fila(x);
    return {
      clave: String(f.sku), nombre: <span>{String(f.producto) || String(f.sku)}{f.reclasificado ? <span className={`ml-1 text-[11px] ${NOTA}`}>(cambió de subcategoría)</span> : null}</span>,
      valor: Number(f.aporte), texto: plataConSigno(Number(f.aporte)), detalle: f.puntos === null ? undefined : puntos(Number(f.puntos), 2),
      ayuda: [String(f.producto), `Código ${f.sku}${f.marca ? ` · ${f.marca}` : ""} · ${f.marca_propia}`,
        `${mesCorto(a.mes)}: ${plata(Number(f.venta))} · ${mesCorto(a.comparacion)} por día: ${plata(Number(f.venta_comp_por_dia))}`,
        `Compras: ${numero(Number(f.compras))} contra ${numero(Number(f.compras_comp))}`],
    };
  };
  return (
    <div className="space-y-3">
      <Rotulos textos={["Todos los VIP del archivo", "Compras (tickets), no clientes"]} />
      <div className="grid gap-4 md:grid-cols-2">
        <div><p className={`mb-2 text-xs ${NOTA}`}>Los que más restaron</p>
          {a.restan.length ? <BarrasDeVariacion etiqueta="Artículos que más restaron" grupos={[{ filas: a.restan.map(barra) }]} /> : <SinDatos>Ninguno restó.</SinDatos>}</div>
        <div><p className={`mb-2 text-xs ${NOTA}`}>Los que más sumaron</p>
          {a.suman.length ? <BarrasDeVariacion etiqueta="Artículos que más sumaron" grupos={[{ filas: a.suman.map(barra) }]} /> : <SinDatos>Ninguno sumó.</SinDatos>}</div>
      </div>
      <p className={`text-xs ${NOTA}`}>
        {pieDeLosArticulos({ articulos: a.resto.articulos, resto: a.resto.aporte, total: a.total.aporte, subcategoria: sub?.[2] ?? null,
          exacta: disponible(comp.subcategorias) && comp.subcategorias.fuente === "exacta" })}
      </p>
    </div>
  );
}

/** «Aporte de cada categoría a la variación», rehecho (Ivan, 28/12/2026: «el gráfico ese está horrendo»: una barra gris
 *  enorme arriba, barritas rojas flotando en escalera y tres renglones de texto por fila). Ahora: el total y la venta de
 *  antes y de ahora, como indicadores chicos arriba; y abajo, barras horizontales que salen de un cero común (rojas las
 *  que restan, azules las que suman), ordenadas por aporte, con filas de alto parejo, el nombre a la izquierda y el
 *  valor en una línea a la derecha. Las categorías se abren en sus subcategorías (y cada una en sus artículos), sin
 *  cambiar de gráfico. La escala es una sola para las categorías y todas sus subcategorías: no cambia al abrir. */
function BloqueAporte({ inf, comp, contra }: { inf: Explicacion; comp: Comparacion; contra: Contra }) {
  const t = useT();
  // Lo abierto vuelve a cerrarse al cambiar de mes o de comparación (cada fila guarda lo suyo: cambia su clave).
  const donde = `${inf.mes}|${contra}|${inf.huella}|${inf.corrida}`;
  const variacion = comp.total.variacion;
  const filasDelGrafico = useMemo(() => filasDelAporte(cascadaPorCategoria(inf, comp), variacion), [inf, comp, variacion]);
  const escala = useMemo(() => {
    const valores = filasDelGrafico.map((f) => f.valor);
    for (const f of filasDelGrafico) {
      if (f.tipo !== "aporte" || f.indice === undefined) continue;
      const subs = cascadaPorSubcategoria(inf, comp, f.indice);
      if (subs) valores.push(...filasDelAporte(subs, f.valor).map((x) => x.valor));
    }
    return escalaDivergente(valores);
  }, [filasDelGrafico, inf, comp]);
  const porDia = textoPorDia(inf, comp);
  const noVino = noVinoEnPalabras(inf, comp);
  return (
    <Tarjeta className="lg:col-span-2" titulo="Aporte de cada categoría a la variación"
             sub={<span className="block space-y-1.5">
               <span className="block">De la venta de {mesLargo(comp.mes)} a la de {mesLargo(inf.mes)}: cuánto sumó o restó cada categoría. Tocá una categoría para ver sus subcategorías y, en cada una, sus artículos.</span>
               {porDia && <span className="block">{porDia}</span>}
               {noVino && <span className="block">{noVino}</span>}
               <span className="block">Puntos: cuánto movió la variación total (sobre la venta VIP de {mesLargo(comp.mes)}{porDia ? ", por día" : ""}). {comp.total.parte_disponible
                 ? "Al lado, la parte de la variación: qué porción de la caída o de la suba explica cada una." : "La parte de la variación no se muestra: la variación total es casi cero."} «Diferencia con el total del mes»: lo que la suma de las categorías del detalle no llega a explicar de la venta de las tarjetas.</span>
               <span className="block">«Sin asignar» (adentro de una categoría): líneas sin código de artículo, artículos sin catálogo o que ese mes estaban en otra categoría, y redondeos.</span>
               <span className="block">{calculadoEl(inf.calculado)} con el detalle de productos y subcategorías de cada carga.</span>
             </span>}>
      <div data-vip-aporte>
        {/* El total y las dos ventas (antes eran las dos barras grises de las puntas de la cascada). */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Indicador compacto etiqueta={t("clientesVip.tablero.aporte.total")} valor={plataConSigno(variacion)}
                     variacion={<ChipDeVariacion v={comp.total.variacion_pct} contra={`vs ${mesCorto(comp.mes)}`} />} />
          <Indicador compacto acento="gris" etiqueta={`${t("clientesVip.tablero.aporte.antes", { mes: mesLargo(comp.mes) })}${porDia ? ` (${t("clientesVip.tablero.aporte.porDia")})` : ""}`}
                     valor={plata(comp.total.base)} />
          <Indicador compacto acento="gris" etiqueta={t("clientesVip.tablero.aporte.ahora", { mes: mesLargo(inf.mes) })} valor={plata(comp.total.venta)} />
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          {/* La leyenda: qué color es cada lado (también lo dice el signo de cada valor). */}
          <span className={`flex flex-wrap items-center gap-x-4 gap-y-1 text-xs ${NOTA}`}>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className={`h-2.5 w-2.5 rounded-[3px] ${RESTA}`} />{t("clientesVip.tablero.aporte.resta")}</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className={`h-2.5 w-2.5 rounded-[3px] ${SUMA}`} />{t("clientesVip.tablero.aporte.suma")}</span>
            {filasDelGrafico.some((f) => f.tipo !== "aporte") && (
              <span className="inline-flex items-center gap-1.5"><span aria-hidden className={`h-2.5 w-2.5 rounded-[3px] ${MEDIO}`} />{t("clientesVip.tablero.aporte.otros")}</span>
            )}
          </span>
          <Rotulos textos={["Mismos clientes"]} />
        </div>
        <div className="mt-2 overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700" role="group" aria-label="Lo que aportó cada categoría a la variación">
          {filasDelGrafico.map((f, i) => (
            <CategoriaDelAporte key={`${donde}|${f.clave}`} f={f} escala={escala} variacion={variacion} inf={inf} comp={comp} contra={contra} par={i % 2 === 1} />
          ))}
        </div>
      </div>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// Qué sumó y qué restó: artículos (15 y 15)
// ---------------------------------------------------------------------------

export function QuinceYQuince({ inf, comp }: { inf: Explicacion; comp: Comparacion }) {
  const a = comp.articulos;
  if (!disponible(a)) {
    return <Tarjeta titulo="Qué sumó y qué restó: artículos"><SinDatos>{motivo(a)}</SinDatos></Tarjeta>;
  }
  const barra = (x: unknown[]) => {
    const f = Object.fromEntries(a.columnas.map((c, i) => [c, x[i]])) as Record<string, string | number | boolean | null>;
    const donde = `${nombreDeCategoria(inf, f.cat as number | null)} › ${nombreDeSubcategoria(inf, f.sub as number | null)}`;
    const parte = textoDeLaParte(f.parte as number | null, comp.total.variacion);
    return {
      clave: String(f.sku), nombre: String(f.producto) || String(f.sku), valor: Number(f.aporte), texto: plataConSigno(Number(f.aporte)),
      detalle: f.puntos === null ? undefined : puntos(Number(f.puntos), 2),
      ayuda: [String(f.producto), `${donde}${f.reclasificado ? " (cambió de subcategoría)" : ""}`, `Código ${f.sku} · ${f.marca_propia}`,
        `${mesCorto(inf.mes)}: ${plata(Number(f.venta))} · ${mesCorto(comp.mes)} por día: ${plata(Number(f.venta_comp_por_dia))}`,
        `Compras: ${numero(Number(f.compras))} contra ${numero(Number(f.compras_comp))}`, ...(parte ? [`Es el ${parte}`] : [])],
    };
  };
  return (
    <Tarjeta className="lg:col-span-2" titulo="Qué sumó y qué restó: artículos"
             sub={`Los ${a.restan.length} artículos que más restaron y los ${a.suman.length} que más sumaron contra ${mesLargo(comp.mes)}.`}
             pie={<>
               <p>Los artículos cubren el {numero(a.cobertura_pct, 1)}% de la venta del mes; el resto son líneas sin código de artículo.</p>
               <p><AcaVaEnLinea />cuántos clientes compraron cada artículo: el detalle de productos no trae el cliente.</p>
             </>}>
      <div className="mb-3"><Rotulos textos={["Todos los VIP del archivo", "Compras (tickets), no clientes"]} /></div>
      <div className="grid gap-5 md:grid-cols-2">
        <div><p className={`mb-2 text-xs ${NOTA}`}>Restaron</p>
          {a.restan.length ? <BarrasDeVariacion etiqueta="Artículos que más restaron" grupos={[{ filas: a.restan.map(barra) }]} /> : <SinDatos>Ninguno restó.</SinDatos>}</div>
        <div><p className={`mb-2 text-xs ${NOTA}`}>Sumaron</p>
          {a.suman.length ? <BarrasDeVariacion etiqueta="Artículos que más sumaron" grupos={[{ filas: a.suman.map(barra) }]} /> : <SinDatos>Ninguno sumó.</SinDatos>}</div>
      </div>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// Clientes, visitas y gasto por categoría (LMDI)
// ---------------------------------------------------------------------------

export function EfectosPorCategoria({ inf, comp }: { inf: Explicacion; comp: Comparacion }) {
  const [abiertaClave, setAbierta] = useState<string | null>(null);
  const abierta = abiertaClave === null ? null : inf.categorias.findIndex((c) => c[0] === abiertaClave);
  const cats = filas<Record<string, number | null>>(comp.categorias);
  const mayor = cats.filter((c) => c.ef_clientes !== null).sort((a, b) => Math.abs(Number(b.aporte)) - Math.abs(Number(a.aporte)))[0];
  const frase = mayor ? fraseDeLosEfectos(nombreDeCategoria(inf, Number(mayor.cat)), mayor) : null;
  const subs = disponible(comp.subcategorias) ? comp.subcategorias : null;
  const efectos = ["ef_clientes", "ef_compras_por_cliente", "ef_gasto_por_compra"];
  return (
    <Tarjeta className="lg:col-span-2" titulo="Clientes, visitas y gasto por categoría"
             sub={`${frase ? `${frase} ` : ""}Cada categoría repartida en: cuántos clientes la compraron, cuántas veces la compró cada uno y cuánto gastaron cada vez. Los tres suman el aporte de la categoría. Tocá una para ver sus subcategorías.`}
             pie={<p>Los efectos por categoría no suman los del total: un cliente o una compra cuentan en varias categorías. Solo suman los aportes. Si una categoría no se compró en uno de los dos meses, no se puede repartir. Parte: el aporte sobre la variación total{comp.total.parte_disponible ? "" : " (no se muestra: la variación total es casi cero)"}.</p>}>
      <div className="mb-3"><Rotulos textos={["Mismos clientes"]} /></div>
      <div className="overflow-x-auto">
        <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 min-w-[44rem] text-sm tabular-nums">
          <thead>
            <tr className={`text-left text-xs ${NOTA}`}>
              <th className="py-2 font-normal">Categoría</th>
              <th className="py-2 text-right font-normal">Aporte</th>
              <th className="py-2 text-right font-normal" title="Qué parte de la variación total explica la categoría">Parte</th>
              <th className="py-2 text-right font-normal">Clientes</th>
              <th className="py-2 text-right font-normal">Visitas</th>
              <th className="py-2 text-right font-normal">Gasto</th>
              <th className="py-2 text-right font-normal">Clientes {mesCorto(inf.mes)} / {mesCorto(comp.mes)}</th>
              <th className="py-2 text-right font-normal">Compras por cliente</th>
              <th className="py-2 text-right font-normal">Gasto por compra</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
            {cats.map((c) => {
              const k = Number(c.cat);
              const grande = efectos.reduce((a, b) => (Math.abs(Number(c[b] ?? 0)) > Math.abs(Number(c[a] ?? 0)) ? b : a));
              const susSubs = subs ? filas<Record<string, number | null>>(subs).filter((s) => inf.subcategorias[Number(s.sub)]?.[0] === k) : [];
              return [
                <tr key={k}>
                  <td className="py-1.5 pr-3">
                    <button type="button" onClick={() => setAbierta(abierta === k ? null : inf.categorias[k][0])} aria-expanded={abierta === k}
                            className="flex items-center gap-1 text-left text-slate-800 dark:text-slate-200">
                      {abierta === k ? <ChevronDown size={13} aria-hidden /> : <ChevronRight size={13} aria-hidden />}{nombreDeCategoria(inf, k)}
                    </button>
                  </td>
                  <td className="py-1.5 text-right font-medium text-slate-800 dark:text-slate-100">{plataConSigno(c.aporte)}</td>
                  <td className={`py-1.5 text-right ${NOTA}`}>{c.parte === null ? "—" : `${numero(c.parte, 1)}%`}</td>
                  {efectos.map((e) => (
                    <td key={e} className={`py-1.5 text-right ${e === grande && c[e] !== null ? "font-semibold text-slate-800 dark:text-slate-100" : NOTA}`}>{c[e] === null ? "—" : plataConSigno(c[e])}</td>
                  ))}
                  <td className={`py-1.5 text-right ${NOTA}`}>{numero(c.clientes)} / {numero(c.clientes_comp)}</td>
                  <td className={`py-1.5 text-right ${NOTA}`}>{numero(c.compras_por_cliente, 2)} / {numero(c.compras_por_cliente_comp, 2)}</td>
                  <td className={`py-1.5 text-right ${NOTA}`}>{plata(c.gasto_por_compra)} / {plata(c.gasto_por_compra_comp)}</td>
                </tr>,
                abierta === k && (
                  <tr key={`${k}-subs`}>
                    <td colSpan={9} className="bg-slate-50/70 px-3 py-2 dark:bg-slate-800/40">
                      {!subs ? <SinDatos>{motivo(comp.subcategorias as { motivo?: string })}</SinDatos> : (
                        <>
                          <div className="mb-2 flex flex-wrap items-center gap-2">
                            <Rotulos textos={[subs.fuente === "exacta" ? "Mismos clientes" : "Todos los VIP del archivo"]} estimacion={subs.fuente !== "exacta"} />
                            <span className={`text-xs ${NOTA}`}>Dos efectos: clientes que la compraron y venta por cliente.
                              {subs.fuente !== "exacta" ? " Estimación: la venta es de todos los VIP del archivo y los clientes son los del panel." : ""}</span>
                          </div>
                          <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 text-xs">
                            <thead><tr className={`text-left ${NOTA}`}>
                              <th className="py-1 font-normal">Subcategoría</th><th className="py-1 text-right font-normal">Aporte</th>
                              <th className="py-1 text-right font-normal">Clientes</th><th className="py-1 text-right font-normal">Venta por cliente</th>
                              <th className="py-1 text-right font-normal">Clientes {mesCorto(inf.mes)} / {mesCorto(comp.mes)}</th>
                            </tr></thead>
                            <tbody>
                              {susSubs.map((s) => (
                                <tr key={String(s.sub)}>
                                  <td className="py-1 pr-2 text-slate-700 dark:text-slate-300">{nombreDeSubcategoria(inf, Number(s.sub))}</td>
                                  <td className="py-1 text-right">{plataConSigno(s.aporte)}</td>
                                  <td className="py-1 text-right">{s.ef_clientes === null ? "—" : plataConSigno(s.ef_clientes)}</td>
                                  <td className="py-1 text-right">{s.ef_venta_por_cliente === null ? "—" : plataConSigno(s.ef_venta_por_cliente)}</td>
                                  <td className={`py-1 text-right ${NOTA}`}>{numero(s.clientes)} / {numero(s.clientes_comp)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                          <p className={`mt-1 text-[11px] ${NOTA}`}><AcaVaEnLinea />el tercer efecto (compras por cliente) por subcategoría: el detalle no trae las compras de cada subcategoría.</p>
                        </>
                      )}
                    </td>
                  </tr>
                ),
              ];
            })}
          </tbody>
        </table>
      </div>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// Artículos que empezaron y que dejaron de comprarse
// ---------------------------------------------------------------------------

function NuevosYDejados({ inf, comp }: { inf: Explicacion; comp: Comparacion }) {
  const n = comp.nuevos, d = comp.dejados;
  if (!disponible(n) || !disponible(d)) {
    return (
      <TarjetaPlegada className="lg:col-span-2" id="nuevos-y-dejados" titulo="Artículos que empezaron y que dejaron de comprarse">
        <SinDatos>{motivo((disponible(n) ? d : n) as { motivo?: string })}</SinDatos>
      </TarjetaPlegada>
    );
  }
  const tabla = (lista: Record<string, unknown>[], venta: "venta" | "venta_comp", compras: "compras" | "compras_comp", conHistoria: boolean) => (
    <div className="overflow-x-auto">
      <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 text-sm">
        <thead><tr className={`text-left text-xs ${NOTA}`}>
          <th className="py-1.5 font-normal">Artículo</th><th className="py-1.5 text-right font-normal">Venta</th>
          <th className="hidden py-1.5 text-right font-normal sm:table-cell">Compras</th>
        </tr></thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {lista.slice(0, 10).map((x) => (
            <tr key={String(x.sku)}>
              <td className="py-1.5 pr-3">
                <span className="text-slate-800 dark:text-slate-200">{String(x.producto) || String(x.sku)}</span>
                <span className={`block text-[11px] ${NOTA}`}>{nombreDeSubcategoria(inf, x.sub as number | null)} · {String(x.marca_propia)}
                  {conHistoria && x.sin_venta_12m_antes === false ? " · volvió (se vendía en el año anterior)" : ""}
                  {conHistoria && x.sin_venta_12m_antes === true ? " · nuevo de verdad (sin venta en 12 meses)" : ""}</span>
              </td>
              <td className="whitespace-nowrap py-1.5 text-right tabular-nums text-slate-700 dark:text-slate-300">{plata(Number(x[venta]))}</td>
              <td className={`hidden py-1.5 text-right tabular-nums sm:table-cell ${NOTA}`}>{numero(Number(x[compras]))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
  const nuevos = filas<Record<string, unknown>>({ columnas: n.columnas, filas: n.lista });
  const dejados = filas<Record<string, unknown>>({ columnas: d.columnas, filas: d.lista });
  return (
    <TarjetaPlegada className="lg:col-span-2" id="nuevos-y-dejados" titulo="Artículos que empezaron y que dejaron de comprarse"
             resumen={`${numero(n.cantidad)} empezaron y ${numero(d.cantidad)} dejaron de comprarse`}
             sub={`Contra ${mesLargo(comp.mes)}: ${numero(n.cantidad)} artículos se vendieron este mes y no antes (${plata(n.venta)}); ${numero(d.cantidad)} se vendían y este mes no (${plata(d.venta_comp_por_dia)} por día).`}
             pie={<p><AcaVaEnLinea />si un artículo dejado salió de surtido: falta el maestro de surtido (comercial).</p>}>
      <div className="mb-3"><Rotulos textos={["Todos los VIP del archivo", "Compras (tickets), no clientes"]} /></div>
      <div className="grid gap-5 md:grid-cols-2">
        <div><p className={`mb-1 text-xs ${NOTA}`}>Empezaron a comprarse (los de más venta)</p>{nuevos.length ? tabla(nuevos, "venta", "compras", true) : <SinDatos>Ninguno.</SinDatos>}</div>
        <div><p className={`mb-1 text-xs ${NOTA}`}>Dejaron de comprarse (los de más venta antes)</p>{dejados.length ? tabla(dejados, "venta_comp", "compras_comp", false) : <SinDatos>Ninguno.</SinDatos>}</div>
      </div>
      {comp.posibles_cambios_de_codigo.length > 0 && (
        <p className={`mt-3 text-xs ${NOTA}`}>
          Pueden ser el mismo artículo con otro código (misma subcategoría y nombre casi igual): {comp.posibles_cambios_de_codigo.slice(0, 5).map(([a, b]) => `${a} ↔ ${b}`).join(", ")}.
        </p>
      )}
    </TarjetaPlegada>
  );
}

/** «¿Qué lo explica?», la etapa 2: el selector (vale también para los tipos de cliente), el aporte de cada categoría
 *  (la cascada, a la vista) y los artículos que empezaron y dejaron de comprarse (cerrados: menos ruido, 28/12/2026). */
export function BloquesQueLoExplica({ v }: { v: VistaDeLaExplicacion }) {
  const inf = v.informe;
  if (!inf) return <EnCamino v={v} titulo="Productos y subcategorías" />;
  const elegida = v.contra;
  const comp = inf.comparaciones[elegida];
  const frase = fraseDeLaExplicacion(inf, elegida);
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 lg:col-span-2">
        <p className="max-w-3xl text-sm leading-relaxed text-slate-700 dark:text-slate-200">{frase ?? "Los productos y las subcategorías del mes."}</p>
        <ElegirContra inf={inf} contra={elegida} onCambio={v.elegirContra} />
      </div>
      {disponible(comp) ? (
        <>
          <BloqueAporte inf={inf} comp={comp} contra={elegida} />
          {/* Pedido de Fidelidad (22/12/2026): sin «Qué sumó y qué restó: artículos» (punto 12) ni «Clientes, visitas y
              gasto por categoría» (punto 8). QuinceYQuince y EfectosPorCategoria quedan exportadas. */}
          <NuevosYDejados inf={inf} comp={comp} />
        </>
      ) : (
        <Tarjeta titulo="Aporte de cada categoría a la variación" className="lg:col-span-2"><SinDatos>{motivo(comp)}</SinDatos></Tarjeta>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
// El tipo de cliente por lo que compra
// ---------------------------------------------------------------------------

/** La pestaña «Por lo que compran» de «Venta por tipo de cliente»: contra lo que se eligió en «¿Qué lo explica?». */
export function TiposPorLoQueCompran({ v }: { v: VistaDeLaExplicacion }) {
  const inf = v.informe;
  if (!inf) return <SinDatos>{v.cargando ? "Trayendo los tipos de cliente…" : v.error ?? v.enCamino?.mensaje ?? "Todavía no está."}</SinDatos>;
  const contra = v.contra;
  const comp = inf.comparaciones[contra];
  const contraQue = contraEnPalabras(inf, contra);
  const t = filas<{ tipo: string; clientes: number; parte_de_los_clientes: number | null; venta: number; peso_en_la_venta: number | null }>(inf.tipos);
  const variacion = disponible(comp) ? filas<{ tipo: string; aporte: number; puntos: number | null; venta_comp_por_dia: number; variacion_pct: number | null }>(comp.tipos) : [];
  return (
    <div className="space-y-3">
      <Rotulos textos={["Mismos clientes"]} />
      {contraQue && (
        <p className={`text-xs ${NOTA}`}>
          Diferencia de venta {contraQue}, en pesos y en puntos. Se cambia con «Contra el año anterior | Contra el mes anterior», arriba, en los productos y las subcategorías.
        </p>
      )}
      {variacion.some((x) => x.aporte) ? (
        <BarrasDeVariacion etiqueta="La diferencia de venta por tipo de cliente" grupos={[{
          filas: variacion.filter((x) => x.aporte || x.venta_comp_por_dia).map((x) => ({
            clave: x.tipo, nombre: x.tipo, valor: x.aporte, texto: plataConSigno(x.aporte), detalle: x.puntos === null ? undefined : puntos(x.puntos, 2),
            ayuda: [x.tipo, `Variación ${porcentaje(x.variacion_pct)} contra ${disponible(comp) ? mesLargo(comp.mes) : ""}`],
          })),
        }]} />
      ) : null}
      <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 text-sm tabular-nums">
        <thead><tr className={`text-left text-xs ${NOTA}`}>
          <th className="py-1.5 font-normal">Tipo</th><th className="py-1.5 text-right font-normal">Clientes</th>
          <th className="py-1.5 text-right font-normal">Venta de {mesCorto(inf.mes)}</th><th className="py-1.5 text-right font-normal">Peso</th>
        </tr></thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {t.map((x) => (
            <tr key={x.tipo}>
              <td className="py-1.5 text-slate-800 dark:text-slate-200">{x.tipo}</td>
              <td className={`py-1.5 text-right ${NOTA}`}>{numero(x.clientes)} ({numero(x.parte_de_los_clientes, 1)}%)</td>
              <td className="py-1.5 text-right text-slate-700 dark:text-slate-300">{plata(x.venta)}</td>
              <td className={`py-1.5 text-right ${NOTA}`}>{numero(x.peso_en_la_venta, 1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className={`text-xs leading-relaxed ${NOTA}`}>
        El tipo sale de lo que cada cliente compró en los últimos 12 meses{inf.tipos.meses_de_la_ventana < 12 ? ` (acá, ${inf.tipos.meses_de_la_ventana}: no hay más cargados)` : ""}:
        el grupo de categorías donde gastó {numero(100 * inf.reglas.umbral_tipo)}% o más; si ninguno llega, «Mixto». La regla y los grupos, en Definiciones.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// ¿Qué podemos hacer?: la alerta y las categorías dejadas y descubiertas
// ---------------------------------------------------------------------------

function Alerta({ inf }: { inf: Explicacion }) {
  const [pestana, setPestana] = useState<"subcategorias" | "articulos">("subcategorias");
  const al = inf.alerta;
  if (!disponible(al)) {
    return <Tarjeta titulo="Lo que casi todos los VIP compran todos los meses" className="lg:col-span-2"><SinDatos>{motivo(al)}</SinDatos></Tarjeta>;
  }
  const subs = filas<Record<string, unknown>>(al.subcategorias);
  const arts = disponible(al.articulos) ? filas<Record<string, unknown>>(al.articulos) : [];
  const resumen = resumenDeLaAlerta(subs);
  return (
    <Tarjeta className="lg:col-span-2" titulo="Lo que casi todos los VIP compran todos los meses"
             sub={`Las subcategorías que ${numero(100 * inf.reglas.umbral_alerta)}% o más de los VIP que compraron compran en ${inf.reglas.meses_regular} de los últimos 12 meses. Si los compradores caen ${numero(Math.abs(inf.reglas.caida_alerta))}% o más contra el mismo mes del año anterior, se marca la alerta.${resumen ? ` ${resumen}` : ""}`}
             pie={<>
               <p>«Habituales que no compraron»: los que la compraron en {inf.reglas.meses_regular} o más de los 12 meses anteriores y este mes no. Es el aviso más temprano.</p>
               {pestana === "articulos" && <p><AcaVaEnLinea />qué parte de los VIP compra cada artículo: el detalle de productos no trae el cliente.</p>}
             </>}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="tablist">
          {([["subcategorias", "Subcategorías"], ["articulos", "Artículos"]] as const).map(([k, n]) => (
            <button key={k} type="button" role="tab" aria-selected={pestana === k} onClick={() => setPestana(k)}
                    className={`rounded-md px-2.5 py-1 text-xs ${pestana === k ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>{n}</button>
          ))}
        </div>
        <Rotulos textos={pestana === "subcategorias" ? ["Mismos clientes"] : ["Todos los VIP del archivo", "Compras (tickets), no clientes"]} />
      </div>
      <div className="overflow-x-auto">
        {pestana === "subcategorias" ? (
          subs.length ? (
            <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 min-w-[36rem] text-sm tabular-nums">
              <thead><tr className={`text-left text-xs ${NOTA}`}>
                <th className="py-1.5 font-normal">Subcategoría</th><th className="py-1.5 text-right font-normal">La compran casi siempre</th>
                <th className="py-1.5 text-right font-normal">Compradores</th><th className="py-1.5 text-right font-normal">vs año anterior</th>
                <th className="py-1.5 text-right font-normal">Habituales que no compraron</th><th className="py-1.5 pl-3 font-normal">24 meses</th>
              </tr></thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
                {subs.map((s) => (
                  <tr key={String(s.sub)}>
                    <td className="py-1.5 pr-3">
                      <span className="text-slate-800 dark:text-slate-200">{nombreDeSubcategoria(inf, s.sub as number)}</span>
                      {Boolean(s.alerta) && <span className="ml-2 rounded-full bg-red-100 px-1.5 py-px text-[10px] font-semibold uppercase text-red-700 dark:bg-red-900/40 dark:text-red-300">Alerta</span>}
                      {Boolean(s.no_vino) && (
                        <span title="No vino en el archivo de este mes (puede ser un cambio de nombre): no es una caída, no se marca la alerta."
                              className="ml-2 rounded-full bg-amber-100 px-1.5 py-px text-[10px] font-semibold uppercase text-amber-800 dark:bg-amber-900/40 dark:text-amber-200">No vino</span>
                      )}
                      <span className={`block text-[11px] ${NOTA}`}>{nombreDeCategoria(inf, inf.subcategorias[s.sub as number]?.[0])}</span>
                    </td>
                    <td className="py-1.5 text-right">{numero(100 * Number(s.parte), 0)}% ({numero(Number(s.regulares))})</td>
                    <td className="py-1.5 text-right">{numero(Number(s.compradores))}</td>
                    <td className="py-1.5 text-right">{porcentaje(s.variacion_pct as number | null)}</td>
                    <td className="py-1.5 text-right">{s.habituales_sin_compra === null ? "—" : numero(Number(s.habituales_sin_compra))}</td>
                    <td className="py-1.5 pl-3"><Serie valores={s.serie as (number | null)[]} etiqueta={`Compradores de ${nombreDeSubcategoria(inf, s.sub as number)}`} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <SinDatos>Ninguna subcategoría la compran {numero(100 * inf.reglas.umbral_alerta)}% o más de los VIP casi todos los meses.</SinDatos>
        ) : !disponible(al.articulos) ? <SinDatos>{motivo(al.articulos)}</SinDatos> : (
          <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 min-w-[34rem] text-sm tabular-nums">
            <thead><tr className={`text-left text-xs ${NOTA}`}>
              <th className="py-1.5 font-normal">Artículo</th><th className="py-1.5 text-right font-normal">Meses con venta</th>
              <th className="py-1.5 text-right font-normal">Compras</th><th className="py-1.5 text-right font-normal">vs año anterior</th>
              <th className="py-1.5 pl-3 font-normal">24 meses</th>
            </tr></thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {arts.map((a) => (
                <tr key={String(a.sku)}>
                  <td className="py-1.5 pr-3"><span className="text-slate-800 dark:text-slate-200">{String(a.producto) || String(a.sku)}</span>
                    <span className={`block text-[11px] ${NOTA}`}>{nombreDeSubcategoria(inf, a.sub as number | null)}</span></td>
                  <td className="py-1.5 text-right">{numero(Number(a.meses_con_venta))} de 12</td>
                  <td className="py-1.5 text-right">{numero(Number(a.compras))}</td>
                  <td className="py-1.5 text-right">{porcentaje(a.variacion_pct as number | null)}</td>
                  <td className="py-1.5 pl-3"><Serie valores={a.serie as (number | null)[]} etiqueta={`Compras de ${String(a.producto)}`} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Tarjeta>
  );
}

function resumenDeConteos(nombres: string[], cuantos: number[], n = 3): string {
  return nombres.map((nombre, i) => [nombre, cuantos[i] ?? 0] as [string, number]).filter(([, c]) => c > 0)
    .sort((a, b) => b[1] - a[1]).slice(0, n).map(([nombre, c]) => `${nombre} ${numero(c)}`).join(" · ");
}

function DejadasYDescubiertas({ inf }: { inf: Explicacion }) {
  const tabla = (titulo: string, x: Explicacion["dejadas"], plata_: string, estimada: boolean) => {
    if (!disponible(x)) return <div><p className="text-sm font-medium text-slate-800 dark:text-slate-100">{titulo}</p><SinDatos>{motivo(x)}</SinDatos></div>;
    const fs = filas<Record<string, unknown>>(x);
    const subs = disponible(x.subcategorias) ? filas<Record<string, unknown>>(x.subcategorias) : [];
    return (
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm font-medium text-slate-800 dark:text-slate-100">{titulo}</p>
          {estimada && <Estimacion texto="Estimación (un mes × 3)" />}
        </div>
        <p className={`mt-0.5 text-xs ${NOTA}`}>{x.regla}</p>
        {/* En el celular, la acción va debajo de la categoría (en su columna quedaba cortada y había que deslizar
            dentro de la tabla) y la categoría usa todo el ancho que queda (revisión del 22/12/2026). */}
        <div className="mt-2 overflow-x-auto">
          <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 sm:min-w-[30rem] text-sm tabular-nums">
            <thead><tr className={`text-left text-xs ${NOTA}`}>
              <th className="py-1.5 font-normal">Categoría</th><th className="py-1.5 text-right font-normal">Clientes</th>
              <th className="py-1.5 text-right font-normal">{plata_}</th><th className="hidden py-1.5 pl-3 font-normal sm:table-cell">Acción posible</th>
            </tr></thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {fs.slice(0, 12).map((f) => (
                <tr key={String(f.cat)}>
                  <td className="py-1.5 pr-3">
                    <span className="text-slate-800 dark:text-slate-200">{nombreDeCategoria(inf, f.cat as number)}</span>
                    <span className={`block text-[11px] ${NOTA}`}>{resumenDeConteos(inf.tipos.tipos, f.por_tipo as number[])}</span>
                    <span className={`block text-[11px] ${NOTA}`}>{resumenDeConteos(inf.tipos.estados, f.por_estado as number[])}</span>
                    <span className="mt-1 block text-xs text-slate-600 dark:text-slate-300 sm:hidden">{String(f.accion)}</span>
                  </td>
                  <td className="py-1.5 text-right align-top">{numero(Number(f.clientes))}</td>
                  <td className="py-1.5 text-right align-top">{plata(Number(f.venta_trimestral ?? f.venta_trimestral_estimada))}</td>
                  <td className="hidden min-w-[12rem] py-1.5 pl-3 align-top text-xs text-slate-600 sm:table-cell sm:!whitespace-normal dark:text-slate-300">{String(f.accion)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {subs.length > 0 && (
          <details className="mt-2 text-xs">
            <summary className={`cursor-pointer ${NOTA}`}>Por subcategoría (las {subs.length} con más clientes)</summary>
            <ul className="mt-1 grid gap-x-4 sm:grid-cols-2">
              {subs.map((s) => <li key={String(s.sub)} className="flex justify-between gap-2 py-0.5"><span className="truncate">{nombreDeSubcategoria(inf, s.sub as number)}</span><span className="tabular-nums">{numero(Number(s.clientes))}</span></li>)}
            </ul>
          </details>
        )}
      </div>
    );
  };
  return (
    <Tarjeta className="lg:col-span-2" titulo="Categorías que dejaron y que descubrieron"
             sub="Según el detalle de compras de cada cliente (los mismos clientes), con cuántos son de cada tipo y de cada estado. Los grupos «Dejaron…» de arriba son según Valentina: pueden no coincidir."
             pie={<>
               <p><AcaVaEnLinea />sexo y edad de quienes dejaron o descubrieron: falta el sexo y la fecha de nacimiento de cada cliente; los sube Fidelidad con «Sexo y edad» (en Cargar archivo).</p>
               <p>La lista para Salesforce de los que dejaron una categoría (según Valentina) se baja en «Grupos para accionar»; la de un grupo del filtro de arriba, en sus predicciones.</p>
             </>}>
      <div className="mb-3"><Rotulos textos={["Mismos clientes"]} /></div>
      <div className="grid gap-6 lg:grid-cols-2">
        {tabla("Dejaron", inf.dejadas, "En juego por trimestre", false)}
        {tabla("Descubrieron", inf.descubiertas, "Ganado por trimestre", true)}
      </div>
    </Tarjeta>
  );
}

/** «¿Qué podemos hacer?», la etapa 2. */
export function BloquesQueHacemos({ v }: { v: VistaDeLaExplicacion }) {
  if (!v.informe) {
    // Con la sucursal y otro corte juntos (etapa 3), lo dice en su lugar (no desaparece sin avisar).
    if (v.enCamino?.estado === "no_se_puede") {
      return (
        <Tarjeta className="lg:col-span-2" titulo="Lo que casi todos los VIP compran y las categorías que dejaron y descubrieron">
          <SinDatos>{v.enCamino.mensaje}</SinDatos>
        </Tarjeta>
      );
    }
    return null;
  }
  return (
    <>
      <Alerta inf={v.informe} />
      <DejadasYDescubiertas inf={v.informe} />
    </>
  );
}

// ---------------------------------------------------------------------------
// Detalle: microsegmentos, «Dónde compran», definiciones y calidad
// ---------------------------------------------------------------------------

export function MicrosegmentosPorTipo({ v }: { v: VistaDeLaExplicacion }) {
  const inf = v.informe;
  const [que, setQue] = useState<"clientes" | "venta">("clientes");
  if (!inf) return <SinDatos>{v.cargando ? "Trayendo los tipos de cliente…" : v.error ?? v.enCamino?.mensaje ?? "Todavía no está."}</SinDatos>;
  const t = inf.tipos;
  const mat = t.por_estado[que];
  const tipos = t.tipos.slice(0, mat.length);
  const comp = inf.comparaciones[v.contra];
  const fmt = (x: number) => (que === "venta" ? plata(x) : numero(x));
  return (
    <div className="space-y-5">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-medium text-slate-800 dark:text-slate-100">Tipo de cliente × estado, en {mesLargo(inf.mes)}</p>
          <div className="inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="tablist">
            {(["clientes", "venta"] as const).map((k) => (
              <button key={k} type="button" role="tab" aria-selected={que === k} onClick={() => setQue(k)}
                      className={`rounded-md px-2.5 py-1 text-xs ${que === k ? "bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>{k === "clientes" ? "Clientes" : "Venta"}</button>
            ))}
          </div>
        </div>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 min-w-[40rem] text-xs tabular-nums">
            <thead><tr className={`text-left ${NOTA}`}><th className="py-1 font-normal">Tipo</th>{t.estados.map((e) => <th key={e} className="py-1 text-right font-normal">{e}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
              {tipos.map((tipo, i) => (
                <tr key={tipo}><td className="py-1 pr-2 text-slate-700 dark:text-slate-300">{tipo}</td>
                  {mat[i].map((x, j) => <td key={j} className="py-1 text-right">{x ? fmt(x) : "·"}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className={`mt-1 text-xs ${NOTA}`}>El estado es el mismo de la lista de clientes (las reglas, en Definiciones), calculado para {mesLargo(inf.mes)}. Sin los que no compraron nada en 12 meses.</p>
      </div>
      {disponible(comp) && (
        <div>
          <p className="text-sm font-medium text-slate-800 dark:text-slate-100">Cómo cambió el tipo: {mesLargo(comp.mes)} → {mesLargo(inf.mes)}</p>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 min-w-[36rem] text-xs tabular-nums">
              <thead><tr className={`text-left ${NOTA}`}><th className="py-1 font-normal">Antes \ Ahora</th>{t.tipos.map((x) => <th key={x} className="py-1 text-right font-normal">{x}</th>)}</tr></thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
                {comp.tipos.migracion.map((fila, i) => (
                  <tr key={i}><td className="py-1 pr-2 text-slate-700 dark:text-slate-300">{t.tipos[i]}</td>
                    {fila.map((x, j) => <td key={j} className={`py-1 text-right ${i === j ? "font-semibold" : ""}`}>{x ? numero(x) : "·"}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function ProductosDeLaSubcategoria({ mes, categoria, subcategoria }: { mes: string; categoria: string; subcategoria: string }) {
  const [r, setR] = useState<{ d: DondeProductos | null; error: string | null } | null>(null);
  useEffect(() => {
    let vigente = true;
    clientesVipApi.donde({ mes, categoria, subcategoria })
      .then(({ data }) => { if (vigente) setR({ d: data, error: null }); })
      .catch((e) => { if (vigente) setR({ d: null, error: extractErrorDetail(e, "No se pudieron traer los productos.") }); });
    return () => { vigente = false; };
  }, [mes, categoria, subcategoria]);
  if (!r) return <p className={`flex items-center gap-2 py-1 text-xs ${NOTA}`}><Loader2 size={12} className="animate-spin" aria-hidden /> Trayendo los productos…</p>;
  if (r.error || !r.d) return <p className="text-xs text-red-700 dark:text-red-400">{r.error}</p>;
  const d = r.d;
  if (!disponible(d)) return <p className={`text-xs ${NOTA}`}>{motivo(d)}</p>;
  const fs = filas<Record<string, unknown>>(d);
  return (
    <div className="py-1">
      <div className="mb-1"><Rotulos textos={["Todos los VIP del archivo", "Compras (tickets), no clientes"]} /></div>
      <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 text-xs tabular-nums">
        <thead><tr className={`text-left ${NOTA}`}>
          <th className="py-1 font-normal">Producto</th><th className="py-1 text-right font-normal">{mesCorto(mes)}</th><th className="py-1 text-right font-normal">Parte</th>
          <th className="hidden py-1 text-right font-normal sm:table-cell">Compras</th><th className="hidden py-1 text-right font-normal md:table-cell">3 meses</th>
          <th className="hidden py-1 text-right font-normal md:table-cell">vs 3 antes</th>
        </tr></thead>
        <tbody>
          {fs.slice(0, 50).map((f) => (
            <tr key={String(f.sku)}>
              <td className="py-0.5 pr-2 text-slate-700 dark:text-slate-300">{String(f.producto) || String(f.sku)}</td>
              <td className="py-0.5 text-right">{plata(Number(f.venta_mes))}</td>
              <td className={`py-0.5 text-right ${NOTA}`}>{f.parte === null ? "—" : `${numero(Number(f.parte), 1)}%`}</td>
              <td className={`hidden py-0.5 text-right sm:table-cell ${NOTA}`}>{numero(Number(f.compras_mes))}</td>
              <td className={`hidden py-0.5 text-right md:table-cell ${NOTA}`}>{f.venta_3m === null ? "—" : plata(Number(f.venta_3m))}</td>
              <td className={`hidden py-0.5 text-right md:table-cell ${NOTA}`}>{porcentaje(f.contra_3m_antes as number | null)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {fs.length > 50 && <p className={`mt-1 ${NOTA}`}>Y {fs.length - 50} productos más{d.resto.articulos ? ` (más ${d.resto.articulos} chicos: ${plata(d.resto.venta_mes)})` : ""}.</p>}
      {d.motivo_ventanas && <p className={`mt-1 ${NOTA}`}>{d.motivo_ventanas}</p>}
      <p className={`mt-1 ${NOTA}`}>Las unidades mezclan piezas y kilos: no se suman entre productos.</p>
    </div>
  );
}

/** «Dónde compran» por categoría: sus subcategorías y, en cada una, sus productos (Carolina). */
export function SubcategoriasDeDonde({ v, categoria }: { v: VistaDeLaExplicacion; categoria: string }) {
  const inf = v.informe;
  const [abiertaClave, setAbierta] = useState<string | null>(null);
  const k = useMemo(() => (inf ? categoriaPorNombre(inf, categoria) : null), [inf, categoria]);
  if (!inf) return <p className={`text-xs ${NOTA}`}>{v.cargando ? "Trayendo las subcategorías…" : v.error ?? v.enCamino?.mensaje ?? "Todavía no están."}</p>;
  const d = inf.donde;
  if (!disponible(d)) return <p className={`text-xs ${NOTA}`}>{motivo(d)}</p>;
  if (k === null) return <p className={`text-xs ${NOTA}`}>Esta categoría no está en el detalle de productos de {mesLargo(inf.mes)}.</p>;
  const subs = filas<Record<string, number | null>>(d).filter((s) => inf.subcategorias[Number(s.sub)]?.[0] === k);
  const abierta = abiertaClave === null ? null : inf.subcategorias.findIndex((x) => x[0] === k && x[1] === abiertaClave);
  const sin = d.categorias.filas.find((f) => f[0] === k);
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-2"><Rotulos textos={["Todos los VIP del archivo"]} estimacion /></div>
      <table className="w-full [&_td+td]:whitespace-nowrap [&_td+td]:pl-3 [&_th+th]:pl-3 text-xs tabular-nums">
        <thead><tr className={`text-left ${NOTA}`}>
          <th className="py-1 font-normal">Subcategoría</th><th className="py-1 text-right font-normal">{mesCorto(inf.mes)}</th>
          <th className="py-1 text-right font-normal">Parte</th><th className="py-1 text-right font-normal">Clientes</th>
          <th className="hidden py-1 text-right font-normal md:table-cell">3 meses</th><th className="hidden py-1 text-right font-normal md:table-cell">vs 3 antes</th>
        </tr></thead>
        <tbody className="divide-y divide-slate-200 dark:divide-slate-700/80">
          {subs.map((s) => {
            const i = Number(s.sub);
            return [
              <tr key={i}>
                <td className="py-1 pr-2">
                  <button type="button" onClick={() => setAbierta(abierta === i ? null : inf.subcategorias[i][1])} aria-expanded={abierta === i}
                          className="flex items-center gap-1 text-left text-slate-700 dark:text-slate-300">
                    {abierta === i ? <ChevronDown size={12} aria-hidden /> : <ChevronRight size={12} aria-hidden />}{nombreDeSubcategoria(inf, i)}
                  </button>
                </td>
                <td className="py-1 text-right">{plata(s.venta_mes)}</td>
                <td className={`py-1 text-right ${NOTA}`}>{s.parte === null ? "—" : `${numero(s.parte, 1)}%`}</td>
                <td className={`py-1 text-right ${NOTA}`}>{numero(s.clientes_mes)}</td>
                <td className={`hidden py-1 text-right md:table-cell ${NOTA}`}>{s.venta_3m === null ? "—" : plata(s.venta_3m)}</td>
                <td className={`hidden py-1 text-right md:table-cell ${NOTA}`}>{porcentaje(s.contra_3m_antes)}</td>
              </tr>,
              abierta === i && (
                <tr key={`${i}-p`}><td colSpan={6} className="pl-4">
                  <ProductosDeLaSubcategoria mes={inf.mes} categoria={inf.categorias[k][0]} subcategoria={inf.subcategorias[i][1]} />
                </td></tr>
              ),
            ];
          })}
          {sin && Number(sin[2]) !== 0 && (
            <tr><td className={`py-1 pr-2 ${NOTA}`}>Sin subcategoría ni artículo</td><td className={`py-1 text-right ${NOTA}`}>{plata(Number(sin[2]))}</td>
              <td colSpan={4} /></tr>
          )}
        </tbody>
      </table>
      {d.motivo_ventanas && <p className={`text-xs ${NOTA}`}>{d.motivo_ventanas}</p>}
      <p className={`text-xs ${NOTA}`}>Clientes: los VIP que compraron algo de la subcategoría. La venta es de todos los VIP del archivo; la parte, sobre la venta de la categoría de arriba.<span className="ml-1"><AcaVaEnLinea />el margen por subcategoría y por producto: el detalle no lo trae.</span></p>
    </div>
  );
}

export function DefinicionesEtapa2({ v }: { v: VistaDeLaExplicacion }) {
  const r = v.informe?.reglas;
  if (!r) return null;
  const palabras = r.palabras_grupo ?? {};
  const terminos: [string, string][] = [
    ["Mismos clientes (etapa 2)", `${v.informe!.panel.regla} Así la cascada arranca y termina en la venta de las tarjetas del Resumen.`],
    ["Todos los VIP del archivo", "Lo que sale del detalle de productos: no tiene el cliente, así que es la venta de todos los VIP que vinieron en el archivo de ese mes."],
    ["Compras (tickets), no clientes", "Por artículo se cuentan las compras que lo incluyeron, no los clientes distintos."],
    ["Aporte", "Venta de este mes menos la del mes con que se compara, llevada a los días de este mes (por día). Las barras de la cascada suman la variación total."],
    ["Puntos y parte de la variación", `Puntos: el aporte sobre la venta del mes con que se compara × 100 (suman la variación %). Parte: el aporte sobre la variación total; no se muestra si la variación es menos de ${numero(100 * r.parte_minima_de_la_variacion, 1)}% de la venta.`],
    ["Vino en un solo archivo", `Una categoría que pesa ${numero(100 * (r.peso_no_vino ?? 0.005), 1)}% o más de la venta del mes en que vino y no vino en el archivo del otro mes (puede ser un cambio de nombre o que faltó): no se cuenta como venta perdida ni ganada y va aparte en la cascada, como en «Por categoría». En «Lo que casi todos compran», una subcategoría sin ningún comprador este mes tampoco es una caída: se marca «No vino».`],
    ["Sin asignar", "Lo de una categoría que no cae en ninguna subcategoría: líneas sin código de artículo, artículos sin catálogo o que ese mes estaban en otra categoría, y redondeos."],
    ["Subcategoría exacta o estimada", "Exacta: los dos meses vienen de cargas de un solo mes y se usan los mismos clientes. Estimada: la venta es de todos los VIP del archivo."],
    ["Tipo de cliente", `El grupo donde gastó ${numero(100 * r.umbral_tipo)}% o más de lo que compró en los últimos 12 meses (las devoluciones no restan); si ninguno llega, «Mixto»; sin compras en 12 meses, «Sin compras». Grupos: ${Object.entries(palabras).map(([g, p]) => `${g} (${p.slice(0, 5).join(", ").toLowerCase()}…)`).join("; ")}.${r.sin_grupo.length ? ` Sin grupo: ${r.sin_grupo.join(", ")}.` : ""}`],
    ["Lo que casi todos compran", `Subcategorías que ${numero(100 * r.umbral_alerta)}% o más de los VIP que compraron algo compran en ${r.meses_regular} de los últimos 12 meses. Alerta: los compradores caen ${numero(Math.abs(r.caida_alerta))}% o más contra el mismo mes del año anterior.`],
    ["Categoría dejada (según el detalle)", "La compró en algún mes entre 11 y 3 meses atrás y no la compró en los últimos 3. En juego: lo que compraba de ella en esos 9 meses, llevado a un trimestre."],
    ["Categoría descubierta (según el detalle)", "La compró este mes y no la había comprado en los 12 anteriores. Ganado: lo de este mes × 3 (una estimación)."],
    ["Artículo nuevo o dejado", "Nuevo: se vendió este mes y no el mes con que se compara. Dejado: al revés. «Nuevo de verdad»: sin venta en los 12 meses anteriores."],
  ];
  return (
    <dl className="divide-y divide-slate-200 text-sm dark:divide-slate-700/80">
      {terminos.map(([t, x]) => (
        <div key={t} className="grid gap-1 py-2 sm:grid-cols-[13rem_1fr]">
          <dt className="font-medium text-slate-800 dark:text-slate-200">{t}</dt>
          <dd className="text-slate-600 dark:text-slate-300">{x}</dd>
        </div>
      ))}
    </dl>
  );
}

export function CalidadEtapa2({ v, puedeRearmar }: { v: VistaDeLaExplicacion; puedeRearmar: boolean }) {
  const [rearmando, setRearmando] = useState<"no" | "pidiendo" | "listo" | string>("no");
  const inf = v.informe;
  const c = inf?.calidad;
  const corrida = v.estado?.corrida ?? v.enCamino?.corrida ?? null;
  async function rearmar() {
    setRearmando("pidiendo");
    try {
      await clientesVipApi.rearmar();
      setRearmando("listo");
      v.recargar();
    } catch (e) {
      setRearmando(extractErrorDetail(e, "No se pudo pedir que se rearmen."));
    }
  }
  const lineas: string[] = [];
  if (c) {
    if (c.cobertura_articulos_pct !== null) lineas.push(`Los artículos cubren el ${numero(c.cobertura_articulos_pct, 1)}% de la venta del mes (el resto, líneas sin código).`);
    if (c.sin_catalogo.articulos) lineas.push(`${numero(c.sin_catalogo.articulos)} artículos sin catálogo (${plata(c.sin_catalogo.venta)}): van a «Sin asignar».`);
    const reclas = Object.values(c.reclasificados).filter((x): x is number => !!x);
    if (reclas.length) lineas.push(`${numero(Math.max(...reclas))} artículos cambiaron de subcategoría entre los meses que se comparan.`);
    if (c.diferencia_con_dimension_pct !== null) lineas.push(`Las categorías del detalle y las del resumen del mes difieren ${numero(Math.abs(c.diferencia_con_dimension_pct), 2)}%.`);
    if (c.clientes_que_entraron !== null) lineas.push(`${numero(c.clientes_que_entraron)} clientes compraron solo en los últimos 12 meses y ${numero(c.clientes_que_salieron)} solo en los 12 de antes.`);
    if (c.tablas_de_distinta_carga.length) lineas.push(`En ${c.tablas_de_distinta_carga.map(mesLargo).join(", ")} las tablas del detalle salen de cargas distintas.`);
  }
  return (
    <div className="space-y-3 text-sm">
      <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Productos y subcategorías{inf ? ` de ${mesLargo(inf.mes)}` : ""}</p>
      {/* En Datos no va el aviso de arriba de las otras herramientas (acá está el panel entero): si no se pudo traer, lo
          dice acá (antes no lo decía en ningún lado de Datos). */}
      {v.error && (
        <p role="alert" className="flex gap-2 text-amber-900 dark:text-amber-200">
          <TriangleAlert size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />{v.error}
        </p>
      )}
      {inf && inf.avisos.length > 0 && (
        <ul className="space-y-1.5">
          {inf.avisos.map((a, i) => <li key={i} className="flex gap-2 text-slate-700 dark:text-slate-300"><TriangleAlert size={14} className="mt-0.5 shrink-0 text-amber-600 dark:text-amber-400" />{a}</li>)}
        </ul>
      )}
      {lineas.length > 0 && <ul className={`list-disc space-y-1 pl-5 text-xs ${NOTA}`}>{lineas.map((l) => <li key={l}>{l}</li>)}</ul>}
      <p className={`text-xs ${NOTA}`}>
        {corrida ? `Última vez que se armaron: ${corrida.termino ? new Date(corrida.termino).toLocaleString("es-UY", { timeZone: "America/Montevideo" }) : "en curso"}`
          + `${corrida.segundos !== null ? `, en ${numero(corrida.segundos)} s` : ""} (${corrida.motivo}).`
          + `${corrida.estado === "fallo" ? ` No se pudieron armar: ${corrida.error ?? "error"}.` : ""}`
          + `${corrida.estado === "cortada" && corrida.error ? ` Quedó para después: ${corrida.error}.` : ""}` : "Todavía no se armaron."}
        {inf ? ` ${calculadoEl(inf.calculado)}` : ""}
      </p>
      {puedeRearmar && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={rearmar} disabled={rearmando === "pidiendo"} className="btn-secondary flex items-center gap-2 text-xs">
            <RefreshCw size={13} className={rearmando === "pidiendo" ? "animate-spin" : ""} aria-hidden /> Rearmar los bloques
          </button>
          <span className={`text-xs ${NOTA}`}>
            {rearmando === "listo" ? "Listo: se están armando de nuevo (unos minutos)." : rearmando === "pidiendo" ? "Pidiendo…"
              : rearmando !== "no" ? rearmando : "Vuelve a armar todos los meses con el detalle de cada carga. No hace falta volver a cargar archivos."}
          </span>
        </div>
      )}
    </div>
  );
}
