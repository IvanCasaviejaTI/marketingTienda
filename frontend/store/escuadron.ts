"use client";
import { create } from "zustand";
import { escuadronApi } from "@/lib/api";
import { DICHOS, MAX_MENSAJE, dichoDeError, historialParaElServidor, leerRespuesta, type Mensaje } from "@/lib/escuadron/chat";

/**
 * Las conversaciones con el Escuadrón (14/12/2026; antes, la de Clara): una
 * por integrante, en memoria, sin `persist`. Se van al recargar o cerrar la
 * pestaña, o con «Borrar la conversación»: no se guarda lo que se habló (en
 * la base queda solo el uso de la IA).
 */

interface EstadoDeLasConversaciones {
  /** La conversación con cada uno, por su clave. */
  conversaciones: Record<string, Mensaje[]>;
  /** Con quién hay un pedido en curso (de a uno por vez). */
  enviandoA: string | null;
  /** Algo que dice el integrante sin la IA (el saludo): se muestra, pero no viaja en el historial. */
  decirLocal: (agente: string, texto: string) => void;
  /** Le manda lo que escribió la persona y lee la respuesta a medida que llega. Al terminar, si contestó. */
  enviar: (agente: string, texto: string) => Promise<boolean>;
  /**
   * Corta el pedido en curso (la persona tocó Parar o cerró la ventana):
   * queda lo que llegó, marcado. Lo suelta enseguida: lo que le queda por
   * cerrar no frena al pedido siguiente.
   */
  cortar: () => void;
  /** Borra la conversación con ese integrante. */
  borrar: (agente: string) => void;
}

/** Un pedido entero no espera más que esto (el servidor corta a los 40 s). */
const ESPERA_TOTAL_MS = 45_000;

/** Un pedido: cada uno con lo suyo, así uno que se está cerrando no toca al siguiente. */
type Pedido = { ctrl: AbortController; cortadoPorLaPersona: boolean };

let siguienteId = 1;
let enCurso: Pedido | null = null;

export const useEscuadron = create<EstadoDeLasConversaciones>((set, get) => {
  const de = (agente: string) => get().conversaciones[agente] ?? [];
  const poner = (agente: string, cambio: (mensajes: Mensaje[]) => Mensaje[]) =>
    set((s) => ({ conversaciones: { ...s.conversaciones, [agente]: cambio(s.conversaciones[agente] ?? []) } }));

  return {
    conversaciones: {},
    enviandoA: null,

    decirLocal: (agente, texto) =>
      poner(agente, (ms) => [...ms, { id: siguienteId++, rol: "integrante", texto, origen: "local", estado: "listo" }]),

    enviar: async (agente, texto) => {
      const mensaje = texto.trim().slice(0, MAX_MENSAJE);
      if (!mensaje || get().enviandoA) return false;
      const pregunta: Mensaje = { id: siguienteId++, rol: "persona", texto: mensaje };
      const conPregunta = [...de(agente), pregunta];
      const historial = historialParaElServidor(conPregunta);
      const idRespuesta = siguienteId++;
      poner(agente, () => [...conPregunta, { id: idRespuesta, rol: "integrante", texto: "", estado: "llegando" }]);
      set({ enviandoA: agente });

      const cambiar = (cambio: (m: Mensaje) => Mensaje) =>
        poner(agente, (ms) => ms.map((m) => (m.id === idRespuesta ? cambio(m) : m)));
      // Un error: si no había dicho nada, su mensaje pasa a ser el error (dicho
      // por la pantalla, no viaja); si ya había empezado, queda lo dicho
      // (cortado) y el error va aparte.
      const conError = (dicho: string) =>
        poner(agente, (ms) => {
          const respuesta = ms.find((m) => m.id === idRespuesta);
          if (respuesta?.texto.trim()) {
            return [
              ...ms.map((m) => (m.id === idRespuesta ? { ...m, estado: "cortado" as const } : m)),
              { id: siguienteId++, rol: "integrante" as const, texto: dicho, origen: "local" as const, estado: "listo" as const },
            ];
          }
          return ms.map((m) => (m.id === idRespuesta ? { ...m, texto: dicho, origen: "local" as const, estado: "listo" as const } : m));
        });

      const pedido: Pedido = { ctrl: new AbortController(), cortadoPorLaPersona: false };
      enCurso = pedido;
      const { ctrl } = pedido;
      const tope = setTimeout(() => ctrl.abort(), ESPERA_TOTAL_MS);
      let termino = false;
      try {
        const r = await escuadronApi.hablar(agente, { mensaje, historial }, ctrl.signal);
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
          termino = true;
          conError(dichoDeError(r.status, detalle));
          return false;
        }
        const lector = r.body?.getReader();
        if (!lector) throw new Error("La respuesta llegó sin cuerpo");
        const final = await leerRespuesta(lector, (pedazo) => cambiar((m) => ({ ...m, texto: m.texto + pedazo })));
        termino = true;
        if (final.como === "fin") {
          // Si buscó en internet, las páginas que citó quedan con su respuesta.
          cambiar((m) => ({ ...m, estado: final.cortada ? "cortado" : "listo", ...(final.fuentes ? { fuentes: final.fuentes } : {}) }));
          return true;
        }
        // Un error del servidor con el stream abierto, o se cerró sin «fin»: se cortó en el camino.
        conError(DICHOS.seMeCorto);
        return false;
      } catch {
        if (termino) return false;
        if (pedido.cortadoPorLaPersona) {
          // Queda lo que llegó, marcado; si no había llegado nada, no queda nada.
          poner(agente, (ms) =>
            ms.flatMap((m) => (m.id !== idRespuesta ? [m] : m.texto.trim() ? [{ ...m, estado: "cortado" as const }] : [])));
          return false;
        }
        // Se pasó del tiempo, o no llegó al servidor.
        conError(ctrl.signal.aborted ? DICHOS.seMeCorto : dichoDeError(null));
        return false;
      } finally {
        clearTimeout(tope);
        // Si la persona lo cortó, ya se soltó en `cortar` (y puede haber otro en curso).
        if (enCurso === pedido) {
          enCurso = null;
          set({ enviandoA: null });
        }
      }
    },

    cortar: () => {
      const pedido = enCurso;
      if (!pedido) return;
      enCurso = null;
      pedido.cortadoPorLaPersona = true;
      pedido.ctrl.abort();
      set({ enviandoA: null });
    },

    borrar: (agente) => {
      if (get().enviandoA === agente) get().cortar();
      set((s) => {
        const resto = { ...s.conversaciones };
        delete resto[agente];
        return { conversaciones: resto };
      });
    },
  };
});
