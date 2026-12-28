"use client";
// Las piezas chicas de la etapa 6 de Clientes VIP (22/12/2026), con la biblioteca de Lucía: nada debajo de 12 px ni en
// mayúsculas espaciadas, el estado como puntito y palabra (nunca un fondo pastel), el rojo solo para un error de
// verdad y el «Acá va» que dice qué falta y quién lo pasa (el texto del servidor, tal cual). Las usan Selección,
// Loyalty, el peso en la tienda, la composición de un grupo y «Otros datos».
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Loader2, RotateCw } from "lucide-react";
import type { ColorDelPunto, QueMostrar } from "@/lib/clientes-vip/etapa6";
import { textoServidor, type ParamsServidor } from "@/lib/clientes-vip/textos";
import type { Traducir } from "@/lib/clientes-vip/filtro";

export const NOTA = "text-slate-500 dark:text-slate-400";
export const TEXTO = "text-slate-700 dark:text-slate-200";
export const FUERTE = "text-slate-900 dark:text-slate-100";
/** El botón secundario chico (blanco con borde), de 44 px en el celular y 36 en la notebook. */
export const BOTON_CHICO = "inline-flex min-h-[44px] items-center gap-1.5 whitespace-nowrap rounded-md border border-slate-300 bg-white px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px]";
/** Un link que es un botón (dentro de un texto): el azul de la marca (#0047BA, 8:1 sobre blanco; antes #2a78d6, 4,42:1,
 *  debajo del mínimo para texto chico) y en oscuro el de los links (#7AA2F7, 6,9:1). */
export const LINK = "font-medium text-[#0047BA] underline-offset-2 hover:underline dark:text-[#7AA2F7]";

const PUNTO: Record<ColorDelPunto, string> = {
  gris: "bg-slate-400 dark:bg-slate-500",
  verde: "bg-emerald-600 dark:bg-emerald-400",
  ambar: "bg-amber-500 dark:bg-amber-400",
  rojo: "bg-red-600 dark:bg-red-400",
};

