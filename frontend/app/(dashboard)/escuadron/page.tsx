"use client";
// La oficina del Escuadrón Lechuza (14/12/2026; reemplaza a Clara). Ivan:
// «poder ver cómo están trabajando, qué están haciendo… Si les aprieto encima
// a alguno, me abre la ventana de chat de esa persona… Y que sea tipo pixel
// art». Los agentes siguen en la nube de Anthropic: acá se ve lo que avisan
// (PUT /escuadron/estado/{agente}) y se les habla (POST /escuadron/{agente}/hablar).
// El servidor: backend/app/services/escuadron.py.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { MessageCircle } from "lucide-react";
import ChatDelIntegrante from "@/components/escuadron/ChatDelIntegrante";
import OficinaPixel from "@/components/escuadron/OficinaPixel";
import RetratoPixel from "@/components/escuadron/RetratoPixel";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { escuadronApi, type IntegranteEnLaOficina, type LaOficina } from "@/lib/api";
import { DICHOS, nombreDePila, saludo } from "@/lib/escuadron/chat";
import { ubicar } from "@/lib/escuadron/escena";
import { extractErrorDetail } from "@/lib/errors";
import { useEscuadron } from "@/store/escuadron";

const ES_PRUEBAS = process.env.NEXT_PUBLIC_ENTORNO === "pruebas";
/** Cada cuánto se mira qué está haciendo cada uno (con la pestaña a la vista). */
const CADA_MS = 60_000;

const PUNTO: Record<string, string> = {
  trabajando: "bg-emerald-500",
  buscando: "bg-sky-500",
  descansando: "bg-slate-400",
};

