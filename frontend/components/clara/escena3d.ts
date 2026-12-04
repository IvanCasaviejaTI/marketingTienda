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
 * - Luces: la principal cálida con sombra suave, la de relleno fría y dos de
 *   contorno (cian y violeta), más un borde de Fresnel del color del estado:
 *   el brillo de «holograma» que dice que es una IA.
 * - Animación (rehecha el 03/12/2026, Ivan: «se está trancando el avatar…
 *   no se ve que mueva la cara»), en capas:
 *   1. El cuerpo y la cabeza con captura de movimiento real de Rocketbox
 *      (MIT, el mismo esqueleto), con fundidos entre hablar y escuchar
 *      (lib/clara/captura.ts decide qué toma suena).
 *   2. La vida: asentir en los énfasis, cejas en las preguntas, parpadeo
 *      después de las comas, miradas, respiración y microgestos
 *      (lib/clara/vida.ts).
 *   3. La boca por sílaba: la mandíbula abre en cada vocal y cierra entre
 *      sílabas, los labios toman la forma de la vocal y la p, la b y la m
 *      cierran de verdad (lib/clara/boca3d.ts), unos ms antes que la voz.
 *   Todo se suaviza con resortes críticamente amortiguados (aceleran y
 *   frenan sin saltos), los ojos compensan el giro de la cabeza para seguir
 *   mirando a quien habla, y en cada cuadro no se crea ningún objeto.
 * - Fluidez: dibuja a la frecuencia de la pantalla (el tope de 30 cuadros
 *   queda solo para el celular sin hablar) y las sombras se recalculan un
 *   cuadro sí y uno no (la cabeza se mueve lento: no se nota).
 * - Con movimiento reducido, quieta: se dibuja solo cuando cambia algo.
 */
import * as THREE from 'three'
import { GLTFLoader, type GLTF } from 'three/addons/loaders/GLTFLoader.js'
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { BOCA_QUIETA_3D, COLOR_DE_ESTADO, GESTOS, PARPADO, factorDeVolumen } from '@/lib/clara/escena3d'
import {
  ADELANTO_MS, CANALES_BOCA, CANALES_DE_CIERRE, ESPERA_EN_REPOSO_MS, bocaEn, msParaLaBoca, planDeBoca, relojSuave, salidaDeBoca,
  seguirReloj, type PlanDeBoca,
} from '@/lib/clara/boca3d'
import { MICROGESTOS, Vida, resorte, senalesNuevas, type EntradaDeVida } from '@/lib/clara/vida'
import { Captura, LIMITE_DE_HUESO, LIMITE_POR_DEFECTO, limitarGiro } from '@/lib/clara/captura'
import { msDeLaFrase, nivelDeLaFrase, topeDeLaFrase, type FraseQueSuena } from '@/lib/clara/audio'
import type { Cara, EstadoClara } from '@/lib/clara/estado'
import type { Tramo } from '@/lib/clara/visemas'

export type OpcionesDeEscena = {
  /** Dónde está el modelo (public/clara/clara.glb). */
  url: string
  /** Con movimiento reducido: quieta, sin bucle. */
  reducido: boolean
  /** En el celular: menos píxeles y sombras más chicas. */
  movil: boolean
  /** La frase que está sonando (la pide cada cuadro; null si no suena ninguna). */
  boca: () => FraseQueSuena | null
}

/** La semilla del azar de la animación (la misma semilla, la misma animación: las capturas se repiten). */
const SEMILLA = 20261203

/** Cuánto tardan en recorrer la mitad del camino (s): la boca rápido, los gestos más lento. */
const SEMIVIDA = { boca: 0.028, cierre: 0.016, gesto: 0.15, micro: 0.4, cabeza: 0.11, ojos: 0.022 }

export type EscenaDeClara = {
  /** Dónde cae la cabeza en el lienzo (0 a 1), para ubicar el anillo de atrás. */
  cabezaEnPantalla(): { x: number; y: number } | null
  /** El estado de la página: la cara, el color y si habla. */
  fijar(e: { cara: Cara; estado: EstadoClara; hablando: boolean }): void
  ajustar(ancho: number, alto: number): void
  /** Sin sombras, sin polvo y con menos píxeles (el equipo es lento). */
  bajarCalidad(): void
  /** Arranca el bucle; `alCuadro` recibe lo que tardó cada cuadro (ms). */
  arrancar(alCuadro?: (ms: number) => void): void
  detener(): void
  /** Para capturas: simula desde 0 hasta el segundo `t` y dibuja ese instante. */
  congelarEn(t: number): void
  /** Dibuja una vez (con movimiento reducido, cuando cambia algo). */
  dibujar(): void
  /** Para el modo diagnóstico (?diagnostico=1): la placa de video, los píxeles por píxel y la calidad. */
  info(): { placa: string; pixeles: number; calidad: 'alta' | 'baja' }
  destruir(): void
}

