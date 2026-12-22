"use client";
import { useCallback, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { preguntar } from "@/store/preguntas";

type Traducir = ReturnType<typeof useTranslation>["t"];

function preguntarDescartar(t: Traducir): Promise<boolean> {
  return preguntar({
    texto: t("calendario.formularioDeTarea.descartarPregunta"),
    detalle: t("calendario.formularioDeTarea.descartarDetalle"),
    si: t("calendario.formularioDeTarea.descartar"),
    no: t("calendario.formularioDeTarea.seguir"),
    peligro: true,
  });
}

/**
 * Que no se pierda lo escrito en un formulario que se abre arriba de la
 * pantalla (H-183, 22/12/2026: en «Nueva tarjeta» y «Crear tarea», «atrás»,
 * la ✕ o tocar afuera borraban todo sin preguntar).
 *
 * Es el mismo arreglo que la entrega de la agencia (H-039, en
 * FormularioEntrega): al abrir se deja un paso en la historia con la misma
 * dirección, con una marca propia; con «atrás»:
 *
 *   - sin nada escrito, cierra como siempre;
 *   - con algo, se vuelve a poner el paso y se pregunta adentro de la
 *     pantalla. Si confirma, se saca el paso y se cierra.
 *
 * Mientras se está guardando (`ocupado`), «atrás» repone el paso y nada más.
 * Recargar o cerrar la pestaña con algo escrito lo frena el navegador
 * (beforeunload). Al cerrarse de otra forma (Crear, Cancelar), si el paso
 * sigue arriba de todo se saca: así el «atrás» siguiente no queda muerto.
 *
 * Con `activo` en false (la ficha del calendario se cerró pero sigue montada,
 * con lo escrito adentro: PanelAccion), se saca el paso y se dejan de
 * escuchar «atrás» y recargar; al volver a abrirse, se ponen de nuevo.
 *
 * Devuelve `cancelar()`: para Cancelar, la ✕, tocar afuera y Escape. Con algo
 * escrito pregunta; si no, cierra.
 */
export function useNoPerderLoEscrito({ hayAlgo, ocupado, alSalir, activo = true }: {
  hayAlgo: boolean;
  ocupado: boolean;
  alSalir: () => void;
  /** Si el formulario está a la vista. Por defecto, sí. */
  activo?: boolean;
}): () => Promise<void> {
  const { t } = useTranslation();
  // Por refs: el efecto de la historia se arma una sola vez (si se armara de
  // nuevo con cada letra, pondría y sacaría pasos de la historia).
  const hayAlgoRef = useRef(hayAlgo);
  const ocupadoRef = useRef(ocupado);
  const alSalirRef = useRef(alSalir);
  const tRef = useRef(t);
  useEffect(() => {
    hayAlgoRef.current = hayAlgo;
    ocupadoRef.current = ocupado;
    alSalirRef.current = alSalir;
    tRef.current = t;
  }, [hayAlgo, ocupado, alSalir, t]);

  useEffect(() => {
    if (!activo) return;
    const alRecargar = (e: BeforeUnloadEvent) => {
      if (!hayAlgoRef.current) return;
      e.preventDefault();
      e.returnValue = "";
    };
    // El paso conserva el estado de Next (history.state) y le suma la marca.
    const marcar = () => window.history.pushState({ ...(window.history.state ?? {}), formTarea: true }, "", window.location.href);
    marcar();
    let saliendo = false;
    let preguntando = false;
    const alVolver = async () => {
      if (saliendo) return;
      // Otro «atrás» mientras pregunta o mientras guarda: se repone el paso y
      // sigue todo como estaba.
      if (preguntando || ocupadoRef.current) { marcar(); return; }
      if (!hayAlgoRef.current) {
        saliendo = true;
        alSalirRef.current();
        return;
      }
      marcar();
      preguntando = true;
      const salir = await preguntarDescartar(tRef.current);
      preguntando = false;
      if (!salir) return;
      saliendo = true;
      window.history.back(); // saca el paso que se volvió a poner
      alSalirRef.current();
    };
    window.addEventListener("beforeunload", alRecargar);
    window.addEventListener("popstate", alVolver);
    return () => {
      window.removeEventListener("beforeunload", alRecargar);
      window.removeEventListener("popstate", alVolver);
      if (!saliendo && window.history.state?.formTarea) window.history.back();
    };
  }, [activo]);

  // Estable (lee todo por refs): quien lo guarde no queda con uno viejo.
  return useCallback(async () => {
    if (ocupadoRef.current) return;
    if (hayAlgoRef.current && !(await preguntarDescartar(tRef.current))) return;
    alSalirRef.current();
  }, []);
}
