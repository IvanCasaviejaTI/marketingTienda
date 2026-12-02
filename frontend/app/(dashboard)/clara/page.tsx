"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import CaraDeClara, { nuevoReloj, type RelojDeBoca } from "@/components/clara/CaraDeClara";
import ConversacionDeClara from "@/components/clara/ConversacionDeClara";
import ControlesDeClara from "@/components/clara/ControlesDeClara";
import { useOidoDeClara, type MotivoDePausa } from "@/components/clara/useOidoDeClara";
import { useVozDeClara } from "@/components/clara/useVozDeClara";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { claraApi, type EstadoDeClara } from "@/lib/api";
import { DICHOS, nombreDePila, primerSaludo, saludoDeNuevo } from "@/lib/clara/dichos";
import {
  esSoloMiNombre, puedeArrancarSola, siguiente,
  type CondicionesParaArrancar, type EstadoClara, type EventoDeClara,
} from "@/lib/clara/estado";
import { limpiarParaHablar, partirEnFrases, sinMarkdown } from "@/lib/clara/frases";
import { useClara } from "@/store/clara";

/**
 * Clara, la cara del Escuadrón Lechuza (02/12/2026). Ivan: «quiero que sea una
 * humana que al entrar a la pantalla pueda oírnos». Eligió una cara ilustrada
 * y nuestra, en una página propia.
 *
 * Esta página orquesta: el oído (el reconocimiento de voz del navegador), la
 * voz (speechSynthesis, frase por frase), la cara (que sigue a la voz) y la
 * conversación con el servidor (POST /clara/hablar, con streaming). En qué
 * está Clara lo dice una máquina de estados pura (lib/clara/estado.ts).
 *
 * Mientras Clara habla, el micrófono queda cortado (si no, se escucharía a sí
 * misma). Para interrumpirla, «Callar» (o Escape). Al ocultar la pestaña se
 * corta todo y no vuelve sola.
 */

const ES_PRUEBAS = process.env.NEXT_PUBLIC_ENTORNO === "pruebas";
const TARDANDO_MS = 8000;

function leer(clave: string): string | null {
  try {
    return localStorage.getItem(clave);
  } catch {
    return null;
  }
}

function guardar(clave: string, valor: string) {
  try {
    localStorage.setItem(clave, valor);
  } catch {
    // Sin almacenamiento, vale para esta visita.
  }
}

type Microfono = CondicionesParaArrancar["microfono"];

async function permisoDelMicrofono(): Promise<Microfono> {
  try {
    const r = await navigator.permissions?.query({ name: "microphone" as PermissionName });
    return r?.state ?? "desconocido";
  } catch {
    // Firefox no deja preguntar por el micrófono.
    return "desconocido";
  }
}

