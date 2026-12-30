"use client";
import { useEffect, useId, useState, useRef, useMemo } from "react";
import { redexpresApi, PlanillaRow } from "@/lib/api";
import { AlertTriangle, CalendarX, CheckCircle2, Clock, Lock, RefreshCw, Store } from "lucide-react";
import { toast } from "sonner";
import { clsx } from "clsx";
import { useTranslation } from "react-i18next";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import SelectorMes from "@/components/redexpres/SelectorMes";
import EditorPlanilla from "@/components/redexpres/EditorPlanilla";
import { useEstructura, valorDeColumna, payloadDeEdicion } from "@/lib/redexpres/estructura";
import { conEdicion, sinLoGuardado, type Ediciones } from "@/lib/redexpres/ediciones";
import { contadorDeLargo, largoMaximo, limpiarCantidad, teclaEnCantidad } from "@/lib/redexpres/cantidades";
import { cuandoEsElMes, esMesPasado, estadoDelPedido, mesParaAbrir } from "@/lib/redexpres/estado";
import { estadoDelGuardado } from "@/lib/redexpres/guardado";
import { claveDeGuardado, crearCola } from "@/lib/redexpres/cola";

// Misma lógica de datos/guardado que planilla/page.tsx (la de Valentina),
// pero con una sola fila — la del local asignado al usuario logueado — en
// vez de una tabla con las ~65 sucursales. Reusa el mismo endpoint de
// confirmar, pero llama a /redexpres/mi-planilla en vez de /redexpres/planilla
// (ese devuelve solo la fila propia, nunca la de otras sucursales).

