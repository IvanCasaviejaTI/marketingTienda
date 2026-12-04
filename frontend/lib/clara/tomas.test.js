'use strict'
/**
 * Las tomas de captura de movimiento que trae public/clara/clara.glb, leídas
 * del archivo de verdad (revisión del 03/12/2026): la toma «hablar2» traía un
 * gesto de 0,6 s (la actriz sacudía la cabeza y encogía los hombros) y en
 * pantalla la cabeza giraba 26°. Las pruebas de clara.test.ts usan tomas
 * inventadas, sin pistas, así que eso pasaba igual.
 *
 *     npm run test:clara   (corre después de lib/clara/clara.test.ts)
 *
 * Se lee el GLB (con el decodificador meshopt que trae three.js), cada toma
 * se recorre a 60 cuadros por segundo y a cada hueso se le aplica lo mismo
 * que en la escena (components/clara/escena3d.ts: la amplitud de la cara y
 * el límite suave de lib/clara/captura.ts). Lo que se cuida:
 * - en la toma misma, ningún gesto grande (cuello y cabeza juntos, menos de
 *   20°; las clavículas, menos de 15°: el gesto de «hablar2» daba 26° y 21°);
 * - en pantalla, el cuello y la cabeza juntos menos de 12°, toda la columna
 *   hasta la cabeza menos de 15° y cada clavícula menos de 6°;
 * - y que la cabeza no gire de golpe (menos de 60° por segundo).
 */
const path = require('path')
const fs = require('fs')
const ts = require('typescript')

const FRONT = path.resolve(__dirname, '..', '..')

// Los .ts se cargan tal cual, pasados a CommonJS al vuelo (como en components/clara/oidos.test.js).
require.extensions['.ts'] = (mod, archivo) => {
  const { outputText } = ts.transpileModule(fs.readFileSync(archivo, 'utf8'), {
    fileName: archivo,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true },
  })
  mod._compile(outputText, archivo)
}
const { AMPLITUD, LIMITE_DE_HUESO, LIMITE_POR_DEFECTO, TOMAS, TOMAS_DE, limitarGiro } = require('./captura.ts')

let fallos = 0
function ok(nombre, cond) {
  console.log(`  ${cond ? 'ok   ' : 'FALLA'} ${nombre}`)
  if (!cond) fallos++
}

// ---------------------------------------------------------------------------
// El GLB: el JSON, el binario y las vistas comprimidas con meshopt
// ---------------------------------------------------------------------------

async function leerGlb(archivo) {
  const b = fs.readFileSync(archivo)
  if (b.readUInt32LE(0) !== 0x46546c67) throw new Error('no es un GLB')
  let o = 12
  let json = null
  let bin = null
  while (o < b.length) {
    const largo = b.readUInt32LE(o)
    const tipo = b.readUInt32LE(o + 4)
    const datos = b.subarray(o + 8, o + 8 + largo)
    if (tipo === 0x4e4f534a) json = JSON.parse(datos.toString('utf8'))
    else if (tipo === 0x004e4942) bin = datos
    o += 8 + largo
  }
  const { MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js')
  await MeshoptDecoder.ready
  const vistas = new Map()
  const vista = i => {
    if (vistas.has(i)) return vistas.get(i)
    const v = json.bufferViews[i]
    const m = v.extensions && v.extensions.EXT_meshopt_compression
    let datos
    if (m) {
      if (m.buffer !== 0) throw new Error('vista comprimida fuera del binario del GLB')
      datos = new Uint8Array(m.count * m.byteStride)
      const fuente = new Uint8Array(bin.buffer, bin.byteOffset + (m.byteOffset || 0), m.byteLength)
      MeshoptDecoder.decodeGltfBuffer(datos, m.count, m.byteStride, fuente, m.mode, m.filter || 'NONE')
    } else {
      if (v.buffer !== 0) throw new Error('vista fuera del binario del GLB')
      datos = new Uint8Array(bin.buffer, bin.byteOffset + (v.byteOffset || 0), v.byteLength)
    }
    vistas.set(i, datos)
    return datos
  }
  const COMPONENTES = { SCALAR: 1, VEC4: 4 }
  const acceso = i => {
    const a = json.accessors[i]
    const n = a.count * COMPONENTES[a.type]
    const crudo = vista(a.bufferView)
    const dv = new DataView(crudo.buffer, crudo.byteOffset + (a.byteOffset || 0))
    const salida = new Float32Array(n)
    for (let k = 0; k < n; k++) {
      if (a.componentType === 5126) salida[k] = dv.getFloat32(k * 4, true)
      else if (a.componentType === 5122) salida[k] = Math.max(-1, dv.getInt16(k * 2, true) / (a.normalized ? 32767 : 1))
      else throw new Error(`tipo de componente ${a.componentType} sin leer`)
    }
    return salida
  }
  return (json.animations || []).map(an => {
    const pistas = {}
    let duracion = 0
    for (const c of an.channels) {
      if (c.target.path !== 'rotation') continue
      const s = an.samplers[c.sampler]
      const tiempos = acceso(s.input)
      pistas[json.nodes[c.target.node].name] = { tiempos, valores: acceso(s.output) }
      duracion = Math.max(duracion, tiempos[tiempos.length - 1])
    }
    return { nombre: an.name, duracion, pistas }
  })
}

// ---------------------------------------------------------------------------
// Cuaterniones ([x, y, z, w]), sin three.js
// ---------------------------------------------------------------------------

/** La pista en el segundo `t` (como QuaternionLinearInterpolant de three.js: slerp entre claves). */
function evaluar({ tiempos, valores }, t) {
  const n = tiempos.length
  if (t <= tiempos[0]) return Array.from(valores.subarray(0, 4))
  if (t >= tiempos[n - 1]) return Array.from(valores.subarray((n - 1) * 4, n * 4))
  let i = 1
  while (tiempos[i] < t) i++
  const f = (t - tiempos[i - 1]) / (tiempos[i] - tiempos[i - 1])
  const a = valores.subarray((i - 1) * 4, i * 4)
  let b = Array.from(valores.subarray(i * 4, i * 4 + 4))
  let cos = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]
  if (cos < 0) { b = b.map(x => -x); cos = -cos }
  let ka = 1 - f, kb = f
  if (cos < 0.9995) {
    const th = Math.acos(cos)
    ka = Math.sin((1 - f) * th) / Math.sin(th)
    kb = Math.sin(f * th) / Math.sin(th)
  }
  return normal([0, 1, 2, 3].map(k => a[k] * ka + b[k] * kb))
}
function normal(q) {
  const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1
  return q.map(x => x / l)
}
function por(a, b) {
  return [
    a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
    a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
    a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
    a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
  ]
}
const grados = q => 2 * Math.acos(Math.min(1, Math.abs(q[3]))) * 180 / Math.PI
/** Lo que hace la escena con un hueso: la amplitud (acerca al reposo) y el límite suave. */
function enPantalla(q, amp, hueso) {
  const r = normal([q[0] * amp, q[1] * amp, q[2] * amp, q[3] * amp + (1 - amp)])
  limitarGiro(r, LIMITE_DE_HUESO[hueso] ?? LIMITE_POR_DEFECTO)
  return r
}

