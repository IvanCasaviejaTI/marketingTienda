"use client";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import {
  Save, Loader2, AlertCircle, CheckCircle2,
  ChevronLeft, Layers, GitBranch,
  Variable, FolderOpen, Play, Pencil, Trash2, Check, X, BookOpen,
} from "lucide-react";
import { toast } from "sonner";
import { cenefasV2Api } from "@/lib/api";
import { usePermissionGuard } from "@/hooks/usePermissionGuard";
import { useEditorStore } from "@/store/editor";
import type { CenefaDestino, CenefaFormat, CenefaTemplateRecord } from "@/types/cenefas";
import ComponentPanel  from "@/components/cenefas/editor/ComponentPanel";
import PropertiesPanel from "@/components/cenefas/editor/PropertiesPanel";
import RulesPanel      from "@/components/cenefas/editor/RulesPanel";
import VariablesPanel  from "@/components/cenefas/editor/VariablesPanel";
import FormatSelector  from "@/components/cenefas/editor/FormatSelector";
import ImportPanel     from "@/components/cenefas/editor/ImportPanel";
import { CENEFA_VARIABLES } from "@/lib/cenefaVariables";
import LuciaEnCenefas from "@/components/cenefas/LuciaEnCenefas";
import { hasPermission } from "@/lib/permissions";
import { mundoEfectivo, useMundoElegido } from "@/lib/mundos";
import { FALTA_EL_TIPO, faltaElTipo } from "@/lib/cenefas/tipoDePlantilla";

const Canvas = dynamic(
  () => import("@/components/cenefas/editor/Canvas"),
  { ssr: false, loading: () => <CanvasPlaceholder /> }
);

function CanvasPlaceholder() {
  return (
    <div className="flex-1 flex items-center justify-center bg-slate-200 dark:bg-slate-950 rounded-lg">
      <Loader2 size={24} className="animate-spin text-slate-400" />
    </div>
  );
}

const VARIABLES_REFERENCE = CENEFA_VARIABLES;

export type LeftPanel = "components" | "rules" | "variables";

// En el celular y la tablet las tres columnas no entran (H-027, 29/12/2026): se ve una
// por vez, elegida con estas pestañas. Desde lg (1024 px) se ven las tres como siempre; el encabezado va en z-30 para que su menú «Cargar» quede arriba de las reglas del lienzo.
type VistaMovil = "componentes" | "cenefa" | "propiedades";

const VISTAS_MOVIL: { id: VistaMovil; label: string }[] = [
  { id: "componentes", label: "Componentes" },
  { id: "cenefa",      label: "Cenefa"      },
  { id: "propiedades", label: "Propiedades" },
];

// ---------------------------------------------------------------------------
// Página principal del editor
// ---------------------------------------------------------------------------

