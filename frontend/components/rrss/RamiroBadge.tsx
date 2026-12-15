"use client";
import { clsx } from "clsx";
import RetratoPixel from "@/components/escuadron/RetratoPixel";

/** Ramiro, el tester del Escuadrón Lechuza, que es quien revisa las placas.
 *
 *  Su cara de la oficina en la baldosita violeta de siempre: es lo que lo hace
 *  encajar al lado del título de la pantalla y en la barra de progreso.
 *  Mientras trabaja (`trabajando`), la baldosita late despacio; si la persona
 *  pidió menos movimiento, se queda quieta y no se pierde nada (al lado siempre
 *  hay un texto que dice qué está haciendo).
 *
 *  La cara es de 16×16 pixeles: se agranda en múltiplos de 16 para que no se
 *  deforme ningún pixel. */
export default function RamiroBadge({ trabajando = false, size = 44 }: { trabajando?: boolean; size?: number }) {
  const cara = Math.max(16, Math.floor((size * 0.8) / 16) * 16);
  return (
    <div
      className={clsx(
        "rounded-2xl flex items-center justify-center shrink-0 transition-colors",
        trabajando ? "bg-violet-500/15 animate-pulse motion-reduce:animate-none" : "bg-violet-500/10",
      )}
      style={{ width: size, height: size }}
      title="Ramiro"
    >
      <RetratoPixel clave="ramiro" tamano={cara} />
    </div>
  );
}
