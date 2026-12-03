"use client";
import { CheckCircle2 } from "lucide-react";
import { armarSecciones, type PermisoDef } from "@/lib/admin/permisos";

/**
 * Las casillas de permisos, como el menú (Ivan, 03/12/2026: «todo tendría que
 * tener sus permisos»): cada sección con sus pantallas y, en cada pantalla,
 * primero la de entrar y abajo lo de adentro. La usan el editor de un usuario
 * y el de un rol. El orden está en lib/admin/permisos.ts.
 */
export default function ListaDePermisos({
  permisos, elegidos, alternar,
}: {
  permisos: PermisoDef[];
  elegidos: Set<string>;
  alternar: (clave: string) => void;
}) {
  const secciones = armarSecciones(permisos);
  return (
    <div className="space-y-5">
      {secciones.map((s) => (
        <section key={s.titulo}>
          <p className="text-[11px] font-bold text-slate-400 dark:text-slate-500 uppercase tracking-wider mb-2">
            {s.titulo}
          </p>
          <div className="space-y-2">
            {s.pantallas.map((p) => (
              <div key={p.nombre} className="rounded-xl border border-slate-200 dark:border-slate-700/70 px-3 py-2.5">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-200 mb-1.5">{p.nombre}</p>
                <div className="space-y-1.5">
                  {p.permisos.map((d, i) => (
                    // Un solo clic en toda la fila (la casilla o el texto) la alterna: el
                    // clic de la casilla sube hasta acá.
                    <div key={d.key} onClick={() => alternar(d.key)}
                      className={`flex items-start gap-3 cursor-pointer group ${i > 0 ? "pl-4" : ""}`}>
                      <button
                        type="button"
                        role="checkbox"
                        aria-checked={elegidos.has(d.key)}
                        aria-label={d.description}
                        className={`mt-0.5 w-4 h-4 rounded border flex items-center justify-center shrink-0 transition-all ${
                          elegidos.has(d.key)
                            ? "bg-brand-600 border-brand-600"
                            : "border-slate-300 group-hover:border-brand-400"
                        }`}
                      >
                        {elegidos.has(d.key) && <CheckCircle2 size={11} className="text-white" />}
                      </button>
                      <span className="min-w-0">
                        <span className="block text-xs text-slate-700 dark:text-slate-300 leading-snug">{d.description}</span>
                        <span className="block text-[10px] text-slate-400 dark:text-slate-500 font-mono">{d.key}</span>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
