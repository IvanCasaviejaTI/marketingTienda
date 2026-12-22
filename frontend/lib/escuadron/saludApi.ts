/**
 * La salud de la plataforma en el servidor (22/12/2026): GET /escuadron/salud (el panel de la oficina) y la captura de
 * una falla (GET /escuadron/salud/evidencia/{clave}, del Storage privado: se baja con la sesión). Va aparte de
 * lib/api.ts para no pisarse con los cambios de la oficina.
 */
import { api } from '@/lib/api'
import type { SaludDeLaPlataforma } from './salud'

export const saludApi = {
  ver: () => api.get<SaludDeLaPlataforma>('/escuadron/salud', { timeout: 20_000 }),
  captura: (clave: string, entorno: 'produccion' | 'copia' = 'produccion') =>
    api.get<Blob>(`/escuadron/salud/evidencia/${encodeURIComponent(clave)}`, {
      params: { entorno }, responseType: 'blob', timeout: 20_000,
    }),
}
