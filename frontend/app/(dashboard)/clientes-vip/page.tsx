"use client";
// Clientes VIP (25/11/2026). Ivan: "dashboard con un agente que analice…
// prever el comportamiento futuro de los clientes VIP… tengo acceso yo y Emi
// Perdomo… que tenga permiso para ver la sección así se le da a un usuario".
// Ver: clientes_vip.view. Cargar: clientes_vip.cargar. El servidor:
// backend/app/services/clientes_vip.py.
//
// Desde el 20/12/2026 es el informe del mes para la gerencia (Emilia, con el OK
// de Ivan): un resumen y tres preguntas — ¿Cómo nos fue? ¿Qué lo explica? ¿Qué
// podemos hacer? — y todo lo demás cerrado en el Detalle (la lista y la ficha
// de cada cliente, el informe completo de Valentina, las definiciones y la
// calidad de los datos, que además avisa arriba de todo). Los números del
// informe: /clientes-vip/gestion (backend/app/services/clientes_vip_gestion.py).
//
// Desde el 21/12/2026, la etapa 2 (productos y subcategorías): se pide a la vez,
// ya armada por el servidor (/clientes-vip/gestion/explicacion), y se reparte en
// «¿Qué lo explica?», «¿Qué podemos hacer?» y el Detalle. Mientras se arma, lo
// de la etapa 1 se ve igual y arriba se avisa. Ver components/clientes-vip/Explicacion.tsx.
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Download, FileUp, Loader2, Lock, Star } from "lucide-react";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { clientesVipApi } from "@/lib/api";
import { extractErrorDetail } from "@/lib/errors";
import type { Tablero } from "@/lib/clientes-vip/tipos";
import { claveDelInforme, informeAMostrar, type Gestion } from "@/lib/clientes-vip/gestion";
import { mesLargo, mesesHasta, numero } from "@/lib/clientes-vip/tipos";
import CargarArchivo from "@/components/clientes-vip/CargarArchivo";
import DescargarExcel from "@/components/clientes-vip/DescargarExcel";
import ListaClientes, { FichaCliente } from "@/components/clientes-vip/ListaClientes";
import ValentinaEnClientesVip from "@/components/clientes-vip/ValentinaEnClientesVip";
import type { FiltroDeValentina } from "@/lib/api";
import {
  CAJA, Cargas, Dimensiones, Indicadores, InformeDelMes, MemoriaDeValentina, Segmentos,
} from "@/components/clientes-vip/Piezas";
import {
  AcaVa, BandaDeCalidad, ComoNosFue, Desplegable, Estimacion, Glosario, PanelDeCalidad, QueHacemos, QueLoExplica, Resumen,
  Seccion, SucursalPrincipal, TablaDeExpuestos, TodasLasSucursales,
} from "@/components/clientes-vip/Gestion";
import {
  AvisoDeLaExplicacion, BloquesQueHacemos, BloquesQueLoExplica, CalidadEtapa2, DefinicionesEtapa2, MicrosegmentosPorTipo,
  SubcategoriasDeDonde, TiposPorLoQueCompran, useExplicacion,
} from "@/components/clientes-vip/Explicacion";

