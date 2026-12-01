"use client";
import { create } from "zustand";

/**
 * Las preguntas de «¿seguro?» de la plataforma, adentro de la pantalla y no en
 * la ventanita gris del navegador (H-070). Ivan, 01/12/2026: «la ventanita
 * gris también». Parecía un error del navegador («localhost dice…»), en el
 * celular salía la de Safari, y a quien no la veía le parecía que el botón no
 * hacía nada.
 *
 * Se usa como el confirm() de siempre, pero esperando la respuesta:
 *
 *     if (!(await preguntar({ texto: "¿Borrar a Juan?", si: "Borrar", peligro: true }))) return;
 *
 * La dibuja components/Preguntas.tsx, montado una sola vez en app/layout.tsx.
 */
export interface Pregunta {
  /** Lo que se pregunta: «¿Eliminar a Juan Pérez?». */
  texto: string;
  /** Lo que pasa si sigue, en letra más chica. Opcional. */
  detalle?: string;
  /** El botón de seguir, con el verbo de lo que hace: «Eliminar», «Abrir el mes». */
  si: string;
  /** El de volver atrás. Por defecto, «Volver». */
  no?: string;
  /** Si se pierde algo (borrar, cancelar), el botón de seguir va en rojo. */
  peligro?: boolean;
}

interface EstadoDePreguntas {
  actual: (Pregunta & { responder: (si: boolean) => void }) | null;
}

export const usePreguntas = create<EstadoDePreguntas>(() => ({ actual: null }));

export function preguntar(p: Pregunta): Promise<boolean> {
  return new Promise((resolve) => {
    // Una por vez: si quedaba otra abierta, cuenta como «no».
    usePreguntas.getState().actual?.responder(false);
    let respondida = false;
    usePreguntas.setState({
      actual: {
        ...p,
        responder: (si) => {
          if (respondida) return;
          respondida = true;
          usePreguntas.setState({ actual: null });
          resolve(si);
        },
      },
    });
  });
}
