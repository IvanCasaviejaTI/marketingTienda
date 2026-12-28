/**
 * Pruebas de los formularios con contraseña (H-141, 04/12/2026): si la página
 * no terminó de cargar y alguien toca «Ingresar», el navegador manda el
 * formulario solo. Sin `method="post"` lo manda por GET y deja el mail y la
 * contraseña en la barra de direcciones (y en el historial). Se lee el código
 * de las pantallas, como lib/admin/permisos.test.ts lee el del servidor.
 *
 *     npm run test:formularios
 */
import * as fs from 'fs'
import * as path from 'path'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}

// La carpeta frontend/, se corra desde ahí o desde la raíz del repo.
const raiz = [process.cwd(), path.resolve(process.cwd(), 'frontend')]
  .find(c => fs.existsSync(path.join(c, 'app')) && fs.existsSync(path.join(c, 'components')))
if (!raiz) throw new Error('No encontré frontend/app ni frontend/components')

function tsxDe(carpeta: string): string[] {
  const salida: string[] = []
  for (const e of fs.readdirSync(carpeta, { withFileTypes: true })) {
    const ruta = path.join(carpeta, e.name)
    if (e.isDirectory()) salida.push(...tsxDe(ruta))
    else if (e.name.endsWith('.tsx')) salida.push(ruta)
  }
  return salida
}

// Una etiqueta de apertura completa (`<form ...>`, `<button ...>`), aunque
// ocupe varias líneas y tenga flechas `=>` adentro de las llaves.
interface Etiqueta { texto: string; linea: number }
function etiquetas(codigo: string, nombre: string): Etiqueta[] {
  const salida: Etiqueta[] = []
  const busca = new RegExp(`<${nombre}(?=[\\s>])`, 'g')
  for (const m of codigo.matchAll(busca)) {
    const desde = m.index ?? 0
    let llaves = 0
    let i = desde
    for (; i < codigo.length; i++) {
      const c = codigo[i]
      if (c === '{') llaves++
      else if (c === '}') llaves--
      else if (c === '>' && llaves === 0) break
    }
    salida.push({ texto: codigo.slice(desde, i + 1), linea: codigo.slice(0, desde).split('\n').length })
  }
  return salida
}

const tieneClave = /type=(?:"password"|\{[^}]*"password"[^}]*\})|autoComplete="(?:current|new)-password"/
const archivos = [...tsxDe(path.join(raiz, 'app')), ...tsxDe(path.join(raiz, 'components'))]
const conClave = archivos.filter(a => tieneClave.test(fs.readFileSync(a, 'utf8')))
// En Windows path.relative separa con «\»: se normaliza a «/» para comparar con las rutas fijas.
const relativo = (a: string) => path.relative(raiz, a).split(path.sep).join('/')

console.log('Se encontraron los formularios con contraseña')
for (const esperado of [
  'app/(auth)/login/page.tsx', 'app/(auth)/reset-password/page.tsx',
  'components/ChangePasswordForm.tsx', 'app/(dashboard)/settings/page.tsx',
]) {
  ok(esperado, conClave.map(relativo).includes(esperado))
}

console.log('Todo formulario con contraseña va por POST (nunca a la barra de direcciones)')
for (const archivo of conClave) {
  for (const f of etiquetas(fs.readFileSync(archivo, 'utf8'), 'form')) {
    const donde = `${relativo(archivo)}:${f.linea}`
    ok(`${donde} lleva method="post"`, /\smethod="post"/.test(f.texto), f.texto.split('\n')[0])
    ok(`${donde} no usa method="get"`, !/\smethod=["'{]?\s*["']?get/i.test(f.texto))
  }
}

// La página de entrar a recuperar la clave y la de poner una nueva: el botón
// espera a que la página cargue, así el envío lo hace siempre la página.
console.log('En las páginas de entrar, el botón espera a que la página termine de cargar')
for (const pagina of ['app/(auth)/login/page.tsx', 'app/(auth)/forgot-password/page.tsx', 'app/(auth)/reset-password/page.tsx']) {
  const codigo = fs.readFileSync(path.join(raiz, pagina), 'utf8')
  ok(`${pagina}: «listo» sale de usePaginaLista()`, /const listo = usePaginaLista\(\)/.test(codigo))
  const forms = etiquetas(codigo, 'form')
  ok(`${pagina}: tiene su formulario con method="post"`, forms.length > 0 && forms.every(f => /\smethod="post"/.test(f.texto)))
  const enviar = etiquetas(codigo, 'button').filter(b => /type="submit"/.test(b.texto))
  ok(`${pagina}: tiene botón para enviar`, enviar.length > 0)
  for (const b of enviar) {
    ok(`${pagina}:${b.linea} el botón depende de !listo`, /disabled=\{[^}]*!listo/.test(b.texto), b.texto.split('\n')[0])
  }
}

// La entrada ayuda a quien no puede entrar (H-173, H-174 y H-014, 18/12/2026):
// la pantalla habla de lo que la gente hace acá y el link vencido dice qué hacer.
console.log('La entrada habla de lo que se hace acá y ayuda a quien no puede entrar')
const login = fs.readFileSync(path.join(raiz, 'app/(auth)/login/page.tsx'), 'utf8')
ok('login: sin «Marketing Intelligence»', !/Marketing Intelligence/i.test(login))
const linkOlvido = etiquetas(login, 'Link').find(l => /href="\/forgot-password"/.test(l.texto))
ok('login: el «¿Olvidaste…?» se lee (text-sm, subrayado, no gris)',
  !!linkOlvido && /\btext-sm\b/.test(linkOlvido.texto) && /\bunderline\b/.test(linkOlvido.texto) && !/text-slate-400/.test(linkOlvido.texto),
  linkOlvido?.texto.split('\n')[0])
for (const idioma of ['es', 'en', 'pt']) {
  const textos = fs.readFileSync(path.join(raiz, `lib/locales/${idioma}.json`), 'utf8')
  ok(`${idioma}.json: sin «Analytics multiplataforma»`, !/Analytics multiplataforma|Cross-platform analytics/i.test(textos))
  const json = JSON.parse(textos)
  for (const clave of ['expiredTitle', 'expiredText', 'askAnother']) {
    ok(`${idioma}.json: resetPassword.${clave}`, typeof json.resetPassword?.[clave] === 'string' && json.resetPassword[clave].length > 0)
  }
}
const reset = fs.readFileSync(path.join(raiz, 'app/(auth)/reset-password/page.tsx'), 'utf8')
const pedirOtro = etiquetas(reset, 'Link').filter(l => /href="\/forgot-password"/.test(l.texto))
ok('reset-password: «Pedir otro link» (askAnother) lleva a /forgot-password',
  pedirOtro.length > 0 && reset.includes('t("resetPassword.askAnother")') &&
  /href="\/forgot-password"[^>]*>\s*\{t\("resetPassword\.askAnother"\)\}/.test(reset))
ok('reset-password: solo el 400 lleva a «vencido»', /estado === 400\)\s*\{\s*setVencido\(true\)/.test(reset))

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
