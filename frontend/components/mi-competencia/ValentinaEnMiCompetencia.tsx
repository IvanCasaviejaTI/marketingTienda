"use client";
import { useTranslation } from "react-i18next";
import AyudanteDeLaPantalla from "@/components/escuadron/AyudanteDeLaPantalla";
import { miCompetenciaApi } from "@/lib/api";
import type { Filtro, Orden } from "@/lib/mi-competencia";

// ── Valentina en Mi competencia (Ivan, 15/12/2026: «el asistente de cada uno
// debe ser el que tiene la tarea»). Las campañas de la competencia las sigue
// ella: el comercial le pregunta por las que ve, por qué le aparece una o qué
// hace tal cadena, y quien está habilitado (un admin o escuadron.pedir) le
// puede pedir cambios. La página le pasa lo que se ve (lo suyo o el ejemplo,
// la cadena, el filtro y el orden). El permiso es el de la página, con un tope
// por día bajo (los comerciales no tienen uno de IA). Ver
// backend/app/services/valentina_competencia.py. ─────────────────────────────

export default function ValentinaEnMiCompetencia({ ejemplo, cadena, filtro, orden }: {
  ejemplo: boolean;
  cadena: string | null;
  filtro: Filtro;
  orden: Orden;
}) {
  const { t } = useTranslation();
  return (
    <AyudanteDeLaPantalla
      clave="valentina"
      nombre="Valentina"
      subtitulo={t("miCompetencia.valentina.subtitulo", "Economista del Escuadrón Lechuza · las campañas")}
      inicio={t("miCompetencia.valentina.inicio", "Preguntame por las campañas: «¿por qué me aparece esta?», «¿qué hace Ta-Ta hoy?», «¿cuál es la más fuerte?».")}
      hablar={async (mensaje, historial) =>
        (await miCompetenciaApi.hablarConValentina(mensaje, historial, ejemplo, { cadena, filtro, orden })).data}
    />
  );
}
