// ---------------------------------------------------------------------------
// Los permisos en Administración, ordenados como el menú.
//
// Ivan (03/12/2026): «finanzas tendría que tener sus permisos, loyalty…,
// comercial…, medios…, redes sociales…, materiales…, todo tendría que tener
// sus permisos, calendario, mis tareas, tablero». Cada pantalla del menú tiene
// su casilla («Entrar a…», la primera) y, abajo, lo que se puede hacer
// adentro. Las secciones van en el orden del menú (components/layout/Sidebar.tsx).
//
// Un permiso que no esté acá sale igual, al final, en «Otros»: nunca queda
// una casilla escondida. La prueba (permisos.test.ts) controla que cada
// permiso del servidor (backend/app/models/role.py) tenga su lugar.
// ---------------------------------------------------------------------------

export type Pantalla = {
  nombre: string
  /** El primero es el de entrar a la pantalla; los demás, lo de adentro. */
  permisos: string[]
}

export type Seccion = {
  titulo: string
  pantallas: Pantalla[]
}

export const SECCIONES: Seccion[] = [
  {
    titulo: 'Calendario y tareas',
    pantallas: [
      { nombre: 'Calendario', permisos: ['calendario.view', 'calendario.edit', 'calendario.pedidos', 'calendario.tareas', 'calendario.retail_media'] },
      { nombre: 'Mis tareas', permisos: ['tareas.view'] },
      { nombre: 'Tablero', permisos: ['tablero.view'] },
      { nombre: 'Colocación', permisos: ['colocacion.view'] },
    ],
  },
  {
    titulo: 'Materiales',
    pantallas: [
      { nombre: 'Cenefas', permisos: ['cenefas.view', 'cenefas.generate', 'cenefas.edit', 'cenefas.import', 'cenefas.delete'] },
      { nombre: 'Convertidor', permisos: ['cenefas.convertidor.view', 'ai.cenefas'] },
      { nombre: 'Diccionario', permisos: ['cenefas.diccionario'] },
    ],
  },
  {
    titulo: 'Redes sociales',
    pantallas: [
      { nombre: 'Validación de RRSS', permisos: ['rrss.view', 'rrss.validate'] },
    ],
  },
  {
    titulo: 'Medios',
    pantallas: [
      { nombre: 'Dashboard', permisos: ['analytics.view', 'analytics.export'] },
      { nombre: 'Analytics GA4', permisos: ['analytics.ga4.view'] },
      { nombre: 'Campañas', permisos: ['analytics.campanas.view'] },
      { nombre: 'Análisis IA (La Triada)', permisos: ['ai.triada'] },
      { nombre: 'Conexiones', permisos: ['connections.view', 'connections.manage'] },
    ],
  },
  {
    titulo: 'Loyalty',
    pantallas: [
      { nombre: 'Clientes VIP', permisos: ['clientes_vip.view', 'clientes_vip.cargar'] },
    ],
  },
  {
    titulo: 'Redexpres',
    pantallas: [
      { nombre: 'Planilla de pedidos', permisos: ['redexpres.view', 'redexpres.manage'] },
    ],
  },
  {
    titulo: 'Finanzas',
    pantallas: [
      { nombre: 'Dashboard de Finanzas', permisos: ['facturacion.view', 'facturacion.upload', 'ai.finanzas'] },
      { nombre: 'Cuentas', permisos: ['facturacion.manage'] },
    ],
  },
  {
    titulo: 'Comercial',
    pantallas: [
      { nombre: 'Buscar precios', permisos: ['precios.search', 'ai.precios'] },
      { nombre: 'Listas de monitoreo', permisos: ['precios.listas'] },
      { nombre: 'Productos Tienda Inglesa', permisos: ['precios.productos_ti'] },
      { nombre: 'Mi competencia', permisos: ['mi_competencia.view'] },
    ],
  },
  {
    titulo: 'Packaging',
    pantallas: [
      { nombre: 'Pedido', permisos: ['packaging.pedido.view', 'packaging.pedido.create'] },
      { nombre: 'Tablero', permisos: ['packaging.tablero.view', 'packaging.tablero.manage'] },
    ],
  },
  {
    titulo: 'Escuadrón Lechuza',
    pantallas: [
      // Pedirle cambios al Escuadrón (0119; Ivan, 20/12/2026: «en los permisos
      // de la oficina, agregar el listado de personas habilitadas»): se tilda
      // por persona y alcanza solo (21/12/2026: sin la oficina ve y aprueba su
      // plan en «Tus pedidos»); la lista de quiénes lo tienen se ve en la oficina.
      { nombre: 'La oficina del Escuadrón', permisos: ['escuadron.oficina', 'escuadron.pedir'] },
      { nombre: 'Campañas de la competencia (Valentina)', permisos: ['campanas_competencia.leer'] },
      { nombre: 'Precios de la semana (Valentina)', permisos: ['precios_semana.leer'] },
      { nombre: 'Avisar qué está haciendo (cuentas de agente)', permisos: ['escuadron.contar'] },
      // La cuenta de pruebas del Escuadrón (22/12/2026): anota lo que probó y ve la salud de la plataforma.
      { nombre: 'Anotar lo que se probó (cuenta de pruebas)', permisos: ['escuadron.probar'] },
    ],
  },
  {
    titulo: 'Guía',
    pantallas: [
      { nombre: 'Don Tino, el asistente', permisos: ['ai.don_tino'] },
    ],
  },
  {
    titulo: 'Administración',
    pantallas: [
      { nombre: 'Usuarios y permisos', permisos: ['platform.admin', 'platform.users.view', 'platform.users.manage', 'platform.super'] },
      // Las sugerencias (0137, H-082): dejar una no pide nada; verlas todas,
      // cambiarles el estado y responderlas, sí. Viene con Admin.
      { nombre: 'Sugerencias', permisos: ['sugerencias.gestionar'] },
    ],
  },
]

