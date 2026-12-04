'use client'

import { useEffect, useId, useLayoutEffect, useRef, useSyncExternalStore, type MutableRefObject, type RefObject } from 'react'
import { BOCAS, BOCA_QUIETA, acercar, bocaPath, igualesBocas, visemaEn, type Boca } from '@/lib/clara/visemas'
import { EXPRESIONES, caraDe, type EstadoClara } from '@/lib/clara/estado'
import { msDeLaBocaDibujada, nivelDeLaFrase, type FraseQueSuena } from '@/lib/clara/audio'
import { factorDeVolumen } from '@/lib/clara/escena3d'

/**
 * Clara, dibujada (02/12/2026). Ivan eligió una cara ilustrada y nuestra: un
 * SVG en código, como las mascotas (components/RobotMascot.tsx). Pesa unos
 * pocos KB, no pide la GPU y se ve igual en claro y oscuro (los colores son
 * fijos; lo que cambia con el tema es el círculo de atrás, en la página).
 *
 * Una mujer de unos 30 años, dibujo plano, dos tonos por zona, sin degradés
 * ni brillos («tranqui, menos cara de IA»): pelo castaño ondulado hasta los
 * hombros con flequillo de costado, ojos marrones, aros chicos y el blazer
 * del color de la plataforma con un pin de lechuza (el Escuadrón). No se
 * parece a nadie real.
 *
 * Qué se mueve:
 * - respira (el cuerpo sube 1,5 px y vuelve) y parpadea cada 2,5 a 6 s;
 * - cambia de cara según el estado (lib/clara/estado.ts: EXPRESIONES);
 * - hablando, la boca sigue los visemas de la frase (lib/clara/visemas.ts),
 *   con el reloj que le pasa la voz (useVozDeClara): un cuadro por vez, con
 *   requestAnimationFrame y escribiendo el `d` de los trazos, sin setState
 *   (React no re-renderiza 60 veces por segundo); la cabeza acompaña cada
 *   palabra y las cejas suben al empezar cada frase.
 * Con movimiento reducido nada de eso: cambia la cara sin transición y,
 * hablando, la boca queda entreabierta y quieta. Nada titila ni destella.
 */

/**
 * Lo que la voz le cuenta a la boca (de esta cara y de la 3D): qué frase está
 * diciendo y desde cuándo. Con la voz del servidor, también el reloj y el
 * volumen del audio de verdad (lib/clara/audio.ts).
 */
export type RelojDeBoca = {
  /** La frase que suena: cuándo empezó (performance.now), su línea de visemas y el desfase medido con la voz. */
  frase: FraseQueSuena | null
  /** Cuántas frases empezaron (las cejas suben con cada una). */
  frases: number
}

export function nuevoReloj(): RelojDeBoca {
  return { frase: null, frases: 0 }
}

function suscribirMovimiento(avisar: () => void): () => void {
  const consulta = window.matchMedia('(prefers-reduced-motion: reduce)')
  consulta.addEventListener('change', avisar)
  return () => consulta.removeEventListener('change', avisar)
}

/** Si la persona pidió menos movimiento en su sistema. */
export function useMovimientoReducido(): boolean {
  return useSyncExternalStore(
    suscribirMovimiento,
    () => window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    () => false,
  )
}

const DESCRIPCION: Record<EstadoClara, string> = {
  inicio: 'Está esperando que le hables',
  en_pausa: 'No te está escuchando',
  sin_oido: 'Está esperando que le escribas',
  escuchando: 'Te escucha',
  pensando: 'Está pensando',
  hablando: 'Está hablando',
  descansando: 'Está descansando',
}

const PIEL = '#EDB896'
const PIEL_SOMBRA = '#D99C7A'
const PELO = '#3B2A20'
const PELO_BRILLO = '#5A4032'
const IRIS = '#5B3A29'
const PUPILA = '#1F1410'
const LABIOS = '#C46A6A'
const INTERIOR = '#6E2633'
const DIENTES = '#FFFFFF'
const BLAZER = '#4F46E5'
const SOLAPA = '#4338CA'
const CAMISA = '#F8FAFC'
const LECHUZA = '#F59E0B'
const PICO = '#92400E'
const AROS = '#F5C542'

