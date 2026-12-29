"use client";
import { useEffect, useState, useRef, useMemo } from "react";
import * as XLSX from "xlsx";
import { redexpresApi, PlanillaRow } from "@/lib/api";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { CalendarX, CheckCircle2, Clock, Plus, RefreshCw, Download, Search, X, Unlock } from "lucide-react";
import { toast } from "sonner";
import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import SelectorMes from "@/components/redexpres/SelectorMes";
import EditorPlanilla from "@/components/redexpres/EditorPlanilla";
import { useEstructura, valorDeColumna, payloadDeEdicion } from "@/lib/redexpres/estructura";
import { conEdicion, sinLoGuardado, type Ediciones } from "@/lib/redexpres/ediciones";
import { contadorDeLargo, largoMaximo, limpiarCantidad, teclaEnCantidad } from "@/lib/redexpres/cantidades";
import { filtrarLocales } from "@/lib/redexpres/buscar";
import { preguntar } from "@/store/preguntas";

type ColKey = string;

// ── Main component ─────────────────────────────────────────────────────────────

export default function PlanillaPedidosPage() {
  const { t } = useTranslation();

  // Grupos/columnas y nombres de mes salen de i18n para que la planilla se vea
  // en el idioma elegido (antes estaban hardcodeados en español).
  const MONTH_NAMES = t("redexpres.months", { returnObjects: true }) as string[];

  const [meses, setMeses]         = useState<{ year: number; month: number }[]>([]);
  const [selectedMes, setSelected] = useState<{ year: number; month: number } | null>(null);
  // Hasta que llegan los meses no se sabe si hay alguno: evita un destello del cartel vacío.
  const [mesesCargados, setMesesCargados] = useState(false);
  // La planilla del mes (grupos, columnas y topes) viene de la base y la edita quien gestiona.
  const { estructura, grupos: GROUPS, puedeEditar, recargar: recargarEstructura } = useEstructura(selectedMes);
  const [editando, setEditando] = useState(false);
  const ALL_COLS: { key: string; label: string; isText?: boolean; max?: number; group: string }[] = useMemo(
    () => GROUPS.flatMap((g) => g.cols.map((c) => ({ ...c, group: g.label }))),
    [GROUPS]
  );
  const COL_MAX: Record<string, number> = useMemo(
    () => Object.fromEntries(ALL_COLS.filter((c) => c.max !== undefined).map((c) => [c.key, c.max as number])),
    [ALL_COLS]
  );
  const esTexto = (key: string) => !!ALL_COLS.find((c) => c.key === key)?.isText;

  const [rows, setRows]           = useState<PlanillaRow[]>([]);
  const [loading, setLoading]     = useState(false);
  const { user: currentUser } = useCurrentUser();
  // Perfil completo (ver y editar cualquier sucursal, crear meses): superusuarios y
  // quien tenga redexpres.manage (Lucía y Valentina). Ver _es_gestor en el backend.
  const isSuperuser = !!currentUser && (currentUser.is_superuser || hasPermission(currentUser, "redexpres.manage"));
  const [savingRow, setSavingRow] = useState<string | null>(null);
  const [confirmingRow, setConfirmingRow] = useState<string | null>(null);
  const [showNewMes, setShowNewMes] = useState(false);
  const [newYear, setNewYear]     = useState(new Date().getFullYear());
  const [newMonth, setNewMonth]   = useState(new Date().getMonth() + 1);
  const [filterOnly, setFilterOnly] = useState(false);
  // Buscar un local entre los 60 (H-044). Ivan, 01/12/2026: «para usuarios
  // como yo o Valentina, que tenemos forma de ver la planilla total». Queda
  // al cambiar de mes: sirve para mirar el mismo local en otro mes.
  const [busqueda, setBusqueda] = useState("");

  // Local editing state (key = local_nombre, value = partial row data)
  const [edits, setEdits] = useState<Ediciones>({});
  // Lo último escrito, para el guardado que sale 800 ms después: leer `edits`
  // desde ese momento daba lo de ANTES de la última tecla ("12" guardaba "1").
  const editsRef = useRef<Ediciones>({});
  function ponerEdits(next: Ediciones) {
    editsRef.current = next;
    setEdits(next);
  }
  const pendingSaves = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  useEffect(() => {
    loadMeses();
  }, []);

  async function loadMeses() {
    try {
      const { data } = await redexpresApi.getMeses();
      setMeses(data);
      if (data.length > 0) {
        const last = data[data.length - 1];
        setSelected(last);
      }
      setMesesCargados(true);
    } catch {
      toast.error(t("redexpres.errorCargarMeses"));
    }
  }

  useEffect(() => {
    if (selectedMes) loadPlanilla(selectedMes.year, selectedMes.month);
  }, [selectedMes]);

  async function loadPlanilla(year: number, month: number) {
    setLoading(true);
    ponerEdits({});
    try {
      const { data } = await redexpresApi.getPlanilla(year, month);
      setRows(data);
    } catch {
      toast.error(t("redexpres.errorCargarPlanilla"));
    } finally {
      setLoading(false);
    }
  }

  // Trigger save after 800ms of inactivity per row
  function scheduleRowSave(localNombre: string) {
    if (pendingSaves.current[localNombre]) {
      clearTimeout(pendingSaves.current[localNombre]);
    }
    pendingSaves.current[localNombre] = setTimeout(() => {
      flushRowSave(localNombre);
    }, 800);
  }

  async function flushRowSave(localNombre: string) {
    if (!selectedMes) return;
    const rowEdits = editsRef.current[localNombre];
    if (!rowEdits || Object.keys(rowEdits).length === 0) return;

    setSavingRow(localNombre);
    try {
      const payload = payloadDeEdicion(rowEdits, esTexto);
      const { data: updated } = await redexpresApi.updateRow(
        selectedMes.year, selectedMes.month, localNombre, payload as any
      );
      setRows((prev) => prev.map((r) => r.local_nombre === localNombre ? updated : r));
      // Sale de pendientes solo lo que se mandó: lo que se siguió escribiendo
      // mientras se guardaba queda para el próximo guardado.
      ponerEdits(sinLoGuardado(editsRef.current, localNombre, rowEdits));
    } catch (e: any) {
      // 409: la fila se confirmó mientras tanto (por ejemplo, el local desde
      // su celular). Se dice por qué y se recarga para verla bloqueada.
      if (e?.response?.status === 409) {
        toast.error(e.response.data?.detail || t("redexpres.errorGuardarLocal", { local: localNombre }));
        loadPlanilla(selectedMes.year, selectedMes.month);
      } else if (e?.response?.status === 422) {
        // El servidor no aceptó alguna cantidad: lo mandado se descarta y la
        // casilla vuelve a lo guardado, así no queda mostrando algo que no entró.
        ponerEdits(sinLoGuardado(editsRef.current, localNombre, rowEdits));
        toast.error(t("redexpres.revisaCantidades"), { id: "cantidades" });
      } else {
        toast.error(t("redexpres.errorGuardarLocal", { local: localNombre }));
      }
    } finally {
      setSavingRow(null);
    }
  }

  // La tecla «-», «.» o «e» no se escribe (Safari en iOS manda "" con un
  // «-» a medio escribir), pero se avisa por qué no aparece. Después de un
  // «.» o «,» los dígitos que siguen son decimales y se ignoran hasta borrar
  // o salir de la casilla: «2.5» tecleado queda «2», no «25». Un clic, una
  // selección con el mouse o pegar cortan esa racha.
  const casillaCortada = useRef<EventTarget | null>(null);
  function bloquearTeclaNoCantidad(e: React.KeyboardEvent<HTMLInputElement>) {
    const r = teclaEnCantidad(casillaCortada.current === e.currentTarget, e.key);
    casillaCortada.current = r.cortado ? e.currentTarget : null;
    if (r.bloquear) e.preventDefault();
    if (r.avisar) toast.warning(t("redexpres.soloEnteros"), { id: "cantidades" });
  }
  function soltarCasilla() { casillaCortada.current = null; }

  function handleCellChange(localNombre: string, colKey: string, value: string) {
    // Las cantidades son enteros desde 0 y sin pasar el tope (H-085): se
    // corrige al escribir y se avisa una sola vez (mismo id, no se apilan).
    if (!esTexto(colKey) && colKey !== "otros") {
      const { valor, aviso } = limpiarCantidad(value, COL_MAX[colKey]);
      value = valor;
      if (aviso === "maximo") toast.warning(t("redexpres.limiteMaximo", { max: COL_MAX[colKey] }), { id: "cantidades" });
      else if (aviso) toast.warning(t("redexpres.soloEnteros"), { id: "cantidades" });
    }
    ponerEdits(conEdicion(editsRef.current, localNombre, colKey, value));
    scheduleRowSave(localNombre);
  }

  async function handleConfirmar(row: PlanillaRow) {
    if (!selectedMes) return;
    setConfirmingRow(row.local_nombre);
    try {
      await redexpresApi.confirmar(selectedMes.year, selectedMes.month, row.local_nombre);
      setRows((prev) =>
        prev.map((r) =>
          r.local_nombre === row.local_nombre
            ? { ...r, confirmado: true, confirmed_at: new Date().toISOString() }
            : r
        )
      );
      toast.success(t("redexpres.pedidoConfirmado"));
    } catch {
      toast.error(t("redexpres.errorConfirmar"));
    } finally {
      setConfirmingRow(null);
    }
  }

  // «Volver a abrir» (H-086, Ivan 01/12/2026: «la x arreglala»): antes era
  // una ✕ gris de 10 px, sin texto, que desconfirmaba sin preguntar. Ahora
  // es un botón con texto, pregunta antes y al local le llega un aviso.
  async function handleDesconfirmar(row: PlanillaRow) {
    if (!selectedMes) return;
    const abrir = await preguntar({
      texto: t("redexpres.volverAAbrirPregunta", { local: row.local_nombre, mes: MONTH_NAMES[selectedMes.month], year: selectedMes.year }),
      detalle: t("redexpres.volverAAbrirDetalle"),
      si: t("redexpres.volverAAbrir"),
    });
    if (!abrir) return;
    try {
      await redexpresApi.desconfirmar(selectedMes.year, selectedMes.month, row.local_nombre);
      setRows((prev) =>
        prev.map((r) =>
          r.local_nombre === row.local_nombre ? { ...r, confirmado: false, confirmed_at: null } : r
        )
      );
      toast.success(t("redexpres.pedidoDesconfirmado"));
    } catch {
      toast.error(t("redexpres.errorDesconfirmar"));
    }
  }

  async function handleCrearMes() {
    try {
      const { data } = await redexpresApi.crearMes(newYear, newMonth);
      toast.success(t("redexpres.mesAbierto", { mes: MONTH_NAMES[newMonth], year: newYear, count: data?.avisados ?? 0 }));
      setShowNewMes(false);
      await loadMeses();
      setSelected({ year: newYear, month: newMonth });
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t("redexpres.errorCrearMes"));
    }
  }

  async function crearMesVacio(m: { year: number; month: number }) {
    try {
      const { data } = await redexpresApi.crearMes(m.year, m.month);
      setMeses((prev) => [...prev, m].sort((a, b) => a.year - b.year || a.month - b.month));
      toast.success(t("redexpres.mesAbierto", { mes: MONTH_NAMES[m.month], year: m.year, count: data?.avisados ?? 0 }));
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t("redexpres.errorCrearMes"));
      throw e;
    }
  }

  const visibleRows = filterOnly && !isSuperuser
    ? rows.filter((r) => r.can_edit)
    : rows;
  // Lo que se ve en la tabla. El Excel y los totales siguen siendo de todos.
  const filasDeLaTabla = isSuperuser ? filtrarLocales(visibleRows, busqueda) : visibleRows;
  const buscando = isSuperuser && busqueda.trim() !== "";

  const confirmadoCount = rows.filter((r) => r.confirmado).length;

  function getCellValue(row: PlanillaRow, colKey: string): string {
    const editVal = edits[row.local_nombre]?.[colKey];
    if (editVal !== undefined) return editVal;
    return valorDeColumna(row, colKey);
  }

  function handleExportExcel() {
    if (!selectedMes) return;
    const data = visibleRows.map((row) => {
      const out: Record<string, string | number> = { [t("redexpres.local")]: row.local_nombre };
      for (const col of ALL_COLS) {
        const v = getCellValue(row, col.key);
        out[`${col.group} — ${col.label}`] = col.isText ? v : (v === "" ? "" : Number(v));
      }
      out[t("redexpres.otrosNotas")] = row.otros ?? "";
      out[t("redexpres.estado")] = row.confirmado
        ? t("redexpres.confirmarPedido")
        : t("redexpres.pendiente");
      return out;
    });
    const ws = XLSX.utils.json_to_sheet(data);
    ws["!cols"] = [{ wch: 24 }, ...ALL_COLS.map(() => ({ wch: 14 })), { wch: 20 }, { wch: 14 }];
    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Planilla");
    const mesNombre = MONTH_NAMES[selectedMes.month] ?? String(selectedMes.month);
    XLSX.writeFile(wb, `planilla_${mesNombre}_${selectedMes.year}.xlsx`);
  }

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-slate-100">
            {t("redexpres.title")}
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            {t("redexpres.subtitle")}
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {rows.length > 0 && (
            <span className="text-xs text-slate-500 dark:text-slate-400 bg-slate-100 dark:bg-slate-800 px-3 py-1.5 rounded-lg">
              {t("redexpres.confirmadosCount", { count: confirmadoCount, total: rows.length })}
            </span>
          )}
          {rows.length > 0 && (
            <button
              onClick={handleExportExcel}
              className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:border-emerald-400 hover:text-emerald-600 dark:hover:text-emerald-400 transition-colors"
            >
              <Download size={13} />
              {t("precios.downloadExcel")}
            </button>
          )}
          {!isSuperuser && rows.some((r) => r.can_edit) && (
            <button
              onClick={() => setFilterOnly((f) => !f)}
              className={`text-xs px-3 py-1.5 rounded-lg border transition-colors ${
                filterOnly
                  ? "border-brand-500 text-brand-600 dark:text-brand-400 bg-brand-50 dark:bg-brand-500/20"
                  : "border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:border-slate-300 dark:hover:border-slate-600"
              }`}
            >
              {filterOnly ? t("redexpres.verTodos") : t("redexpres.soloMiLocal")}
            </button>
          )}
          {isSuperuser && (
            <button
              onClick={() => setShowNewMes((v) => !v)}
              className="btn-secondary text-xs py-2 px-3"
            >
              <Plus size={13} /> {t("redexpres.nuevoMes")}
            </button>
          )}
        </div>
      </div>

      {/* New month form */}
      {showNewMes && isSuperuser && (
        <div className="card p-4 flex items-center gap-3 animate-slide-up">
          <span className="text-sm font-medium text-slate-700 dark:text-slate-300">{t("redexpres.crearMesLabel")}</span>
          <select
            value={newMonth}
            onChange={(e) => setNewMonth(Number(e.target.value))}
            className="input text-xs py-1.5 w-32"
          >
            {MONTH_NAMES.slice(1).map((m, i) => (
              <option key={i + 1} value={i + 1}>{m}</option>
            ))}
          </select>
          <input
            type="number"
            value={newYear}
            onChange={(e) => setNewYear(Number(e.target.value))}
            className="input text-xs py-1.5 w-24"
            min={2024} max={2030}
          />
          <button onClick={handleCrearMes} className="btn-primary text-xs py-2 px-3">
            {t("redexpres.crear")}
          </button>
          <button onClick={() => setShowNewMes(false)} className="btn-secondary text-xs py-2 px-3">
            {t("redexpres.cancelar")}
          </button>
        </div>
      )}

      {/* Año + 12 meses fijos (Ivan, 08/10/2026) */}
      <SelectorMes
        meses={meses}
        seleccionado={selectedMes}
        onSeleccionar={setSelected}
        onCrear={isSuperuser ? crearMesVacio : undefined}
      />

      {puedeEditar && selectedMes && estructura && (
        <button onClick={() => setEditando(true)} className="btn-secondary text-xs">
          Editar planilla de este mes
        </button>
      )}
      {editando && selectedMes && estructura && (
        <EditorPlanilla
          year={selectedMes.year} month={selectedMes.month} inicial={estructura}
          onGuardado={recargarEstructura} onCerrar={() => setEditando(false)}
        />
      )}

      {/* Buscador: solo para quien ve la planilla entera */}
      {isSuperuser && selectedMes && rows.length > 0 && !loading && (
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative w-full sm:w-80">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" aria-hidden />
            <input
              type="text"
              enterKeyHint="search"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") setBusqueda(""); }}
              placeholder={t("redexpres.buscarLocal")}
              aria-label={t("redexpres.buscarLocal")}
              className="input text-sm w-full pl-9 pr-9"
            />
            {busqueda && (
              <button
                type="button"
                onClick={() => setBusqueda("")}
                aria-label={t("redexpres.borrarBusqueda")}
                title={t("redexpres.borrarBusqueda")}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 p-1.5 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
              >
                <X size={14} aria-hidden />
              </button>
            )}
          </div>
          {buscando && (
            <span className="text-xs text-slate-500 dark:text-slate-400" aria-live="polite">
              {t("redexpres.mostrandoLocales", { count: filasDeLaTabla.length, total: rows.length })}
            </span>
          )}
        </div>
      )}

      {/* Table */}
      {loading ? (
        <div className="card p-10 flex items-center justify-center">
          <RefreshCw size={20} className="animate-spin text-slate-400" />
        </div>
      ) : selectedMes && rows.length > 0 ? (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto overflow-y-auto max-h-[calc(100svh-18rem)]">
            <table className="w-full text-xs border-collapse">
              {/* Group headers */}
              <thead className="sticky top-0 z-20">
                <tr className="bg-slate-50 dark:bg-slate-950">
                  <th className="sticky left-0 z-30 bg-slate-50 dark:bg-slate-950 w-52 min-w-[200px] border-b border-r border-slate-200 dark:border-slate-800 px-3 py-2 text-left font-semibold text-slate-600 dark:text-slate-400 text-[11px] uppercase tracking-wide">
                    {t("redexpres.local")}
                  </th>
                  {GROUPS.map((g) => (
                    <th
                      key={g.label}
                      colSpan={g.cols.length}
                      className={clsx(
                        "border-b border-slate-200 dark:border-slate-800 px-2 py-1.5 text-center font-semibold text-[10px] uppercase tracking-wider",
                        g.color
                      )}
                    >
                      {g.label}
                    </th>
                  ))}
                  <th className="border-b border-slate-200 dark:border-slate-800 px-2 py-1.5 text-center font-semibold text-[10px] uppercase tracking-wider bg-slate-100 dark:bg-slate-900 text-slate-500">
                    {t("redexpres.otrosNotas")}
                  </th>
                  {/* H-162: Estado queda fijo a la derecha (como Local a la izquierda)
                      para que «Confirmado · Volver a abrir» se vea sin scrollear de lado.
                      En celular no: con la pantalla angosta taparía casi toda la fila. */}
                  <th className="md:sticky md:right-0 z-30 border-l border-slate-200 dark:border-slate-800 shadow-[-4px_0_6px_-4px_rgba(0,0,0,0.15)] border-b px-2 py-1.5 text-center font-semibold text-[10px] uppercase tracking-wider bg-slate-100 dark:bg-slate-900 text-slate-500">
                    {t("redexpres.estado")}
                  </th>
                </tr>
                {/* Column labels */}
                <tr className="bg-white dark:bg-slate-900">
                  <th className="sticky left-0 z-30 bg-white dark:bg-slate-900 border-b border-r border-slate-200 dark:border-slate-800 px-3 py-1.5" />
                  {ALL_COLS.map((col) => (
                    <th
                      key={col.key}
                      className="border-b border-slate-100 dark:border-slate-800 px-1.5 py-1.5 text-center font-medium text-slate-500 dark:text-slate-400 whitespace-nowrap"
                      style={{ minWidth: col.isText ? 80 : 64 }}
                    >
                      {col.label}
                    </th>
                  ))}
                  <th className="border-b border-slate-100 dark:border-slate-800 px-2 py-1.5 text-center font-medium text-slate-500 dark:text-slate-400" style={{ minWidth: 140 }}>
                    {t("redexpres.notasLibres")}
                  </th>
                  <th className="md:sticky md:right-0 z-30 border-l border-slate-200 dark:border-slate-800 shadow-[-4px_0_6px_-4px_rgba(0,0,0,0.15)] bg-white dark:bg-slate-900 border-b px-2 py-1.5" style={{ minWidth: 120 }} />
                </tr>
              </thead>
              <tbody>
                {filasDeLaTabla.map((row) => {
                  const isSaving = savingRow === row.local_nombre;
                  const isConfirming = confirmingRow === row.local_nombre;
                  const hasEdits = !!edits[row.local_nombre];
                  // H-162: las celdas fijas (Local y Estado) heredan el fondo de la
                  // fila, así que tiene que ser opaco: con uno translúcido se veían
                  // las cantidades pasando por debajo al scrollear de lado.
                  const fondoFijo = row.confirmado
                    ? "bg-emerald-50 dark:bg-emerald-950"
                    : row.can_edit
                    ? "bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800"
                    : "bg-slate-50 dark:bg-slate-900";
                  return (
                    <tr
                      key={row.local_nombre}
                      className={clsx(
                        "border-b border-slate-100 dark:border-slate-800 transition-colors",
                        fondoFijo
                      )}
                    >
                      {/* Local name */}
                      <td className="sticky left-0 z-10 bg-inherit border-r border-slate-200 dark:border-slate-800 px-3 py-2 font-medium text-slate-800 dark:text-slate-200 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          {row.confirmado && (
                            <CheckCircle2 size={12} className="text-emerald-500 shrink-0" />
                          )}
                          <span className="truncate max-w-[180px]" title={row.local_nombre}>
                            {row.local_nombre}
                          </span>
                          {isSaving && (
                            <RefreshCw size={10} className="animate-spin text-brand-400 shrink-0" />
                          )}
                        </div>
                      </td>

                      {/* Numeric / text columns */}
                      {ALL_COLS.map((col) => {
                        const val = getCellValue(row, col.key);
                        const isEditable = row.can_edit && !row.confirmado;
                        const contador = col.isText ? contadorDeLargo(val, largoMaximo(col.key)) : null;
                        return (
                          <td key={col.key} className="px-1 py-0.5 text-center">
                            {isEditable ? (
                              <>
                                <input
                                  type={col.isText ? "text" : "number"}
                                  inputMode={col.isText ? undefined : "numeric"}
                                  step={col.isText ? undefined : 1}
                                  onKeyDown={col.isText ? undefined : bloquearTeclaNoCantidad}
                                  onBlur={col.isText ? undefined : soltarCasilla}
                                  onMouseDown={col.isText ? undefined : soltarCasilla}
                                  onPaste={col.isText ? undefined : soltarCasilla}
                                  min={0}
                                  max={col.max}
                                  maxLength={col.isText ? largoMaximo(col.key) : undefined}
                                  value={val}
                                  onChange={(e) =>
                                    handleCellChange(row.local_nombre, col.key, e.target.value)
                                  }
                                  className="w-full rounded border border-transparent hover:border-slate-200 dark:hover:border-slate-700 focus:border-brand-400 focus:ring-1 focus:ring-brand-400 bg-transparent text-center text-xs py-1 px-1 outline-none transition-colors"
                                  style={{ minWidth: col.isText ? 70 : 52 }}
                                  placeholder="—"
                                />
                                {/* Chico y debajo de la celda (H-186): no ensancha la columna. */}
                                {contador && (
                                  <p
                                    className={clsx(
                                      "text-xs leading-tight tabular-nums",
                                      contador.alTope ? "font-semibold text-amber-800 dark:text-amber-300" : "text-slate-500 dark:text-slate-400"
                                    )}
                                  >
                                    {contador.texto}
                                  </p>
                                )}
                              </>
                            ) : (
                              <span className={clsx("text-xs", val ? "text-slate-700 dark:text-slate-300" : "text-slate-300 dark:text-slate-600")}>
                                {val || "—"}
                              </span>
                            )}
                          </td>
                        );
                      })}

                      {/* Otros / notas */}
                      <td className="px-1 py-0.5">
                        {row.can_edit && !row.confirmado ? (
                          <input
                            type="text"
                            maxLength={largoMaximo("otros")}
                            value={getCellValue(row, "otros")}
                            onChange={(e) =>
                              handleCellChange(row.local_nombre, "otros", e.target.value)
                            }
                            className="w-full rounded border border-transparent hover:border-slate-200 dark:hover:border-slate-700 focus:border-brand-400 focus:ring-1 focus:ring-brand-400 bg-transparent text-xs py-1 px-1 outline-none transition-colors"
                            placeholder={t("redexpres.notasPlaceholder")}
                          />
                        ) : (
                          <span className="text-xs text-slate-500 dark:text-slate-400 truncate block max-w-[130px]" title={(row as any).otros || ""}>
                            {(row as any).otros || ""}
                          </span>
                        )}
                      </td>

                      {/* Estado + confirmar */}
                      <td className="md:sticky md:right-0 z-10 bg-inherit border-l border-slate-200 dark:border-slate-800 shadow-[-4px_0_6px_-4px_rgba(0,0,0,0.15)] px-2 py-1 text-center">
                        {row.confirmado ? (
                          <div className="flex items-center justify-center gap-1.5 whitespace-nowrap">
                            <span className="badge badge-green flex items-center gap-1 text-[10px]">
                              <CheckCircle2 size={10} /> {t("redexpres.confirmado")}
                            </span>
                            {isSuperuser && (
                              <button
                                type="button"
                                onClick={() => handleDesconfirmar(row)}
                                aria-label={`${t("redexpres.volverAAbrir")}: ${row.local_nombre}`}
                                className="flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 transition-colors hover:border-brand-400 hover:text-brand-700 dark:border-slate-600 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-brand-500 dark:hover:text-brand-300"
                              >
                                <Unlock size={11} aria-hidden /> {t("redexpres.volverAAbrir")}
                              </button>
                            )}
                          </div>
                        ) : row.can_edit ? (
                          <button
                            onClick={() => handleConfirmar(row)}
                            disabled={isConfirming || hasEdits}
                            className="text-[11px] font-semibold px-2 py-1 rounded-lg bg-brand-600 text-white hover:bg-brand-700 disabled:opacity-50 transition-colors whitespace-nowrap"
                          >
                            {isConfirming ? (
                              <span className="flex items-center gap-1"><RefreshCw size={10} className="animate-spin" /> {t("redexpres.confirmando")}</span>
                            ) : hasEdits ? (
                              <span className="flex items-center gap-1"><Clock size={10} /> {t("redexpres.guardandoEstado")}</span>
                            ) : (
                              t("redexpres.confirmarPedido")
                            )}
                          </button>
                        ) : (
                          <span className="text-[10px] text-slate-300 dark:text-slate-600 flex items-center justify-center gap-1">
                            <Clock size={10} /> {t("redexpres.pendiente")}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {buscando && filasDeLaTabla.length === 0 && (
            <div className="p-8 flex flex-col items-center text-center gap-3">
              <p className="text-sm text-slate-600 dark:text-slate-300">
                {t("redexpres.ningunLocal", { busqueda: busqueda.trim() })}
              </p>
              <button type="button" onClick={() => setBusqueda("")} className="btn-secondary text-xs">
                {t("redexpres.borrarBusqueda")}
              </button>
            </div>
          )}

          {/* Footer */}
          <div className="px-4 py-2 border-t border-slate-100 dark:border-slate-800 bg-slate-50/30 dark:bg-slate-900/50 flex items-center justify-between">
            <p className="text-[11px] text-slate-400 dark:text-slate-500">
              {t("redexpres.footerConfirmados", { count: confirmadoCount, total: rows.length })}
            </p>
            <p className="text-[11px] text-slate-400 dark:text-slate-500">
              {t("redexpres.footerAutosave")}
            </p>
          </div>
        </div>
      ) : mesesCargados && meses.length === 0 ? (
        <div className="card p-12 flex flex-col items-center text-center gap-3">
          <CalendarX size={22} className="text-slate-500 dark:text-slate-400" aria-hidden />
          <p className="text-sm text-slate-600 dark:text-slate-300 max-w-md">
            {isSuperuser ? t("redexpres.sinMesesGestor") : t("redexpres.noMeses")}
          </p>
        </div>
      ) : selectedMes ? (
        <div className="card p-12 flex flex-col items-center text-center gap-3">
          <p className="text-sm text-slate-400 dark:text-slate-500">{t("redexpres.noData")}</p>
        </div>
      ) : null}
    </div>
  );
}
