"use client";
// La oficina del Escuadrón Lechuza (14/12/2026; reemplaza a Clara). Ivan:
// «poder ver cómo están trabajando, qué están haciendo… Si les aprieto encima
// a alguno, me abre la ventana de chat de esa persona… Y que sea tipo pixel
// art». Los agentes siguen en la nube de Anthropic: acá se ve lo que avisan
// (PUT /escuadron/estado/{agente}) y se les habla (POST /escuadron/{agente}/hablar).
// El servidor: backend/app/services/escuadron.py.
// El micromundo (14/12/2026): almuerzan de 13 a 14, lo que entregan queda en
// su escritorio (con el link a dónde verlo) y la biblioteca abre el archivo
// de todo lo que hizo el Escuadrón (PR, commits y mails).
// La pizarra (15/12/2026): el pizarrón de la pared abre lo que nos pidieron y
// el plan (components/escuadron/PizarraDelEscuadron.tsx). Lo terminado pasa a
// la biblioteca, en «Pedidos terminados» (21/12/2026).
// Quiénes le pueden pedir cambios (0119, 20/12/2026): abajo de «Quién es
// quién» (components/escuadron/QuienesPuedenPedir.tsx).
// «Tus pedidos» (21/12/2026): quien puede pedirle cambios al Escuadrón y no
// entra a la oficina ve acá solo lo que pidió, con el plan para aprobar (la
// campanita lo trae a /escuadron?pedido=N). Ivan: «cualquier usuario que
// tenga el permiso habilitado para poder pedir cambios dentro de la plataforma».
// Ahí mismo pide, hablándole a Clara (la revisión del 21/12/2026: sin la
// oficina y sin un ayudante en sus pantallas, no tenía dónde pedir).
// Los proyectos (22/12/2026): el botón «Proyectos» abre el cronograma, cada
// proyecto con sus etapas en una línea de tiempo
// (components/escuadron/ProyectosDelEscuadron.tsx; /escuadron?proyecto=clave
// lo abre en ese proyecto).
// La salud en un botón (30/12/2026): abajo del título queda una línea que abre
// la salud de la plataforma en una ventana (components/escuadron/SaludDeLaPlataforma.tsx);
// /escuadron#salud la abre al entrar. Y cerrar una ventana (el chat, la pizarra,
// el archivo, los proyectos, la salud) ya no mueve la página: el foco vuelve al
// botón que corresponde con preventScroll (lib/ventana.ts, enfocarSinMover).
// Antes, al cerrar el chat que se abrió tocando a alguien en el dibujo, el foco
// iba a su «Hablar con…» de «Quién es quién» y la página bajaba hasta ahí.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import Link from "next/link";
import { AlertTriangle, FolderOpen, GanttChart, Inbox, Library, MessageCircle, Presentation } from "lucide-react";
import ArchivoDelEscuadron from "@/components/escuadron/ArchivoDelEscuadron";
import ChatDelIntegrante from "@/components/escuadron/ChatDelIntegrante";
import CuadrosParaElTeclado, { PrecursorAbierto } from "@/components/escuadron/CuadroDeHonor";
import OficinaPixel from "@/components/escuadron/OficinaPixel";
import PizarraDelEscuadron from "@/components/escuadron/PizarraDelEscuadron";
import ProyectosDelEscuadron from "@/components/escuadron/ProyectosDelEscuadron";
import QuienesPuedenPedir from "@/components/escuadron/QuienesPuedenPedir";
import SaludDeLaPlataforma from "@/components/escuadron/SaludDeLaPlataforma";
import RetratoPixel from "@/components/escuadron/RetratoPixel";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { escuadronApi, type IntegranteEnLaOficina, type LaOficina, type ParaPedir } from "@/lib/api";
import {
  DICHOS, nombreDePila, porQueNoSePuedeHablar, puedeSacarElCartel, saludo, saludoParaPedir, sinElCartel,
} from "@/lib/escuadron/chat";
import { abreLaBiblioteca, abreLaSalud, enlaceInterno, horaCorta } from "@/lib/escuadron/archivo";
import { esHoraDeAlmorzar, ubicar } from "@/lib/escuadron/escena";
import { enElMundo, queHace, type MundoDe } from "@/lib/escuadron/mundo";
import { puedeVerLosProyectos } from "@/lib/escuadron/proyectos";
import { extractErrorDetail } from "@/lib/errors";
import { hasPermission } from "@/lib/permissions";
import { enfocarSinMover } from "@/lib/ventana";
import { useEscuadron } from "@/store/escuadron";
import { toast } from "sonner";

