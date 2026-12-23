"use client";
// El link a una herramienta de Clientes VIP con el mes y el filtro de ahora (22/12/2026). Reemplaza a los href="#…" de
// la página larga: cada parte vive ahora en su herramienta (lib/clientes-vip/herramientas.ts). El scroll lo maneja el
// marco (al ir, donde empieza la herramienta; al volver con «atrás», donde estaba).
//
// `reemplazar`: desde una ventana (el menú de las herramientas del celular) el link reemplaza el paso de la ventana en
// el historial, así «atrás» después vuelve a la herramienta de antes y no a un paso muerto.
// `tono`: el link toma el color de la familia de su herramienta (components/clientes-vip/aspecto.tsx); adentro, las
// clases usan var(--vip-acento) y var(--vip-resto).
import type { ReactNode } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";
import { tono as tonoDe } from "./aspecto";

export default function EnlaceVip({ a, ancla, className, children, actual = false, reemplazar = false, tono = false }: {
  a: Herramienta; ancla?: string; className?: string; children: ReactNode
  /** La herramienta que se está mirando (aria-current="page"). */
  actual?: boolean
  reemplazar?: boolean
  /** Con el color de la familia de la herramienta. */
  tono?: boolean
}) {
  const params = useSearchParams();
  return (
    <Link href={linkA(a, params.toString(), ancla)} scroll={false} replace={reemplazar} className={className}
          {...(tono ? tonoDe(a) : {})} aria-current={actual ? "page" : undefined}>
      {children}
    </Link>
  );
}
