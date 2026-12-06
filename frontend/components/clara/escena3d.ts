/**
 * La escena 3D de Clara (03/12/2026), con three.js. La carga
 * CaraDeClara3D.tsx con un import dinámico: three.js y el modelo se bajan
 * solo en /clara, no pesan en el resto de la plataforma.
 *
 * Viene del prototipo del equipo de diseño (avatar Microsoft Rocketbox
 * Female_Adult_08, licencia MIT: public/clara/LICENCIA-ROCKETBOX.md), con los
 * 15 visemas y los 52 gestos de ARKit, ya bronceado y optimizado en un GLB
 * de 1 MB (geometría con meshopt y texturas WebP).
 *
 * - Materiales físicos (PBR): la piel con un brillo especular suave y una
 *   dispersión bajo la superficie aproximada (la luz que entra y sale por la
 *   piel), el pelo con su máscara y las córneas húmedas.
 * - Ropa de trabajo: sobre la remera del modelo, un saco índigo con solapas
 *   y una blusa clara de cuello redondo, pintados en el shader con la
 *   posición del torso (así siguen la respiración). Nada de escote.
 * - Luces cálidas y parejas, sin sombras en tiempo real ni efectos de color.
 * - Animación: respira, parpadea, mueve un poco la cabeza y la mirada, pone
 *   cara de escuchar, de pensar y de hablar, y la boca sigue los visemas de
 *   la voz (lib/clara/escena3d.ts decide todo eso; acá solo se aplica).
 * - Con movimiento reducido, la cara queda quieta mientras no habla; la boca
 *   sigue la voz y se dibuja mientras dura el habla.
 */
import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import {
  GESTOS, PARPADO, parpadeo, pesosDeBoca, poseEn, type Gestos,
} from '@/lib/clara/escena3d'
import type { Cara, EstadoClara } from '@/lib/clara/estado'
import type { Tramo } from '@/lib/clara/visemas'

/** Lo que dice la boca ahora: la línea de la frase, en qué ms va y el volumen del audio (si hay). */
export type BocaAhora = { linea: Tramo[]; ms: number; texto?: string; nivel?: number | null } | null

export type OpcionesDeEscena = {
  /** Dónde está el modelo (public/clara/clara.glb). */
  url: string
  /** Con movimiento reducido se omiten los gestos decorativos, no el habla. */
  reducido: boolean
  /** En el celular: menos píxeles para aliviar el render. */
  movil: boolean
  /** La boca en este momento (la pide cada cuadro). */
  boca: () => BocaAhora
}

export type EscenaDeClara = {
  /** El estado de la página: la cara, el color y si habla. */
  fijar(e: { cara: Cara; estado: EstadoClara; hablando: boolean }): void
  ajustar(ancho: number, alto: number): void
  /** Baja la resolución si el navegador necesita menos trabajo. */
  bajarCalidad(): void
  /** Arranca el bucle; `alCuadro` recibe lo que tardó cada cuadro (ms). */
  arrancar(alCuadro?: (ms: number) => void): void
  detener(): void
  /** Para capturas: simula desde 0 hasta el segundo `t` y dibuja ese instante. */
  congelarEn(t: number): void
  /** Dibuja una vez (con movimiento reducido, cuando cambia algo). */
  dibujar(): void
  destruir(): void
}

// Los huesos de Rocketbox que se mueven.
const HUESOS = {
  columna1: 'Bip01_Spine1', columna2: 'Bip01_Spine2', cuello: 'Bip01_Neck', cabeza: 'Bip01_Head',
  ojoI: 'Bip01_LEye', ojoD: 'Bip01_REye', clavI: 'Bip01_L_Clavicle', clavD: 'Bip01_R_Clavicle',
  brazoI: 'Bip01_L_UpperArm', brazoD: 'Bip01_R_UpperArm', anteI: 'Bip01_L_Forearm', anteD: 'Bip01_R_Forearm',
  manoI: 'Bip01_L_Hand', manoD: 'Bip01_R_Hand',
} as const
type Hueso = keyof typeof HUESOS

