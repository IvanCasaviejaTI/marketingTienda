/**
 * Lo puro de Finanzas (30/12/2026, lo que aprobó Ivan): las facturas en foto,
 * el gasto sin factura y anular un movimiento. Lo que de verdad cuida es el
 * servidor (backend/app/services/facturacion/documentos.py); esto avisa antes,
 * en la pantalla. Sin imports de la app: se prueba con `npm run test:finanzas`.
 */

// Lo que se sube como factura: un PDF o una foto. HEIC no (el servidor no lo
// abre); el iPhone la convierte sola a JPG si se elige con estos tipos.
export const EXTENSIONES_PDF = ["pdf"] as const;
export const EXTENSIONES_FOTO = ["jpg", "jpeg", "png", "webp"] as const;
export const ACEPTA_FACTURA = ".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp";
// Mismo tope que MAX_BYTES_FOTO en el servidor.
export const MAX_BYTES_FOTO = 15 * 1024 * 1024;
export const TIPOS_DE_FOTO = ["image/jpeg", "image/png", "image/webp"] as const;
// El largo de la columna del motivo (MAX_MOTIVO en el servidor).
export const MAX_MOTIVO = 300;

export type TipoDeFactura = "pdf" | "foto" | "heic" | null;

function extension(nombre: string): string {
  const i = nombre.lastIndexOf(".");
  return i >= 0 ? nombre.slice(i + 1).toLowerCase() : "";
}

/** Qué es el archivo, por su nombre: un PDF, una foto, una foto HEIC (que no se puede) u otra cosa (null). */
export function tipoDeFactura(nombre: string): TipoDeFactura {
  const ext = extension(nombre);
  if ((EXTENSIONES_PDF as readonly string[]).includes(ext)) return "pdf";
  if ((EXTENSIONES_FOTO as readonly string[]).includes(ext)) return "foto";
  if (ext === "heic" || ext === "heif") return "heic";
  return null;
}

/** La clave del texto que explica por qué ese archivo no se puede subir, o null si se puede. */
export function problemaDelArchivo(nombre: string, tamano: number): string | null {
  const tipo = tipoDeFactura(nombre);
  if (tipo === "heic") return "facturacion.upload.heicNo";
  if (tipo === null) return "facturacion.upload.noEsFactura";
  if (tipo === "foto" && tamano > MAX_BYTES_FOTO) return "facturacion.upload.fotoPesada";
  return null;
}

/** Si el documento guardado es una foto (se muestra con <img>) o un PDF (con <iframe>). */
export function esFoto(contentType: string | null | undefined): boolean {
  return (TIPOS_DE_FOTO as readonly string[]).includes(contentType ?? "");
}

/** «30/12/2026», el día en Montevideo de una fecha ISO; «» si no hay fecha o no se entiende. */
export function diaDeMontevideo(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "";
  const partes = new Intl.DateTimeFormat("es-UY", {
    day: "2-digit", month: "2-digit", year: "numeric", timeZone: "America/Montevideo",
  }).formatToParts(d);
  const de = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? "";
  return `${de("day")}/${de("month")}/${de("year")}`;
}

/** «2026-12-30», el día de hoy (o de `ahora`) en Montevideo: a las 22 de acá en UTC ya es mañana. */
export function hoyEnMontevideo(ahora: Date = new Date()): string {
  const partes = new Intl.DateTimeFormat("en-CA", {
    year: "numeric", month: "2-digit", day: "2-digit", timeZone: "America/Montevideo",
  }).formatToParts(ahora);
  const de = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? "";
  return `${de("year")}-${de("month")}-${de("day")}`;
}

export interface MovimientoAnulable {
  anulado?: boolean;
  anulado_en?: string | null;
  anulado_por?: string | null;
  anulado_motivo?: string | null;
}

/** Lo que va en «Anulado por {{quien}} el día {{dia}}: {{motivo}}», o null si no está anulado. */
export function datosDeLaAnulacion(m: MovimientoAnulable, alguien: string): { quien: string; dia: string; motivo: string } | null {
  if (!m.anulado) return null;
  return { quien: m.anulado_por || alguien, dia: diaDeMontevideo(m.anulado_en), motivo: m.anulado_motivo || "" };
}

/** El motivo como lo guarda el servidor (sin espacios de más), o null si falta o es más largo que la columna. */
export function motivoParaMandar(motivo: string): string | null {
  const limpio = motivo.split(/\s+/).filter(Boolean).join(" ");
  if (!limpio || limpio.length > MAX_MOTIVO) return null;
  return limpio;
}

// ── El gasto sin factura ──────────────────────────────────────────────────────

export interface GastoForm {
  cuentaId: number | null;
  monto: string;
  moneda: string;
  fecha: string;
  proveedor: string;
  concepto: string;
}

export function gastoVacio(hoy: string, cuentaId: number | null = null): GastoForm {
  return { cuentaId, monto: "", moneda: "UYU", fecha: hoy, proveedor: "", concepto: "" };
}

/** Las claves de los campos que faltan, en el orden del formulario (como «Falta: …» de la revisión). */
export function faltanEnElGasto(g: GastoForm): string[] {
  const faltan: string[] = [];
  if (g.cuentaId === null) faltan.push("facturacion.upload.fieldCuenta");
  if (g.fecha === "") faltan.push("facturacion.upload.fieldFecha");
  if (g.monto.trim() === "" || isNaN(parseFloat(g.monto))) faltan.push("facturacion.upload.fieldMonto");
  if (g.concepto.trim() === "") faltan.push("facturacion.upload.fieldConcepto");
  return faltan;
}

/** Un monto escrito que no es mayor a 0 (el servidor también lo frena, H-187). Vacío no: eso es «Falta». */
export function montoNoPositivo(monto: string): boolean {
  return monto.trim() !== "" && !isNaN(parseFloat(monto)) && parseFloat(monto) <= 0;
}

export interface GastoPayload {
  cuenta_id: number;
  monto: number;
  moneda: string;
  fecha: string;
  proveedor_marca?: string;
  concepto: string;
}

/** Lo que se manda a POST /facturacion/movimientos, o null si todavía no se puede mandar. */
export function gastoParaMandar(g: GastoForm): GastoPayload | null {
  if (faltanEnElGasto(g).length > 0 || montoNoPositivo(g.monto) || g.cuentaId === null) return null;
  const proveedor = g.proveedor.trim();
  return {
    cuenta_id: g.cuentaId,
    monto: parseFloat(g.monto),
    moneda: g.moneda || "UYU",
    fecha: g.fecha,
    ...(proveedor ? { proveedor_marca: proveedor } : {}),
    concepto: g.concepto.trim(),
  };
}
