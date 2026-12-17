"use client";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Send, X } from "lucide-react";
import RetratoPixel from "@/components/escuadron/RetratoPixel";
import type { AiTaskUsage } from "@/lib/api";
import { LUGAR_DEL_AYUDANTE, historialDelAyudante } from "@/lib/chat/conversacion";

// ── El ayudante de una pantalla: el botón de abajo a la derecha con la cara de
// quien del Escuadrón tiene esa tarea, y su chat (Ivan, 15/12/2026: «el
// asistente de cada uno debe ser el que tiene la tarea»; uno solo por
// pantalla, lib/chat/conversacion.ts). Es el de Ramiro en RRSS
// (components/rrss/RamiroEnRrss.tsx) con lo de cada uno como props: lo usan
// Valentina en Listas de monitoreo, en Productos Tienda Inglesa y en Mi
// competencia. Si el servidor dice por qué no contesta (el tope del día, sin
// la configuración de la IA), se muestra eso. ──────────────────────────────

export type TurnoDelChat = { role: "user" | "assistant"; content: string };

type Msg = { role: "bot" | "user"; text: string; usage?: AiTaskUsage };

export interface AyudanteDeLaPantallaProps {
  /** La clave del Escuadrón (su cara de la oficina) y su nombre. */
  clave: string;
  nombre: string;
  /** Abajo del nombre: su oficio y qué hace en esta pantalla. */
  subtitulo: string;
  /** Lo que se lee antes de escribirle: qué se le puede preguntar. */
  inicio: string;
  /** Le manda la pregunta con lo que se habló antes; devuelve lo que contesta. */
  hablar: (mensaje: string, historial: TurnoDelChat[]) => Promise<{ respuesta: string; usage?: AiTaskUsage }>;
}

function Puntitos() {
  return (
    <div className="flex h-4 items-center gap-1 px-1">
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:0ms]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:150ms]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:300ms]" />
    </div>
  );
}

export default function AyudanteDeLaPantalla({ clave, nombre, subtitulo, inicio, hablar }: AyudanteDeLaPantallaProps) {
  const { t } = useTranslation();
  const [abierta, setAbierta] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [mensajes, setMensajes] = useState<Msg[]>([]);
  const [pensando, setPensando] = useState(false);
  const escribi = t("ayudante.escribi", "Escribile a {{nombre}}…", { nombre });

  async function enviar() {
    const texto = mensaje.trim();
    if (texto.length < 2 || pensando) return;
    setMensaje("");
    // Lo último de la conversación: la ruta acepta hasta 20 turnos (con más, 422).
    const historial = historialDelAyudante(mensajes);
    setMensajes((prev) => [...prev, { role: "user", text: texto }]);
    setPensando(true);
    try {
      const data = await hablar(texto, historial);
      setMensajes((prev) => [...prev, { role: "bot", text: data.respuesta, usage: data.usage }]);
    } catch (err: unknown) {
      const r = (err as { response?: { status?: number; data?: { detail?: string } } })?.response;
      const generico = t("ayudante.error", "No pude contestar ahora. Probá de nuevo en un rato.");
      const text = r?.status === 429 || r?.status === 503 ? (r.data?.detail ?? generico) : generico;
      setMensajes((prev) => [...prev, { role: "bot", text }]);
    } finally {
      setPensando(false);
    }
  }

  return (
    <div className={`fixed z-[60] flex flex-col items-end gap-3 ${LUGAR_DEL_AYUDANTE}`}>
      {abierta && (
        <div role="dialog" aria-label={nombre}
          className="flex max-h-[min(70vh,calc(100dvh-17rem))] w-80 max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl animate-fade-in dark:border-slate-700 dark:bg-slate-900">
          <div className="flex shrink-0 items-center gap-2.5 bg-brand-600 px-4 py-3">
            <RetratoPixel clave={clave} tamano={36} />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-bold leading-none text-white">{nombre}</p>
              <p className="mt-0.5 text-[10px] text-brand-100">{subtitulo}</p>
            </div>
            <button type="button" onClick={() => setAbierta(false)} aria-label={t("common.close", "Cerrar")} className="shrink-0 text-white/70 hover:text-white">
              <X size={15} />
            </button>
          </div>

          <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50/50 px-3.5 py-3 dark:bg-slate-950/40">
            {mensajes.length === 0 && (
              <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">{inicio}</p>
            )}
            {mensajes.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "rounded-br-sm bg-brand-600 text-white"
                    : "rounded-bl-sm border border-slate-100 bg-white text-slate-700 shadow-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
                }`}>
                  {m.text}
                </div>
                {m.usage && (
                  <p className="mt-1 px-1 text-[10px] text-slate-400 dark:text-slate-500">{m.usage.total_tokens.toLocaleString()} tokens</p>
                )}
              </div>
            ))}
            {pensando && (
              <div className="flex justify-start">
                <div className="rounded-xl rounded-bl-sm border border-slate-100 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"><Puntitos /></div>
              </div>
            )}
          </div>

          <form onSubmit={(e) => { e.preventDefault(); enviar(); }} className="flex gap-2 border-t border-slate-100 px-3.5 py-3 dark:border-slate-800">
            <input value={mensaje} onChange={(e) => setMensaje(e.target.value)} disabled={pensando} maxLength={2000}
              placeholder={escribi} aria-label={escribi}
              className="flex-1 rounded-lg bg-slate-100 px-3 py-2 text-xs text-slate-800 transition-all placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500/30 disabled:opacity-50 dark:bg-slate-800 dark:text-slate-200" />
            <button type="submit" disabled={mensaje.trim().length < 2 || pensando} aria-label={t("ayudante.enviar", "Enviar")}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-600 text-white transition-colors hover:bg-brand-700 disabled:opacity-40">
              <Send size={13} />
            </button>
          </form>
        </div>
      )}

      <button type="button" onClick={() => setAbierta((v) => !v)} title={nombre}
        aria-label={abierta ? t("common.close", "Cerrar") : t("ayudante.abrir", "Hablar con {{nombre}}", { nombre })}
        className="relative flex h-16 w-16 items-center justify-center rounded-full border border-slate-100 bg-white shadow-lg transition-all hover:scale-105 active:scale-95 dark:border-slate-700 dark:bg-slate-800">
        {abierta ? <X size={18} className="text-slate-500" /> : (
          <>
            <RetratoPixel clave={clave} tamano={44} />
            <span className="absolute bottom-1 right-1 h-3 w-3 rounded-full border-2 border-white bg-emerald-500 dark:border-slate-800" />
          </>
        )}
      </button>
    </div>
  );
}
