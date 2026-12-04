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

export const COLUMNAS_PACKAGING: {
  estado: PackagingEstado;
  titulo: string;
  grupo: string;
  color: string;
  borde: string;
  fondo: string;
}[] = [
  { estado: "diseno", titulo: "Diseño", grupo: "Piso 13", color: "bg-violet-500", borde: "border-t-violet-500", fondo: "bg-violet-50 dark:bg-violet-950/25" },
  { estado: "legales", titulo: "Legales", grupo: "Piso 13", color: "bg-indigo-500", borde: "border-t-indigo-500", fondo: "bg-indigo-50 dark:bg-indigo-950/25" },
  { estado: "mia", titulo: "Mia", grupo: "Mia", color: "bg-sky-500", borde: "border-t-sky-500", fondo: "bg-sky-50 dark:bg-sky-950/25" },
  { estado: "pendiente_validacion", titulo: "Pendiente de validación", grupo: "Comercial", color: "bg-amber-500", borde: "border-t-amber-500", fondo: "bg-amber-50 dark:bg-amber-950/25" },
  { estado: "a_proveedor", titulo: "A proveedor", grupo: "Comercial", color: "bg-orange-500", borde: "border-t-orange-500", fondo: "bg-orange-50 dark:bg-orange-950/25" },
  { estado: "ings", titulo: "Ings", grupo: "Ings", color: "bg-teal-500", borde: "border-t-teal-500", fondo: "bg-teal-50 dark:bg-teal-950/25" },
  { estado: "finalizados", titulo: "Finalizados", grupo: "Finalizados", color: "bg-emerald-500", borde: "border-t-emerald-500", fondo: "bg-emerald-50 dark:bg-emerald-950/25" },
];

export const TIPO_TRABAJO_LABEL: Record<TipoTrabajoPackaging, string> = {
  ajustar_legales: "Ajustar legales",
  ajustar_diseno: "Ajustar diseño",
  hacer_de_cero: "Hacer de cero",
  otros: "Otros",
};
