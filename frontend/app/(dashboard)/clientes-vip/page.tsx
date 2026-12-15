"use client";
// Clientes VIP (25/11/2026). Ivan: "dashboard con un agente que analice…
// prever el comportamiento futuro de los clientes VIP… tengo acceso yo y Emi
// Perdomo… que tenga permiso para ver la sección así se le da a un usuario".
// Ver: clientes_vip.view. Cargar: clientes_vip.cargar. El servidor:
// backend/app/services/clientes_vip.py.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, FileUp, Loader2, Lock, Star } from "lucide-react";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { Tablero } from "@/lib/clientes-vip/tipos";
import { mesLargo, mesesHasta } from "@/lib/clientes-vip/tipos";
import CargarArchivo from "@/components/clientes-vip/CargarArchivo";
import DescargarExcel from "@/components/clientes-vip/DescargarExcel";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import ValentinaEnClientesVip from "@/components/clientes-vip/ValentinaEnClientesVip";
import type { FiltroDeValentina } from "@/lib/api";
import {
  CAJA, Cargas, Dimensiones, GraficoVentas, Indicadores, InformeDelMes, LoQueViene, MemoriaDeValentina, Segmentos,
} from "@/components/clientes-vip/Piezas";

export default function ClientesVipPage() {
  const { t } = useTranslation();
  const { user } = useCurrentUser();
  const ve = hasPermission(user, "clientes_vip.view");
  const carga = ve && hasPermission(user, "clientes_vip.cargar");
  const [tablero, setTablero] = useState<Tablero | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(false);
  // «Descargar Excel» (09/12/2026): para quien ve la pantalla, cuando hay datos.
  const [bajandoExcel, setBajandoExcel] = useState(false);
  const [segmento, setSegmento] = useState<string | null>(null);
  // El mes que se mira (pedido #7, 15/12/2026: «ver los datos de enero nomás»); null = el último y todos los clientes.
  const [mes, setMes] = useState<string | null>(null);
  const [delMes, setDelMes] = useState<{ mes: string; dimensiones: Tablero["dimensiones"] } | null>(null);
  // Lo que dejó Valentina a la vista: la lista se vuelve a armar con eso (n cambia cada vez).
  const [deValentina, setDeValentina] = useState<{ n: number; buscar: string; orden: string }>({ n: 0, buscar: "", orden: "riesgo" });
  const lista = useRef<HTMLDivElement>(null);

  const traer = useCallback(() => {
    clientesVipApi.tablero()
      .then(({ data }) => { setTablero(data); setError(null); })
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el tablero.")));
  }, []);

  useEffect(() => { if (ve) traer(); }, [ve, traer]);

  // Lo de cada categoría, sucursal… del mes elegido.
  useEffect(() => {
    if (!mes) return;
    let vigente = true;
    clientesVipApi.periodo(mes)
      .then(({ data }) => { if (vigente) setDelMes(data); })
      .catch((e) => { if (vigente) setError(extractErrorDetail(e, "No se pudo traer ese mes.")); });
    return () => { vigente = false; };
  }, [mes]);


  if (user && !ve) {
    return (
      <div className={`${CAJA} p-8 max-w-lg mx-auto mt-10 text-center`}>
        <Lock className="mx-auto text-slate-400" size={22} />
        <p className="mt-3 text-sm text-slate-700 dark:text-slate-200">No tenés permiso para ver Clientes VIP.</p>
        <p className="mt-1 text-xs text-slate-500">Si lo necesitás, pedíselo a quien administra Core Tienda.</p>
      </div>
    );
  }

  const elegirSegmento = (s: string | null) => {
    setSegmento(s);
    if (s) lista.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="animate-fade-in w-full space-y-5">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <Star size={20} className="text-slate-400" />
          <div>
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Clientes VIP</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {tablero?.ultimo_mes
                ? mes
                  ? `Mirando ${mesLargo(mes)} (hay datos hasta ${mesLargo(tablero.ultimo_mes)}). Confidencial.`
                  : `Sus compras mes a mes, con datos hasta ${mesLargo(tablero.ultimo_mes)}. Confidencial.`
                : "Sus compras mes a mes. Confidencial."}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {tablero?.ultimo_mes && (
            <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <span>Mes</span>
              <select value={mes ?? ""} onChange={(e) => setMes(e.target.value || null)} aria-label="Elegir el mes que se mira"
                      className={`px-2 py-1.5 rounded-lg border bg-transparent text-sm ${mes ? "border-[#2a78d6] text-slate-900 dark:text-slate-100" : "border-slate-200 dark:border-slate-700"}`}>
                <option value="">Todos (el último: {mesLargo(tablero.ultimo_mes)})</option>
                {[...tablero.meses].reverse().map((m) => <option key={m.mes} value={m.mes}>{mesLargo(m.mes)}</option>)}
              </select>
            </label>
          )}
          {tablero?.ultimo_mes && !bajandoExcel && (
            <button onClick={() => setBajandoExcel(true)} className="btn-secondary flex items-center gap-2 text-sm">
              <Download size={15} /> {t("clientesVip.excel.boton")}
            </button>
          )}
          {carga && !cargando && (
            <button onClick={() => setCargando(true)} className="btn-primary flex items-center gap-2 text-sm">
              <FileUp size={15} /> Cargar archivo
            </button>
          )}
        </div>
      </div>

      {bajandoExcel && tablero?.ultimo_mes && (
        <DescargarExcel
          meses={tablero.meses.map((m) => m.mes)}
          ultimoMes={tablero.ultimo_mes}
          elegido={mes}
          onCerrar={() => setBajandoExcel(false)}
        />
      )}

      {cargando && (
        <CargarArchivo
          mesesCargados={tablero?.meses.map((m) => m.mes) ?? []}
          onCerrar={() => setCargando(false)}
          onCargado={traer}
        />
      )}

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}
      {!tablero && !error && <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

      {tablero && !tablero.ultimo_mes && !cargando && (
        <div className={`${CAJA} p-8 text-center`}>
          <p className="text-sm text-slate-700 dark:text-slate-200">Todavía no hay datos cargados.</p>
          <p className="mt-1 text-xs text-slate-500">
            {carga ? "Cargá el CSV (o el zip) de compras de los clientes VIP: se lee en tu computadora y se sube solo el resumen."
                   : "Cuando alguien cargue el archivo del mes, aparece acá."}
          </p>
          {carga && <button onClick={() => setCargando(true)} className="mt-4 btn-primary text-sm">Cargar archivo</button>}
        </div>
      )}

      {tablero?.ultimo_mes && mes && (
        <div role="status" className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#2a78d6]/40 bg-[#2a78d6]/5 px-4 py-2.5 text-sm text-slate-700 dark:text-slate-200">
          <span>Mostrando <strong className="font-semibold">{mesLargo(mes)}</strong>: los indicadores, dónde compraron y los clientes que compraron ese mes.</span>
          <button onClick={() => setMes(null)} className="text-sm underline text-slate-600 dark:text-slate-300">Ver todos los meses</button>
        </div>
      )}

      {tablero?.ultimo_mes && (
        <>
          <Indicadores meses={mesesHasta(tablero.meses, mes)} totalClientes={tablero.clientes} />
          <div className="grid lg:grid-cols-3 gap-5">
            <div className="lg:col-span-2"><GraficoVentas meses={tablero.meses} prediccion={tablero.prediccion} elegido={mes} onElegir={(m) => setMes(m === mes ? null : m)} /></div>
            <LoQueViene suya={tablero.prediccion_valentina} rapida={tablero.prediccion} ultimo={tablero.meses[tablero.meses.length - 1]} />
          </div>
          <InformeDelMes informe={tablero.informe} ultimoMes={tablero.ultimo_mes} />
          <MemoriaDeValentina cuantas={tablero.memoria} />
          <Segmentos segmentos={tablero.segmentos} elegido={segmento} onElegir={elegirSegmento} />
          <Dimensiones dims={mes && delMes?.mes === mes ? delMes.dimensiones : tablero.dimensiones} mes={mes}
                       cargando={!!mes && delMes?.mes !== mes} />
          <div ref={lista} className="scroll-mt-4"><ListaClientes key={deValentina.n} inicial={deValentina} segmento={segmento} onSegmento={setSegmento} ultimoMes={tablero.ultimo_mes} mes={mes} /></div>
          <Cargas cargas={tablero.cargas} />
        </>
      )}
      {/* Valentina (15/12/2026: en vez de Don Tino): contesta sobre su informe y filtra la lista. */}
      {tablero?.ultimo_mes && (
        <ValentinaEnClientesVip onFiltro={(f: FiltroDeValentina) => {
          setSegmento(f.segmento);
          // El mes también (en vivo: los indicadores, dónde compraron y la lista pasan a ese mes).
          setMes(f.mes ?? null);
          setDeValentina((v) => ({ n: v.n + 1, buscar: f.buscar, orden: f.orden }));
          setTimeout(() => lista.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
        }} />
      )}
    </div>
  );
}