const ES_PRUEBAS = process.env.NEXT_PUBLIC_ENTORNO === "pruebas";
/** Cada cuánto se mira qué está haciendo cada uno (con la pestaña a la vista). */
const CADA_MS = 60_000;

const PUNTO: Record<string, string> = {
  trabajando: "bg-emerald-500",
  buscando: "bg-sky-500",
  atento: "bg-amber-500",
  descansando: "bg-slate-400",
};

/** El proyecto de /escuadron?proyecto=clave, o null. Solo en el navegador. */
function proyectoDeLaDireccion(): string | null {
  const clave = typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("proyecto");
  return clave && /^[a-z0-9-]{1,60}$/.test(clave) ? clave : null;
}

/** El pedido del aviso de la campanita (/escuadron?pedido=N), o null. Solo en el navegador. */
function pedidoDeLaDireccion(): number | null {
  const n = typeof window === "undefined" ? NaN : Number(new URLSearchParams(window.location.search).get("pedido"));
  return Number.isInteger(n) && n > 0 ? n : null;
}

/** La biblioteca de un integrante (/escuadron?biblioteca=ramiro: lo que deja la hora de estudio), o null. Solo en el
 *  navegador. */
function bibliotecaDeLaDireccion(): string | null {
  return typeof window === "undefined" ? null : abreLaBiblioteca(window.location.pathname + window.location.search);
}

/** Si la dirección pide la salud de la plataforma (/escuadron#salud: el link de la prueba de la mañana). */
function saludDeLaDireccion(): boolean {
  return typeof window !== "undefined" && window.location.hash === "#salud";
}

export default function EscuadronPage() {
  const { user, loading } = useCurrentUser();
  // Mientras se sabe quién es, nada: así no se pide la oficina a quien no entra.
  if (!user && loading) {
    return <div aria-hidden className="mx-auto h-64 w-full max-w-6xl animate-pulse rounded-2xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />;
  }
  // Sin la oficina (pide cambios con el permiso solo): sus pedidos.
  if (user && !hasPermission(user, "escuadron.oficina")) return <TusPedidos />;
  return <LaOficinaDelEscuadron />;
}

/**
 * «Tus pedidos»: pedirle un cambio a Clara (en el chat, como en la oficina) y lo que pidió quien mira, con el plan,
 * cómo va y los botones para aprobarlo.
 */