export default function EscuadronPage() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const [oficina, setOficina] = useState<LaOficina | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elegido, setElegido] = useState<string | null>(null);
  const [resaltado, setResaltado] = useState<string | null>(null);
  const botones = useRef<Record<string, HTMLButtonElement | null>>({});

  const conversaciones = useEscuadron((s) => s.conversaciones);
  const enviandoA = useEscuadron((s) => s.enviandoA);
  const decirLocal = useEscuadron((s) => s.decirLocal);
  const enviar = useEscuadron((s) => s.enviar);
  const cortar = useEscuadron((s) => s.cortar);
  const borrar = useEscuadron((s) => s.borrar);

  const traer = useCallback(() => {
    escuadronApi.ver()
      .then(({ data }) => { setOficina(data); setError(null); })
      .catch((e) => setError(extractErrorDetail(e, t("escuadron.noSePudo", "No pude ver la oficina. Probá de nuevo en un rato."))));
  }, [t]);

  // Al entrar, cada minuto mientras se ve la pestaña y al volver a ella.
  useEffect(() => {
    traer();
    const reloj = setInterval(() => { if (!document.hidden) traer(); }, CADA_MS);
    const alVolver = () => { if (!document.hidden) traer(); };
    document.addEventListener("visibilitychange", alVolver);
    return () => {
      clearInterval(reloj);
      document.removeEventListener("visibilitychange", alVolver);
    };
  }, [traer]);

  const integrantes = oficina?.integrantes ?? [];
  // En la lista, con los ojos cerrados los que duermen en el dibujo.
  const lugares = ubicar(integrantes);
  const conQuien = integrantes.find((i) => i.clave === elegido) ?? null;
  const chat = oficina?.chat;

  const abrir = useCallback((clave: string) => {
    const integrante = oficina?.integrantes.find((i) => i.clave === clave);
    if (!integrante) return;
    // La primera vez, saluda (lo dice la pantalla, sin la IA).
    if (!(useEscuadron.getState().conversaciones[clave]?.length)) {
      decirLocal(clave, saludo(nombreDePila(user?.full_name), integrante));
    }
    setElegido(clave);
  }, [oficina, decirLocal, user?.full_name]);

  const cerrar = useCallback(() => {
    const antes = elegido;
    setElegido(null);
    // El foco vuelve al botón de esa persona en la lista.
    if (antes) setTimeout(() => botones.current[antes]?.focus(), 0);
  }, [elegido]);

  const estadoDicho = (i: IntegranteEnLaOficina) => ({
    trabajando: t("escuadron.trabajando", "Trabajando"),
    buscando: t("escuadron.buscando", "Investigando por su cuenta"),
    descansando: t("escuadron.descansando", "Descansando"),
  }[i.estado] ?? t("escuadron.descansando", "Descansando"));

  // Lo que se ve en el dibujo, en palabras (para el lector de pantalla).
  const descripcion = integrantes.length
    ? t("escuadron.descripcion", "La oficina del Escuadrón Lechuza. {{quienes}}", {
      quienes: integrantes.map((i) => `${i.nombre}: ${estadoDicho(i).toLowerCase()}`).join(". ") + ".",
    })
    : t("escuadron.titulo", "La oficina del Escuadrón");

  const sinTope = !chat || chat.tope_por_dia <= 0;
  const aviso = !chat?.activo
    ? DICHOS.apagado
    : !sinTope && chat.usados_hoy >= chat.tope_por_dia
      ? t("escuadron.tope", "Por hoy ya hablamos un montón. Mañana seguimos.")
      : null;

  return (
    <div className="mx-auto w-full max-w-6xl space-y-4">
      <header>
        <h1 className="page-header">{t("escuadron.titulo", "La oficina del Escuadrón")}</h1>
        <p className="page-sub">{t("escuadron.bajada", "Mirá qué está haciendo cada uno y tocá a cualquiera para hablarle.")}</p>
      </header>

      <section
        aria-label={t("escuadron.laOficina", "La oficina")}
        className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm dark:border-white/10 dark:bg-navy-900 sm:p-4"
      >
        {oficina ? (
          <OficinaPixel
            integrantes={integrantes}
            elegido={elegido}
            resaltado={resaltado}
            descripcion={descripcion}
            onElegir={abrir}
            onResaltar={setResaltado}
          />
        ) : error ? (
          <div className="flex aspect-[352/200] w-full flex-col items-center justify-center gap-3 rounded-xl bg-slate-50 p-4 text-center dark:bg-slate-800">
            <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
            <button type="button" onClick={traer} className="btn-secondary">{t("escuadron.reintentar", "Probar de nuevo")}</button>
          </div>
        ) : (
          <div aria-hidden className="aspect-[352/200] w-full animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
        )}
        {oficina && error && (
          <p className="mt-2 text-xs text-amber-800 dark:text-amber-300">{t("escuadron.desactualizada", "No pude actualizar la oficina: se ve lo último que supe.")}</p>
        )}
      </section>

      {integrantes.length > 0 && (
        <section aria-labelledby="quien-es-quien">
          <h2 id="quien-es-quien" className="mb-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
            {t("escuadron.quienEsQuien", "Quién es quién")}
          </h2>
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {integrantes.map((i) => (
              <li
                key={i.clave}
                onMouseEnter={() => setResaltado(i.clave)}
                onMouseLeave={() => setResaltado(null)}
                className={`flex flex-col gap-2 rounded-2xl border bg-white p-3 shadow-sm transition dark:bg-navy-900 ${
                  elegido === i.clave ? "border-brand-500 ring-2 ring-brand-500/30" : "border-slate-200 dark:border-white/10"
                }`}
              >
                <div className="flex items-center gap-3">
                  <RetratoPixel clave={i.clave} tamano={44} dormido={lugares[i.clave]?.actividad === "durmiendo"} />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{i.nombre}</p>
                    <p className="truncate text-xs text-slate-600 dark:text-slate-400">{i.oficio}</p>
                  </div>
                </div>
                <p className="flex items-center gap-1.5 text-xs font-medium text-slate-700 dark:text-slate-300">
                  <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${PUNTO[i.estado] ?? PUNTO.descansando}`} />
                  {estadoDicho(i)}
                </p>
                {i.que_hace && <p className="line-clamp-2 text-xs text-slate-600 dark:text-slate-400">{i.que_hace}</p>}
                <button
                  ref={(b) => { botones.current[i.clave] = b; }}
                  type="button"
                  onClick={() => abrir(i.clave)}
                  onFocus={() => setResaltado(i.clave)}
                  onBlur={() => setResaltado(null)}
                  className="btn-secondary mt-auto min-h-[40px] w-full justify-center"
                >
                  <MessageCircle size={14} aria-hidden />
                  {t("escuadron.hablarCon", "Hablar con {{nombre}}", { nombre: i.nombre })}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {conQuien && (
        <ChatDelIntegrante
          integrante={conQuien}
          mensajes={conversaciones[conQuien.clave] ?? []}
          enviando={enviandoA === conQuien.clave}
          puedeEnviar={!enviandoA && !!chat?.activo}
          aviso={aviso}
          nota={ES_PRUEBAS ? t("escuadron.notaPruebas", "En pruebas contestan con frases armadas, sin la IA de verdad.") : null}
          onEnviar={(texto) => {
            enviar(conQuien.clave, texto).then((contesto) => { if (contesto) traer(); });
          }}
          onParar={cortar}
          onBorrar={() => {
            borrar(conQuien.clave);
            decirLocal(conQuien.clave, saludo(nombreDePila(user?.full_name), conQuien));
          }}
          onCerrar={cerrar}
        />
      )}
    </div>
  );
}
