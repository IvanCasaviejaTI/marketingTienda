import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

/**
 * Lo que se ve cuando todavía no hay nada: un ícono, qué va ahí y, si hay, el
 * paso para llenarlo. H-031 (25/11/2026): cada pantalla vacía tenía su estilo
 * (en Campañas, la explicación casi invisible, a 1,5:1). Es el mismo marco que
 * «No tenés acceso» (components/layout/SinAcceso.tsx), en chico, con la letra
 * gris oscura de la ayuda.
 */
export default function PantallaVacia({ icono: Icono, titulo, children, accion }: {
  icono: LucideIcon;
  titulo: string;
  /** Una o dos líneas: qué va acá y cómo se llena. */
  children?: ReactNode;
  /** El botón para dar el paso, si lo hay. */
  accion?: ReactNode;
}) {
  return (
    <div className="mx-auto flex max-w-md flex-col items-center gap-3 px-2 py-10 text-center">
      <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-white text-slate-500 shadow-card ring-1 ring-slate-300 dark:bg-slate-900 dark:text-slate-400 dark:ring-slate-800">
        <Icono className="h-6 w-6" aria-hidden />
      </span>
      <div>
        <p className="text-base font-semibold text-balance text-slate-900 dark:text-slate-100">{titulo}</p>
        {children && <p className="mt-1 text-sm leading-relaxed text-slate-600 dark:text-slate-400">{children}</p>}
      </div>
      {accion}
    </div>
  );
}
