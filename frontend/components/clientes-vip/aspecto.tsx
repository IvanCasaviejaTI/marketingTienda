// El ícono de cada herramienta de Clientes VIP (22/12/2026), en un solo lugar. Va junto al nombre (siempre escrito: el
// ícono no dice nada solo y lleva aria-hidden), de línea y sin cuadradito detrás, en el color de su familia
// (lib/clientes-vip/aspecto.ts). Una herramienta nueva no compila sin su ícono acá (Record<Herramienta, …>).
//
// Para las que van a sumar las etapas 5 y 6 (lucide-react 0.441 los tiene): Días y canal, CalendarDays; Margen,
// Percent; Escenarios, Telescope; Peso en la tienda, ChartPie; Oportunidades, Lightbulb; Qué ofrecer, Gift; Estados,
// Activity; Qué falta, FileWarning; Otras cargas, FolderUp.
import type { CSSProperties } from "react";
import { ChartColumn, Database, IdCard, LayoutDashboard, Megaphone, Target, UsersRound, type LucideIcon } from "lucide-react";
import { variablesDeTono } from "@/lib/clientes-vip/aspecto";
import type { Herramienta } from "@/lib/clientes-vip/herramientas";

export const ICONO: Record<Herramienta, LucideIcon> = {
  "resumen": LayoutDashboard,
  "analisis": ChartColumn,
  "que-hacer": Target,
  "acciones": Megaphone,
  "perfil": UsersRound,
  "clientes": IdCard,
  "datos": Database,
};

/** Lo que lleva el elemento que toma el color de su herramienta: la marca (globals.css elige claro u oscuro) y las
 *  variables de su familia. Adentro, las clases usan var(--vip-acento) y var(--vip-tenue). */
export function tono(h: Herramienta): { "data-vip-tono": ""; style: CSSProperties } {
  return { "data-vip-tono": "", style: variablesDeTono(h) as CSSProperties };
}
