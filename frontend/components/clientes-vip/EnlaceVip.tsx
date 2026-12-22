"use client";
// El link a una herramienta de Clientes VIP con el mes y el filtro de ahora (22/12/2026). Reemplaza a los href="#…" de
// la página larga: cada parte vive ahora en su herramienta (lib/clientes-vip/herramientas.ts). El scroll lo maneja el
// marco (arriba al ir, donde estaba al volver con «atrás»).
import type { ReactNode } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";

export default function EnlaceVip({ a, ancla, className, children, actual = false }: {
  a: Herramienta; ancla?: string; className?: string; children: ReactNode
  /** La herramienta que se está mirando (aria-current="page"). */
  actual?: boolean
}) {
  const params = useSearchParams();
  return (
    <Link href={linkA(a, params.toString(), ancla)} scroll={false} className={className} aria-current={actual ? "page" : undefined}>
      {children}
    </Link>
  );
}