export default function MiPedidoPage() {
  const { t } = useTranslation();

  const { user: currentUser, loading: loadingUser } = useCurrentUser();
  // Perfil completo (ver y editar cualquier sucursal, crear meses): superusuarios y
  // quien tenga redexpres.manage (Lucía y Valentina). Ver _es_gestor en el backend.
  const isSuperuser = !!currentUser && (currentUser.is_superuser || hasPermission(currentUser, "redexpres.manage"));
  // undefined = todavía no sabemos (usuario sin resolver todavía)
  const assignedLocal = loadingUser ? undefined : (currentUser?.assigned_locales?.[0] ?? null);
  const [locales, setLocales]       = useState<string[]>([]); // solo para superadmin (selector)
  const [selectedLocal, setSelectedLocal] = useState<string | null>(null); // elección manual del superadmin
  const [meses, setMeses]           = useState<{ year: number; month: number }[]>([]);
  const [selectedMes, setSelected]  = useState<{ year: number; month: number } | null>(null);
  // Hasta que llegan los meses no se sabe si hay alguno abierto: sin esto
  // aparecía un instante «Marketing todavía no abrió…» al entrar.
  const [mesesCargados, setMesesCargados] = useState(false);
  // La planilla del mes (grupos, columnas y topes) viene de la base y la edita quien gestiona.
  const { estructura, grupos: GROUPS, puedeEditar, recargar: recargarEstructura } = useEstructura(selectedMes);
  const [editando, setEditando] = useState(false);
  const ALL_COLS = useMemo(() => GROUPS.flatMap((g) => g.cols), [GROUPS]);
  const COL_MAX: Record<string, number> = useMemo(
    () => Object.fromEntries(ALL_COLS.filter((c) => c.max !== undefined).map((c) => [c.key, c.max as number])),
    [ALL_COLS]
  );
  const esTexto = (key: string) => !!ALL_COLS.find((c) => c.key === key)?.isText;

  const [rows, setRows]             = useState<PlanillaRow[]>([]);
  const [loading, setLoading]       = useState(false);
  const [savingRow, setSavingRow]   = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  // «¿Confirmás el pedido…?» dentro de la pantalla, no en la ventanita gris
  // del navegador (H-070, Ivan 01/12/2026): parecía un error, y a quien no
  // la veía le parecía que el botón no hacía nada.
  const [preguntando, setPreguntando] = useState(false);
  const idPregunta = useId();

  const [edits, setEdits] = useState<Ediciones>({});
  // Lo último escrito, para el guardado que sale 800 ms después: leer `edits`
  // desde ese momento daba lo de ANTES de la última tecla ("12" guardaba "1").
  const editsRef = useRef<Ediciones>({});
  function ponerEdits(next: Ediciones) {
    editsRef.current = next;
    setEdits(next);
  }
  const pendingSaves = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  // H-209: los guardados de un pedido salen en fila. Si uno tardaba y el
  // siguiente llegaba antes, quedaba el valor viejo diciendo «Guardado».
  const cola = useRef(crearCola()).current;
  // Qué pedido se está mirando. Una respuesta que vuelve cuando ya se pasó a
  // otro mes o local no toca la pantalla (sería la de otro pedido).
  const vistaRef = useRef<{ year: number; month: number; local: string } | null>(null);
  // H-208: el último guardado programado, con su mes y sus columnas, para
  // mandarlo ya si el local cambia de mes, de local o se va de la pantalla
  // antes de los 800 ms (antes se perdía sin aviso).
  const ultimoGuardado = useRef<{
    local: string; year: number; month: number; esTexto: (key: string) => boolean; guardar: () => void;
  } | null>(null);
  function guardarYa() {
    const ultimo = ultimoGuardado.current;
    if (!ultimo || !editsRef.current[ultimo.local]) return;
    clearTimeout(pendingSaves.current[ultimo.local]);
    delete pendingSaves.current[ultimo.local];
    ultimo.guardar();
  }
  // H-057: el local escribía y no veía ningún «Guardado», y si fallaba la red
  // nada lo decía. Debajo de la última casilla que tocó se ve cómo va.
  const [ultimaCasilla, setUltimaCasilla] = useState<string | null>(null);
  const [fallo, setFallo] = useState<null | "red" | "cantidades">(null);
  const [guardoAlgo, setGuardoAlgo] = useState(false);

  // Local "activo": para sucursales es la propia (fija), para superadmin es
  // la que elija en el selector (arranca vacío = pantalla general sin datos).
  const activeLocal = isSuperuser ? selectedLocal : (assignedLocal ?? null);

  useEffect(() => {
    if (isSuperuser) {
      redexpresApi.getLocales()
        .then(({ data: locs }) => setLocales(locs.map((l) => l.local_nombre)))
        .catch(() => setLocales([]));
    }
  }, [currentUser, isSuperuser]);

  useEffect(() => {
    loadMeses();
  }, []);

  async function loadMeses() {
    try {
      const { data } = await redexpresApi.getMeses();
      setMeses(data);
      // El aviso de la campanita trae el mes (?mes=2026-12): se abre en ese.
      const pedido = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("mes") : null;
      const elegido = mesParaAbrir(data, pedido);
      if (elegido) setSelected(elegido);
      setMesesCargados(true);
    } catch {
      toast.error(t("redexpres.errorCargarMeses"));
    }
  }

  async function crearMesVacio(m: { year: number; month: number }) {
    try {
      const { data } = await redexpresApi.crearMes(m.year, m.month);
      setMeses((prev) => [...prev, m].sort((a, b) => a.year - b.year || a.month - b.month));
      const nombres = t("redexpres.months", { returnObjects: true }) as string[];
      toast.success(t("redexpres.mesAbierto", { mes: nombres[m.month], year: m.year, count: data?.avisados ?? 0 }));
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || t("redexpres.errorCrearMes"));
      throw e;
    }
  }

  useEffect(() => {
    setPreguntando(false);
    vistaRef.current = selectedMes && activeLocal
      ? { year: selectedMes.year, month: selectedMes.month, local: activeLocal }
      : null;
    if (selectedMes && activeLocal) loadPlanilla(selectedMes.year, selectedMes.month, activeLocal);
    else setRows([]);
    // Al cambiar de mes o de local (o al salir de la pantalla), lo escrito
    // que esperaba sus 800 ms se manda ya, al pedido en el que se escribió.
    return () => {
      guardarYa();
      vistaRef.current = null;
    };
  }, [selectedMes, activeLocal]); // eslint-disable-line react-hooks/exhaustive-deps

  // H-208: si cierra o recarga la pestaña, lo pendiente sale con keepalive
  // (el navegador lo termina de mandar aunque la página ya no esté). Si solo
  // la pasa a segundo plano (el celular), el guardado de siempre, ya.
  useEffect(() => {
    function alOcultar() {
      if (document.visibilityState === "hidden") guardarYa();
    }
    function alSalir() {
      const ultimo = ultimoGuardado.current;
      const rowEdits = ultimo ? editsRef.current[ultimo.local] : undefined;
      if (!ultimo || !rowEdits || Object.keys(rowEdits).length === 0) return;
      redexpresApi.updateRowAlSalir(
        ultimo.year, ultimo.month, ultimo.local, payloadDeEdicion(rowEdits, ultimo.esTexto) as any
      );
    }
    document.addEventListener("visibilitychange", alOcultar);
    window.addEventListener("pagehide", alSalir);
    return () => {
      document.removeEventListener("visibilitychange", alOcultar);
      window.removeEventListener("pagehide", alSalir);
    };
  }, []);

  async function loadPlanilla(year: number, month: number, local: string) {
    setLoading(true);
    ponerEdits({});
    setUltimaCasilla(null);
    setFallo(null);
    setGuardoAlgo(false);
    setSavingRow(null);
    const esLaVista = () => {
      const v = vistaRef.current;
      return !!v && v.year === year && v.month === month && v.local === local;
    };
    try {
      // Se lee recién cuando volvieron los guardados de este pedido: si no,
      // al volver a un mes se veía el número de antes del último guardado.
      await cola.esperar(claveDeGuardado(year, month, local));
      const { data } = await redexpresApi.getMiPlanilla(year, month, isSuperuser ? local : undefined);
      // Si mientras esperaba ya pasó a otro mes o local, esta no es la suya.
      if (esLaVista()) setRows(data);
    } catch {
      toast.error(t("redexpres.errorCargarPlanilla"));
    } finally {
      if (esLaVista()) setLoading(false);
    }
  }

  function scheduleRowSave(localNombre: string) {
    if (pendingSaves.current[localNombre]) clearTimeout(pendingSaves.current[localNombre]);
    pendingSaves.current[localNombre] = setTimeout(() => flushRowSave(localNombre), 800);
    if (selectedMes) {
      ultimoGuardado.current = {
        local: localNombre, year: selectedMes.year, month: selectedMes.month, esTexto,
        guardar: () => flushRowSave(localNombre),
      };
    }
  }

  async function flushRowSave(localNombre: string) {
    if (!selectedMes || !activeLocal) return;
    const rowEdits = editsRef.current[localNombre];
    if (!rowEdits || Object.keys(rowEdits).length === 0) return;

    // Lo que se manda y a qué pedido, copiado ahora (H-208): al cambiar de
    // mes `editsRef` se vacía y `selectedMes` ya es otro cuando esto vuelve.
    const enviadas = { ...rowEdits };
    const payload = payloadDeEdicion(enviadas, esTexto);
    const { year, month } = selectedMes;
    const local = activeLocal;
    const esLaVista = () => {
      const v = vistaRef.current;
      return !!v && v.year === year && v.month === month && v.local === local;
    };

    if (esLaVista()) setSavingRow(localNombre);
    try {
      // En fila con los otros guardados de este pedido (H-209).
      const { data: updated } = await cola.encolar(claveDeGuardado(year, month, local), () =>
        redexpresApi.updateRow(year, month, localNombre, payload as any)
      );
      if (!esLaVista()) return;
      setRows((prev) => prev.map((r) => r.local_nombre === localNombre ? updated : r));
      // Sale de pendientes solo lo que se mandó: lo que se siguió escribiendo
      // mientras se guardaba queda para el próximo guardado.
      ponerEdits(sinLoGuardado(editsRef.current, localNombre, enviadas));
      setFallo(null);
      setGuardoAlgo(true);
    } catch (e: any) {
      // Los avisos salen igual; la pantalla se toca solo si sigue en este pedido.
      // 409: el pedido se confirmó mientras tanto (otra pestaña, o marketing).
      // Se dice por qué y se recarga, así se ve bloqueado y sin lo que no entró.
      if (e?.response?.status === 409) {
        toast.error(e.response.data?.detail || t("redexpres.errorGuardarLocal", { local: localNombre }));
        if (esLaVista()) loadPlanilla(year, month, local);
      } else if (e?.response?.status === 422) {
        // El servidor no aceptó alguna cantidad: lo mandado se descarta y la
        // casilla vuelve a lo guardado, así no queda mostrando algo que no entró.
        toast.error(t("redexpres.revisaCantidades"), { id: "cantidades" });
        if (esLaVista()) {
          ponerEdits(sinLoGuardado(editsRef.current, localNombre, enviadas));
          setFallo("cantidades");
        }
      } else {
        // Sin red (o el servidor no contestó): lo escrito sigue pendiente y
        // debajo de la casilla aparece «Reintentar».
        toast.error(t("redexpres.errorGuardarLocal", { local: localNombre }));
        if (esLaVista()) setFallo("red");
      }
    } finally {
      if (esLaVista()) setSavingRow(null);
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
    setUltimaCasilla(colKey);
    setFallo(null);
    scheduleRowSave(localNombre);
  }

  function getCellValue(row: PlanillaRow, colKey: string): string {
    const editVal = edits[row.local_nombre]?.[colKey];
    if (editVal !== undefined) return editVal;
    return valorDeColumna(row, colKey);
  }

  // Confirmar no tiene vuelta atrás para el local: se pregunta antes (ver
  // `preguntando`). Esto corre recién con el «Sí, confirmar».
  async function handleConfirmar(row: PlanillaRow) {
    if (!selectedMes) return;
    setPreguntando(false);
    setConfirming(true);
    try {
      await redexpresApi.confirmar(selectedMes.year, selectedMes.month, row.local_nombre);
      setRows((prev) => prev.map((r) =>
        r.local_nombre === row.local_nombre ? { ...r, confirmado: true, confirmed_at: new Date().toISOString() } : r
      ));
      toast.success(t("redexpres.pedidoConfirmado"));
    } catch {
      toast.error(t("redexpres.errorConfirmar"));
    } finally {
      setConfirming(false);
    }
  }

  const miRow = rows[0];
  const hasEdits = miRow ? !!edits[miRow.local_nombre] : false;
  const isSaving = miRow ? savingRow === miRow.local_nombre : false;
  const isEditable = !!miRow?.can_edit && !miRow?.confirmado;
  const guardado = estadoDelGuardado({ pendiente: hasEdits, guardando: isSaving, fallo: fallo !== null, guardoAlgo });

  // Lo que se ve debajo de la casilla. El <p aria-live> está siempre (vacío
  // en las demás casillas) para que el lector de pantalla lo anuncie al
  // aparecer. «Guardado» queda hasta la próxima tecla, sin temporizadores.
  // Cuántas letras lleva una casilla de texto (H-186): aparece desde 40 y en
  // ámbar al llegar al tope, para que no sorprenda que no entre una más.
  function contadorDeLetras(valor: string, max: number) {
    const contador = contadorDeLargo(valor, max);
    if (!contador) return null;
    return (
      <p
        className={clsx(
          "mt-1 text-xs tabular-nums",
          contador.alTope ? "font-semibold text-amber-800 dark:text-amber-300" : "text-slate-500 dark:text-slate-400"
        )}
      >
        {/* Con «letras» (Lucía, H-186): «45/50» solo, al lado de «Hojas
            Amarillas», se lee como 45 hojas de 50. */}
        {t("redexpres.miPedido.letras", { actual: valor.length, max })}
      </p>
    );
  }

  function estadoDeCasilla(colKey: string) {
    const contenido = ultimaCasilla !== colKey || !isEditable || !guardado ? null
      : guardado === "guardando" ? (
        <span className="flex items-center gap-1 text-slate-600 dark:text-slate-300">
          <RefreshCw size={12} className="animate-spin" aria-hidden /> {t("redexpres.guardandoEstado")}
        </span>
      ) : guardado === "guardado" ? (
        <span className="flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
          <CheckCircle2 size={12} aria-hidden /> {t("redexpres.miPedido.guardado")}
        </span>
      ) : fallo === "cantidades" ? (
        <span className="flex items-center gap-1 text-amber-800 dark:text-amber-300">
          <AlertTriangle size={12} aria-hidden /> {t("redexpres.miPedido.revisaLaCantidad")}
        </span>
      ) : (
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-amber-800 dark:text-amber-300">
          <span className="flex items-center gap-1">
            <AlertTriangle size={12} aria-hidden /> {t("redexpres.miPedido.noSeGuardo")}
          </span>
          <button
            type="button"
            onClick={() => miRow && flushRowSave(miRow.local_nombre)}
            disabled={isSaving}
            className="min-h-[44px] rounded-lg border border-amber-400 dark:border-amber-600 bg-amber-50 dark:bg-amber-950 px-3 text-xs font-semibold text-amber-900 dark:text-amber-100 hover:bg-amber-100 dark:hover:bg-amber-900 disabled:opacity-50"
          >
            {t("redexpres.miPedido.reintentar")}
          </button>
        </span>
      );
    return (
      <p aria-live="polite" className={clsx("text-xs font-medium", contenido && "mt-1")}>
        {contenido}
      </p>
    );
  }
  // Si mientras pregunta vuelve a escribir, la pregunta se va: se confirma
  // recién cuando lo escrito ya está guardado.
  useEffect(() => { if (hasEdits) setPreguntando(false); }, [hasEdits]);
  const estado = estadoDelPedido(meses, selectedMes, miRow);
  // "Diciembre 2026": el mes elegido, o el actual si todavía no hay ninguno.
  const nombresMes = t("redexpres.months", { returnObjects: true }) as string[];
  const hoyMes = { year: new Date().getFullYear(), month: new Date().getMonth() + 1 };
  const mesMostrado = selectedMes ?? hoyMes;
  const nombreMes = `${nombresMes[mesMostrado.month]} ${mesMostrado.year}`;
  const cuandoSeMira = cuandoEsElMes(mesMostrado, hoyMes);

  return (
    <div className="space-y-4 animate-fade-in max-w-6xl">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-slate-900 dark:text-slate-100">
          {t("redexpres.miPedido.title")}
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          {t("redexpres.miPedido.subtitle")}
        </p>
      </div>

      {assignedLocal !== undefined && (
        <>
          {isSuperuser ? (
            <div className="flex items-center gap-2 flex-wrap">
              <label htmlFor="mi-pedido-local-select" className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {t("redexpres.miPedido.selectLocalLabel")}
              </label>
              <select
                id="mi-pedido-local-select"
                value={selectedLocal ?? ""}
                onChange={(e) => setSelectedLocal(e.target.value || null)}
                className="input text-sm max-w-xs"
              >
                <option value="">{t("redexpres.miPedido.selectLocalPlaceholder")}</option>
                {locales.map((loc) => (
                  <option key={loc} value={loc}>{loc}</option>
                ))}
              </select>
              {miRow?.confirmado && (
                <span className="badge badge-green flex items-center gap-1 text-[10px]">
                  <CheckCircle2 size={10} /> {t("redexpres.confirmado")}
                </span>
              )}
            </div>
          ) : assignedLocal === null ? (
            <div className="card p-8 flex flex-col items-center text-center gap-2">
              <Store size={22} className="text-slate-300" />
              <p className="text-sm text-slate-500 dark:text-slate-400">{t("redexpres.miPedido.noLocalAssigned")}</p>
            </div>
          ) : (
            <div className="flex items-center gap-2 flex-wrap">
              <span className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg bg-brand-50 dark:bg-brand-900/20 text-brand-700 dark:text-brand-300">
                <Store size={12} /> {assignedLocal}
              </span>
              {miRow?.confirmado && (
                <span className="badge badge-green flex items-center gap-1 text-[10px]">
                  <CheckCircle2 size={10} /> {t("redexpres.confirmado")}
                </span>
              )}
            </div>
          )}

          {isSuperuser && !activeLocal && (
            <div className="card p-8 flex flex-col items-center text-center gap-2">
              <Store size={22} className="text-slate-300" />
              <p className="text-sm text-slate-500 dark:text-slate-400">{t("redexpres.miPedido.noLocalSelected")}</p>
            </div>
          )}

          {activeLocal && (
          <>
          {/* Año + 12 meses fijos (Ivan, 08/10/2026) */}
          <SelectorMes
            meses={meses}
            seleccionado={selectedMes}
            onSeleccionar={setSelected}
            onCrear={isSuperuser ? crearMesVacio : undefined}
          />

          {/* H-191: abre en el último mes abierto (H-099), que puede no ser el de
              hoy; se dice con palabras qué mes es y si no es el mes en curso. */}
          {selectedMes && (
            <div aria-live="polite" className="border-l-4 border-brand-500 pl-3">
              <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                {t("redexpres.estasViendo")}: {nombreMes}
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-300">
                {cuandoSeMira === "actual"
                  ? t("redexpres.mesViendoActual")
                  : t(cuandoSeMira === "pasado" ? "redexpres.mesViendoPasado" : "redexpres.mesViendoProximo", {
                      mes: nombresMes[hoyMes.month], year: hoyMes.year,
                    })}
              </p>
            </div>
          )}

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

          {loading ? (
            <div className="card p-10 flex items-center justify-center">
              <RefreshCw size={20} className="animate-spin text-slate-400" />
            </div>
          ) : mesesCargados && (estado === "sinMeses" || estado === "mesNoAbierto") ? (
            <div className="card p-10 flex flex-col items-center text-center gap-3">
              <CalendarX size={22} className="text-slate-500 dark:text-slate-400" aria-hidden />
              <p className="text-sm text-slate-600 dark:text-slate-300 max-w-md">
                {!isSuperuser
                  ? selectedMes && esMesPasado(selectedMes, { year: new Date().getFullYear(), month: new Date().getMonth() + 1 })
                    ? t("redexpres.miPedido.noHubo", { mes: nombreMes })
                    : t("redexpres.miPedido.noAbierto", { mes: nombreMes })
                  : estado === "sinMeses"
                    ? t("redexpres.sinMesesGestor")
                    // El gestor llega acá cambiando de año a uno sin ese mes: lo abre tocando la pastilla.
                    : t("redexpres.mesNoHabilitado")}
              </p>
            </div>
          ) : selectedMes && miRow ? (
            <div className="space-y-3">
              {miRow.confirmado && (
                <div
                  role="status"
                  className="flex items-start gap-3 rounded-xl border border-emerald-300 dark:border-emerald-700 bg-emerald-50 dark:bg-emerald-950/60 px-4 py-3 text-sm font-medium text-emerald-900 dark:text-emerald-100"
                >
                  <Lock size={16} className="mt-0.5 shrink-0" aria-hidden />
                  <p>
                    {isSuperuser
                      ? t("redexpres.miPedido.yaConfirmadoGestor")
                      : t("redexpres.miPedido.yaConfirmado", { mes: nombreMes })}
                  </p>
                </div>
              )}
              {GROUPS.map((g) => (
                <div key={g.label} className="card p-4">
                  <span className={clsx("inline-block text-[10px] font-semibold uppercase tracking-wider px-2 py-1 rounded-lg mb-3", g.color)}>
                    {g.label}
                  </span>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {g.cols.map((col) => (
                      <div key={col.key}>
                        <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">
                          {col.label}
                        </label>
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
                          value={getCellValue(miRow, col.key)}
                          disabled={!isEditable}
                          onChange={(e) => handleCellChange(miRow.local_nombre, col.key, e.target.value)}
                          className="input text-sm w-full disabled:bg-transparent dark:disabled:bg-transparent disabled:border-dashed disabled:border-slate-300 dark:disabled:border-slate-600 disabled:text-slate-700 dark:disabled:text-slate-200 disabled:cursor-not-allowed"
                          placeholder="—"
                        />
                        {col.isText && isEditable && contadorDeLetras(getCellValue(miRow, col.key), largoMaximo(col.key))}
                        {estadoDeCasilla(col.key)}
                      </div>
                    ))}
                  </div>
                </div>
              ))}

              <div className="card p-4">
                <label className="block text-[11px] font-medium text-slate-500 dark:text-slate-400 mb-1">
                  {t("redexpres.notasLibres")}
                </label>
                <input
                  type="text"
                  value={getCellValue(miRow, "otros")}
                  disabled={!isEditable}
                  onChange={(e) => handleCellChange(miRow.local_nombre, "otros", e.target.value)}
                  className="input text-sm w-full disabled:bg-transparent dark:disabled:bg-transparent disabled:border-dashed disabled:border-slate-300 dark:disabled:border-slate-600 disabled:text-slate-700 dark:disabled:text-slate-200 disabled:cursor-not-allowed"
                  placeholder={t("redexpres.notasPlaceholder")}
                />
                {estadoDeCasilla("otros")}
              </div>

              {preguntando && !miRow.confirmado ? (
                <div
                  role="group"
                  aria-labelledby={idPregunta}
                  onKeyDown={(e) => { if (e.key === "Escape") setPreguntando(false); }}
                  className="card p-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-2 border-brand-300 dark:border-brand-700 animate-fade-in"
                >
                  <p id={idPregunta} className="text-sm font-semibold text-slate-800 dark:text-slate-100 max-w-xl">
                    {t("redexpres.confirmarSeguro", { mes: nombreMes })}
                  </p>
                  <div className="flex items-center gap-2 justify-end shrink-0">
                    {/* El foco va a «Volver»: un Enter de más no confirma. */}
                    <button autoFocus onClick={() => setPreguntando(false)} className="btn-secondary text-xs py-2 px-4">
                      {t("redexpres.volver")}
                    </button>
                    <button
                      // «Sí, confirmar» queda donde estaba «Confirmar pedido»: el
                      // segundo toque de un doble clic no cuenta como respuesta.
                      onMouseDown={(e) => { if (e.detail > 1) e.preventDefault(); }}
                      onClick={(e) => { if (e.detail > 1) return; handleConfirmar(miRow); }}
                      disabled={confirming || hasEdits}
                      className="btn-primary text-xs py-2 px-4 disabled:opacity-50"
                    >
                      {t("redexpres.confirmarSi")}
                    </button>
                  </div>
                </div>
              ) : (
              <div className="card p-4 flex items-center justify-between flex-wrap gap-2">
                {/* Confirmado ya no se guarda nada: el texto de autoguardado confundía. */}
                {miRow.confirmado ? <span /> : (
                  <p className="text-[11px] text-slate-400 flex items-center gap-1.5">
                    {isSaving && <RefreshCw size={11} className="animate-spin text-brand-400" />}
                    {t("redexpres.footerAutosave")}
                  </p>
                )}
                {miRow.confirmado ? (
                  <span className="badge badge-green flex items-center gap-1 text-xs">
                    <CheckCircle2 size={12} /> {t("redexpres.confirmado")}
                  </span>
                ) : (
                  <button
                    onClick={() => setPreguntando(true)}
                    disabled={confirming || hasEdits}
                    className="btn-primary text-xs py-2 px-4 disabled:opacity-50"
                  >
                    {confirming ? (
                      <span className="flex items-center gap-1.5"><RefreshCw size={12} className="animate-spin" /> {t("redexpres.confirmando")}</span>
                    ) : hasEdits ? (
                      <span className="flex items-center gap-1.5"><Clock size={12} /> {t("redexpres.guardandoEstado")}</span>
                    ) : (
                      t("redexpres.confirmarPedido")
                    )}
                  </button>
                )}
              </div>
              )}
            </div>
          ) : selectedMes ? (
            <div className="card p-12 flex flex-col items-center text-center gap-3">
              <p className="text-sm text-slate-400">{t("redexpres.noData")}</p>
            </div>
          ) : null}
          </>
          )}
        </>
      )}
    </div>
  );
}
