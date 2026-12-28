"use client";
// Lo que piden las partes de la etapa 6 de Clientes VIP (tarjetas #14, #15 y #16, 22/12/2026). Vive en el proveedor
// (ProveedorVip), así que lo que llegó queda al ir y volver entre herramientas. Velocidad primero: cada herramienta pide
// lo suyo cuando se abre, una sola vez por mes, filtro y vuelta, y nunca dos veces lo mismo:
//  - el peso en la tienda (GET /tienda/peso), en el Resumen y en Análisis: el mismo pedido guardado para los dos;
//  - Selección (GET /tienda/seleccion): mientras calcula, se vuelve a mirar cada 20 s; al salir de la herramienta, no;
//  - Loyalty (GET /loyalty/resumen) y Salesforce (GET /salesforce/estado), en paralelo, al abrir Loyalty;
//  - «qué falta» (GET /etapa6/estado) y la marca propia (GET /marca-propia/estado), al abrir Datos;
//  - la composición de un grupo y el historial de otras cargas, recién cuando se abren (y quedan por su clave).
// Cada pedido sale un instante después (setTimeout 0), como los del proveedor: si en el mismo paso cambia el filtro o
// el mes otra vez, el del medio no sale. Lo puro (las claves, qué mostrar, si se vuelve a mirar), en
// lib/clientes-vip/etapa6.ts.
//
// Lo que encontraron la prueba y la revisión (23/12/2026):
//  - después de subir «Sexo y edad», la composición de un grupo se vuelve a pedir: su clave lleva la vuelta de la
//    persona (`vueltaPersona`, del proveedor), que sube con la carga y cuando el perfil termina de rearmarse;
//  - una composición que salió de lo guardado (hasta 20) se vuelve a pedir al abrirla (antes quedaba «Trayendo…» para
//    siempre: la clave seguía en `pedidas`); una que falló, también;
//  - «Volver a calcular» un cálculo que falló (Selección y Loyalty), para quien carga;
//  - los textos de los errores, en el idioma de la pantalla.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { clientesVipEtapa6Api } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import { aParametros, type Filtro } from "@/lib/clientes-vip/filtro";
import { guardarRespuesta, type Herramienta } from "@/lib/clientes-vip/herramientas";
import { claveDeLaComposicion, claveDeLoyalty, claveDelPeso, seVuelveAPedir, type TipoDeArchivo } from "@/lib/clientes-vip/etapa6";
import type { Traducir } from "@/lib/clientes-vip/filtro";
import type {
  ComposicionDelGrupoVip, EstadoEtapa6Vip, LoyaltyVip, MarcaPropiaVip, OtraCargaVip, PesoEnLaTiendaVip, SalesforceVip,
  SeleccionVip,
} from "@/lib/clientes-vip/tipos";

/** Lo guardado de un pedido: la respuesta (y de qué pedido es) y, si el último falló, el error. */
type Guardado<T> = { clave: string; datos: T | null; datosDe: string | null; error: string | null; status: number | null };

/** Lo que ve una herramienta: lo último que llegó (más tenue si no es del pedido de ahora), el error del pedido de
 *  ahora y si todavía se está pidiendo. */
export type Vista<T> = { datos: T | null; alDia: boolean; error: string | null; status: number | null; pidiendo: boolean };

/** Cada cuánto se vuelve a mirar lo que se está calculando (como el perfil del mes). */
const CADA = 20_000;

const statusDe = (e: unknown) => (e as { response?: { status?: number } } | null)?.response?.status ?? null;

