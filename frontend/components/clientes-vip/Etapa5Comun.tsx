"use client";
// Lo que comparten las partes de la etapa 5 de Clientes VIP (23/12/2026, tarjeta #19): las claves de lo que se pide
// (así dos partes que piden lo mismo son un solo pedido y al volver no se pide de nuevo), el «Acá va» del servidor con
// qué falta, quién lo pasa y cómo (y, para quien carga, el botón que abre «Cargar archivo» ya en su modo), cómo se
// dice un pedido que espera (503: sin rojo, se vuelve a pedir solo), uno que no está para ese mes (409: la explicación
// del servidor, sin rojo) o uno que falló, «menos de 10 clientes» en lugar de un monto, y las líneas de estado de las
// dos herramientas nuevas en la entrada (de lo ya guardado: nada nuevo).
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { FileUp, Loader2 } from "lucide-react";
import {
  claveE5, esDeUnServidorViejo, esGrupoChico, lineasDeEstadoE5, tituloDelAcaVa, type AcaVaDelServidor, type DiasVip, type GrupoChico,
  type OfertasVip, type OportunidadesVip, type RespuestaE5,
} from "@/lib/clientes-vip/etapa5";
import { numero } from "@/lib/clientes-vip/tipos";
import type { Traducir } from "@/lib/clientes-vip/filtro";
import { textoServidor } from "@/lib/clientes-vip/textos";
import { useVip, type ModoDeCarga } from "./ProveedorVip";
import { AcaVa, Estimacion } from "./Gestion";
import { CAJA, EncabezadoDeCaja } from "./Piezas";

export const NOTA = "text-slate-500 dark:text-slate-400";
export const LINK = "font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]";
/** Una fila de una lista en caja (las cargas externas). */
export const CAJA_FILA = "flex flex-wrap items-start gap-3 px-4 py-3 sm:px-5";

/** El traductor tipado como el resto de Clientes VIP. */
export function useT(): Traducir {
  const { t } = useTranslation();
  return t as unknown as Traducir;
}

/** Las claves de los pedidos de la etapa 5 con el mes, el filtro y la vuelta de ahora. */
export function useClavesE5() {
  const { mes, claveA, vueltaE5, versionAcciones } = useVip();
  return {
    dias: claveE5("dias", { mes, version: vueltaE5 }),
    ofertas: claveE5("ofertas", { mes, filtro: claveA, version: vueltaE5 }),
    oportunidades: claveE5("oportunidades", { mes, filtro: claveA, version: vueltaE5 }),
    estados: claveE5("estados", { mes, filtro: claveA, version: vueltaE5 }),
    margen: (contra: string, categoria?: string | null) => claveE5("margen", { mes, extra: categoria ? `${contra}:${categoria}` : contra, version: vueltaE5 }),
    // El cierre «con acciones» cambia con cada acción registrada, corregida o anulada.
    escenarios: (alcance: number | null) => claveE5("escenarios", { extra: alcance ?? "", version: `${vueltaE5}.${versionAcciones}` }),
    categoria: (c: string) => claveE5("categoria", { mes, extra: c, version: vueltaE5 }),
    externos: claveE5("externos", { version: vueltaE5 }),
    cliente: (id: number) => claveE5("cliente", { extra: id, version: vueltaE5 }),
  };
}

/** Las líneas de estado de «Días y canal» y «Oportunidades» con lo que ya llegó (si no se abrieron, sin línea). */
export function useLineasE5(): { dias: string | null; oportunidades: string | null } {
  const { e5 } = useVip();
  const t = useT();
  const k = useClavesE5();
  const datos = <T,>(clave: string) => (e5.get(clave) as RespuestaE5<T> | undefined)?.datos ?? null;
  return lineasDeEstadoE5(t, {
    dias: datos<DiasVip>(k.dias), ofertas: datos<OfertasVip | GrupoChico>(k.ofertas),
    oportunidades: datos<OportunidadesVip | GrupoChico>(k.oportunidades), numero,
  });
}

