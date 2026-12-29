import Link from "next/link";
import { Compass } from "lucide-react";
import Margarita from "@/components/layout/Margarita";

/**
 * Una dirección que no existe (un link viejo o mal copiado). H-058, 25/11/2026:
 * se veía el «404 | This page could not be found.» de fábrica, en inglés, en
 * una pantalla blanca y sin salida. Ahora dice qué pasó, en castellano, con la
 * marca y un botón para volver: «Ir al inicio» lleva a /home, que, sin sesión,
 * pasa a la entrada.
 */
export default function NoEncontrada() {
  return (
    <main className="flex min-h-[100dvh] items-center justify-center bg-slate-50 px-4 py-14 dark:bg-slate-950">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center">
        <div className="flex items-center gap-2.5">
          <Margarita className="h-8 w-8" />
          <span className="font-bold text-slate-800 dark:text-slate-100">Core Tienda</span>
        </div>
        <span className="flex h-16 w-16 items-center justify-center rounded-2xl bg-white text-slate-500 shadow-card ring-1 ring-slate-300 dark:bg-slate-900 dark:text-slate-400 dark:ring-slate-800">
          <Compass className="h-7 w-7" aria-hidden />
        </span>
        <div>
          <h1 className="text-xl font-bold text-balance text-slate-900 dark:text-slate-100 sm:text-2xl">
            Esta página no existe
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Puede ser un link viejo o mal copiado. Desde el inicio llegás a todo lo de Core Tienda.
          </p>
        </div>
        <Link
          href="/home"
          className="flex min-h-[48px] w-full items-center justify-center rounded-xl border border-slate-300 bg-white px-4 py-3 text-sm font-semibold text-slate-800 shadow-card transition hover:-translate-y-px hover:shadow-card-hover active:translate-y-0 active:scale-[.99] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
        >
          Ir al inicio
        </Link>
      </div>
    </main>
  );
}
