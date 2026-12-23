"use client";
// Clientes VIP · Análisis (22/12/2026): para leer el mes. «¿Cómo nos fue?» y
// «¿Qué lo explica?» (con los bloques de la etapa 2 y su «Contra el año / el mes anterior»), y al final «Más del mes»,
// cerrado, con lo que antes estaba en el Detalle: todas las sucursales, dónde compran (el periodo de un mes viejo se
// pide recién al abrirlo), los indicadores del mes y el informe completo de Valentina con su memoria. Los desplegables
// abiertos quedan al ir a otra herramienta y volver. El aviso de la etapa 2 lo pone el marco (en todas las herramientas
// que la usan) y la barra fija lleva a cada una de las tres partes (PARTES, en lib/clientes-vip/herramientas.ts).
// Etapa 5 (23/12/2026): «Margen: ¿por qué cambió?» es el margen por artículo (MargenPorArticulo: un pedido más, /margen).
// Etapa 6: ¿Cómo nos fue? suma la tarjeta «Peso en la tienda» (con su ventana por categoría y sucursal) y la fila del
// total de la tienda, con el mismo pedido guardado que el Resumen.
import { Loader2 } from "lucide-react";
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import { CAJA, Dimensiones, Indicadores, InformeDelMes, MemoriaDeValentina } from "@/components/clientes-vip/Piezas";
import { ComoNosFue, Desplegable, NoSeFiltra, QueLoExplica, Seccion, TodasLasSucursales } from "@/components/clientes-vip/Gestion";
import { BloquesQueLoExplica, SubcategoriasDeDonde, TiposPorLoQueCompran } from "@/components/clientes-vip/Explicacion";
import { TarjetaDelPeso } from "@/components/clientes-vip/PesoEnLaTienda";
import { pesoDelMes } from "@/lib/clientes-vip/etapa6";
import SinInforme from "@/components/clientes-vip/SinInforme";
import MargenPorArticulo from "@/components/clientes-vip/MargenPorArticulo";
import { indicadoresDeLaSerie } from "@/lib/clientes-vip/filtro";
import { mesLargo, mesesHasta, numero } from "@/lib/clientes-vip/tipos";

// «Dónde compran» sale de los totales del mes, sin cliente.
const DONDE_NO_SE_FILTRA = "No se puede filtrar: «Dónde compran» sale de los totales del mes (por categoría, sucursal, canal y marca propia), que vienen sin cliente.";
const INFORME_NO_SE_FILTRA = "El informe de Valentina es de todos los VIP: no cambia con el filtro.";

