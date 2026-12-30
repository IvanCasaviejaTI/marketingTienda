// Pruebas de las herramientas de Clientes VIP (22/12/2026): npm run test:clientes-vip
// Desde el 28/12/2026 (segunda vuelta) las herramientas vuelven a ser páginas y su lista es el submenú de «Clientes VIP»
// en el menú lateral: acá, la lista del menú, a dónde lleva cada link (también los viejos con ancla) y «menos ruido».
// La herramienta en la URL, el filtro y el mes que viajan de una a otra, «Comparar» en la búsqueda, los links viejos
// con ancla, las líneas de estado de la entrada y lo guardado por clave. Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import {
  ANCLAS_MUDADAS, ANCLAS_VIEJAS, ESPERA_DEL_PERFIL_MS, FUERA_DE_LA_PANTALLA, HERRAMIENTAS, HERRAMIENTAS_DEL_MENU,
  HERRAMIENTAS_DE_LAS_PREGUNTAS, MAS_HERRAMIENTAS, MAX_GUARDADAS, PAGINAS_PROPIAS, PARTES, RAIZ, USAN_LA_EXPLICACION, adondeLleva,
  busquedaAlAbrirComparar, cargaTrabada, claveDeLaComparacion, claveDeLaLista, comparaAbierto, conComparar, deAnclaVieja, destinoDe,
  enClientesVip, faltaElInforme, guardarRespuesta, hayQueVolverAPedir, herramientaDeLaRuta, hijosDelMenu, lineasDeEstado, linkA,
  mesDeLaExplicacion, pestanasQueEntran, rutaDe, scrollAlCambiar, submenuALaVista, type LoQueYaLlego,
} from './herramientas'
import { SIN_FILTRO, leerFiltro, nuevaBusqueda, partesDelFiltro, textoDelFiltroEn, type Traducir } from './filtro'
import type { AccionesVip } from './acciones'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leer = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const traductor = (idioma: string): Traducir => {
  const raiz = leer(idioma)
  return (clave, valores = {}) => {
    const x = clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
const llano = (x: string | null) => (x ?? '').replace(/ /g, ' ')

prueba('cada herramienta tiene su ruta, y cada ruta dice qué herramienta es', () => {
  assert.equal(rutaDe('resumen'), '/clientes-vip')
  assert.equal(rutaDe('que-hacer'), '/clientes-vip/que-hacer')
  for (const h of HERRAMIENTAS) assert.equal(herramientaDeLaRuta(rutaDe(h)), h)
  assert.equal(herramientaDeLaRuta('/clientes-vip/'), 'resumen')
  assert.equal(herramientaDeLaRuta('/clientes-vip/acciones?canal=ecommerce#x'), 'acciones')
  // Lo que no es una herramienta (ni «resumen» como sub-ruta, que es la entrada) no se confunde.
  assert.equal(herramientaDeLaRuta('/clientes-vip/resumen'), null)
  assert.equal(herramientaDeLaRuta('/clientes-vip/otra'), null)
  assert.equal(herramientaDeLaRuta('/clientes-vipx'), null)
  assert.equal(herramientaDeLaRuta('/calendario'), null)
  assert.equal(herramientaDeLaRuta(null), null)
})

prueba('cada herramienta tiene su página y su nombre en los tres idiomas (y el nombre entra en el celular)', () => {
  for (const h of HERRAMIENTAS) {
    const pagina = h === 'resumen' ? 'page.tsx' : `${h}/page.tsx`
    assert.ok(existsSync(join(process.cwd(), 'app/(dashboard)/clientes-vip', pagina)), pagina)
    for (const t of [es, en, pt]) {
      // Nombres cortos: van en las pestañas y en el botón de la barra del celular («Oportunidades», de la etapa 5, tiene
      // 13 letras: entra en el botón del celular a 390 y en las nueve pestañas a 1366).
      assert.ok(t(`clientesVip.herramientas.nombre.${h}`).length <= 13, h)
      // Para qué sirve cada una (también el Resumen: va en el menú del celular).
      assert.ok(t(`clientesVip.herramientas.paraQue.${h}`).length > 20, h)
    }
  }
  // Ninguna página de más (una sub-ruta sin herramienta quedaría fuera de la navegación).
  const carpetas = readdirSync(join(process.cwd(), 'app/(dashboard)/clientes-vip'), { withFileTypes: true })
    .filter((d) => d.isDirectory()).map((d) => d.name).sort()
  assert.deepEqual(carpetas, HERRAMIENTAS.filter((h) => h !== 'resumen').slice().sort())
  assert.equal(RAIZ, '/clientes-vip')
  // El nombre con que se lee cada una en el submenú, en la fila del celular y en la cabecera (las preguntas, enteras).
  for (const h of HERRAMIENTAS_DEL_MENU) for (const t of [es, en, pt]) assert.ok(t(`clientesVip.herramientas.menu.${h}`).length >= 4, h)
  assert.deepEqual(HERRAMIENTAS_DEL_MENU.map((h) => es(`clientesVip.herramientas.menu.${h}`)),
    ['Resumen', '¿Cómo nos fue?', '¿Qué lo explica?', 'El mes', '¿Qué podemos hacer?', 'Oportunidades', 'Perfil de clientes', 'Clientes',
      'Acciones', 'Datos'])
})

prueba('el link a una herramienta lleva a su ruta con el mes, el filtro y el grupo B', () => {
  const busqueda = 'mes=2026-10&canal=ecommerce&quintil=5&vs=1&vs_canal=salon'
  assert.equal(linkA('clientes', busqueda), `/clientes-vip/clientes?${busqueda}`)
  assert.equal(linkA('resumen', `?${busqueda}`), `/clientes-vip?${busqueda}`)
  // Al llegar, el filtro que se lee es el mismo (A y B).
  const llegada = new URLSearchParams(linkA('perfil', busqueda).split('?')[1].split('#')[0])
  assert.deepEqual(leerFiltro(llegada), leerFiltro(new URLSearchParams(busqueda)))
  assert.deepEqual(leerFiltro(llegada, 'vs_'), { ...SIN_FILTRO, canal: 'salon' })
  // Sin filtro, sin «?».
  assert.equal(linkA('datos', ''), '/clientes-vip/datos')
  assert.equal(linkA('que-lo-explica', ''), '/clientes-vip/que-lo-explica')
  // Con la parte de adentro que se pida.
  assert.equal(linkA('analisis', 'canal=salon', 'detalle-sucursales'), '/clientes-vip/analisis?canal=salon#detalle-sucursales')
  assert.equal(linkA('clientes', '', 'lista'), '/clientes-vip/clientes#lista')
  // La ventana de Comparar no viaja.
  assert.equal(linkA('oportunidades', 'canal=salon&comparar=1'), '/clientes-vip/oportunidades?canal=salon')
  assert.equal(linkA('acciones', 'canal=salon&comparar=1'), '/clientes-vip/acciones?canal=salon')
  // Las que salieron de la pantalla, a la más cercana (y sin el ancla: esa parte no está ahí).
  assert.equal(linkA('dias', ''), '/clientes-vip/analisis')
  assert.equal(linkA('dias', 'canal=salon', 'cada-dia'), '/clientes-vip/analisis?canal=salon')
  assert.equal(linkA('loyalty', ''), '/clientes-vip/perfil')
  assert.equal(linkA('seleccion', 'canal=salon'), '/clientes-vip?canal=salon')
})

prueba('cada herramienta del menú tiene su página con lo suyo (nada más apilado) y las que salieron de la pantalla llevan a otra', () => {
  const pagina = (h: string) => readFileSync(join(process.cwd(), `app/(dashboard)/clientes-vip/${h === 'resumen' ? '' : `${h}/`}page.tsx`), 'utf8')
  // Las del menú son las que tienen página; las demás llevan a una de esas.
  assert.deepEqual([...PAGINAS_PROPIAS], [...HERRAMIENTAS_DEL_MENU])
  assert.deepEqual(HERRAMIENTAS.filter((h) => !PAGINAS_PROPIAS.has(h)), ['dias', 'seleccion', 'loyalty'])
  assert.deepEqual(FUERA_DE_LA_PANTALLA, { dias: 'analisis', seleccion: 'resumen', loyalty: 'perfil' })
  for (const h of HERRAMIENTAS) {
    assert.ok((HERRAMIENTAS_DEL_MENU as readonly string[]).includes(destinoDe(h)), h)
    if (PAGINAS_PROPIAS.has(h)) assert.equal(destinoDe(h), h)
    else assert.ok(pagina(h).includes(`<HaciaLaPagina h="${h}" />`), h)
  }
  // Lo que dibuja cada una: su componente, y solo ese.
  const dibuja: Record<string, string[]> = {
    'resumen': ['<Resumen '], 'analisis': ['<ComoNosFue ', '<TarjetaDelPeso ', '<TodasLasSucursales '],
    'que-lo-explica': ['<QueLoExplica ', '<BloquesQueLoExplica ', '<TiposPorLoQueCompran '], 'el-mes': ['<ElMes />'],
    'que-hacer': ['<QueHacemos ', 'onRegistrar=', '<PanoramaDeAlertas />', '<DetalleDeAlertas />'],
    'oportunidades': ['<Oportunidades />'], 'perfil': ['<Perfil '], 'clientes': ['<NumerosDeClientes ', '<AQuienLlamar />', '<ListaClientes ', '<BuscarPorDocumento '],
    'acciones': ['<Acciones ', 'onNueva=', 'setRegistrando('], 'datos': ['<PanelDeCalidad ', '<CalidadEtapa2 '],
  }
  const todos = [...new Set(Object.values(dibuja).flat())].filter((x) => x.startsWith('<'))
  for (const h of HERRAMIENTAS_DEL_MENU) {
    const texto = pagina(h)
    for (const x of dibuja[h]) assert.ok(texto.includes(x), `${h}: ${x}`)
    for (const x of todos) if (!dibuja[h].includes(x)) assert.ok(!texto.includes(x), `${h} no dibuja ${x}`)
    assert.ok(!texto.includes('<HaciaLaPagina'), h)
  }
  // Lo que pidió Fidelidad que saliera sigue sin estar en ninguna.
  for (const h of HERRAMIENTAS_DEL_MENU) {
    for (const fuera of ['<DiasYCanal', '<Seleccion', '<Loyalty', '<MargenPorArticulo', '<EstadosMesAMes', '<InformeDelMes', '<Glosario',
      '<Dimensiones', '<Indicadores', '<GrillaDeHerramientas', '<BloquesQueHacemos', '<OtrosDatos', '<CargasExternas']) {
      assert.ok(!pagina(h).includes(fuera), `${h}: ${fuera}`)
    }
  }
})

prueba('el submenú de «Clientes VIP» en el menú lateral sale del registro, con el mes y el filtro de ahora', () => {
  assert.deepEqual([...HERRAMIENTAS_DEL_MENU], ['resumen', 'analisis', 'que-lo-explica', 'el-mes', 'que-hacer', 'oportunidades', 'perfil', 'clientes',
    'acciones', 'datos'])
  for (const h of HERRAMIENTAS_DEL_MENU) assert.ok((HERRAMIENTAS as readonly string[]).includes(h), h)
  // Adentro de Clientes VIP: los links conservan la búsqueda (sin la ventana de Comparar) y la de ahora queda marcada.
  const adentro = hijosDelMenu('/clientes-vip/que-hacer', 'mes=2026-10&canal=ecommerce&comparar=1')
  assert.deepEqual(adentro.map((x) => x.h), [...HERRAMIENTAS_DEL_MENU])
  assert.equal(adentro[0].href, '/clientes-vip?mes=2026-10&canal=ecommerce')
  assert.equal(adentro.find((x) => x.h === 'perfil')!.href, '/clientes-vip/perfil?mes=2026-10&canal=ecommerce')
  assert.deepEqual(adentro.filter((x) => x.actual).map((x) => x.h), ['que-hacer'])
  assert.deepEqual(hijosDelMenu('/clientes-vip', '').filter((x) => x.actual).map((x) => x.h), ['resumen'])
  // En una ruta que salió de la pantalla, queda marcada la que la reemplaza.
  assert.deepEqual(hijosDelMenu('/clientes-vip/loyalty', '').filter((x) => x.actual).map((x) => x.h), ['perfil'])
  // Afuera: ninguna marcada y los links limpios (la búsqueda de otra pantalla no es de Clientes VIP).
  const afuera = hijosDelMenu('/calendario', 'vista=mes')
  assert.ok(afuera.every((x) => !x.actual))
  assert.deepEqual(afuera.map((x) => x.href), HERRAMIENTAS_DEL_MENU.map((h) => rutaDe(h)))
  // Dónde arranca desplegado: adentro de Clientes VIP (cualquier ruta de adentro), no en otra pantalla.
  for (const r of ['/clientes-vip', '/clientes-vip/', '/clientes-vip/datos?x=1', '/clientes-vip/otra']) assert.equal(enClientesVip(r), true, r)
  for (const r of ['/calendario', '/clientes-vipx', '', null]) assert.equal(enClientesVip(r), false, String(r))
  // El menú lateral no escribe la lista a mano: la toma de acá, la pliega con la flechita y respeta el permiso del ítem.
  const menu = readFileSync(join(process.cwd(), 'components/layout/Sidebar.tsx'), 'utf8')
  assert.ok(menu.includes('hijosDelMenu(pathname, busqueda)') && menu.includes('enClientesVip(pathname)'))
  assert.ok(menu.includes('t(`clientesVip.herramientas.menu.${h}`)'))
  assert.ok(!/["'`]\/clientes-vip\/[a-z]/.test(menu), 'ninguna sub-ruta escrita a mano')
  assert.ok(menu.includes('aria-expanded={abierto} aria-controls="menu-clientes-vip"') && menu.includes('abierto && "rotate-90"'))
  assert.ok(menu.includes('const abierto = elegido && elegido.adentro === adentro ? elegido.abierto : adentro;'))
  assert.ok(/<Suspense fallback=\{<ClientesVipEnElMenu [^>]*busqueda=""/.test(menu) && menu.includes('useSearchParams().toString()'))
  assert.ok(menu.includes('min-h-[44px]') && menu.includes('perm: "clientes_vip.view"'))
  for (const t of [es, en, pt]) {
    assert.notEqual(t('clientesVip.herramientas.menuLateral.mostrar'), t('clientesVip.herramientas.menuLateral.ocultar'))
  }
})

prueba('el Resumen es solo la entrada: cada respuesta termina en el botón a su herramienta y, abajo, las demás', () => {
  assert.deepEqual([...HERRAMIENTAS_DE_LAS_PREGUNTAS], ['analisis', 'que-lo-explica', 'que-hacer'])
  // El mes (29/12/2026) va en la fila de las demás: no es una de las tres preguntas.
  assert.deepEqual([...MAS_HERRAMIENTAS], ['el-mes', 'oportunidades', 'perfil', 'clientes', 'acciones', 'datos'])
  // Entre las tres preguntas, las demás y el Resumen están todas las del menú, una vez.
  assert.deepEqual(['resumen', ...HERRAMIENTAS_DE_LAS_PREGUNTAS, ...MAS_HERRAMIENTAS].sort(), [...HERRAMIENTAS_DEL_MENU].sort())
  const gestion = readFileSync(join(process.cwd(), 'components/clientes-vip/Gestion.tsx'), 'utf8')
  const preguntas = [...gestion.matchAll(/<Respuesta n=\{(\d)\} pregunta="[^"]+" a="([\w-]+)"/g)].map((m) => m[2])
  assert.deepEqual(preguntas, [...HERRAMIENTAS_DE_LAS_PREGUNTAS])
  // Un botón de 44 px con su ícono y la flecha (no un link chiquito), con «Ver …» en los tres idiomas.
  assert.ok(gestion.includes('<BotonAHerramienta a={a} ver />') && gestion.includes('min-h-[44px]'))
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.pagina.ver', { parte: '¿X?' }).includes('¿X?'))
  assert.equal(es('clientesVip.pagina.ver', { parte: es('clientesVip.herramientas.menu.analisis') }), 'Ver ¿Cómo nos fue?')
  const entrada = readFileSync(join(process.cwd(), 'app/(dashboard)/clientes-vip/page.tsx'), 'utf8')
  assert.ok(entrada.includes('MAS_HERRAMIENTAS.map((h) => <li key={h}><BotonAHerramienta a={h} /></li>)'))
  // Las alertas, solo en el inicio (las pone el marco) y «Ocultar» las saca del todo.
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(marco.includes('{g && viendo && herramienta === "resumen" && ('))
  assert.ok(gestion.includes('if (!hay || plegada) return null;'))
})

prueba('menos ruido: el filtro arranca plegado en «Filtrar», con cada corte elegido en un chip que se saca', () => {
  const t = es
  const f = { ...SIN_FILTRO, canal: 'ecommerce' as const, quintil: 5, sucursal: 'ciudad de la costa' }
  const partes = partesDelFiltro(t, f, ['Ciudad de la Costa', 'Pocitos'])
  assert.deepEqual(partes.map((p) => p.corte), ['canal', 'quintil', 'sucursal'])
  assert.equal(partes[2].texto, 'Ciudad de la Costa')
  // El texto del filtro es la unión de sus partes (como antes).
  assert.equal(textoDelFiltroEn(t, f, ['Ciudad de la Costa']), partes.map((p) => p.texto).join(' · '))
  assert.deepEqual(partesDelFiltro(t, SIN_FILTRO), [])
  assert.equal(textoDelFiltroEn(t, SIN_FILTRO), es('clientesVip.filtro.valor.todos'))
  const filtro = readFileSync(join(process.cwd(), 'components/clientes-vip/FiltroGeneral.tsx'), 'utf8')
  assert.ok(filtro.includes('aria-expanded={plegable.abierto} aria-controls={`${id}-campos`}'))
  assert.ok(filtro.includes('onClick={() => onCambio({ ...filtro, [p.corte]: null })}'))
  // Los desplegables se abren y se cierran con animación (Animado), con el id que controla el botón.
  assert.ok(filtro.includes('<Animado abierto={abierto} id={`${id}-campos`}>'))
  // «Comparar con otro grupo» y «Copiar link» siguen al lado; la búsqueda por documento, adentro del filtro abierto.
  assert.ok(filtro.includes('t("clientesVip.comparar.abrir")') && filtro.includes('t("clientesVip.filtro.copiar")'))
  assert.ok(filtro.indexOf('<BuscarPorDocumento') > filtro.indexOf('<Animado abierto={abierto} id={`${id}-campos`}>'))
  for (const idioma of [es, en, pt]) assert.ok(idioma('clientesVip.filtro.sacarUno', { cual: 'Ecommerce' }).includes('Ecommerce'))
  // El marco lo abre plegado y recuerda en este navegador si quedó abierto (con try/catch: modo privado).
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(marco.includes('<FiltroGeneral plegable={{ abierto: filtroAbierto, onCambio: setFiltroAbierto }}'))
  assert.ok(marco.includes('try { return localStorage.getItem(FILTRO_ABIERTO) === "1"; } catch { return false; }'))
  assert.ok(marco.includes('try { localStorage.setItem(FILTRO_ABIERTO, si ? "1" : "0"); } catch {'))
})

prueba('menos ruido: en cada herramienta, lo secundario va en desplegables cerrados con su renglón', () => {
  const leerArchivo = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
  const gestion = leerArchivo('components/clientes-vip/Gestion.tsx')
  // El desplegable es un botón con aria-expanded y su panel, que se abre y se cierra con animación (28/12/2026, tercera
  // vuelta: antes era un <details> y se abría de golpe), con el renglón de 48 px y la flecha que gira.
  assert.ok(gestion.includes('<section id={id} data-vip-plegable') && gestion.includes('aria-expanded={abierto} aria-controls={panel}'))
  assert.ok(gestion.includes('className="flex min-h-[48px] w-full items-center') && gestion.includes('<Animado abierto={abierto} id={panel}>'))
  assert.ok(!/<details id=\{id\}/.test(gestion))
  // Su estado vive en el proveedor: queda como se dejó al ir y volver, y un link con su ancla lo abre.
  assert.ok(gestion.includes('abierto={abiertos.has(p.id)} onCambio={cambiarAbierto(p.id)}'))
  assert.ok(leerArchivo('components/clientes-vip/ProveedorVip.tsx').includes('if (el.hasAttribute("data-vip-plegable")) abrir(id);'))
  // ¿Cómo nos fue?: a la vista, la venta contra el año anterior, el peso y la venta por mes; lo demás, cerrado.
  for (const id of ['margen-porcentual', 'por-sucursal', 'por-categoria', 'por-canal']) assert.ok(gestion.includes(`<TarjetaPlegada id="${id}"`), id)
  // (La venta contra el año anterior es una fila de indicadores, con su encabezado; la venta por mes, su tarjeta.)
  assert.ok(gestion.includes('<EncabezadoDeSeccion titulo="La venta contra el año anterior"') && gestion.includes('titulo={`Venta VIP por mes'))
  assert.ok(leerArchivo('app/(dashboard)/clientes-vip/analisis/page.tsx').includes('<Plegable plano id="detalle-sucursales"'))
  // ¿Qué lo explica?: a la vista, la descomposición y la cascada; cerrados, los tipos de cliente y los artículos.
  assert.ok(gestion.includes('titulo="¿Por qué cambió la venta?"') && gestion.includes('id="por-tipo-de-cliente"'))
  const exp = leerArchivo('components/clientes-vip/Explicacion.tsx')
  assert.ok(exp.includes('<Tarjeta className="lg:col-span-2" titulo="Aporte de cada categoría a la variación"'))
  assert.equal(exp.split('<TarjetaPlegada className="lg:col-span-2" id="nuevos-y-dejados"').length - 1, 2)
  // ¿Qué podemos hacer?: a la vista, los grupos para accionar; cerrados, lo demás.
  assert.ok(gestion.includes('<EncabezadoDeSeccion id="grupos-titulo" titulo={t("clientesVip.alertas.grupos")} derecha={<Estimacion />}'))
  for (const id of ['que-haria', 'prediccion', 'crecer-y-recuperar']) assert.ok(gestion.includes(`<TarjetaPlegada id="${id}"`), id)
  // Perfil y Oportunidades: lo principal a la vista y el resto con su renglón.
  const perfil = leerArchivo('components/clientes-vip/Perfil.tsx')
  for (const id of ['perfil-tipo', 'perfil-estado', 'perfil-sucursal', 'perfil-edad']) assert.ok(perfil.includes(`plegada="${id}"`), id)
  // El sexo va a la vista, al lado del quintil (una barra partida, corta), con su id: un link con su ancla lo trae.
  assert.ok(perfil.includes('<RepartoTarjeta forma="partida" id="perfil-sexo"'))
  assert.ok(perfil.includes('<RepartoTarjeta titulo={t("clientesVip.perfil.quintil")} r={p.quintil} porVenta />'))
  const op = leerArchivo('components/clientes-vip/Oportunidades.tsx')
  assert.ok(op.includes('<Seccion nivel={3} id="que-ofrecer"') && op.includes('<Plegable id="donde-crecer"') && op.includes('<Plegable id="primera-compra"'))
  // Y /oportunidades se pide recién cuando se abre una de las dos partes que lo usan.
  assert.ok(op.includes('usePedidosOportunidades(CERRADAS.some((id) => abiertos.has(id)))') && op.includes('conOportunidades ? k.oportunidades : null'))
  for (const t of [es, en, pt]) {
    for (const k of ['oportunidades.dondeCrecerResumen', 'oportunidades.primeraResumen', 'perfil.faltaElDato', 'herramientas.datos.comoSeArmaron',
      'herramientas.datos.comoSeArmaronResumen', 'pagina.masHerramientas']) assert.ok(t(`clientesVip.${k}`).length > 5, k)
  }
  // La frase bajo el título de una herramienta, en un renglón (repite lo que ya dice el Resumen); el título lo dice la cabecera.
  assert.ok(gestion.includes('nivel === 2 ? "line-clamp-1" : "line-clamp-2"') && gestion.includes('tituloOculto ? { "aria-label": titulo }'))
  for (const [a, x] of [['analisis', '<ComoNosFue g={g} tituloOculto'], ['que-lo-explica', '<QueLoExplica g={g} tituloOculto'],
    ['que-hacer', '<QueHacemos g={g} tituloOculto'], ['perfil', '<Perfil tituloOculto']]) {
    assert.ok(leerArchivo(`app/(dashboard)/clientes-vip/${a}/page.tsx`).includes(x), a)
  }
  const marco = leerArchivo('components/clientes-vip/MarcoVip.tsx')
  assert.ok(marco.includes('t(`clientesVip.herramientas.menu.${actual}`)') && marco.includes('<EnlaceVip a="resumen"'))
})

prueba('cambiar el filtro y pasar a otra herramienta: el filtro nuevo llega (y «comparar» se respeta)', () => {
  // Lo que hace el proveedor: cambiar el filtro es nuevaBusqueda sobre la búsqueda de ahora; ir a otra herramienta, linkA
  // con esa búsqueda.
  const enClientes = nuevaBusqueda('mes=2026-11&canal=ecommerce', { a: { ...SIN_FILTRO, canal: 'ecommerce', estado: 'en_riesgo' } })
  assert.equal(enClientes, 'mes=2026-11&canal=ecommerce&estado=en_riesgo')
  assert.equal(linkA('analisis', enClientes), '/clientes-vip/analisis?mes=2026-11&canal=ecommerce&estado=en_riesgo')
  // Cambiar el grupo B con la ventana abierta la deja abierta (comparar=1 no es del filtro: queda).
  const conB = nuevaBusqueda('canal=ecommerce&comparar=1', { b: { ...SIN_FILTRO, tipo: 'frescos' } })
  assert.ok(comparaAbierto(new URLSearchParams(conB)))
  assert.equal(new URLSearchParams(conB).get('vs_tipo'), 'frescos')
})

prueba('«Comparar» queda en la URL: se abre y se cierra sin tocar el mes, el filtro ni el grupo B', () => {
  const b = 'mes=2026-10&canal=ecommerce&vs=1&vs_canal=salon'
  const abierta = conComparar(b, true)
  assert.equal(abierta, `${b}&comparar=1`)
  assert.ok(comparaAbierto(new URLSearchParams(abierta)))
  assert.equal(conComparar(abierta, false), b)
  assert.equal(conComparar(`?${abierta}`, false), b)
  assert.ok(!comparaAbierto(new URLSearchParams(b)))
  // Abrirla dos veces no la duplica.
  assert.equal(conComparar(abierta, true), abierta)
  // Solo «1» abre (un link roto no abre la ventana).
  assert.ok(!comparaAbierto(new URLSearchParams('comparar=si')))
})

prueba('los links viejos con ancla llevan a la herramienta que hoy tiene esa parte, con su mes y su filtro', () => {
  const b = '?mes=2026-10&canal=ecommerce'
  const q = 'mes=2026-10&canal=ecommerce'
  // Los de la página única (28/12/2026, primera vuelta): cada parte es ahora una herramienta.
  assert.equal(deAnclaVieja('#como-nos-fue', b), `/clientes-vip/analisis?${q}`)
  assert.equal(deAnclaVieja('#que-lo-explica', b), `/clientes-vip/que-lo-explica?${q}`)
  assert.equal(deAnclaVieja('#que-hacemos', b), `/clientes-vip/que-hacer?${q}`)
  assert.equal(deAnclaVieja('#oportunidades', ''), '/clientes-vip/oportunidades')
  assert.equal(deAnclaVieja('#perfil', ''), '/clientes-vip/perfil')
  assert.equal(deAnclaVieja('#detalle', ''), '/clientes-vip/analisis#detalle-sucursales')
  assert.equal(deAnclaVieja('#detalle-sucursales', b), `/clientes-vip/analisis?${q}#detalle-sucursales`)
  assert.equal(deAnclaVieja('#detalle-clientes', ''), '/clientes-vip/clientes')
  assert.equal(deAnclaVieja('#detalle-calidad', ''), '/clientes-vip/datos')
  assert.equal(deAnclaVieja('#lista', b), `/clientes-vip/clientes?${q}#lista`)
  // Los de antes.
  assert.equal(deAnclaVieja('#acciones', b), `/clientes-vip/acciones?${q}`)
  assert.equal(deAnclaVieja('#comparar', b), `/clientes-vip/perfil?${q}&comparar=1`)
  assert.equal(deAnclaVieja('#detalle-informe', ''), '/clientes-vip/analisis')
  assert.equal(deAnclaVieja('#detalle-donde', ''), '/clientes-vip/analisis')
  assert.equal(deAnclaVieja('#detalle-definiciones', ''), '/clientes-vip/datos')
  assert.equal(deAnclaVieja('#detalle-microsegmentos', ''), '/clientes-vip/perfil')
  assert.equal(deAnclaVieja('#mas-del-mes', b), `/clientes-vip/analisis?${q}#detalle-sucursales`)
  // La ventana de «Comparar» que traía el link no viaja (salvo que el ancla la abra).
  assert.equal(deAnclaVieja('#perfil', 'canal=salon&comparar=1'), '/clientes-vip/perfil?canal=salon')
  // Las que la entrada tiene, sin ancla o una que no existe: se queda como está.
  for (const a of ['#resumen', '#filtro-general', '', '#cualquiera']) assert.equal(deAnclaVieja(a, b), null, a)
  // En cualquier herramienta: una que salió de la pantalla lleva a la más cercana; una parte que se mudó, a donde está.
  assert.equal(adondeLleva('dias', '#cada-dia', b), `/clientes-vip/analisis?${q}`)
  assert.equal(adondeLleva('loyalty', '#salesforce', ''), '/clientes-vip/perfil')
  assert.equal(adondeLleva('seleccion', '', b), `/clientes-vip?${q}`)
  assert.equal(adondeLleva('analisis', '#que-lo-explica', b), `/clientes-vip/que-lo-explica?${q}`)
  assert.equal(adondeLleva('analisis', '#mas-del-mes', ''), '/clientes-vip/analisis#detalle-sucursales')
  // Lo que cada herramienta sigue teniendo se queda: un ancla de la entrada no vale en otra herramienta.
  assert.equal(adondeLleva('analisis', '#como-nos-fue', b), null)
  assert.equal(adondeLleva('perfil', '#perfil', b), null)
  assert.equal(adondeLleva('clientes', '#lista', b), null)
  assert.deepEqual(Object.keys(ANCLAS_MUDADAS), ['analisis'])
  // Cada ancla vieja lleva a una herramienta del menú y, si deja un ancla, es una parte que esa página dibuja.
  const leerArchivo = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
  const dondeSeDibuja: Record<string, string> = {
    'detalle-sucursales': leerArchivo('app/(dashboard)/clientes-vip/analisis/page.tsx'),
    'lista': leerArchivo('app/(dashboard)/clientes-vip/clientes/page.tsx'),
  }
  for (const [a, d] of [...Object.entries(ANCLAS_VIEJAS), ...Object.entries(ANCLAS_MUDADAS.analisis ?? {})]) {
    assert.ok((HERRAMIENTAS_DEL_MENU as readonly string[]).includes(d.a), a)
    if (d.ancla) assert.ok(dondeSeDibuja[d.ancla]?.includes(`id="${d.ancla}"`), `${a} → ${d.ancla}`)
  }
  // Sin vuelta: el destino de un link viejo se queda donde llega (su ancla, si deja una, no se muda de nuevo). El marco
  // vuelve a mirar cada vez que cambia el ancla: con una vuelta no pararía.
  for (const [a, d] of [...Object.entries(ANCLAS_VIEJAS), ...Object.entries(ANCLAS_MUDADAS.analisis ?? {})]) {
    assert.equal(adondeLleva(d.a, d.ancla ? `#${d.ancla}` : '', d.comparar ? 'comparar=1' : ''), null, a)
  }
  // Quién los lleva: el marco (las partes que se mudaron) y la página de cada herramienta que salió de la pantalla.
  const marco = leerArchivo('components/clientes-vip/MarcoVip.tsx')
  assert.ok(marco.includes('const destino = adondeLleva(herramienta, anclaDeAhora(), window.location.search);'))
  assert.ok(marco.includes('if (destino) router.replace(destino, { scroll: false });'))
  // También si solo cambia el ancla (pegar /clientes-vip#como-nos-fue estando ya en /clientes-vip no recarga la página:
  // el navegador avisa con «hashchange»), y el aviso se saca al irse. Un ancla mal escrita («#%») no rompe la página.
  const links = /function useLinksDeAntes\(\) \{[\s\S]*?\n\}/.exec(marco)?.[0] ?? ''
  assert.ok(links.includes('mirar();') && links.includes('window.addEventListener("hashchange", mirar);'))
  assert.ok(links.includes('return () => window.removeEventListener("hashchange", mirar);'))
  assert.ok(/function anclaDeAhora\(\): string \{\s*try \{ return decodeURIComponent\(window\.location\.hash\); \} catch \{ return window\.location\.hash; \}/.test(marco))
  assert.ok(leerArchivo('components/clientes-vip/HaciaLaPagina.tsx').includes('adondeLleva(h, hash, window.location.search) ?? linkA(h, window.location.search)'))
})

prueba('ningún href="#…" en Clientes VIP: «atrás» y cerrar «Comparar» no caen en un paso sin el estado de Next', () => {
  // Revisión del 22/12/2026: el chip del filtro (<a href="#filtro-general">) y «Ver el reparto del grupo» (<a href="#perfil">)
  // creaban un paso del historial con history.state = null, que el router de Next no atiende: «atrás» cambiaba la URL y
  // no la pantalla, y la X de «Comparar» (history.back) caía en ese paso y la ventana no se cerraba. Ahora son botones
  // que llevan a la parte (llevarA).
  const archivos = [
    ...['Acciones', 'Alertas', 'CompararGrupos', 'EnlaceVip', 'Explicacion', 'FichaVip', 'FiltroGeneral', 'Gestion', 'ListaClientes', 'MarcoVip', 'Perfil',
      'Piezas', 'SinInforme'].map((n) => `components/clientes-vip/${n}.tsx`),
    ...HERRAMIENTAS.map((h) => `app/(dashboard)/clientes-vip/${h === 'resumen' ? '' : `${h}/`}page.tsx`),
  ]
  for (const a of archivos) {
    const texto = readFileSync(join(process.cwd(), a), 'utf8')
    const anclas = [...texto.matchAll(/href=["{`]+#([\w-]+)/g)].map((m) => m[1])
    assert.deepEqual(anclas, [], a)
    // Tampoco se abre un desplegable del Detalle de otra herramienta.
    assert.ok(!/abrir\("detalle-clientes"/.test(texto), a)
  }
})

prueba('la etapa 2 se pide donde se usa: ¿Qué lo explica?, Datos y el Resumen (donde van sus avisos)', () => {
  assert.deepEqual([...USAN_LA_EXPLICACION].sort(), ['datos', 'que-lo-explica', 'resumen'])
  for (const h of ['analisis', 'que-hacer', 'perfil', 'clientes', 'acciones', 'oportunidades'] as const) assert.ok(!USAN_LA_EXPLICACION.has(h), h)
  // Las que la usan la dibujan (o, el Resumen, muestra su aviso); las demás no la tocan.
  const pagina = (h: string) => readFileSync(join(process.cwd(), `app/(dashboard)/clientes-vip/${h}/page.tsx`), 'utf8')
  assert.ok(pagina('que-lo-explica').includes('v={exp}') && pagina('datos').includes('v={exp}'))
  for (const h of ['analisis', 'que-hacer', 'perfil', 'clientes', 'acciones', 'oportunidades']) assert.ok(!/\bexp\b/.test(pagina(h).replace(/^\/\/.*$/gm, '')), h)
})

const accion = (estado: 'esperando' | 'medida' | 'anulada', id: number) => ({ id, estado }) as unknown as AccionesVip['acciones'][number]
const base: LoQueYaLlego = {
  gestion: {
    mes: '2026-11', anterior: '2025-11', ultimo_mes: '2026-11', resumen: { venta: { ahora: 32_200_000, variacion: 8.6 } },
    grupos: [{ clientes: 400, falta: null }, { clientes: 0, falta: null }, { clientes: null, falta: 'falta Valentina' }, { clientes: 12, falta: null }],
    expuestos: new Array(25).fill(0), calidad: { avisos: [1] }, filtro: null,
  },
  acciones: { preparando: false, acciones: [accion('esperando', 1), accion('esperando', 2), accion('medida', 3), accion('anulada', 4)],
    rendimiento: { todas: null, por_tipo: {}, medidas: 1 }, regla: '', hay_para_medir: false },
  tablero: { clientes: 2_400, cargas: [1, 2, 3, 4, 5], ultimo_mes: '2026-11' },
  grupo: null,
  hayFiltro: false,
}

prueba('las líneas de estado de la entrada salen de lo que ya llegó', () => {
  const l = lineasDeEstado(es, 'es', base)
  assert.equal(llano(l['analisis']), 'Noviembre 2026: $ 32,2 M, 8,6% más que en noviembre 2025')
  assert.equal(l['que-hacer'], '2 grupos para accionar · 25 clientes con venta expuesta')
  assert.equal(l['acciones'], '2 esperando · 1 medida · 1 anulada')
  assert.equal(l['perfil'], 'Los 2.400 clientes VIP')
  assert.equal(l['clientes'], '2.400 clientes · los 10 con más venta expuesta')
  assert.equal(l['datos'], 'Datos hasta noviembre 2026 · 1 aviso · 5 cargas')
  // En inglés y en portugués, con sus palabras.
  assert.equal(lineasDeEstado(en, 'en', base)['acciones'], '2 waiting · 1 measured · 1 cancelled')
  assert.equal(lineasDeEstado(pt, 'pt', base)['datos'], 'Dados até novembro de 2026 · 1 aviso · 5 cargas')
})

prueba('sin lo que arma una línea, la tarjeta va sin línea (nada inventado); con filtro, los del grupo', () => {
  const nada = lineasDeEstado(es, 'es', { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false })
  // Las doce herramientas (sin la entrada): tampoco las dos de la etapa 5 sin abrirlas, ni Selección y Loyalty (etapa
  // 6), que la entrada no pide, ni El mes (29/12/2026), que se pide recién al abrirlo.
  assert.deepEqual(Object.values(nada), [null, null, null, null, null, null, null, null, null, null, null, null])
  assert.deepEqual(Object.keys(nada).sort(), HERRAMIENTAS.filter((h) => h !== 'resumen').slice().sort())
  // Con filtro pero sin el grupo todavía: no se dice el total de todos como si fuera del grupo.
  const esperando = lineasDeEstado(es, 'es', { ...base, hayFiltro: true, grupo: null })
  assert.equal(esperando['perfil'], null)
  assert.equal(esperando['clientes'], null)
  const grupo = { clave: 'canal=ecommerce', texto: 'Ecommerce', mes_del_perfil: '2026-11', clientes: 312, de: 2_400, sobre: '' }
  const conGrupo = lineasDeEstado(es, 'es', { ...base, hayFiltro: true, grupo })
  assert.equal(conGrupo['perfil'], 'Los 312 del grupo')
  assert.equal(conGrupo['clientes'], '312 clientes · los 10 con más venta expuesta')
  // La venta que baja, sin variación y las acciones de los otros estados.
  const g = base.gestion!
  assert.equal(llano(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: -3.25 } } } })['analisis']),
    'Noviembre 2026: $ 900.000, 3,3% menos que en noviembre 2025')
  assert.equal(llano(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: null } } } })['analisis']),
    'Noviembre 2026: $ 900.000')
  assert.equal(lineasDeEstado(es, 'es', { ...base, acciones: { ...base.acciones!, acciones: [] } })['acciones'], 'Ninguna registrada todavía')
  assert.equal(lineasDeEstado(es, 'es', { ...base, acciones: { ...base.acciones!, preparando: true } })['acciones'], 'Se está preparando')
  assert.equal(lineasDeEstado(es, 'es', { ...base, gestion: { ...g, calidad: { avisos: [] } } })['datos'], 'Datos hasta noviembre 2026 · sin avisos · 5 cargas')
})

prueba('lo guardado por clave: abrir dos veces lo mismo es un solo pedido, y se guardan hasta 20', () => {
  let m: ReadonlyMap<string, number> = new Map()
  for (let i = 0; i < MAX_GUARDADAS + 5; i++) m = guardarRespuesta(m, `k${i}`, i)
  assert.equal(m.size, MAX_GUARDADAS)
  assert.ok(!m.has('k0') && m.has(`k${MAX_GUARDADAS + 4}`))
  // Volver a guardar una la pasa a la más nueva (no se va primero).
  m = guardarRespuesta(m, 'k5', 55)
  m = guardarRespuesta(m, 'nueva', 1)
  assert.ok(m.has('k5') && !m.has('k6'))
  assert.equal(m.get('k5'), 55)
  // No cambia el mapa de antes (es estado de React).
  const antes = new Map([['a', 1]])
  guardarRespuesta(antes, 'b', 2)
  assert.deepEqual([...antes.keys()], ['a'])
  // Las claves: cambian con lo que cambia el pedido, no con otra cosa.
  const lista = { filtro: 'canal=ecommerce', buscar: '', orden: 'riesgo', mes: null, pagina: 1, version: 0 }
  assert.equal(claveDeLaLista(lista), claveDeLaLista({ ...lista }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, pagina: 2 }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, version: 1 }))
  assert.notEqual(claveDeLaLista(lista), claveDeLaLista({ ...lista, mes: '2026-10' }))
  assert.equal(claveDeLaComparacion(null, 'canal=ecommerce', 'canal=salon', 0), '|canal=ecommerce|canal=salon|0')
  assert.notEqual(claveDeLaComparacion('2026-10', 'a', 'b', 0), claveDeLaComparacion('2026-10', 'a', 'c', 0))
})