export default function ClaraPage() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const nombre = nombreDePila(user?.full_name);

  const reloj = useRef<RelojDeBoca>(nuevoReloj());
  const voz = useVozDeClara(reloj);
  const mensajes = useClara((s) => s.mensajes);
  const enviando = useClara((s) => s.enviando);

  const [estado, setEstado] = useState<EstadoClara>("inicio");
  const [conError, setConError] = useState(false);
  const [servidor, setServidor] = useState<EstadoDeClara | null>(null);
  const [microfono, setMicrofono] = useState<Microfono | null>(null);
  const [vozApagada, setVozApagada] = useState(() => leer("clara-voz-apagada") === "1");
  const [escucharAlEntrar, setEscucharAlEntrar] = useState(() => leer("clara-escuchar-al-entrar") !== "0");
  const [tardando, setTardando] = useState(false);
  // Con la voz apagada, el subtítulo es la última frase que llegó.
  const [ultimaFrase, setUltimaFrase] = useState("");

  // Lo que miran los avisos (de la voz, del oído, del pedido) sin esperar un render.
  const estadoRef = useRef(estado);
  const conversando = useRef(false);
  const sinOido = useRef(false);
  const vozActiva = useRef(false);
  const yaSaludo = useRef(false);
  const acumulado = useRef("");
  const frasesDichas = useRef(0);
  const respuestaTerminada = useRef(true);

  useEffect(() => { estadoRef.current = estado; }, [estado]);
  useEffect(() => { vozActiva.current = !vozApagada && voz.disponible === true; }, [vozApagada, voz.disponible]);

  const mover = useCallback((evento: EventoDeClara) => {
    setEstado((e) => siguiente(e, evento, { conversando: conversando.current, sinOido: sinOido.current }));
  }, []);

  const { decir: decirConVoz, terminar: terminarVoz, callar: callarVoz } = voz;

  /** Dice una frase de la respuesta: la primera pasa a «hablando»; con la voz apagada, solo se muestra. */
  const decirFrase = useCallback((frase: string) => {
    const mostrar = sinMarkdown(frase).trim();
    if (frasesDichas.current === 0) mover("PRIMERA_FRASE");
    frasesDichas.current += 1;
    setUltimaFrase(mostrar);
    const hablar = limpiarParaHablar(frase);
    if (vozActiva.current && hablar) decirConVoz(hablar, mostrar);
  }, [mover, decirConVoz]);

  /** Cuando termine de hablar (o enseguida, sin voz): de vuelta a escuchar o quieta. */
  const alTerminarDeHablar = useCallback((despues?: () => void) => {
    respuestaTerminada.current = true;
    const listo = () => {
      mover("TERMINO_DE_HABLAR");
      despues?.();
    };
    if (vozActiva.current) terminarVoz(listo);
    else listo();
  }, [mover, terminarVoz]);

  /** La primera vez en la visita: saluda (lo arma la pantalla: es instantáneo y gratis) y después escucha. */
  const saludarYEscuchar = useCallback(() => {
    yaSaludo.current = true;
    conversando.current = !sinOido.current;
    const nosConocemos = leer("clara-ya-nos-conocemos") === "1";
    guardar("clara-ya-nos-conocemos", "1");
    const saludo = nosConocemos ? saludoDeNuevo(nombre) : primerSaludo(nombre);
    setConError(false);
    mover("SALUDAR");
    frasesDichas.current = 1;
    useClara.getState().decirLocal(saludo);
    setUltimaFrase(saludo);
    if (vozActiva.current) decirConVoz(limpiarParaHablar(saludo), saludo);
    alTerminarDeHablar();
  }, [nombre, mover, decirConVoz, alTerminarDeHablar]);

  /** Le manda a Clara lo que dijo o escribió la persona y la va diciendo a medida que llega. */
  const enviarAClara = useCallback((texto: string, porVoz: boolean) => {
    if (useClara.getState().enviando) return;
    if (estadoRef.current === "hablando") callarVoz();
    conversando.current = porVoz && !sinOido.current;
    setConError(false);
    setTardando(false);
    setUltimaFrase("");
    acumulado.current = "";
    frasesDichas.current = 0;
    respuestaTerminada.current = false;
    mover(porVoz ? "OYO_TURNO" : "ESCRIBIO");
    void useClara.getState().enviar(texto, {
      porVoz,
      alTexto: (delta) => {
        acumulado.current += delta;
        const { frases, resto } = partirEnFrases(acumulado.current, false, frasesDichas.current === 0);
        acumulado.current = resto;
        frases.forEach(decirFrase);
      },
      alFin: () => {
        const { frases } = partirEnFrases(acumulado.current, true, frasesDichas.current === 0);
        acumulado.current = "";
        frases.forEach(decirFrase);
        if (frasesDichas.current === 0) mover("PRIMERA_FRASE");
        alTerminarDeHablar();
      },
      alError: (dicho, info) => {
        setConError(true);
        acumulado.current = "";
        // Sin permiso, el tope o apagada: no tiene sentido volver a escuchar.
        if (info.estado !== null && [401, 403, 429, 503].includes(info.estado)) conversando.current = false;
        mover("ERROR");
        frasesDichas.current += 1;
        setUltimaFrase(dicho);
        if (vozActiva.current) decirConVoz(limpiarParaHablar(dicho), dicho);
        alTerminarDeHablar(info.estado === 503 ? () => mover("DESCANSAR") : undefined);
      },
    });
  }, [mover, callarVoz, decirFrase, decirConVoz, alTerminarDeHablar]);

  // El oído se arma después (necesita alTurno): su «cancelar» se guarda acá.
  const cancelarOidoRef = useRef<() => void>(() => {});

  /**
   * Si solo la nombraron, contesta la pantalla; si no, va al servidor.
   * Devuelve si tomó el turno: si todavía hay un pedido en curso, no, y el
   * oído sigue escuchando (si no, el micrófono quedaba apagado con la
   * pantalla diciendo «Te escucho»).
   */
  const alTurno = useCallback((texto: string): boolean => {
    if (useClara.getState().enviando) return false;
    // El micrófono se corta ya: Clara va a hablar.
    cancelarOidoRef.current();
    if (!esSoloMiNombre(texto)) {
      enviarAClara(texto, true);
      return true;
    }
    conversando.current = true;
    mover("OYO_TURNO");
    frasesDichas.current = 0;
    useClara.getState().decirLocal(DICHOS.siMeNombras);
    // Un respiro entre cortar el micrófono y hablar (en el iPhone, si no, sale bajito).
    setTimeout(() => {
      // Si mientras tanto se fue o la cortó, no habla.
      if (estadoRef.current !== "pensando") return;
      decirFrase(DICHOS.siMeNombras);
      alTerminarDeHablar();
    }, 250);
    return true;
  }, [enviarAClara, mover, decirFrase, alTerminarDeHablar]);

  const alPausa = useCallback((motivo: MotivoDePausa) => {
    conversando.current = false;
    mover(motivo === "inactividad" ? "INACTIVIDAD" : "PAUSAR");
    // Por escrito, sin voz: nadie estaba hablando.
    if (motivo === "inactividad") useClara.getState().decirLocal(DICHOS.inactividad);
  }, [mover]);

  const oido = useOidoDeClara({ escuchar: estado === "escuchando", alTurno, alPausa });
  const { empezar: empezarOido, cancelar: cancelarOido } = oido;
  useEffect(() => { cancelarOidoRef.current = cancelarOido; }, [cancelarOido]);

  /** Callar o cancelar: corta el pedido y la voz. */
  const callar = useCallback((evento: "CALLAR" | "CANCELAR") => {
    useClara.getState().cortar();
    callarVoz();
    respuestaTerminada.current = true;
    acumulado.current = "";
    setTardando(false);
    mover(evento);
  }, [callarVoz, mover]);

  /** Pide el micrófono en el toque, si todavía no se sabe (así el navegador pregunta una vez). */
  const pedirMicrofono = useCallback(() => {
    if (microfono === "granted" || microfono === "denied" || !navigator.mediaDevices?.getUserMedia) return;
    navigator.mediaDevices.getUserMedia({ audio: true })
      .then((s) => {
        s.getTracks().forEach((pista) => pista.stop());
        setMicrofono("granted");
      })
      .catch(() => setMicrofono("denied"));
  }, [microfono]);

  const alBotonGrande = useCallback(() => {
    switch (estadoRef.current) {
      case "inicio":
      case "en_pausa":
        pedirMicrofono();
        if (!yaSaludo.current) {
          saludarYEscuchar();
        } else {
          conversando.current = true;
          // En el toque: Safari pide un toque para prender el micrófono.
          empezarOido();
          mover("EMPEZAR");
        }
        return;
      case "escuchando":
        conversando.current = false;
        mover("PAUSAR");
        return;
      case "pensando":
        callar("CANCELAR");
        return;
      case "hablando":
        callar("CALLAR");
        return;
    }
  }, [pedirMicrofono, saludarYEscuchar, empezarOido, mover, callar]);

  // Al entrar: si está prendida, el permiso del micrófono y, si se puede, arranca sola.
  useEffect(() => {
    let vigente = true;
    claraApi.estado()
      .then(({ data }) => {
        if (!vigente) return;
        setServidor(data);
        if (!data.activa) mover("DESCANSAR");
      })
      .catch(() => {
        // Sin el estado, se puede igual: si está apagada, lo dice al hablarle.
        if (vigente) setServidor({ activa: true, tope_por_dia: 0, usados_hoy: 0 });
      });
    permisoDelMicrofono().then((m) => { if (vigente) setMicrofono(m); });
    return () => { vigente = false; };
  }, [mover]);

  // Sin reconocimiento de voz (Firefox): se le escribe y contesta en voz alta.
  useEffect(() => {
    if (oido.disponible !== false || sinOido.current) return;
    sinOido.current = true;
    mover("SIN_OIDO");
  }, [oido.disponible, mover]);

  // Arranca sola una sola vez, si se cumplen las cinco condiciones.
  const intentoArrancar = useRef(false);
  useEffect(() => {
    if (intentoArrancar.current || !servidor || microfono === null || oido.disponible === null) return;
    if (voz.disponible === null) return;
    intentoArrancar.current = true;
    const condiciones: CondicionesParaArrancar = {
      hayOido: oido.disponible,
      microfono,
      tocoAntes: !!(navigator as Navigator & { userActivation?: { hasBeenActive: boolean } }).userActivation?.hasBeenActive,
      escucharAlEntrar,
      activa: servidor.activa,
    };
    if (!yaSaludo.current && estadoRef.current === "inicio" && puedeArrancarSola(condiciones)) saludarYEscuchar();
  }, [servidor, microfono, oido.disponible, voz.disponible, escucharAlEntrar, saludarYEscuchar]);

  // A los 8 s pensando, lo dice (en pruebas, el servidor se estaba durmiendo).
  useEffect(() => {
    if (estado !== "pensando") return;
    const t = setTimeout(() => setTardando(true), TARDANDO_MS);
    return () => clearTimeout(t);
  }, [estado]);

  // Escape la calla.
  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      if (estadoRef.current === "hablando") callar("CALLAR");
      else if (estadoRef.current === "pensando") callar("CANCELAR");
    };
    document.addEventListener("keydown", alTeclear);
    return () => document.removeEventListener("keydown", alTeclear);
  }, [callar]);

  // Pestaña oculta o fuera de la página: se corta el micrófono, la voz y el pedido. No vuelve sola.
  useEffect(() => {
    const cortarTodo = () => {
      useClara.getState().cortar();
      callarVoz();
      cancelarOido();
      conversando.current = false;
      respuestaTerminada.current = true;
      mover("OCULTA");
    };
    const alCambiarVisibilidad = () => { if (document.visibilityState === "hidden") cortarTodo(); };
    document.addEventListener("visibilitychange", alCambiarVisibilidad);
    window.addEventListener("pagehide", cortarTodo);
    return () => {
      document.removeEventListener("visibilitychange", alCambiarVisibilidad);
      window.removeEventListener("pagehide", cortarTodo);
    };
  }, [callarVoz, cancelarOido, mover]);

  // Al irse de la página, se corta el pedido (la voz y el micrófono los cortan sus hooks).
  useEffect(() => () => useClara.getState().cortar(), []);

  const alternarVoz = () => {
    const apagar = !vozApagada;
    setVozApagada(apagar);
    guardar("clara-voz-apagada", apagar ? "1" : "0");
    vozActiva.current = !apagar && voz.disponible === true;
    if (apagar) {
      callarVoz();
      // Si ya había terminado de llegar, termina de «hablar» ahora.
      if (estadoRef.current === "hablando" && respuestaTerminada.current) mover("TERMINO_DE_HABLAR");
    }
  };

  const cambiarEscucharAlEntrar = (si: boolean) => {
    setEscucharAlEntrar(si);
    guardar("clara-escuchar-al-entrar", si ? "1" : "0");
  };

  const probarVoz = () => {
    callarVoz();
    decirConVoz(limpiarParaHablar(DICHOS.pruebaDeVoz), DICHOS.pruebaDeVoz);
  };

  const borrar = () => {
    if (estadoRef.current === "hablando" || estadoRef.current === "pensando") callar("CALLAR");
    useClara.getState().borrar();
  };

  const quieta = estado === "inicio" || estado === "en_pausa" || estado === "sin_oido" || estado === "descansando";
  const conVoz = !vozApagada && voz.disponible === true;
  const subtitulo = estado === "escuchando"
    ? [oido.pendiente, oido.provisorio].filter(Boolean).join(" ")
    : estado === "hablando" ? (conVoz ? voz.fraseActual || ultimaFrase : ultimaFrase) : "";

  const estadoDicho = {
    escuchando: t("clara.estadoEscuchando", "Clara te está escuchando"),
    pensando: t("clara.estadoPensando", "Clara está pensando"),
    hablando: t("clara.estadoHablando", "Clara está hablando"),
    descansando: t("clara.estadoDescansando", "Clara está descansando. Probá más tarde."),
    inicio: t("clara.estadoQuieta", "No te estoy escuchando"),
    en_pausa: t("clara.estadoQuieta", "No te estoy escuchando"),
    sin_oido: t("clara.estadoQuieta", "No te estoy escuchando"),
  }[estado];

  // Lo que no anda del micrófono, con palabras de Clara (las de useDictado son las del brief).
  const avisoDelMicrofono = oido.problema && {
    sin_permiso: t("clara.micSinPermiso", "No tengo permiso para usar el micrófono. Habilitalo en el navegador (el candadito de la barra de direcciones) y tocá «Hablar con Clara». Mientras tanto, escribime."),
    no_deja: t("clara.micNoDeja", "El navegador no me deja escucharte en esta pantalla. Escribime y te contesto."),
    sin_microfono: t("clara.micNoHay", "No encuentro un micrófono. Escribime y te contesto."),
    sin_conexion: t("clara.micSinConexion", "Para escucharte, el navegador necesita conexión a internet. Fijate la conexión y tocá «Hablar con Clara», o escribime."),
    se_corto: t("clara.micSeCorto", "Se cortó el micrófono. Tocá «Hablar con Clara» para seguir, o escribime."),
  }[oido.problema];

  // La conversación vacía invita a lo que se puede hacer ahora.
  const conversacionVacia = estado === "descansando"
    ? t("clara.vaciaDescansando", "Todavía no hablaron.")
    : oido.disponible === false
      ? t("clara.vaciaSinOido", "Todavía no hablaron. Escribile y te contesta.")
      : t("clara.vacia", "Todavía no hablaron. Tocá «Hablar con Clara» o escribile.");

  return (
    <div className="mx-auto w-full max-w-6xl">
      <header className="mb-4">
        <h1 className="page-header">{t("clara.titulo", "Clara")}</h1>
        <p className="page-sub">{t("clara.bajada", "La cara del Escuadrón Lechuza")}</p>
      </header>

      <div className="grid gap-5 md:grid-cols-[minmax(0,1fr)_minmax(0,24rem)]">
        <section aria-label={t("clara.titulo", "Clara")} className="flex flex-col items-center gap-3">
          <div className="relative flex h-64 w-64 items-end justify-center overflow-hidden rounded-full bg-brand-50 dark:bg-slate-800 md:h-[min(52vh,22rem)] md:w-[min(52vh,22rem)]">
            <CaraDeClara
              estado={estado}
              conError={conError}
              hablando={voz.hablando}
              reloj={reloj}
              descripcion={estadoDicho}
              className="h-[92%] w-auto"
            />
          </div>

          {/* El estado: para el lector de pantalla, la frase entera; a la vista, corto y con
              el punto rojo mientras escucha (no solo el color: también la palabra). */}
          <p role="status" className="sr-only">{estadoDicho}</p>
          <p aria-hidden="true" className="flex min-h-[1.75rem] items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200">
            {estado === "escuchando" && (
              <span className="h-2.5 w-2.5 rounded-full bg-red-600 motion-safe:animate-pulse" />
            )}
            {estado === "escuchando"
              ? t("clara.teEscucho", "Te escucho")
              : estado === "pensando"
                ? t("clara.pensando", "Pensando…")
                : estado === "hablando"
                  ? t("clara.hablando", "Hablando")
                  : estadoDicho}
          </p>

          {/* El subtítulo: lo que está diciendo, o lo que va entendiendo de la persona (en cursiva). */}
          <p
            aria-hidden="true"
            lang="es"
            className={`min-h-[3.5rem] max-w-xl text-center text-lg leading-snug ${
              estado === "escuchando" ? "italic text-slate-600 dark:text-slate-400" : "text-slate-900 dark:text-slate-100"
            }`}
          >
            {subtitulo}
          </p>

          {estado === "pensando" && tardando && (
            <p className="max-w-md text-center text-sm text-slate-600 dark:text-slate-400">
              {ES_PRUEBAS
                ? t("clara.tardandoPruebas", "El servidor de pruebas se estaba durmiendo: la primera vez tarda hasta un minuto.")
                : t("clara.tardando", "Estoy tardando más de lo normal…")}
            </p>
          )}
          {estado === "sin_oido" && (
            <p className="max-w-md text-center text-sm text-slate-700 dark:text-slate-300">
              {t("clara.sinOido", "Este navegador no me deja escucharte (pasa en Firefox). Escribime y te contesto en voz alta.")}
            </p>
          )}
          {voz.disponible === false && (
            <p className="max-w-md text-center text-sm text-slate-700 dark:text-slate-300">
              {t("clara.sinVoz", "Este navegador no tiene una voz en castellano: te contesto por escrito.")}
            </p>
          )}
          {avisoDelMicrofono && quieta && (
            <p className="max-w-md text-center text-sm text-amber-800 dark:text-amber-300">{avisoDelMicrofono}</p>
          )}

          <ControlesDeClara
            estado={estado}
            vozApagada={vozApagada}
            vozDisponible={voz.disponible}
            onAlternarVoz={alternarVoz}
            onBotonGrande={alBotonGrande}
            bloqueada={voz.bloqueada}
            onDesbloquear={voz.desbloquear}
            escucharAlEntrar={escucharAlEntrar}
            onEscucharAlEntrar={cambiarEscucharAlEntrar}
            voces={voz.voces}
            vozElegida={voz.elegida}
            onElegirVoz={voz.elegir}
            onProbarVoz={probarVoz}
            puedeProbarVoz={quieta && voz.disponible === true && !vozApagada}
            onBorrar={borrar}
          />
        </section>

        <ConversacionDeClara
          mensajes={mensajes}
          onEnviar={(texto) => enviarAClara(texto, false)}
          puedeEnviar={!enviando && estado !== "pensando" && estado !== "descansando"}
          vacia={conversacionVacia}
          nota={ES_PRUEBAS ? t("clara.notaPruebas", "En pruebas, Clara contesta con frases armadas, sin la IA de verdad.") : null}
        />
      </div>
    </div>
  );
}