async function main() {
  console.log('Las tomas de captura de movimiento de clara.glb (leídas del archivo)')
  const clips = await leerGlb(path.join(FRONT, 'public', 'clara', 'clara.glb'))
  const nombres = [...new Set(Object.values(TOMAS).flat())]
  ok(`trae las tomas que usa la escena (${nombres.join(', ')})`, nombres.every(n => clips.some(c => c.nombre === n && c.duracion > 2)))

  const CADENA = ['Bip01_Spine', 'Bip01_Spine1', 'Bip01_Spine2', 'Bip01_Neck', 'Bip01_Head']
  for (const clip of clips) {
    const p = clip.pistas
    const faltan = [...CADENA, 'Bip01_L_Clavicle', 'Bip01_R_Clavicle'].filter(h => !p[h])
    ok(`${clip.nombre}: trae la columna, el cuello, la cabeza y las clavículas`, faltan.length === 0)
    if (faltan.length) continue
    // La amplitud más alta de las caras que usan esta toma.
    const amp = Math.max(...Object.entries(TOMAS_DE).filter(([, t]) => t.includes(clip.nombre)).map(([cara]) => AMPLITUD[cara]))
    const max = { crudo: 0, crudoClav: 0, cabeza: 0, cadena: 0, clav: 0, vel: 0 }
    let antes = null
    let cuando = 0
    for (let t = 0; t <= clip.duracion; t += 1 / 60) {
      const q = Object.fromEntries([...CADENA, 'Bip01_L_Clavicle', 'Bip01_R_Clavicle'].map(h => [h, evaluar(p[h], t)]))
      const cuelloYCabeza = grados(por(q.Bip01_Neck, q.Bip01_Head))
      if (cuelloYCabeza > max.crudo) { max.crudo = cuelloYCabeza; cuando = t }
      max.crudoClav = Math.max(max.crudoClav, grados(q.Bip01_L_Clavicle), grados(q.Bip01_R_Clavicle))
      const v = Object.fromEntries(Object.entries(q).map(([h, x]) => [h, enPantalla(x, amp, h)]))
      const cabeza = por(v.Bip01_Neck, v.Bip01_Head)
      const cadena = CADENA.map(h => v[h]).reduce(por)
      max.cabeza = Math.max(max.cabeza, grados(cabeza))
      max.cadena = Math.max(max.cadena, grados(cadena))
      max.clav = Math.max(max.clav, grados(v.Bip01_L_Clavicle), grados(v.Bip01_R_Clavicle))
      if (antes) {
        const d = Math.abs(antes[0] * cabeza[0] + antes[1] * cabeza[1] + antes[2] * cabeza[2] + antes[3] * cabeza[3])
        max.vel = Math.max(max.vel, 2 * Math.acos(Math.min(1, d)) * 180 / Math.PI * 60)
      }
      antes = cabeza
    }
    const f = x => x.toFixed(1)
    console.log(`  ${clip.nombre} (${f(clip.duracion)} s, amplitud ${amp}): en la toma, cuello y cabeza hasta ${f(max.crudo)}° (a los ${f(cuando)} s) y clavículas ${f(max.crudoClav)}°; en pantalla, ${f(max.cabeza)}°, columna entera ${f(max.cadena)}°, clavículas ${f(max.clav)}° y la cabeza a ${f(max.vel)}°/s como mucho`)
    ok(`${clip.nombre}: en la toma, ningún gesto grande (cuello y cabeza menos de 20°, clavículas menos de 15°)`, max.crudo < 20 && max.crudoClav < 15)
    ok(`${clip.nombre}: en pantalla, el cuello y la cabeza juntos menos de 12° y la columna entera menos de 15°`, max.cabeza < 12 && max.cadena < 15)
    ok(`${clip.nombre}: en pantalla, cada clavícula menos de 6°`, max.clav < 6)
    ok(`${clip.nombre}: la cabeza no gira de golpe (menos de 60°/s)`, max.vel < 60)
  }
}

main()
  .catch(e => { fallos++; console.log(`  FALLA la prueba tiró: ${e && e.stack ? e.stack : e}`) })
  .then(() => {
    if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
    console.log('\ntomas: todo bien')
  })