/** Pide cuando `activo` y no hay respuesta para `clave` (o la que hay es un error). */
function usePedido<T>(activo: boolean, clave: string, pedir: () => Promise<{ data: T }>, porDefecto: string): Vista<T> {
  const [r, setR] = useState<Guardado<T> | null>(null);
  const ultimo = useRef(r);
  useLayoutEffect(() => { ultimo.current = r; });
  const pedirRef = useRef(pedir);
  useLayoutEffect(() => { pedirRef.current = pedir; });
  useEffect(() => {
    if (!activo) return;
    const ya = ultimo.current;
    if (ya?.clave === clave && !ya.error) return;
    let vigente = true;
    const salir = setTimeout(() => {
      pedirRef.current()
        .then(({ data }) => { if (vigente) setR({ clave, datos: data, datosDe: clave, error: null, status: 200 }); })
        .catch((e) => {
          if (!vigente) return;
          const antes = ultimo.current;
          setR({ clave, datos: antes?.datos ?? null, datosDe: antes?.datosDe ?? null, error: extractErrorDetail(e, porDefecto), status: statusDe(e) });
        });
    }, 0);
    return () => { vigente = false; clearTimeout(salir); };
    // `pedir` va por referencia: lo que cambia el pedido está en `clave`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activo, clave]);
  return {
    datos: r?.datos ?? null, alDia: !!r && r.datosDe === clave, error: r?.clave === clave ? r.error : null,
    status: r?.clave === clave ? r.status : null, pidiendo: activo && r?.clave !== clave,
  };
}

/** Mientras `si`, sube el contador 20 s después de cada respuesta: vuelve a mirar lo que se calcula. Mientras se pide,
 *  `si` es falso (la respuesta todavía no es la de ahora): cuando llega, vuelve a contar. */
function useVolverAMirar(si: boolean, vuelta: number, subir: Dispatch<SetStateAction<number>>) {
  useEffect(() => {
    if (!si) return;
    const t = setTimeout(() => subir((n) => n + 1), CADA);
    return () => clearTimeout(t);
  }, [si, vuelta, subir]);
}

export type GrupoParaComponer = { clave: string; nombre: string; clientes: number | null; mes: string | null; filtro: Filtro | null };

/** La clave del pedido de la composición de un grupo (la misma con que se guarda): con la versión de los datos y la
 *  vuelta de la persona (sexo y edad recién cargados o recién rearmados). Pura. */
export function claveDelGrupo(g: GrupoParaComponer, version: number | string): string {
  return claveDeLaComposicion(g.clave, g.mes, new URLSearchParams(g.filtro ? aParametros(g.filtro) : {}).toString(), version);
}

export function useEtapa6(x: {
  ve: boolean; herramienta: Herramienta | null; mes: string | null; version: number; filtro: Filtro; claveA: string; hay: boolean
  t: Traducir
  /** Sube con «Sexo y edad» (la carga y el fin del rearmado): la composición y Loyalty con ese filtro se vuelven a pedir. */
  vueltaPersona: number
  /** Después de cada carga de la etapa 6 (el proveedor sabe qué más se vuelve a pedir: el perfil, con «Sexo y edad»). */
  alCargar?: (tipo: TipoDeArchivo | "regla") => void
}) {
  const { ve, herramienta, mes, version, filtro, claveA, hay, t, vueltaPersona, alCargar } = x;
  const e = (clave: string) => t(`clientesVip.etapa6.errores.${clave}`);
  // Sube con cada carga de la etapa 6 (sexo y edad, cédulas, la tienda, todos los clientes, Loyalty, marca propia) y con
  // la regla: lo que dependa de eso se vuelve a pedir.
  const [vuelta, setVuelta] = useState(0);
  const v = `${version}.${vuelta}`;
  const alCargarRef = useRef(alCargar);
  useLayoutEffect(() => { alCargarRef.current = alCargar; });
  const despuesDeOtraCarga = useCallback((tipo: TipoDeArchivo | "regla") => {
    setVuelta((n) => n + 1);
    alCargarRef.current?.(tipo);
  }, []);

  // El peso en la tienda: el Resumen (su cuarto indicador) y Análisis, con el mismo pedido (y «Reintentar» si falla).
  const [vueltaPeso, setVueltaPeso] = useState(0);
  const peso = usePedido<PesoEnLaTiendaVip>(ve && (herramienta === "resumen" || herramienta === "analisis"),
    `${claveDelPeso(mes, version)}|${vuelta}|${vueltaPeso}`, () => clientesVipEtapa6Api.peso(mes), e("peso"));
  const reintentarPeso = useCallback(() => setVueltaPeso((n) => n + 1), []);

  // Selección: mientras calcula (o se ve lo anterior y recalcula), se vuelve a mirar cada 20 s, solo en Selección.
  const enSeleccion = ve && herramienta === "seleccion";
  const [vueltaSel, setVueltaSel] = useState(0);
  const seleccion = usePedido<SeleccionVip>(enSeleccion, `${v}|${vueltaSel}`,
    () => clientesVipEtapa6Api.seleccion(), e("seleccion"));
  useVolverAMirar(enSeleccion && seleccion.alDia && seVuelveAPedir(seleccion.datos), vueltaSel, setVueltaSel);
  const reintentarSeleccion = useCallback(() => setVueltaSel((n) => n + 1), []);

  // Loyalty (con el filtro general) y Salesforce, en paralelo al abrir Loyalty.
  const enLoyalty = ve && herramienta === "loyalty";
  const [vueltaLoy, setVueltaLoy] = useState(0);
  const filtroLoy = hay ? aParametros(filtro) : undefined;
  const loyalty = usePedido<LoyaltyVip>(enLoyalty, `${claveDeLoyalty(mes, claveA, version)}|${vuelta}|${vueltaLoy}|${vueltaPersona}`,
    () => clientesVipEtapa6Api.loyalty(mes, filtroLoy), e("loyalty"));
  // También si el filtro con sexo o edad espera que se rearme el mes (409).
  useVolverAMirar(enLoyalty && ((loyalty.alDia && seVuelveAPedir(loyalty.datos)) || loyalty.status === 409), vueltaLoy, setVueltaLoy);
  const reintentarLoyalty = useCallback(() => setVueltaLoy((n) => n + 1), []);

  const [vueltaSf, setVueltaSf] = useState(0);
  const salesforce = usePedido<SalesforceVip>(enLoyalty, `${v}|${vueltaSf}`,
    () => clientesVipEtapa6Api.salesforce(), e("salesforce"));
  useVolverAMirar(enLoyalty && salesforce.alDia && !!salesforce.datos?.corriendo, vueltaSf, setVueltaSf);
  const recargarSalesforce = useCallback(() => setVueltaSf((n) => n + 1), []);

  // Datos: «qué falta» y la marca propia son de «Otros datos», que salió de la pantalla (Fidelidad, 28/12/2026): se
  // piden recién cuando ese bloque se dibuja (antes, al abrir Datos: dos pedidos que hoy nadie leería).
  const enDatos = ve && herramienta === "datos";
  const [quiereOtrosDatos, setQuiereOtrosDatos] = useState(false);
  const abrirOtrosDatos = useCallback(() => setQuiereOtrosDatos(true), []);
  const [vueltaEstado, setVueltaEstado] = useState(0);
  const estado = usePedido<EstadoEtapa6Vip>(enDatos && quiereOtrosDatos, `${v}|${vueltaEstado}`, () => clientesVipEtapa6Api.estado(),
    e("estado"));
  const marcaPropia = usePedido<MarcaPropiaVip>(enDatos && quiereOtrosDatos, `${v}|${vueltaEstado}`, () => clientesVipEtapa6Api.marcaPropia(),
    e("marcaPropia"));
  const reintentarEstado = useCallback(() => setVueltaEstado((n) => n + 1), []);

  // El historial de otras cargas: recién cuando se abre el desplegable.
  const [quiereHistorial, setQuiereHistorial] = useState(false);
  const historial = usePedido<{ cargas: OtraCargaVip[] }>(enDatos && quiereHistorial, `${v}|${vueltaEstado}`,
    () => clientesVipEtapa6Api.cargas(), e("historial"));
  const abrirHistorial = useCallback(() => setQuiereHistorial(true), []);

  // La composición de un grupo: al abrir su ventana, una vez por grupo, mes, filtro, versión y vuelta de la persona
  // (hasta 20 guardadas). `pedidas` son las que están en camino: una que salió de lo guardado, o que falló, se vuelve a
  // pedir al abrirla.
  const [composiciones, setComposiciones] = useState<ReadonlyMap<string, Vista<ComposicionDelGrupoVip>>>(() => new Map());
  const guardadas = useRef(composiciones);
  useLayoutEffect(() => { guardadas.current = composiciones; });
  const pedidas = useRef(new Set<string>());
  const versionDeLaComposicion = `${version}.${vueltaPersona}`;
  const claveDeComposicion = useCallback((g: GrupoParaComponer) => claveDelGrupo(g, versionDeLaComposicion), [versionDeLaComposicion]);
  const textoDelError = e("composicion");
  const pedirComposicion = useCallback((g: GrupoParaComponer, otraVez = false) => {
    const clave = claveDeComposicion(g);
    const ya = guardadas.current.get(clave);
    if (pedidas.current.has(clave) || (ya && !ya.error && !otraVez)) return;
    pedidas.current.add(clave);
    clientesVipEtapa6Api.composicion(g.clave, g.mes, g.filtro ? aParametros(g.filtro) : {})
      .then(({ data }) => setComposiciones((m) => guardarRespuesta(m, clave, { datos: data, alDia: true, error: null, status: 200, pidiendo: false })))
      .catch((err) => {
        setComposiciones((m) => guardarRespuesta(m, clave, {
          datos: null, alDia: false, error: extractErrorDetail(err, textoDelError), status: statusDe(err), pidiendo: false }));
      })
      .finally(() => { pedidas.current.delete(clave); });
  }, [claveDeComposicion, textoDelError]);

  // «Volver a calcular» un cálculo que falló (Selección o Loyalty): lo lanza y vuelve a mirar (mientras calcula, solo).
  const recalcular = useCallback(async (que: "seleccion" | "loyalty") => {
    await clientesVipEtapa6Api.recalcular(que);
    if (que === "seleccion") setVueltaSel((n) => n + 1);
    else setVueltaLoy((n) => n + 1);
  }, []);

  return {
    peso, reintentarPeso, seleccion, reintentarSeleccion, loyalty, reintentarLoyalty, salesforce, recargarSalesforce,
    estado, marcaPropia, reintentarEstado, abrirOtrosDatos, historial, abrirHistorial, composiciones, pedirComposicion, claveDeComposicion,
    despuesDeOtraCarga, recalcular,
  };
}

export type Etapa6 = ReturnType<typeof useEtapa6>;
