"use client";
import RetratoPixel from "@/components/escuadron/RetratoPixel";

// Lucía trabajando: su cara, que se mueve despacito, y lo que está haciendo.
// Va en los modales del Convertidor mientras ella escribe las descripciones o
// arma los grupos de variantes. La cara es decorativa: lo que se lee es el texto.
export default function LuciaTrabajando({ texto, tamano = 72 }: { texto: string; tamano?: number }) {
  return (
    <div role="status" className="flex flex-col items-center gap-3 py-8">
      <div className="motion-safe:animate-bounce [animation-duration:1.6s]">
        <RetratoPixel clave="lucia" tamano={tamano} />
      </div>
      <p className="text-xs text-slate-400">{texto}</p>
    </div>
  );
}
