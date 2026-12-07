export type PackagingEstado =
  | "diseno"
  | "legales"
  | "mia"
  | "pendiente_validacion"
  | "a_proveedor"
  | "ings"
  | "finalizados";

export type TipoTrabajoPackaging =
  | "ajustar_legales"
  | "ajustar_diseno"
  | "hacer_de_cero"
  | "otros";

export type TipoManualPackaging = "basico" | "premium";

export type SolicitudPackaging = {
  id: number;
  producto: string;
  tipo_trabajo: TipoTrabajoPackaging;
  detalle_trabajo: string | null;
  troquel: string | null;
  legales: string | null;
  tiene_octogonos: boolean;
  cantidad_octogonos: number | null;
  codigo_ean: string | null;
  referencias: string | null;
  manual: TipoManualPackaging;
  estado: PackagingEstado;
  asignado_a_id: number | null;
  asignado_a: string | null;
  creado_por_id: number | null;
  creado_por: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type UsuarioAsignablePackaging = { id: number; nombre: string };

export type SolicitudPackagingInput = Pick<SolicitudPackaging,
  | "producto"
  | "tipo_trabajo"
  | "detalle_trabajo"
  | "troquel"
  | "legales"
  | "tiene_octogonos"
  | "cantidad_octogonos"
  | "codigo_ean"
  | "referencias"
  | "manual"
>;

/**
 * Las etapas del tablero de Packaging, en orden. Se ven como las columnas del
 * tablero de las agencias (06/12/2026, Ivan: «el diseño debe ser igual al
 * trello que ya tenemos»): un punto y una línea arriba del color de la etapa,
 * un fondo suave, y debajo del nombre quién la trabaja (`grupo`).
 */
export const COLUMNAS_PACKAGING: {
  estado: PackagingEstado;
  titulo: string;
  /** Quién trabaja el pedido en esta etapa: va debajo del nombre de la columna. */
  grupo: string;
  /** El punto del título, el lomo de la tarjeta y el cuadradito del menú. */
  color: string;
  /** La línea gruesa de arriba de la columna. */
  borde: string;
  /** El fondo suave de la columna. */
  fondo: string;
  /** Cuando se arrastra una tarjeta encima. */
  destino: string;
}[] = [
  { estado: "diseno", titulo: "Diseño", grupo: "Piso 13", color: "bg-violet-500", borde: "border-t-violet-500", fondo: "bg-violet-50 dark:bg-violet-950/30", destino: "ring-violet-600 dark:ring-violet-400" },
  { estado: "legales", titulo: "Legales", grupo: "Piso 13", color: "bg-indigo-500", borde: "border-t-indigo-500", fondo: "bg-indigo-50 dark:bg-indigo-950/30", destino: "ring-indigo-600 dark:ring-indigo-400" },
  { estado: "mia", titulo: "Mia", grupo: "Mia", color: "bg-sky-500", borde: "border-t-sky-500", fondo: "bg-sky-50 dark:bg-sky-950/30", destino: "ring-sky-600 dark:ring-sky-400" },
  { estado: "pendiente_validacion", titulo: "Pendiente de validación", grupo: "Comercial", color: "bg-amber-500", borde: "border-t-amber-500", fondo: "bg-amber-50 dark:bg-amber-950/30", destino: "ring-amber-600 dark:ring-amber-400" },
  { estado: "a_proveedor", titulo: "A proveedor", grupo: "Comercial", color: "bg-orange-500", borde: "border-t-orange-500", fondo: "bg-orange-50 dark:bg-orange-950/30", destino: "ring-orange-600 dark:ring-orange-400" },
  { estado: "ings", titulo: "Ings", grupo: "Ings", color: "bg-teal-500", borde: "border-t-teal-500", fondo: "bg-teal-50 dark:bg-teal-950/30", destino: "ring-teal-600 dark:ring-teal-400" },
  { estado: "finalizados", titulo: "Finalizados", grupo: "Terminado", color: "bg-emerald-500", borde: "border-t-emerald-500", fondo: "bg-emerald-50 dark:bg-emerald-950/30", destino: "ring-emerald-600 dark:ring-emerald-400" },
];

export function columnaPackaging(estado: PackagingEstado) {
  return COLUMNAS_PACKAGING.find((c) => c.estado === estado) ?? COLUMNAS_PACKAGING[0];
}

/** La etapa que sigue (null en Finalizados): el botón principal de la ficha. */
export function etapaSiguiente(estado: PackagingEstado): PackagingEstado | null {
  const i = COLUMNAS_PACKAGING.findIndex((c) => c.estado === estado);
  return i >= 0 && i < COLUMNAS_PACKAGING.length - 1 ? COLUMNAS_PACKAGING[i + 1].estado : null;
}

/** «2 octógonos», «1 octógono»; sin octógonos, null. «2 oct.» se leía como una fecha. */
export function textoDeOctogonos(s: Pick<SolicitudPackaging, "tiene_octogonos" | "cantidad_octogonos">): string | null {
  if (!s.tiene_octogonos) return null;
  const n = s.cantidad_octogonos ?? 0;
  return n === 1 ? "1 octógono" : `${n} octógonos`;
}

/** «07/12»: la fecha corta de cuándo entró el pedido. */
export function fechaCortaPackaging(iso: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const partes = new Intl.DateTimeFormat("es-UY", { day: "numeric", month: "numeric", timeZone: "America/Montevideo" }).formatToParts(d);
  const dos = (tipo: "day" | "month") => (partes.find((p) => p.type === tipo)?.value ?? "").padStart(2, "0");
  // Como las fechas de las tarjetas de las agencias: «07/12».
  return `${dos("day")}/${dos("month")}`;
}

/**
 * A quién le toca, como en la tarjeta de las agencias: si el pedido tiene
 * persona asignada, ella («Te toca a vos» si es quien mira); si no, el sector
 * de la etapa. En Finalizados ya no le toca a nadie.
 */
export function aQuienLeToca(
  s: Pick<SolicitudPackaging, "estado" | "asignado_a" | "asignado_a_id">,
  usuarioId: number | null,
): { texto: string; aMi: boolean } | null {
  if (s.estado === "finalizados") return null;
  const etapa = columnaPackaging(s.estado);
  if (s.asignado_a_id != null && s.asignado_a_id === usuarioId) return { texto: `Te toca a vos: ${etapa.titulo.toLowerCase()}`, aMi: true };
  if (s.asignado_a) return { texto: `Le toca a ${s.asignado_a}: ${etapa.titulo.toLowerCase()}`, aMi: false };
  return { texto: `Le toca a ${etapa.grupo}: ${etapa.titulo.toLowerCase()}`, aMi: false };
}

export const TIPO_TRABAJO_LABEL: Record<TipoTrabajoPackaging, string> = {
  ajustar_legales: "Ajustar legales",
  ajustar_diseno: "Ajustar diseño",
  hacer_de_cero: "Hacer de cero",
  otros: "Otros",
};

// ---------------------------------------------------------------------------
// Los datos del pedido mientras se escriben: el formulario de «Pedido» y
// «Editar» en la ficha usan los mismos campos (CamposDelPedido).
// ---------------------------------------------------------------------------

export type DatosDelPedido = {
  producto: string;
  tipo_trabajo: TipoTrabajoPackaging | "";
  detalle_trabajo: string;
  troquel: string;
  legales: string;
  tiene_octogonos: boolean;
  /** Como se escribe en el campo; se pasa a número al mandar. */
  cantidad_octogonos: string;
  codigo_ean: string;
  referencias: string;
  manual: TipoManualPackaging | "";
};

export function datosVacios(): DatosDelPedido {
  return {
    producto: "", tipo_trabajo: "", detalle_trabajo: "", troquel: "", legales: "",
    tiene_octogonos: false, cantidad_octogonos: "", codigo_ean: "", referencias: "", manual: "",
  };
}

export function datosDe(s: SolicitudPackaging): DatosDelPedido {
  return {
    producto: s.producto,
    tipo_trabajo: s.tipo_trabajo,
    detalle_trabajo: s.detalle_trabajo ?? "",
    troquel: s.troquel ?? "",
    legales: s.legales ?? "",
    tiene_octogonos: s.tiene_octogonos,
    cantidad_octogonos: s.cantidad_octogonos != null ? String(s.cantidad_octogonos) : "",
    codigo_ean: s.codigo_ean ?? "",
    referencias: s.referencias ?? "",
    manual: s.manual,
  };
}

/** Lo que falta para poder mandar el pedido, dicho para la persona; null si está todo. */
export function faltaEnElPedido(d: DatosDelPedido): string | null {
  if (!d.producto.trim()) return "Escribí el producto o la marca.";
  if (!d.tipo_trabajo) return "Elegí el tipo de trabajo.";
  if (d.tipo_trabajo === "otros" && !d.detalle_trabajo.trim()) return "Contá qué trabajo necesitás.";
  if (!d.manual) return "Elegí si va con el manual básico o el premium.";
  if (d.tiene_octogonos) {
    const n = Number(d.cantidad_octogonos);
    if (!Number.isInteger(n) || n < 1) return "Indicá cuántos octógonos tiene el producto.";
  }
  return null;
}

/** Lo que se manda al servidor: sin espacios de más y vacío como null. */
export function pedidoParaMandar(d: DatosDelPedido): SolicitudPackagingInput {
  const texto = (v: string) => v.trim() || null;
  return {
    producto: d.producto.trim(),
    tipo_trabajo: d.tipo_trabajo as TipoTrabajoPackaging,
    // El detalle es del tipo «Otros»: con otro tipo no se manda.
    detalle_trabajo: d.tipo_trabajo === "otros" ? texto(d.detalle_trabajo) : null,
    troquel: texto(d.troquel),
    legales: texto(d.legales),
    tiene_octogonos: d.tiene_octogonos,
    cantidad_octogonos: d.tiene_octogonos ? Number(d.cantidad_octogonos) : null,
    codigo_ean: texto(d.codigo_ean),
    referencias: texto(d.referencias),
    manual: d.manual as TipoManualPackaging,
  };
}
