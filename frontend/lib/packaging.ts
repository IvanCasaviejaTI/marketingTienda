import { pesoLegible } from "./calendario/zip";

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
  /** La marca, como la escribe quien pide (TI, VDS…). Los pedidos de antes del 29/12/2026 no la tienen. */
  marca: string | null;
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
  /** Las entregas de las áreas que esperan aprobación (solo se cuentan para quien coordina). */
  entregas_pendientes: number;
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
> & { marca: string };

/**
 * Las etapas del tablero de Packaging, en orden. Las tarjetas son las del
 * tablero de las agencias (06/12/2026, Ivan: «el diseño debe ser igual al
 * trello que ya tenemos»), y las columnas van agrupadas por área como en el
 * boceto de Mia (08/12/2026): cada etapa lleva el color de su área (`grupo`).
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
  { estado: "legales", titulo: "Legales", grupo: "Piso 13", color: "bg-violet-500", borde: "border-t-violet-500", fondo: "bg-violet-50 dark:bg-violet-950/30", destino: "ring-violet-600 dark:ring-violet-400" },
  { estado: "mia", titulo: "Mia", grupo: "Mia", color: "bg-sky-500", borde: "border-t-sky-500", fondo: "bg-sky-50 dark:bg-sky-950/30", destino: "ring-sky-600 dark:ring-sky-400" },
  { estado: "pendiente_validacion", titulo: "Pendiente de validación", grupo: "Comercial", color: "bg-amber-500", borde: "border-t-amber-500", fondo: "bg-amber-50 dark:bg-amber-950/30", destino: "ring-amber-600 dark:ring-amber-400" },
  { estado: "a_proveedor", titulo: "A proveedor", grupo: "Comercial", color: "bg-amber-500", borde: "border-t-amber-500", fondo: "bg-amber-50 dark:bg-amber-950/30", destino: "ring-amber-600 dark:ring-amber-400" },
  { estado: "ings", titulo: "Ings", grupo: "Ings", color: "bg-teal-500", borde: "border-t-teal-500", fondo: "bg-teal-50 dark:bg-teal-950/30", destino: "ring-teal-600 dark:ring-teal-400" },
  { estado: "finalizados", titulo: "Finalizados", grupo: "Terminado", color: "bg-emerald-500", borde: "border-t-emerald-500", fondo: "bg-emerald-50 dark:bg-emerald-950/30", destino: "ring-emerald-600 dark:ring-emerald-400" },
];

export function columnaPackaging(estado: PackagingEstado) {
  return COLUMNAS_PACKAGING.find((c) => c.estado === estado) ?? COLUMNAS_PACKAGING[0];
}

/**
 * Las áreas del tablero, de izquierda a derecha, como en el boceto de Mia
 * (Escritorio/Mia, 08/12/2026): Piso 13 (Diseño y Legales), Mia, Comercial
 * (Pendiente de validación y A proveedor), Ings y la columna de Finalizados,
 * más ancha. Un área con dos etapas tiene su nombre arriba de las dos; una
 * con una sola, el nombre ocupa las dos filas del encabezado.
 */
export const AREAS_PACKAGING: { nombre: string; etapas: PackagingEstado[] }[] = [
  { nombre: "Piso 13", etapas: ["diseno", "legales"] },
  { nombre: "Mia", etapas: ["mia"] },
  { nombre: "Comercial", etapas: ["pendiente_validacion", "a_proveedor"] },
  { nombre: "Ings", etapas: ["ings"] },
  { nombre: "Finalizados", etapas: ["finalizados"] },
];

/** El ancho mínimo de una etapa y el de Finalizados, que en el boceto es más ancha. */
const ANCHO_ETAPA = 12;
const ANCHO_FINALIZADOS = 16;
/** La separación entre un área y la otra (entre las etapas de un área, una raya). */
const ENTRE_AREAS = 0.75;

