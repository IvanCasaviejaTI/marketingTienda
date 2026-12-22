"use client";
// El link a una herramienta de Clientes VIP con el mes y el filtro de ahora (22/12/2026). Reemplaza a los href="#…" de
// la página larga: cada parte vive ahora en su herramienta (lib/clientes-vip/herramientas.ts). El scroll lo maneja el
// marco (al ir, donde empieza la herramienta; al volver con «atrás», donde estaba).
//
// `reemplazar`: desde una ventana (el menú de las herramientas del celular) el link reemplaza el paso de la ventana en
// el historial, así «atrás» después vuelve a la herramienta de antes y no a un paso muerto.
import type { ReactNode } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";

export default function EnlaceVip({ a, ancla, className, children, actual = false, reemplazar = false }: {
  a: Herramienta; ancla?: string; className?: string; children: ReactNode
  /** La herramienta que se está mirando (aria-current="page"). */
  actual?: boolean
  reemplazar?: boolean
}) {
  const params = useSearchParams();
  return (
    <Link href={linkA(a, params.toString(), ancla)} scroll={false} replace={reemplazar} className={className}
          aria-current={actual ? "page" : undefined}>
      {children}
    </Link>
  );
}