export default function AnalisisVip() {
  const { t, g, viendo, exp, tablero, hay, mes, abiertos, cambiarAbierto, abrir, informe, prediccion, gDelFiltro,
          delMes, errorGestion, e6 } = useVip();
  // La venta de la tienda del mes del informe (y la del mismo mes del año anterior), si está: la fila del total. Con el
  // filtro también (antes decía «falta la venta de la tienda» al lado de la tarjeta que la mostraba), con «no se
  // filtra» en el nombre: la venta de la tienda viene sin cliente. Si un año vino con IVA y el otro sin IVA, no se pone
  // uno al lado del otro: lo dice.
  const pesoMeses = e6.peso.datos?.meses;
  const delMesDeLaTienda = g ? pesoDelMes(pesoMeses, g.mes) : null;
  const delAnioAnterior = delMesDeLaTienda && g ? pesoDelMes(pesoMeses, g.anterior) : null;
  const otroIva = !!delAnioAnterior && delAnioAnterior.con_iva !== delMesDeLaTienda?.con_iva;
  const tienda = delMesDeLaTienda ? {
    nombre: t(hay ? (delMesDeLaTienda.con_iva ? "clientesVip.etapa6.peso.totalNoSeFiltraConIva" : "clientesVip.etapa6.peso.totalNoSeFiltra")
      : (delMesDeLaTienda.con_iva ? "clientesVip.etapa6.peso.totalConIva" : "clientesVip.etapa6.peso.total")),
    ahora: delMesDeLaTienda.venta_tienda, antes: otroIva ? null : delAnioAnterior?.venta_tienda ?? null,
    variacion: otroIva ? null : delMesDeLaTienda.tienda_var_pct,
    sinComparar: otroIva ? t("clientesVip.etapa6.peso.sinComparar") : null,
  } : null;
  useAncla(!!g || !!tablero);
  const sinInforme = <SinInforme />;

  return (
    <div className="space-y-10">
      {!g && !errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}
      {g && (
        <div className={`space-y-10 transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
          {/* La venta esperada (el tramo punteado) es la de todos los VIP: con el filtro no va. */}
          <ComoNosFue g={g} onVerSucursales={tablero ? () => abrir("detalle-sucursales") : undefined}
                      esperada={g.filtro ? null : prediccion.suya?.venta ? prediccion.suya : prediccion.rapida}
                      peso={<TarjetaDelPeso g={g} />} tienda={tienda} />
          <QueLoExplica g={g} etapa2={<BloquesQueLoExplica v={exp} />} porTipo={<TiposPorLoQueCompran v={exp} />}
                        margen={<MargenPorArticulo g={g} />} />
        </div>
      )}

      {tablero?.ultimo_mes && (
        <Seccion id="mas-del-mes" titulo={t("clientesVip.herramientas.masDelMes")} frase={t("clientesVip.herramientas.masDelMesFrase")}>
          <div className="space-y-3">
            <Desplegable id="detalle-sucursales" titulo="Todas las sucursales" resumen={g ? (g.no_se_puede?.sucursales ? "no se filtran" : `${numero(g.sucursales.length)} sucursales`) : undefined}
                         abierto={abiertos.has("detalle-sucursales")} onCambio={cambiarAbierto("detalle-sucursales")}>
              <div className={`${CAJA} p-5`}>{g ? <TodasLasSucursales g={g} /> : sinInforme}</div>
            </Desplegable>

            <Desplegable id="detalle-donde" titulo="Dónde compran: categorías, sucursales, canales y marca propia"
                         resumen={hay ? "no se filtra" : mes ? `en ${mesLargo(mes)}` : "los últimos 3 meses contra los 3 de antes y el año anterior"}
                         abierto={abiertos.has("detalle-donde")} onCambio={cambiarAbierto("detalle-donde")}>
              {hay ? <NoSeFiltra titulo="Dónde compran" motivo={DONDE_NO_SE_FILTRA} /> : (
                <Dimensiones dims={mes && delMes?.mes === mes ? delMes.dimensiones : tablero.dimensiones} mes={mes}
                             cargando={!!mes && delMes?.mes !== mes}
                             subcategorias={(categoria) => <SubcategoriasDeDonde v={exp} categoria={categoria} />} />
              )}
            </Desplegable>

            <Desplegable id="detalle-indicadores" titulo="Indicadores del mes" resumen="contra el mes anterior y el año anterior"
                         abierto={abiertos.has("detalle-indicadores")} onCambio={cambiarAbierto("detalle-indicadores")}>
              {/* Con el filtro, de la serie del grupo (la del informe filtrado). */}
              {!hay ? <Indicadores meses={mesesHasta(tablero.meses, mes)} totalClientes={tablero.clientes} />
                : gDelFiltro?.filtro ? <Indicadores meses={mesesHasta(indicadoresDeLaSerie(gDelFiltro.serie), mes)} totalClientes={gDelFiltro.filtro.clientes} />
                : <div className={`${CAJA} p-5`}>{sinInforme}</div>}
            </Desplegable>

            <Desplegable id="detalle-informe" titulo="El informe de Valentina"
                         resumen={informe ? `completo, de ${mesLargo(informe.mes)}${hay ? " (de todos los VIP)" : ""}` : "todavía no publicó"}
                         abierto={abiertos.has("detalle-informe")} onCambio={cambiarAbierto("detalle-informe")}>
              {hay && <NoSeFiltra enLinea motivo={INFORME_NO_SE_FILTRA} />}
              <InformeDelMes informe={tablero.informe} ultimoMes={tablero.ultimo_mes} />
              <MemoriaDeValentina cuantas={tablero.memoria} />
            </Desplegable>
          </div>
        </Seccion>
      )}
    </div>
  );
}
