"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, AlertTriangle, ArrowLeft, BadgeCheck, CheckCircle2, ChevronLeft, ChevronRight, Download, Loader2, Save, Send, X, XCircle } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "react-i18next";
import { cenefasV2Api } from "@/lib/api";
import { alternarSeleccion, seleccionUnica, type Seleccion } from "@/lib/cenefas/seleccion";
import { acumularOverride, afectaAlArchivo, overrideEliminado, sacarCuadros } from "@/lib/cenefas/overrides";
import type { CenefaComponent, CenefaLote, CenefaLoteItem, CenefaRule, CenefaTemplate, ComponentOverride } from "@/types/cenefas";
import Canvas from "@/components/cenefas/editor/Canvas";
import PropertiesPanel from "@/components/cenefas/editor/PropertiesPanel";
import RulesPanel from "@/components/cenefas/editor/RulesPanel";
import AvisosSolape from "@/components/cenefas/AvisosSolape";
import AvisosDesborde from "@/components/cenefas/AvisosDesborde";
import RevisionConLucia, { type TemaRevision } from "@/components/cenefas/convertidor/RevisionConLucia";
import { temasDeCajasFuera, type CajaFuera } from "@/lib/cenefas/cajasFuera";

// Preview de un lote: se recorren de a una las cenefas que se van a generar,
// con siguiente/anterior, viendo la primera página de cada una.
//
// El listado del lote viene LIVIANO (solo estados). El preview de una cenefa
// --definición de componentes + productos-- se pide aparte, y solo el de la
// que se está mirando: traer los 16 en cada polling significaba leer de la
// base varios MB por vuelta, compitiendo con los mismos workers que están
// generando las cenefas. O sea, mirar la pantalla hacía que tardara más.
//
// Cada cenefa del lote es su propio job con su propia plantilla -- mover o
// redimensionar acá edita SOLO la que se está mirando (Canvas.tsx ya vincula
// entre bandas de una misma hoja multi-producto; una cenefa del lote no tiene
// nada que ver con la de al lado, cada una guarda sus propios cambios).

const POLL_MS = 2500;

interface LotePreviewStepProps {
  loteId: string;
  onBack: () => void;
}

