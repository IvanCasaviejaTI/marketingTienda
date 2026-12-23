"use client";
// Registrar una acción a un grupo (etapa 4, 22/12/2026): desde «Grupos para accionar» o desde las predicciones de un
// grupo del filtro general. Qué se hizo (nombre, qué se mandó u ofreció, canal y fechas) y, antes de registrar, la
// previa del servidor: cuántos recibirían, cuántos quedan de control y el efecto mínimo que se va a poder ver (lo que
// advirtió Valentina: con un control chico, solo se ve un efecto grande). Si la lista cambió desde que esta persona la
// bajó, lo dice. Al registrar, el servidor rearma la lista con los mismos parámetros que «Bajar lista» (el navegador
// nunca manda ids) y la deja guardada; el camino que propone es bajar la lista de la acción.
//
// Lo que encontró la prueba (22/12/2026): una acción vieja se arma con el mes de antes de su inicio (lo dice), no se
// registra si la lista es de después del inicio o si un lado queda con menos de 30 (el botón se apaga y dice por qué),
// avisa si los lados quedan desparejos, si ya hay otra acción a este grupo con los mismos meses (por si es la misma) y,
// si el grupo ya tuvo otra, que esta lleva un sorteo nuevo. La ventana va arriba del botón de Valentina.
//
// Las herramientas (22/12/2026): en el marco común de las ventanas (components/ui/Ventana.tsx: el foco queda adentro,
// Escape cierra, el foco vuelve al botón y en el celular ocupa la pantalla). Al terminar, «Ver en Acciones».
//
// Etapa 6: se reusa para los VIP que hoy no calificarían (el grupo no_calificarian, desde Selección › Hoy). Si ese
// cálculo no se pudo hacer, el servidor contesta 404 con el «Acá va»: va adentro de la ventana y no se registra nada.
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { CheckCircle2, Download, Loader2, TriangleAlert } from "lucide-react";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import Ventana from "@/components/ui/Ventana";
import { aParametros, mesEn, type Filtro, type Traducir } from "@/lib/clientes-vip/filtro";
import {
  avisoDeLaPrevia, avisosDeLaPrevia, bloqueoDeLaPrevia, faltaEnLaAccion, pesos, tipoDeGrupo, ventanasDeAccion,
  type CanalDeAccion, type PreviaDeAccion,
} from "@/lib/clientes-vip/acciones";
import { numero } from "@/lib/clientes-vip/tipos";
import { CamposDeLaAccion, CuandoSeMide, bajarListaDeAccion } from "./Acciones";

const NOTA = "text-slate-500 dark:text-slate-400";