/** El botón que abre «Cargar archivo» ya en su modo (solo para quien tiene el permiso de carga). */
export function BotonCargar({ modo, texto }: { modo: ModoDeCarga; texto?: string }) {
  const { carga, abrirCarga } = useVip();
  const t = useT();
  if (!carga) return null;
  return (
    <button type="button" onClick={() => abrirCarga(modo)}
            className="mt-3 inline-flex min-h-[44px] items-center gap-2 rounded-md border border-slate-300 bg-white px-3 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px]">
      <FileUp size={15} aria-hidden /> {texto ?? t("clientesVip.herramientas.encabezado.cargar")}
    </button>
  );
}

/** El «Acá va» que manda el servidor, con la misma marca que los de la etapa 1 (Gestion.AcaVa): lo que va (de título),
 *  qué falta, quién lo pasa y cómo; y el botón de carga. */
export function AcaVaE5({ a, modo, boton, compacto = false, children }: {
  a: AcaVaDelServidor; modo?: ModoDeCarga; boton?: string; compacto?: boolean; children?: ReactNode
}) {
  const t = useT();
  return (
    <AcaVa marca={t("clientesVip.etapa5.acaVa")} titulo={tituloDelAcaVa(a.aca_va)} compacto={compacto}
           pie={<>
             <span className="font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.falta")}</span> {a.falta}
             {" · "}<span className="font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.loPasa")}</span> {a.quien}
             {a.como ? <>{" · "}<span className="font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.etapa5.como")}</span> {a.como}</> : null}
           </>}
           despues={modo ? <BotonCargar modo={modo} texto={boton} /> : undefined}>
      {children}
    </AcaVa>
  );
}

/** Un monto o, si no está, por qué: «menos de 10 clientes» (lo de siempre: una parte chica), «sin dato» o «sin medir»
 *  (`sinMonto`). Nunca un 0 ni una raya que se lea como cero. Antes decía «menos de 10 clientes» para cualquier null
 *  (la prueba de Fidelidad, 23/12/2026). */
export function MontoOChico({ valor, formato, sinMonto }: {
  valor: number | null | undefined; formato: (n: number) => string; sinMonto?: string
}) {
  const t = useT();
  if (valor === null || valor === undefined || !Number.isFinite(valor)) {
    return <span className={`whitespace-nowrap text-xs ${NOTA}`}>{sinMonto ?? t("clientesVip.etapa5.menosDe10")}</span>;
  }
  return <>{formato(valor)}</>;
}

/** Dos o tres opciones para ver lo mismo de otra forma (el mes o los 12 meses; contra el año o el mes anterior;
 *  clientes o cambio en la venta): botones con aria-pressed en un grupo, no pestañas (no hay paneles que mover con las
 *  flechas: cambia lo de abajo). */
export function Alternar<K extends string>({ opciones, valor, onCambio, etiqueta, texto }: {
  opciones: readonly K[]; valor: K; onCambio: (k: K) => void; etiqueta: string; texto: (k: K) => string
}) {
  return (
    <div className="inline-flex gap-1 rounded-lg bg-slate-100 p-0.5 dark:bg-slate-800" role="group" aria-label={etiqueta}>
      {opciones.map((k) => (
        <button key={k} type="button" aria-pressed={valor === k} onClick={() => onCambio(k)}
                className={`min-h-[36px] rounded-md px-3 text-xs ${valor === k ? "bg-white font-medium text-slate-900 shadow-sm dark:bg-slate-900 dark:text-slate-100" : "text-slate-600 dark:text-slate-300"}`}>
          {texto(k)}
        </button>
      ))}
    </div>
  );
}

/** La señal de que una tabla sigue a la derecha (en el celular): el borde de la derecha se esfuma y, abajo, el aviso
 *  (solo en pantallas chicas). */
export function TablaQueSigue({ children, minimo }: { children: ReactNode; minimo?: string }) {
  const t = useT();
  return (
    <div>
      <div className="relative">
        <div className="overflow-x-auto">{children}</div>
        {minimo && <div aria-hidden className="pointer-events-none absolute inset-y-0 right-0 w-6 bg-gradient-to-l from-white dark:from-slate-900 sm:hidden" />}
      </div>
      {minimo && <p className={`mt-1 text-xs sm:hidden ${NOTA}`}>{t("clientesVip.etapa5.hayMas")}</p>}
    </div>
  );
}

/** El aviso de que el trabajo aparte está armando lo nuevo (después de una carga): lo de la etapa 5 se actualiza solo. */
export function AvisoDelTrabajo() {
  const { trabajoE5 } = useVip();
  const t = useT();
  if (!trabajoE5) return null;
  return (
    <p role="status" className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-200">
      <Loader2 size={15} className="shrink-0 animate-spin text-slate-500" aria-hidden />{t("clientesVip.etapa5.armando")}
    </p>
  );
}

