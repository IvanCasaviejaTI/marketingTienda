"use client";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";
import CaraDeClara, { nuevoReloj, type RelojDeBoca } from "@/components/clara/CaraDeClara";
import CaraDeClara3D, { useCaraAlEntrar } from "@/components/clara/CaraDeClara3D";
import ConversacionDeClara from "@/components/clara/ConversacionDeClara";
import ControlesDeClara from "@/components/clara/ControlesDeClara";
import { useOidoDeClara, type MotivoDePausa } from "@/components/clara/useOidoDeClara";
import { useOidoLocal } from "@/components/clara/useOidoLocal";
import { useOidoQueGraba } from "@/components/clara/useOidoQueGraba";
import { useVozCompleta } from "@/components/clara/useVozDelServidor";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { claraApi, type EstadoDeClara } from "@/lib/api";
import { DICHOS, avisoDeDescarga, nombreDePila, primerSaludo, saludoDeNuevo } from "@/lib/clara/dichos";
import type { MotivoDeRespaldo } from "@/lib/clara/escena3d";
import {
  esSoloMiNombre, puedeArrancarSola, siguiente,
  type CondicionesParaArrancar, type EstadoClara, type EventoDeClara,
} from "@/lib/clara/estado";
import { fueraDelCodigo, limpiarParaHablar, partirEnFrases, sinMarkdown } from "@/lib/clara/frases";
import { avance, bajaAlSaludar, hayEntradaDeAudio, megas } from "@/lib/clara/oido-local";
import { elNavegadorNoAnda, elegirOido, reconocimientoConfiable, type CondicionesDelOido } from "@/lib/clara/turno";
import { useClara } from "@/store/clara";

/**
 * Clara, la cara del Escuadrón Lechuza (02/12/2026). Ivan: «quiero que sea una
 * humana que al entrar a la pantalla pueda oírnos». Desde el 03/12/2026, en
 * 3D y con la voz realista: «un humano tipo juego, que se note que es IA pero
 * que tenga forma realista… la voz debe ser lo más real».
 *
 * Esta página orquesta:
 * - el oído: el reconocimiento de voz del navegador donde anda (Chrome, Edge,
 *   Safari) y, en Firefox o donde no anda, el que graba cada turno: lo pasa a
 *   texto el servidor (POST /clara/escuchar) si tiene el servicio de voz y,
 *   si no, el mismo navegador con Whisper (el oído local, 03/12/2026: la
 *   primera vez baja el modelo, recién cuando se toca el micrófono);
 * - la voz: la del servidor (POST /clara/voz, frase por frase) si está; si
 *   no, o si se cae, speechSynthesis del navegador;
 * - la cara: la 3D (components/clara/CaraDeClara3D.tsx) y, si no hay WebGL,
 *   no carga o el equipo es lento, la dibujada; las dos siguen a la voz;
 * - la conversación con el servidor (POST /clara/hablar, con streaming).
 * En qué está Clara lo dice una máquina de estados pura (lib/clara/estado.ts).
 *
 * Mientras Clara habla, el micrófono queda cortado (si no, se escucharía a sí
 * misma). Para interrumpirla, «Callar» (o Escape). Al ocultar la pestaña se
 * corta todo y no vuelve sola.
 */

const ES_PRUEBAS = process.env.NEXT_PUBLIC_ENTORNO === "pruebas";
const TARDANDO_MS = 8000;

function sinSuscripcion() {
  return () => {};
}

/**
 * Lo que sabe el navegador de sí mismo: si su reconocimiento de voz es de los
 * que andan (Chrome, Edge, Safari), si lo tiene, si puede grabar y si puede
 * correr el oído local (un worker con WebAssembly y el remuestreo del audio).
 */
function delNavegador() {
  const w = window as unknown as {
    SpeechRecognition?: unknown; webkitSpeechRecognition?: unknown; OfflineAudioContext?: unknown; webkitOfflineAudioContext?: unknown;
  };
  const n = navigator as Navigator & { userAgentData?: { brands?: { brand: string }[] }; brave?: unknown };
  const marcas = n.userAgentData?.brands?.map((b) => b.brand) ?? null;
  return {
    confiable: reconocimientoConfiable(navigator.userAgent, marcas, !!n.brave),
    reconocimiento: !!(w.SpeechRecognition ?? w.webkitSpeechRecognition),
    grabar: typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia,
    local: typeof Worker !== "undefined" && typeof WebAssembly === "object" && !!(w.OfflineAudioContext ?? w.webkitOfflineAudioContext),
  };
}
let navegador: ReturnType<typeof delNavegador> | null = null;
const leerNavegador = () => (navegador ??= delNavegador());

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