// Los huesos de Rocketbox que se mueven.
const HUESOS = {
  columna0: 'Bip01_Spine', columna1: 'Bip01_Spine1', columna2: 'Bip01_Spine2', cuello: 'Bip01_Neck', cabeza: 'Bip01_Head',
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

/** El polvo de luz: detrás y a los costados, nunca delante de la cara. */
function polvoDeLuz(escala: number) {
  const N = 220
  const pos = new Float32Array(N * 3)
  const fase = new Float32Array(N)
  let s = 7
  const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647
  for (let i = 0; i < N; i++) {
    const ang = rnd() * Math.PI * 2
    const rad = 0.28 + rnd() * 0.55
    pos[i * 3] = Math.cos(ang) * rad
    pos[i * 3 + 1] = 1.05 + rnd() * 0.9
    pos[i * 3 + 2] = -0.25 - rnd() * 0.7
    fase[i] = rnd() * 100
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  g.setAttribute('fase', new THREE.BufferAttribute(fase, 1))
  const m = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uT: { value: 0 }, uColor: { value: new THREE.Color(0x67e8f9) }, uEscala: { value: escala } },
    vertexShader: `attribute float fase; uniform float uT; uniform float uEscala; varying float vA;
      void main(){ vec3 p = position; float t = uT*0.05 + fase;
        p.y = 1.05 + mod(p.y - 1.05 + uT*0.018 + fase*0.01, 0.9);
        p.x += sin(t*2.1)*0.015; p.z += cos(t*1.7)*0.015;
        vA = smoothstep(0.0,0.12,p.y-1.05) * (1.0 - smoothstep(0.7,0.9,p.y-1.05)) * (0.35 + 0.65*abs(sin(t*3.0)));
        vec4 mv = modelViewMatrix * vec4(p,1.0); gl_Position = projectionMatrix * mv;
        gl_PointSize = (1.6 + 2.2*fract(fase*7.13)) * uEscala * (1.4 / -mv.z); }`,
    fragmentShader: `uniform vec3 uColor; varying float vA;
      void main(){ float d = length(gl_PointCoord-0.5); if (d>0.5) discard; float a = smoothstep(0.5,0.0,d);
        gl_FragColor = vec4(uColor * a * vA * 0.9, 1.0); }`,
  })
  const puntos = new THREE.Points(g, m)
  puntos.frustumCulled = false
  return puntos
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
 * Suelta el hilo un momento entre los pasos pesados de la carga (crear el
 * contexto WebGL y preparar el entorno): la página responde entre uno y otro
 * en vez de quedar trabada de un saque (revisión del 03/12/2026: era una
 * tarea de 1,5 s y ahora son dos de 0,8 y 0,5).
 */
function cederElHilo(): Promise<void> {
  return new Promise(listo => setTimeout(listo, 0))
}

/**
 * Carga el modelo y arma la escena en el lienzo. Tira si no hay WebGL 2 o si
 * el modelo no carga. Si falla después de crear el renderer (el modelo no
 * baja, faltan huesos, la CSP no deja el decodificador), suelta lo que armó
 * y el contexto WebGL antes de tirar: si no, cada intento dejaba un contexto
 * tomado (revisión del 03/12/2026).
 */
export async function crearEscena(lienzo: HTMLCanvasElement, op: OpcionesDeEscena): Promise<EscenaDeClara> {
  // El modelo se empieza a bajar antes que nada: crear el contexto WebGL y preparar el entorno tardan.
  const cargando = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(op.url)
  cargando.catch(() => {}) // si falla antes de esperarlo, el error sale al esperarlo (en armarEscena)
  const renderer = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: true, powerPreference: 'high-performance' })
  const aSoltar: { dispose(): void }[] = []
  try {
    await cederElHilo()
    return await armarEscena(renderer, op, cargando, aSoltar)
  } catch (err) {
    for (const r of aSoltar.reverse()) r.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
    throw err
  }
}

