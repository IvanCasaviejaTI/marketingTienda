"use client";
// «Descargar Excel» de Clientes VIP (09/12/2026). Ivan: «Bajame la lista de
// clientes VIP, toda la base de datos, en un Excel que tenga la data desde el
// inicio hasta el primero de enero de 2026».
//
// El Excel se arma acá, en el navegador (lib/clientes-vip/excel.ts), con lo
// que manda /clientes-vip/datos de a pedazos, como «Descargar todo» de
// precios: no se guarda en ningún lado y, al recargar la página, no queda
// nada. Cada tabla que se baja queda anotada en el registro de accesos, con
// el filtro.
//
// Las herramientas (22/12/2026): es una ventana chica desde el encabezado (components/ui/Ventana.tsx, la pone MarcoVip).
// Mientras baja avisa que está ocupada: Escape y el velo no la cierran, y se corta solo con «Cancelar», como antes al
// cerrar el panel. El «guardalo desde acá» sirve mientras la ventana está abierta.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { AlertTriangle, CheckCircle2, Download, Loader2, X } from "lucide-react";
import { fetchConSesion } from "@/lib/api";
import { armarExcelVip, comoErrorDeExcel, mesesDelPedido, problemaDelPedido, type Problema } from "@/lib/clientes-vip/excel";
import { mesLargo, mesesEntre, numero } from "@/lib/clientes-vip/tipos";

type Estado =
  | { tipo: "elegir" }
  | { tipo: "bajando"; filas: number; armando: boolean }
  | { tipo: "listo"; nombre: string; bytes: number; url: string }
  | { tipo: "error"; problema: Problema; detalle: string };

const MB = 1024 * 1024;
const SELECT = "input py-2";

