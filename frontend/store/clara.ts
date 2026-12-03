"use client";
import { create } from "zustand";
import { claraApi } from "@/lib/api";
import { DICHOS, dichoDeError } from "@/lib/clara/dichos";
import { MAX_MENSAJE, historialParaClara, leerRespuesta, type MensajeClara } from "@/lib/clara/eventos";

/**
 * La conversación con Clara (02/12/2026): en memoria, sin `persist`. Se va al
 * recargar o cerrar la pestaña, o con «Borrar la conversación»: no se guarda
 * ni el audio ni lo que se habló (en la base queda solo el uso de la IA).
 */

/** Lo que el pedido le va contando a la página: para la voz, la cara y los estados. */
export type AvisosDelPedido = {
  porVoz: boolean;
  /** Llegó un pedazo de la respuesta. */
  alTexto: (delta: string) => void;
  /** La respuesta terminó (cortada: se quedó sin tokens o sin tiempo). */
  alFin: (info: { cortada: boolean; motivo: string | null }) => void;
  /** Falló: lo que tiene que decir Clara, el código HTTP (null si no llegó) y si ya había empezado a contestar. */
  alError: (dicho: string, info: { estado: number | null; yaHabiaDicho: boolean }) => void;
};

interface EstadoDeLaConversacion {
  mensajes: MensajeClara[];
  /** Hay un pedido en curso. */
  enviando: boolean;
  /** Algo que dice Clara sin la IA (el saludo, un aviso): se muestra, pero no viaja en el historial. */
  decirLocal: (texto: string) => void;
  /** Le manda a Clara lo que dijo o escribió la persona y lee la respuesta a medida que llega. */
  enviar: (texto: string, avisos: AvisosDelPedido) => Promise<void>;
  /**
   * Corta el pedido en curso (la persona tocó Callar o se fue): queda lo que
   * llegó, marcado. Lo suelta enseguida (`enviando` pasa a false ya): lo que
   * le queda por cerrar no frena al pedido siguiente ni le habla a la página.
   */
  cortar: () => void;
  /** Borra la conversación. */
  borrar: () => void;
}

/** Un pedido entero no espera más que esto (el servidor corta a los 40 s). */
const ESPERA_TOTAL_MS = 45_000;

/** Un pedido: cada uno con lo suyo, así uno que se está cerrando no toca al siguiente. */
type Pedido = { ctrl: AbortController; cortadoPorLaPersona: boolean };

let siguienteId = 1;
let enCurso: Pedido | null = null;