/**
 * Si hay un micrófono conectado, con el permiso ya dado (el navegador no
 * pregunta nada). Si no sabe decirlo, sí: lo dice después el oído.
 */
async function hayMicrofonoConectado(): Promise<boolean> {
  try {
    const dispositivos = await navigator.mediaDevices?.enumerateDevices?.();
    return dispositivos ? hayEntradaDeAudio(dispositivos) : true;
  } catch {
    return true;
  }
}

export default function ClaraPage() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const nombre = nombreDePila(user?.full_name);

  const reloj = useRef<RelojDeBoca>(nuevoReloj());
  const [servidor, setServidor] = useState<EstadoDeClara | null>(null);
  const voz = useVozCompleta(reloj, !!servidor?.voz_del_servidor);
  const mensajes = useClara((s) => s.mensajes);
  const enviando = useClara((s) => s.enviando);
  // La cara: la 3D si se puede; si falla en la visita, la dibujada.
  const caraAlEntrar = useCaraAlEntrar();
  const [falloDe3d, setFalloDe3d] = useState<MotivoDeRespaldo | null>(null);
  const con3d = caraAlEntrar === "3d" && falloDe3d === null;

  const [estado, setEstado] = useState<EstadoClara>("inicio");
  const [conError, setConError] = useState(false);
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
  // Si la frase que llega está adentro de un bloque para copiar (no se lee en voz alta).
  const enCodigo = useRef(false);
  // Lo que agrega al saludo si para escuchar primero tiene que bajar el oído local.
  const avisoAlSaludar = useRef("");

  useEffect(() => { estadoRef.current = estado; }, [estado]);
  useEffect(() => { vozActiva.current = !vozApagada && voz.disponible === true; }, [vozApagada, voz.disponible]);

  const mover = useCallback((evento: EventoDeClara) => {
    setEstado((e) => siguiente(e, evento, { conversando: conversando.current, sinOido: sinOido.current }));
  }, []);

  const { decir: decirConVoz, terminar: terminarVoz, callar: callarVoz } = voz;

  /**
   * Dice una frase de la respuesta: la primera pasa a «hablando»; con la voz
   * apagada, solo se muestra. Lo que va en un bloque para copiar (una
   * fórmula, un mail armado) se ve en la conversación pero no se lee.
   */
  const decirFrase = useCallback((frase: string) => {
    const fuera = fueraDelCodigo(frase, enCodigo.current);
    enCodigo.current = fuera.enCodigo;
    if (frasesDichas.current === 0) mover("PRIMERA_FRASE");
    frasesDichas.current += 1;
    if (!fuera.hablar) return;
    const mostrar = sinMarkdown(fuera.hablar).trim();
    setUltimaFrase(mostrar);
    const hablar = limpiarParaHablar(fuera.hablar);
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
    // Si primero baja el oído local, lo dice (y no dice «Te escucho» todavía).
    const aviso = avisoAlSaludar.current;
    const hola = nosConocemos ? saludoDeNuevo(nombre, !aviso) : primerSaludo(nombre);
    const saludo = aviso ? `${hola} ${aviso}` : hola;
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
    enCodigo.current = false;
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
  // Si en esta visita ya entendió algo de voz: un «network» después de eso es
  // un corte de la red, no un navegador sin el servicio (ver elNavegadorNoAnda).
  const [yaEntendio, setYaEntendio] = useState(false);
  const alTurno = useCallback((texto: string): boolean => {
    if (useClara.getState().enviando) return false;
    setYaEntendio(true);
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

  // Qué oído: el del navegador donde anda; en Firefox (o si el del navegador
  // no anda), el que graba: lo pasa a texto el servidor si tiene el servicio
  // de voz y, si no, el navegador (el oído local); si tampoco se puede,
  // ninguno (se le escribe).
  const nav = useSyncExternalStore(sinSuscripcion, leerNavegador, () => null);
  const [navegadorNoAnda, setNavegadorNoAnda] = useState(false);
  const condicionesDelOido: CondicionesDelOido | null = nav === null ? null : {
    hayReconocimiento: nav.reconocimiento,
    reconocimientoConfiable: nav.confiable,
    servidor: servidor ? !!servidor.oido_del_servidor : null,
    puedeGrabar: nav.grabar,
    navegadorNoAnda,
    puedeLocal: nav.local,
    localNoAnda: false,
  };
  // El oído local solo mira la caché mientras sea el de la visita; recién
  // baja algo al tocar el micrófono.
  const oidoLocal = useOidoLocal(condicionesDelOido !== null && elegirOido(condicionesDelOido) === "local");
  const localNoAnda = oidoLocal.fase.fase === "no_pudo";
  const modoOido = condicionesDelOido === null ? null : elegirOido({ ...condicionesDelOido, localNoAnda });
  const graba = modoOido === "servidor" || modoOido === "local";
  const oidoDelNavegador = useOidoDeClara({ escuchar: estado === "escuchando" && modoOido === "navegador", alTurno, alPausa });
  const oidoQueGraba = useOidoQueGraba({
    escuchar: estado === "escuchando" && graba,
    quien: modoOido === "local" ? "local" : "servidor",
    local: oidoLocal,
    alTurno,
    alPausa,
  });
  const oido = graba ? oidoQueGraba : oidoDelNavegador;
  // Si el reconocimiento del navegador dice que no va a andar (el servicio no
  // está o no deja), el resto de la visita escucha el que graba, si puede.
  if (!navegadorNoAnda && elNavegadorNoAnda(oidoDelNavegador.codigo ?? null, yaEntendio)) setNavegadorNoAnda(true);
  const { empezar: empezarOido } = oido;
  const { cancelar: cancelarOidoDelNavegador } = oidoDelNavegador;
  const { cancelar: cancelarOidoQueGraba } = oidoQueGraba;
  const cancelarOido = useCallback(() => {
    cancelarOidoDelNavegador();
    cancelarOidoQueGraba();
  }, [cancelarOidoDelNavegador, cancelarOidoQueGraba]);
  useEffect(() => { cancelarOidoRef.current = cancelarOido; }, [cancelarOido]);

  // Lo que agrega al saludo: si el oído es el local y todavía falta bajarlo
  // (con el micrófono bloqueado no: no va a bajar nada).
  const faltaBajar = bajaAlSaludar({ oido: modoOido, fase: oidoLocal.fase.fase, faltan: oidoLocal.faltan, microfono });
  useEffect(() => {
    avisoAlSaludar.current = faltaBajar > 0 ? avisoDeDescarga(megas(faltaBajar)) : "";
  }, [faltaBajar]);

  /** Callar o cancelar: corta el pedido y la voz. */
  const callar = useCallback((evento: "CALLAR" | "CANCELAR") => {
    useClara.getState().cortar();
    callarVoz();
    respuestaTerminada.current = true;
    acumulado.current = "";
    setTardando(false);
    mover(evento);
  }, [callarVoz, mover]);

  /**
   * Pide el micrófono en el toque, si todavía no se sabe (así el navegador
   * pregunta una vez). Dice si hay micrófono con permiso: con el permiso ya
   * dado, si hay uno conectado (si no, el oído local bajaba los 94 MB igual).
   */
  const pedirMicrofono = useCallback((): Promise<boolean> => {
    if (microfono === "granted") return hayMicrofonoConectado();
    if (microfono === "denied" || !navigator.mediaDevices?.getUserMedia) return Promise.resolve(false);
    return navigator.mediaDevices.getUserMedia({ audio: true })
      .then((s) => {
        s.getTracks().forEach((pista) => pista.stop());
        setMicrofono("granted");
        return true;
      })
      .catch(() => {
        setMicrofono("denied");
        return false;
      });
  }, [microfono]);

  const { prepararEnElToque } = voz;
  const { preparar: prepararOidoLocal } = oidoLocal;
  const alBotonGrande = useCallback(() => {
    // En el toque: el audio de la voz del servidor queda habilitado (iPhone).
    prepararEnElToque();
    switch (estadoRef.current) {
      case "inicio":
      case "en_pausa":
        // El oído local se empieza a bajar ya, mientras saluda (nunca al
        // entrar), si hay micrófono con permiso: sin eso no sirve.
        void pedirMicrofono().then((hay) => { if (hay && modoOido === "local") void prepararOidoLocal(); });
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
  }, [prepararEnElToque, pedirMicrofono, modoOido, prepararOidoLocal, saludarYEscuchar, empezarOido, mover, callar]);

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

  // Sin ningún oído (Firefox sin el del servidor ni el local, o el local no
  // pudo prepararse): Clara dice que en este navegador no puede escuchar; se
  // le escribe y contesta en voz alta. Nunca «Te escucho» sin escuchar: si
  // estaba hablando, al terminar queda quieta.
  useEffect(() => {
    if (modoOido !== "ninguno" || sinOido.current) return;
    sinOido.current = true;
    conversando.current = false;
    mover("SIN_OIDO");
  }, [modoOido, mover]);

  // Si el oído del navegador no anduvo y el que graba sí puede, sigue con ese
  // (el local, solo si ya está guardado: no baja nada sin un toque).
  useEffect(() => {
    if (!navegadorNoAnda || !graba || estadoRef.current !== "en_pausa") return;
    if (modoOido === "local" && oidoLocal.faltan !== 0) return;
    conversando.current = true;
    mover("EMPEZAR");
  }, [navegadorNoAnda, graba, modoOido, oidoLocal.faltan, mover]);

  // Arranca sola una sola vez, si se cumplen las cinco condiciones. Con el
  // oído local, solo si ya está guardado: el modelo no se baja al entrar.
  const intentoArrancar = useRef(false);
  const localGuardado = oidoLocal.faltan === null ? null : oidoLocal.faltan === 0;
  useEffect(() => {
    if (intentoArrancar.current || !servidor || microfono === null || modoOido === null) return;
    if (voz.disponible === null) return;
    if (modoOido === "local" && localGuardado === null) return;
    intentoArrancar.current = true;
    const condiciones: CondicionesParaArrancar = {
      hayOido: modoOido !== "ninguno" && (modoOido !== "local" || localGuardado === true),
      microfono,
      tocoAntes: !!(navigator as Navigator & { userActivation?: { hasBeenActive: boolean } }).userActivation?.hasBeenActive,
      escucharAlEntrar,
      activa: servidor.activa,
    };
    if (!yaSaludo.current && estadoRef.current === "inicio" && puedeArrancarSola(condiciones)) saludarYEscuchar();
  }, [servidor, microfono, modoOido, localGuardado, voz.disponible, escucharAlEntrar, saludarYEscuchar]);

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
  // El oído que graba, mientras se prepara (baja el modelo) o pasa a texto lo
  // que oyó, no está escuchando: ni punto rojo ni «Te escucho», y la cara
  // (con su chip) es la de pensar.
  const preparandoOido = estado === "escuchando" && graba
    && (oido.etapa === "preparando" || (modoOido === "local" && oidoLocal.fase.fase !== "listo"));
  const entendiendo = estado === "escuchando" && graba && oido.etapa === "transcribiendo";
  const estadoDeLaCara: EstadoClara = preparandoOido || entendiendo ? "pensando" : estado;
  // Escuchando: lo que va entendiendo el navegador o, con el oído que graba
  // (que entiende recién al final del turno), si está oyendo voz.
  const loQueEscucha = graba
    ? oido.etapa === "oyendo" ? t("clara.teOigo", "Te estoy oyendo…") : ""
    : [oido.pendiente, oido.provisorio].filter(Boolean).join(" ");
  const subtitulo = estado === "escuchando"
    ? loQueEscucha
    : estado === "hablando" ? (conVoz ? voz.fraseActual || ultimaFrase : ultimaFrase) : "";

  const estadoDicho = preparandoOido
    ? t("clara.estadoPreparandoOido", "Clara está preparando el oído")
    : entendiendo
      ? t("clara.estadoEntendiendo", "Clara está entendiendo lo que dijiste")
      : {
        escuchando: t("clara.estadoEscuchando", "Clara te está escuchando"),
        pensando: t("clara.estadoPensando", "Clara está pensando"),
        hablando: t("clara.estadoHablando", "Clara está hablando"),
        descansando: t("clara.estadoDescansando", "Clara está descansando. Probá más tarde."),
        inicio: t("clara.estadoQuieta", "No te estoy escuchando"),
        en_pausa: t("clara.estadoQuieta", "No te estoy escuchando"),
        sin_oido: t("clara.estadoQuieta", "No te estoy escuchando"),
      }[estado];

  // El oído local bajándose (la primera vez) o armándose: con palabras de Clara y el avance.
  const faseLocal = oidoLocal.fase;
  const avanceLocal = faseLocal.fase === "bajando" ? avance(faseLocal.descarga) : null;
  // (Si ya estaba guardado, alcanza con «Preparando el oído…» arriba: sale de la caché en un momento.)
  const preparacionLocal = modoOido === "local" && (oidoLocal.faltan ?? 0) > 0
    && (faseLocal.fase === "bajando" || faseLocal.fase === "cargando");
  // Si el oído local no pudo: por qué, para pedir que le escriban.
  const sinOidoLocal = faseLocal.fase === "no_pudo"
    ? faseLocal.motivo === "descarga"
      ? t("clara.sinOidoLocalDescarga", "No pude bajar lo que necesito para escucharte en este navegador. Escribime y te contesto en voz alta (si recargás la página, lo intento de nuevo).")
      : t("clara.sinOidoLocalEquipo", "En esta computadora no puedo pasar tu voz a texto dentro del navegador. Escribime y te contesto en voz alta.")
    : null;

  // Lo que no anda del micrófono, con palabras de Clara (las de useDictado son las del brief).
  const avisoDelMicrofono = oido.problema && {
    sin_permiso: t("clara.micSinPermiso", "No tengo permiso para usar el micrófono. Habilitalo en el navegador (el candadito de la barra de direcciones) y tocá «Hablar con Clara». Mientras tanto, escribime."),
    no_deja: t("clara.micNoDeja", "El navegador no me deja escucharte en esta pantalla. Escribime y te contesto."),
    sin_microfono: t("clara.micNoHay", "No encuentro un micrófono. Escribime y te contesto."),
    sin_conexion: t("clara.micSinConexion", "Para escucharte, el navegador necesita conexión a internet. Fijate la conexión y tocá «Hablar con Clara», o escribime."),
    se_corto: t("clara.micSeCorto", "Se cortó el micrófono. Tocá «Hablar con Clara» para seguir, o escribime."),
    tope_del_dia: t("clara.micTope", "Por hoy ya te escuché un montón: escribime y te contesto."),
    muy_seguido: t("clara.micMuySeguido", "Me llegaron muchos audios seguidos. Esperá un minuto y tocá «Hablar con Clara», o escribime."),
    sin_servicio: t("clara.micSinServicio", "El servicio que pasa tu voz a texto no anda en este momento. Escribime y te contesto, o probá de nuevo en un rato."),
  }[oido.problema];

  // La conversación vacía invita a lo que se puede hacer ahora.
  const conversacionVacia = estado === "descansando"
    ? t("clara.vaciaDescansando", "Todavía no hablaron.")
    : modoOido === "ninguno"
      ? t("clara.vaciaSinOido", "Todavía no hablaron. Escribile y te contesta.")
      : t("clara.vacia", "Todavía no hablaron. Tocá «Hablar con Clara» o escribile.");

  return (
    <div className="mx-auto w-full max-w-6xl space-y-4">
      <header>
        <h1 className="page-header">{t("clara.titulo", "Clara")}</h1>
        <p className="page-sub">{t("clara.bajada", "Tu asistente del equipo")}</p>
      </header>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(25rem,1.1fr)]">
        <section aria-label={t("clara.titulo", "Clara")} className="flex flex-col items-center gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-white/10 dark:bg-navy-900">
          {con3d ? (
            // Clara en 3D; si no está disponible, se muestra la versión dibujada.
            <CaraDeClara3D
              estado={estadoDeLaCara}
              conError={conError}
              hablando={voz.hablando}
              reloj={reloj}
              descripcion={estadoDicho}
              onFallo={setFalloDe3d}
              className="w-full max-w-sm"
            />
          ) : caraAlEntrar === null ? (
            <div aria-hidden className="aspect-[9/10] w-full max-w-sm rounded-2xl bg-slate-50 dark:bg-slate-800" />
          ) : (
            <div className="flex aspect-[9/10] w-full max-w-sm items-end justify-center overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 dark:border-white/10 dark:bg-slate-800">
              <CaraDeClara
                estado={estadoDeLaCara}
                conError={conError}
                hablando={voz.hablando}
                reloj={reloj}
                descripcion={estadoDicho}
                className="h-[94%] w-auto max-w-full"
              />
            </div>
          )}

          {/* El estado: para el lector de pantalla, la frase entera; a la vista, corto y con
              el punto rojo mientras escucha (no solo el color: también la palabra). */}
          <p role="status" className="sr-only">{estadoDicho}</p>
          <p aria-hidden="true" className="flex min-h-8 items-center gap-2 rounded-full bg-slate-100 px-3 text-xs font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
            {estado === "escuchando" && !preparandoOido && !entendiendo && (
              <span className="h-2.5 w-2.5 rounded-full bg-red-600 motion-safe:animate-pulse" />
            )}
            {preparandoOido
              ? t("clara.preparandoOido", "Preparando el oído…")
              : entendiendo
                ? t("clara.teEstoyEntendiendo", "Te estoy entendiendo…")
                : estado === "escuchando"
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
            className={`min-h-12 max-w-xl px-2 text-center text-sm leading-relaxed ${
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
          {preparacionLocal && (
            // La primera vez en este navegador: lo que baja, con sus palabras y el avance.
            <div className="w-full max-w-md text-center" aria-live="polite">
              <p className="text-sm text-slate-700 dark:text-slate-300">
                {faseLocal.fase === "cargando" || (avanceLocal && avanceLocal.porcentaje >= 100)
                  ? t("clara.oidoLocalYaCasi", "Ya casi: estoy armando el oído…")
                  : t("clara.oidoLocalBajando", "Para escucharte en este navegador bajo una sola vez unos {{mb}} MB. Después queda guardado, y tu voz se pasa a texto acá, en tu computadora: no sale de ella.", { mb: megas(oidoLocal.faltan ?? 0) })}
              </p>
              {avanceLocal && (
                <>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800"
                    role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={avanceLocal.porcentaje}
                    aria-label={t("clara.oidoLocalAvance", "Lo que bajó del oído")}>
                    <div className="h-full rounded-full bg-brand-500 transition-[width] duration-200" style={{ width: `${avanceLocal.porcentaje}%` }} />
                  </div>
                  <p aria-hidden="true" className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                    {t("clara.oidoLocalMegas", "{{bajados}} de {{total}} MB", { bajados: avanceLocal.megasBajados, total: avanceLocal.megasTotales })}
                  </p>
                </>
              )}
            </div>
          )}
          {estado === "sin_oido" && (
            <p className="max-w-md text-center text-sm text-slate-700 dark:text-slate-300">
              {sinOidoLocal ?? t("clara.sinOido", "En este navegador no puedo escucharte. Escribime y te contesto en voz alta.")}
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
            preparandoOido={preparandoOido}
            vozApagada={vozApagada}
            vozDisponible={voz.disponible}
            onAlternarVoz={alternarVoz}
            onBotonGrande={alBotonGrande}
            bloqueada={voz.bloqueada}
            onDesbloquear={voz.desbloquear}
            escucharAlEntrar={escucharAlEntrar}
            onEscucharAlEntrar={cambiarEscucharAlEntrar}
            voces={voz.voces}
            vozDelServidor={voz.origen === "servidor"}
            servicioDeVoz={!!servidor?.voz_del_servidor}
            quienEscucha={modoOido === "servidor" || modoOido === "local" ? modoOido : "navegador"}
            busquedaWeb={!!servidor?.busqueda_web}
            vozElegida={voz.elegida}
            onElegirVoz={voz.elegir}
            onProbarVoz={probarVoz}
            puedeProbarVoz={quieta && voz.disponible === true && !vozApagada}
            onBorrar={borrar}
          />
        </section>

        <ConversacionDeClara
          mensajes={mensajes}
          onEnviar={(texto) => {
            // El envío es un toque: el audio de la voz del servidor queda habilitado (iPhone).
            prepararEnElToque();
            enviarAClara(texto, false);
          }}
          puedeEnviar={!enviando && estado !== "pensando" && estado !== "descansando"}
          vacia={conversacionVacia}
          nota={ES_PRUEBAS ? t("clara.notaPruebas", "En pruebas, Clara contesta con frases armadas, sin la IA de verdad.") : null}
        />
      </div>
    </div>
  );
}