prueba('lo que cambia solo la búsqueda va por la historia del navegador (router.replace no la cambiaba tras abrir un link)', () => {
  // Prueba en la plataforma del 22/12/2026: abriendo /clientes-vip?canal=ecommerce, router.replace con otro filtro dejaba
  // la URL como estaba (y el filtro no cambiaba). window.history.replaceState/pushState sí (Next lo sincroniza).
  const p = readFileSync(join(process.cwd(), 'components/clientes-vip/ProveedorVip.tsx'), 'utf8')
  // router.replace solo para cambiar de herramienta desde una ventana (el paso de la ventana se reemplaza).
  assert.equal(p.split('router.replace(').length - 1, 1)
  assert.ok(p.includes('if (desdeUnaVentana) router.replace(destino'))
  assert.ok(p.includes('window.history.replaceState(soloLaMarca(window.history.state), "", busqueda ?'))
  assert.ok(p.includes('window.history.pushState(null, "", `${pathname}?${busquedaAlAbrirComparar('))
})

prueba('el layout envuelve todo en Suspense (useSearchParams) y la navegación marca la herramienta actual', () => {
  const layout = readFileSync(join(process.cwd(), 'app/(dashboard)/clientes-vip/layout.tsx'), 'utf8')
  assert.ok(/<Suspense[\s\S]*<ProveedorVip>[\s\S]*<MarcoVip>/.test(layout))
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  const enlace = readFileSync(join(process.cwd(), 'components/clientes-vip/EnlaceVip.tsx'), 'utf8')
  assert.ok(enlace.includes('aria-current={actual ? "page" : undefined}'))
  // En el celular (el menú lateral es un cajón): «Filtrar» y «Comparar» de 44 px y, abajo, las herramientas del menú en
  // una fila (de 44 px de alto) que se corre de costado adentro de la barra (nunca la página), con la de ahora marcada.
  assert.ok(marco.includes('min-h-[44px]') && marco.includes('HERRAMIENTAS_DEL_MENU.map'))
  assert.ok(marco.includes('<EnlaceVip a={h} actual={h === actual}'))
  assert.equal(marco.split('overflow-x-auto').length - 1, 1)
  assert.ok(!marco.includes('<MenuDeHerramientas />'))
  // Con el submenú del menú lateral a la vista la barra no se dibuja: él hace ese trabajo. El corte es md, el mismo en
  // que el menú deja de ser un cajón (con lg, entre 768 y 1023 px la lista se veía dos veces: el submenú y la barra).
  const nav = /<nav data-vip-barra[^>]*>/.exec(marco)?.[0] ?? ''
  assert.ok(nav.includes(' md:hidden ') && nav.includes('md:data-[sin-submenu]:block') && nav.includes('data-sin-submenu={sinSubmenu ? "" : undefined}'))
  assert.ok(!nav.includes('lg:hidden') && !marco.includes('menu-oculto'))
  const menu = readFileSync(join(process.cwd(), 'components/layout/Sidebar.tsx'), 'utf8')
  assert.ok(menu.includes('"md:relative md:translate-x-0 md:min-h-screen md:visible"'), 'el menú lateral está fijo desde md')
  assert.ok(marco.includes('md:min-h-0 md:py-1') && !marco.includes('lg:min-h-0'))
  // Vuelve cuando el submenú no se ve: el menú oculto, el submenú cerrado con la flechita o «Herramientas» plegado
  // (antes solo con el menú oculto: con el submenú cerrado no quedaba ninguna lista de herramientas en la pantalla).
  assert.equal(submenuALaVista({ oculto: false, desplegado: true }), true)
  assert.equal(submenuALaVista({ oculto: true, desplegado: true }), false)
  assert.equal(submenuALaVista({ oculto: false, desplegado: false }), false)
  assert.equal(submenuALaVista({ oculto: true, desplegado: false }), false)
  // Mientras el menú no se dibujó (carga aparte) se supone a la vista: la barra no aparece un instante y se va.
  assert.equal(submenuALaVista({ oculto: false, desplegado: null }), true)
  assert.equal(submenuALaVista({ oculto: true, desplegado: null }), false)
  assert.ok(marco.includes('const sinSubmenu = !submenuALaVista({ oculto: menuOculto, desplegado });'))
  // El menú lo dice antes de pintar: desplegado o no mientras «Clientes VIP» está dibujado, y que no cuando no lo está.
  assert.ok(/useLayoutEffect\(\(\) => \{\s*decir\(abierto\);\s*return \(\) => decir\(false\);\s*\}, \[abierto, decir\]\);/.test(menu))
  assert.ok(menu.includes('const vipEnElMenu = verHerramientas && nav.some((n) => n.href === RAIZ_VIP);'))
  // (con el usuario ya cargado: antes el menú está vacío y no dice nada).
  assert.ok(/useLayoutEffect\(\(\) => \{\s*if \(hayUsuario && !vipEnElMenu\) decirSubmenuVip\(false\);\s*\}, \[hayUsuario, vipEnElMenu, decirSubmenuVip\]\);/.test(menu))
  // No es una preferencia: no se guarda en el navegador (el que se guarda es «oculto»).
  const tienda = readFileSync(join(process.cwd(), 'store/menuLateral.ts'), 'utf8')
  assert.ok(/export const useSubmenuVip = create<EstadoSubmenuVip>\(\)\(set => \(\{\s*desplegado: null,/.test(tienda))
  // Sin desenfoque detrás de la barra (Lucía).
  assert.ok(!marco.includes('backdrop-blur'))
})

prueba('la barra de las herramientas queda fija arriba al bajar: la que se pega es la <nav>', () => {
  // Prueba del 22/12/2026: el div con «sticky top-0» estaba adentro de una <nav> de su mismo alto, y un sticky no sale de
  // su contenedor: con scrollTop=900 las pestañas pasaban de top=115 a top=-785 (y el chip del filtro se iba con ellas).
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  const nav = /<nav data-vip-barra[^>]*>/.exec(marco)?.[0] ?? ''
  assert.ok(/className="sticky /.test(nav), nav)
  // Ningún otro sticky adentro (no puede pegarse dentro de su propio contenedor).
  assert.equal((marco.match(/["` ]sticky[ "`]/g) ?? []).length, 1)
  // Se pega al borde de <main>, no a su relleno (con top-0 quedaba una franja de 19 px por donde se veía lo de abajo):
  // el top negativo de cada ancho es el relleno de <main> en ese ancho.
  const layout = readFileSync(join(process.cwd(), 'app/(dashboard)/layout.tsx'), 'utf8')
  const relleno = /<main className=\{`[^`]*?\b(pt-\d+) (?:\S+ )*?sm:(pt-\d+) (?:\S+ )*?lg:(pt-\d+)/.exec(layout)
  assert.ok(relleno, 'el relleno de <main>')
  const [, pt, sm, lg] = relleno!
  for (const [clase, prefijo] of [[pt, ''], [sm, 'sm:'], [lg, 'lg:']]) assert.ok(nav.includes(` ${prefijo}-top-${clase.slice(3)} `), `${prefijo}-top-${clase.slice(3)}`)
  // Lleva el grupo del filtro (notebook) y «Filtrar» con el grupo (celular): al bajar, siempre se ve qué grupo se mira.
  assert.ok(marco.includes('t("clientesVip.filtro.activo", { texto: textoDelFiltroActual })'))
})

prueba('las partes de ¿Cómo nos fue? existen donde se dibujan, y «¿Qué lo explica?» se mudó a su herramienta', () => {
  assert.deepEqual(PARTES.analisis, ['como-nos-fue', 'detalle-sucursales'])
  const gestion = readFileSync(join(process.cwd(), 'components/clientes-vip/Gestion.tsx'), 'utf8')
  assert.ok(gestion.includes('id="como-nos-fue"') && gestion.includes('id="que-lo-explica"') && gestion.includes('id="que-hacemos"'))
  assert.ok(readFileSync(join(process.cwd(), 'app/(dashboard)/clientes-vip/analisis/page.tsx'), 'utf8').includes('id="detalle-sucursales"'))
  assert.deepEqual(ANCLAS_MUDADAS.analisis?.['que-lo-explica'], { a: 'que-lo-explica' })
  assert.deepEqual(ANCLAS_VIEJAS['mas-del-mes'], { a: 'analisis', ancla: 'detalle-sucursales' })
})

prueba('al cambiar de herramienta en el celular, la página arranca donde empieza la barra (lo de la herramienta se ve)', () => {
  // Prueba del 22/12/2026: en 390×664 lo de la herramienta empezaba en y=786 (abajo del título, el mes, los botones, la
  // grilla y el filtro): tocar una parecía no hacer nada.
  assert.equal(scrollAlCambiar({ celular: true, ahora: 0, barra: 240 }), 240)
  assert.equal(scrollAlCambiar({ celular: true, ahora: 3000, barra: 240 }), 240)
  // En la notebook todo eso entra en la primera pantalla: arriba queda arriba; si se había bajado, a la barra.
  assert.equal(scrollAlCambiar({ celular: false, ahora: 0, barra: 180 }), 0)
  assert.equal(scrollAlCambiar({ celular: false, ahora: 2500, barra: 180 }), 180)
  // Con «atrás», donde estaba.
  assert.equal(scrollAlCambiar({ celular: true, ahora: 0, barra: 240, volver: 1234 }), 1234)
})

prueba('«Comparar» se abre con el grupo B de la última vez, se haya cerrado como se haya cerrado', () => {
  const salon = { ...SIN_FILTRO, canal: 'salon' as const }
  // Sin B en el link: el recordado.
  const abierta = busquedaAlAbrirComparar('canal=ecommerce', { ...SIN_FILTRO, tipo: 'frescos' })
  assert.ok(comparaAbierto(new URLSearchParams(abierta)))
  assert.deepEqual(leerFiltro(new URLSearchParams(abierta), 'vs_'), { ...SIN_FILTRO, tipo: 'frescos' })
  assert.deepEqual(leerFiltro(new URLSearchParams(abierta)), { ...SIN_FILTRO, canal: 'ecommerce' })
  // El link trae su B: manda el del link.
  const delLink = busquedaAlAbrirComparar('?canal=ecommerce&vs=1&vs_canal=salon', { ...SIN_FILTRO, tipo: 'frescos' })
  assert.deepEqual(leerFiltro(new URLSearchParams(delLink), 'vs_'), salon)
  // Sin nada recordado: solo se abre.
  assert.equal(busquedaAlAbrirComparar('mes=2026-10', null), 'mes=2026-10&comparar=1')
  // El proveedor ya no vuelve a poner lo de adentro después de cerrar con la X (el informe quedaba distinto según
  // cómo se cerraba) y «Ecommerce contra Salón» cambia A solo en la comparación (antes cambiaba el filtro del informe).
  const p = readFileSync(join(process.cwd(), 'components/clientes-vip/ProveedorVip.tsx'), 'utf8')
  assert.ok(!p.includes('despuesDeVolver'))
  assert.ok(p.includes('setADeLaComparacion({ ...SIN_FILTRO, canal: "ecommerce" })'))
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(!marco.includes('onCompararCanales={() => v.setFiltro('))
  assert.ok(marco.includes('a={v.aComparar}'))
})

prueba('la carga se puede cerrar mientras lee el archivo; solo se traba mientras sube', () => {
  assert.equal(cargaTrabada('subiendo'), true)
  for (const p of ['elegir', 'leyendo', 'comprimiendo', 'columnas', 'revisar', 'listo', 'error']) assert.equal(cargaTrabada(p), false, p)
  const c = readFileSync(join(process.cwd(), 'components/clientes-vip/CargarArchivo.tsx'), 'utf8')
  assert.ok(c.includes('const ocupado = cargaTrabada(paso.tipo);'))
  // Mientras lee, «Cancelar» corta el lector.
  assert.ok(c.includes('lector.current?.terminate(); lector.current = null; setPaso({ tipo: "elegir" })'))
})

prueba('después de una carga, la etapa 2 espera el mes nuevo (no pide la del mes anterior)', () => {
  // Con el mes elegido, ese.
  assert.equal(mesDeLaExplicacion({ mes: '2026-09', tablero: '2026-10', tableroAlDia: true, informe: '2026-10', informeAlDia: true }), '2026-09')
  // Como siempre: el último del tablero.
  assert.equal(mesDeLaExplicacion({ mes: null, tablero: '2026-10', tableroAlDia: true, informe: null, informeAlDia: false }), '2026-10')
  // Recién cargado noviembre: el tablero y el informe de antes dicen octubre. Antes se pedía octubre con la vuelta nueva.
  assert.equal(mesDeLaExplicacion({ mes: null, tablero: '2026-10', tableroAlDia: false, informe: '2026-10', informeAlDia: false }), null)
  // Llega el informe nuevo antes que el tablero: su mes.
  assert.equal(mesDeLaExplicacion({ mes: null, tablero: '2026-10', tableroAlDia: false, informe: '2026-11', informeAlDia: true }), '2026-11')
  assert.equal(mesDeLaExplicacion({ mes: null, tablero: '2026-11', tableroAlDia: true, informe: '2026-10', informeAlDia: false }), '2026-11')
})

prueba('mientras el perfil del mes se arma (409), no dice «no se pudo armar» y se vuelve a pedir solo', () => {
  assert.equal(faltaElInforme({ error: false, delFiltro: false, status: null }), 'armando')
  assert.equal(faltaElInforme({ error: true, delFiltro: true, status: 409 }), 'esperaElFiltro')
  assert.equal(faltaElInforme({ error: true, delFiltro: true, status: 400 }), 'noSePuedeConElFiltro')
  assert.equal(faltaElInforme({ error: true, delFiltro: false, status: 500 }), 'fallo')
  for (const t of [es, en, pt]) {
    for (const k of ['armando', 'esperaElFiltro', 'noSePuedeConElFiltro', 'fallo']) assert.ok(t(`clientesVip.herramientas.faltaElInforme.${k}`).length > 10)
    assert.ok(t('clientesVip.herramientas.reintentaSolo').includes('20'))
  }
  // El 409 del informe con filtro y el del perfil se vuelven a pedir; un 400 o un error de otra cosa, no.
  assert.equal(hayQueVolverAPedir({ status: 409, delFiltro: true }, false), true)
  assert.equal(hayQueVolverAPedir({ status: 400, delFiltro: true }, false), false)
  assert.equal(hayQueVolverAPedir({ status: 500, delFiltro: false }, false), false)
  assert.equal(hayQueVolverAPedir(null, true), true)
  assert.equal(hayQueVolverAPedir(null, false), false)
  assert.equal(ESPERA_DEL_PERFIL_MS, 20_000)
  // El texto ya no está fijo en las páginas: lo dice SinInforme (con el caso de ahora).
  for (const h of ['analisis', 'perfil', 'clientes', 'datos']) {
    const texto = readFileSync(join(process.cwd(), `app/(dashboard)/clientes-vip/${h}/page.tsx`), 'utf8')
    assert.ok(!texto.includes('que no se pudo armar') && !texto.includes('Armando el informe del mes'), h)
  }
})

prueba('el aviso de la etapa 2 va solo en el inicio (el Resumen), una vez; las demás lo dicen en su lugar', () => {
  // Ivan (28/12/2026): «deberían aparecer solo en el inicio». Con las herramientas separadas, el inicio es el Resumen:
  // el marco lo dibuja solo ahí (antes la prueba miraba una condición que ya no decidía nada).
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(marco.includes('{g && viendo && herramienta === "resumen" && <AvisoDeLaExplicacion v={v.exp} puedeRearmar={carga} />}'))
  assert.equal(marco.split('<AvisoDeLaExplicacion').length - 1, 1)
  assert.ok(!marco.includes('usaLaEtapa2') && !marco.includes('USAN_LA_EXPLICACION.has('))
  // Por eso el Resumen pide la etapa 2 al entrar (si no, el aviso no tendría de dónde salir).
  assert.ok(USAN_LA_EXPLICACION.has('resumen'))
  // Ninguna página lo repite: ¿Qué lo explica? dice en su lugar cuando todavía no está (EnCamino).
  const paginas = join(process.cwd(), 'app/(dashboard)/clientes-vip')
  for (const h of ['.', 'analisis', 'que-lo-explica', 'el-mes', 'que-hacer', 'oportunidades', 'perfil', 'clientes', 'acciones', 'datos']) {
    assert.ok(!readFileSync(join(paginas, h, 'page.tsx'), 'utf8').includes('<AvisoDeLaExplicacion'), h)
  }
  assert.ok(readFileSync(join(process.cwd(), 'components/clientes-vip/Explicacion.tsx'), 'utf8').includes('if (!inf) return <EnCamino v={v} titulo="Productos y subcategorías" />;'))
  // En Datos, el error de la etapa 2 está adentro del panel.
  const exp = readFileSync(join(process.cwd(), 'components/clientes-vip/Explicacion.tsx'), 'utf8')
  assert.ok(/export function CalidadEtapa2[\s\S]*\{v\.error && \(/.test(exp))
  // Irse de la herramienta antes de que conteste no tira la respuesta (antes se pedía dos veces al ir y volver).
  assert.ok(!exp.includes('if (!contesto && hecho.current === este) hecho.current = null;'))
  assert.ok(exp.includes('const vigente = () => hecho.current === este;'))
})

prueba('los textos nuevos de las herramientas están en es, en y pt (nada fijo en español en las páginas nuevas)', () => {
  const claves = [
    'encabezado.informe', 'encabezado.informeConHasta', 'encabezado.sinDatos', 'encabezado.mes', 'encabezado.elegirMes',
    'encabezado.ultimoMes', 'encabezado.cargar', 'encabezado.volverAlUltimo', 'encabezado.reintentar', 'sinPermiso',
    'sinPermisoAyuda', 'vacio.titulo', 'vacio.cargar', 'vacio.esperar', 'cargarTitulo', 'datos.calidad',
    'datos.cargasFrase', 'datos.ningunaCarga', 'datos.definiciones', 'datos.definicionesFrase', 'perfil.masDelPerfil',
    'clientes.abrirFicha', 'abrirMenu', 'irAlFiltro',
    // Las herramientas en el menú lateral (28/12/2026, segunda vuelta).
    'menu.analisis', 'menu.que-lo-explica', 'menu.que-hacer', 'menuLateral.mostrar', 'menuLateral.ocultar', 'datos.comoSeArmaron',
    'nombre.que-lo-explica', 'paraQue.que-lo-explica',
  ]
  for (const k of claves) {
    const textos = [es, en, pt].map((t) => t(`clientesVip.herramientas.${k}`))
    assert.equal(new Set(textos).size, 3, k)
  }
  const fijos: Record<string, string[]> = {
    'components/clientes-vip/MarcoVip.tsx': ['> Cargar archivo', 'Volver al último', 'para la gerencia', '>Mes<', 'No tenés permiso', 'Todavía no hay datos'],
    'app/(dashboard)/clientes-vip/datos/page.tsx': ['"Cargas"', 'quién y cuándo', 'cada cosa y cada regla', 'ningún archivo'],
    'app/(dashboard)/clientes-vip/perfil/page.tsx': ['Microsegmentos y tendencia', 'El estado de hoy de cada cliente'],
    'app/(dashboard)/clientes-vip/clientes/page.tsx': ['primeros; la lista completa', 'Clientes con más venta expuesta'],
    'app/(dashboard)/clientes-vip/page.tsx': ['"Todas las sucursales"', '"Clientes con más venta expuesta"', '"Calidad de los datos"', 'Lo demás, cerrado'],
  }
  for (const [a, textos] of Object.entries(fijos)) {
    const texto = readFileSync(join(process.cwd(), a), 'utf8')
    for (const x of textos) assert.ok(!texto.includes(x), `${a}: ${x}`)
  }
})

prueba('Perfil de clientes no repite: «Comparar» y el «Acá va» de edad y sexo una vez; sin los microsegmentos (pedido de Fidelidad)', () => {
  const pagina = readFileSync(join(process.cwd(), 'app/(dashboard)/clientes-vip/perfil/page.tsx'), 'utf8')
  // «Comparar con otro grupo» está en la fila del filtro, arriba; el «Acá va» de edad y sexo, en la tarjeta del Perfil.
  assert.ok(!pagina.includes('onComparar') && !pagina.includes('<AcaVa'))
  // Fidelidad (22/12/2026, punto 5): sin «Microsegmentos, tendencia, edad y sucursal principal».
  assert.ok(!pagina.includes('id="microsegmentos"') && !pagina.includes('<SucursalPrincipal') && !pagina.includes('<MicrosegmentosPorTipo'))
})

prueba('la lista abre la ficha desde un botón (teclado) y la hoja del filtro no repite su título', () => {
  const lista = readFileSync(join(process.cwd(), 'components/clientes-vip/ListaClientes.tsx'), 'utf8')
  assert.equal(lista.split('<NumeroDeCliente id={c.id_cliente} onAbrir={onAbrir} />').length - 1, 2)
  assert.ok(lista.includes('querySelector<HTMLButtonElement>("button[data-ficha]")?.focus({ preventScroll: true })'))
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(marco.includes('<FiltroGeneral id="filtro-general-hoja" sinCaja sinTitulo'))
  // Registrar: los botones al pie de la ventana, de 44 px en el celular.
  const reg = readFileSync(join(process.cwd(), 'components/clientes-vip/RegistrarAccion.tsx'), 'utf8')
  assert.ok(reg.includes('pie={pie}') && reg.includes('const BOTON = "min-h-[44px]'))
  // Comparar: sin cajas adentro de la ventana y «vs nov 25» sin cortes.
  const comp = readFileSync(join(process.cwd(), 'components/clientes-vip/CompararGrupos.tsx'), 'utf8')
  assert.ok(!comp.includes('${CAJA}') && comp.includes('<FiltroGeneral id="filtro-grupo-b" sinCaja'))
  assert.ok(comp.includes('.replace(/ /g, "\\u00a0")'))
})

prueba('cerrar la hoja del filtro después de cambiarlo no pide el informe con el filtro de antes', () => {
  // Prueba en la plataforma (22/12/2026): al volver el paso de la hoja, Next dibuja un instante la dirección de antes y
  // salían 8 pedidos de más (el informe, el perfil y la etapa 2 con el filtro viejo). Cada pedido sale un instante
  // después y, si en el mismo paso cambia otra vez, el del medio se corta.
  const leerArchivo = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
  const p = leerArchivo('components/clientes-vip/ProveedorVip.tsx')
  assert.ok(p.includes('const pedir = setTimeout(() => clientesVipApi.gestion('))
  assert.ok(p.includes('const pedir = setTimeout(() => clientesVipApi.perfil('))
  assert.equal(p.split('return () => { vigente = false; clearTimeout(pedir); };').length - 1, 2)
  // Y lo que ya llegó para ese mismo pedido (el filtro nuevo, pedido antes de cerrar la hoja) no se vuelve a pedir.
  assert.ok(p.includes('if (yaLlego.current.ok?.clave === pedido && yaLlego.current.fallo?.clave !== pedido) return;'))
  // (Salvo que el servidor diga que el sexo y la edad recién cargados se están rearmando: ahí se vuelve a mirar.)
  assert.ok(p.includes('if (llego?.pedido === pedido && !llego.error && !personaRearmandose(llego.datos)) return;'))
  const exp = leerArchivo('components/clientes-vip/Explicacion.tsx')
  assert.ok(exp.includes('const pedir = setTimeout(() => {') && exp.includes('clearTimeout(pedir);'))
  assert.ok(exp.includes('if (hecho.current === este) hecho.current = anterior;'))
  const lista = leerArchivo('components/clientes-vip/ListaClientes.tsx')
  assert.ok(lista.includes('const pedir = setTimeout(() => clientesVipApi.clientes(') && lista.includes('clearTimeout(pedir)'))
  // Y la dirección de la hoja (con el filtro nuevo) se guarda mientras su paso está arriba: cuando llega el «atrás»,
  // Next ya dibujó la de antes.
  assert.ok(p.includes('if (ventanasDelHistorial(window.history.state).length) urlDeLaVentana.current = x.url;'))
})

prueba('la barra de la notebook: si no entran todas, las primeras con «Más» al final, y la de ahora siempre a la vista', () => {
  // Lo que midió la revisión a 768 px: las pestañas ocupan 595 px y la fila mide entre 447 y 583.
  const anchos = [96, 92, 104, 93, 77, 85, 72]
  const total = anchos.reduce((a, b) => a + b, 0) + 4 * 6
  assert.equal(total, 643)
  // Entran todas: todas, sin «Más».
  assert.deepEqual(pestanasQueEntran(anchos, 643, 70, 4, 0), { visibles: [0, 1, 2, 3, 4, 5, 6], enMas: 0 })
  // A 583: las primeras que entran con «Más» (70 px) al lado.
  const a583 = pestanasQueEntran(anchos, 583, 70, 4, 0)
  assert.deepEqual(a583, { visibles: [0, 1, 2, 3, 4], enMas: 2 })
  // Lo que se ve nunca pasa del ancho.
  const mide = (v: number[]) => v.reduce((a, i) => a + anchos[i], 0) + 70 + 4 * v.length
  assert.ok(mide(a583.visibles) <= 583)
  // Con el filtro (447): menos pestañas; si la de ahora (Datos, la 6) quedaba en «Más», toma el lugar de la última.
  assert.deepEqual(pestanasQueEntran(anchos, 447, 70, 4, 0), { visibles: [0, 1, 2], enMas: 4 })
  assert.deepEqual(pestanasQueEntran(anchos, 447, 70, 4, 6), { visibles: [0, 1, 6], enMas: 4 })
  // Muy angosto: la de ahora sola y el resto en «Más».
  assert.deepEqual(pestanasQueEntran(anchos, 120, 70, 4, 4), { visibles: [4], enMas: 6 })
  // Dieciséis herramientas (las de las etapas 5 y 6) a 1366: no entran todas y tampoco se corta ninguna.
  const dieciseis = new Array(16).fill(90)
  const r = pestanasQueEntran(dieciseis, 1000, 70, 4, 12)
  assert.ok(r.enMas > 0 && r.visibles.includes(12) && r.visibles.length + r.enMas === 16)
  assert.ok(r.visibles.length * 90 + 70 + 4 * r.visibles.length <= 1000)
  // Desde el 28/12/2026 la lista de herramientas está en el menú lateral (en el celular, una fila que se corre de
  // costado): pestanasQueEntran queda probada, sin uso en la barra.
  const marco = readFileSync(join(process.cwd(), 'components/clientes-vip/MarcoVip.tsx'), 'utf8')
  assert.ok(!marco.includes('pestanasQueEntran(') && marco.includes('HERRAMIENTAS_DEL_MENU.map'))
})

console.log(`herramientas: ${pasaron} pruebas OK`)
