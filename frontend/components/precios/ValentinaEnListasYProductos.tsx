"use client";
import { useTranslation } from "react-i18next";
import AyudanteDeLaPantalla from "@/components/escuadron/AyudanteDeLaPantalla";
import { preciosApi, type LoQueSeVeEnPrecios, type PantallaDeValentina } from "@/lib/api";

// ── Valentina en Listas de monitoreo y en Productos Tienda Inglesa (Ivan,
// 15/12/2026: «te dije que revises todas las herramientas, el asistente de cada
// uno debe ser el que tiene la tarea»). Es la de Precios: contesta sobre las
// listas y el catálogo con lo que hace en Precios (los precios de hoy y de
// antes, los gemelos, la ficha, la búsqueda en vivo). La pantalla le pasa lo
// que se ve (`contexto`); los nombres y los precios los lee ella. Ver
// backend/app/services/valentina_listas_y_tienda.py. Buscar precios y el
// gráfico tienen la suya (ValentinaEnPrecios.tsx). ──────────────────────────

export default function ValentinaEnListasYProductos({ pantalla, contexto }: {
  pantalla: PantallaDeValentina;
  contexto: LoQueSeVeEnPrecios;
}) {
  const { t } = useTranslation();
  const enListas = pantalla === "listas";
  return (
    <AyudanteDeLaPantalla
      clave="valentina"
      nombre="Valentina"
      subtitulo={enListas
        ? t("precios.valentina.enListas.subtitulo", "Economista del Escuadrón Lechuza · tus listas")
        : t("precios.valentina.enProductosTi.subtitulo", "Economista del Escuadrón Lechuza · el catálogo")}
      inicio={enListas
        ? t("precios.valentina.enListas.inicio", "Preguntame por tus listas: «¿qué bajó de precio esta semana?», «¿dónde está más barato lo de esta lista?».")
        : t("precios.valentina.enProductosTi.inicio", "Preguntame por estos productos: «¿a cuánto está en la competencia?», «¿en qué cadenas está relacionado?».")}
      hablar={async (mensaje, historial) =>
        (await preciosApi.hablarConValentina(pantalla, mensaje, historial, contexto)).data}
    />
  );
}