/** Un estado: puntito y palabra (Lucía, regla 8). */
export function PuntoYPalabra({ color, palabra }: { color: ColorDelPunto; palabra: string }) {
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-sm ${TEXTO}`}>
      <span aria-hidden className={`inline-block h-2 w-2 shrink-0 rounded-full ${PUNTO[color]}`} />
      {palabra}
    </span>
  );
}

/** El aspecto del rótulo «Estimación»: uno solo en toda Clientes VIP (Gestion.tsx, `Estimacion`, usa el mismo). */
export const ROTULO_ESTIMACION = "inline-flex shrink-0 items-center rounded-md border border-amber-400 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:border-amber-500/70 dark:text-amber-300";

/** «Estimación»: lo inferido o estimado, bien visible, sin mayúsculas espaciadas (va con la regla al pie). */
export function RotuloEstimacion() {
  const { t } = useTranslation();
  return <span className={ROTULO_ESTIMACION}>{t("clientesVip.estimacion")}</span>;
}

/** El lugar de lo que todavía no tiene su dato: el texto del servidor («Acá va: falta…; lo pasa…») y, si se puede
 *  hacer algo (cargar el archivo), el botón. Con `clave` (el código de un texto fijo), en el idioma de la pantalla; sin
 *  ella, el castellano del servidor (textos.ts). `compacto`: una caja más chica; `enLinea`: adentro de una tarjeta,
 *  sin caja (ninguna caja adentro de otra), con la raya punteada al costado. */
export function AcaVaDelServidor({ titulo, texto: delServidor, clave, params, children, compacto = false, enLinea = false, id }: {
  titulo?: string; texto: string; clave?: string | null; params?: ParamsServidor | null; children?: ReactNode; compacto?: boolean
  enLinea?: boolean; id?: string
}) {
  const { t, i18n } = useTranslation();
  // Con `params` (un «Acá va» con meses), los meses van en el idioma de la pantalla.
  const texto = textoServidor(t as unknown as Traducir, delServidor, clave, params, i18n.language);
  if (enLinea) {
    return (
      <div id={id} className="min-w-0 border-l-2 border-dashed border-slate-300 pl-3 dark:border-slate-600">
        {titulo && <p className={`text-sm font-semibold ${FUERTE}`}>{titulo}</p>}
        <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">{texto}</p>
        {children && <div className="mt-2 flex flex-wrap items-center gap-2">{children}</div>}
      </div>
    );
  }
  return (
    <div id={id} className={`min-w-0 rounded-md border-[1.5px] border-dashed border-slate-300 dark:border-slate-700 ${compacto ? "p-3" : "p-5"}`}>
      {titulo && <h3 className={`text-sm font-semibold ${FUERTE}`}>{titulo}</h3>}
      <p className={`${titulo ? "mt-1.5" : ""} text-sm leading-relaxed text-slate-600 dark:text-slate-300`}>{texto}</p>
      {children && <div className="mt-3 flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

/** Lo que dice una herramienta que depende de un cálculo aparte mientras no está lo calculado: trayendo, calculando
 *  (con el ícono de espera, sin rojo), falló (con «Reintentar» y, para quien carga, «Volver a calcular») o el aviso de
 *  lo desactualizado. */
export function EstadoDelCalculo({ que, mensaje, error, onReintentar, onVolverACalcular }: {
  que: QueMostrar | "error"; mensaje?: string | null; error?: string | null; onReintentar?: () => void
  /** Vuelve a lanzar el cálculo que falló (solo quien carga). Mientras se pide, el botón espera. */
  onVolverACalcular?: () => Promise<void>
}) {
  const { t } = useTranslation();
  if (que === "cargando") {
    return <p role="status" className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden />{t("clientesVip.etapa6.trayendo")}</p>;
  }
  if (que === "calculando") {
    return (
      <p role="status" className={`flex items-start gap-2 text-sm ${TEXTO}`}>
        <Loader2 size={15} className="mt-0.5 shrink-0 animate-spin text-slate-500" aria-hidden />
        <span>{mensaje ?? t("clientesVip.etapa6.calculando")} <span className={NOTA}>{t("clientesVip.etapa6.seVuelveAMirar")}</span></span>
      </p>
    );
  }
  if (que === "desactualizado") {
    return (
      <p role="status" className="flex items-start gap-2 text-sm text-amber-800 dark:text-amber-300">
        <Loader2 size={15} className="mt-0.5 shrink-0 animate-spin" aria-hidden />
        <span>{t("clientesVip.etapa6.desactualizado")}</span>
      </p>
    );
  }
  if (que === "fallo" || que === "error") {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-red-700 dark:text-red-400">
        <span className="basis-full sm:basis-auto">{mensaje ?? error}</span>
        {que === "fallo" && onVolverACalcular ? <VolverACalcular hacer={onVolverACalcular} />
          : onReintentar && (
            <button type="button" onClick={onReintentar} className={BOTON_CHICO}>
              <RotateCw size={14} aria-hidden /> {t("clientesVip.etapa6.reintentar")}
            </button>
          )}
      </div>
    );
  }
  return null;
}

/** «Volver a calcular»: lo pide y, si no se pudo, lo dice al lado. */
function VolverACalcular({ hacer }: { hacer: () => Promise<void> }) {
  const { t } = useTranslation();
  const [paso, setPaso] = useState<"quieto" | "pidiendo" | "error">("quieto");
  return (
    <>
      <button type="button" disabled={paso === "pidiendo"} className={BOTON_CHICO}
              onClick={() => { setPaso("pidiendo"); hacer().then(() => setPaso("quieto"), () => setPaso("error")); }}>
        {paso === "pidiendo" ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <RotateCw size={14} aria-hidden />}
        {t("clientesVip.etapa6.volverACalcular")}
      </button>
      {paso === "error" && <span>{t("clientesVip.etapa6.noSeRecalculo")}</span>}
    </>
  );
}

/** Una cifra con su nombre arriba y sus notas abajo (para las filas de tres cifras). Sin caja: la pone quien la usa. */
export function Cifra({ titulo, valor, children }: { titulo: string; valor: ReactNode; children?: ReactNode }) {
  return (
    <div className="min-w-0">
      <p className={`text-xs ${NOTA}`}>{titulo}</p>
      <p className={`mt-1 text-2xl font-semibold ${FUERTE}`}>{valor}</p>
      {children && <div className={`mt-1 space-y-0.5 text-xs leading-relaxed ${NOTA}`}>{children}</div>}
    </div>
  );
}

/** La regla (o el supuesto) al pie: lo que hay que saber para leer el número. */
export function AlPie({ children }: { children: ReactNode }) {
  return <div className={`mt-4 space-y-1 border-t border-slate-100 pt-3 text-xs leading-relaxed dark:border-slate-800 ${NOTA}`}>{children}</div>;
}