/** Lo que se dice mientras un pedido no está: cargando, «se está preparando» (vuelve solo), la explicación de un 409
 *  o un 404 (sin rojo) o el error con «Reintentar». `children`: lo que va cuando llegó. */
export function SegunElPedido<T>({ p, children, alto = "py-10" }: {
  p: { r: RespuestaE5<T> | null; cargando: boolean; reintentar: () => void }; children: (datos: T) => ReactNode; alto?: string
}) {
  const t = useT();
  if (p.r?.datos) return <>{children(p.r.datos)}</>;
  if (p.cargando || !p.r) return <div className={`${alto} flex justify-center`}><Loader2 className="animate-spin text-slate-400" size={20} aria-label={t("clientesVip.etapa5.cargando")} /></div>;
  if (p.r.espera) {
    return <p role="status" className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-200">{p.r.error} {t("clientesVip.herramientas.reintentaSolo")}</p>;
  }
  if (esDeUnServidorViejo(p.r)) {
    return <p role="status" className={`text-sm ${NOTA}`}>{t("clientesVip.etapa5.servidorViejo")}</p>;
  }
  if (p.r.explicacion) {
    return (
      <div role="status" className="rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-200">
        <p>{p.r.error}</p>
        <button type="button" onClick={p.reintentar} className={`mt-1 text-sm ${LINK}`}>{t("clientesVip.etapa5.volverAProbar")}</button>
      </div>
    );
  }
  return (
    <p role="alert" className="text-sm text-red-700 dark:text-red-400">
      {p.r.error} <button type="button" onClick={p.reintentar} className="font-medium underline underline-offset-2">{t("clientesVip.herramientas.encabezado.reintentar")}</button>
    </p>
  );
}

/** Una caja con título, la etiqueta «Estimación» si va y la regla al pie. Con `reglaClave` (el código que manda el
 *  servidor al lado de una regla fija), la regla va en el idioma de la pantalla. */
export function Caja({ id, titulo, sub, estimacion = false, regla, reglaClave, children, className = "" }: {
  id?: string; titulo: ReactNode; sub?: ReactNode; estimacion?: boolean; regla?: ReactNode; reglaClave?: string | null
  children: ReactNode; className?: string
}) {
  const t = useT();
  if (typeof regla === "string") regla = textoServidor(t, regla, reglaClave);
  // Estética de tablero (28/12/2026): «Cómo se calcula» ya no va al pie, a la vista: va detrás de ⓘ, con lo que
  // explica la caja (Ivan: «nada de párrafos explicativos largos a la vista»).
  const explica = sub || regla ? (
    <span className="block space-y-1.5">
      {sub && <span className="block">{sub}</span>}
      {regla && <span className="block"><span className="font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.etapa5.comoSeCalcula")}</span> {regla}</span>}
    </span>
  ) : undefined;
  return (
    <section id={id} className={`${CAJA} flex min-w-0 scroll-mt-28 flex-col p-4 sm:p-5 ${className}`}>
      <EncabezadoDeCaja titulo={titulo} sub={explica} derecha={estimacion ? <Estimacion /> : undefined} />
      <div className="mt-4 min-w-0 flex-1">{children}</div>
    </section>
  );
}

/** El aviso de una parte que no se filtra (la venta por día y el margen vienen sin clientes). */
export function SinFiltrar({ aviso, clave }: { aviso: string; clave?: string | null }) {
  const t = useT();
  return (
    <p role="note" className="rounded-md border border-[#2a78d6]/40 bg-[#2a78d6]/5 px-4 py-2.5 text-sm text-slate-700 dark:text-slate-200">{textoServidor(t, aviso, clave)}</p>
  );
}

/** El grupo del filtro con menos de 10 clientes: el aviso del servidor, sin montos. */
export function AvisoGrupoChico({ g }: { g: GrupoChico }) {
  const t = useT();
  return <p role="status" className={`${CAJA} p-5 text-sm text-slate-700 dark:text-slate-200`}>{textoServidor(t, g.aviso, g.aviso_clave)}</p>;
}

export { esGrupoChico };
