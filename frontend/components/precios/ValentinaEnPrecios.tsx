"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslation } from "react-i18next";
import { preciosApi, type AiTaskUsage, type ConversacionDePrecios, type ProductoVivo } from "@/lib/api";
import RetratoPixel from "@/components/escuadron/RetratoPixel";
import { LUGAR_DEL_AYUDANTE } from "@/lib/chat/conversacion";
import { comoMensajeDelChat } from "@/lib/precios/soporte";
import { CADENA_CONFIG } from "@/components/precios/cadenaConfig";
import { X, Send, BarChart3, Sparkles, History, ArrowLeft } from "lucide-react";

// ── Valentina en Precios — la economista del Escuadrón Lechuza, con su cara de
// la oficina. Lo que contesta viene de Claude/ChatGPT por detrás (ver
// backend/app/services/precios_ia.py): el usuario nunca ve esos nombres, solo a
// Valentina respondiendo. ─────────────────────────────────────────────────────

type Contexto = "precios" | "comparison";

type Msg = { role: "bot" | "user"; text: string; usage?: AiTaskUsage };

interface ItemConPrecio {
  id?: string; // solo presente cuando hay checklist para aplicar selección (comparison)
  tienda: string;
  nombre: string;
  precio: number;
  moneda: string;
}

/** Lo que la pantalla de Buscar precios le manda al chat (Valentina como
 *  soporte, 03/12/2026). `n` cambia en cada evento nuevo. */
export type EventoDelChat =
  | { n: number; tipo: "reiniciar" }                       // una búsqueda nueva: conversación nueva
  | { n: number; tipo: "valentina"; texto: string }        // lo que dice Valentina al terminar la búsqueda
  | { n: number; tipo: "cargar"; conversacion: ConversacionDePrecios }; // se volvió a una conversación guardada

interface ValentinaEnPreciosProps {
  context: Contexto;
  termino?: string;
  items?: ItemConPrecio[];
  // context="comparison": los tildados actualmente, para el reporte + input de nuestro precio
  chartItems?: { tienda: string; nombre: string; precio: number; moneda: string }[];
  ourPrice?: number | null;
  ourCurrency?: string | null;
  onApplySeleccion?: (ids: string[]) => void;
  // context="precios": shortcut para abrir el gráfico
  onOpenChart?: () => void;
  // context="precios": la conversación guardada (el historial) y lo que
  // Valentina completa de las cadenas que no habían contestado.
  conversacionId?: number | null;
  cadenas?: string[];
  evento?: EventoDelChat | null;
  onConversacion?: (id: number) => void;
  onItemsNuevos?: (items: ProductoVivo[], completadas: string[]) => void;
}

function TypingDots() {
  return (
    <div className="flex gap-1 items-center h-4 px-1">
      <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce [animation-delay:0ms]" />
      <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce [animation-delay:150ms]" />
      <span className="w-1.5 h-1.5 bg-slate-400 rounded-full animate-bounce [animation-delay:300ms]" />
    </div>
  );
}