function TusPedidos() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const [pedidoDelAviso] = useState<number | null>(pedidoDeLaDireccion);
  // Con quién se pide (Clara) y si se le puede hablar ahora.
  const [paraPedir, setParaPedir] = useState<ParaPedir | null>(null);
  const [sinChat, setSinChat] = useState<string | null>(null);
  const [hablando, setHablando] = useState(false);
  // Cuando contesta se vuelven a leer los pedidos: puede haber anotado uno.
  const [recargar, setRecargar] = useState(0);
  const botonDeHablar = useRef<HTMLButtonElement>(null);

  const conversaciones = useEscuadron((s) => s.conversaciones);
  const enviandoA = useEscuadron((s) => s.enviandoA);
  const decirLocal = useEscuadron((s) => s.decirLocal);
  const enviar = useEscuadron((s) => s.enviar);
  const cortar = useEscuadron((s) => s.cortar);
  const borrar = useEscuadron((s) => s.borrar);

  const traer = useCallback(() => {
    escuadronApi.paraPedir()
      .then(({ data }) => { setParaPedir(data); setSinChat(null); })
      .catch((e) => setSinChat(extractErrorDetail(e, t("escuadron.paraPedirNoSePudo", "No pude abrir el chat para pedir. Probá de nuevo en un rato."))));
  }, [t]);
  useEffect(() => { traer(); }, [traer]);

  const quien = paraPedir?.integrante ?? null;
  const nombre = quien?.nombre ?? "Clara";
  const dePila = nombreDePila(user?.full_name);
  const abrir = useCallback(() => {
    if (!quien) return;
    // La primera vez, saluda y dice a qué viene (lo dice la pantalla, sin la IA).
    if (!(useEscuadron.getState().conversaciones[quien.clave]?.length)) decirLocal(quien.clave, saludoParaPedir(dePila, quien));
    setHablando(true);
  }, [quien, decirLocal, dePila]);
  const cerrar = useCallback(() => {
    setHablando(false);
    setTimeout(() => enfocarSinMover(botonDeHablar.current), 0);
  }, []);

  const motivo = porQueNoSePuedeHablar(paraPedir?.chat);
  const aviso = motivo === "apagado"
    ? DICHOS.apagado
    : motivo === "tope" ? t("escuadron.tope", "Por hoy ya hablamos un montón. Mañana seguimos.") : null;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-4">
      <header className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300">
          <Inbox size={20} aria-hidden />
        </span>
        <div className="min-w-0">
          <h1 className="page-header">{t("escuadron.tusPedidosTitulo", "Tus pedidos al Escuadrón")}</h1>
          <p className="page-sub">
            {t("escuadron.tusPedidosPagina", "Lo que le pediste al Escuadrón Lechuza: el plan que armaron entre todos, cómo va y qué sigue.")}
          </p>
        </div>
      </header>
      <section
        aria-labelledby="pedir-un-cambio"
        className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900 sm:flex-row sm:items-center"
      >
        <div className="flex min-w-0 flex-1 items-start gap-3">
          {quien
            ? <RetratoPixel clave={quien.clave} tamano={44} />
            : <span aria-hidden className="h-11 w-11 shrink-0 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />}
          <div className="min-w-0">
            <h2 id="pedir-un-cambio" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {t("escuadron.pedirUnCambio", "Pedir un cambio")}
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              {t("escuadron.pedirUnCambioBajada", "Contáselo a {{nombre}}: te dice si ya se puede con lo que hay y, si no, lo anota acá y el Escuadrón lo piensa en equipo y arma el plan.", { nombre })}
            </p>
            {sinChat && <p role="alert" className="mt-1 text-xs text-red-700 dark:text-red-300">{sinChat}</p>}
          </div>
        </div>
        <button
          ref={botonDeHablar}
          type="button"
          onClick={sinChat ? traer : abrir}
          disabled={!quien && !sinChat}
          className="btn-primary min-h-[40px] justify-center"
        >
          <MessageCircle size={16} aria-hidden />
          {sinChat ? t("escuadron.reintentar", "Probar de nuevo") : t("escuadron.hablarCon", "Hablar con {{nombre}}", { nombre })}
        </button>
      </section>

      <PizarraDelEscuadron soloTuyos pedido={pedidoDelAviso} recargar={recargar} />

      {hablando && quien && (
        <ChatDelIntegrante
          integrante={quien}
          mensajes={conversaciones[quien.clave] ?? []}
          enviando={enviandoA === quien.clave}
          puedeEnviar={!enviandoA && !!paraPedir?.chat.activo}
          aviso={aviso}
          nota={ES_PRUEBAS ? t("escuadron.notaPruebas", "En pruebas contestan con frases armadas, sin la IA de verdad.") : null}
          onEnviar={(texto) => {
            enviar(quien.clave, texto).then((contesto) => {
              if (!contesto) return;
              setRecargar((n) => n + 1);
              traer();
            });
          }}
          onParar={cortar}
          onBorrar={() => {
            borrar(quien.clave);
            decirLocal(quien.clave, saludoParaPedir(dePila, quien));
          }}
          onCerrar={cerrar}
        />
      )}
    </div>
  );
}