// Un solo nombre para cada parte (en la barra, en el Resumen y en la sección).
const PARTES = [
  ["resumen", "Resumen"], ["como-nos-fue", "¿Cómo nos fue?"], ["que-lo-explica", "¿Qué lo explica?"],
  ["que-hacemos", "¿Qué podemos hacer?"], ["detalle", "Detalle"],
] as const;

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
  // El informe del mes (20/12/2026). Se pide a la vez que el tablero, sin esperarlo (revisión del 21/12/2026: uno
  // detrás del otro, la pantalla tardaba los dos pedidos sumados). `version` sube con cada carga y con «Reintentar»,
  // para volver a pedirlo. Cada respuesta queda con el pedido que contesta (revisión final del 21/12/2026: si fallaba
  // octubre, quedaba noviembre bajo el título de octubre); qué se muestra: `informeAMostrar`.
  const [ok, setOk] = useState<{ clave: string; g: Gestion } | null>(null);
  const [fallo, setFallo] = useState<{ clave: string; texto: string; sinDatos: boolean } | null>(null);
  const [version, setVersion] = useState(0);
  const [abiertos, setAbiertos] = useState<Set<string>>(() => new Set());
  const [ficha, setFicha] = useState<number | null>(null);

  const traer = useCallback(() => {
    clientesVipApi.tablero()
      .then(({ data }) => { setTablero(data); setError(null); })
      .catch((e) => setError(extractErrorDetail(e, "No se pudo traer el tablero.")));
  }, []);
  const despuesDeCargar = useCallback(() => { traer(); setVersion((v) => v + 1); }, [traer]);

  useEffect(() => { if (ve) traer(); }, [ve, traer]);

  useEffect(() => {
    if (!ve) return;
    let vigente = true;
    const pedido = claveDelInforme(mes, version);
    clientesVipApi.gestion(mes)
      .then(({ data }) => { if (vigente) { setOk({ clave: pedido, g: data }); setFallo(null); } })
      .catch((e) => {
        if (!vigente) return;
        // Un 404 sin mes puede ser «no hay nada cargado» (eso lo dice el tablero) o no: lo decide `informeAMostrar`.
        const sinDatos = !mes && (e as { response?: { status?: number } } | null)?.response?.status === 404;
        setFallo({ clave: pedido, texto: extractErrorDetail(e, "No se pudo armar el informe del mes."), sinDatos });
      });
    return () => { vigente = false; };
  }, [ve, mes, version]);

  // Lo de cada categoría, sucursal… del mes elegido.
  useEffect(() => {
    if (!mes) return;
    let vigente = true;
    clientesVipApi.periodo(mes)
      .then(({ data }) => { if (vigente) setDelMes(data); })
      .catch((e) => { if (vigente) setError(extractErrorDetail(e, "No se pudo traer ese mes.")); });
    return () => { vigente = false; };
  }, [mes]);

  const cambiar = useCallback((id: string) => (abierto: boolean) => {
    setAbiertos((antes) => {
      const n = new Set(antes);
      if (abierto) n.add(id); else n.delete(id);
      return n;
    });
  }, []);
  // Abre un bloque del Detalle y lo lleva a la vista (o a lo de adentro que se pida).
  const abrir = useCallback((id: string, hasta?: () => HTMLElement | null) => {
    setAbiertos((antes) => new Set(antes).add(id));
    setTimeout(() => (hasta?.() ?? document.getElementById(id))?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
  }, []);

  // La etapa 2 (productos y subcategorías) del mes que se mira: el elegido o el último cargado.
  const exp = useExplicacion(ve ? (mes ?? tablero?.ultimo_mes ?? ok?.g.ultimo_mes ?? null) : null, version);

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
    if (s) abrir("detalle-clientes", () => lista.current);
  };
  // Mientras llega el informe de otro mes, el de antes queda a la vista, más tenue (`viendo`: llegó el que se pidió).
  // Si el que se pidió falló, solo el error. Sin el tablero (falló o tarda), el informe que llegó se muestra igual.
  const { g, alDia: viendo, error: errorGestion } =
    informeAMostrar(claveDelInforme(mes, version), ok, fallo, tablero ? tablero.ultimo_mes : undefined);
  const ultimoMes = tablero?.ultimo_mes ?? g?.ultimo_mes ?? null;
  // Vuelve a pedir lo que falta: el tablero si no llegó y el informe si falló o no llegó.
  const reintentar = () => {
    if (!tablero) {
      setError(null);
      traer();
    }
    if (errorGestion || !g) setVersion((v) => v + 1);
  };
  const botonReintentar = (
    <button type="button" onClick={reintentar} className="font-medium underline underline-offset-2">Reintentar</button>
  );
  const informe = tablero?.informe ?? null;
  const prediccion = { suya: tablero?.prediccion_valentina ?? null, rapida: tablero?.prediccion ?? null };
  // Lo del Detalle que sale del informe del mes, mientras llega o si no se pudo armar.
  const sinInforme = (
    <p className="text-sm text-slate-500 dark:text-slate-400">
      {errorGestion ? "Sale del informe del mes, que no se pudo armar." : "Armando el informe del mes…"}
    </p>
  );

  return (
    <div className="animate-fade-in w-full space-y-5">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3 min-w-0">
          <Star size={20} className="shrink-0 text-slate-400" />
          <div className="min-w-0">
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Clientes VIP</h1>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {ultimoMes
                ? `Informe de ${mesLargo(mes ?? ultimoMes)} para la gerencia${mes ? ` (hay datos hasta ${mesLargo(ultimoMes)})` : ""}. Confidencial.`
                : "Sus compras mes a mes. Confidencial."}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {tablero?.ultimo_mes && (
            <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <span>Mes</span>
              <select value={mes ?? ""} onChange={(e) => setMes(e.target.value || null)} aria-label="Elegir el mes del informe"
                      className={`px-2 py-1.5 rounded-lg border bg-transparent text-sm ${mes ? "border-[#2a78d6] text-slate-900 dark:text-slate-100" : "border-slate-200 dark:border-slate-700"}`}>
                {/* Vacío: el informe del último mes y la lista con todos los clientes; un mes: solo los que compraron ese mes. */}
                <option value="">Último mes (lista con todos los clientes)</option>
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
          onCargado={despuesDeCargar}
        />
      )}

      {/* Si el tablero falla, el informe del mes que ya llegó se ve igual (revisión final del 21/12/2026: quedaba solo
          esta línea, sin forma de reintentar); lo que falta es el Detalle, que sale del tablero. */}
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
          {!tablero && g && " El informe del mes está abajo; el Detalle (la lista de clientes, la ficha de cada uno y las cargas) vuelve cuando se pueda traer."}
          {!tablero && <> {botonReintentar}</>}
        </p>
      )}
      {!tablero && !error && !g && <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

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
          <span>Mirando el informe de <strong className="font-semibold">{mesLargo(mes)}</strong>; la lista del Detalle muestra los clientes que compraron ese mes.</span>
          <button onClick={() => setMes(null)} className="text-sm underline text-slate-600 dark:text-slate-300">Volver al último</button>
        </div>
      )}

      {(tablero?.ultimo_mes || g) && (
        <>
          {/* Solo la del mes que se mira: mientras llega otro, sus avisos se leerían como de ese. */}
          {g && viendo && <BandaDeCalidad g={g} onVer={tablero ? () => abrir("detalle-calidad") : undefined} />}
          {g && viendo && <AvisoDeLaExplicacion v={exp} puedeRearmar={carga} />}

          {g && (
            <nav aria-label="Partes del informe"
                 className="sticky top-0 z-20 -mx-3 flex gap-1.5 overflow-x-auto bg-slate-50/90 px-3 py-2 backdrop-blur dark:bg-slate-950/90 sm:-mx-5 sm:px-5 lg:-mx-6 lg:px-6">
              {PARTES.filter(([id]) => tablero || id !== "detalle").map(([id, nombre]) => (
                <a key={id} href={`#${id}`}
                   className="shrink-0 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800">
                  {nombre}
                </a>
              ))}
            </nav>
          )}

          {/* Si el informe del mes no llega (tarda o falla), el Detalle de abajo sigue: la lista, la ficha, el informe de Valentina y las cargas salen del tablero. */}
          {errorGestion && (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50/60 px-4 py-3 text-sm text-red-800 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-300">
              {errorGestion}{tablero ? " El Detalle de abajo (la lista de clientes, la ficha de cada uno, el informe de Valentina y las cargas) sigue disponible." : ""} {botonReintentar}
            </div>
          )}
          {!g && !errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

          <div className="space-y-10">
            {g && (
              <div className={`space-y-10 transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
                <Resumen g={g} />
                <ComoNosFue g={g} onVerSucursales={tablero ? () => abrir("detalle-sucursales") : undefined}
                            esperada={prediccion.suya?.venta ? prediccion.suya : prediccion.rapida} />
                <QueLoExplica g={g} etapa2={<BloquesQueLoExplica v={exp} />} porTipo={<TiposPorLoQueCompran v={exp} />} />
                <QueHacemos g={g} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                            etapa2={<BloquesQueHacemos v={exp} />} />
              </div>
            )}

            {tablero?.ultimo_mes && (
              <Seccion id="detalle" titulo="Detalle" frase="Lo demás, cerrado: abrí lo que necesites.">
                <div className="space-y-3">
                  <Desplegable id="detalle-sucursales" titulo="Todas las sucursales" resumen={g ? `${numero(g.sucursales.length)} sucursales` : undefined}
                               abierto={abiertos.has("detalle-sucursales")} onCambio={cambiar("detalle-sucursales")}>
                    <div className={`${CAJA} p-5`}>{g ? <TodasLasSucursales g={g} /> : sinInforme}</div>
                  </Desplegable>

                  {/* Lo que antes estaba a la vista (pestañas Categorías, Sucursales, Canales y Marca propia), con su propio título. */}
                  <Desplegable id="detalle-donde" titulo="Dónde compran: categorías, sucursales, canales y marca propia"
                               resumen={mes ? `en ${mesLargo(mes)}` : "los últimos 3 meses contra los 3 de antes y el año anterior"}
                               abierto={abiertos.has("detalle-donde")} onCambio={cambiar("detalle-donde")}>
                    <Dimensiones dims={mes && delMes?.mes === mes ? delMes.dimensiones : tablero.dimensiones} mes={mes}
                                 cargando={!!mes && delMes?.mes !== mes}
                                 subcategorias={(categoria) => <SubcategoriasDeDonde v={exp} categoria={categoria} />} />
                  </Desplegable>

                  <Desplegable id="detalle-indicadores" titulo="Indicadores del mes" resumen="contra el mes anterior y el año anterior"
                               abierto={abiertos.has("detalle-indicadores")} onCambio={cambiar("detalle-indicadores")}>
                    <Indicadores meses={mesesHasta(tablero.meses, mes)} totalClientes={tablero.clientes} />
                  </Desplegable>

                  <Desplegable id="detalle-microsegmentos" titulo="Microsegmentos, tendencia, edad y sucursal principal"
                               resumen={`${numero(tablero.clientes)} clientes`}
                               abierto={abiertos.has("detalle-microsegmentos")} onCambio={cambiar("detalle-microsegmentos")}>
                    <div>
                      <Segmentos segmentos={tablero.segmentos} elegido={segmento} onElegir={elegirSegmento} />
                      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">El estado de hoy de cada cliente y cómo vienen sus últimos 3 meses contra los 3 de antes. Tocá uno para ver sus clientes.</p>
                    </div>
                    <div className={`${CAJA} p-5`}>{g ? <SucursalPrincipal g={g} /> : sinInforme}</div>
                    <div className={`${CAJA} p-5`}><MicrosegmentosPorTipo v={exp} /></div>
                    <AcaVa titulo="Edad y sexo, y el filtro de todo el informe" falta="el sexo y la fecha de nacimiento de cada cliente"
                           quien="el CRM (Loyalty)"
                           cuando="Con eso llegan el perfil por edad y sexo, el filtro de todo el informe (sexo, edad, sucursal principal, canal, estado, nivel de gasto y tipo de cliente) y comparar dos grupos lado a lado." />
                  </Desplegable>

                  <Desplegable id="detalle-clientes" titulo="Clientes con más venta expuesta"
                               resumen={g?.expuestos.length ? `los ${g.expuestos.length} primeros y la lista completa` : "la lista completa"}
                               abierto={abiertos.has("detalle-clientes")} onCambio={cambiar("detalle-clientes")}>
                    <div className={`${CAJA} p-5`}>
                      <div className="mb-3 flex items-start justify-between gap-3">
                        <p className="text-xs text-slate-500 dark:text-slate-400">Lo que compran por trimestre × su probabilidad de abandono. Tocá un número de cliente para ver su ficha.</p>
                        <Estimacion />
                      </div>
                      {!g ? sinInforme : g.expuestos.length
                        ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
                        : <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente.</p>}
                    </div>
                    <div ref={lista} className="scroll-mt-20">
                      <ListaClientes key={deValentina.n} inicial={deValentina} segmento={segmento} onSegmento={setSegmento}
                                     ultimoMes={tablero.ultimo_mes} mes={mes} queMideElRiesgo={g?.definiciones.riesgo} />
                    </div>
                  </Desplegable>

                  <Desplegable id="detalle-informe" titulo="El informe de Valentina"
                               resumen={informe ? `completo, de ${mesLargo(informe.mes)}` : "todavía no publicó"}
                               abierto={abiertos.has("detalle-informe")} onCambio={cambiar("detalle-informe")}>
                    <InformeDelMes informe={tablero.informe} ultimoMes={tablero.ultimo_mes} />
                    <MemoriaDeValentina cuantas={tablero.memoria} />
                  </Desplegable>

                  <Desplegable id="detalle-definiciones" titulo="Definiciones" resumen="qué quiere decir cada cosa y cada regla"
                               abierto={abiertos.has("detalle-definiciones")} onCambio={cambiar("detalle-definiciones")}>
                    <div className={`${CAJA} p-5`}>{g ? <Glosario g={g} /> : sinInforme}</div>
                    {exp.informe && <div className={`${CAJA} p-5`}><DefinicionesEtapa2 v={exp} /></div>}
                  </Desplegable>

                  <Desplegable id="detalle-calidad" titulo="Calidad de los datos"
                               resumen={g ? (g.calidad.avisos.length ? `${g.calidad.avisos.length} ${g.calidad.avisos.length === 1 ? "aviso" : "avisos"}` : "sin avisos") : "las cargas"}
                               abierto={abiertos.has("detalle-calidad")} onCambio={cambiar("detalle-calidad")}>
                    <div className={`${CAJA} p-5`}>{g ? <PanelDeCalidad g={g} informe={informe} /> : sinInforme}</div>
                    <div className={`${CAJA} p-5`}><CalidadEtapa2 v={exp} puedeRearmar={carga} /></div>
                    <Cargas cargas={tablero.cargas} />
                  </Desplegable>
                </div>
              </Seccion>
            )}
          </div>
        </>
      )}

      {ficha !== null && ultimoMes && (
        <FichaCliente id={ficha} ultimoMes={ultimoMes} queMideElRiesgo={g?.definiciones.riesgo} onCerrar={() => setFicha(null)} />
      )}
      {/* Valentina (15/12/2026: en vez de Don Tino): contesta sobre su informe y filtra la lista. */}
      {tablero?.ultimo_mes && (
        <ValentinaEnClientesVip onFiltro={(f: FiltroDeValentina) => {
          setSegmento(f.segmento);
          // El mes también (en vivo: el informe, dónde compraron y la lista pasan a ese mes).
          setMes(f.mes ?? null);
          setDeValentina((v) => ({ n: v.n + 1, buscar: f.buscar, orden: f.orden }));
          abrir("detalle-clientes", () => lista.current);
        }} />
      )}
    </div>
  );
}
