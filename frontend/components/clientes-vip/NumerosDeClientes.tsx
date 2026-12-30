"use client";
// Clientes VIP · Clientes: los indicadores de arriba (28/12/2026, tercera vuelta). Ivan: «En Clientes lo mismo, ¿por qué
// tiene que ser todo en lista? ¿no podemos crear cuadros con datos generalizados?».
//
// Desde el 30/12/2026 salen de las alertas (cada cliente contra su propia historia): cuántos hay, cuántos en alerta y
// cuánta plata dejan de gastar; cuántos en cada alerta; y cómo están los demás. Tocar uno deja la lista en esos clientes
// y tocarlo de nuevo lo saca. Los números de cada cuadro y los de la lista salen del mismo cálculo.
import { MATIZ_DEL_CLIENTE, MATIZ_DE_LA_ALERTA, TIPOS_DE_ALERTA, plataDe, type EstadoDelCliente } from "@/lib/clientes-vip/alertas";
import { numero } from "@/lib/clientes-vip/tipos";
import { SinAlertas } from "./Alertas";
import { Estimacion } from "./Gestion";
import { CAJA } from "./Piezas";
import { llevarA, useVip } from "./ProveedorVip";
import { Indicador } from "./Tablero";

const K = "clientesVip.alertas";
/** Los que no están en alerta, del que hay que mirar al que va mejor. */
const LOS_DEMAS: EstadoDelCliente[] = ["su_pausa", "baja", "estable", "crece", "nuevo"];

export default function NumerosDeClientes() {
  const { t, alertas, hay, lista, setLista } = useVip();
  const x = alertas.datos?.totales;
  if (!x) return <div className={`${CAJA} p-5`}><SinAlertas /></div>;
  const elegir = (que: string) => {
    setLista((antes) => ({ ...antes, alerta: antes.alerta === que ? null : que, orden: "alerta" }));
    if (lista.alerta !== que) llevarA("lista");
  };
  const ayuda = (que: string) => t(lista.alerta === que ? `${K}.sacar` : `${K}.verEnLaLista`);
  return (
    <div className={`space-y-3 transition-opacity ${alertas.alDia ? "" : "opacity-60"}`}>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Indicador acento="magenta" etiqueta={t(hay ? "clientesVip.tablero.clientes.totalDelGrupo" : "clientesVip.tablero.clientes.total")} valor={numero(x.clientes)}
                   contexto={t(`${K}.conCompras`)} />
        <Indicador acento="rojo" etiqueta={t(`${K}.enAlerta`)} valor={numero(x.alerta.clientes)} activo={lista.alerta === "todas"} ayuda={ayuda("todas")} onClick={() => elegir("todas")}
                   contexto={t(`${K}.deTantos`, { de: numero(x.clientes), pct: numero((100 * x.alerta.clientes) / Math.max(1, x.clientes), 1) })} />
        <Indicador acento="naranja" etiqueta={t(`${K}.dejanDeGastar`)} valor={plataDe(x.alerta)} derecha={<Estimacion />} contexto={t(`${K}.porMesEstimado`)} />
      </div>
      <div role="group" aria-label={t(`${K}.porAlerta`)} className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {TIPOS_DE_ALERTA.map((q) => (
          <Indicador key={q} compacto acento={MATIZ_DE_LA_ALERTA[q]} etiqueta={t(`${K}.tipo.${q}`)} valor={numero(x.tipos[q].clientes)}
                     contexto={t(`${K}.plataPorMes`, { plata: plataDe(x.tipos[q]) })} activo={lista.alerta === q} ayuda={ayuda(q)} onClick={() => elegir(q)} />
        ))}
      </div>
      <div role="group" aria-label={t(`${K}.losDemas`)} className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {LOS_DEMAS.filter((e) => x.estados[e] > 0).map((e) => (
          <Indicador key={e} compacto acento={MATIZ_DEL_CLIENTE[e]} etiqueta={t(`${K}.estado.${e}`)} valor={numero(x.estados[e])}
                     activo={lista.alerta === `est:${e}`} ayuda={ayuda(`est:${e}`)} onClick={() => elegir(`est:${e}`)} />
        ))}
      </div>
    </div>
  );
}