// La ropa de trabajo, en metros y en la pose de reposo (y arriba, z adelante).
// Medido en el modelo: el cuello en y = 1,45, las clavículas en 1,40.
const ROPA = {
  /** El eje del cuello (x, la altura del cuello de atrás, z). */
  cuello: new THREE.Vector3(0, 1.462, -0.06),
  /** Cuánto baja el cuello adelante (un cuello redondo, no un escote). */
  bajadaAdelante: 0.034,
  /** Dónde se cierran las solapas (el botón del saco). */
  boton: 1.2,
  /** La mitad del ancho de la V del saco a la altura del cuello. */
  anchoV: 0.05,
  saco: '#1a1d48',
  blusa: '#c7c0b4',
}

// La piel: «wrap lighting» con tinte rojizo (la luz que atraviesa la piel),
// solo donde no hay ropa.
const PIEL_SSS = THREE.ShaderChunk.lights_physical_pars_fragment.replace(
  'reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );',
  `#ifdef PIEL_SSS
    float envuelve = saturate( ( dot( geometryNormal, directLight.direction ) + 0.5 ) / 1.5 );
    vec3 dispersa = max( envuelve - dotNL, 0.0 ) * vec3( 0.95, 0.36, 0.24 ) * directLight.color * 0.8 * ( 1.0 - gRopa );
    reflectedLight.directDiffuse += ( irradiance + dispersa ) * diffuseBRDF * ( 1.0 - F );
  #else
    reflectedLight.directDiffuse += irradiance * diffuseBRDF * ( 1.0 - F );
  #endif`,
)

type Uniformes = {
  uRimColor: { value: THREE.Color }
  uRimFuerza: { value: number }
  uMarcoTorso: { value: THREE.Matrix4 }
  uCuello: { value: THREE.Vector3 }
  uBajada: { value: number }
  uBoton: { value: number }
  uAnchoV: { value: number }
  uSaco: { value: THREE.Color }
  uBlusa: { value: THREE.Color }
}