export default function LotePreviewStep({ loteId, onBack }: LotePreviewStepProps) {
  const { t } = useTranslation();
  const [lote, setLote] = useState<CenefaLote | null>(null);
  const [noEncontrado, setNoEncontrado] = useState(false);
  const [indice, setIndice] = useState(0);
  const [detalle, setDetalle] = useState<CenefaLoteItem | null>(null);
  // Las cajas de la cenefa que se está mirando que pasan el borde del papel,
  // como las mide el lienzo (H-206).
  const [cajasFuera, setCajasFuera] = useState<CajaFuera[]>([]);
  const [confirmando, setConfirmando] = useState(false);
  const [yaConfirmado, setYaConfirmado] = useState(false);
  const [descargando, setDescargando] = useState(false);
  const [bajandoUna, setBajandoUna] = useState<string | null>(null);
  const [verificando, setVerificando] = useState(false);
  const [verifNegativa, setVerifNegativa] = useState(false);
  // Selección local (esta pantalla no usa el store del editor). Va entera en
  // un solo estado —lista de marcados + primario— porque las dos partes
  // cambian siempre juntas. La regla de cómo se suman y se sacan vive en
  // lib/cenefas/seleccion.ts, compartida con el store, para que Ctrl + click
  // se comporte igual acá que en el editor completo.
  const [seleccion, setSeleccion] = useState<Seleccion>({ ids: [], primary: null });
  const selectedComponentId  = seleccion.primary;
  const selectedComponentIds = seleccion.ids;

  const setSelectedComponentId = useCallback(
    (id: string | null) => setSeleccion(seleccionUnica(id)), [],
  );
  const toggleComponentSelection = useCallback(
    (id: string) => setSeleccion((s) => alternarSeleccion(s, id)), [],
  );
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [savingTemplates, setSavingTemplates] = useState(false);
  // Espejo en estado de templatesEditados.current.size, solo para el render
  // del modal — un ref no se puede leer durante el render (React no
  // garantiza que esté al día ahí).
  const [cantPlantillasEditadas, setCantPlantillasEditadas] = useState(0);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const dlRef = useRef<HTMLAnchorElement>(null);

  // Por job (cenefa del lote), lo que la persona ajustó en el canvas —
  // arrastre = base_bounds; resize con los 4 puntos = base_bounds +
  // style.font_size (+ segments si es multi-segmento). Se manda tal cual a
  // confirmLote, uno por job, sin importar cuántas cenefas distintas se
  // hayan tocado.
  const overridesPorJob = useRef<Record<string, Record<string, ComponentOverride>>>({});
  // Por plantilla (templateId), el último `template_def` con los cambios ya
  // aplicados — de acá sale lo que se manda a updateTemplate si la persona
  // elige "Guardar" en el modal. Varias cenefas del lote pueden compartir
  // plantilla; se guarda la versión más reciente de cada una.
  const templatesEditados = useRef<Map<string, CenefaTemplate>>(new Map());
  // Por job, la lista completa de reglas de visibilidad tal como quedó
  // despues de agregar/borrar alguna revisando esa cenefa puntual — se
  // manda entera (no un diff) a confirmLote, igual que hace el editor
  // completo con la plantilla (ver RulesPanel.tsx).
  const rulesPorJob = useRef<Record<string, CenefaRule[]>>({});
  const [panelDerechoTab, setPanelDerechoTab] = useState<"propiedades" | "reglas">("propiedades");
  // Vista de capacidad: cada cuadro rellenable se muestra lleno de "X" hasta
  // donde entra, en vez del valor del primer producto del Excel. Sirve para
  // ver el peor caso ANTES de tener el dato -- y para que aparezcan las
  // variables que ese producto no trae (el decimal, cuando el primer precio
  // es redondo). El calculo lo hace el backend con la misma tabla de metricas
  // de fuente que usa el render final.
  const [verCapacidad, setVerCapacidad] = useState(false);
  const [capacidad, setCapacidad] = useState<Record<string, string> | null>(null);
  // Relleno POR SEGMENTO, solo para los cuadros de 2 o mas segmentos. El
  // relleno del cuadro entero no alcanza cuando adentro conviven cuerpos muy
  // distintos: en "Fiesta Alemania-202608-A4" el precio es un solo cuadro con
  // unidadMoneda (60 pt) + precioOferta (140) + decimalPrecioOferta (36), y la
  // tira unica se calculaba con el cuerpo mas grande y se comia la caja, asi
  // que el decimal no aparecia y no se podia acomodar (Ivan, 18/09/2026).
  const [capacidadSegmentos, setCapacidadSegmentos] =
    useState<Record<string, string[]> | null>(null);

  const consultar = useCallback(async () => {
    try {
      const { data } = await cenefasV2Api.getLote(loteId);
      setLote(data);
      // Se deja de consultar recién cuando ninguna cenefa sigue en curso, no
      // solo por el estado del lote: si el servidor volviera a cortar antes
      // (un error que gana con otras en cola), la buena no queda «en cola»
      // para siempre (Ramiro, 29/12/2026).
      const quedaEnCurso = data.cenefas.some(
        (c) => c.status === "pending" || c.status === "running",
      );
      if (data.status !== "running" && !quedaEnCurso && pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    } catch (err: any) {
      // El lote ahora puede llegar por la dirección (recargar, «Retomar» del
      // Historial, H-202): uno que no existe o es de otra persona da 404 y no
      // va a aparecer, así que se dice en vez de girar para siempre. Lo demás
      // (un corte de red) reintenta en el próximo tick.
      if (err?.response?.status === 404) {
        setNoEncontrado(true);
        if (pollRef.current) {
          clearInterval(pollRef.current);
          pollRef.current = null;
        }
      }
    }
  }, [loteId]);

  useEffect(() => {
    consultar();
    pollRef.current = setInterval(consultar, POLL_MS);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [consultar]);

  const total = lote?.cenefas.length ?? 0;
  const posicion = total ? Math.min(indice, total - 1) : 0;
  const actual = lote?.cenefas[posicion];
  const actualId = actual?.id;
  const actualStatus = actual?.status;

  // Preview de la cenefa que se esta mirando. Se vuelve a pedir cuando cambia
  // de posicion o cuando esa cenefa recien llega a "preview".
  useEffect(() => {
    let cancelado = false;
    setDetalle(null);
    setCajasFuera([]);
    setSelectedComponentId(null); // cambiar de cenefa deselecciona -- no es el mismo set de componentes
    if (!actualId || actualStatus !== "preview") return;
    cenefasV2Api.getJob(actualId)
      .then(({ data }) => { if (!cancelado) setDetalle(data as unknown as CenefaLoteItem); })
      .catch(() => { /* se muestra el estado de carga */ });
    return () => { cancelado = true; };
  }, [actualId, actualStatus, setSelectedComponentId]);

  // Pide el relleno cada vez que se prende la vista o cambia lo que se mira:
  // depende de la caja y el cuerpo de cada cuadro, asi que al mover o
  // redimensionar algo hay que recalcularlo.
  useEffect(() => {
    if (!verCapacidad || !detalle?.template_def) {
      setCapacidad(null);
      setCapacidadSegmentos(null);
      return;
    }
    let cancelado = false;
    cenefasV2Api.calcularCapacidad(detalle.template_def.components)
      .then(({ data }) => {
        if (cancelado) return;
        setCapacidad(data.capacidad);
        // Puede no venir: las plantillas sin cuadros de varios segmentos --
        // casi todas -- solo mandan `capacidad`.
        setCapacidadSegmentos(data.segmentos ?? null);
      })
      .catch(() => {
        if (cancelado) return;
        setCapacidad(null);
        setCapacidadSegmentos(null);
      });
    return () => { cancelado = true; };
  }, [verCapacidad, detalle?.template_def]);

  // Arrastre/resize en el canvas de LA CENEFA QUE SE ESTÁ MIRANDO — se
  // guarda contra actualId (el job actual), nunca se mezcla con lo que se
  // ajustó en otra cenefa del lote.
  function handleUpdateComponent(id: string, updates: Partial<CenefaComponent>) {
    if (!actualId) return;
    setDetalle((prev) => {
      if (!prev?.template_def) return prev;
      const nuevoDef: CenefaTemplate = {
        ...prev.template_def,
        components: prev.template_def.components.map((c) => (c.id === id ? { ...c, ...updates } : c)),
      };
      if (actual?.template_id) {
        templatesEditados.current.set(actual.template_id, nuevoDef);
        setCantPlantillasEditadas(templatesEditados.current.size);
      }
      return { ...prev, template_def: nuevoDef };
    });
    if (!afectaAlArchivo(updates)) return;
    const previo = overridesPorJob.current[actualId]?.[id] ?? { id };
    overridesPorJob.current[actualId] = {
      ...overridesPorJob.current[actualId],
      [id]: acumularOverride(previo, updates),
    };
  }

  // Eliminar cuadros revisando ESTA cenefa (botón del panel). Desaparecen del
  // canvas al instante, viajan al archivo como override `eliminado` y, si la
  // persona elige "Guardar en la plantilla", la plantilla queda sin ellos
  // (ver sacarCuadros).
  function handleDeleteComponents(ids: string[]) {
    if (!actualId || !detalle?.template_def || !ids.length) return;
    const { def: nuevoDef, liberados, reglasCambiaron } = sacarCuadros(detalle.template_def, ids);
    setDetalle({ ...detalle, template_def: nuevoDef });
    if (actual?.template_id) {
      templatesEditados.current.set(actual.template_id, nuevoDef);
      setCantPlantillasEditadas(templatesEditados.current.size);
    }
    const porComp = { ...overridesPorJob.current[actualId] };
    for (const id of ids) porComp[id] = overrideEliminado(id);
    for (const id of liberados) porComp[id] = acumularOverride(porComp[id] ?? { id }, { vinculado_a: null });
    overridesPorJob.current[actualId] = porComp;
    if (reglasCambiaron) rulesPorJob.current[actualId] = nuevoDef.rules;
    setSeleccion({ ids: [], primary: null });
  }

  // Agregar/borrar una regla de visibilidad revisando ESTA cenefa puntual
  // -- mismo criterio que handleUpdateComponent: se guarda contra actualId,
  // y también se refleja en templatesEditados por si la persona elige
  // "Guardar en la plantilla" al confirmar.
  function actualizarReglas(nuevasReglas: CenefaRule[]) {
    if (!actualId) return;
    setDetalle((prev) => {
      if (!prev?.template_def) return prev;
      const nuevoDef: CenefaTemplate = { ...prev.template_def, rules: nuevasReglas };
      if (actual?.template_id) {
        templatesEditados.current.set(actual.template_id, nuevoDef);
        setCantPlantillasEditadas(templatesEditados.current.size);
      }
      return { ...prev, template_def: nuevoDef };
    });
    rulesPorJob.current[actualId] = nuevasReglas;
  }

  function handleAddRule(rule: CenefaRule) {
    actualizarReglas([...(detalle?.template_def?.rules ?? []), rule]);
  }

  function handleDeleteRule(id: string) {
    actualizarReglas((detalle?.template_def?.rules ?? []).filter((r) => r.id !== id));
  }

  function hayCambiosPendientes(): boolean {
    return Object.values(overridesPorJob.current).some((porComp) => Object.keys(porComp).length > 0);
  }

  async function handleConfirmar() {
    setConfirmando(true);
    setYaConfirmado(true);   // el boton no vuelve: un segundo click no dispara nada
    try {
      const overrides: Record<string, ComponentOverride[]> = {};
      for (const [jobId, porComp] of Object.entries(overridesPorJob.current)) {
        const vals = Object.values(porComp);
        if (vals.length) overrides[jobId] = vals;
      }
      const { data } = await cenefasV2Api.confirmLote(loteId, overrides, rulesPorJob.current);
      if (data.confirmadas > 0) {
        toast.success(t("cenefas.lote.generando", { n: data.confirmadas }));
      }
      if (!pollRef.current) pollRef.current = setInterval(consultar, POLL_MS);
      consultar();
    } catch (err: any) {
      setYaConfirmado(false);
      toast.error(err?.response?.data?.detail ?? t("cenefas.unknownError"));
    } finally {
      setConfirmando(false);
    }
  }

  // Click del botón "Generar": si hay ajustes pendientes y tocan al menos
  // una plantilla propia del equipo, pregunta primero si guardarlos ahí
  // (mismo criterio que PreviewStep). Sin cambios, sigue directo.
  function handleConfirmarClick() {
    if (hayCambiosPendientes() && cantPlantillasEditadas > 0) {
      setShowSaveModal(true);
      return;
    }
    handleConfirmar();
  }

  async function handleSaveModalChoice(guardar: boolean) {
    setShowSaveModal(false);
    if (guardar) {
      setSavingTemplates(true);
      try {
        await Promise.all(
          [...templatesEditados.current.entries()].map(([id, def]) => cenefasV2Api.updateTemplate(id, def)),
        );
        toast.success(
          templatesEditados.current.size === 1
            ? "Guardado en la plantilla — las próximas cenefas ya salen con este diseño."
            : `Guardado en ${templatesEditados.current.size} plantillas — las próximas cenefas ya salen con este diseño.`,
        );
      } catch {
        toast.error("No se pudo guardar algún cambio en la plantilla (estas cenefas se generan igual).");
      } finally {
        setSavingTemplates(false);
      }
    }
    handleConfirmar();
  }

  async function descargarUna(jobId: string) {
    setBajandoUna(jobId);
    try {
      const { data, headers } = await cenefasV2Api.downloadJob(jobId);
      const url = URL.createObjectURL(new Blob([data]));
      // El backend ya manda el nombre real (plantilla + Excel) en la cabecera.
      const cd = String(headers?.["content-disposition"] ?? "");
      const m = cd.match(/filename="?([^";]+)"?/);
      if (dlRef.current) {
        dlRef.current.href = url;
        dlRef.current.download = m?.[1] ?? "cenefa.pptx";
        dlRef.current.click();
      }
      URL.revokeObjectURL(url);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("cenefas.unknownError"));
    } finally {
      setBajandoUna(null);
    }
  }

  async function handleDescargar() {
    setDescargando(true);
    try {
      const { data } = await cenefasV2Api.downloadLote(loteId);
      const url = URL.createObjectURL(new Blob([data], { type: "application/zip" }));
      if (dlRef.current) {
        dlRef.current.href = url;
        dlRef.current.download = `cenefas_${loteId.slice(0, 8)}.zip`;
        dlRef.current.click();
      }
      URL.revokeObjectURL(url);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("cenefas.unknownError"));
    } finally {
      setDescargando(false);
    }
  }

  // Una persona mira el archivo y dice si salio bien o mal -- una respuesta
  // real, no un "despues lo veo" que no queda registrado en ningun lado.
  // Suma aparte en el informe de produccion. El archivo, verificada o no,
  // se borra a las 24 horas (Ivan, 26/11/2026).
  async function marcarVerificacion(salioBien: boolean) {
    setVerificando(true);
    try {
      const hechas = lote?.cenefas.filter((c) => c.status === "done" && c.id) ?? [];
      await Promise.all(hechas.map((c) => cenefasV2Api.verificarCorrida(c.id!, salioBien)));
      if (salioBien) {
        toast.success(t("cenefas.lote.verifOk", { n: hechas.length }));
      } else {
        setVerifNegativa(true);
      }
      consultar();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail ?? t("cenefas.unknownError"));
    } finally {
      setVerificando(false);
    }
  }

  if (!lote && noEncontrado) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-3 text-center">
        <AlertCircle size={26} className="text-slate-400" />
        <p className="text-sm text-slate-600 dark:text-slate-300">
          No encontramos esas cenefas: el lote no existe o lo pidió otra persona.
        </p>
        <button onClick={onBack} className="btn-secondary flex items-center gap-1.5">
          <ArrowLeft size={15} /> {t("cenefas.lote.volver")}
        </button>
      </div>
    );
  }

  if (!lote) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-3">
        <Loader2 size={26} className="animate-spin text-slate-400" />
        <p className="text-sm text-slate-500 dark:text-slate-400">{t("cenefas.lote.preparando")}</p>
      </div>
    );
  }

  const listas = lote.cenefas.filter((c) => c.status === "done").length;
  const todasVerificadas =
    listas > 0 && lote.cenefas.filter((c) => c.status === "done").every((c) => c.verificado);
  const enPreview = lote.cenefas.filter((c) => c.status === "preview").length;
  const pendientes = lote.cenefas.filter((c) => c.status === "pending" || c.status === "running").length;
  const conError = lote.cenefas.filter((c) => c.status === "error");

  // La revisión de la cenefa que se está mirando. Se de-duplica por título
  // porque el mismo Excel emparejado con varias plantillas repite el hallazgo.
  // Los "alto" (para corregir antes de confirmar) van primero.
  const revision = (() => {
    const vistos = new Set<string>();
    const unicos = (actual?.revision ?? []).filter((r) => {
      if (vistos.has(r.titulo)) return false;
      vistos.add(r.titulo);
      return true;
    });
    return [...unicos].sort((a, b) => (a.nivel === "alto" ? 0 : 1) - (b.nivel === "alto" ? 0 : 1));
  })();
  // Misma puerta "de a uno, con Siguiente" que ya usa el Convertidor para lo
  // que encuentra Lucía (ver RevisionConLucia) -- acá el hallazgo es de reglas,
  // no de IA, así que se le pasan textos propios en vez de decir "Lucía".
  const queHacer = (texto: string) => (
    <p className="text-xs text-slate-600 dark:text-slate-300">
      <span className="font-semibold">Qué hacer: </span>{texto}
    </p>
  );
  // Las cajas que pasan el borde del papel van como una cosa más para revisar,
  // diciendo si se imprime bien (H-206): antes eran una línea roja de 10 px
  // arriba de la hoja y quien revisaba no sabía qué significaba. Las que el
  // servidor ya avisa como tinta fuera de la hoja salen arriba, en rojo.
  const temasCajas = detalle?.template_def
    ? temasDeCajasFuera(
        cajasFuera,
        (detalle.avisos_desborde ?? []).map((a) => a.component_id),
        actual?.row_count,
      )
    : [];
  const temasRevision: TemaRevision[] = [
    ...revision.map((r, i) => ({ id: String(i), titulo: r.titulo, detalle: r.detalle, panel: queHacer(r.sugerencia) })),
    ...temasCajas.map((c) => ({ id: c.id, titulo: c.titulo, detalle: c.detalle, panel: queHacer(c.queHacer) })),
  ];

  // El panel de la derecha lo ocupa el editor mientras hay algo para editar
  // (preview) -- una vez que TODO el lote terminó de generarse, el editor
  // ya no tiene sentido (no queda template_def) y ese espacio quedaba
  // vacío mientras la pregunta de verificación languidecía al final de la
  // página. Se reusa ese lugar para la pregunta en vez de dejarlo en blanco.
  const mostrarPanelDerecho = !!detalle?.template_def || (pendientes === 0 && listas > 0);
  // La columna de avisos solo ocupa lugar si tiene algo que decir: sin esto,
  // una corrida limpia perdía 288 px de ancho para mostrar un hueco.
  const mostrarAvisos = temasRevision.length > 0
    || (detalle?.avisos_solape?.length ?? 0) > 0
    || (detalle?.avisos_desborde?.length ?? 0) > 0;
  const panelDerechoFondo = detalle?.template_def
    ? ""
    : todasVerificadas
    ? "bg-emerald-50 dark:bg-emerald-950/20"
    : verifNegativa
    ? "bg-rose-50 dark:bg-rose-950/20"
    : "bg-brand-50 dark:bg-brand-950/20";

  return (
    <div className="space-y-4">
      <a ref={dlRef} className="hidden" />

      <div className="flex items-center justify-between gap-4 flex-wrap">
        <button onClick={onBack} className="flex items-center gap-1.5 text-sm text-slate-500 hover:text-brand-600">
          <ArrowLeft size={15} /> {t("cenefas.lote.volver")}
        </button>
        <div className="text-right">
          <p className="text-sm text-slate-500 dark:text-slate-400">
            {t("cenefas.lote.resumen", { total, listas })}
          </p>
          {pendientes > 0 && (
            <p className="text-xs text-slate-400 dark:text-slate-500 flex items-center gap-1.5 justify-end mt-0.5">
              <Loader2 size={11} className="animate-spin" />
              {t("cenefas.lote.faltanProcesar", { n: pendientes })}
            </p>
          )}
        </div>
      </div>

      {/* Progreso: sin esto, con 16 cenefas parece colgado */}
      {pendientes > 0 && (
        <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
          <div
            className="h-full bg-brand-500 transition-all duration-500"
            style={{ width: `${Math.round(((total - pendientes) / Math.max(total, 1)) * 100)}%` }}
          />
        </div>
      )}

      {conError.length > 0 && (
        <div className="card p-4 border-l-4 border-rose-400 space-y-1">
          <p className="text-sm font-semibold text-rose-600 dark:text-rose-400 flex items-center gap-1.5">
            <AlertCircle size={15} /> {t("cenefas.lote.conError", { n: conError.length })}
          </p>
          {conError.slice(0, 3).map((c, i) => (
            <p key={i} className="text-xs text-slate-500 dark:text-slate-400">
              {c.excel} × {c.template}: {c.validation_report?.error ?? "—"}
            </p>
          ))}
        </div>
      )}

      {/* Navegación */}
      <div className="card p-4 flex items-center justify-between gap-3">
        <button
          onClick={() => setIndice(Math.max(0, posicion - 1))}
          disabled={posicion === 0}
          className="btn-secondary flex items-center gap-1.5 px-3 py-2 disabled:opacity-30"
        >
          <ChevronLeft size={15} /> {t("cenefas.lote.anterior")}
        </button>

        <div className="min-w-0 text-center">
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">
            {actual?.template}
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400 truncate">{actual?.excel}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">
            {t("cenefas.lote.posicion", { n: posicion + 1, total })}
            {actual?.row_count ? ` · ${t("cenefas.lote.productos", { n: actual.row_count })}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* Vista de capacidad: llena cada cuadro de "X" hasta donde entra,
              para ver el peor caso y las variables que este producto no trae
              (ej. el decimal cuando el precio es redondo). */}
          <button
            onClick={() => setVerCapacidad((v) => !v)}
            disabled={!detalle?.template_def}
            title="Llena cada cuadro con X hasta donde entra, para ver cuánto texto soporta y cómo quedarían los decimales"
            className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition disabled:opacity-30 ${
              verCapacidad
                ? "bg-amber-500 text-white shadow"
                : "btn-secondary"
            }`}
          >
            {verCapacidad ? t("cenefas.lote.verDatosReales") : t("cenefas.lote.verCapacidad")}
          </button>

          <button
            onClick={() => setIndice(Math.min(total - 1, posicion + 1))}
            disabled={posicion >= total - 1}
            className="btn-secondary flex items-center gap-1.5 px-3 py-2 disabled:opacity-30"
          >
            {t("cenefas.lote.siguiente")} <ChevronRight size={15} />
          </button>
        </div>
      </div>

      {/* Primera página de la cenefa actual. Con canvas + panel de
          propiedades lado a lado: pedido explícito de Ivan, "todo se
          debería hacer en esta vista" -- no hay otra pantalla de editor a
          la que la gente sepa llegar, así que esta ES el editor. El panel
          se arma con las mismas props que ya usa el store del editor
          completo (/materiales/cenefas/v2), pero apuntando al estado LOCAL
          de la cenefa que se está mirando (ver handleUpdateComponent).

          El panel de la derecha se reusa para la pregunta de verificación
          una vez que todo el lote terminó (ver mostrarPanelDerecho): en ese
          momento ya no queda template_def de ninguna cenefa, así que el
          editor no tiene nada que mostrar y ese espacio quedaba vacío. */}
      {/* Tres columnas: avisos | cenefa | editor.
          Los avisos estaban arriba, a todo el ancho (pedido de Ivan, 14/09/2026:
          "prefiero que las advertencias aparezcan a la izquierda y centremos
          entre esa columna y la columna de editor el preview"). A todo el ancho
          empujaban la hoja hacia abajo y la dejaban descentrada respecto del
          panel de la derecha; en su propia columna, la cenefa queda al medio
          entre las dos, que es donde tiene que estar. */}
      <div className="card p-4">
        <div className="flex gap-3 items-stretch">
          {mostrarAvisos && (
            <div className="w-72 shrink-0 h-[820px] overflow-y-auto space-y-2 pr-0.5">
              {/* Primero lo que se imprime fuera de la hoja: un texto
                  cortado por el borde no se recupera de ninguna forma. */}
              <AvisosDesborde
                avisos={detalle?.avisos_desborde}
                template={detalle?.template_def ?? null}
              />
              <AvisosSolape
                avisos={detalle?.avisos_solape}
                template={detalle?.template_def ?? null}
              />
              {temasRevision.length > 0 && (
                <div className="space-y-1.5">
                  <RevisionConLucia
                    temas={temasRevision}
                    i18nPrefix="cenefas.lote.revision"
                    icon={AlertTriangle}
                    tono="alerta"
                  />
                  <p className="text-[11px] text-slate-400 dark:text-slate-500 px-1">
                    Podés confirmar igual: esto es un aviso, no un bloqueo.
                  </p>
                </div>
              )}
            </div>
          )}
          <div className="flex-1 min-w-0 h-[820px]">
            {detalle?.template_def ? (
              <Canvas
                key={actualId}
                template={detalle.template_def}
                activeFormat={detalle.format ?? detalle.template_def.master_format}
                selectedComponentId={selectedComponentId}
                onSelectComponent={setSelectedComponentId}
                selectedComponentIds={selectedComponentIds}
                onToggleComponentSelection={toggleComponentSelection}
                onUpdateComponent={handleUpdateComponent}
                previewData={detalle.preview_product}
                previewProducts={detalle.preview_products}
                capacidad={verCapacidad ? capacidad : null}
                capacidadSegmentos={verCapacidad ? capacidadSegmentos : null}
                slotBands={detalle.slot_bands}
                rules={detalle.template_def.rules}
                onCajasFuera={setCajasFuera}
                className="w-full h-full"
              />
            ) : actualStatus === "done" ? (
              // Al generar la cenefa se libera su preview (ver pop_job_products en
              // jobs.py), asi que no hay nada que dibujar y nunca lo va a haber.
              // Antes esto era un spinner eterno: parecia colgado y no informaba
              // nada. Ahora se dice que esta lista y se ofrece bajarla sola.
              <div className="flex flex-col items-center justify-center h-full gap-4">
                <span className="w-14 h-14 rounded-full bg-emerald-500/10 flex items-center justify-center">
                  <CheckCircle2 size={26} className="text-emerald-500" />
                </span>
                <div className="text-center">
                  <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                    {t("cenefas.lote.yaGenerada")}
                  </p>
                  <p className="text-xs text-slate-400 dark:text-slate-500 mt-1">
                    {actual?.row_count
                      ? t("cenefas.lote.productos", { n: actual.row_count })
                      : ""}
                  </p>
                </div>
                {actualId && (
                  <button
                    onClick={() => descargarUna(actualId)}
                    disabled={bajandoUna === actualId}
                    className="btn-secondary flex items-center gap-2 disabled:opacity-50"
                  >
                    {bajandoUna === actualId
                      ? <Loader2 size={15} className="animate-spin" />
                      : <Download size={15} />}
                    {t("cenefas.lote.descargarUna")}
                  </button>
                )}
              </div>
            ) : actualStatus === "error" ? (
              <div className="flex flex-col items-center justify-center h-full gap-3 px-8">
                <span className="w-14 h-14 rounded-full bg-rose-500/10 flex items-center justify-center">
                  <AlertCircle size={26} className="text-rose-500" />
                </span>
                <p className="text-sm text-rose-600 dark:text-rose-400 text-center">
                  {actual?.validation_report?.error ?? t("cenefas.unknownError")}
                </p>
              </div>
            ) : (
              // Mientras esta cenefa no tenga preview, el cuadro grande no puede
              // mostrar nada. Antes decia "En cola — cenefa 1 de 16", que era
              // repetir la barra de progreso de arriba en un espacio enorme. Se
              // usa para lo que no esta en ningun otro lado: el estado de las 16,
              // y para saltar a cualquiera sin apretar "Siguiente" quince veces.
              <div className="h-full overflow-y-auto -m-1 p-1">
                <div className="grid gap-1.5">
                  {lote.cenefas.map((c, i) => {
                    const esActual = i === posicion;
                    const estado = c.status ?? "pending";
                    const color = {
                      done:    "text-emerald-500 bg-emerald-500/10",
                      preview: "text-brand-500 bg-brand-500/10",
                      error:   "text-rose-500 bg-rose-500/10",
                    }[estado] ?? "text-slate-400 bg-slate-400/10";
                    return (
                      <button
                        key={c.id ?? i}
                        onClick={() => setIndice(i)}
                        className={`flex items-center gap-3 px-3 py-2.5 rounded-xl border-2 text-left transition-colors ${
                          esActual
                            ? "border-brand-400 bg-brand-50/50 dark:bg-brand-950/20"
                            : "border-transparent hover:bg-slate-50 dark:hover:bg-slate-800/60"
                        }`}
                      >
                        <span className={`shrink-0 w-7 h-7 rounded-lg flex items-center justify-center text-[11px] font-bold ${color}`}>
                          {i + 1}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-sm font-medium text-slate-700 dark:text-slate-200 truncate">
                            {c.template}
                          </span>
                          <span className="block text-[11px] text-slate-400 dark:text-slate-500 truncate">
                            {c.excel}
                          </span>
                        </span>
                        <span className="shrink-0 flex items-center gap-1.5">
                          {estado === "done" && <CheckCircle2 size={14} className="text-emerald-500" />}
                          {estado === "error" && <AlertCircle size={14} className="text-rose-500" />}
                          {(estado === "pending" || estado === "running") && (
                            <Loader2 size={13} className="animate-spin text-slate-400" />
                          )}
                          <span className="text-[11px] text-slate-400 dark:text-slate-500">
                            {t(`cenefas.lote.estado.${estado}`)}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {mostrarPanelDerecho && (
            <div className={`w-72 shrink-0 h-[820px] border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden flex flex-col ${panelDerechoFondo}`}>
              {detalle?.template_def ? (
                <>
                  <div className="flex border-b border-slate-200 dark:border-slate-700 shrink-0">
                    {(["propiedades", "reglas"] as const).map((tab) => (
                      <button
                        key={tab}
                        onClick={() => setPanelDerechoTab(tab)}
                        className={`flex-1 py-2 text-xs font-semibold transition-colors ${
                          panelDerechoTab === tab
                            ? "text-brand-600 dark:text-brand-400 border-b-2 border-brand-500"
                            : "text-slate-400 dark:text-slate-500 hover:text-slate-600 dark:hover:text-slate-300"
                        }`}
                      >
                        {tab === "propiedades" ? "Propiedades" : "Reglas"}
                      </button>
                    ))}
                  </div>
                  <div className="flex-1 min-h-0 flex flex-col">
                    {panelDerechoTab === "propiedades" ? (
                      <PropertiesPanel
                        template={detalle.template_def}
                        selectedComponentId={selectedComponentId}
                        updateComponent={handleUpdateComponent}
                        deleteComponents={handleDeleteComponents}
                        addRule={handleAddRule}
                        deleteRule={handleDeleteRule}
                        slotBands={detalle.slot_bands}
                      />
                    ) : (
                      <RulesPanel
                        components={detalle.template_def.components}
                        rules={detalle.template_def.rules}
                        variables={detalle.template_def.variables}
                        addRule={handleAddRule}
                        deleteRule={handleDeleteRule}
                        selectComponent={setSelectedComponentId}
                        selectedComponentIds={selectedComponentIds}
                        selectedComponentId={selectedComponentId}
                      />
                    )}
                  </div>
                </>
              ) : todasVerificadas ? (
                <div className="flex-1 flex flex-col items-center justify-center gap-3 text-center p-5">
                  <span className="w-14 h-14 rounded-full bg-emerald-500/15 flex items-center justify-center">
                    <BadgeCheck size={26} className="text-emerald-500" />
                  </span>
                  <p className="text-sm font-bold text-emerald-700 dark:text-emerald-400">
                    {t("cenefas.lote.verifHecha")}
                  </p>
                </div>
              ) : verifNegativa ? (
                <div className="flex-1 flex flex-col items-center justify-center gap-3 text-center p-5">
                  <span className="w-14 h-14 rounded-full bg-rose-500/15 flex items-center justify-center">
                    <XCircle size={26} className="text-rose-500" />
                  </span>
                  <p className="text-sm font-bold text-rose-700 dark:text-rose-400">
                    {t("cenefas.lote.verifMalTitulo")}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t("cenefas.lote.verifMalDetalle")}
                  </p>
                  <button onClick={() => setVerifNegativa(false)} className="btn-ghost text-xs mt-1">
                    {t("cenefas.lote.verifVolverAPreguntar")}
                  </button>
                </div>
              ) : (
                <div className="flex-1 flex flex-col justify-center gap-4 text-center p-5">
                  <span className="relative w-14 h-14 mx-auto rounded-full bg-brand-500/15 flex items-center justify-center">
                    <span className="absolute inset-0 rounded-full bg-brand-400/30 animate-ping" />
                    <BadgeCheck size={26} className="relative text-brand-500" />
                  </span>
                  <p className="text-sm font-bold text-slate-800 dark:text-slate-100">
                    {t("cenefas.lote.verifTitulo")}
                  </p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t("cenefas.lote.verifDetalle")}
                  </p>
                  <div className="flex flex-col gap-2 mt-1">
                    <button
                      onClick={() => marcarVerificacion(true)}
                      disabled={verificando}
                      className="btn-primary w-full flex items-center justify-center gap-2 disabled:opacity-50"
                    >
                      {verificando ? <Loader2 size={15} className="animate-spin" /> : <BadgeCheck size={15} />}
                      {t("cenefas.lote.verifSi")}
                    </button>
                    <button
                      onClick={() => marcarVerificacion(false)}
                      disabled={verificando}
                      className="w-full flex items-center justify-center gap-2 disabled:opacity-50 rounded-lg border border-rose-300 dark:border-rose-800 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/30 py-2 text-sm font-semibold transition-colors"
                    >
                      <XCircle size={15} /> {t("cenefas.lote.verifNo")}
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Acciones, pegadas al pie de la pantalla: debajo de la hoja de 820 px
          «Generar la cenefa» quedaba fuera de la vista y quien acababa de
          tocar «Revisar y generar» no veía cómo seguir (H-207, 29/12/2026). */}
      <div className="sticky bottom-0 z-20 flex flex-wrap gap-3 items-center py-3 bg-slate-50/95 dark:bg-slate-950/95 backdrop-blur-sm empty:hidden">
        {enPreview > 0 && !yaConfirmado && (
          <button
            onClick={handleConfirmarClick}
            disabled={confirmando}
            className="btn-primary flex items-center gap-2 disabled:opacity-50"
          >
            {confirmando ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
            {t("cenefas.lote.generarTodas", { count: enPreview })}
          </button>
        )}
        {listas > 0 && (
          <button
            onClick={handleDescargar}
            disabled={descargando}
            className={`flex items-center gap-2 disabled:opacity-50 ${enPreview > 0 && !yaConfirmado ? "btn-secondary" : "btn-primary"}`}
          >
            {descargando ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />}
            {t("cenefas.lote.descargarZip", { n: listas })}
          </button>
        )}
      </div>

      {showSaveModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="card w-full max-w-md p-5 space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                Vimos que hiciste cambios en el diseño de {cantPlantillasEditadas === 1 ? "esta plantilla" : `${cantPlantillasEditadas} plantillas`}
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5">
                ¿Querés guardarlos para las próximas veces? Si guardás, las siguientes cenefas
                que generes desde {cantPlantillasEditadas === 1 ? "esta plantilla" : "estas plantillas"} ya
                van a salir con este diseño.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-2 sm:justify-end">
              <button
                onClick={() => handleSaveModalChoice(false)}
                disabled={savingTemplates}
                className="btn-secondary text-xs py-2 px-3.5 flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                <X size={13} /> Solo esta vez
              </button>
              <button
                onClick={() => handleSaveModalChoice(true)}
                disabled={savingTemplates}
                className="btn-primary text-xs py-2 px-3.5 flex items-center justify-center gap-1.5 disabled:opacity-50"
              >
                {savingTemplates ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
                Guardar en la plantilla
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
