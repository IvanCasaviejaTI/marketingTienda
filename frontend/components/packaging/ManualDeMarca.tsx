'use client'

import { useEffect, useState } from 'react'
import { FileText } from 'lucide-react'
import { packagingApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { BotonAdjuntar } from '@/components/calendario/Adjuntos'
import { Aviso, Boton, claseDeBoton } from '@/components/calendario/entregas/ui'
import {
  conManualCargado, etiquetaParaSubirManual, manualParaMostrar, nombreDelManual, problemaConManual, textoDelManual,
  type ManualDeMarcaPackaging, type ManualesPackaging, type TipoManualPackaging,
} from '@/lib/packaging'
import { ListoAlLado, abrirConLinkFirmado } from './ArchivosYEntregas'

/**
 * El manual de marca del pedido (30/12/2026). Ivan: «en Descargas está el
 * manual de marca premium: sumalo». Va en la ficha del pedido y en «Nuevo
 * pedido», debajo de la opción del manual: si el pedido es de TI con manual
 * premium (o eligió el básico) y ese manual está cargado, el enlace que lo
 * abre con un link firmado (el Storage no es público). Si no está cargado, no
 * se muestra nada; a quien coordina, «Subir el manual…», y si está, también
 * «Reemplazar». Qué se muestra lo decide lib/packaging.ts (manualParaMostrar).
 */

/** Lo que se recuerda la lista de manuales entre una ficha y otra. */
const VIGENCIA_MS = 60_000

// Una sola lista para toda la pantalla: la ficha y el formulario la comparten,
// y cuando quien coordina sube uno, se entera todo lo que está abierto.
let recordados: { cuando: number; promesa: Promise<ManualesPackaging | null> } | null = null
const oyentes = new Set<(m: ManualesPackaging | null) => void>()

function pedirManuales(): Promise<ManualesPackaging | null> {
  if (recordados && Date.now() - recordados.cuando < VIGENCIA_MS) return recordados.promesa
  // Si no se puede saber cuáles hay, no se muestra nada (y la próxima vez se pregunta de nuevo).
  const promesa = packagingApi.manuales().then(({ data }) => data, () => { recordados = null; return null })
  recordados = { cuando: Date.now(), promesa }
  return promesa
}

function anotarManualCargado(nuevo: ManualDeMarcaPackaging) {
  void pedirManuales().then(actuales => {
    if (actuales) {
      const lista = conManualCargado(actuales, nuevo)
      recordados = { cuando: Date.now(), promesa: Promise.resolve(lista) }
      oyentes.forEach(o => o(lista))
    } else {
      recordados = null
      void pedirManuales().then(m => oyentes.forEach(o => o(m)))
    }
  })
}

/** Los manuales de marca que hay (null mientras no se sabe, o si no se pudo saber). */
export function useManualesPackaging(): ManualesPackaging | null {
  const [manuales, setManuales] = useState<ManualesPackaging | null>(null)
  useEffect(() => {
    let vivo = true
    const oyente = (m: ManualesPackaging | null) => { if (vivo) setManuales(m) }
    oyentes.add(oyente)
    void pedirManuales().then(oyente)
    return () => {
      vivo = false
      oyentes.delete(oyente)
    }
  }, [])
  return manuales
}

export function ManualDelPedido({ marca, manual }: {
  marca: string | null | undefined
  manual: TipoManualPackaging | ''
}) {
  const manuales = useManualesPackaging()
  const [abriendo, setAbriendo] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const [aviso, setAviso] = useState<string | null>(null)
  // «Se subió el manual…» al lado del botón y el error en el aviso de abajo, no flotando arriba de la ficha
  // (tapaban el nombre del pedido y la ✕; QA del 31/12/2026).
  const [listo, setListo] = useState<string | null>(null)
  const que = manualParaMostrar({ marca, manual }, manuales)
  if (!que) return null
  const { tipo } = que

  async function abrir() {
    if (abriendo) return
    setAbriendo(true)
    setAviso(null)
    try {
      await abrirConLinkFirmado(async () => (await packagingApi.enlaceDelManual(tipo)).data.url)
    } catch (e) {
      setAviso(extractErrorDetail(e, 'No se pudo abrir el manual. Probá de nuevo.'))
    } finally {
      setAbriendo(false)
    }
  }

  async function subir(elegidos: File[]) {
    const archivo = elegidos[0]
    const problema = elegidos.length > 1
      ? 'Elegí un solo PDF: el manual de marca es un archivo.'
      : archivo ? problemaConManual(archivo.name, archivo.size) : null
    setAviso(problema)
    setListo(null)
    if (problema || !archivo) return
    setSubiendo(true)
    try {
      const { data } = await packagingApi.subirManual(tipo, archivo)
      anotarManualCargado(data)
      const cual = nombreDelManual(tipo)
      setListo(data.reemplazo ? `Se reemplazó el ${cual}.` : `Se subió el ${cual}: ya lo ven todos los de Packaging.`)
    } catch (e) {
      setAviso(extractErrorDetail(e, 'No se pudo subir el manual. Probá de nuevo.'))
    } finally {
      setSubiendo(false)
    }
  }

  const subirOReemplazar = que.accion === 'subir' || que.puedoReemplazar
  return (
    <div className="mt-1 whitespace-normal">
      <div className="-ml-2 flex flex-wrap items-center gap-x-1 gap-y-1">
        {que.accion === 'bajar' && (
          <Boton variante="link" onClick={() => void abrir()} cargando={abriendo}
            icono={<FileText className="h-4 w-4 shrink-0" aria-hidden />} title="Se abre en otra pestaña">
            {textoDelManual(tipo)}
          </Boton>
        )}
        {subirOReemplazar && (
          <BotonAdjuntar onElegidos={f => void subir(f)} cargando={subiendo}
            etiqueta={que.accion === 'subir' ? etiquetaParaSubirManual(tipo) : 'Reemplazar'}
            clase={claseDeBoton('sutil')} acepta=".pdf,application/pdf" ayuda="Solo PDF, hasta 25 MB" />
        )}
      </div>
      <ListoAlLado className="mt-1.5">{listo}</ListoAlLado>
      {aviso && <Aviso tono="atencion" role="alert" className="mt-1.5">{aviso}</Aviso>}
    </div>
  )
}