/**
 * Dónde va cada cosa en la grilla del tablero: las columnas (`columnas`, para
 * grid-template-columns, con una separación angosta entre áreas), la línea
 * donde empieza y cuántas columnas ocupa cada área y cada etapa, y el ancho
 * mínimo de todo en rem (si no entra, el tablero se desliza de costado).
 */
export function grillaDelTablero(): {
  columnas: string;
  minimoRem: number;
  areas: { nombre: string; desde: number; ocupa: number; etapas: PackagingEstado[] }[];
  etapas: Record<PackagingEstado, number>;
} {
  const pistas: string[] = [];
  let minimoRem = 0;
  const areas: { nombre: string; desde: number; ocupa: number; etapas: PackagingEstado[] }[] = [];
  const etapas = {} as Record<PackagingEstado, number>;
  AREAS_PACKAGING.forEach((area, i) => {
    if (i > 0) {
      pistas.push(`${ENTRE_AREAS}rem`);
      minimoRem += ENTRE_AREAS;
    }
    const desde = pistas.length + 1;
    for (const estado of area.etapas) {
      etapas[estado] = pistas.length + 1;
      const ancha = estado === "finalizados";
      pistas.push(ancha ? `minmax(${ANCHO_FINALIZADOS}rem,1.5fr)` : `minmax(${ANCHO_ETAPA}rem,1fr)`);
      minimoRem += ancha ? ANCHO_FINALIZADOS : ANCHO_ETAPA;
    }
    areas.push({ nombre: area.nombre, desde, ocupa: area.etapas.length, etapas: area.etapas });
  });
  return { columnas: pistas.join(" "), minimoRem, areas, etapas };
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
  marca: string;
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
    marca: "", producto: "", tipo_trabajo: "", detalle_trabajo: "", troquel: "", legales: "",
    tiene_octogonos: false, cantidad_octogonos: "", codigo_ean: "", referencias: "", manual: "",
  };
}