export type PermisoDef = { key: string; description: string }

export type PantallaArmada = { nombre: string; permisos: PermisoDef[] }
export type SeccionArmada = { titulo: string; pantallas: PantallaArmada[] }

/**
 * Los permisos que se pueden tildar, en secciones y pantallas como el menú.
 * Se saltean las pantallas sin ningún permiso para tildar (a un usuario de
 * solo lectura le quedan solo los «.view»), y lo que no tiene lugar va al
 * final, en «Otros». Pura.
 */
export function armarSecciones(permisos: PermisoDef[]): SeccionArmada[] {
  const porClave = new Map(permisos.map(p => [p.key, p]))
  const usados = new Set<string>()
  const secciones: SeccionArmada[] = []
  for (const s of SECCIONES) {
    const pantallas: PantallaArmada[] = []
    for (const p of s.pantallas) {
      const defs = p.permisos.map(k => porClave.get(k)).filter((d): d is PermisoDef => !!d)
      defs.forEach(d => usados.add(d.key))
      if (defs.length) pantallas.push({ nombre: p.nombre, permisos: defs })
    }
    if (pantallas.length) secciones.push({ titulo: s.titulo, pantallas })
  }
  const otros = permisos.filter(p => !usados.has(p.key))
  if (otros.length) secciones.push({ titulo: 'Otros', pantallas: [{ nombre: 'Otros permisos', permisos: otros }] })
  return secciones
}

/** Todas las claves que tienen lugar en el panel, en orden. Pura. */
export function clavesConLugar(): string[] {
  return SECCIONES.flatMap(s => s.pantallas.flatMap(p => p.permisos))
}

/**
 * Los permisos que no sirven solos: el de la izquierda necesita el de la
 * derecha. Hoy ninguno. Pedirle cambios al Escuadrón iba con entrar a la
 * oficina (la revisión de la mañana del 21/12/2026), porque el plan solo se
 * veía ahí; desde esa tarde alcanza solo (Ivan: «cualquier usuario que tenga
 * el permiso habilitado para poder pedir cambios dentro de la plataforma»):
 * quien pide sin la oficina ve y aprueba su plan en «Tus pedidos»
 * (backend/app/services/escuadron_pizarra.py, puede_pedir_cambios).
 */
export const NECESITA: Record<string, string> = {}

/**
 * Tilda o destilda una casilla. Al tildar un permiso se tilda también el que
 * necesita; al destildar uno, se destildan los que lo necesitan. Devuelve un
 * conjunto nuevo. Pura.
 */
export function alternarPermiso(elegidos: Set<string>, clave: string): Set<string> {
  const nuevos = new Set(elegidos)
  if (nuevos.has(clave)) {
    nuevos.delete(clave)
    for (const [permiso, necesita] of Object.entries(NECESITA)) {
      if (necesita === clave) nuevos.delete(permiso)
    }
  } else {
    nuevos.add(clave)
    // Solo las claves propias (no las del prototipo, como «constructor»).
    if (Object.prototype.hasOwnProperty.call(NECESITA, clave)) nuevos.add(NECESITA[clave])
  }
  return nuevos
}

export type RolConPermisos = { permissions: string[]; view_only?: boolean }

/**
 * Lo que siembra un rol al asignarlo, como `_seed_permissions_for_role` en el
 * servidor (backend/app/api/routes/admin.py): sus permisos y, si es de solo
 * lectura, solo los «.view». Sin rol, ninguno. Pura.
 */
export function permisosDelRol(rol: RolConPermisos | null | undefined): string[] {
  if (!rol) return []
  const todos = rol.permissions ?? []
  return rol.view_only ? todos.filter(p => p.endsWith('.view')) : todos
}

/**
 * Si cambiarle el rol a una cuenta le borra permisos ajustados a mano (H-011):
 * asignar un rol reemplaza todos sus permisos por los del rol nuevo, y si los
 * que tiene hoy no son los que sembró su rol, se pierden sin aviso. Pura.
 */
export function cambiarElRolPierdeAjustes(actuales: string[], rolActual: RolConPermisos | null | undefined): boolean {
  const sembrados = new Set(permisosDelRol(rolActual))
  const tiene = new Set(actuales ?? [])
  if (sembrados.size !== tiene.size) return true
  return [...tiene].some(p => !sembrados.has(p))
}
