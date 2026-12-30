'use client'

import * as Menu from '@radix-ui/react-dropdown-menu'
import { CalendarDays, Check, EyeOff, Mail, MessageCircle, MoreHorizontal, Smartphone, Users } from 'lucide-react'
import type { ReactNode } from 'react'
import { CLAVE_VISTA_CELULAR, guardar } from '@/lib/calendario/celular'
import { diaDeHoy, isoDe } from '@/lib/calendario/fechas'
import { usePermisosCalendario } from '@/lib/calendario/permisos'
import { useCalendario, type Vista } from '@/lib/calendario/store'
import { tituloDeCanal } from '@/lib/calendario/tipos'
import { mundoDe } from '@/lib/mundos'

/**
 * Elegir la vista en el celular: se recuerda para la próxima vez que entre
 * desde el celular (H-051). En la notebook manda la que guarda el calendario.
 */
export function elegirVistaEnCelular(vista: Vista) {
  useCalendario.getState().setVista(vista)
  guardar(CLAVE_VISTA_CELULAR, vista)
}

const ITEM = [
  'flex min-h-[44px] cursor-pointer select-none items-center gap-3 rounded-xl px-3 py-2 text-left text-sm font-semibold text-slate-700 outline-none',
  'data-[highlighted]:bg-slate-100 data-[highlighted]:text-slate-900',
  'dark:text-slate-200 dark:data-[highlighted]:bg-slate-800 dark:data-[highlighted]:text-white',
].join(' ')

const TITULO = 'px-3 pb-1 pt-2 text-[11px] font-bold uppercase tracking-wide text-slate-500 dark:text-slate-400'

function Opcion({ icono, texto, bajada, marcada }: { icono: ReactNode; texto: string; bajada?: string; marcada?: boolean }) {
  return (
    <>
      <span className="flex h-5 w-5 shrink-0 items-center justify-center text-slate-500 dark:text-slate-400" aria-hidden>{icono}</span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span>{texto}</span>
        {bajada && <span className="text-xs font-normal text-slate-500 dark:text-slate-400">{bajada}</span>}
      </span>
      {marcada !== undefined && (
        <span
          className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border ${marcada ? 'border-brand-600 bg-brand-600 text-white' : 'border-slate-300 dark:border-slate-600'}`}
          aria-hidden
        >
          {marcada && <Check className="h-3.5 w-3.5" />}
        </span>
      )}
    </>
  )
}

const ICONO_CANAL: Record<string, ReactNode> = {
  email: <Mail className="h-4 w-4" />,
  whatsapp: <MessageCircle className="h-4 w-4" />,
  push: <Smartphone className="h-4 w-4" />,
}

/**
 * El menú «⋯» del calendario en el celular (H-051): lo que antes ocupaba
 * media pantalla antes del mes («Mi agenda», «Ocultar vacías», los envíos
 * sueltos) y la vista Equipo. Arriba quedan el mes, «Hoy», la vista y
 * «Nueva». En la notebook no está: ahí todo eso sigue a la vista.
 */
export function MenuDelCelular() {
  const vista = useCalendario(s => s.vista)
  const filtro = useCalendario(s => s.filtro)
  const mesActivo = useCalendario(s => s.mesActivo)
  const claveMundo = useCalendario(s => s.mundo)
  const agendaEnCelular = useCalendario(s => s.agendaEnCelular)
  const setAgendaEnCelular = useCalendario(s => s.setAgendaEnCelular)
  const ocultarVacias = useCalendario(s => s.ocultarVacias)
  const setOcultarVacias = useCalendario(s => s.setOcultarVacias)
  const abrirEditor = useCalendario(s => s.abrirEditor)
  const { editable, gestionaTareas } = usePermisosCalendario()

  const secciones = mundoDe(claveMundo)?.secciones ?? ['comercial', 'envios']
  const veComercial = secciones.includes('comercial') && (filtro === 'todo' || filtro === 'comercial')
  const conEnvios = editable && secciones.includes('envios') && filtro !== 'comercial' && filtro !== 'retail' && filtro !== 'header'
  const dia = isoDe(mesActivo, diaDeHoy(mesActivo) ?? 1)

  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <button type="button" className="boton-icono data-[state=open]:bg-slate-100 dark:data-[state=open]:bg-slate-800" aria-label="Más opciones">
          <MoreHorizontal className="h-5 w-5" />
        </button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          align="end"
          sideOffset={6}
          collisionPadding={12}
          className="z-50 w-[min(18rem,calc(100vw-24px))] rounded-2xl border border-slate-200 bg-white p-1.5 shadow-xl animate-fade-in dark:border-slate-700 dark:bg-slate-900"
        >
          <Menu.Label className={TITULO}>Qué se ve</Menu.Label>
          <Menu.CheckboxItem
            className={ITEM}
            checked={agendaEnCelular}
            onCheckedChange={v => {
              setAgendaEnCelular(v)
              // «Mi agenda» va arriba del mes: si se pide desde la Lista, se va al mes.
              if (v && vista !== 'tiempo') elegirVistaEnCelular('tiempo')
            }}
          >
            <Opcion icono={<CalendarDays className="h-4 w-4" />} texto="Mi agenda" bajada="Tus reuniones, arriba del mes" marcada={agendaEnCelular} />
          </Menu.CheckboxItem>
          {vista === 'tiempo' && veComercial && (
            <Menu.CheckboxItem className={ITEM} checked={ocultarVacias} onCheckedChange={setOcultarVacias}>
              <Opcion icono={<EyeOff className="h-4 w-4" />} texto="Ocultar categorías vacías" marcada={ocultarVacias} />
            </Menu.CheckboxItem>
          )}
          {gestionaTareas && (
            <Menu.CheckboxItem
              className={ITEM}
              checked={vista === 'equipo'}
              onCheckedChange={v => elegirVistaEnCelular(v ? 'equipo' : 'lista')}
            >
              <Opcion icono={<Users className="h-4 w-4" />} texto="Carga del equipo" bajada="Cuántas tareas tiene cada uno" marcada={vista === 'equipo'} />
            </Menu.CheckboxItem>
          )}
          {conEnvios && (
            <>
              <Menu.Separator className="mx-2 my-1 h-px bg-slate-200 dark:bg-slate-700" />
              <Menu.Label className={TITULO}>Envío suelto por</Menu.Label>
              {(['email', 'whatsapp', 'push'] as const).map(canal => (
                <Menu.Item
                  key={canal}
                  className={ITEM}
                  onSelect={() => abrirEditor({ seccion: 'envio', banda: canal, carril: 0, barra: null, fechaInicial: dia })}
                >
                  <Opcion icono={ICONO_CANAL[canal]} texto={tituloDeCanal(canal)} />
                </Menu.Item>
              ))}
            </>
          )}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  )
}