async function armarEscena(
  renderer: THREE.WebGLRenderer, op: OpcionesDeEscena, cargando: Promise<GLTF>, aSoltar: { dispose(): void }[],
): Promise<EscenaDeClara> {
  // En la compu, al menos 1,5 píxeles por píxel de pantalla: en un monitor común (1x) el flequillo y
  // los bordes de la cara se veían serruchados, y la placa de video sobra (la escena tarda ~2 ms).
  const pixeles = op.movil ? Math.min(window.devicePixelRatio || 1, 1.5) : Math.min(2, Math.max(1.5, window.devicePixelRatio || 1))
  renderer.setPixelRatio(pixeles)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.NeutralToneMapping
  renderer.toneMappingExposure = 0.95
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  // Las sombras se recalculan cuando lo pide el bucle (un cuadro sí y uno no), no en cada cuadro.
  renderer.shadowMap.autoUpdate = false
  renderer.shadowMap.needsUpdate = true

  const scene = new THREE.Scene()
  const pmrem = new THREE.PMREMGenerator(renderer)
  aSoltar.push(pmrem)
  const ambiente = pmrem.fromScene(new RoomEnvironment(), 0.04)
  aSoltar.push(ambiente)
  scene.environment = ambiente.texture
  scene.environmentIntensity = 0.45
  await cederElHilo()

  // Un plano medio corto: la cara grande y, abajo, el cuello del saco.
  // (03/12/2026: más cerrado que antes, 17° en vez de 20°: la cara ocupa casi la mitad del alto y la
  // boca se ve más grande; con la cabeza moviéndose queda lugar a los costados.)
  const camara = new THREE.PerspectiveCamera(17, 1, 0.05, 20)
  const MIRA = new THREE.Vector3(0, 1.562, 0)
  camara.position.set(0, 1.605, 1.4)
  camara.lookAt(MIRA)

  // Luces: la principal cálida con sombra suave, el relleno frío y dos de contorno (cian y violeta).
  const principal = new THREE.DirectionalLight(0xfff0e2, 2.5)
  principal.position.set(1.25, 2.15, 1.25)
  principal.target.position.set(0, 1.5, 0)
  principal.castShadow = true
  principal.shadow.mapSize.set(op.movil ? 1024 : 2048, op.movil ? 1024 : 2048)
  Object.assign(principal.shadow.camera, { left: -0.35, right: 0.35, top: 0.35, bottom: -0.35, near: 0.5, far: 4 })
  principal.shadow.bias = -0.0004
  principal.shadow.normalBias = 0.012
  principal.shadow.radius = 5
  const relleno = new THREE.DirectionalLight(0xdbe4ff, 0.5)
  relleno.position.set(-1.4, 1.7, 1.2)
  const contornoCian = new THREE.SpotLight(0x22d3ee, 3.2, 6, 0.6, 0.6)
  contornoCian.position.set(-1.0, 1.62, -1.0)
  contornoCian.target.position.set(0, 1.5, 0)
  const contornoVioleta = new THREE.SpotLight(0x8b5cf6, 3, 6, 0.6, 0.6)
  contornoVioleta.position.set(1.05, 1.55, -0.95)
  contornoVioleta.target.position.set(0, 1.45, 0)
  for (const l of [contornoCian, contornoVioleta]) {
    l.castShadow = !op.movil
    l.shadow.mapSize.set(1024, 1024)
    l.shadow.bias = -0.0005
    l.shadow.normalBias = 0.01
    l.shadow.radius = 3
  }
  const cielo = new THREE.HemisphereLight(0xdbeafe, 0x1e1b4b, 0.35)
  scene.add(principal, principal.target, relleno, contornoCian, contornoCian.target, contornoVioleta, contornoVioleta.target, cielo)

  const polvo = polvoDeLuz(renderer.getPixelRatio())
  scene.add(polvo)
  aSoltar.push(polvo.geometry, polvo.material as THREE.Material)

  const U: Uniformes = {
    uRimColor: { value: new THREE.Color(COLOR_DE_ESTADO.inicio) },
    uRimFuerza: { value: 0.2 },
    uMarcoTorso: { value: new THREE.Matrix4() },
    uCuello: { value: ROPA.cuello.clone() },
    uBajada: { value: ROPA.bajadaAdelante },
    uBoton: { value: ROPA.boton },
    uAnchoV: { value: ROPA.anchoV },
    uSaco: { value: new THREE.Color(ROPA.saco) },
    uBlusa: { value: new THREE.Color(ROPA.blusa) },
  }

  // El modelo.
  const gltf = await cargando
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
  const materiales = new Set<THREE.Material>()
  for (const m of mallas) {
    const mat = m.material as THREE.MeshPhysicalMaterial
    materiales.add(mat)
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
    m.castShadow = true
    m.receiveShadow = true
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
  // La pose de reposo de los huesos que se animan (con los brazos ya abajo). Cada cuadro arranca de acá.
  const reposo: Partial<Record<Hueso, THREE.Quaternion>> = {}
  for (const k of ['columna0', 'columna1', 'columna2', 'cuello', 'cabeza', 'ojoI', 'ojoD', 'clavI', 'clavD'] as Hueso[]) {
    if (huesos[k]) reposo[k] = huesos[k]!.quaternion.clone()
  }
  const enReposo = (Object.keys(reposo) as Hueso[]).map(k => ({ hueso: huesos[k]!, q: reposo[k]! }))
  modelo.updateMatrixWorld(true)
  const torsoEnReposo = huesos.columna2.matrixWorld.clone()
  const cabezaEnReposo = huesos.cabeza.getWorldQuaternion(new THREE.Quaternion()).invert()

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

  // -------------------------------------------------------------------------
  // Los gestos de la cara: cada nombre de ARKit u Oculus con un número fijo
  // (canal), y cada malla con su tabla de canal por gesto. En cada cuadro se
  // trabaja sobre arreglos, sin crear objetos.
  // -------------------------------------------------------------------------
  const conGestos = mallas.filter(m => m.morphTargetDictionary && m.morphTargetInfluences)
  const nombres: string[] = []
  const canal = new Map<string, number>()
  for (const m of conGestos) {
    for (const k of Object.keys(m.morphTargetDictionary!)) if (!canal.has(k)) { canal.set(k, nombres.length); nombres.push(k) }
  }
  const NC = nombres.length
  const c = (nombre: string) => canal.get(nombre) ?? -1
  const tablas = conGestos.map(m => {
    const tabla = new Int16Array(m.morphTargetInfluences!.length).fill(-1)
    for (const [k, i] of Object.entries(m.morphTargetDictionary!)) tabla[i] = c(k)
    return { influencias: m.morphTargetInfluences!, tabla }
  })
  const plantillaDe = (g: Record<string, number>) => {
    const p = new Float32Array(NC)
    for (const [k, v] of Object.entries(g)) if (c(k) >= 0) p[c(k)] = v
    return p
  }
  const plantillas = Object.fromEntries((Object.keys(GESTOS) as Cara[]).map(k => [k, plantillaDe(GESTOS[k])])) as Record<Cara, Float32Array>
  const bocaQuieta = plantillaDe(BOCA_QUIETA_3D)
  const deLaBoca = Int16Array.from(CANALES_BOCA, n => c(n))
  const deCierre = new Uint8Array(CANALES_BOCA.length)
  for (const i of CANALES_DE_CIERRE) deCierre[i] = 1
  const deMicro = Int16Array.from(MICROGESTOS, n => c(n))
  const semivida = new Float32Array(NC).fill(SEMIVIDA.gesto)
  for (let i = 0; i < CANALES_BOCA.length; i++) if (deLaBoca[i] >= 0) semivida[deLaBoca[i]] = deCierre[i] ? SEMIVIDA.cierre : SEMIVIDA.boca
  for (const i of deMicro) if (i >= 0) semivida[i] = SEMIVIDA.micro
  const C = {
    jaw: c('jawOpen'), parpadoI: c('eyeBlinkLeft'), parpadoD: c('eyeBlinkRight'),
    arribaI: c('eyeLookUpLeft'), arribaD: c('eyeLookUpRight'), abajoI: c('eyeLookDownLeft'), abajoD: c('eyeLookDownRight'),
    cejaAdentro: c('browInnerUp'), cejaI: c('browOuterUpLeft'), cejaD: c('browOuterUpRight'),
    sonrisaI: c('mouthSmileLeft'), sonrisaD: c('mouthSmileRight'),
  }
  // Los canales que no pasan por el resorte (se escriben directo).
  const directos = new Uint8Array(NC)
  for (const i of [C.parpadoI, C.parpadoD, C.arribaI, C.arribaD, C.abajoI, C.abajoD]) if (i >= 0) directos[i] = 1

  // -------------------------------------------------------------------------
  // La captura de movimiento: las tomas de clara.glb (si el modelo las trae)
  // -------------------------------------------------------------------------
  const huesosDeCaptura: THREE.Bone[] = []
  const reposoDeCaptura: THREE.Quaternion[] = []
  const pistas = gltf.animations.map(clip => clip.tracks.flatMap(pista => {
    if (!pista.name.endsWith('.quaternion')) return []
    const hueso = porNombre[pista.name.slice(0, -'.quaternion'.length)]
    if (!hueso) return []
    let i = huesosDeCaptura.indexOf(hueso)
    if (i < 0) {
      i = huesosDeCaptura.push(hueso) - 1
      reposoDeCaptura.push(hueso.quaternion.clone())
    }
    return [{ hueso: i, leer: new THREE.QuaternionLinearInterpolant(pista.times, pista.values, 4, new Float32Array(4)) }]
  }))
  const clips = gltf.animations.map(a => ({ nombre: a.name, duracion: a.duration }))
  const suma = new Float32Array(huesosDeCaptura.length * 4)
  // Hasta cuánto gira cada hueso con la captura (ninguna toma se pasa: lib/clara/captura.ts).
  const limites = Float32Array.from(huesosDeCaptura, h => LIMITE_DE_HUESO[h.name] ?? LIMITE_POR_DEFECTO)
  const delta = new Float32Array(4)

  // -------------------------------------------------------------------------
  // La animación
  // -------------------------------------------------------------------------
  let cara: Cara = 'inicio'
  let estado: EstadoClara = 'inicio'
  let hablando = false
  let calidadBaja = false
  const actual = new Float32Array(NC)
  const velocidad = new Float32Array(NC)
  const meta = new Float32Array(NC)
  const boca = salidaDeBoca()
  let vida = new Vida(SEMILLA)
  let captura = new Captura(clips, SEMILLA + 1)
  const senales = senalesNuevas()
  const entrada: EntradaDeVida = { cara, hablando: false, plan: null, msBoca: null, reducido: op.reducido }
  let reloj = relojSuave()
  let plan: PlanDeBoca | null = null
  let lineaDelPlan: Tramo[] | null = null
  // La cabeza (cabeceo, giro, inclinación) y los ojos (x, y), con sus velocidades.
  const pose = new Float32Array(5)
  const velPose = new Float32Array(5)
  const colores = Object.fromEntries(Object.entries(COLOR_DE_ESTADO).map(([k, v]) => [k, new THREE.Color(v)])) as Record<EstadoClara, THREE.Color>

  /** Gira un hueso en ejes del mundo (x: adelante/atrás, y: a los costados, z: ladeado), encima de su pose de ahora. */
  const girar = (h: THREE.Bone | undefined, x: number, y: number, z: number) => {
    if (!h || !h.parent || (x === 0 && y === 0 && z === 0)) return
    h.parent.getWorldQuaternion(_qp)
    _qd.setFromEuler(_e.set(x, y, z, 'YXZ'))
    _q1.copy(_qp).invert().multiply(_qd).multiply(_qp)
    h.quaternion.premultiply(_q1)
  }

  /**
   * La captura de movimiento: la suma de las tomas que suenan (con sus pesos), encima del reposo, y cada
   * hueso con su límite suave (un gesto grande de la actriz no se ve exagerado).
   */
  const aplicarCaptura = () => {
    suma.fill(0)
    let total = 0
    for (const toma of captura.tomas) {
      if (!toma.activa || toma.peso <= 0) continue
      total += toma.peso
      for (const p of pistas[toma.clip]) {
        const q = p.leer.evaluate(toma.t)
        const s = q[3] < 0 ? -toma.peso : toma.peso
        const o = p.hueso * 4
        suma[o] += q[0] * s
        suma[o + 1] += q[1] * s
        suma[o + 2] += q[2] * s
        suma[o + 3] += q[3] * s
      }
    }
    if (total <= 0) return
    const amp = captura.amplitud
    for (let i = 0; i < huesosDeCaptura.length; i++) {
      const o = i * 4
      // Lo que no suma 1 (al empezar un fundido) queda en reposo; la amplitud acerca todo al reposo.
      const w = suma[o + 3] + Math.max(0, 1 - total)
      _q2.set(suma[o] * amp, suma[o + 1] * amp, suma[o + 2] * amp, w * amp + (1 - amp)).normalize().toArray(delta)
      limitarGiro(delta, limites[i])
      huesosDeCaptura[i].quaternion.multiply(_q2.fromArray(delta))
    }
  }

  /**
   * Un cuadro de la animación: `t` en segundos desde que arrancó, `dt` desde
   * el anterior, `ahora` el reloj de la página (ms, para la voz). `exacto`:
   * la boca sigue el reloj de la voz tal cual (para las capturas).
   */
  const actualizar = (t: number, dt: number, ahora: number, exacto = false) => {
    // 1) La boca: la frase que suena, en qué ms va (sin saltos) y su forma.
    const f = hablando ? op.boca() : null
    let msBoca: number | null = null
    if (f && !op.reducido) {
      if (f.linea !== lineaDelPlan) {
        lineaDelPlan = f.linea
        plan = planDeBoca(f.linea, f.texto)
      }
      const crudo = msDeLaFrase(f, ahora)
      msBoca = exacto ? crudo : seguirReloj(reloj, f.inicio, crudo, dt * 1000)
      // Adelantada a la voz, salvo que esté esperando que la voz empiece la palabra siguiente: ahí, en reposo.
      const tope = topeDeLaFrase(f, ahora)
      const msForma = exacto ? Math.min(msBoca + ADELANTO_MS, tope - ESPERA_EN_REPOSO_MS) : msParaLaBoca(reloj, msBoca, tope, dt * 1000)
      bocaEn(plan!, msForma, boca)
      // Con el audio del servidor, el volumen de verdad: en silencio no abre (pero la p y la m sí cierran).
      // Se lee en el mismo ms que la forma (adelantado): leído en msBoca, el silencio de antes de cada
      // sílaba aplastaba la apertura y se perdía el adelanto (revisión del 03/12/2026).
      const volumen = factorDeVolumen(nivelDeLaFrase(f, msForma))
      if (volumen !== 1) for (let i = 0; i < boca.length; i++) if (!deCierre[i]) boca[i] *= volumen
    } else {
      boca.fill(0)
    }

    // 2) La vida de la cara.
    entrada.cara = cara
    entrada.hablando = hablando
    entrada.plan = msBoca === null ? null : plan
    entrada.msBoca = msBoca
    vida.paso(t, dt, entrada, senales)

    // 3) Los gestos: la cara del estado, la vida y la boca.
    meta.set(plantillas[cara])
    if (C.cejaAdentro >= 0) meta[C.cejaAdentro] += senales.cejas
    if (C.cejaI >= 0) meta[C.cejaI] += senales.cejas * 0.8
    if (C.cejaD >= 0) meta[C.cejaD] += senales.cejas * 0.8
    if (C.sonrisaI >= 0) meta[C.sonrisaI] += senales.sonrisa
    if (C.sonrisaD >= 0) meta[C.sonrisaD] += senales.sonrisa
    for (let i = 0; i < deMicro.length; i++) if (deMicro[i] >= 0) meta[deMicro[i]] = Math.max(meta[deMicro[i]], senales.micro[i])
    if (hablando && f && op.reducido) {
      for (let i = 0; i < NC; i++) meta[i] = Math.max(meta[i], bocaQuieta[i])
    } else {
      for (let i = 0; i < boca.length; i++) {
        const k = deLaBoca[i]
        if (k >= 0) meta[k] = Math.max(meta[k], boca[i])
      }
      // Con la boca abierta, la sonrisa afloja un poco (abierta y sonriendo a la vez se ve forzado).
      const jaw = C.jaw >= 0 ? meta[C.jaw] : 0
      if (C.sonrisaI >= 0) meta[C.sonrisaI] *= 1 - jaw
      if (C.sonrisaD >= 0) meta[C.sonrisaD] *= 1 - jaw
    }
    for (let i = 0; i < NC; i++) {
      if (directos[i]) continue
      if (op.reducido || dt >= 0.5) {
        actual[i] = meta[i]
        velocidad[i] = 0
      } else resorte(actual, velocidad, i, meta[i], semivida[i], dt)
    }
    const caido = PARPADO[cara]
    const parpado = Math.min(1, caido + senales.parpadeo * (1 - caido))
    if (C.parpadoI >= 0) actual[C.parpadoI] = parpado
    if (C.parpadoD >= 0) actual[C.parpadoD] = parpado

    // 4) El cuerpo: el reposo, la captura de movimiento y, encima, la respiración y la cabeza de la vida.
    for (let i = 0; i < enReposo.length; i++) enReposo[i].hueso.quaternion.copy(enReposo[i].q)
    for (let i = 0; i < huesosDeCaptura.length; i++) huesosDeCaptura[i].quaternion.copy(reposoDeCaptura[i])
    if (!op.reducido && captura.hayTomas) {
      captura.paso(dt, cara)
      aplicarCaptura()
    }
    const r = senales.respiracion
    girar(huesos.columna1, r * 0.006, 0, 0)
    girar(huesos.columna2, r * 0.008, 0, 0)
    girar(huesos.clavI, 0, 0, -r * 0.01)
    girar(huesos.clavD, 0, 0, r * 0.01)
    const suelta = op.reducido || dt >= 0.5
    if (suelta) {
      pose[0] = senales.cabeceo
      pose[1] = senales.giro
      pose[2] = senales.inclinacion
    } else {
      resorte(pose, velPose, 0, senales.cabeceo, SEMIVIDA.cabeza, dt)
      resorte(pose, velPose, 1, senales.giro, SEMIVIDA.cabeza, dt)
      resorte(pose, velPose, 2, senales.inclinacion, SEMIVIDA.cabeza, dt)
    }
    girar(huesos.cuello, pose[0] * 0.4, pose[1] * 0.4, pose[2] * 0.4)
    girar(huesos.cabeza, pose[0] * 0.6, pose[1] * 0.6, pose[2] * 0.6)

    // 5) Los ojos: siguen mirando a quien habla aunque la cabeza gire (compensan casi todo el giro).
    huesos.cabeza!.getWorldQuaternion(_q1).multiply(cabezaEnReposo)
    _e.setFromQuaternion(_q1, 'YXZ')
    const metaX = Math.max(-0.35, Math.min(0.35, senales.mirarFijo ? senales.ojoX : senales.ojoX - _e.y * 0.85))
    const metaY = Math.max(-0.35, Math.min(0.35, senales.mirarFijo ? senales.ojoY : senales.ojoY - _e.x * 0.75))
    if (suelta) {
      pose[3] = metaX
      pose[4] = metaY
    } else {
      resorte(pose, velPose, 3, metaX, SEMIVIDA.ojos, dt)
      resorte(pose, velPose, 4, metaY, SEMIVIDA.ojos, dt)
    }
    girar(huesos.ojoI, pose[4], pose[3], 0)
    girar(huesos.ojoD, pose[4], pose[3], 0)
    // Los párpados acompañan la mirada vertical.
    const arriba = Math.min(1, Math.max(0, -pose[4]) * 2.2)
    const abajo = Math.min(1, Math.max(0, pose[4]) * 2.2)
    if (C.arribaI >= 0) actual[C.arribaI] = arriba
    if (C.arribaD >= 0) actual[C.arribaD] = arriba
    if (C.abajoI >= 0) actual[C.abajoI] = abajo
    if (C.abajoD >= 0) actual[C.abajoD] = abajo
    for (const { influencias, tabla } of tablas) {
      for (let m = 0; m < tabla.length; m++) influencias[m] = tabla[m] >= 0 ? actual[tabla[m]] : 0
    }

    // 6) La ropa sigue al torso: de dónde está ahora a la pose de reposo (solo se recalcula esa cadena de huesos).
    huesos.columna2!.updateWorldMatrix(true, false)
    U.uMarcoTorso.value.copy(torsoEnReposo).multiply(_m.copy(huesos.columna2!.matrixWorld).invert())

    // 7) La realidad aumentada: el color del estado en el borde y en el polvo.
    const a = op.reducido ? 1 : 1 - Math.exp(-dt * 3.2)
    U.uRimColor.value.lerp(colores[estado], a)
    const polvoMat = polvo.material as THREE.ShaderMaterial
    polvoMat.uniforms.uColor.value.lerp(colores[estado], a)
    polvoMat.uniforms.uT.value = op.reducido ? 0 : t
    U.uRimFuerza.value = 0.2 + (cara === 'hablando' && C.jaw >= 0 ? actual[C.jaw] * 0.08 : 0)
  }

  /** Vuelve la animación al principio (para las capturas: la misma semilla, la misma animación). */
  const reiniciar = () => {
    vida = new Vida(SEMILLA)
    captura = new Captura(clips, SEMILLA + 1)
    reloj = relojSuave()
    actual.fill(0)
    velocidad.fill(0)
    pose.fill(0)
    velPose.fill(0)
  }

  let ancho = 1
  let alto = 1
  let bucle = false
  let inicio = performance.now()
  let antes = 0
  let ultimoDibujo = 0
  let cuadro = 0
  let placa = ''

  const dibujarYa = (sombras: boolean) => {
    if (sombras) renderer.shadowMap.needsUpdate = true
    renderer.render(scene, camara)
  }

  const escena: EscenaDeClara = {
    cabezaEnPantalla() {
      const p = huesos.cabeza!.getWorldPosition(new THREE.Vector3())
      p.y += 0.09
      p.project(camara)
      return { x: (p.x + 1) / 2, y: (1 - p.y) / 2 }
    },
    fijar(e) {
      cara = e.cara
      estado = e.estado
      hablando = e.hablando
      if (!bucle) escena.dibujar()
    },
    ajustar(w, h) {
      ancho = Math.max(1, Math.round(w))
      alto = Math.max(1, Math.round(h))
      renderer.setSize(ancho, alto, false)
      camara.aspect = ancho / alto
      camara.updateProjectionMatrix()
      ;(polvo.material as THREE.ShaderMaterial).uniforms.uEscala.value = renderer.getPixelRatio() * (alto / 600)
      if (!bucle) escena.dibujar()
    },
    bajarCalidad() {
      if (calidadBaja) return
      calidadBaja = true
      renderer.setPixelRatio(1)
      renderer.setSize(ancho, alto, false)
      renderer.shadowMap.enabled = false
      for (const l of [principal, contornoCian, contornoVioleta]) l.castShadow = false
      for (const mat of materiales) mat.needsUpdate = true
      polvo.visible = false
    },
    arrancar(alCuadro) {
      if (op.reducido) {
        escena.dibujar()
        return
      }
      bucle = true
      inicio = performance.now()
      antes = 0
      renderer.setAnimationLoop((tiempo: number) => {
        // El tiempo del cuadro que da el navegador (el mismo para todo lo que se dibuja en este cuadro).
        const ahora = tiempo > 0 ? tiempo : performance.now()
        if (!antes) antes = ahora
        const dtMs = ahora - antes
        // En el celular, sin hablar, alcanza con 30 cuadros por segundo (menos batería). En la compu, siempre todos.
        if (op.movil && !hablando && ahora - ultimoDibujo < 30) return
        antes = ahora
        ultimoDibujo = ahora
        actualizar((ahora - inicio) / 1000, Math.min(0.1, dtMs / 1000), ahora)
        dibujarYa(cuadro++ % (op.movil ? 3 : 2) === 0)
        alCuadro?.(dtMs)
      })
    },
    detener() {
      bucle = false
      renderer.setAnimationLoop(null)
    },
    congelarEn(t) {
      escena.detener()
      reiniciar()
      const ahora = performance.now()
      for (let x = 0; x <= t; x += 1 / 60) actualizar(x, 1 / 60, ahora, true)
      actualizar(t, 1 / 60, ahora, true)
      dibujarYa(true)
    },
    dibujar() {
      const ahora = performance.now()
      actualizar((ahora - inicio) / 1000, 1, ahora)
      dibujarYa(true)
    },
    info() {
      if (!placa) {
        const gl = renderer.getContext()
        const ext = gl.getExtension('WEBGL_debug_renderer_info')
        placa = String(ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER))
      }
      return { placa, pixeles: renderer.getPixelRatio(), calidad: calidadBaja ? 'baja' : 'alta' }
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
      polvo.geometry.dispose()
      ;(polvo.material as THREE.Material).dispose()
      ambiente.dispose()
      pmrem.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
    },
  }
  // Los shaders se compilan antes de mostrarla (antes el primer cuadro trababa todo 1,7 s), todos juntos:
  // el navegador los compila en paralelo (KHR_parallel_shader_compile). De a uno no servía: con ANGLE sobre
  // Direct3D 11 un solo shader ya frena 1,2 s, y la carga tardaba 1 a 2 s más (medido el 03/12/2026).
  await renderer.compileAsync(scene, camara)
  return escena
}
