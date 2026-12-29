"use client";
// Clientes VIP: elegir qué columna del archivo es cada dato, cuando el lector
// no las reconoce todas o tiene dudas (lib/clientes-vip/columnas.ts), o cuando
// quien carga quiere cambiarlas. Ivan (15/12/2026): «lo ideal es que pueda
// venir alguien con el formato que quiera y subir el excel, el csv o lo que
// sea que tenga… nos complica que tenga que pasarte a vos las cosas». Cada
// dato tiene un desplegable con las columnas del archivo (y un ejemplo de la
// primera fila), con la mejor suposición ya elegida. «Leer con estas
// columnas» vuelve a leer el archivo con ese mapa (CargarArchivo.tsx).
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Campo, Duda, Mapa, PedidoDeColumnas } from "@/lib/clientes-vip/columnas";
import { claveDelMes, IMPRESCINDIBLES, mesesParaElegir, mesFijoDe } from "@/lib/clientes-vip/columnas";
import { mesLargo } from "@/lib/clientes-vip/tipos";

/** `clave`: el nombre en clientesVip (es, en y pt), para los datos nuevos de la etapa 5. */
type Dato = { campo: Campo; nombre: string; clave?: string };

const PRINCIPALES: Dato[] = [
  { campo: "id_cliente", nombre: "Número de cliente" },
  { campo: "fecha", nombre: "Fecha de la compra" },
  { campo: "venta_neta_sin_iva", nombre: "Venta sin IVA" },
  { campo: "id_ticket", nombre: "Ticket o comprobante" },
  // 29/12/2026: para un archivo ya sumado por cliente. Se muestra solo si no se eligió el ticket.
  { campo: "compras", nombre: "Cantidad de compras", clave: "clientesVip.carga.campo.compras" },
  { campo: "margen_neto_sin_iva", nombre: "Margen sin IVA" },
  // Etapa 5: con «No la tengo» en el margen, el margen de cada línea sale de venta − este costo (el margen por artículo).
  // A la vista (29/12/2026): Ivan quiere el margen cruzando la venta con el costo, y estaba adentro del desplegable.
  { campo: "costo", nombre: "Costo sin IVA de la línea", clave: "clientesVip.carga.campo.costo" },
  { campo: "unidades", nombre: "Unidades" },
  { campo: "sucursal", nombre: "Sucursal" },
  { campo: "canal", nombre: "Canal" },
  { campo: "categoria", nombre: "Categoría" },
];

const DEL_DETALLE: Dato[] = [
  { campo: "sku", nombre: "Código del producto (SKU)" },
  { campo: "producto", nombre: "Producto" },
  { campo: "subcategoria", nombre: "Subcategoría" },
  { campo: "marca", nombre: "Marca" },
  { campo: "marca_propia", nombre: "Marca propia (sí o no)" },
];

/** Qué pasa si un dato queda en «No la tengo» (lo mismo que hace lib/clientes-vip/resumen.ts). */
export const SIN_LA_COLUMNA: Partial<Record<Campo, string>> = {
  id_ticket: "Sin ticket, una compra es lo que un cliente compró el mismo día, en la misma sucursal y por el mismo canal.",
  margen_neto_sin_iva: "Sin margen, va en 0.",
  unidades: "Sin unidades, van en 0.",
  sucursal: "Sin sucursal, todo va a «Sin sucursal».",
  canal: "Sin canal, todo va a «Sin clasificar».",
  categoria: "Sin categoría, todo va a «Sin categoría».",
  marca_propia: "Sin marca propia, la venta va a «Sin dato».",
};

/** Lo mismo, según lo que sí se eligió: sin margen pero con el costo, sale de la cuenta; sin ticket pero con la cantidad
 *  de compras, se cuentan esas. La clave de la traducción o el texto fijo; null si no hay nada que decir. */
export function sinLaColumna(campo: Campo, mapa: Mapa): { clave: string } | { texto: string } | null {
  if (campo === "margen_neto_sin_iva" && mapa.costo) return { clave: "clientesVip.carga.margenDelCosto" };
  if (campo === "id_ticket" && mapa.compras) return { clave: "clientesVip.carga.comprasDeLaColumna" };
  const texto = SIN_LA_COLUMNA[campo];
  return texto ? { texto } : null;
}

const DUDOSA: Partial<Record<Campo, string>> = {
  id_cliente: "¿Es el número del cliente? Tiene que ser un número, no el nombre.",
  id_ticket: "¿Es el número de cada ticket? Si dice cuántas compras hizo, elegí «No la tengo» y ponela en «Cantidad de compras».",
  fecha: "¿Es la fecha de la compra? Si es solo el día del mes, no sirve.",
  venta_neta_sin_iva: "No dice si es con o sin IVA: confirmá que es sin IVA.",
  // «Departamento» (revisión del 15/12/2026): puede ser Montevideo o Canelones, no la categoría.
  categoria: "¿Es la categoría de los productos? Si es el departamento del país (Montevideo, Canelones…), elegí «No la tengo».",
};

function textoDeDuda(campo: Campo, duda: Duda): string {
  if (duda === "empate") return "Hay más de una columna que puede ser esta: fijate cuál.";
  if (duda === "conIva") return "Esta incluye IVA: si el archivo trae una sin IVA, elegí esa.";
  return DUDOSA[campo] ?? "";
}