/** Hoy, AAAA-MM-DD, en la hora de la computadora. */
function hoy(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export type GrupoParaRegistrar = { clave: string; nombre: string; clientes: number | null; mes: string; filtro: Filtro | null };

export default function RegistrarAccion({ grupo, onCerrar, onRegistrada, onVerAcciones, onOcupado, intentoDeCerrar }: {
  grupo: GrupoParaRegistrar; onCerrar: () => void; onRegistrada: () => void
  /** Lleva a la herramienta Acciones (sin él, ya se está ahí: no va el botón). */
  onVerAcciones?: () => void
  /** Mientras guarda (no se cierra con «atrás»: la acción quedaría registrada sin que se vea). */
  onOcupado?: (ocupado: boolean) => void
  /** Sube si se intentó cerrar con «atrás» mientras guardaba (la ventana avisa). */
  intentoDeCerrar?: number
}) {
  const { t: t0, i18n } = useTranslation();
  const t = t0 as unknown as Traducir;
  const idioma = i18n.language;
  const [x, setX] = useState({ nombre: "", que: "", canal: "mail" as CanalDeAccion, desde: hoy(), hasta: hoy() });
  const [previa, setPrevia] = useState<{ pedido: string; datos: PreviaDeAccion | null; error: boolean; acaVa?: string | null } | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hecha, setHecha] = useState<{ id: number; medida: boolean } | null>(null);
  const [bajando, setBajando] = useState(false);
  useEffect(() => { onOcupado?.(guardando); }, [guardando, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);
  const falta = faltaEnLaAccion(x);
  const v = ventanasDeAccion(x.desde, x.hasta);
  // La previa depende del mes de inicio (la lista se arma con el de antes si la pantalla está en uno posterior) y de
  // los meses con que se mide: se pide de nuevo solo si cambia eso.
  const pedido = `${grupo.clave}|${grupo.mes}|${v ? `${v.despues[0]}|${v.cierre}` : "-"}`;

  useEffect(() => {
    let vigente = true;
    const conFechas = v ? { desde: x.desde, hasta: x.hasta } : {};
    clientesVipApi.previaAccion({ clave: grupo.clave, mes: grupo.mes, filtro: grupo.filtro, ...conFechas })
      .then(({ data }) => { if (vigente) setPrevia({ pedido, datos: data, error: false }); })
      .catch((e) => {
        if (!vigente) return;
        // 404 con el «Acá va» (el grupo no se pudo calcular, como no_calificarian): se dice tal cual y no se registra.
        const status = (e as { response?: { status?: number } } | null)?.response?.status;
        setPrevia({ pedido, datos: null, error: true, acaVa: status === 404 ? extractErrorDetail(e, "") || null : null });
      });
    return () => { vigente = false; };
    // Las fechas entran por la cantidad de meses (va en `pedido`).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pedido]);

  async function registrar() {
    if (falta) return;
    setGuardando(true);
    setError(null);
    try {
      const { data } = await clientesVipApi.registrarAccion({
        ...x, nombre: x.nombre.trim(), que: x.que.trim(), clave: grupo.clave, mes: grupo.mes,
        filtro: grupo.filtro ? aParametros(grupo.filtro) : {},
      });
      setHecha({ id: data.id, medida: data.medida });
      onRegistrada();
    } catch (e) {
      setError(extractErrorDetail(e, t("clientesVip.acciones.registrar.error")));
    } finally {
      setGuardando(false);
    }
  }

  async function bajar() {
    if (!hecha) return;
    setBajando(true);
    setError(null);
    try {
      await bajarListaDeAccion(hecha.id);
    } catch {
      setError(t("clientesVip.acciones.noSeBajo"));
    } finally {
      setBajando(false);
    }
  }

  const p = previa?.pedido === pedido ? previa : null;
  const aviso = p?.datos ? avisoDeLaPrevia(t, p.datos) : null;
  const bloqueo = bloqueoDeLaPrevia(t, idioma, p?.datos);
  const otros = p?.datos ? avisosDeLaPrevia(t, p.datos) : [];
  const venta = p?.datos?.venta;
  const minimo = venta && !venta.muy_chico && !venta.chico && venta.minimo_pct !== null
    ? t(p?.datos?.para_5 ? "clientesVip.acciones.registrar.minimoConN" : "clientesVip.acciones.registrar.minimo",
        { minimo: pesos(venta.minimo), pct: numero(venta.minimo_pct, 0), n: numero(p?.datos?.para_5) })
    : null;
  // Con la pantalla en un mes posterior al inicio, los grupos que se arman por mes (la frecuencia y los del filtro) se
  // arman con el mes de antes del inicio: lo dice.
  const mesDeLaLista = p?.datos?.grupo.mes ?? null;
  const otroMes = v && mesDeLaLista && (tipoDeGrupo(grupo.clave) === "frecuencia" || grupo.filtro) && grupo.mes >= v.despues[0]
    && mesDeLaLista !== grupo.mes
    ? t("clientesVip.acciones.registrar.otroMes", { inicio: mesEn(v.despues[0], idioma), mes: mesEn(mesDeLaLista, idioma) })
    : null;

  // Los botones van al pie de la ventana (en el celular quedaban al final del formulario, fuera de la primera pantalla:
  // prueba del 22/12/2026), de 44 px en el celular; el principal ocupa el ancho.
  const BOTON = "min-h-[44px] px-4 py-2 md:min-h-[40px]";
  const pie = hecha ? (
    <>
      <button type="button" onClick={bajar} disabled={bajando} className={`btn-primary ${BOTON} w-full md:w-auto`}>
        {bajando ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Download size={14} aria-hidden />}
        {t("clientesVip.acciones.registrar.bajar")}
      </button>
      {onVerAcciones && (
        <button type="button" onClick={onVerAcciones} className={`btn-secondary ${BOTON} flex-1 md:flex-none`}>{t("clientesVip.acciones.verEnAcciones")}</button>
      )}
      <button type="button" onClick={onCerrar} className={`btn-secondary ${BOTON} flex-1 md:flex-none`}>{t("clientesVip.acciones.registrar.cerrar")}</button>
    </>
  ) : (
    <>
      <button type="button" onClick={onCerrar} className={`btn-secondary ${BOTON} flex-1 md:flex-none`}>{t("clientesVip.acciones.cancelar")}</button>
      <button type="button" onClick={registrar} disabled={!!falta || !!bloqueo || guardando || !!p?.acaVa} className={`btn-primary ${BOTON} flex-1 md:flex-none`}>
        {guardando && <Loader2 size={14} className="animate-spin" aria-hidden />}
        {t(guardando ? "clientesVip.acciones.registrar.guardando" : "clientesVip.acciones.registrar.guardar")}
      </button>
    </>
  );

  return (
    // Arriba del botón de Valentina (en el celular tapaba el final de la ventana): lo hace el marco común. Mientras
    // guarda no se cierra (la acción quedaría registrada sin que se vea).
    <Ventana titulo={t("clientesVip.acciones.registrar.titulo")} onCerrar={onCerrar} bloqueada={guardando} pie={pie}
             intentoDeCerrar={intentoDeCerrar}
             bajada={<span className="break-words">{t("clientesVip.acciones.registrar.grupo", { grupo: grupo.nombre })}</span>}>
        {hecha ? (
          <div className="space-y-4">
            <p className="flex items-start gap-2 text-sm text-slate-800 dark:text-slate-100">
              <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-[#2a78d6] dark:text-[#5ea2ee]" aria-hidden />
              {t(hecha.medida ? "clientesVip.acciones.registrar.listoMedida" : "clientesVip.acciones.registrar.listo")}
            </p>
            <p className={`text-xs leading-relaxed ${NOTA}`}>{t("clientesVip.acciones.registrar.aviso")}</p>
            {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
          </div>
        ) : (
          <div className="space-y-4">
            {/* La previa: cuántos reciben, cuántos de control y cuánto efecto se va a poder ver. */}
            <div className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800/60">
              {!p ? (
                <p className={`flex items-center gap-2 text-xs ${NOTA}`}><Loader2 size={13} className="animate-spin" aria-hidden />{t("clientesVip.acciones.registrar.calculando")}</p>
              ) : p.acaVa ? (
                <p role="alert" className="text-sm text-slate-700 dark:text-slate-200">{p.acaVa}</p>
              ) : p.error || !p.datos ? (
                <p className={`text-xs ${NOTA}`}>{t("clientesVip.acciones.registrar.noSePrevia")}</p>
              ) : (
                <>
                  <p className="text-slate-800 dark:text-slate-100">
                    {t("clientesVip.acciones.registrar.previa", { r: numero(p.datos.recibirian), c: numero(p.datos.control) })}
                  </p>
                  {otroMes && <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>{otroMes}</p>}
                  {minimo && <p className={`mt-1 text-xs leading-relaxed ${NOTA}`}>{minimo}</p>}
                  {bloqueo && (
                    <p role="alert" className="mt-2 flex items-start gap-1.5 text-xs font-medium leading-relaxed text-red-700 dark:text-red-400">
                      <TriangleAlert size={13} className="mt-0.5 shrink-0" aria-hidden /> <span>{bloqueo}</span>
                    </p>
                  )}
                  {[...(aviso ? [{ texto: aviso, fuerte: true }] : []), ...otros].map((x) => (
                    <p key={x.texto} className={`mt-2 flex items-start gap-1.5 text-xs leading-relaxed ${x.fuerte ? "text-amber-900 dark:text-amber-200" : NOTA}`}>
                      {x.fuerte && <TriangleAlert size={13} className="mt-0.5 shrink-0" aria-hidden />} <span>{x.texto}</span>
                    </p>
                  ))}
                </>
              )}
            </div>

            <CamposDeLaAccion valores={x} onCambio={setX} t={t} idPrefijo="registrar" />
            {!falta && <CuandoSeMide desde={x.desde} hasta={x.hasta} t={t} idioma={idioma} />}
            {falta && (x.nombre || x.que || falta === "fechas" || falta === "largo") && (
              <p className="text-xs text-amber-800 dark:text-amber-300">{t(`clientesVip.acciones.registrar.falta.${falta}`)}</p>
            )}
            <p className={`text-xs leading-relaxed ${NOTA}`}>{t("clientesVip.acciones.registrar.aviso")}</p>
            {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error}</p>}
          </div>
        )}
    </Ventana>
  );
}
