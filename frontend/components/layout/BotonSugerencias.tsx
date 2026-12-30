"use client";
import Link from "next/link";
import { Lightbulb } from "lucide-react";
import { useTranslation } from "react-i18next";

/**
 * «Sugerencias», arriba del tablero de la agencia (0137, H-082; Ivan: «una
 * sección o botón de Sugerencias donde las agencias puedan dejar
 * comentarios»). Lleva a /sugerencias con la pantalla ya elegida. Para todos
 * está además al pie del menú (components/layout/Sidebar.tsx).
 *
 * En el celular va en su propio renglón (a su ancho): al lado de la
 * explicación del tablero la dejaba en una columna angosta.
 */
export default function BotonSugerencias({ pantalla }: { pantalla: string }) {
  const { t } = useTranslation();
  return (
    <div className="shrink-0 basis-full sm:basis-auto">
      <Link
        href={`/sugerencias?pantalla=${encodeURIComponent(pantalla)}`}
        title={t("sugerencias.botonTableroAyuda")}
        className="btn-secondary inline-flex min-h-[44px] sm:min-h-[40px]"
      >
        <Lightbulb size={16} className="text-brand-600 dark:text-brand-300" aria-hidden />
        {t("sugerencias.botonTablero")}
      </Link>
    </div>
  );
}