export const useClara = create<EstadoDeLaConversacion>((set, get) => ({
  mensajes: [],
  enviando: false,

  decirLocal: (texto) =>
    set((s) => ({ mensajes: [...s.mensajes, { id: siguienteId++, rol: "clara", texto, origen: "local", estado: "listo" }] })),

  enviar: async (texto, avisos) => {
    const mensaje = texto.trim().slice(0, MAX_MENSAJE);
    if (!mensaje || get().enviando) return;
    const pregunta: MensajeClara = { id: siguienteId++, rol: "persona", texto: mensaje, porVoz: avisos.porVoz };
    const conPregunta = [...get().mensajes, pregunta];
    const historial = historialParaClara(conPregunta);
    const idRespuesta = siguienteId++;
    set({ mensajes: [...conPregunta, { id: idRespuesta, rol: "clara", texto: "", estado: "llegando" }], enviando: true });

    const cambiar = (cambio: (m: MensajeClara) => MensajeClara) =>
      set((s) => ({ mensajes: s.mensajes.map((m) => (m.id === idRespuesta ? cambio(m) : m)) }));
    // Un error: si Clara no había dicho nada, su mensaje pasa a ser el error
    // (dicho por la pantalla, no viaja); si ya había empezado, queda lo dicho
    // (cortado) y el error va aparte.
    const conError = (dicho: string) =>
      set((s) => {
        const respuesta = s.mensajes.find((m) => m.id === idRespuesta);
        if (respuesta?.texto.trim()) {
          return {
            mensajes: [
              ...s.mensajes.map((m) => (m.id === idRespuesta ? { ...m, estado: "cortado" as const } : m)),
              { id: siguienteId++, rol: "clara" as const, texto: dicho, origen: "local" as const, estado: "listo" as const },
            ],
          };
        }
        return {
          mensajes: s.mensajes.map((m) =>
            m.id === idRespuesta ? { ...m, texto: dicho, origen: "local" as const, estado: "listo" as const } : m),
        };
      });

    const pedido: Pedido = { ctrl: new AbortController(), cortadoPorLaPersona: false };
    enCurso = pedido;
    const { ctrl } = pedido;
    const tope = setTimeout(() => ctrl.abort(), ESPERA_TOTAL_MS);
    let yaDijo = false;
    let termino = false;
    try {
      const r = await claraApi.hablar({ mensaje, historial, por_voz: avisos.porVoz }, ctrl.signal);
      if (!r.ok) {
        let detalle: string | null = null;
        try {
          const cuerpo = await r.json();
          detalle = typeof cuerpo?.detail === "string" ? cuerpo.detail : null;
        } catch {
          // Sin cuerpo (o no es JSON): alcanza con el código.
        }
        // Si mientras tanto lo cortaron, no dice nada: lo resuelve el catch.
        if (ctrl.signal.aborted) throw new Error("Cortado");
        const dicho = dichoDeError(r.status, detalle);
        termino = true;
        conError(dicho);
        avisos.alError(dicho, { estado: r.status, yaHabiaDicho: false });
        return;
      }
      const lector = r.body?.getReader();
      if (!lector) throw new Error("La respuesta llegó sin cuerpo");
      const final = await leerRespuesta(lector, (pedazo) => {
        yaDijo = true;
        cambiar((m) => ({ ...m, texto: m.texto + pedazo }));
        avisos.alTexto(pedazo);
      });
      termino = true;
      if (final.como === "fin") {
        // Si buscó en internet, las páginas que citó quedan con su respuesta.
        cambiar((m) => ({ ...m, estado: final.cortada ? "cortado" : "listo", ...(final.fuentes ? { fuentes: final.fuentes } : {}) }));
        avisos.alFin({ cortada: final.cortada, motivo: final.motivo });
      } else {
        // Un error del servidor con el stream abierto, o se cerró sin «fin»: se cortó en el camino.
        conError(DICHOS.seMeCorto);
        avisos.alError(DICHOS.seMeCorto, { estado: r.status, yaHabiaDicho: yaDijo });
      }
    } catch {
      if (termino) return;
      if (pedido.cortadoPorLaPersona) {
        // Queda lo que llegó, marcado «la cortaste»; si no había llegado nada, no queda nada.
        set((s) => ({
          mensajes: s.mensajes.flatMap((m) =>
            m.id !== idRespuesta ? [m] : m.texto.trim() ? [{ ...m, estado: "cortado" as const }] : []),
        }));
        return;
      }
      // Se pasó del tiempo, o no llegó al servidor.
      const dicho = ctrl.signal.aborted ? DICHOS.seMeCorto : dichoDeError(null);
      conError(dicho);
      avisos.alError(dicho, { estado: null, yaHabiaDicho: yaDijo });
    } finally {
      clearTimeout(tope);
      // Si la persona lo cortó, ya se soltó en `cortar` (y puede haber otro en curso).
      if (enCurso === pedido) {
        enCurso = null;
        set({ enviando: false });
      }
    }
  },

  cortar: () => {
    const pedido = enCurso;
    if (!pedido) return;
    enCurso = null;
    pedido.cortadoPorLaPersona = true;
    pedido.ctrl.abort();
    set({ enviando: false });
  },

  borrar: () => {
    get().cortar();
    set({ mensajes: [] });
  },
}));