function LaOficinaDelEscuadron() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const [oficina, setOficina] = useState<LaOficina | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elegido, setElegido] = useState<string | null>(null);
  const [resaltado, setResaltado] = useState<string | null>(null);
  // La biblioteca abierta: en «Pedidos terminados» (lo que salió de la pizarra) y con un pedido resaltado, si se dice; o
  // en las lecciones de un integrante (30/12/2026: «Lo que estudió», o /escuadron?biblioteca=<clave>).
  const [archivoEn, setArchivoEn] = useState<{ terminados: boolean; resaltar: number | null; agente: string | null } | null>(() => {
    const deQuien = bibliotecaDeLaDireccion();
    return deQuien ? { terminados: false, resaltar: null, agente: deQuien } : null;
  });
  // El cuadro de un precursor abierto (se tocó en la pared): «dona_tina», «tinin», «dogti» o «catti».
  const [precursor, setPrecursor] = useState<string | null>(null);
  // Un aviso de un pedido de cambio lleva a /escuadron?pedido=N: la pizarra se abre en ese pedido. Si ya terminó, la
  // pizarra abre la biblioteca resaltándolo. (La página se arma solo en el navegador: ClientOnly en el layout.)
  const [pedidoDelAviso, setPedidoDelAviso] = useState<number | null>(pedidoDeLaDireccion);
  const [pizarraAbierta, setPizarraAbierta] = useState(() => pedidoDelAviso !== null);
  // Los proyectos (22/12/2026): con /escuadron?proyecto=clave se abren en ese proyecto.
  const [proyectoDelLink] = useState<string | null>(proyectoDeLaDireccion);
  const [proyectosAbiertos, setProyectosAbiertos] = useState(() => proyectoDelLink !== null && pedidoDelAviso === null);
  // La salud de la plataforma en su ventana (30/12/2026): con /escuadron#salud se abre al entrar.
  const [saludAbierta, setSaludAbierta] = useState(saludDeLaDireccion);
  // Cuánto va adelantado el reloj del servidor respecto del de acá (para el mundo de la oficina).
  const [desfase, setDesfase] = useState(0);
  // La hora del servidor de la última vez que se trajo la oficina (para la lista, que no anima).
  const [relojDeLaLista, setRelojDeLaLista] = useState(0);
  const botones = useRef<Record<string, HTMLButtonElement | null>>({});
  const botonDelArchivo = useRef<HTMLButtonElement>(null);
  const botonDeLaPizarra = useRef<HTMLButtonElement>(null);
  const botonDeProyectos = useRef<HTMLButtonElement>(null);

  const conversaciones = useEscuadron((s) => s.conversaciones);
  const enviandoA = useEscuadron((s) => s.enviandoA);
  const decirLocal = useEscuadron((s) => s.decirLocal);
  const enviar = useEscuadron((s) => s.enviar);
  const cortar = useEscuadron((s) => s.cortar);
  const borrar = useEscuadron((s) => s.borrar);

  const traer = useCallback(() => {
    escuadronApi.ver()
      .then(({ data }) => {
        setOficina(data);
        setError(null);
        const delServidor = data.ahora ? Date.parse(data.ahora) : NaN;
        setDesfase(Number.isNaN(delServidor) ? 0 : delServidor - Date.now());
        setRelojDeLaLista(Number.isNaN(delServidor) ? Date.now() : delServidor);
      })
      .catch((e) => setError(extractErrorDetail(e, t("escuadron.noSePudo", "No pude ver la oficina. Probá de nuevo en un rato."))));
  }, [t]);

  // «Ya lo leí» del cartel rojo (Ivan, 29/12/2026: «ya entendí, una vez lo leo, basta»): se va de la pantalla
  // apenas contesta el servidor, y el mismo texto no vuelve a prenderse ese día. Solo quien lo puede sacar.
  const puedeSacarlo = puedeSacarElCartel(user);
  const sacarElCartel = useCallback(async (clave: string) => {
    try {
      const { data } = await escuadronApi.alertaLeida(clave);
      setOficina((o) => sinElCartel(o, clave, data));
    } catch (e) {
      // 404: ya no tenía cartel (lo sacó otro, o venció): igual se va de la pantalla.
      if ((e as { response?: { status?: number } }).response?.status === 404) setOficina((o) => sinElCartel(o, clave));
      else toast.error(extractErrorDetail(e, t("escuadron.noSePudoSacarElCartel", "No pude sacar el cartel. Probá de nuevo en un rato.")));
    }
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
  // De 13 a 14 de Montevideo, como en Tienda: están almorzando.
  const almuerzo = esHoraDeAlmorzar(new Date());
  // Para el dibujo: la carpeta de lo que entregó hoy y el cartel de lo que salió mal.
  const enElDibujo = integrantes.map((i) => ({ clave: i.clave, nombre: i.nombre, estado: i.estado, entrega: !!i.entrega, alerta: !!i.alerta }));
  // Lo que decidió cada uno (el mundo del servidor), para el dibujo.
  const mundos: Record<string, MundoDe | null> = Object.fromEntries(integrantes.map((i) => [i.clave, i.mundo ?? null]));
  // En la lista, con los ojos cerrados los que duermen en el dibujo.
  const lugares = enElMundo(ubicar(enElDibujo, almuerzo), mundos, relojDeLaLista, false);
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

  const abrirArchivo = useCallback(() => {
    setElegido(null);
    setArchivoEn({ terminados: false, resaltar: null, agente: null });
  }, []);

  // Lo que estudió uno (su biblioteca): desde su chat o desde «Estudié: …» en su escritorio.
  const abrirBiblioteca = useCallback((clave: string) => {
    setElegido(null);
    setArchivoEn({ terminados: false, resaltar: null, agente: clave });
  }, []);

  // Desde la pizarra: «N terminados en la biblioteca», «Verlo en la biblioteca» o el aviso de un pedido que ya terminó.
  const abrirTerminados = useCallback((resaltar?: number) => {
    setPizarraAbierta(false);
    // El aviso ya se atendió: si después se abre la pizarra, no vuelve a mandar a la biblioteca.
    setPedidoDelAviso(null);
    setArchivoEn({ terminados: true, resaltar: resaltar ?? null, agente: null });
  }, []);

  // Al cerrar, el foco vuelve al botón de arriba sin mover la página: si se abrió tocando el dibujo, la página queda
  // donde estaba (un focus() a secas la subía hasta el botón).
  const cerrarArchivo = useCallback(() => {
    setArchivoEn(null);
    setTimeout(() => enfocarSinMover(botonDelArchivo.current), 0);
  }, []);

  const abrirPizarra = useCallback(() => {
    setElegido(null);
    setPizarraAbierta(true);
  }, []);

  const cerrarPizarra = useCallback(() => {
    setPizarraAbierta(false);
    // El aviso de la campanita se atendió al abrirla: si se vuelve a abrir con «La pizarra», abre como siempre (sin
    // saltar a la biblioteca porque ese pedido terminó mientras tanto: la revisión del 21/12/2026).
    setPedidoDelAviso(null);
    setTimeout(() => enfocarSinMover(botonDeLaPizarra.current), 0);
  }, []);

  const abrirProyectos = useCallback(() => {
    setElegido(null);
    setProyectosAbiertos(true);
  }, []);

  const cerrarProyectos = useCallback(() => {
    setProyectosAbiertos(false);
    setTimeout(() => enfocarSinMover(botonDeProyectos.current), 0);
  }, []);

  // La salud: el botón de abajo del título o el link de la prueba de la mañana (/escuadron#salud). El foco vuelve solo
  // (la Ventana común, sin mover la página).
  const abrirSalud = useCallback(() => {
    setElegido(null);
    setSaludAbierta(true);
  }, []);

  const cerrarSalud = useCallback(() => {
    setSaludAbierta(false);
    // Sin el #salud en la dirección: si se recarga, no se vuelve a abrir (y el link vuelve a andar).
    if (saludDeLaDireccion()) window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
  }, []);

  // El link /escuadron#salud con la oficina ya abierta (escrito a mano o desde otro lado de la página).
  useEffect(() => {
    const alCambiar = () => { if (saludDeLaDireccion()) abrirSalud(); };
    window.addEventListener("hashchange", alCambiar);
    return () => window.removeEventListener("hashchange", alCambiar);
  }, [abrirSalud]);

  const cerrarPrecursor = useCallback(() => setPrecursor(null), []);

  // Desde los proyectos: «Decidir en la pizarra» o «Ver en la pizarra» abre la pizarra en esa tarjeta.
  const abrirPedidoDesdeProyectos = useCallback((n: number) => {
    setProyectosAbiertos(false);
    setPedidoDelAviso(n);
    setPizarraAbierta(true);
  }, []);

  const cerrar = useCallback(() => {
    const antes = elegido;
    setElegido(null);
    // El foco vuelve al botón de esa persona en «Quién es quién» (para el teclado y el lector de pantalla), pero sin mover
    // la página (30/12/2026). Ivan: «al cerrar el chat de alguno de los agentes, la pantalla scrollea hasta abajo del
    // todo». Si el chat se abrió tocándola en el dibujo, su botón está más abajo, fuera de la vista, y un focus() a
    // secas bajaba la página hasta ahí (en el celular, hasta el final de la lista).
    if (antes) setTimeout(() => enfocarSinMover(botones.current[antes]), 0);
  }, [elegido]);

  const estadoDicho = (i: IntegranteEnLaOficina) => ({
    trabajando: t("escuadron.trabajando", "Trabajando"),
    buscando: t("escuadron.buscando", "Investigando por su cuenta"),
    atento: t("escuadron.atento", "Pendiente del correo"),
    descansando: t("escuadron.descansando", "Descansando"),
  }[i.estado] ?? t("escuadron.descansando", "Descansando"));

  // Lo que se ve en el dibujo, en palabras (para el lector de pantalla).
  const descripcion = integrantes.length
    ? t("escuadron.descripcion", "La oficina del Escuadrón Lechuza. {{quienes}}", {
      quienes: integrantes.map((i) => `${i.nombre}: ${estadoDicho(i).toLowerCase()}`).join(". ") + ".",
    })
    : t("escuadron.titulo", "La oficina del Escuadrón");

  const motivo = porQueNoSePuedeHablar(chat);
  const aviso = motivo === "apagado"
    ? DICHOS.apagado
    : motivo === "tope" ? t("escuadron.tope", "Por hoy ya hablamos un montón. Mañana seguimos.") : null;

  return (
    <div className="mx-auto w-full max-w-6xl space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="page-header">{t("escuadron.titulo", "La oficina del Escuadrón")}</h1>
          <p className="page-sub">
            {/* El almuerzo es todos los días; el correo, solo si están atentos (de lunes a viernes). */}
            {almuerzo
              ? integrantes.some((i) => i.estado === "atento")
                ? t("escuadron.bajadaAlmuerzo", "Están almorzando (de 13 a 14, como todos), pero el correo lo leen igual. Podés hablarles.")
                : t("escuadron.bajadaAlmuerzoSinCorreo", "Están almorzando (de 13 a 14, como todos). Igual podés hablarles.")
              : t("escuadron.bajada", "Mirá qué está haciendo cada uno y tocá a cualquiera para hablarle.")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button ref={botonDeLaPizarra} type="button" onClick={abrirPizarra} className="btn-secondary min-h-[40px]">
            <Presentation size={16} aria-hidden />
            {t("escuadron.abrirPizarra", "La pizarra")}
          </button>
          {puedeVerLosProyectos(user) && (
            <button ref={botonDeProyectos} type="button" onClick={abrirProyectos} className="btn-secondary min-h-[40px]">
              <GanttChart size={16} aria-hidden />
              {t("proyectos.abrir", "Proyectos")}
            </button>
          )}
          <button ref={botonDelArchivo} type="button" onClick={abrirArchivo} className="btn-secondary min-h-[40px]">
            <Library size={16} aria-hidden />
            {oficina?.archivo_total
              ? t("escuadron.abrirArchivoCuantos", "El archivo ({{n}})", { n: oficina.archivo_total })
              : t("escuadron.abrirArchivo", "El archivo")}
          </button>
        </div>
      </header>

      {/* Qué anda y qué no de la plataforma (22/12/2026): Ivan lo ve sin preguntar. Desde el 30/12/2026, una línea que
          abre todo en una ventana, así la escena queda arriba, a la vista. */}
      <SaludDeLaPlataforma abierta={saludAbierta} onAbrir={abrirSalud} onCerrar={cerrarSalud} />

      {/* La oficina a lo ancho de la tarjeta (29/12/2026, «la ofi quedó re chiquita»): poco margen, así el dibujo ocupa
          casi todo; en un celular de 390 px queda justo a 1× (352 px). */}
      <section
        aria-label={t("escuadron.laOficina", "La oficina")}
        className="rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm dark:border-white/10 dark:bg-navy-900 sm:p-2"
      >
        {oficina ? (
          <OficinaPixel
            integrantes={enElDibujo}
            mundos={mundos}
            desfase={desfase}
            elegido={elegido}
            resaltado={resaltado}
            descripcion={descripcion}
            onElegir={abrir}
            onResaltar={setResaltado}
            onArchivo={abrirArchivo}
            onPizarra={abrirPizarra}
            onPrecursor={setPrecursor}
          />
        ) : error ? (
          <div className="flex aspect-[352/230] w-full flex-col items-center justify-center gap-3 rounded-xl bg-slate-50 p-4 text-center dark:bg-slate-800">
            <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
            <button type="button" onClick={traer} className="btn-secondary">{t("escuadron.reintentar", "Probar de nuevo")}</button>
          </div>
        ) : (
          <div aria-hidden className="aspect-[352/230] w-full animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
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
                {/* Pendiente del correo: se ve lo que hace mientras tanto (el café, el puf). */}
                {(i.estado === "atento" ? queHace(i.mundo) : (i.que_hace || (i.estado === "descansando" && queHace(i.mundo)))) && (
                  <p className="line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                    {i.estado === "atento" ? queHace(i.mundo) : (i.que_hace || queHace(i.mundo))}
                  </p>
                )}
                {i.alerta && (
                  <div className="flex items-start gap-1.5 rounded-lg bg-red-50 px-2 py-1.5 text-xs font-medium text-red-800 dark:bg-red-950/40 dark:text-red-300">
                    <AlertTriangle size={14} className="mt-px shrink-0" aria-hidden />
                    <span className="min-w-0 flex-1">{i.alerta.texto}</span>
                    {puedeSacarlo && (
                      <button
                        type="button"
                        onClick={() => void sacarElCartel(i.clave)}
                        className="shrink-0 rounded-md border border-red-300 bg-white px-1.5 py-0.5 text-[11px] font-semibold text-red-800 hover:bg-red-100 dark:border-red-800 dark:bg-red-950 dark:text-red-200 dark:hover:bg-red-900/60"
                      >
                        {t("escuadron.yaLoLei", "Ya lo leí")}
                      </button>
                    )}
                  </div>
                )}
                {i.entrega && (() => {
                  const enlace = enlaceInterno(i.entrega.enlace);
                  const contenido = (
                    <>
                      <FolderOpen size={14} className="mt-px shrink-0" aria-hidden />
                      <span>
                        {t("escuadron.dejoHoy", "Dejó hoy: {{titulo}}", { titulo: i.entrega.titulo })}
                        {i.entrega.en ? ` · ${horaCorta(i.entrega.en)}` : ""}
                      </span>
                    </>
                  );
                  const clases = "flex items-start gap-1.5 rounded-lg bg-amber-50 px-2 py-1.5 text-xs font-medium text-amber-900 dark:bg-amber-900/30 dark:text-amber-200";
                  // «Prueba de la mañana: …» lleva a la salud, que ahora se abre en su ventana (30/12/2026).
                  if (enlace && abreLaSalud(enlace)) {
                    return (
                      <button type="button" onClick={abrirSalud} aria-haspopup="dialog"
                        className={`${clases} w-full text-left transition hover:bg-amber-100 dark:hover:bg-amber-900/50`}>
                        {contenido}
                      </button>
                    );
                  }
                  return enlace ? (
                    <Link href={enlace} className={`${clases} transition hover:bg-amber-100 dark:hover:bg-amber-900/50`}>{contenido}</Link>
                  ) : (
                    <p className={clases}>{contenido}</p>
                  );
                })()}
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

      <QuienesPuedenPedir />

      {/* Los precursores (15/12/2026): sus cuadros cuelgan en la pared del dibujo; para el teclado, también acá. */}
      <CuadrosParaElTeclado onAbrir={setPrecursor} />
      {precursor && <PrecursorAbierto clave={precursor} onCerrar={cerrarPrecursor} />}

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
          // Tocar el «!» del dibujo abre esta conversación: ahí se lee el cartel y se saca (29/12/2026).
          onCartelLeido={puedeSacarlo ? () => sacarElCartel(conQuien.clave) : undefined}
          // La salud se abre arriba del chat (que queda abierto: al cerrarla, el foco vuelve a su botón).
          onAbrirSalud={() => setSaludAbierta(true)}
          onAbrirBiblioteca={() => abrirBiblioteca(conQuien.clave)}
        />
      )}

      {archivoEn && (
        <ArchivoDelEscuadron onCerrar={cerrarArchivo} terminados={archivoEn.terminados} resaltar={archivoEn.resaltar}
          agente={archivoEn.agente} />
      )}
      {pizarraAbierta && (
        <PizarraDelEscuadron onCerrar={cerrarPizarra} pedido={pedidoDelAviso} onAbrirTerminados={abrirTerminados} />
      )}
      {proyectosAbiertos && (
        <ProyectosDelEscuadron onCerrar={cerrarProyectos} onAbrirPedido={abrirPedidoDesdeProyectos}
          proyecto={proyectoDelLink} />
      )}
    </div>
  );
}