function parchear(mat: THREE.MeshPhysicalMaterial, U: Uniformes, { sss = false, borde = 1, ropa = false } = {}) {
  mat.defines = { ...(mat.defines ?? {}), ...(sss ? { PIEL_SSS: '' } : {}), ...(ropa ? { ROPA_DE_TRABAJO: '' } : {}) }
  mat.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, U)
    sh.vertexShader = 'uniform mat4 uMarcoTorso;\nvarying vec3 vRopa;\n' + sh.vertexShader.replace(
      '#include <skinning_vertex>',
      '#include <skinning_vertex>\n vRopa = ( uMarcoTorso * modelMatrix * vec4( transformed, 1.0 ) ).xyz;',
    )
    const ropaGlsl = `
      #ifdef ROPA_DE_TRABAJO
      {
        vec3 pr = vRopa;
        vec2 dc = vec2( pr.x - uCuello.x, pr.z - uCuello.z );
        float frente = max( 0.0, dc.y / max( length( dc ), 1e-4 ) );
        float yCuello = uCuello.y - uBajada * frente * frente;
        float aa = 0.0022;
        float cubre = 1.0 - smoothstep( yCuello - aa, yCuello + aa, pr.y );
        float enFrente = smoothstep( 0.45, 0.75, frente );
        float altura = clamp( ( pr.y - uBoton ) / max( yCuello - uBoton, 1e-3 ), 0.0, 1.0 );
        float ax = abs( pr.x - uCuello.x );
        float sobreBoton = smoothstep( uBoton - aa, uBoton + aa, pr.y );
        // La blusa se ve en la V del saco, que se cierra en el botón.
        float anchoV = uAnchoV * altura;
        float blusa = ( 1.0 - smoothstep( anchoV - aa, anchoV + aa, ax ) ) * sobreBoton * enFrente;
        // La solapa: afuera de la V, angosta junto al cuello y más ancha hacia
        // abajo, como un saco de verdad; sigue alrededor del cuello (el cuello
        // del saco). El doblez (luz) va contra la blusa y la costura (sombra)
        // del lado de afuera.
        float dentroSolapa = ax - anchoV;
        float anchoSolapa = mix( 0.062, 0.02, altura ) * smoothstep( uBoton - 0.02, uBoton + 0.06, pr.y );
        float solapa = ( 1.0 - smoothstep( anchoSolapa - aa, anchoSolapa + aa, dentroSolapa ) ) * ( 1.0 - blusa ) * enFrente;
        float cuelloDelSaco = ( 1.0 - smoothstep( 0.016, 0.02, yCuello - pr.y ) ) * ( 1.0 - blusa );
        solapa = max( solapa, cuelloDelSaco );
        float doblez = ( 1.0 - smoothstep( 0.0, 0.005, dentroSolapa ) ) * step( 0.0, dentroSolapa ) * enFrente * sobreBoton;
        float costura = ( 1.0 - smoothstep( 0.0, 0.0035, abs( dentroSolapa - anchoSolapa ) ) ) * enFrente * sobreBoton;
        float sombraBlusa = ( 1.0 - smoothstep( 0.0, 0.008, anchoV - ax ) ) * blusa;
        // El cuello redondo de la blusa: una franja apenas más oscura.
        float ribete = ( 1.0 - smoothstep( 0.0, 0.006, yCuello - pr.y ) ) * blusa;
        vec3 ropa = mix( uSaco, uSaco * 1.35, solapa );
        ropa = mix( ropa, uSaco * 2.2, doblez * 0.6 );
        ropa *= 1.0 - 0.55 * costura;
        vec3 conBlusa = uBlusa * ( 1.0 - 0.16 * ribete ) * ( 1.0 - 0.5 * sombraBlusa );
        ropa = mix( ropa, conBlusa, blusa );
        diffuseColor.rgb = mix( diffuseColor.rgb, ropa, cubre );
        gRopa = cubre;
        gBlusa = blusa * cubre;
      }
      #endif`
    sh.fragmentShader = [
      'uniform vec3 uRimColor;', 'uniform float uRimFuerza;', 'uniform vec3 uCuello;', 'uniform float uBajada;',
      'uniform float uBoton;', 'uniform float uAnchoV;', 'uniform vec3 uSaco;', 'uniform vec3 uBlusa;',
      'varying vec3 vRopa;', 'float gRopa = 0.0;', 'float gBlusa = 0.0;', '',
    ].join('\n') + sh.fragmentShader
      .replace('#include <lights_physical_pars_fragment>', PIEL_SSS)
      .replace('#include <map_fragment>', '#include <map_fragment>\n' + ropaGlsl)
      .replace('#include <roughnessmap_fragment>',
        '#include <roughnessmap_fragment>\n roughnessFactor = mix( roughnessFactor, mix( 0.82, 0.62, gBlusa ), gRopa );')
      // La ropa brilla igual en los dos materiales (si no, se nota dónde
      // termina uno y empieza el otro): sin el relieve de la piel ni de la
      // remera, con el mismo brillo.
      .replace('#include <normal_fragment_maps>',
        '#include <normal_fragment_maps>\n normal = normalize( mix( normal, nonPerturbedNormal, gRopa * 0.85 ) );')
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
        #ifdef USE_SHEEN
          material.sheenColor = mix( material.sheenColor, mix( vec3( 0.16, 0.17, 0.32 ), vec3( 0.22 ), gBlusa ), gRopa );
          material.sheenRoughness = mix( material.sheenRoughness, 0.5, gRopa );
        #endif
        material.specularColor = mix( material.specularColor, vec3( 0.03 ), gRopa );
        material.specularColorBlended = mix( material.specularColorBlended, vec3( 0.03 ), gRopa );`)
      .replace('#include <opaque_fragment>',
        `outgoingLight += uRimColor * pow( 1.0 - saturate( dot( normal, geometryViewDir ) ), 3.0 ) * uRimFuerza * mix( ${borde.toFixed(2)}, 1.0, gRopa )
          * smoothstep( 0.03, 0.2, dot( diffuseColor.rgb, vec3( 0.3, 0.59, 0.11 ) ) + 0.15 * gRopa );
        #include <opaque_fragment>`)
  }
  mat.customProgramCacheKey = () => `clara-${sss}-${borde}-${ropa}`
  mat.needsUpdate = true
  return mat
}