/** Los ojos: centro, para ubicar la pupila, el párpado y el parpadeo. */
const OJOS = [{ lado: 'izq', cx: 150, cy: 168 }, { lado: 'der', cx: 210, cy: 168 }] as const

/** Los trazos de la boca que se escriben cuadro a cuadro. */
type TrazosDeBoca = {
  labios: RefObject<SVGPathElement>
  interior: RefObject<SVGPathElement>
  recorte: RefObject<SVGPathElement>
  dientes: RefObject<SVGPathElement>
  /** Lo último que se dibujó, para no tocar el DOM si no cambió. */
  dibujada: MutableRefObject<string>
}

function dibujarBoca(t: TrazosDeBoca, b: Boca) {
  const p = bocaPath(b)
  const clave = p.labios + p.interior
  if (clave === t.dibujada.current) return
  t.dibujada.current = clave
  t.labios.current?.setAttribute('d', p.labios)
  t.interior.current?.setAttribute('d', p.interior)
  t.recorte.current?.setAttribute('d', p.interior || 'M0 0')
  t.dientes.current?.setAttribute('d', p.dientes)
}

export default function CaraDeClara({
  estado,
  conError = false,
  hablando = false,
  reloj,
  descripcion,
  className,
}: {
  estado: EstadoClara
  /** Lo último que pasó fue un error: pone cara de preocupada. */
  conError?: boolean
  /** Si la voz está sonando (la boca se mueve solo con la voz). */
  hablando?: boolean
  /** El reloj de la voz (useVozDeClara). */
  reloj: MutableRefObject<RelojDeBoca>
  /** El estado, dicho (para el lector de pantalla), en el idioma de la pantalla. */
  descripcion?: string
  className?: string
}) {
  const base = useId().replace(/[^a-zA-Z0-9_-]/g, '')
  const ids = { titulo: `${base}-t`, desc: `${base}-d`, ojo: `${base}-o`, boca: `${base}-b` }
  const reducido = useMovimientoReducido()
  const cara = caraDe(estado, conError)
  const expr = EXPRESIONES[cara]

  const svgRef = useRef<SVGSVGElement>(null)
  const labiosRef = useRef<SVGPathElement>(null)
  const interiorRef = useRef<SVGPathElement>(null)
  const recorteRef = useRef<SVGPathElement>(null)
  const dientesRef = useRef<SVGPathElement>(null)
  const asentirRef = useRef<SVGGElement>(null)
  const cejasRef = useRef<SVGGElement>(null)
  const dibujada = useRef('')
  // La boca de ahora (lo que está dibujado) y la que tiene que poner quieta.
  const boca = useRef<Boca>(expr.boca)
  const quieta = expr.boca

  // La primera boca, antes de que se vea (después la escribe el cuadro a cuadro;
  // React no toca el `d` de esos trazos).
  useLayoutEffect(() => {
    dibujarBoca({ labios: labiosRef, interior: interiorRef, recorte: recorteRef, dientes: dientesRef, dibujada }, boca.current)
  }, [])

  // La boca, cuadro por cuadro: prendido solo mientras habla o mientras vuelve a su lugar.
  useEffect(() => {
    const trazos: TrazosDeBoca = { labios: labiosRef, interior: interiorRef, recorte: recorteRef, dientes: dientesRef, dibujada }
    let cuadro = 0
    let antes = performance.now()
    let ultimaFrase = reloj.current.frases
    let ultimoVisema = 'reposo'
    let cabeceo = 1
    let soltarCejas: ReturnType<typeof setTimeout> | undefined
    const dibujar = (b: Boca) => dibujarBoca(trazos, b)

    const paso = (ahora: number) => {
      const dt = Math.min(ahora - antes, 100)
      antes = ahora
      const f = hablando ? reloj.current.frase : null
      let objetivo = quieta
      if (f) {
        // Esperando que la voz empiece la palabra siguiente, la boca queda en la pausa de antes (no abierta en silencio).
        const ms = msDeLaBocaDibujada(f, ahora)
        const visema = visemaEn(f.linea, ms)
        // Con el audio del servidor, la boca abre según el volumen de verdad.
        const nivel = nivelDeLaFrase(f, ms)
        const forma = nivel === null ? BOCAS[visema] : { ...BOCAS[visema], apertura: BOCAS[visema].apertura * Math.min(1, factorDeVolumen(nivel)) }
        objetivo = reducido ? BOCA_QUIETA : forma
        if (!reducido) {
          // La cabeza acompaña cada palabra (±1°), al terminar cada una.
          if (visema === 'pausa' && ultimoVisema !== 'pausa' && asentirRef.current) {
            cabeceo = -cabeceo
            asentirRef.current.style.transform = `rotate(${cabeceo}deg)`
          }
          ultimoVisema = visema
          // Las cejas suben un poco al empezar cada frase.
          if (reloj.current.frases !== ultimaFrase && cejasRef.current) {
            ultimaFrase = reloj.current.frases
            cejasRef.current.style.transform = 'translateY(-2px)'
            clearTimeout(soltarCejas)
            soltarCejas = setTimeout(() => { if (cejasRef.current) cejasRef.current.style.transform = '' }, 320)
          }
        }
      } else if (asentirRef.current && asentirRef.current.style.transform) {
        asentirRef.current.style.transform = ''
      }
      boca.current = reducido ? objetivo : acercar(boca.current, objetivo, dt)
      dibujar(boca.current)
      if (hablando || !igualesBocas(boca.current, objetivo)) cuadro = requestAnimationFrame(paso)
    }
    cuadro = requestAnimationFrame(paso)
    return () => {
      cancelAnimationFrame(cuadro)
      clearTimeout(soltarCejas)
    }
  }, [hablando, quieta, reducido, reloj])

  // El parpadeo: cada 2,5 a 6 s, a veces doble. Con una clase y un setTimeout, sin re-renderizar.
  useEffect(() => {
    const svg = svgRef.current
    if (reducido || !svg) return
    let espera: ReturnType<typeof setTimeout>
    const parpadear = (luego: () => void) => {
      svg.classList.add('parpadea')
      espera = setTimeout(() => {
        svg.classList.remove('parpadea')
        luego()
      }, 150)
    }
    const programar = () => {
      espera = setTimeout(() => {
        const doble = Math.random() < 0.2
        parpadear(() => {
          if (doble) espera = setTimeout(() => parpadear(programar), 120)
          else programar()
        })
      }, 2500 + Math.random() * 3500)
    }
    programar()
    return () => {
      clearTimeout(espera)
      svg.classList.remove('parpadea')
    }
  }, [reducido])

  const ceja = (lado: 'izq' | 'der') => {
    const c = lado === 'izq' ? expr.cejaIzq : expr.cejaDer
    const cx = lado === 'izq' ? 150 : 210
    // La punta de adentro sube: la izquierda gira en contra del reloj; la derecha, a favor.
    const giro = lado === 'izq' ? -c.adentro : c.adentro
    return { transform: `translate(${c.x}px, ${c.y}px) rotate(${giro}deg)`, transformOrigin: `${cx}px 145px` }
  }

  return (
    <svg
      ref={svgRef}
      viewBox="0 0 360 420"
      role="img"
      aria-labelledby={`${ids.titulo} ${ids.desc}`}
      className={`cara-de-clara ${className ?? ''}`}
      data-estado={estado}
      data-reducido={reducido ? 'true' : 'false'}
    >
      <title id={ids.titulo}>Clara</title>
      <desc id={ids.desc}>
        {`Ilustración de Clara, la asistente virtual del Escuadrón Lechuza. ${descripcion ?? DESCRIPCION[estado]}.`}
      </desc>
      <style>{`
        .cara-de-clara .anima { transition: transform 250ms cubic-bezier(.2,.8,.2,1); }
        .cara-de-clara .cabeza { transform-origin: 180px 300px; }
        .cara-de-clara .asentir { transform-origin: 180px 300px; transition: transform 180ms ease-out; }
        .cara-de-clara .cejas { transition: transform 200ms ease-out; }
        .cara-de-clara .parpado { transform-box: fill-box; transform-origin: top; }
        /* El parpadeo baja el párpado y da vuelta la línea de las pestañas: el ojo no se mueve.
           Antes se achicaba el ojo entero contra el centro de su grupo, que incluye las pestañas
           de arriba, y el ojo «se subía» en vez de cerrarse (Ivan, 02/12/2026). */
        .cara-de-clara .ojo .parpado.anima { transition-duration: 90ms; }
        .cara-de-clara.parpadea .parpado { transform: scaleY(1) !important; }
        .cara-de-clara .pestanas { transform-box: view-box; transition: transform 90ms ease-out; }
        .cara-de-clara.parpadea .pestanas { transform: scaleY(-0.4); }
        .cara-de-clara .cuerpo { animation: clara-respira 4.5s ease-in-out infinite; }
        @keyframes clara-respira { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-1.5px); } }
        @media (prefers-reduced-motion: reduce) {
          .cara-de-clara * { animation: none !important; transition: none !important; }
        }
      `}</style>
      <defs>
        <clipPath id={ids.ojo + 'izq'}><ellipse cx="150" cy="168" rx="14" ry="10" /></clipPath>
        <clipPath id={ids.ojo + 'der'}><ellipse cx="210" cy="168" rx="14" ry="10" /></clipPath>
        <clipPath id={ids.boca}><path ref={recorteRef} /></clipPath>
      </defs>

      {/* El cuerpo: el cuello, la camisa en V, el blazer con sus solapas y el pin de lechuza. */}
      <g className="cuerpo">
        <path d="M162 236 L198 236 L200 306 L160 306 Z" fill={PIEL} />
        <path d="M161 254 Q180 274 199 254 L199 278 Q180 290 161 278 Z" fill={PIEL_SOMBRA} />
        <path d="M136 304 L180 382 L224 304 Z" fill={CAMISA} />
        <path d="M158 300 L180 340 L202 300 Z" fill={PIEL} />
        <path d="M36 420 C38 352 70 322 126 306 L146 301 L180 382 L178 420 Z" fill={BLAZER} />
        <path d="M324 420 C322 352 290 322 234 306 L214 301 L180 382 L182 420 Z" fill={BLAZER} />
        <path d="M146 301 L177 375 L154 341 L130 330 L143 316 Z" fill={SOLAPA} />
        <path d="M214 301 L183 375 L206 341 L230 330 L217 316 Z" fill={SOLAPA} />
        {/* El pin del Escuadrón Lechuza. */}
        <g transform="translate(248 346)">
          <path d="M-7 -5 L-5.5 -11 L-2 -7 Z M7 -5 L5.5 -11 L2 -7 Z" fill={LECHUZA} />
          <ellipse rx="8" ry="9" fill={LECHUZA} />
          <circle cx="-3.3" cy="-2.6" r="2.9" fill="#FFFFFF" />
          <circle cx="3.3" cy="-2.6" r="2.9" fill="#FFFFFF" />
          <circle cx="-3.1" cy="-2.4" r="1.4" fill={PUPILA} />
          <circle cx="3.1" cy="-2.4" r="1.4" fill={PUPILA} />
          <path d="M-1.4 0.6 L1.4 0.6 L0 3 Z" fill={PICO} />
          <path d="M-3.5 5.2 Q0 7.2 3.5 5.2" stroke={PICO} strokeWidth="1.1" fill="none" strokeLinecap="round" />
        </g>
      </g>

      {/* La cabeza: gira desde el cuello. */}
      <g className="cabeza anima" style={{ transform: reducido ? undefined : `rotate(${expr.cabeza}deg)` }}>
        <g ref={asentirRef} className="asentir">
          {/* El pelo de atrás: ondulado, hasta los hombros. */}
          <path
            d="M180 62 C238 62 276 98 279 154 C282 194 270 214 281 246 C292 278 284 302 264 320 C252 332 236 328 228 314 L222 248 L138 248 L132 314 C124 328 108 332 96 320 C76 302 68 278 79 246 C90 214 78 194 81 154 C84 98 122 62 180 62 Z"
            fill={PELO}
          />
          <path d="M98 196 C90 228 98 262 90 292" stroke={PELO_BRILLO} strokeWidth="4" strokeLinecap="round" fill="none" />
          <path d="M262 196 C270 228 262 262 270 292" stroke={PELO_BRILLO} strokeWidth="4" strokeLinecap="round" fill="none" />

          {/* Las orejas y los aros. */}
          <ellipse cx="107" cy="180" rx="9" ry="15" fill={PIEL} />
          <ellipse cx="253" cy="180" rx="9" ry="15" fill={PIEL} />
          <path d="M108 172 Q103 180 108 189" stroke={PIEL_SOMBRA} strokeWidth="2.5" fill="none" strokeLinecap="round" />
          <path d="M252 172 Q257 180 252 189" stroke={PIEL_SOMBRA} strokeWidth="2.5" fill="none" strokeLinecap="round" />
          <circle cx="106" cy="198" r="3.6" fill={AROS} />
          <circle cx="254" cy="198" r="3.6" fill={AROS} />

          {/* La cara. */}
          <path d="M180 78 C222 78 255 112 255 160 C255 214 224 262 180 262 C136 262 105 214 105 160 C105 112 138 78 180 78 Z" fill={PIEL} />

          {/* Las cejas. */}
          <g ref={cejasRef} className="cejas">
            <path className="anima" style={ceja('izq')} d="M135 148 Q150 139 165 145" stroke={PELO} strokeWidth="4" strokeLinecap="round" fill="none" />
            <path className="anima" style={ceja('der')} d="M225 148 Q210 139 195 145" stroke={PELO} strokeWidth="4" strokeLinecap="round" fill="none" />
          </g>

          {/* Los ojos: el blanco, el iris y la pupila (miran hacia donde dice la cara), el párpado y las pestañas. */}
          {OJOS.map(o => (
            <g key={o.lado} className="ojo">
              <ellipse cx={o.cx} cy={o.cy} rx="14" ry="10" fill="#FFFFFF" />
              <g clipPath={`url(#${ids.ojo + o.lado})`}>
                <g className="anima" style={{ transform: `translate(${expr.mirada.x}px, ${expr.mirada.y}px)` }}>
                  <circle cx={o.cx} cy={o.cy} r="8" fill={IRIS} />
                  <circle cx={o.cx} cy={o.cy} r="4" fill={PUPILA} />
                  <circle cx={o.cx + 2.6} cy={o.cy - 2.6} r="2" fill="#FFFFFF" />
                </g>
                <rect
                  className="parpado anima"
                  x={o.cx - 15} y={o.cy - 11} width="30" height="22" fill={PIEL}
                  style={{ transform: `scaleY(${expr.parpado})` }}
                />
              </g>
              <path
                className="pestanas"
                d={`M${o.cx - 15} ${o.cy + 1} Q${o.cx} ${o.cy - 21} ${o.cx + 15} ${o.cy + 1}`}
                stroke={PELO} strokeWidth="2.4" strokeLinecap="round" fill="none"
                vectorEffect="non-scaling-stroke"
                style={{ transformOrigin: `${o.cx}px ${o.cy + 4}px` }}
              />
            </g>
          ))}

          {/* La nariz y las mejillas. */}
          <path d="M182 176 C185 187 187 195 177 199" stroke={PIEL_SOMBRA} strokeWidth="3" strokeLinecap="round" fill="none" />
          <ellipse cx="138" cy="205" rx="14" ry="8" fill="#F07A7A" opacity="0.25" />
          <ellipse cx="222" cy="205" rx="14" ry="8" fill="#F07A7A" opacity="0.25" />

          {/* La boca: los labios, el interior y los dientes de arriba (los mueve el cuadro a cuadro). */}
          <g className="anima" style={{ transform: `translateX(${expr.bocaX}px)` }}>
            <path ref={labiosRef} fill={LABIOS} />
            <path ref={interiorRef} fill={INTERIOR} />
            <path ref={dientesRef} fill={DIENTES} clipPath={`url(#${ids.boca})`} />
          </g>

          {/* El flequillo de costado. */}
          <path
            d="M214 70 C160 58 104 80 100 152 C116 128 136 118 158 116 C180 114 200 109 216 97 C226 110 240 124 257 144 C258 106 244 76 214 70 Z"
            fill={PELO}
          />
          <path d="M196 86 C170 92 140 104 122 128" stroke={PELO_BRILLO} strokeWidth="3.5" strokeLinecap="round" fill="none" />
        </g>
      </g>
    </svg>
  )
}
