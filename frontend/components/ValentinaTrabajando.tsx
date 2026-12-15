"use client";
import RetratoPixel from "@/components/escuadron/RetratoPixel";

// Valentina trabajando (la economista del Escuadrón Lechuza: hace lo de
// Precios y Finanzas): su cara, que se mueve despacito, mientras revisa los
// resultados de una búsqueda, busca los gemelos o lee una factura. Es
// decorativa: lo que se lee es el texto de al lado.
export default function ValentinaTrabajando({ tamano = 72 }: { tamano?: number }) {
  return (
    <div className="motion-safe:animate-bounce [animation-duration:1.6s]">
      <RetratoPixel clave="valentina" tamano={tamano} />
    </div>
  );
}