export default function DescargarExcel({ meses, ultimoMes, elegido = null, conFiltro = false, onOcupado }: {
  /** Los meses cargados («AAAA-MM»), en orden. */
  meses: string[];
  ultimoMes: string;
  /** Si está bajando (la ventana no se cierra con Escape ni con el velo: se corta con «Cancelar»). */
  onOcupado?: (ocupado: boolean) => void;
  /** El mes que se está mirando en la pantalla: viene elegido para bajar ese. */
  elegido?: string | null;
  /** Si arriba hay un filtro general (etapa 3): el Excel no lo sigue, y lo dice. */
  conFiltro?: boolean;
}) {
  const { t } = useTranslation();
  const [desde, setDesde] = useState(elegido ?? "");
  const [hasta, setHasta] = useState(elegido ?? "");
  const [estado, setEstado] = useState<Estado>({ tipo: "elegir" });
  const control = useRef<AbortController | null>(null);
  /** El link (blob:) del último Excel: queda hasta el próximo, o hasta cerrar el panel. */
  const entregado = useRef<string | null>(null);

  const soltar = useCallback(() => {
    if (entregado.current) URL.revokeObjectURL(entregado.current);
    entregado.current = null;
  }, []);
  // Al cerrar el panel o salir de la página no queda nada: se corta lo que esté bajando y se suelta el archivo.
  useEffect(() => () => { control.current?.abort(); soltar(); }, [soltar]);

  // Todos los meses entre el primero y el último cargado, aunque falte alguno en el medio.
  const todos = meses.length ? mesesEntre(meses[0], ultimoMes) : [];
  const pedido = { desde: desde || null, hasta: hasta || null };
  const problema = problemaDelPedido(pedido.desde, pedido.hasta);
  const rango = mesesDelPedido(pedido.desde, pedido.hasta, meses);
  // «Hasta» no se incluye: se dice cuál queda afuera.
  const aparte = pedido.hasta ? t("clientesVip.excel.noEntra", { mes: mesLargo(pedido.hasta) }) : "";
  const ocupado = estado.tipo === "bajando";
  useEffect(() => { onOcupado?.(ocupado); }, [ocupado, onOcupado]);
  useEffect(() => () => onOcupado?.(false), [onOcupado]);

  const descargar = async () => {
    soltar();
    control.current?.abort();
    const c = new AbortController();
    control.current = c;
    setEstado({ tipo: "bajando", filas: 0, armando: false });
    try {
      const x = await armarExcelVip({ ...pedido, ultimoMesCargado: ultimoMes }, {
        traer: (ruta, senal) => fetchConSesion(ruta, { signal: senal, cache: "no-store" }),
        senal: c.signal,
        alAvanzar: (a) => { if (!c.signal.aborted) setEstado({ tipo: "bajando", ...a }); },
      });
      if (c.signal.aborted) return; // si canceló justo al final, no se entrega
      const url = URL.createObjectURL(x.blob);
      entregado.current = url;
      const a = document.createElement("a");
      a.href = url;
      a.download = x.nombre;
      document.body.appendChild(a);
      a.click();
      a.remove();
      // El link no vence: si la descarga no arrancó sola, «guardalo desde acá» sirve mientras el panel esté abierto.
      setEstado({ tipo: "listo", nombre: x.nombre, bytes: x.blob.size, url });
    } catch (e) {
      if (c.signal.aborted) return;
      const error = comoErrorDeExcel(e);
      setEstado({ tipo: "error", problema: error.problema, detalle: error.detalle });
    } finally {
      if (control.current === c) control.current = null;
    }
  };

  const cancelar = () => {
    control.current?.abort();
    control.current = null;
    setEstado({ tipo: "elegir" });
  };

  return (
    <section aria-label={t("clientesVip.excel.titulo")}>
      <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">{t("clientesVip.excel.queTrae")}</p>

      <div className="grid gap-3 sm:grid-cols-2 max-w-xl">
        <label className="block text-sm">
          <span className="block mb-1 font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.excel.desde")}</span>
          <select value={desde} onChange={(e) => setDesde(e.target.value)} disabled={ocupado} className={SELECT}>
            <option value="">{t("clientesVip.excel.desdeElPrincipio")}</option>
            {todos.map((m) => <option key={m} value={m}>{mesLargo(m)}</option>)}
          </select>
        </label>
        <label className="block text-sm">
          <span className="block mb-1 font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.excel.hasta")}</span>
          <select value={hasta} onChange={(e) => setHasta(e.target.value)} disabled={ocupado} className={SELECT}>
            <option value="">{t("clientesVip.excel.hastaElFinal")}</option>
            {/* «Hasta» no se incluye: elegir el primer mes no traería nada. */}
            {todos.slice(1).map((m) => <option key={m} value={m}>{mesLargo(m)}</option>)}
          </select>
        </label>
      </div>

      <div className="mt-3 text-sm">
        {problema === "alReves" ? (
          <p className="text-red-700 dark:text-red-400">{t("clientesVip.excel.alReves")}</p>
        ) : !rango ? (
          <p className="text-amber-700 dark:text-amber-400">{t("clientesVip.excel.nada")}</p>
        ) : (
          <p className="text-slate-700 dark:text-slate-200">
            {rango[0] === rango[1]
              ? t("clientesVip.excel.traeUnMes", { mes: mesLargo(rango[0]), aparte })
              : t("clientesVip.excel.trae", { desde: mesLargo(rango[0]), hasta: mesLargo(rango[1]), aparte })}
          </p>
        )}
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.excel.fotoEntera")}</p>
        {conFiltro && <p className="mt-1 text-xs font-medium text-slate-600 dark:text-slate-300">{t("clientesVip.excel.noSeFiltra")}</p>}
      </div>

      {estado.tipo === "bajando" ? (
        <div className="mt-5" role="status" aria-live="polite">
          <div className="flex items-center justify-between gap-3">
            <p className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-200">
              <Loader2 size={15} className="shrink-0 animate-spin" />
              {estado.armando
                ? t("clientesVip.excel.armando")
                // El servidor ordena todo antes de mandar la primera fila: con muchos meses, unos segundos.
                : estado.filas === 0
                  ? t("clientesVip.excel.pidiendo")
                  : t("clientesVip.excel.bajando", { count: estado.filas, n: numero(estado.filas) })}
            </p>
            <button type="button" onClick={cancelar} className="btn-ghost shrink-0 text-xs">
              <X size={14} /> {t("clientesVip.excel.cancelar")}
            </button>
          </div>
          <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.excel.noCierres")}</p>
        </div>
      ) : estado.tipo !== "error" && (
        <button type="button" onClick={descargar} disabled={!!problema || !rango} className="mt-5 btn-primary text-sm">
          <Download size={15} /> {t("clientesVip.excel.boton")}
        </button>
      )}

      {estado.tipo === "listo" && (
        <div role="status" className="mt-4 flex gap-3 rounded-xl bg-emerald-50 p-4 text-sm text-emerald-900 dark:bg-emerald-900/30 dark:text-emerald-200">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
          <div>
            <p className="font-semibold">
              {t("clientesVip.excel.listo", { nombre: estado.nombre, mb: numero(estado.bytes / MB, estado.bytes < 10 * MB ? 1 : 0) })}
            </p>
            <p className="mt-0.5">
              {t("clientesVip.excel.seGuarda")}{" "}
              <a href={estado.url} download={estado.nombre} className="font-semibold underline">{t("clientesVip.excel.guardaloDesdeAca")}</a>.
            </p>
          </div>
        </div>
      )}

      {estado.tipo === "error" && (
        <div role="alert" className="mt-4 flex gap-3 rounded-xl bg-red-50 p-4 text-sm text-red-800 dark:bg-red-900/30 dark:text-red-200">
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <div>
            <p>{t(`clientesVip.excel.error.${estado.problema}`, { detalle: estado.detalle })}</p>
            <button type="button" onClick={descargar} className="mt-3 btn-primary text-sm">{t("clientesVip.excel.probarDeNuevo")}</button>
          </div>
        </div>
      )}
    </section>
  );
}
