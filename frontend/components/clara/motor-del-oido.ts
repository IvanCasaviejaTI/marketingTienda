/**
 * Dónde está el motor del oído local (ONNX Runtime para WebAssembly, sin
 * hilos ni GPU): el build lo copia de node_modules/onnxruntime-web, con la
 * versión que trae transformers.js, y lo sirve desde el mismo sitio (nada de
 * scripts de un CDN). Lo usan la página (para saber si ya está guardado) y
 * el worker (para bajarlo).
 *
 * Direcciones completas: Turbopack da `new URL(…, import.meta.url)` relativa
 * al sitio («/_next/static/media/…») y la caché del navegador guarda la
 * completa; si no, nunca coincidían y parecía que faltaba bajarlo.
 */
export function urlsDelMotor(): { wasm: string; mjs: string } {
  const completa = (u: URL) => new URL(u.href, self.location.href).href
  return {
    wasm: completa(new URL('onnxruntime-web/ort-wasm-simd-threaded.wasm', import.meta.url)),
    mjs: completa(new URL('onnxruntime-web/ort-wasm-simd-threaded.mjs', import.meta.url)),
  }
}