export function datosDe(s: SolicitudPackaging): DatosDelPedido {
  return {
    marca: s.marca ?? "",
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
  if (!d.marca.trim()) return "Escribí la marca (por ejemplo, TI o VDS).";
  if (!d.producto.trim()) return "Escribí el producto.";
  if (!d.tipo_trabajo) return "Elegí el tipo de trabajo.";
  if (d.tipo_trabajo === "otros" && !d.detalle_trabajo.trim()) return "Contá qué trabajo necesitás.";
  if (!d.manual) return "Elegí el manual de marca.";
  if (d.manual === "premium" && !esTiendaInglesa(d.marca)) return "El manual premium es solo de Tienda Inglesa (TI). Elegí el manual básico.";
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
    marca: d.marca.trim(),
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

// ---------------------------------------------------------------------------
// La marca y el manual (29/12/2026). Quien coordina Packaging: «que diga Marca
// ahí (TI, VDS, etc.) (lo escribo yo, no me des opciones)» y «solo TI tiene
// manual premium (…) que solo aparezca cuando sea TI». Lo mismo controla el
// servidor (packaging_archivos.es_tienda_inglesa).
// ---------------------------------------------------------------------------

/** Si la marca escrita es Tienda Inglesa: «TI», «ti», «T.I.», «Tienda Inglesa», con o sin espacios ni tildes. */
export function esTiendaInglesa(marca: string | null | undefined): boolean {
  const letras = (marca ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");
  return letras === "ti" || letras === "tiendainglesa";
}

/**
 * Los manuales que se ofrecen: el premium solo con la marca TI. Si el pedido
 * ya estaba en premium (uno de antes, sin marca), se sigue viendo hasta que se
 * escribe la marca: no se cambia nada sin que la persona toque algo.
 */
export function manualesDisponibles(marca: string, actual: TipoManualPackaging | ""): TipoManualPackaging[] {
  return esTiendaInglesa(marca) || actual === "premium" ? ["basico", "premium"] : ["basico"];
}

/**
 * Los datos con la marca nueva. Con una marca que no es TI, el manual vuelve
 * al básico (el único que hay); con TI queda el que estaba, o el básico si no
 * había ninguno elegido (el premium se elige a propósito).
 */
export function conMarca(d: DatosDelPedido, marca: string): DatosDelPedido {
  return { ...d, marca, manual: esTiendaInglesa(marca) ? d.manual || "basico" : "basico" };
}

// ---------------------------------------------------------------------------
// Los manuales de marca (30/12/2026). Ivan: «en Descargas está el manual de
// marca premium: sumalo». Están en el Storage (uno por tipo) y se abren con un
// link firmado; quien coordina los sube o los reemplaza. Lo dibuja
// components/packaging/ManualDeMarca.tsx.
// ---------------------------------------------------------------------------

export type ManualDeMarcaPackaging = {
  tipo: TipoManualPackaging;
  cargado: boolean;
  nombre: string;
  tamano: number | null;
  fecha: string | null;
};

export type ManualesPackaging = {
  manuales: ManualDeMarcaPackaging[];
  /** Quien coordina Packaging: sube y reemplaza los manuales. */
  puedo_subir: boolean;
};

/** «manual de marca premium», para usar en una frase. */
export function nombreDelManual(tipo: TipoManualPackaging): string {
  return `manual de marca ${tipo === "premium" ? "premium" : "básico"}`;
}

/** «Manual de marca premium (PDF)»: el texto del enlace. */
export function textoDelManual(tipo: TipoManualPackaging): string {
  const nombre = nombreDelManual(tipo);
  return `${nombre.charAt(0).toUpperCase()}${nombre.slice(1)} (PDF)`;
}

/** «Subir el manual de marca premium (PDF)»: lo que ve quien coordina si todavía no está. */
export function etiquetaParaSubirManual(tipo: TipoManualPackaging): string {
  return `Subir el ${nombreDelManual(tipo)} (PDF)`;
}

/**
 * El manual que va con el pedido: el premium solo si la marca es TI (uno de
 * antes sin marca no lo muestra); el básico, si eligió el básico. Sin manual
 * elegido, ninguno.
 */
export function manualDelPedido(s: { marca: string | null | undefined; manual: TipoManualPackaging | "" }): TipoManualPackaging | null {
  if (s.manual === "premium") return esTiendaInglesa(s.marca) ? "premium" : null;
  return s.manual === "basico" ? "basico" : null;
}

export type ManualParaMostrar = {
  tipo: TipoManualPackaging;
  /** «bajar»: está cargado y se abre; «subir»: no está y quien mira coordina. */
  accion: "bajar" | "subir";
  /** Quien coordina ve también «Reemplazar». */
  puedoReemplazar: boolean;
};

/**
 * Qué se muestra al lado del manual del pedido: el enlace si está cargado;
 * si no, «Subir el manual» para quien coordina y nada para los demás.
 * Mientras no se sabe cuáles hay (`manuales` null), nada.
 */
export function manualParaMostrar(
  s: { marca: string | null | undefined; manual: TipoManualPackaging | "" },
  manuales: ManualesPackaging | null,
): ManualParaMostrar | null {
  const tipo = manualDelPedido(s);
  if (!tipo || !manuales) return null;
  if (manuales.manuales.some((m) => m.tipo === tipo && m.cargado)) {
    return { tipo, accion: "bajar", puedoReemplazar: manuales.puedo_subir };
  }
  return manuales.puedo_subir ? { tipo, accion: "subir", puedoReemplazar: false } : null;
}

/** Los manuales con uno recién subido (o reemplazado). */
export function conManualCargado(manuales: ManualesPackaging, nuevo: ManualDeMarcaPackaging): ManualesPackaging {
  const otros = manuales.manuales.filter((m) => m.tipo !== nuevo.tipo);
  const lista = [...otros, { ...nuevo, cargado: true }];
  const orden: TipoManualPackaging[] = ["premium", "basico"];
  lista.sort((a, b) => orden.indexOf(a.tipo) - orden.indexOf(b.tipo));
  return { ...manuales, manuales: lista };
}

/** Por qué no se puede subir como manual (solo PDF, hasta 25 MB), o null si se puede. */
export function problemaConManual(nombre: string, tamano: number): string | null {
  if (extensionDe(nombre) !== "pdf") return `«${nombre}»: el manual de marca va en PDF. Guardalo como PDF y subilo de nuevo.`;
  return problemaConArchivoPackaging(nombre, tamano);
}

/** «TI · Ajustar legales»: lo que va arriba del producto en la tarjeta y en la ficha. */
export function marcaYTrabajo(s: Pick<SolicitudPackaging, "marca" | "tipo_trabajo">): string {
  const trabajo = TIPO_TRABAJO_LABEL[s.tipo_trabajo];
  const marca = s.marca?.trim();
  return marca ? `${marca} · ${trabajo}` : trabajo;
}

// ---------------------------------------------------------------------------
// La etapa en la que arranca (29/12/2026): «Marqué "Ajustar legales" y fue a
// Diseño; debería ir directamente a Legales». Lo decide el servidor
// (packaging_archivos.ETAPA_INICIAL); acá, para decirlo en el formulario.
// Los pedidos que ya estaban no se mueven solos.
// ---------------------------------------------------------------------------

export const ETAPA_INICIAL: Record<TipoTrabajoPackaging, PackagingEstado> = {
  ajustar_legales: "legales",
  ajustar_diseno: "diseno",
  hacer_de_cero: "diseno",
  otros: "diseno",
};

export function etapaInicial(tipo: TipoTrabajoPackaging | ""): PackagingEstado | null {
  return tipo ? ETAPA_INICIAL[tipo] : null;
}

/** «Arranca en Legales (Piso 13).»; sin tipo elegido, null. */
export function textoEtapaInicial(tipo: TipoTrabajoPackaging | ""): string | null {
  const etapa = etapaInicial(tipo);
  if (!etapa) return null;
  const c = columnaPackaging(etapa);
  return `Arranca en ${c.titulo} (${c.grupo}).`;
}

// ---------------------------------------------------------------------------
// Los archivos (29/12/2026): los del pedido (troquel y legales, «tengo que
// poder adjuntar archivo, NO LO PONGAS OBLIGATORIO») y las entregas de cada
// área, que hasta que quien coordina las aprueba ven solo quien las subió y
// quien coordina. Lo mismo que controla el servidor
// (backend/app/services/packaging_archivos.py), para decirlo antes de mandar.
// ---------------------------------------------------------------------------

export type CampoConArchivos = "troquel" | "legales";

export type ArchivoPackaging = {
  id: string;
  campo: CampoConArchivos | null;
  nombre: string;
  tipo: string;
  tamano: number;
  subido_por: string | null;
  fecha: string | null;
  puedo_sacar: boolean;
};

/**
 * Lo que hay en «Comentarios y archivos» de la ficha (31/12/2026):
 *
 * - La entrega de un área (quien entra al tablero sin «Mover, asignar…»):
 *   pendiente, aprobada o rechazada por quien coordina. Es lo que pidió quien
 *   coordina Packaging («que solo vean lo que yo apruebo») y no cambia.
 * - El comentario de quien coordina («comentario»). Ivan: «si yo en el
 *   comentario pido cambios, ¿por qué me aparece como aprobado?». No se
 *   aprueba ni aprueba nada y no lleva estado a la vista. El servidor manda
 *   así también los de antes, que quedaban «aprobados» por quien los escribía
 *   (backend/app/services/packaging_comentarios.py).
 */
export type EstadoEntregaPackaging = "pendiente" | "aprobada" | "rechazada" | "comentario";
/** Los estados de una entrega de un área: los que se revisan y se muestran. */
export type EstadoRevisableEntrega = Exclude<EstadoEntregaPackaging, "comentario">;

export type EntregaPackaging = {
  id: number;
  etapa: PackagingEstado;
  comentario: string | null;
  estado: EstadoEntregaPackaging;
  motivo: string | null;
  subido_por_id: number | null;
  subido_por: string | null;
  fecha: string | null;
  revisado_por: string | null;
  revisado_at: string | null;
  archivos: ArchivoPackaging[];
};

export type FichaPackaging = {
  archivos: ArchivoPackaging[];
  entregas: EntregaPackaging[];
  puedo_adjuntar: boolean;
  puedo_revisar: boolean;
};

export const MAX_BYTES_ARCHIVO_PACKAGING = 25 * 1024 * 1024;
export const MAX_ARCHIVOS_POR_SUBIDA = 10;
const EXTENSIONES_PACKAGING = [
  "pdf", "ai", "eps", "psd", "psb", "indd", "jpg", "jpeg", "png", "tif", "tiff", "webp", "gif",
  "docx", "doc", "xlsx", "xls", "zip", "rar", "7z",
];
/** Para el `accept` del selector de archivos. */
export const ACEPTA_ARCHIVOS_PACKAGING = EXTENSIONES_PACKAGING.map((e) => `.${e}`).join(",");
export const QUE_SE_PUEDE_PACKAGING =
  "PDF, Illustrator (AI), EPS, Photoshop (PSD), InDesign (INDD), imágenes (JPG, PNG, TIFF, WEBP o GIF), Word, Excel y comprimidos (ZIP, RAR o 7Z)";
export const AYUDA_ARCHIVOS_PACKAGING = `PDF, AI, PSD, imágenes, ZIP y más · hasta ${pesoLegible(MAX_BYTES_ARCHIVO_PACKAGING)} cada uno`;

function extensionDe(nombre: string): string {
  const i = nombre.lastIndexOf(".");
  return i >= 0 ? nombre.slice(i + 1).toLowerCase() : "";
}

/** Por qué no se puede subir, o null si se puede. */
export function problemaConArchivoPackaging(nombre: string, tamano: number): string | null {
  if (!EXTENSIONES_PACKAGING.includes(extensionDe(nombre))) {
    return `«${nombre}»: ese tipo de archivo no se puede subir. Se puede: ${QUE_SE_PUEDE_PACKAGING}.`;
  }
  if (tamano <= 0) return `«${nombre}» está vacío.`;
  if (tamano > MAX_BYTES_ARCHIVO_PACKAGING) {
    return `«${nombre}» pesa ${pesoLegible(tamano)}: hasta ${pesoLegible(MAX_BYTES_ARCHIVO_PACKAGING)} por archivo. Si es más grande, dejá el enlace al archivo en el texto.`;
  }
  return null;
}

/**
 * Los archivos elegidos después de sumar `nuevos`: sin los que no se pueden
 * subir, sin repetir uno que ya estaba (mismo nombre y peso) y hasta
 * MAX_ARCHIVOS_POR_SUBIDA. Lo que quedó afuera va en `avisos`.
 */
export function sumarArchivosPackaging<T extends { name: string; size: number }>(
  actuales: T[], nuevos: T[],
): { lista: T[]; avisos: string[] } {
  const lista = [...actuales];
  const avisos: string[] = [];
  let sinLugar = 0;
  for (const a of nuevos) {
    const problema = problemaConArchivoPackaging(a.name, a.size);
    if (problema) { avisos.push(problema); continue; }
    if (lista.some((x) => x.name === a.name && x.size === a.size)) continue;
    if (lista.length >= MAX_ARCHIVOS_POR_SUBIDA) { sinLugar++; continue; }
    lista.push(a);
  }
  if (sinLugar > 0) {
    avisos.push(`Hasta ${MAX_ARCHIVOS_POR_SUBIDA} archivos por vez: ${sinLugar === 1 ? "uno quedó afuera" : `${sinLugar} quedaron afuera`}.`);
  }
  return { lista, avisos };
}

/** Cómo se dice el estado de una entrega de un área en la ficha. Un comentario no lleva: ver `estadoAMostrar`. */
export const ESTADO_ENTREGA_LABEL: Record<EstadoRevisableEntrega, string> = {
  pendiente: "Esperando aprobación",
  aprobada: "Aprobada",
  rechazada: "Rechazada",
};

/** Si es un comentario de quien coordina y no la entrega de un área. */
export function esComentarioPackaging(e: Pick<EntregaPackaging, "estado">): boolean {
  return e.estado === "comentario";
}

/** El estado que se muestra en el historial, o null en un comentario: ahí no va «Aprobada» (Ivan, 31/12/2026). */
export function estadoAMostrar(e: Pick<EntregaPackaging, "estado">): EstadoRevisableEntrega | null {
  return e.estado === "comentario" ? null : e.estado;
}

/** Si quien coordina tiene que aprobarla o rechazarla: las entregas pendientes o rechazadas, nunca un comentario. */
export function seRevisa(e: Pick<EntregaPackaging, "estado">, puedoRevisar: boolean): boolean {
  return puedoRevisar && (e.estado === "pendiente" || e.estado === "rechazada");
}

/**
 * Lo que dice la caja de «Comentarios y archivos». Quien coordina comenta (Ivan,
 * 31/12/2026: «en vez de entregar sería comentar»): lo ven todos y no espera
 * aprobación. Un área entrega: lo ven ella y quien coordina hasta que lo aprueba.
 */
export function textosDelEnvio(puedoRevisar: boolean): {
  boton: string; enviando: string; ayuda: string; placeholder: string; error: string;
} {
  return puedoRevisar
    ? {
      boton: "Comentar",
      enviando: "Comentando…",
      ayuda: "Lo ven todos los del pedido.",
      placeholder: "Qué hay que cambiar, qué falta o qué sigue.",
      error: "No se pudo mandar el comentario. Probá de nuevo.",
    }
    : {
      boton: "Entregar",
      enviando: "Entregando…",
      ayuda: "Lo ven quien coordina Packaging y vos; cuando lo aprueba, lo ven todos.",
      placeholder: "Qué mandás, qué cambió o qué falta.",
      error: "No se pudo entregar. Probá de nuevo.",
    };
}

/**
 * Lo que se lee al lado del botón después de mandar (no en un aviso flotante:
 * en el celular tapaba el encabezado de la ficha). Nunca dice «aprobada»: un
 * comentario no aprueba nada. `avisados`: a cuántos del pedido les llegó a la
 * campanita.
 */
export function avisoAlMandar(estado: EstadoEntregaPackaging, avisados?: number | null): string {
  if (estado === "pendiente") return "Listo: le llegó a quien coordina Packaging. La ven los demás cuando la apruebe.";
  const n = avisados ?? 0;
  if (n <= 0) return "Listo: comentaste en el pedido.";
  return `Listo: comentaste en el pedido. Les avisamos a ${n === 1 ? "1 persona" : `${n} personas`} del pedido.`;
}

/** A dónde lleva el aviso «Fulano comentó en el pedido…»: la ficha del pedido (vive aparte, para la campanita). */
export { destinoDelAvisoDePackaging } from "./packaging-avisos";

/** «1 entrega para aprobar», «3 entregas para aprobar»; sin ninguna, null. */
export function textoEntregasPendientes(n: number | null | undefined): string | null {
  if (!n || n <= 0) return null;
  return n === 1 ? "1 entrega para aprobar" : `${n} entregas para aprobar`;
}

// ---------------------------------------------------------------------------
// El menú del pedido (29/12/2026). Ivan, mirando el tablero: «no tenemos
// opción de borrar; me gustaría que al hacerle clic derecho aparezca la opción
// de borrar y alguna que otra opción que veas, como el select para mandar a
// diferentes columnas». Sale con clic derecho en la tarjeta, manteniéndola
// apretada en el celular o con «⋯»; «Mover» abre el mismo menú en sus
// columnas. Lo dibuja components/packaging/MenuDelPedido.tsx.
// ---------------------------------------------------------------------------

export type OpcionDelPedido = "abrir" | "mover" | "asignar" | "copiar" | "borrar";

/**
 * Lo que ve cada uno en el menú: quien coordina (packaging.tablero.manage)
 * abre, mueve, asigna, copia el link y borra (al final, en rojo); los demás,
 * abrir y copiar el link. Lo mismo controla el servidor.
 */
export function opcionesDelMenuDelPedido(puedeGestionar: boolean): OpcionDelPedido[] {
  return puedeGestionar ? ["abrir", "mover", "asignar", "copiar", "borrar"] : ["abrir", "copiar"];
}

/** «Mover a»: todas las columnas, con la que tiene ahora marcada. */
export function columnasParaMover(estado: PackagingEstado) {
  return COLUMNAS_PACKAGING.map((c) => ({ estado: c.estado, titulo: c.titulo, grupo: c.grupo, color: c.color, actual: c.estado === estado }));
}

export type PersonaParaAsignar = { id: number | null; nombre: string; actual: boolean };

/**
 * «Asignar a»: como el desplegable «Quién lo tiene» de la ficha. Primero «Sin
 * asignar»; si quien lo tiene ya no está en la lista (la desactivaron), igual
 * aparece, para que se vea; y la persona que lo tiene, marcada.
 */
export function personasParaAsignar(
  usuarios: UsuarioAsignablePackaging[],
  s: Pick<SolicitudPackaging, "asignado_a_id" | "asignado_a">,
): PersonaParaAsignar[] {
  const lista: PersonaParaAsignar[] = [{ id: null, nombre: "Sin asignar", actual: s.asignado_a_id == null }];
  if (s.asignado_a_id != null && !usuarios.some((u) => u.id === s.asignado_a_id)) {
    lista.push({ id: s.asignado_a_id, nombre: s.asignado_a ?? "Alguien", actual: true });
  }
  for (const u of usuarios) lista.push({ id: u.id, nombre: u.nombre, actual: u.id === s.asignado_a_id });
  return lista;
}

/** El link que abre la ficha del pedido en el tablero: «https://…/packaging/tablero?pedido=12». */
export function linkDelPedido(origen: string, id: number): string {
  return `${origen.replace(/\/+$/, "")}/packaging/tablero?pedido=${id}`;
}

/** El pedido que pide abrir el link («?pedido=12»), o null. */
export function pedidoDelLink(busqueda: string): number | null {
  const valor = new URLSearchParams(busqueda).get("pedido");
  if (!valor || !/^\d+$/.test(valor)) return null;
  const id = Number(valor);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

/** La pregunta antes de borrar: qué pedido es y qué se va con él. */
export function preguntaParaBorrar(s: Pick<SolicitudPackaging, "marca" | "producto">): { texto: string; detalle: string } {
  const marca = s.marca?.trim();
  const cual = marca ? `${marca} · ${s.producto}` : s.producto;
  return {
    texto: `¿Borrar el pedido «${cual}»?`,
    detalle: "Se borran el pedido, sus archivos (troquel, legales y los que subieron las áreas) y sus comentarios. No se puede deshacer.",
  };
}

/** «29/12, 14:30»: cuándo se subió una entrega, en hora de Uruguay. */
export function fechaYHoraPackaging(iso: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  const partes = new Intl.DateTimeFormat("es-UY", {
    day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "America/Montevideo",
  }).formatToParts(d);
  const dos = (tipo: "day" | "month" | "hour" | "minute") => (partes.find((p) => p.type === tipo)?.value ?? "").padStart(2, "0");
  return `${dos("day")}/${dos("month")}, ${dos("hour")}:${dos("minute")}`;
}
