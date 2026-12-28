"use client";
// Clientes VIP · Clientes: los indicadores de arriba (28/12/2026, tercera vuelta). Ivan: «En Clientes lo mismo, ¿por qué
// tiene que ser todo en lista? ¿no podemos crear cuadros con datos generalizados?». Una fila con lo general (cuántos
// clientes hay en el grupo que se mira, la venta expuesta que suman los más expuestos y cuántos tienen alto riesgo de
// abandono) y otra con cuántos hay en cada estado, cada uno con su color (el mismo de la lista y del perfil). Tocar un
// estado filtra la lista por ese estado (es el filtro general de arriba: vale para todas las herramientas); tocarlo de
// nuevo lo saca.
//
// Todo sale de lo que la pantalla ya trae (el perfil del mes y el informe, que el proveedor pide al entrar): ningún
// pedido nuevo. Lo puro y probado, en lib/clientes-vip/tablero.ts (indicadoresDeClientes).
import { ESTADOS, etiquetaEn } from "@/lib/clientes-vip/filtro";
import { indicadoresDeClientes } from "@/lib/clientes-vip/tablero";
import { numero, plata } from "@/lib/clientes-vip/tipos";
import { Estimacion } from "./Gestion";
import { useVip } from "./ProveedorVip";
import { Indicador } from "./Tablero";

const K = "clientesVip.tablero.clientes";

/** El valor corto de un estado («en_riesgo») a partir de su nombre («En riesgo»), para el filtro general. */
function claveDelEstado(nombre: string): string | null {
  return Object.entries(ESTADOS).find(([, n]) => n === nombre)?.[0] ?? null;
}

export default function NumerosDeClientes() {
  const { t, g, perfilAlDia, perfil, filtro, hay, setFiltro } = useVip();
  // El perfil del pedido de ahora; mientras llega el de otro filtro, el de antes (los números no saltan a vacío).
  const datos = (perfilAlDia ?? perfil)?.datos ?? null;
  const x = indicadoresDeClientes({ perfil: datos?.perfil ?? null, g });
  if (x.total === null && !x.expuesta && !x.riesgoAlto) return null;
  const alto = g ? Math.round(100 * (g.predicciones?.umbral_alto ?? g.definiciones.riesgo_alto)) : null;
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {x.total !== null && (
          <Indicador acento="magenta" etiqueta={t(hay ? `${K}.totalDelGrupo` : `${K}.total`)} valor={numero(x.total)}
                     contexto={datos?.filtro.sobre ?? t(`${K}.totalNota`)} />
        )}
        {x.expuesta && (
          <Indicador acento="naranja" etiqueta={t(`${K}.expuesta`)} valor={plata(x.expuesta.total)} derecha={<Estimacion />}
                     contexto={t(`${K}.expuestaNota`, { n: numero(x.expuesta.clientes) })} />
        )}
        {g && (
          <Indicador acento="rojo" etiqueta={t(`${K}.riesgoAlto`)} valor={x.riesgoAlto ? numero(x.riesgoAlto.clientes) : "—"} derecha={<Estimacion />}
                     contexto={!x.riesgoAlto ? t(`${K}.sinRiesgo`)
                       : x.riesgoAlto.venta3m === null ? t(`${K}.riesgoAltoDelGrupo`, { pct: alto })
                       : t(`${K}.riesgoAltoNota`, { pct: alto, plata: plata(x.riesgoAlto.venta3m) })} />
        )}
      </div>
      {x.estados.length > 0 && (
        <div role="group" aria-label={t(`${K}.porEstado`)} className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {x.estados.map((e) => {
            const clave = claveDelEstado(e.estado);
            const activo = !!clave && filtro.estado === clave;
            const nombre = etiquetaEn(t, e.estado);
            return (
              <Indicador key={e.estado} compacto acento={e.matiz} etiqueta={nombre} valor={numero(e.clientes)}
                         contexto={e.pct === null ? null : t(`${K}.delGrupo`, { pct: numero(e.pct, 1) })}
                         activo={clave ? activo : undefined}
                         ayuda={clave ? t(activo ? `${K}.sacarFiltro` : `${K}.filtrar`, { estado: nombre }) : undefined}
                         onClick={clave ? () => setFiltro({ ...filtro, estado: activo ? null : clave }) : undefined} />
            );
          })}
        </div>
      )}
    </div>
  );
}