function cuando(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("es-UY", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export default function ValentinaEnPrecios({
  context, termino, items, chartItems, ourPrice, ourCurrency, onApplySeleccion, onOpenChart,
  conversacionId, cadenas, evento, onConversacion, onItemsNuevos,
}: ValentinaEnPreciosProps) {
  const router = useRouter();
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  // Valentina dijo algo y todavía no se abrió el chat: punto rojo en su cara.
  const [sinLeer, setSinLeer] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [messages, setMessages] = useState<Msg[]>([]);
  const [loading, setLoading] = useState(false);
  // El historial (solo en Buscar precios): null = cerrado.
  const [historial, setHistorial] = useState<ConversacionDePrecios[] | "cargando" | "error" | null>(null);

  const hayItems = !!items && items.length > 0;
  const enPrecios = context === "precios";
  // Con una conversación que quedó con cadenas pendientes se puede hablar aunque
  // no haya productos (si no contestó ninguna).
  const puedeEscribir = hayItems || (enPrecios && !!conversacionId);
  const reporteItems = context === "comparison" ? chartItems : items;
  const hayParaReporte = !!reporteItems && reporteItems.length > 0;

  // Tip proactivo: en /precios, apenas hay resultados y todavía no se habló
  // con Valentina, le avisamos que puede filtrar la lista por pedido — si no,
  // nadie se entera de que existe esta función salvo que la pruebe por las
  // suyas. Solo una vez (mientras no haya mensajes propios todavía).
  useEffect(() => {
    if (context === "precios" && hayItems && messages.length === 0) {
      setMessages([{
        role: "bot",
        text: '¡Hola! ¿Sabías que puedo filtrarte los productos que me pidas en esta sección? Por ejemplo: "dejame solo los Galaxy A16" o "sacá los que no sean Samsung".',
      }]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [context, hayItems]);

  // Lo que manda la pantalla: una búsqueda nueva (conversación nueva), lo que
  // Valentina dice al terminar o una conversación guardada a la que se volvió.
  // Lo que dice al terminar ya NO abre el chat (H-169, 17/12/2026): tapaba
  // «Ver», la estrellita y «Ver gráfico», y lo que dice (qué cadenas no
  // respondieron) ya está en el cartel amarillo de arriba. Queda el punto rojo
  // en su cara. Volver a una conversación sí abre: ahí la persona la pidió.
  // Se aplica al dibujar, una vez por evento (el patrón de React para
  // ajustar el estado cuando cambia una prop, sin un efecto).
  const [eventoVisto, setEventoVisto] = useState<number | null>(null);
  if (evento && evento.n !== eventoVisto) {
    setEventoVisto(evento.n);
    setHistorial(null);
    if (evento.tipo === "reiniciar") {
      setMessages([]);
    } else if (evento.tipo === "valentina") {
      setMessages((prev) => [...prev, { role: "bot", text: evento.texto }]);
      if (!open) setSinLeer(true);
    } else {
      setMessages((evento.conversacion.mensajes ?? []).map(comoMensajeDelChat));
      setOpen(true);
      setSinLeer(false);
    }
  }

  async function enviar() {
    const texto = mensaje.trim();
    if (!texto || !termino || !puedeEscribir) return;
    const lista = items ?? [];
    setMensaje("");
    setMessages((prev) => [...prev, { role: "user", text: texto }]);
    setLoading(true);
    try {
      const { data } = await preciosApi.consultarIA(
        termino,
        lista.map((it) => ({ tienda: it.tienda, nombre: it.nombre, precio: it.precio, moneda: it.moneda })),
        texto,
        enPrecios ? { conversacion_id: conversacionId ?? null, cadenas: cadenas ?? [] } : undefined,
      );
      if (enPrecios && data.conversacion_id && data.conversacion_id !== conversacionId) onConversacion?.(data.conversacion_id);
      if (data.items_nuevos && data.items_nuevos.length > 0) onItemsNuevos?.(data.items_nuevos, data.completadas ?? []);
      // data.mantener=[] (sin matches) NO debe vaciar la selección actual — un
      // array vacío es "truthy" en JS, así que sin este chequeo explícito de
      // longitud se aplicaría igual y borraría todo lo que el usuario ya tenía
      // tildado por una consulta que no encontró nada.
      if (data.tipo === "seleccion" && data.mantener && data.mantener.length > 0 && onApplySeleccion) {
        const idsAplicados = data.mantener.map((n) => lista[n - 1]?.id).filter((id): id is string => !!id);
        onApplySeleccion(idsAplicados);
      }
      setMessages((prev) => [...prev, { role: "bot", text: data.respuesta, usage: data.usage }]);
    } catch {
      setMessages((prev) => [...prev, { role: "bot", text: "No pude procesar el pedido — probá de nuevo." }]);
    } finally {
      setLoading(false);
    }
  }

  async function generarReporte() {
    if (!reporteItems || reporteItems.length === 0) {
      setMessages((prev) => [...prev, {
        role: "bot",
        text: context === "comparison"
          ? "Tildá algún producto en la lista primero para poder armar el reporte."
          : "Buscá algo con resultados primero para que te pueda armar un reporte.",
      }]);
      return;
    }
    setMessages((prev) => [...prev, { role: "user", text: "Generar reporte" }]);
    setLoading(true);
    try {
      const { data } = await preciosApi.generarReporteIA(reporteItems, ourPrice ?? null, ourCurrency ?? null);
      setMessages((prev) => [...prev, { role: "bot", text: data.reporte, usage: data.usage }]);
    } catch {
      setMessages((prev) => [...prev, { role: "bot", text: "No pude generar el reporte en este momento — probá de nuevo." }]);
    } finally {
      setLoading(false);
    }
  }

  async function verHistorial() {
    if (historial !== null) {
      setHistorial(null);
      return;
    }
    setHistorial("cargando");
    try {
      const { data } = await preciosApi.conversaciones();
      setHistorial(data.conversaciones);
    } catch {
      setHistorial("error");
    }
  }

  // Volver a una conversación: la pantalla la carga y repite esa búsqueda
  // (lo que había quedado pendiente se completa ahí). Lo mismo que el aviso
  // de la campanita.
  function abrirConversacion(id: number) {
    setHistorial(null);
    router.push(`/precios?conversacion=${id}`);
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    enviar();
  }

  const placeholderInicial = hayItems
    ? 'Preguntame algo (ej. "¿cuál es el más barato?") o pedime que filtre la lista.'
    : "Buscá algún producto para que te pueda ayudar.";

  // Abajo a la derecha (en las herramientas no está Don Tino) y, en el teléfono, arriba de la barra de abajo.
  return (
    <div className={`fixed z-[60] flex flex-col items-end gap-3 ${LUGAR_DEL_AYUDANTE}`}>
      {open && (
        <div className="w-80 max-w-[calc(100vw-2rem)] max-h-[min(70vh,calc(100dvh-17rem))] flex flex-col bg-white dark:bg-slate-900 rounded-2xl shadow-xl border border-slate-200 dark:border-slate-700 overflow-hidden animate-fade-in">
          {/* Header */}
          <div className="flex items-center gap-2.5 px-4 py-3 bg-brand-600 shrink-0">
            <RetratoPixel clave="valentina" tamano={36} />
            <div className="flex-1 min-w-0">
              <p className="text-white text-xs font-bold leading-none">Valentina</p>
              <p className="text-brand-100 text-[10px] mt-0.5">
                {context === "comparison" ? "Analizando este gráfico" : historial !== null ? "Tus conversaciones" : "Economista del Escuadrón Lechuza"}
              </p>
            </div>
            {enPrecios && (
              <button
                onClick={verHistorial}
                className="text-white/70 hover:text-white shrink-0"
                title={historial !== null ? "Volver al chat" : "Conversaciones anteriores"}
                aria-label={historial !== null ? "Volver al chat" : "Conversaciones anteriores"}
              >
                {historial !== null ? <ArrowLeft size={15} /> : <History size={15} />}
              </button>
            )}
            <button onClick={() => setOpen(false)} className="text-white/70 hover:text-white shrink-0" aria-label="Cerrar">
              <X size={15} />
            </button>
          </div>

          {/* Historial de conversaciones (Buscar precios) */}
          {historial !== null && (
            <div className="flex-1 overflow-y-auto px-2 py-2 bg-slate-50/50 dark:bg-slate-950/40">
              {historial === "cargando" && (
                <div className="flex justify-center py-6"><TypingDots /></div>
              )}
              {historial === "error" && (
                <p className="text-xs text-amber-600 dark:text-amber-400 text-center py-4">No pude traer tus conversaciones. Probá de nuevo.</p>
              )}
              {Array.isArray(historial) && historial.length === 0 && (
                <p className="text-xs text-slate-400 dark:text-slate-500 text-center py-4">Todavía no tenés conversaciones guardadas.</p>
              )}
              {Array.isArray(historial) && historial.map((c) => (
                <button
                  key={c.id}
                  onClick={() => abrirConversacion(c.id)}
                  className={`w-full text-left rounded-xl px-3 py-2 mb-1.5 border transition-colors ${
                    c.id === conversacionId
                      ? "border-brand-300 dark:border-brand-700 bg-brand-50 dark:bg-brand-950/30"
                      : "border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-brand-300 dark:hover:border-brand-700"
                  }`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-slate-700 dark:text-slate-200 truncate">«{c.termino}»</span>
                    <span className="text-[10px] text-slate-400 shrink-0">{cuando(c.actualizada)}</span>
                  </span>
                  {c.ultimo && <span className="block text-[11px] text-slate-500 dark:text-slate-400 line-clamp-2 mt-0.5">{c.ultimo}</span>}
                  {c.pendientes.length > 0 && (
                    <span className="block text-[10px] text-amber-600 dark:text-amber-400 mt-0.5">
                      Pendiente: {c.pendientes.map((x) => CADENA_CONFIG[x]?.label ?? x).join(", ")}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}

          {/* Body */}
          {historial === null && (
          <div className="flex-1 overflow-y-auto px-3.5 py-3 space-y-2.5 bg-slate-50/50 dark:bg-slate-950/40">
            {messages.length === 0 && (
              <p className="text-xs text-slate-400 dark:text-slate-500 text-center py-4">{placeholderInicial}</p>
            )}

            {messages.map((m, i) => (
              <div key={i} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[85%] px-3 py-2 rounded-xl text-xs leading-relaxed whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-brand-600 text-white rounded-br-sm"
                      : "bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 text-slate-700 dark:text-slate-300 rounded-bl-sm shadow-sm"
                  }`}
                >
                  {m.text}
                </div>
                {m.usage && (
                  <p className="text-[10px] text-slate-400 dark:text-slate-500 mt-1 px-1">
                    {m.usage.total_tokens.toLocaleString()} tokens
                  </p>
                )}
              </div>
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-white dark:bg-slate-900 border border-slate-100 dark:border-slate-800 rounded-xl rounded-bl-sm shadow-sm">
                  <TypingDots />
                </div>
              </div>
            )}
          </div>
          )}

          {/* Footer / acciones */}
          {historial === null && (
            <div className="border-t border-slate-100 dark:border-slate-800 shrink-0">
              <div className="px-3.5 pt-2.5 flex gap-2">
                <button
                  onClick={generarReporte}
                  disabled={loading || !hayParaReporte}
                  className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-xl border border-brand-200 dark:border-brand-800 text-brand-600 dark:text-brand-400 text-xs font-semibold hover:bg-brand-50 dark:hover:bg-brand-950/30 transition-colors disabled:opacity-40"
                >
                  <Sparkles size={13} /> Generar reporte
                </button>
                {context === "precios" && onOpenChart && (
                  <button
                    onClick={onOpenChart}
                    disabled={!hayItems}
                    className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors disabled:opacity-40"
                    title="Ver en gráfico"
                  >
                    <BarChart3 size={13} />
                  </button>
                )}
              </div>
              <form onSubmit={handleSubmit} className="flex gap-2 px-3.5 py-3">
                <input
                  value={mensaje}
                  onChange={(e) => setMensaje(e.target.value)}
                  placeholder={puedeEscribir ? "Preguntame algo o pedime un filtro..." : "Buscá algo primero..."}
                  disabled={loading || !puedeEscribir}
                  className="flex-1 text-xs bg-slate-100 dark:bg-slate-800 rounded-lg px-3 py-2 text-slate-800 dark:text-slate-200 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-brand-500/30 transition-all disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={!mensaje.trim() || loading || !puedeEscribir}
                  className="w-8 h-8 rounded-lg bg-brand-600 flex items-center justify-center text-white disabled:opacity-40 hover:bg-brand-700 transition-colors shrink-0"
                >
                  <Send size={13} />
                </button>
              </form>
            </div>
          )}
        </div>
      )}

      {/* Burbuja colapsada */}
      <button
        onClick={() => { setOpen((v) => !v); setSinLeer(false); }}
        aria-label={sinLeer ? t("precios.valentinaMensajeNuevo") : "Valentina"}
        className="w-16 h-16 rounded-full bg-white dark:bg-slate-800 shadow-lg border border-slate-100 dark:border-slate-700 flex items-center justify-center transition-all hover:scale-105 active:scale-95 relative"
        title={sinLeer ? t("precios.valentinaMensajeNuevo") : "Valentina"}
      >
        {open ? (
          <X size={18} className="text-slate-500" />
        ) : (
          <>
            <RetratoPixel clave="valentina" tamano={44} />
            <span className="absolute bottom-1 right-1 w-3 h-3 bg-emerald-500 rounded-full border-2 border-white dark:border-slate-800" />
            {sinLeer && (
              <span
                aria-hidden="true"
                className="absolute top-0.5 right-0.5 w-3.5 h-3.5 bg-rose-500 rounded-full border-2 border-white dark:border-slate-800"
              />
            )}
          </>
        )}
      </button>
    </div>
  );
}