const _v1 = new THREE.Vector3()
const _v2 = new THREE.Vector3()
const _q1 = new THREE.Quaternion()
const _q2 = new THREE.Quaternion()
const _qd = new THREE.Quaternion()
const _qp = new THREE.Quaternion()
const _e = new THREE.Euler()
const _m = new THREE.Matrix4()

/**
 * Carga el modelo y arma la escena en el lienzo. Tira si no hay WebGL 2 o si
 * el modelo no carga. Si falla después de crear el renderer (el modelo no
 * baja, faltan huesos, la CSP no deja el decodificador), suelta lo que armó
 * y el contexto WebGL antes de tirar: si no, cada intento dejaba un contexto
 * tomado (revisión del 03/12/2026).
 */
export async function crearEscena(lienzo: HTMLCanvasElement, op: OpcionesDeEscena): Promise<EscenaDeClara> {
  const renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: true, powerPreference: 'high-performance' })
  const aSoltar: { dispose(): void }[] = []
  try {
    return await armarEscena(renderer, op, aSoltar)
  } catch (err) {
    for (const r of aSoltar.reverse()) r.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    throw err
  }
}

async function armarEscena(
  renderer: THREE.WebGLRenderer, op: OpcionesDeEscena, aSoltar: { dispose(): void }[],
): Promise<EscenaDeClara> {
  const maxPixeles = op.movil ? 1.25 : 1.5
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxPixeles))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.NeutralToneMapping
  renderer.toneMappingExposure = 0.95
  renderer.shadowMap.enabled = false

  const scene = new THREE.Scene()
  const pmrem = new THREE.PMREMGenerator(renderer)
  aSoltar.push(pmrem)
  const ambiente = pmrem.fromScene(new RoomEnvironment(), 0.04)
  aSoltar.push(ambiente)
  scene.environment = ambiente.texture
  scene.environmentIntensity = 0.45

  // Un plano medio corto: la cara grande y, abajo, el cuello del saco.
  const camara = new THREE.PerspectiveCamera(20, 1, 0.05, 20)
  const MIRA = new THREE.Vector3(0, 1.552, 0)
  camara.position.set(0, 1.605, 1.4)
  camara.lookAt(MIRA)

  // Luz cálida y pareja, sin sombras dinámicas ni brillos de color que traben navegadores modestos.
  const principal = new THREE.DirectionalLight(0xfff3e8, 2.2)
  principal.position.set(1.25, 2.15, 1.25)
  principal.target.position.set(0, 1.5, 0)
  const relleno = new THREE.DirectionalLight(0xffffff, 0.65)
  relleno.position.set(-1.4, 1.7, 1.2)
  const cielo = new THREE.HemisphereLight(0xfff8f0, 0x705f55, 0.7)
  scene.add(principal, principal.target, relleno, cielo)

  const U: Uniformes = {
    uRimColor: { value: new THREE.Color(0xf3e5d8) },
    uRimFuerza: { value: 0.08 },
    uMarcoTorso: { value: new THREE.Matrix4() },
    uCuello: { value: ROPA.cuello.clone() },
    uBajada: { value: ROPA.bajadaAdelante },
    uBoton: { value: ROPA.boton },
    uAnchoV: { value: ROPA.anchoV },
    uSaco: { value: new THREE.Color(ROPA.saco) },
    uBlusa: { value: new THREE.Color(ROPA.blusa) },
  }

  // El modelo.
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder)
  const gltf = await loader.loadAsync(op.url)
  const modelo = gltf.scene
  const porNombre: Record<string, THREE.Bone> = {}
  const mallas: THREE.Mesh[] = []
  modelo.traverse(o => {
    if ((o as THREE.Bone).isBone) porNombre[o.name] = o as THREE.Bone
    if ((o as THREE.Mesh).isMesh) mallas.push(o as THREE.Mesh)
  })
  const huesos = {} as Record<Hueso, THREE.Bone | undefined>
  for (const k of Object.keys(HUESOS) as Hueso[]) huesos[k] = porNombre[HUESOS[k]]
  if (!huesos.cabeza || !huesos.columna2) throw new Error('El modelo no tiene los huesos de la cabeza')
  scene.add(modelo)
  modelo.updateMatrixWorld(true)

  // glTF guarda el color del brillo de terciopelo (sheen) pero no su intensidad: se repone.
  // La tela, con un brillo apagado: es un saco de trabajo, no una remera de lycra.
  const SHEEN: Record<string, number> = { piel: 0.1, tela: 0.28, pelo: 0.18 }
  for (const m of mallas) {
    const mat = m.material as THREE.MeshPhysicalMaterial
    mat.vertexColors = false
    if (mat.name in SHEEN) mat.sheen = SHEEN[mat.name]
    if (mat.name === 'tela') mat.sheenColor.set('#5b5f9e')
    // En Rocketbox el cuello y el pecho son de la textura de la cabeza («piel»):
    // la ropa va en los dos materiales, por debajo del cuello redondo.
    if (mat.name === 'piel') parchear(mat, U, { sss: true, borde: 0.6, ropa: true })
    else if (mat.name === 'tela') parchear(mat, U, { sss: true, borde: 1.2, ropa: true })
    else if (mat.name === 'pelo') {
      mat.alphaToCoverage = true
      mat.side = THREE.DoubleSide
      parchear(mat, U, { borde: 0.8 })
    }
    m.castShadow = false
    m.receiveShadow = false
    m.frustumCulled = false
  }

  // Los brazos, abajo (el modelo viene con los brazos abiertos).
  const girarHacia = (hueso: THREE.Bone, hijo: THREE.Object3D, destino: THREE.Vector3) => {
    modelo.updateMatrixWorld(true)
    hueso.getWorldPosition(_v1)
    hijo.getWorldPosition(_v2)
    const dir = _v2.sub(_v1).normalize()
    const qd = new THREE.Quaternion().setFromUnitVectors(dir, destino.clone().normalize())
    hueso.parent!.getWorldQuaternion(_q1)
    hueso.getWorldQuaternion(_q2)
    hueso.quaternion.copy(_q1.clone().invert().multiply(qd).multiply(_q2))
    modelo.updateMatrixWorld(true)
  }
  for (const [lado, signo] of [['I', 1], ['D', -1]] as const) {
    const brazo = huesos[`brazo${lado}`]
    const ante = huesos[`ante${lado}`]
    const mano = huesos[`mano${lado}`]
    if (!brazo || !ante) continue
    girarHacia(brazo, ante, new THREE.Vector3(0.2 * signo, -1, -0.04))
    if (mano) girarHacia(ante, mano, new THREE.Vector3(0.1 * signo, -1, 0.35))
  }
  const reposo: Partial<Record<Hueso, THREE.Quaternion>> = {}
  for (const k of ['columna1', 'columna2', 'cuello', 'cabeza', 'ojoI', 'ojoD', 'clavI', 'clavD'] as Hueso[]) {
    if (huesos[k]) reposo[k] = huesos[k]!.quaternion.clone()
  }
  modelo.updateMatrixWorld(true)
  const torsoEnReposo = huesos.columna2.matrixWorld.clone()

  // Las córneas: una esfera apenas más grande que cada ojo, que solo suma el brillo húmedo.
  const corneas: THREE.Mesh[] = []
  for (const k of ['ojoI', 'ojoD'] as const) {
    const hueso = huesos[k]
    if (!hueso) continue
    const r = 0.0161
    const esfera = new THREE.Mesh(new THREE.SphereGeometry(r * 1.015, 32, 24),
      new THREE.MeshPhysicalMaterial({
        color: 0x000000, roughness: 0.04, metalness: 0, specularIntensity: 1, transparent: true,
        blending: THREE.AdditiveBlending, depthWrite: false, envMapIntensity: 1.2,
      }))
    esfera.renderOrder = 2
    hueso.add(esfera)
    esfera.scale.setScalar(1 / hueso.getWorldScale(new THREE.Vector3()).x)
    corneas.push(esfera)
  }

  // Los gestos de la cara: el mapa de nombre → índice de cada malla.
  const conGestos = mallas
    .filter(m => m.morphTargetDictionary && m.morphTargetInfluences)
    .map(m => ({ malla: m, mapa: m.morphTargetDictionary! }))
  const todos = new Set<string>()
  for (const { mapa } of conGestos) for (const k of Object.keys(mapa)) todos.add(k)

  // -------------------------------------------------------------------------
  // La animación
  // -------------------------------------------------------------------------
  let cara: Cara = 'inicio'
  let hablando = false
  let calidadBaja = false
  const actual: Gestos = {}
  const pose = { cabeceo: 0, giro: 0, inclinacion: 0, ojoX: 0, ojoY: 0 }

  const girar = (k: Hueso, x: number, y: number, z: number) => {
    const h = huesos[k]
    const r = reposo[k]
    if (!h || !r || !h.parent) return
    h.parent.getWorldQuaternion(_qp)
    _qd.setFromEuler(_e.set(x, y, z, 'YXZ'))
    h.quaternion.copy(_qp).invert().multiply(_qd).multiply(_qp).multiply(r)
  }

  const objetivos = (): { obj: Gestos; apertura: number } => {
    const obj: Gestos = { ...GESTOS[cara] }
    let apertura = 0
    const boca = hablando ? op.boca() : null
    if (boca) {
      const { pesos, mandibula } = pesosDeBoca(boca.linea, boca.ms, boca.texto, boca.nivel)
      for (const k in pesos) obj[k] = Math.max(obj[k] ?? 0, pesos[k])
      obj.jawOpen = mandibula
      apertura = mandibula
    }
    return { obj, apertura }
  }

  const actualizar = (t: number, dt: number) => {
    const { obj, apertura } = objetivos()
    for (const k of todos) {
      const rapido = k.startsWith('viseme_') || k === 'jawOpen'
      const a = op.reducido ? 1 : 1 - Math.exp(-dt * (rapido ? 28 : 5))
      actual[k] = (actual[k] ?? 0) + ((obj[k] ?? 0) - (actual[k] ?? 0)) * a
    }
    const p = op.reducido ? 0 : parpadeo(t)
    const caido = PARPADO[cara]
    actual.eyeBlinkLeft = actual.eyeBlinkRight = caido + p * (1 - caido)

    const meta = poseEn(t, cara, apertura, op.reducido)
    const a = op.reducido ? 1 : 1 - Math.exp(-dt * 3.2)
    pose.cabeceo += (meta.cabeceo - pose.cabeceo) * a
    pose.giro += (meta.giro - pose.giro) * a
    pose.inclinacion += (meta.inclinacion - pose.inclinacion) * a
    // Los ojos compensan parte del giro de la cabeza (siguen mirando a quien habla).
    const metaX = meta.mirarFijo ? meta.ojoX : meta.ojoX - pose.giro * 0.8
    const metaY = meta.mirarFijo ? meta.ojoY : meta.ojoY - pose.cabeceo * 0.6
    const b = op.reducido ? 1 : 1 - Math.exp(-dt * 18)
    pose.ojoX += (metaX - pose.ojoX) * b
    pose.ojoY += (metaY - pose.ojoY) * b
    const r = meta.respiracion
    girar('columna1', r * 0.006, 0, 0)
    girar('columna2', r * 0.008, 0, 0)
    girar('clavI', 0, 0, -r * 0.01)
    girar('clavD', 0, 0, r * 0.01)
    girar('cuello', pose.cabeceo * 0.4, pose.giro * 0.4, pose.inclinacion * 0.4)
    girar('cabeza', pose.cabeceo * 0.6, pose.giro * 0.6, pose.inclinacion * 0.6)
    girar('ojoI', pose.ojoY, pose.ojoX, 0)
    girar('ojoD', pose.ojoY, pose.ojoX, 0)
    // Los párpados acompañan la mirada vertical.
    const arriba = Math.min(1, Math.max(0, -pose.ojoY) * 2.2)
    const abajo = Math.min(1, Math.max(0, pose.ojoY) * 2.2)
    actual.eyeLookUpLeft = actual.eyeLookUpRight = arriba
    actual.eyeLookDownLeft = actual.eyeLookDownRight = abajo
    for (const { malla, mapa } of conGestos) {
      const influencias = malla.morphTargetInfluences!
      for (const k in mapa) influencias[mapa[k]] = actual[k] ?? 0
    }
    // La ropa sigue al torso: de dónde está ahora a la pose de reposo.
    modelo.updateMatrixWorld(true)
    U.uMarcoTorso.value.copy(torsoEnReposo).multiply(_m.copy(huesos.columna2!.matrixWorld).invert())

    U.uRimFuerza.value = 0.08 + (cara === 'hablando' ? apertura * 0.08 : 0)
  }

  let ancho = 1
  let alto = 1
  let bucle = false
  let inicio = performance.now()
  let antes = inicio
  let ultimoDibujo = 0

  const escena: EscenaDeClara = {
    fijar(e) {
      cara = e.cara
      hablando = e.hablando
      if (!bucle || op.reducido) escena.dibujar()
    },
    ajustar(w, h) {
      ancho = Math.max(1, Math.round(w))
      alto = Math.max(1, Math.round(h))
      renderer.setSize(ancho, alto, false)
      camara.aspect = ancho / alto
      camara.updateProjectionMatrix()
      if (!bucle || op.reducido) escena.dibujar()
    },
    bajarCalidad() {
      if (calidadBaja) return
      calidadBaja = true
      renderer.setPixelRatio(1)
      renderer.setSize(ancho, alto, false)
    },
    arrancar(alCuadro) {
      bucle = true
      inicio = performance.now()
      antes = inicio
      renderer.setAnimationLoop(() => {
        const ahora = performance.now()
        const dtMs = ahora - antes
        // Sin hablar alcanza con 30 cuadros por segundo; al hablar se conserva la sincronización labial.
        if (!hablando && (op.reducido || ahora - ultimoDibujo < 30)) return
        antes = ahora
        ultimoDibujo = ahora
        actualizar((ahora - inicio) / 1000, Math.min(0.1, dtMs / 1000))
        renderer.render(scene, camara)
        alCuadro?.(dtMs)
      })
    },
    detener() {
      bucle = false
      renderer.setAnimationLoop(null)
    },
    congelarEn(t) {
      escena.detener()
      for (let x = 0; x <= t; x += 1 / 60) actualizar(x, 1 / 60)
      actualizar(t, 1 / 60)
      renderer.render(scene, camara)
    },
    dibujar() {
      actualizar((performance.now() - inicio) / 1000, 1)
      renderer.render(scene, camara)
    },
    destruir() {
      escena.detener()
      modelo.traverse(o => {
        const m = o as THREE.Mesh
        if (!m.isMesh) return
        m.geometry.dispose()
        const mats = Array.isArray(m.material) ? m.material : [m.material]
        for (const mat of mats) {
          for (const v of Object.values(mat)) if (v instanceof THREE.Texture) v.dispose()
          mat.dispose()
        }
      })
      for (const c of corneas) c.geometry.dispose()
      ambiente.dispose()
      pmrem.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
    },
  }
  return escena
}