export default function EditorPage() {
  // Herramienta de debug (solo superadmins) salvo cuando se llega acá con un
  // ?template_id= puntual desde el picker de Rompe Precios/Parrilla y Vinos
  // ("Editar" en TemplatePickerModal) — ahí alcanza con cenefas.edit, el
  // mismo permiso que ya hace falta para crear/reemplazar plantillas.
  const { allowed, user } = usePermissionGuard({ permission: "cenefas.edit", redirectTo: "/materiales/cenefas" });
  const searchParams = useSearchParams();
  const {
    template, templateId, isDirty,
    leftPanel, setLeftPanel,
    initNew, loadTemplate, markSaved,
    setTemplateName,
    activeFormat, setSlotBands,
    selectedComponentId,
  } = useEditorStore();

  const [formats,      setFormats]      = useState<CenefaFormat[]>([]);
  const [savedTmpls,   setSavedTmpls]   = useState<CenefaTemplateRecord[]>([]);
  const [varModalOpen, setVarModalOpen] = useState(false);
  const [saving,       setSaving]       = useState(false);
  const [generating,   setGenerating]   = useState(false);
  const [nameEditing,  setNameEditing]  = useState(false);
  const [showTmplMenu, setShowTmplMenu] = useState(false);
  const [loadingTmpl,  setLoadingTmpl]  = useState(false);
  const [showImport,   setShowImport]   = useState(true);
  const [editingTmplId,   setEditingTmplId]   = useState<string | null>(null);
  const [editingTmplName, setEditingTmplName] = useState("");
  const [deletingTmplId,  setDeletingTmplId]  = useState<string | null>(null);
  const [vistaMovil,      setVistaMovil]      = useState<VistaMovil>("cenefa");
  // Para qué tipo de cenefa es la plantilla (su categoría). Al hacer cenefas
  // se eligen las plantillas de UN tipo; una guardada sin tipo no aparecía en
  // ninguno: «Template creado» y en Cenefas «Todavía no hay plantillas
  // guardadas» (H-043). Ahora se elige acá y sin tipo no se guarda.
  const [destinos,        setDestinos]        = useState<CenefaDestino[]>([]);
  const [categoria,       setCategoria]       = useState<string | null>(null);
  const [categoriaCambio, setCategoriaCambio] = useState(false);
  const elegido = useMundoElegido((st) => st.elegido);
  const mundo = mundoEfectivo(user, elegido)?.clave;
  const tmplMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    cenefasV2Api.getFormats().then(({ data }) => setFormats(data)).catch(() => toast.error("No se pudieron cargar los formatos"));
    cenefasV2Api.listTemplates().then(({ data }) => setSavedTmpls(data)).catch(() => toast.error("No se pudieron cargar los templates guardados"));
    const initialTemplateId = searchParams.get("template_id");
    if (initialTemplateId) {
      handleLoadTemplate(initialTemplateId);
    } else {
      initNew();
      // Llegando desde un tipo de cenefa (?destino=), la plantilla nueva es de ese tipo.
      setCategoria(searchParams.get("destino"));
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    cenefasV2Api.listDestinos(mundo)
      .then(({ data }) => setDestinos(data))
      .catch(() => toast.error("No se pudieron cargar los tipos de cenefa"));
  }, [mundo]);

  // Con un solo tipo de cenefa no hay nada que elegir.
  useEffect(() => {
    if (!templateId && categoria === null && destinos.length === 1) setCategoria(destinos[0].slug);
  }, [templateId, categoria, destinos]);

  // Bandas de la plantilla activa, para que Canvas.tsx vincule edición entre
  // cenefas de una misma hoja (3xA4/6xA4/A5/pinchos) — mover/achicar/agrandar
  // una variable en una banda replica el cambio en las demás (ver
  // Canvas.tsx). Antes se gateaba contra `slots > 1` del formato activo para
  // no pedir nada en el caso normal (A4/A3) -- pero ese dato de formato es el
  // detectado al importar (pptx_importer._detect_format), que solo conoce
  // dimensiones de CELDA: un PPTX de hoja ya armada de 29,7x21cm (6xA4/A5)
  // puede detectarse como "a5" (slots=1 en el catálogo) y esto nunca llegaba
  // a pedir las bandas, aunque el PPTX sí tuviera varios productos
  // pre-tileados (ver Canvas.tsx, mismo bug de fondo). _detect_slot_bands ya
  // devuelve None por su cuenta cuando de verdad hay un solo slot -- no hace
  // falta adivinarlo acá antes de preguntar.
  const componentIds = template.components.map((c) => c.id).join(",");
  useEffect(() => {
    if (template.components.length === 0) {
      setSlotBands(null);
      return;
    }
    let cancelado = false;
    cenefasV2Api.detectSlotBands(template.components)
      .then(({ data }) => { if (!cancelado) setSlotBands(data.slot_bands); })
      .catch(() => { if (!cancelado) setSlotBands(null); });
    return () => { cancelado = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [componentIds]);

  // Cerrar menú de templates al hacer clic fuera
  useEffect(() => {
    function handler(e: MouseEvent) {
      if (tmplMenuRef.current && !tmplMenuRef.current.contains(e.target as Node)) {
        setShowTmplMenu(false);
      }
    }
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  async function handleLoadTemplate(id: string) {
    setLoadingTmpl(true);
    setShowTmplMenu(false);
    try {
      const { data } = await cenefasV2Api.getTemplate(id);
      if (data.definition) {
        loadTemplate(data.id, data.definition);
        setCategoria(data.category ?? null);
        setCategoriaCambio(false);
        setShowImport(false);
      } else {
        toast.error("Este template no tiene definición de componentes");
      }
    } catch {
      toast.error("Error al cargar el template");
    } finally {
      setLoadingTmpl(false);
    }
  }

  async function handleRenameTmpl(id: string) {
    if (!editingTmplName.trim()) return;
    try {
      await cenefasV2Api.renameTemplate(id, editingTmplName.trim());
      setSavedTmpls((prev) => prev.map((t) => t.id === id ? { ...t, name: editingTmplName.trim() } : t));
      if (templateId === id) setTemplateName(editingTmplName.trim());
      toast.success("Nombre actualizado");
    } catch {
      toast.error("Error al renombrar");
    } finally {
      setEditingTmplId(null);
    }
  }

  async function handleDeleteTmpl(id: string) {
    try {
      await cenefasV2Api.deleteTemplate(id);
      setSavedTmpls((prev) => prev.filter((t) => t.id !== id));
      toast.success("Template eliminado");
    } catch {
      toast.error("Error al eliminar");
    } finally {
      setDeletingTmplId(null);
    }
  }

  // Sin tipo de cenefa la plantilla no aparece al hacer cenefas (H-043): se frena con el porqué.
  function tipoElegido(): string | null {
    if (faltaElTipo(categoria)) {
      toast.error(FALTA_EL_TIPO);
      return null;
    }
    return categoria;
  }

  async function handleGenerate() {
    if (template.components.length === 0) return;
    const tipo = tipoElegido();
    if (!tipo) return;
    setGenerating(true);
    try {
      let id = templateId;
      const payload = { ...template, category: tipo };

      if (!id) {
        const { data } = await cenefasV2Api.createTemplate(payload);
        id = data.id;
        loadTemplate(data.id, payload);
        cenefasV2Api.listTemplates().then(({ data: list }) => setSavedTmpls(list)).catch(() => {});
        markSaved();
      } else if (isDirty || categoriaCambio) {
        await cenefasV2Api.updateTemplate(id, payload);
        markSaved();
        setCategoriaCambio(false);
      }

      window.location.href = `/materiales/cenefas/v2/generar?template_id=${id}`;
    } catch {
      toast.error("Error al guardar el template");
      setGenerating(false);
    }
  }

  async function handleSave() {
    const tipo = tipoElegido();
    if (!tipo) return;
    setSaving(true);
    try {
      const payload = { ...template, category: tipo };
      if (templateId) {
        await cenefasV2Api.updateTemplate(templateId, payload);
        toast.success("Template guardado");
      } else {
        const { data } = await cenefasV2Api.createTemplate(payload);
        loadTemplate(data.id, payload);
        // Actualizar lista
        cenefasV2Api.listTemplates().then(({ data: list }) => setSavedTmpls(list)).catch(() => {});
        toast.success("Template creado");
      }
      markSaved();
      setCategoriaCambio(false);
    } catch {
      toast.error("Error al guardar el template");
    } finally {
      setSaving(false);
    }
  }

  const leftPanelDef: { id: LeftPanel; label: string; icon: React.ReactNode }[] = [
    { id: "components", label: "Componentes", icon: <Layers size={13} />    },
    { id: "rules",      label: "Reglas",       icon: <GitBranch size={13} /> },
    { id: "variables",  label: "Variables",    icon: <Variable size={13} />  },
  ];

  if (!allowed) return null;

  // El margen negativo tapa el padding del <main> del layout (px-3 / sm:px-5 /
  // lg:px-6): con -m-8 fijo, en el celular el editor se salía 20 px por lado
  // (Ramiro, 17/12/2026). La notebook (lg) queda con el -m-8 de siempre.
  return (
    <div className="flex flex-col h-[calc(100vh-2rem)] -m-3 sm:-m-5 lg:-m-8 rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-700 shadow-card bg-white dark:bg-slate-900">

      {/* Modal de referencia de variables */}
      {varModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="bg-white dark:bg-slate-900 rounded-2xl shadow-2xl w-full max-w-lg max-h-[80vh] flex flex-col">
            <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100 dark:border-slate-800">
              <div className="flex items-center gap-2">
                <BookOpen size={15} className="text-brand-600" />
                <p className="font-semibold text-slate-800 dark:text-slate-200 text-sm">Referencia de variables</p>
              </div>
              <button onClick={() => setVarModalOpen(false)} className="p-1 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300">
                <X size={16} />
              </button>
            </div>
            <div className="overflow-y-auto flex-1 divide-y divide-slate-100 dark:divide-slate-800">
              {VARIABLES_REFERENCE.map(({ name, desc }) => (
                <div key={name} className="flex items-center gap-3 px-5 py-2.5">
                  <code className="text-[11px] font-mono text-brand-700 dark:text-brand-400 shrink-0 bg-brand-50 dark:bg-brand-950/40 border border-brand-100 dark:border-brand-900 px-1.5 py-0.5 rounded">
                    {`<<${name}>>`}
                  </code>
                  <span className="text-xs text-slate-500 dark:text-slate-400">{desc}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ── Barra superior ── */}
      {/* En el celular los botones bajan a una segunda línea y miden 44 px
          para el dedo; los contadores se esconden (H-027, 17/12/2026). */}
      <header className="relative z-30 flex flex-wrap sm:flex-nowrap items-center gap-x-3 gap-y-2 px-4 py-2.5 border-b border-slate-100 dark:border-slate-800 bg-white dark:bg-slate-900 flex-shrink-0">
        <a
          href="/materiales/cenefas"
          aria-label="Volver a cenefas"
          className="min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 flex items-center justify-center p-1.5 rounded-lg text-slate-400 dark:text-slate-500 hover:text-slate-600 dark:hover:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
        >
          <ChevronLeft size={16} />
        </a>

        {/* Nombre editable */}
        <div className="grow min-w-0 basis-[calc(100%-56px)] sm:basis-0 flex items-center">
          {nameEditing ? (
            <input
              autoFocus
              className="text-sm font-semibold text-slate-800 dark:text-slate-100 bg-transparent border-b border-brand-400 focus:outline-none w-full sm:w-64"
              value={template.name}
              onChange={(e) => setTemplateName(e.target.value)}
              onBlur={() => setNameEditing(false)}
              onKeyDown={(e) => e.key === "Enter" && setNameEditing(false)}
            />
          ) : (
            <button
              onClick={() => setNameEditing(true)}
              className="min-w-0 truncate text-sm font-semibold text-slate-800 dark:text-slate-200 hover:text-brand-600 transition-colors"
              title={template.name}
            >
              {template.name}
            </button>
          )}
          {isDirty && (
            <span className="ml-2 shrink-0 text-[10px] text-amber-500 font-medium">● Sin guardar</span>
          )}
        </div>

        {/* Selector de formatos — oculto (el diseño siempre viene en A4) */}

        {/* Stats */}
        <div className="hidden sm:flex items-center gap-3 text-xs text-slate-400 dark:text-slate-500 border-l border-slate-100 dark:border-slate-800 pl-3">
          <span>{template.components.length} comp.</span>
          <span>{template.rules.length} reglas</span>
          <span>{template.variables.length} vars</span>
        </div>

        {/* Para qué tipo de cenefa es (H-043): sin esto la plantilla no
            aparece en Cenefas → Elegir plantillas. */}
        <label className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
          <span className="shrink-0">Tipo de cenefa</span>
          <select
            value={categoria ?? ""}
            onChange={(e) => { setCategoria(e.target.value || null); setCategoriaCambio(true); }}
            className={`min-h-[44px] sm:min-h-0 max-w-[180px] rounded-lg border px-2 py-1.5 text-xs bg-white dark:bg-slate-900 ${
              categoria ? "border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200" : "border-amber-400 text-amber-700 dark:text-amber-400"
            }`}
          >
            <option value="">Elegí el tipo…</option>
            {destinos.map((d) => <option key={d.slug} value={d.slug}>{d.nombre}</option>)}
            {categoria && !destinos.some((d) => d.slug === categoria) && (
              <option value={categoria}>{categoria}</option>
            )}
          </select>
        </label>

        {/* Referencia de variables */}
        <button
          onClick={() => setVarModalOpen(true)}
          className="min-h-[44px] sm:min-h-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-brand-300 dark:border-brand-800 bg-brand-50 dark:bg-brand-950/40 text-brand-700 dark:text-brand-400 hover:bg-brand-100 dark:hover:bg-brand-950/70 hover:border-brand-400 dark:hover:border-brand-700 transition-all"
        >
          <BookOpen size={13} />
          Guía de variables
        </button>

        {/* Cargar template existente */}
        <div className="relative" ref={tmplMenuRef}>
          <button
            onClick={() => setShowTmplMenu((v) => !v)}
            className="min-h-[44px] sm:min-h-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-400 hover:border-slate-300 dark:hover:border-slate-600 hover:text-slate-800 dark:hover:text-slate-200 transition-all"
          >
            {loadingTmpl ? <Loader2 size={13} className="animate-spin" /> : <FolderOpen size={13} />}
            Cargar
          </button>
          {showTmplMenu && (
            <div className="absolute right-0 top-full mt-1 w-64 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl shadow-lg z-50 overflow-hidden">
              <div className="px-3 py-2 border-b border-slate-100 dark:border-slate-800">
                <p className="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase">Templates guardados</p>
              </div>
              {savedTmpls.length === 0 ? (
                <p className="px-3 py-4 text-xs text-slate-400 dark:text-slate-500 text-center">Sin templates guardados</p>
              ) : (
                <div className="max-h-64 overflow-y-auto">
                  {savedTmpls.map((t) => {
                    const isEd  = editingTmplId  === t.id;
                    const isDel = deletingTmplId === t.id;
                    return (
                      <div key={t.id} className="group border-b border-slate-50 dark:border-slate-800 last:border-0">
                        {isEd ? (
                          <div className="flex items-center gap-1 px-3 py-2">
                            <input
                              autoFocus
                              className="flex-1 text-sm border-b border-brand-400 outline-none bg-transparent"
                              value={editingTmplName}
                              onChange={(e) => setEditingTmplName(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") handleRenameTmpl(t.id);
                                if (e.key === "Escape") setEditingTmplId(null);
                              }}
                            />
                            <button onClick={() => handleRenameTmpl(t.id)} className="p-1 text-emerald-600 hover:text-emerald-700"><Check size={13} /></button>
                            <button onClick={() => setEditingTmplId(null)} className="p-1 text-slate-400 dark:text-slate-500 hover:text-slate-600 dark:hover:text-slate-300"><X size={13} /></button>
                          </div>
                        ) : isDel ? (
                          <div className="px-3 py-2">
                            <p className="text-xs text-rose-600 dark:text-rose-400 mb-1.5">¿Borrar &quot;{t.name}&quot;?</p>
                            <div className="flex gap-2">
                              <button onClick={() => handleDeleteTmpl(t.id)} className="text-xs font-semibold text-rose-600 dark:text-rose-400 hover:text-rose-800 px-2 py-0.5 rounded bg-rose-50 dark:bg-rose-950/40 hover:bg-rose-100 dark:hover:bg-rose-950/70">Sí, borrar</button>
                              <button onClick={() => setDeletingTmplId(null)} className="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-700 dark:hover:text-slate-200">Cancelar</button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex items-center pr-1">
                            <button
                              onClick={() => handleLoadTemplate(t.id)}
                              className="flex-1 text-left px-3 py-2.5 hover:bg-slate-50 dark:hover:bg-slate-800 text-sm text-slate-700 dark:text-slate-300"
                            >
                              <p className="font-medium truncate">{t.name}</p>
                              <p className="text-[10px] text-slate-400 dark:text-slate-500">{t.formats.join(", ")}</p>
                            </button>
                            <button
                              onClick={() => { setEditingTmplId(t.id); setEditingTmplName(t.name); setDeletingTmplId(null); }}
                              className="p-1.5 text-slate-300 hover:text-brand-500 shrink-0"
                              title="Renombrar"
                            ><Pencil size={12} /></button>
                            <button
                              onClick={() => { setDeletingTmplId(t.id); setEditingTmplId(null); }}
                              className="p-1.5 text-slate-300 hover:text-rose-500 shrink-0"
                              title="Eliminar"
                            ><Trash2 size={12} /></button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
              <div className="px-3 py-2 border-t border-slate-100 dark:border-slate-800">
                <button
                  onClick={() => { initNew(); setCategoria(destinos.length === 1 ? destinos[0].slug : null); setCategoriaCambio(false); setShowTmplMenu(false); setShowImport(true); }}
                  className="text-xs text-brand-600 hover:text-brand-700 font-medium"
                >
                  + Nuevo template
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Generar -- navega a /v2/generar, que sigue gateado solo-superadmin;
            para cualquier otro usuario sería un callejón sin salida, así que
            el botón queda oculto y solo "Guardar" persiste los cambios. */}
        {user?.is_superuser && template.components.length > 0 && (
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="min-h-[44px] sm:min-h-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-500 hover:bg-emerald-600 text-white transition-all disabled:opacity-60"
          >
            {generating
              ? <Loader2 size={13} className="animate-spin" />
              : <Play size={13} />
            }
            {generating ? "Guardando…" : (!templateId || isDirty) ? "Guardar y Generar" : "Generar"}
          </button>
        )}

        {/* Guardar */}
        <button
          onClick={handleSave}
          disabled={saving || !(isDirty || categoriaCambio)}
          className={`min-h-[44px] sm:min-h-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
            isDirty || categoriaCambio
              ? "bg-brand-600 hover:bg-brand-700 text-white"
              : "bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-500 cursor-default"
          }`}
        >
          {saving ? (
            <Loader2 size={13} className="animate-spin" />
          ) : isDirty || categoriaCambio ? (
            <Save size={13} />
          ) : (
            <CheckCircle2 size={13} />
          )}
          {saving ? "Guardando…" : isDirty || categoriaCambio ? "Guardar" : "Guardado"}
        </button>
      </header>

      {/* ── Pestañas del celular: una columna por vez ── */}
      {!showImport && (
        <div role="tablist" aria-label="Partes del editor" className="lg:hidden flex flex-shrink-0 border-b border-slate-100 dark:border-slate-800">
          {VISTAS_MOVIL.map(({ id, label }) => {
            const activa = vistaMovil === id;
            // Al tocar un cuadro en el lienzo no saltamos solos de pestaña (se
            // perdería el lienzo en medio de un arrastre): la de Propiedades
            // avisa con un punto que hay algo elegido para editar.
            const avisa = id === "propiedades" && !activa && !!selectedComponentId;
            return (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={activa}
                onClick={() => setVistaMovil(id)}
                className={`flex-1 min-h-[44px] flex items-center justify-center gap-1.5 text-sm font-medium border-b-2 transition-colors ${
                  activa
                    ? "text-brand-600 border-brand-600"
                    : "text-slate-500 dark:text-slate-400 border-transparent hover:text-slate-700 dark:hover:text-slate-200"
                }`}
              >
                {label}
                {avisa && (
                  <>
                    <span aria-hidden="true" className="w-2 h-2 rounded-full bg-brand-600" />
                    <span className="sr-only">(hay un componente elegido)</span>
                  </>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* ── Área de trabajo ── */}
      <div className="flex flex-1 min-h-0">
        {/* Panel izquierdo */}
        {!showImport && (
          <aside className={`${vistaMovil === "componentes" ? "flex" : "hidden"} lg:flex w-full lg:w-56 flex-shrink-0 border-r border-slate-100 dark:border-slate-800 flex-col animate-slide-in-left`}>
            <div className="flex border-b border-slate-100 dark:border-slate-800">
              {leftPanelDef.map(({ id, label, icon }) => (
                <button
                  key={id}
                  onClick={() => setLeftPanel(id as Parameters<typeof setLeftPanel>[0])}
                  className={`flex-1 flex items-center justify-center gap-1 py-2 text-[10px] font-medium transition-colors ${
                    leftPanel === id
                      ? "text-brand-600 border-b-2 border-brand-600"
                      : "text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"
                  }`}
                  title={label}
                >
                  {icon}
                  <span className="hidden sm:inline">{label.split(" ")[0]}</span>
                </button>
              ))}
            </div>
            <div className="flex-1 overflow-hidden">
              {leftPanel === "components" && <ComponentPanel />}
              {leftPanel === "rules"      && <RulesPanel />}
              {leftPanel === "variables"  && <VariablesPanel />}
            </div>
          </aside>
        )}

        {/* Canvas central */}
        {showImport && !templateId ? (
          // En el celular el panel es más alto que la pantalla: centrado se salía
          // por arriba y tapaba la barra; arriba y con scroll se lee entero.
          <main className="flex-1 flex items-start sm:items-center justify-center overflow-auto bg-slate-100 dark:bg-slate-950 p-4 sm:p-8">
            <ImportPanel onDismiss={() => setShowImport(false)} />
          </main>
        ) : (
          <main className={`${vistaMovil === "cenefa" ? "flex" : "hidden"} lg:flex relative flex-1 overflow-auto bg-slate-100 dark:bg-slate-950 flex-col items-center p-3 lg:p-6 gap-4`}>
            {template.components.length === 0 && (
              <div className="flex items-center gap-2 text-xs text-slate-400 dark:text-slate-500 bg-white dark:bg-slate-900 rounded-lg px-3 py-2 border border-slate-200 dark:border-slate-700 self-start">
                <AlertCircle size={13} />
                Agregá componentes desde el panel Componentes para comenzar a diseñar
              </div>
            )}
            {/* w-full: sin esto el div raíz de Canvas se ajusta a su propio
                contenido (el `<main>` que lo envuelve lo centra con
                items-center, sin forzarle ancho) -- y el zoom automático de
                Canvas.tsx mide ESE mismo div para saber cuánto espacio hay
                disponible. Sin w-full quedaba circular: se autoachicaba a su
                propio tamaño de contenido en vez de usar el ancho real del
                área de trabajo. */}
            <Canvas className="w-full" />
          </main>
        )}

        {/* Panel derecho */}
        {!showImport && (
          <aside className={`${vistaMovil === "propiedades" ? "flex" : "hidden"} lg:flex w-full lg:w-64 flex-shrink-0 border-l border-slate-100 dark:border-slate-800 flex-col min-h-0 animate-slide-in-right`}>
            <div className="px-4 py-2.5 border-b border-slate-100 dark:border-slate-800 flex-shrink-0">
              <p className="text-[10px] font-semibold text-slate-400 dark:text-slate-500 uppercase tracking-wider">
                Propiedades
              </p>
            </div>
            <PropertiesPanel />
          </aside>
        )}
      </div>
      {/* Lucía, la de Cenefas (16/12/2026): con ai.cenefas, el permiso que pide su chat. */}
      {hasPermission(user, "ai.cenefas") && <LuciaEnCenefas contexto="cenefas_v2" />}
    </div>
  );
}