/** El desplegable de un dato: las columnas del archivo, con un ejemplo de cada una. */
function Selector({ dato, pedido, mapa, onElegir }: {
  dato: Dato; pedido: PedidoDeColumnas; mapa: Mapa; onElegir: (campo: Campo, clave: string) => void;
}) {
  const { t } = useTranslation();
  const { campo } = dato;
  const elegida = mapa[campo] ?? "";
  const falta = elegida ? null : sinLaColumna(campo, mapa);
  const imprescindible = IMPRESCINDIBLES.includes(campo);
  const duda = pedido.dudas[campo];
  // La duda es de la columna que se había sugerido: si se elige otra, ya no se muestra.
  const aviso = duda && elegida && elegida === pedido.sugerido[campo] ? textoDeDuda(campo, duda) : "";
  return (
    <label className="block text-sm">
      <span className="block mb-1 font-medium text-slate-700 dark:text-slate-200">
        {dato.clave ? t(dato.clave) : dato.nombre}
        {imprescindible && <span className="text-red-600 dark:text-red-400" aria-hidden> *</span>}
      </span>
      <select value={elegida} onChange={(e) => onElegir(campo, e.target.value)} className="input py-2 w-full"
              aria-invalid={imprescindible && !elegida}>
        <option value="">{imprescindible ? "Elegí una columna" : "No la tengo"}</option>
        {pedido.columnas.map((c) => (
          <option key={c.clave} value={c.clave}>{c.ejemplo ? `${c.nombre} (ej.: ${c.ejemplo})` : c.nombre}</option>
        ))}
        {/* Un archivo de un solo mes, sin la fecha de cada compra (29/12/2026, el Excel de noviembre). */}
        {campo === "fecha" && (
          <optgroup label={t("clientesVip.carga.sinFecha.grupo")}>
            {mesesParaElegir(new Date()).map((m) => (
              <option key={m} value={claveDelMes(m)}>{t("clientesVip.carga.sinFecha.esTodoDe", { mes: mesLargo(m) })}</option>
            ))}
          </optgroup>
        )}
      </select>
      {campo === "fecha" && mesFijoDe(mapa) && (
        <span className="mt-1 block text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.carga.sinFecha.queCambia")}</span>
      )}
      {aviso && <span className="mt-1 block text-xs text-amber-700 dark:text-amber-400">{aviso}</span>}
      {!elegida && imprescindible && <span className="mt-1 block text-xs text-red-700 dark:text-red-400">Sin este dato no se puede cargar.</span>}
      {!imprescindible && falta && (
        <span className="mt-1 block text-xs text-slate-500 dark:text-slate-400">{"clave" in falta ? t(falta.clave) : falta.texto}</span>
      )}
    </label>
  );
}

export default function ElegirColumnas({
  nombreArchivo, pedido, cambiar, onLeer, onOtro,
}: {
  nombreArchivo: string;
  pedido: PedidoDeColumnas;
  /** Lo pidió quien carga («Cambiar columnas»), no el lector. */
  cambiar: boolean;
  onLeer: (mapa: Mapa) => void;
  onOtro: () => void;
}) {
  const [mapa, setMapa] = useState<Mapa>(pedido.sugerido);
  const listo = IMPRESCINDIBLES.every((c) => mapa[c]);
  const porLugar = pedido.columnas.some((c) => c.clave.startsWith("#"));
  const donde = pedido.archivo && pedido.archivo !== nombreArchivo ? `«${nombreArchivo}» (${pedido.archivo})` : `«${nombreArchivo}»`;
  const encontrados = DEL_DETALLE.filter((d) => mapa[d.campo]).length;

  function elegir(campo: Campo, clave: string) {
    setMapa((m) => {
      const nuevo = { ...m };
      if (clave) nuevo[campo] = clave;
      else delete nuevo[campo];
      return nuevo;
    });
  }

  const selector = (d: Dato) => <Selector key={d.campo} dato={d} pedido={pedido} mapa={mapa} onElegir={elegir} />;

  return (
    <div>
      <p className="text-sm text-slate-700 dark:text-slate-200">
        {cambiar
          ? "Elegí qué columna del archivo es cada dato."
          : porLugar
            ? `${donde} no trae los nombres de las columnas arriba. Decime qué es cada una: al lado va lo que dice la primera fila.`
            : pedido.sinCabecera
              ? `No reconocí los nombres de las columnas de ${donde}. Decime cuál es cada dato.`
              : `No reconocí todas las columnas de ${donde}, o tengo dudas con alguna. Revisá cuál es cada dato.`}
      </p>
      {!porLugar && !mesFijoDe(mapa) && (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Lo que elijas queda guardado en esta computadora: la próxima vez que cargues un archivo con estas mismas columnas, no te pregunto.
        </p>
      )}

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {PRINCIPALES.filter((d) => d.campo !== "compras" || !mapa.id_ticket).map(selector)}
      </div>

      <details className="mt-4">
        <summary className="cursor-pointer text-sm font-medium text-slate-700 dark:text-slate-200">
          Para el detalle de Valentina, si el archivo los trae ({encontrados} de {DEL_DETALLE.length})
        </summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {DEL_DETALLE.map(selector)}
        </div>
      </details>

      <div className="mt-5 flex flex-wrap gap-2">
        <button onClick={() => onLeer(mapa)} disabled={!listo} className="btn-primary text-sm disabled:opacity-50">
          Leer con estas columnas
        </button>
        <button onClick={onOtro} className="px-3 py-2 rounded-lg text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
          Elegir otro archivo
        </button>
      </div>
    </div>
  );
}
