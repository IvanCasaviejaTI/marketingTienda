"use client";
// El link a una herramienta de Clientes VIP con el mes y el filtro de ahora (22/12/2026). Reemplaza a los href="#…" de
// la página larga. Desde la página única (28/12/2026) cada herramienta es una parte de /clientes-vip
// (lib/clientes-vip/herramientas.ts, ANCLA_DE): el clic común se queda en la página y lleva a la parte (y abre su
// desplegable si lo es) con irAHerramienta; con Ctrl, Cmd, Shift o la rueda, el link se abre como siempre (otra pestaña).
//
// `reemplazar`: desde una ventana el link reemplaza el paso de la ventana en el historial, así «atrás» después vuelve
// a donde estaba y no a un paso muerto.
// `tono`: el link toma el color de la familia de su herramienta (components/clientes-vip/aspecto.tsx); adentro, las
// clases usan var(--vip-acento) y var(--vip-resto).
import type { MouseEvent, ReactNode } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";
import { tono as tonoDe } from "./aspecto";
import { useVip } from "./ProveedorVip";

export default function EnlaceVip({ a, ancla, className, children, actual = false, reemplazar = false, tono = false }: {
  a: Herramienta; ancla?: string; className?: string; children: ReactNode
  /** La herramienta que se está mirando (aria-current="page"). */
  actual?: boolean
  reemplazar?: boolean
  /** Con el color de la familia de la herramienta. */
  tono?: boolean
}) {
  const params = useSearchParams();
  const { irAHerramienta } = useVip();
  const alTocar = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    irAHerramienta(a, { ancla: ancla ?? null });
  };
  return (
    <Link href={linkA(a, params.toString(), ancla)} scroll={false} replace={reemplazar} className={className} onClick={alTocar}
          {...(tono ? tonoDe(a) : {})} aria-current={actual ? "page" : undefined}>
      {children}
    </Link>
  );
}
