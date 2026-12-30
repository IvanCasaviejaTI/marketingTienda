// El ícono de cada herramienta de Clientes VIP (22/12/2026), en un solo lugar. Va junto al nombre (siempre escrito: el
// ícono no dice nada solo y lleva aria-hidden), de línea y sin cuadradito detrás, en el color de su familia
// (lib/clientes-vip/aspecto.ts). Una herramienta nueva no compila sin su ícono acá (Record<Herramienta, …>).
//
// Para las que van a sumar las etapas 5 y 6 (lucide-react 0.441 los tiene): Días y canal, CalendarDays; Margen,
// Percent; Escenarios, Telescope; Peso en la tienda, ChartPie; Oportunidades, Lightbulb; Qué ofrecer, Gift; Estados,
// Activity; Qué falta, FileWarning; Otras cargas, FolderUp.
//
// También el aspecto del estado de una acción (esperando, medida o anulada), el mismo en la tarjeta de Acciones de la
// entrada y en la pastilla de cada acción adentro de Acciones: ícono y palabra, nunca solo el color. «Esperando» va en
// el ámbar de los estados; «medida», en el color de Accionar (la familia de Acciones, que la pastilla toma con
// tono("acciones")); «anulada», en gris y, en la barra, hueca: no cuenta.
import type { CSSProperties } from "react";
import {
  Award, Ban, CalendarDays, ChartColumn, ChartGantt, CircleCheck, Clock, Database, IdCard, LayoutDashboard, Lightbulb, ListTree,
  Megaphone, Target,
  UserCheck, UsersRound, type LucideIcon,
} from "lucide-react";
import { variablesDeTono } from "@/lib/clientes-vip/aspecto";
import type { Herramienta } from "@/lib/clientes-vip/herramientas";
import type { EstadoDeAccion } from "@/lib/clientes-vip/tarjetas";

export const ICONO: Record<Herramienta, LucideIcon> = {
  "resumen": LayoutDashboard,
  "analisis": ChartColumn,
  // ¿Qué lo explica? (28/12/2026): la variación, abierta en lo que la arma.
  "que-lo-explica": ListTree,
  // El mes (29/12/2026): lo que pasó en el mes, en una línea de tiempo.
  "el-mes": ChartGantt,
  "dias": CalendarDays,
  "que-hacer": Target,
  "oportunidades": Lightbulb,
  "acciones": Megaphone,
  "perfil": UsersRound,
  "clientes": IdCard,
  // Etapa 6: quiénes serían VIP hoy y Loyalty.
  "seleccion": UserCheck,
  "loyalty": Award,
  "datos": Database,
};

/** Lo que lleva el elemento que toma el color de su herramienta: la marca (globals.css elige claro u oscuro) y las
 *  variables de su familia. Adentro, las clases usan var(--vip-acento) y var(--vip-resto). */
export function tono(h: Herramienta): { "data-vip-tono": ""; style: CSSProperties } {
  return { "data-vip-tono": "", style: variablesDeTono(h) as CSSProperties };
}

/** El estado de una acción: su ícono, el color del ícono y su tramo en la barra partida. «Medida» usa el acento del
 *  elemento con tono() que la contiene. */
export const ESTADO_DE_ACCION: Record<EstadoDeAccion, { icono: LucideIcon; color: string; tramo: string }> = {
  esperando: { icono: Clock, color: "text-amber-600 dark:text-amber-400", tramo: "bg-amber-600 dark:bg-amber-400" },
  medida: { icono: CircleCheck, color: "text-[color:var(--vip-acento)]", tramo: "bg-[color:var(--vip-acento)]" },
  anulada: { icono: Ban, color: "text-slate-500 dark:text-slate-400", tramo: "border border-[color:var(--vip-resto)]" },
};
