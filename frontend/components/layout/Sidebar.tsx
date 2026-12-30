"use client";
import { Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  LayoutDashboard, Megaphone, Brain, Settings, LogOut,
  ChevronRight, Presentation, Globe, ShieldCheck, HelpCircle, X, Tag,
  Sun, Moon, ClipboardList, Star, Activity, Check,
  FileSpreadsheet, BookOpen, Receipt, Landmark, ScanSearch, CalendarDays,
  ListChecks, Wrench, ChevronDown, ArrowLeftRight, MessageCircle, Camera, Layers, PanelLeftClose, PanelLeftOpen, Crown,
  Building2, PackageSearch, Binoculars, Inbox, Lightbulb,
} from "lucide-react";
import { clsx } from "clsx";
import { ES, GB, BR } from "country-flag-icons/react/3x2";
import Margarita from "@/components/layout/Margarita";
import { authApi, watchlistApi } from "@/lib/api";
import { useTranslation } from "react-i18next";
import { LANGUAGES, setLanguage, type LangCode } from "@/lib/i18n";
import { useTheme } from "@/hooks/useTheme";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import { veTusPedidos } from "@/lib/acceso";
import { tieneMiniFer } from "@/lib/miniFer";
import { esExterno } from "@/lib/externos";
import { veCalendario } from "@/lib/alcance";
import { MARCA, MARCA_BAJADA, competenciaArriba, inicioDe, mundoEfectivo, mundosDe, rutaEnMundo, useMundoElegido } from "@/lib/mundos";
import { useCalendario } from "@/lib/calendario/store";
import { useAvisos } from "@/store/avisos";
import { useVistaEntregas } from "@/store/entregas";
import { useMenuLateral, useSubmenuVip } from "@/store/menuLateral";
import { useLocalesDelMundo, usePendientesDeFotos } from "@/lib/colocacion/store";
import { borrarTodosLosBorradores } from "@/components/calendario/entregas/borradores";
import { RAIZ as RAIZ_VIP, enClientesVip, hijosDelMenu } from "@/lib/clientes-vip/herramientas";

/** Al cerrar sesión, lo de esta persona no queda en el navegador: la copia del
 *  calendario (con sus tareas), el mundo que eligió y lo que dejó a medio
 *  cargar para entregar. Antes quien entraba después en la misma computadora
 *  veía "el último que usaste" de otro. */
function olvidarDatosDelNavegador() {
  try {
    void useCalendario.persist.clearStorage();
    void useMundoElegido.persist.clearStorage();
  } catch {
    // Sin acceso al almacenamiento no hay nada guardado que borrar.
  }
  borrarTodosLosBorradores();
}

// Los flags de country-flag-icons devuelven emoji de bandera regional, que
// Windows no renderiza como imagen (muestra el codigo de pais en texto) —
// estos SVG se ven iguales en todos los sistemas operativos.
const FLAG_ICONS: Record<string, typeof ES> = { ES, GB, BR };

interface SidebarProps {
  isOpen?: boolean;
  onClose?: () => void;
}

/** El ítem «Clientes VIP» con su submenú (Ivan, 28/12/2026: «quiero que el listado de herramientas esté acá, o sea
 *  como sub menú del menú vips»). Sus hijos son las herramientas que se ven (lib/clientes-vip/herramientas.ts,
 *  HERRAMIENTAS_DEL_MENU: la lista no se escribe acá), con sangría, letra más chica y la de ahora marcada.
 *  - Adentro de Clientes VIP arranca desplegado; afuera, cerrado (y «Clientes VIP» lleva al Resumen). La flechita lo
 *    abre o lo cierra (gira); lo elegido vale hasta que se entra o se sale de Clientes VIP.
 *  - Adentro, los links conservan la búsqueda de ahora: el mes y el filtro viajan de una herramienta a otra.
 *  - Con el menú oculto (la franja) no se ve, como el resto; en el celular va en el cajón, con renglones de 44 px.
 *  - Le dice al marco de Clientes VIP si está desplegado (useSubmenuVip): cerrado con la flechita, o sin dibujar
 *    («Herramientas» plegado), el marco pone su fila de herramientas para que siempre quede una lista en la pantalla.
 *  `conBusqueda`: con la búsqueda de la dirección (useSearchParams, adentro de Suspense); sin ella, lo que se ve
 *  mientras tanto. Los permisos y el mundo los decide la lista del menú: esto solo se dibuja si el ítem está. */
function ClientesVipEnElMenu({ label, icon: Icon, pathname, busqueda, onNavegar }: {
  label: string; icon: typeof Crown; pathname: string; busqueda: string; onNavegar: () => void
}) {
  const { t } = useTranslation();
  const adentro = enClientesVip(pathname);
  const [elegido, setElegido] = useState<{ adentro: boolean; abierto: boolean } | null>(null);
  const abierto = elegido && elegido.adentro === adentro ? elegido.abierto : adentro;
  const hijos = hijosDelMenu(pathname, busqueda);
  // Antes de pintar (no después): así la fila del marco no aparece un instante y se va.
  const decir = useSubmenuVip((s) => s.decir);
  useLayoutEffect(() => {
    decir(abierto);
    return () => decir(false);
  }, [abierto, decir]);
  // Al entrar a una herramienta, su renglón del submenú se trae a la vista dentro del menú (28/12/2026: quedaba debajo
  // del borde de abajo, tapado por la flecha «hay más»). `nearest`: si ya se ve, no se mueve nada.
  const elDeAhora = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (abierto && adentro) elDeAhora.current?.scrollIntoView({ block: "nearest" });
  }, [pathname, abierto, adentro]);
  return (
    <>
      <div className="flex items-center gap-0.5">
        <Link href={hijos[0].href} onClick={onNavegar}
          aria-current={adentro && !abierto ? "page" : undefined}
          className={clsx(
            "group flex min-w-0 flex-1 items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-150",
            adentro && !abierto
              ? "bg-brand-50 text-brand-700 dark:bg-brand-600 dark:text-white"
              : adentro
                ? "text-brand-700 hover:bg-slate-100 dark:text-white dark:hover:bg-white/5"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-200"
          )}>
          <Icon size={16} className={adentro ? "text-brand-600 dark:text-white" : "text-slate-500 group-hover:text-slate-600 dark:text-slate-400 dark:group-hover:text-slate-300"} />
          <span className="flex-1 truncate">{label}</span>
        </Link>
        <button type="button" onClick={() => setElegido({ adentro, abierto: !abierto })}
          aria-expanded={abierto} aria-controls="menu-clientes-vip"
          aria-label={t(abierto ? "clientesVip.herramientas.menuLateral.ocultar" : "clientesVip.herramientas.menuLateral.mostrar")}
          title={t(abierto ? "clientesVip.herramientas.menuLateral.ocultar" : "clientesVip.herramientas.menuLateral.mostrar")}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-100 md:h-9 md:w-9">
          <ChevronRight size={14} aria-hidden className={clsx("transition-transform duration-200 motion-reduce:transition-none", abierto && "rotate-90")} />
        </button>
      </div>
      {abierto && (
        <ul id="menu-clientes-vip" aria-label={t("clientesVip.herramientas.navegacion")}
            className="ml-[1.2rem] mt-0.5 space-y-0.5 border-l border-slate-200 pl-2 animate-fade-in dark:border-white/10">
          {hijos.map(({ h, href, actual }) => (
            <li key={h} ref={actual ? elDeAhora : undefined} className="scroll-my-12">
              <Link href={href} onClick={onNavegar} aria-current={actual ? "page" : undefined}
                className={clsx(
                  "flex min-h-[44px] items-center rounded-lg px-3 text-[13px] transition-colors duration-150 md:min-h-[32px]",
                  actual
                    ? "bg-brand-50 font-semibold text-brand-700 dark:bg-brand-600 dark:text-white"
                    : "font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-200"
                )}>
                <span className="truncate">{t(`clientesVip.herramientas.menu.${h}`)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** «Clientes VIP» con la búsqueda de la dirección (el mes y el filtro de ahora). */
function ClientesVipConBusqueda(p: { label: string; icon: typeof Crown; pathname: string; onNavegar: () => void }) {
  const busqueda = useSearchParams().toString();
  return <ClientesVipEnElMenu {...p} busqueda={busqueda} />;
}

/** Botón chico del pie del menú: idioma, tema, salir. Solo ícono, con nombre. */
const BOTON_PIE =
  "flex h-11 flex-1 items-center justify-center gap-1.5 rounded-xl text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 active:scale-95 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-100 md:h-10";

export default function Sidebar({ isOpen = false, onClose }: SidebarProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { t, i18n } = useTranslation();
  const { user: currentUser } = useCurrentUser();
  const [showLangMenu, setShowLangMenu] = useState(false);
  // En pantallas grandes se puede ocultar (17/11/2026); lo vuelve a mostrar
  // el botón de la franja que queda en su lugar (ver el layout del dashboard).
  const menuOculto = useMenuLateral((s) => s.oculto);
  const ocultarMenu = useMenuLateral((s) => s.ocultar);
  const mostrarMenu = useMenuLateral((s) => s.mostrar);
  // Se desliza (17/11/2026: "que deslice despacio, ahí es como que oculta y
  // muestra de una"): el ancho va de 256 a 48 px y el contenido se desvanece.
  // Mientras se achica, y hasta que termina de abrirse, recorta lo que
  // sobresale; abierto no recorta, porque la lista de avisos se abre por
  // encima de la página y es más ancha que el menú.
  const [recortar, setRecortar] = useState(menuOculto);
  // Ocultar es solo de pantallas grandes: en una ventana angosta el menú es
  // la hoja de siempre y su contenido se tiene que poder usar aunque haya
  // quedado "oculto" de antes.
  const [esAncha, setEsAncha] = useState(() => window.matchMedia("(min-width: 768px)").matches);
  useEffect(() => {
    const consulta = window.matchMedia("(min-width: 768px)");
    const alCambiar = () => setEsAncha(consulta.matches);
    consulta.addEventListener("change", alCambiar);
    return () => consulta.removeEventListener("change", alCambiar);
  }, []);
  // Oculto, el contenido no se recorre con el teclado ni lo lee un lector de
  // pantalla. `inert` va a mano: React 18 no conoce el atributo y lo tiraba.
  const contenidoRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = contenidoRef.current;
    if (!el) return;
    if (menuOculto && esAncha) el.setAttribute("inert", "");
    else el.removeAttribute("inert");
  }, [menuOculto, esAncha]);
  function ocultarDeslizando() {
    setRecortar(true);
    ocultarMenu();
  }
  // El número vive en un lugar compartido: lo muestran la campanita (arriba a
  // la derecha, ver Campanita.tsx) y la barra de abajo del teléfono.
  const setNotifCount = useAvisos((s) => s.setNoLeidos);
  const langWrapRef = useRef<HTMLDivElement>(null);

  const hasPerm = (p: string) => hasPermission(currentUser, p);

  // El núcleo de la plataforma es el calendario y las tareas (pedido de Ivan,
  // 12/11/2026: "nuestro core va a ser la calendarización", y todo lo demás
  // "van a pasar a ser herramientas secundarias"). Por eso el menú tiene dos
  // partes: arriba el núcleo, siempre a la vista, y abajo las herramientas,
  // que se pliegan.
  //
  // perm: undefined = visible para cualquier usuario logueado. Cada valor
  // corresponde 1:1 a un permiso realmente exigido por el backend (ver
  // require_permission en las rutas) — si no lo tiene, ni se muestra el link.
  //
  // Las fotos de colocación también van arriba: para un local es lo que le
  // piden ("Fotos para subir", con cuántas le faltan); para quien edita el
  // calendario, el resumen de todas ("Colocación"), solo en un mundo que
  // tiene locales con usuario.
  const elegido = useMundoElegido((st) => st.elegido);
  const mundo = mundoEfectivo(currentUser, elegido);
  const variosMundos = mundosDe(currentUser).length > 1;
  const esLocal = (currentUser?.assigned_locales?.length ?? 0) > 0;
  const puedeEditar = hasPerm("calendario.edit");
  const fotosPendientes = usePendientesDeFotos((s) => s.pendientes) ?? 0;
  const localesDelMundo = useLocalesDelMundo((s) => (mundo ? s.porMundo[mundo.clave] : undefined));
  // Una cuenta externa (la agencia, lib/externos.ts) tiene un menú chiquito
  // (16/11/2026): su tablero y, si un admin le habilitó el calendario (su
  // alcance, lib/alcance.ts), el calendario. Nada de las herramientas
  // internas: el servidor igual se las niega.
  const externo = esExterno(currentUser);
  const conCalendario = veCalendario(currentUser);
  // En el mundo Redexpres la Planilla de pedidos es el trabajo de todos los
  // días del equipo: va arriba, con el calendario, y sale de Herramientas
  // para no estar dos veces (H-021). En los otros mundos queda donde estaba.
  const planillaArriba = !externo && mundo?.clave === "redexpres" && hasPerm("redexpres.view");
  // Mi competencia es la página de cada comercial: para él va arriba, con el
  // calendario, y sale de Herramientas (H-159, como la Planilla). Para el resto
  // (un admin con el permiso) queda en Herramientas, en «Comercial».
  const competenciaEnNucleo = competenciaArriba(currentUser) && (!mundo || rutaEnMundo("/mi-competencia", mundo.clave));
  const nucleo: { href: string; label: string; icon: typeof CalendarDays; perm?: string; numero?: number }[] = externo ? [
    { href: "/entregas", label: t("sidebar.miTablero", "Mi tablero"), icon: Layers, perm: "tablero.view" },
    ...(conCalendario ? [{ href: "/calendario", label: t("sidebar.calendario"), icon: CalendarDays, perm: "calendario.view" }] : []),
    // La guía de uso, con lo suyo (25/11/2026: la manda el servidor recortada).
    { href: "/ayuda", label: t("sidebar.guiaUso"), icon: HelpCircle },
  ].filter((item) => !item.perm || hasPerm(item.perm)) : [
    ...(esLocal ? [{ href: "/fotos", label: t("sidebar.fotosParaSubir", "Fotos para subir"), icon: Camera, numero: fotosPendientes }] : []),
    // Quien no ve el calendario (su alcance es "No lo ve") no lo tiene en el
    // menú. Sus tareas sí, siempre: lo que le asignan le tiene que llegar.
    ...(conCalendario ? [{ href: "/calendario", label: t("sidebar.calendario"), icon: CalendarDays, perm: "calendario.view" }] : []),
    { href: "/mis-tareas", label: t("sidebar.misTareas", "Mis tareas"), icon: ListChecks, perm: "tareas.view" },
    // Las piezas con la agencia, como un tablero de Trello (16/11/2026).
    { href: "/entregas", label: t("sidebar.tablero", "Tablero"), icon: Layers, perm: "tablero.view" },
    // Colocación muestra el nombre y las fechas de las acciones: es calendario.
    ...(conCalendario && (localesDelMundo?.length ?? 0) > 0
      ? [{ href: "/colocacion", label: t("sidebar.colocacion", "Colocación"), icon: Camera, perm: "colocacion.view" }]
      : []),
    ...(planillaArriba
      ? [{ href: "/redexpres/planilla", label: t("sidebar.planillaPedidos"), icon: ClipboardList, perm: "redexpres.view" }]
      : []),
    ...(competenciaEnNucleo
      ? [{ href: "/mi-competencia", label: t("sidebar.miCompetencia", "Mi competencia"), icon: Binoculars }]
      : []),
  ].filter((item) => !item.perm || hasPerm(item.perm));
  // Las herramientas se pliegan solo para quien tiene algo del núcleo (el
  // calendario, Mis tareas o el tablero). Un local (con "Fotos para subir"
  // arriba) las sigue viendo abiertas, como siempre: ahí está "Mi pedido".
  const plegable = hasPerm("calendario.view") || hasPerm("tareas.view") || hasPerm("tablero.view");

  // El orden de esta lista ES el orden de las herramientas (cada sección sale
  // donde aparece su primer link). Lo fijó Ivan el 23/09/2026: cenefas,
  // validación de RRSS, medios, redexpres, facturación y después el resto.
  const herramientasAll = [
    { href: "/materiales/cenefas",      label: t("sidebar.cenefas"),   icon: Presentation,    section: t("sidebar.materiales"),     perm: "cenefas.view" },
    { href: "/materiales/convertidor",  label: t("sidebar.convertidor"), icon: FileSpreadsheet, section: t("sidebar.materiales"),   perm: "cenefas.convertidor.view" },
    { href: "/materiales/diccionario",  label: t("sidebar.diccionario"), icon: BookOpen,      section: t("sidebar.materiales"),     perm: "cenefas.diccionario" },
    { href: "/redes-sociales/validacion", label: t("sidebar.validacionRrss"), icon: ScanSearch, section: t("sidebar.redesSociales"), perm: "rrss.view" },
    { href: "/dashboard",               label: t("common.dashboard"),  icon: LayoutDashboard, section: t("sidebar.medios"),         perm: "analytics.view" },
    { href: "/canales",                 label: t("sidebar.analyticsGa4"), icon: Activity,     section: t("sidebar.medios"),         perm: "analytics.ga4.view" },
    { href: "/campaigns",               label: t("common.campaigns"),  icon: Megaphone,       section: t("sidebar.medios"),         perm: "analytics.campanas.view" },
    { href: "/analytics",               label: t("common.aiAnalysis"), icon: Brain,           section: t("sidebar.medios"),         perm: "ai.triada" },
    { href: "/settings",                label: t("common.connections"),icon: Settings,        section: t("sidebar.medios"),         perm: "connections.view" },
    // Loyalty (Ivan, 26/11/2026: «una subherramienta, así como lo es materiales
    // o redes sociales»). Datos confidenciales: solo con el permiso propio, que
    // no trae ningún rol (0091).
    { href: "/clientes-vip",            label: t("sidebar.clientesVip", "Clientes VIP"), icon: Crown, section: t("sidebar.loyalty", "LOYALTY"), perm: "clientes_vip.view" },
    ...(!planillaArriba
      ? [{ href: "/redexpres/planilla", label: t("sidebar.planillaPedidos"), icon: ClipboardList, section: t("sidebar.redexpres"), perm: "redexpres.view" }]
      : []),
    // Sin perm: el acceso no es por permiso sino por tener una sucursal
    // asignada (LocalAsignacion) — por eso se filtra acá, no vía hasPerm().
    // Los superadmins también entran (ven un selector de sucursal en la página).
    ...((currentUser?.assigned_locales?.length ?? 0) > 0 || currentUser?.is_superuser
      ? [{ href: "/redexpres/mi-pedido", label: t("sidebar.miPedido"), icon: ClipboardList, section: t("sidebar.redexpres") }]
      : []),
    { href: "/facturacion",             label: t("sidebar.facturacionDashboard"), icon: Receipt, section: t("sidebar.facturacion"), perm: "facturacion.view" },
    { href: "/facturacion/cuentas",     label: t("sidebar.facturacionCuentas"), icon: Landmark, section: t("sidebar.facturacion"),  perm: "facturacion.manage" },
    // Mi competencia (15/12/2026): la página de cada comercial.
    ...(!competenciaEnNucleo
      ? [{ href: "/mi-competencia",     label: t("sidebar.miCompetencia", "Mi competencia"), icon: Binoculars, section: t("sidebar.comercial"), perm: "mi_competencia.view" }]
      : []),
    { href: "/precios",                 label: t("sidebar.buscarPrecios"), icon: Tag,          section: t("sidebar.comercial"),     perm: "precios.search" },
    { href: "/precios/listas",          label: t("sidebar.listasMonitoreo"), icon: Star,       section: t("sidebar.comercial"),     perm: "precios.listas" },
    // Ivan (03/12/2026): el catálogo del e-commerce con precio y foto, para pricing.
    { href: "/precios/tienda-inglesa",  label: t("sidebar.productosTi", "Productos Tienda Inglesa"), icon: PackageSearch, section: t("sidebar.comercial"), perm: "precios.productos_ti" },
    { href: "/packaging/pedido",         label: t("sidebar.packagingPedido", "Pedido"), icon: PackageSearch, section: t("sidebar.packaging", "PACKAGING"), perm: "packaging.pedido.view" },
    { href: "/packaging/tablero",        label: t("sidebar.packagingTablero", "Tablero"), icon: Layers, section: t("sidebar.packaging", "PACKAGING"), perm: "packaging.tablero.view" },
    // La oficina del Escuadrón Lechuza (14/12/2026; antes, Clara): en
    // Herramientas, como Don Tino. Está en todos los mundos.
    { href: "/escuadron",               label: t("sidebar.oficina", "La oficina"), icon: Building2, section: t("sidebar.escuadron", "ESCUADRÓN LECHUZA"), perm: "escuadron.oficina" },
    // Quien le pide cambios sin entrar a la oficina (el permiso solo, o un admin; 21/12/2026): ahí ve y aprueba sus
    // pedidos (lib/acceso.ts, veTusPedidos).
    ...(veTusPedidos(currentUser)
      ? [{ href: "/escuadron", label: t("sidebar.tusPedidos", "Tus pedidos"), icon: Inbox, section: t("sidebar.escuadron", "ESCUADRÓN LECHUZA") }]
      : []),
    // Quien tiene Mini Fer (30/12/2026) la tiene donde los demás tienen a Don Tino: su página, solo el chat.
    ...(tieneMiniFer(currentUser)
      ? [{ href: "/mini-fer", label: "Mini Fer, tu asistente", icon: MessageCircle, section: t("sidebar.guia") }]
      : [{ href: "/home", label: t("sidebar.asistente", "Don Tino, el asistente"), icon: MessageCircle, section: t("sidebar.guia"), perm: "ai.don_tino" }]),
    { href: "/ayuda",                   label: t("sidebar.guiaUso"),   icon: HelpCircle,      section: t("sidebar.guia") },
  ];

  // El mundo va primero (se calcula arriba): decide qué herramientas existen.
  // Después el permiso decide cuáles de esas puede usar la persona.
  const nav = externo ? [] : herramientasAll.filter((item) =>
    (!item.perm || hasPerm(item.perm)) && (!mundo || rutaEnMundo(item.href, mundo.clave)));

  // Las herramientas arrancan plegadas, salvo que se esté parado en una. Lo
  // que la persona elija se recuerda en este navegador.
  const enHerramienta = nav.some((n) => pathname === n.href || pathname.startsWith(n.href + "/"));
  const [herramientasAbiertas, setHerramientasAbiertas] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    const guardado = localStorage.getItem("core-tienda-herramientas");
    return guardado === null ? !plegable : guardado === "1";
  });
  // Parado en una herramienta arrancan abiertas (se ve dónde se está), pero
  // el botón igual las cierra (Ivan, 24/11/2026: "el botón Herramientas no
  // cierra, presionarlo no sirve de nada"; antes quedaban abiertas a la
  // fuerza). Cerrarlas vale para esa página: en otra herramienta vuelven a
  // arrancar abiertas.
  const [cerradasEn, setCerradasEn] = useState<string | null>(null);
  const verHerramientas = !plegable || (enHerramienta ? cerradasEn !== pathname : herramientasAbiertas);
  // Si «Clientes VIP» no está dibujado en el menú (no está en la lista, o «Herramientas» quedó plegado), su submenú no
  // se ve: el marco de Clientes VIP pone su fila de herramientas. Cuando está dibujado lo dice él (ClientesVipEnElMenu).
  // Mientras no se sabe quién entró el menú está vacío y no se dice nada: la fila no aparece un instante y se va.
  const vipEnElMenu = verHerramientas && nav.some((n) => n.href === RAIZ_VIP);
  const hayUsuario = !!currentUser;
  const decirSubmenuVip = useSubmenuVip((s) => s.decir);
  useLayoutEffect(() => {
    if (hayUsuario && !vipEnElMenu) decirSubmenuVip(false);
  }, [hayUsuario, vipEnElMenu, decirSubmenuVip]);
  function alternarHerramientas() {
    const abiertas = !verHerramientas;
    if (enHerramienta) setCerradasEn(abiertas ? null : pathname);
    setHerramientasAbiertas(abiertas);
    localStorage.setItem("core-tienda-herramientas", abiertas ? "1" : "0");
  }


  // Administración va fija abajo del menú, arriba del perfil (H-126): metida
  // al final de Herramientas, en una notebook quedaba debajo del borde y
  // nadie la encontraba. No está en `herramientasAll` para no estar dos veces.
  // El servidor igual exige `platform.admin` en todo lo de /admin.
  const verAdministracion = !externo && hasPerm("platform.admin");
  const enAdministracion = pathname === "/admin" || pathname.startsWith("/admin/");
  // Las sugerencias (0137, H-082): para todos, también la agencia y el local. Van fijas abajo, como
  // Administración: no son una herramienta más ni dependen del mundo.
  const enSugerencias = pathname === "/sugerencias" || pathname.startsWith("/sugerencias/");

  // Si el menú no entra en la pantalla, abajo aparece un degradé con una
  // flecha (H-126): antes no había ninguna señal de que seguía. Se recalcula
  // al desplazar, al cambiar el alto (abrir Herramientas, achicar la ventana)
  // y cuando cambia la lista.
  const navRef = useRef<HTMLElement>(null);
  const [haySiguiente, setHaySiguiente] = useState(false);
  const medirMenu = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    setHaySiguiente(el.scrollHeight - el.scrollTop - el.clientHeight > 4);
  }, []);
  useEffect(() => {
    const el = navRef.current;
    if (!el) return;
    medirMenu();
    el.addEventListener("scroll", medirMenu, { passive: true });
    if (typeof ResizeObserver === "undefined") return () => el.removeEventListener("scroll", medirMenu);
    // El nav y lo de adentro: el alto del contenido cambia sin que cambie el
    // del nav (por ejemplo, al abrir Herramientas).
    const observador = new ResizeObserver(medirMenu);
    observador.observe(el);
    Array.from(el.children).forEach((hijo) => observador.observe(hijo));
    return () => {
      el.removeEventListener("scroll", medirMenu);
      observador.disconnect();
    };
  }, [medirMenu, verHerramientas, nav.length, nucleo.length]);
  function verMasDelMenu() {
    const el = navRef.current;
    if (!el) return;
    const sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollBy({ top: el.clientHeight * 0.8, behavior: sinMovimiento ? "auto" : "smooth" });
  }
  // Dónde estás tiene que verse (H-026): en una notebook de 768 px de alto, «Conexiones» o «Campañas» quedaban
  // marcadas más abajo del borde, tapadas por la flecha de «hay más». Al entrar a una pantalla (o al abrir
  // Herramientas, o el cajón en el celular) el menú baja hasta la opción marcada; `nearest`: si ya se ve, no se
  // mueve, y el `scroll-my-12` de cada opción la deja por encima de la flecha. Solo con el menú a la vista.
  useEffect(() => {
    if (esAncha ? menuOculto : !isOpen) return;
    navRef.current?.querySelector<HTMLElement>('[aria-current="page"]')?.scrollIntoView({ block: "nearest" });
  }, [pathname, verHerramientas, esAncha, menuOculto, isOpen]);

  // Lo de las fotos de colocación: a un local, cuántas le faltan subir (se
  // pregunta al entrar y cada 2 minutos con la pestaña a la vista); a quien
  // edita el calendario, si el mundo tiene locales (una vez por mundo).
  useEffect(() => {
    if (!esLocal) return;
    const contar = () => {
      if (document.visibilityState === "visible") void usePendientesDeFotos.getState().contar();
    };
    contar();
    const intervalo = window.setInterval(contar, 120_000);
    document.addEventListener("visibilitychange", contar);
    return () => {
      window.clearInterval(intervalo);
      document.removeEventListener("visibilitychange", contar);
    };
  }, [esLocal]);
  const claveMundo = mundo?.clave;
  useEffect(() => {
    if (claveMundo && puedeEditar) useLocalesDelMundo.getState().pedir(claveMundo);
  }, [claveMundo, puedeEditar]);

  // El número de la campanita se pregunta al entrar, cada minuto con la
  // pestaña a la vista y al volver a ella. Antes solo al entrar: una tarea
  // asignada no aparecía hasta recargar la página (pruebas del 15/11/2026).
  useEffect(() => {
    const contar = () => {
      if (document.visibilityState !== "visible") return;
      watchlistApi.notificacionesNoLeidasCount()
        .then(({ data }) => setNotifCount(data.count))
        .catch(() => {});
    };
    contar();
    const intervalo = window.setInterval(contar, 60_000);
    document.addEventListener("visibilitychange", contar);
    window.addEventListener("focus", contar);
    return () => {
      window.clearInterval(intervalo);
      document.removeEventListener("visibilitychange", contar);
      window.removeEventListener("focus", contar);
    };
  }, [setNotifCount]);

  // Y cada vez que en el tablero o en la ficha se movió, entregó o decidió
  // algo (`cambios` sube): mover una tarjeta a Finalizado deja leídos tus
  // avisos de esa tarjeta, y el número tardaba hasta un minuto en bajar
  // (H-124 del cuaderno). Es una sola pregunta por movimiento, no un sondeo.
  const cambiosDelTablero = useVistaEntregas((s) => s.cambios);
  useEffect(() => {
    if (cambiosDelTablero === 0) return;
    watchlistApi.notificacionesNoLeidasCount()
      .then(({ data }) => setNotifCount(data.count))
      .catch(() => {});
  }, [cambiosDelTablero, setNotifCount]);

  // El de idioma también se cierra al tocar afuera o con Escape.
  useEffect(() => {
    if (!showLangMenu) return;
    function handler(e: MouseEvent) {
      if (langWrapRef.current && !langWrapRef.current.contains(e.target as Node)) setShowLangMenu(false);
    }
    function tecla(e: KeyboardEvent) { if (e.key === "Escape") setShowLangMenu(false); }
    document.addEventListener("mousedown", handler);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", handler);
      document.removeEventListener("keydown", tecla);
    };
  }, [showLangMenu]);

  // En el teléfono el menú es un cajón encima de la página: Escape lo cierra
  // (si no hay un desplegable abierto, que se cierra primero).
  useEffect(() => {
    if (!isOpen) return;
    function tecla(e: KeyboardEvent) {
      if (e.key === "Escape" && !showLangMenu) onClose?.();
    }
    document.addEventListener("keydown", tecla);
    return () => document.removeEventListener("keydown", tecla);
  }, [isOpen, onClose, showLangMenu]);

  // Close sidebar on nav in mobile
  function handleNavClick() {
    if (onClose) onClose();
  }

  const { theme, toggle: toggleTheme } = useTheme();
  const currentLang = LANGUAGES.find((l) => l.code === i18n.language) ?? LANGUAGES[0];
  const CurrentFlag = FLAG_ICONS[currentLang.country];
  const iniciales = (currentUser?.full_name ?? "")
    .split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase() ?? "").join("") || "?";

  return (
    <>
      {/* Mobile backdrop: aparece y se va con un fundido, no de golpe */}
      <div
        className={clsx(
          "velo z-40 transition-opacity duration-300 md:hidden",
          isOpen ? "opacity-100" : "pointer-events-none opacity-0"
        )}
        onClick={onClose}
        aria-hidden
      />

      <aside className={clsx(
        // Claro en tema claro (pedido de Ivan, 12/11/2026: "necesitamos
        // aclarar. No oscurecer más"); el navy de antes queda para el oscuro.
        "w-72 flex flex-col shrink-0 z-50 border-r border-slate-300 bg-white dark:border-white/5 dark:bg-navy-900",
        // Desktop: se desliza entre abierto (256 px) y la franja (48 px).
        menuOculto ? "md:w-12" : "md:w-64",
        "md:transition-[width] md:duration-500 md:ease-[cubic-bezier(.32,.72,0,1)] motion-reduce:transition-none",
        recortar && "md:overflow-hidden",
        // Desktop: always visible, relative positioning
        "md:relative md:translate-x-0 md:min-h-screen md:visible",
        // Mobile: fixed overlay, slides in/out. Cerrado queda invisible, así
        // el teclado no recorre links que no se ven.
        "fixed inset-y-0 left-0",
        isOpen ? "hoja-abierta translate-x-0 shadow-panel md:shadow-none" : "hoja-cerrada -translate-x-full md:translate-x-0",
      )}
        onTransitionEnd={(e) => {
          if (e.target === e.currentTarget && e.propertyName === "width" && !menuOculto) setRecortar(false);
        }}
      >
        {/* Oculto (pantallas grandes): el botón para volver a mostrarlo, que
            aparece cuando el menú ya se está cerrando. */}
        <button
          type="button"
          onClick={mostrarMenu}
          aria-label={t("sidebar.mostrarMenu", "Mostrar menú")}
          title={t("sidebar.mostrarMenu", "Mostrar menú")}
          tabIndex={menuOculto ? 0 : -1}
          aria-hidden={!menuOculto}
          className={clsx(
            "boton-icono absolute left-1 top-5 z-10 hidden md:flex",
            "transition-opacity duration-300 motion-reduce:transition-none",
            menuOculto ? "opacity-100 delay-200" : "pointer-events-none opacity-0"
          )}
        >
          <PanelLeftOpen size={18} />
        </button>
        {/* El contenido, con su ancho fijo: al achicarse el menú se corre y se
            desvanece en vez de aplastarse. Oculto, el teclado no lo recorre. */}
        <div
          ref={contenidoRef}
          className={clsx(
            "flex min-h-0 flex-1 flex-col md:w-64 md:shrink-0",
            "md:transition-[opacity,transform] md:duration-300 motion-reduce:transition-none",
            menuOculto ? "md:pointer-events-none md:-translate-x-6 md:opacity-0" : "md:translate-x-0 md:opacity-100 md:delay-150"
          )}
        >
        {/* Logo. La X del teléfono va al lado, no adentro del link. */}
        <div className="flex items-center gap-1 px-3 pb-3 pt-4 md:pb-4 md:pt-5">
          <Link href={inicioDe(currentUser, mundo?.clave)} onClick={handleNavClick} className="group flex min-w-0 flex-1 items-center gap-3 rounded-xl px-2 py-1">
            {/* La margarita de Tienda Inglesa (H-059): antes, un calendario. */}
            <Margarita className="h-9 w-9 transition-transform group-hover:scale-105 group-active:scale-95" />
            <div className="flex-1 min-w-0">
              <p className="text-slate-900 dark:text-white font-bold text-[15px] leading-none">{MARCA}</p>
              <p className="text-slate-500 dark:text-slate-400 text-xs mt-1 truncate">{MARCA_BAJADA}</p>
            </div>
          </Link>
          {/* Close button — mobile only */}
          <button
            type="button"
            onClick={onClose}
            aria-label={t("sidebar.cerrarMenu", "Cerrar menú")}
            className="boton-icono md:hidden"
          >
            <X size={20} />
          </button>
          {/* Ocultar el menú — pantallas grandes */}
          <button
            type="button"
            onClick={ocultarDeslizando}
            aria-label={t("sidebar.ocultarMenu", "Ocultar menú")}
            title={t("sidebar.ocultarMenu", "Ocultar menú")}
            className="boton-icono hidden md:flex"
          >
            <PanelLeftClose size={18} />
          </button>
        </div>

        {/* En qué mundo se está. Con más de uno, es también el botón para cambiar. */}
        {mundo && (
          variosMundos ? (
            <Link
              href="/mundos"
              onClick={handleNavClick}
              title={t("sidebar.cambiarMundo", "Cambiar de mundo")}
              className="group relative mx-3 mb-3 flex items-center gap-3 overflow-hidden rounded-xl border border-slate-300 bg-white py-2.5 pl-4 pr-3 shadow-card transition hover:border-slate-300 hover:shadow-card-hover active:scale-[.99] dark:border-white/10 dark:bg-white/[.04] dark:hover:border-white/20"
            >
              <span className="absolute inset-y-0 left-0 w-1" style={{ backgroundColor: mundo.color }} aria-hidden />
              <span className="h-2.5 w-2.5 shrink-0 rounded-full ring-4 ring-slate-100 dark:ring-white/5" style={{ backgroundColor: mundo.color }} />
              {/* «Cambiar» va en el renglón de «Mundo» y el nombre tiene el
                  ancho entero (H-004: al lado del botón quedaba «Tienda In…»). */}
              <span className="min-w-0 flex-1">
                <span className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{t("sidebar.mundo", "Mundo")}</span>
                  {/* Con texto y no solo el ícono (18/11/2026): Ivan buscaba cómo
                      volver a la selección de mundos. */}
                  <span className="flex h-6 shrink-0 items-center gap-1 rounded-md bg-slate-100 px-2 text-xs font-semibold text-slate-600 transition group-hover:bg-brand-50 group-hover:text-brand-700 dark:bg-white/10 dark:text-slate-300 dark:group-hover:bg-brand-500/15 dark:group-hover:text-brand-200">
                    <ArrowLeftRight size={12} aria-hidden />
                    {t("sidebar.cambiar", "Cambiar")}
                  </span>
                </span>
                <span className="mt-0.5 block text-sm font-bold leading-snug text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{mundo.nombre}</span>
              </span>
            </Link>
          ) : (
            <div className="relative mx-3 mb-3 flex items-center gap-3 overflow-hidden rounded-xl bg-slate-50 py-2.5 pl-4 pr-3 dark:bg-white/5">
              <span className="absolute inset-y-0 left-0 w-1" style={{ backgroundColor: mundo.color }} aria-hidden />
              <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: mundo.color }} />
              <span className="min-w-0 text-sm font-bold leading-snug text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{mundo.nombre}</span>
            </div>
          )
        )}

        {/* Main nav. La señal de "el menú sigue" va afuera de lo que se
            desplaza, así no le cambia el alto ni lo hace saltar. */}
        <div className="relative flex min-h-0 flex-1 flex-col">
        <nav ref={navRef} className="px-3 flex-1 overflow-y-auto pb-2" aria-label={MARCA}>
          {/* El núcleo: calendario y tareas */}
          <div className="space-y-1 pt-1">
            {nucleo.map(({ href, label, icon: Icon, numero }) => {
              const active = pathname === href || pathname.startsWith(href + "/");
              return (
                <Link key={href} href={href} onClick={handleNavClick}
                  aria-current={active ? "page" : undefined}
                  className={clsx(
                    "group flex items-center gap-3 px-3 py-3 rounded-xl text-[15px] font-semibold transition-all duration-150 active:scale-[.98] scroll-my-12",
                    active
                      ? "bg-brand-600 text-white shadow-md shadow-brand-600/25"
                      : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5"
                  )}>
                  <Icon size={19} className={active ? "text-white" : "text-brand-600 dark:text-brand-400"} />
                  <span className="flex-1 truncate">{label}</span>
                  {!!numero && (
                    <span className={clsx(
                      "flex h-6 min-w-[24px] items-center justify-center rounded-full px-1.5 text-xs font-bold tabular-nums",
                      active ? "bg-white/25 text-white" : "bg-rose-500 text-white"
                    )}>
                      {numero > 9 ? "9+" : numero}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>

          {/* Las herramientas: todo lo demás, plegable */}
          {nav.length > 0 && (
            <>
              {plegable && (
                <button
                  type="button"
                  onClick={alternarHerramientas}
                  aria-expanded={verHerramientas}
                  className="mt-4 flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-xs font-bold uppercase tracking-wider text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-200"
                >
                  <Wrench size={14} />
                  <span className="flex-1 text-left">{t("sidebar.herramientas", "Herramientas")}</span>
                  <ChevronDown size={15} className={clsx("transition-transform duration-200", verHerramientas ? "" : "-rotate-90")} />
                </button>
              )}
              {verHerramientas && (
                <div className="space-y-0.5 animate-fade-in">
                  {nav.map(({ href, label, icon: Icon, section }, i) => {
                    const active = pathname === href ||
                      (pathname.startsWith(href + "/") && !nav.some(n => n.href !== href && pathname.startsWith(n.href)));
                    const prevSection = i > 0 ? nav[i - 1].section : undefined;
                    const showLabel = section !== prevSection;
                    return (
                      <div key={href}>
                        {showLabel && (
                          <p className="px-3 pt-3 pb-1 text-[10px] font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-widest">
                            {section}
                          </p>
                        )}
                        {/* Clientes VIP lleva su submenú: una herramienta por renglón (lib/clientes-vip/herramientas.ts). */}
                        {href === RAIZ_VIP ? (
                          <Suspense fallback={<ClientesVipEnElMenu label={label} icon={Icon} pathname={pathname} busqueda="" onNavegar={handleNavClick} />}>
                            <ClientesVipConBusqueda label={label} icon={Icon} pathname={pathname} onNavegar={handleNavClick} />
                          </Suspense>
                        ) : (
                        <Link href={href} onClick={handleNavClick}
                          aria-current={active ? "page" : undefined}
                          className={clsx(
                            "group flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-150 scroll-my-12",
                            active
                              ? "bg-brand-50 text-brand-700 dark:bg-brand-600 dark:text-white"
                              : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-200"
                          )}>
                          <Icon size={16} className={active ? "text-brand-600 dark:text-white" : "text-slate-500 group-hover:text-slate-600 dark:text-slate-400 dark:group-hover:text-slate-300"} />
                          <span className="flex-1 truncate">{label}</span>
                          {active && <ChevronRight size={14} className="text-brand-400 dark:text-white/60 shrink-0" />}
                        </Link>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </>
          )}
        </nav>
        {haySiguiente && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 flex h-11 items-end justify-center bg-gradient-to-t from-white to-transparent dark:from-navy-900 md:h-10">
            {/* El círculo se ve chico, pero en el celular se toca en 44 px. */}
            <button
              type="button"
              onClick={verMasDelMenu}
              aria-label={t("sidebar.verMasMenu", "Ver más del menú")}
              title={t("sidebar.verMasMenu", "Ver más del menú")}
              className="group pointer-events-auto flex h-11 w-11 items-center justify-center rounded-full md:h-8 md:w-8"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-full border border-slate-300 bg-white text-slate-600 shadow-sm transition group-hover:bg-slate-100 group-hover:text-slate-900 group-active:scale-95 dark:border-white/10 dark:bg-navy-900 dark:text-slate-300 dark:group-hover:bg-white/10 dark:group-hover:text-white">
                <ChevronDown size={16} aria-hidden />
              </span>
            </button>
          </div>
        )}
        </div>

        {/* Perfil (la campanita está arriba a la derecha desde el 18/11/2026) */}
        <div className="border-t border-slate-300 px-3 pt-3 dark:border-white/5">
          {currentUser && (
            <Link
              href="/sugerencias"
              onClick={handleNavClick}
              aria-current={enSugerencias ? "page" : undefined}
              className={clsx(
                "group mb-1 flex items-center gap-2.5 rounded-xl px-2 py-1.5 transition-all duration-150",
                enSugerencias
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-600 dark:text-white"
                  : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 dark:hover:text-slate-100"
              )}
            >
              <span className={clsx(
                "flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
                enSugerencias
                  ? "bg-white text-brand-700 dark:bg-white/20 dark:text-white"
                  : "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
              )}>
                <Lightbulb size={16} aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-semibold">{t("sidebar.sugerencias", "Sugerencias")}</span>
                <span className={clsx(
                  "block truncate text-[11px]",
                  enSugerencias ? "text-brand-600 dark:text-white/80" : "text-slate-500 dark:text-slate-400"
                )}>
                  {t("sidebar.sugerenciasBajada", "Proponé una mejora")}
                </span>
              </span>
            </Link>
          )}
          {verAdministracion && (
            <Link
              href="/admin"
              onClick={handleNavClick}
              aria-current={enAdministracion ? "page" : undefined}
              className={clsx(
                "group mb-1 flex items-center gap-2.5 rounded-xl px-2 py-1.5 transition-all duration-150",
                enAdministracion
                  ? "bg-brand-50 text-brand-700 dark:bg-brand-600 dark:text-white"
                  : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 dark:hover:text-slate-100"
              )}
            >
              <span className={clsx(
                "flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
                enAdministracion
                  ? "bg-white text-brand-700 dark:bg-white/20 dark:text-white"
                  : "bg-slate-100 text-slate-600 dark:bg-white/10 dark:text-slate-300"
              )}>
                <ShieldCheck size={16} aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-semibold">{t("sidebar.administracion", "Administración")}</span>
                <span className={clsx(
                  "block truncate text-[11px]",
                  enAdministracion ? "text-brand-600 dark:text-white/80" : "text-slate-500 dark:text-slate-400"
                )}>
                  {t("sidebar.usuariosYPermisos", "Usuarios y permisos")}
                </span>
              </span>
            </Link>
          )}
          <div className="relative flex items-center gap-1.5">
            <Link
              href="/perfil"
              onClick={handleNavClick}
              className="group flex items-center gap-2.5 flex-1 min-w-0 px-2 py-1.5 rounded-xl
                         text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 dark:hover:text-slate-100 transition-all duration-150"
            >
              <span className="w-8 h-8 rounded-full bg-brand-100 text-brand-700 dark:bg-brand-600/30 dark:text-brand-200 flex items-center justify-center text-[11px] font-bold shrink-0 dark:group-hover:bg-brand-600/50">
                {iniciales}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[13px] font-semibold">{currentUser?.full_name ?? t("sidebar.miPerfil")}</span>
                <span className="block truncate text-[11px] text-slate-500 dark:text-slate-400">
                  {externo && currentUser?.empresa ? currentUser.empresa : t("sidebar.miPerfil")}
                </span>
              </span>
            </Link>
          </div>
        </div>

        {/* Idioma, tema y salir: una fila de botones con ícono */}
        <div className="flex items-center gap-1 px-3 pb-4 pt-2 md:pb-5">
          <div ref={langWrapRef} className="relative flex flex-1">
            <button
              type="button"
              onClick={() => setShowLangMenu((v) => !v)}
              aria-label={`${t("common.language")}: ${currentLang.label}`}
              title={`${t("common.language")}: ${currentLang.label}`}
              aria-expanded={showLangMenu}
              className={BOTON_PIE}
            >
              <Globe size={16} className="shrink-0" />
              <CurrentFlag className="w-4 h-auto rounded-[2px] shrink-0" />
            </button>
            {showLangMenu && (
              <div className="absolute bottom-full left-0 mb-2 w-44 origin-bottom-left animate-scale-in overflow-hidden rounded-xl border border-slate-300 bg-white p-1 shadow-pop dark:border-white/10 dark:bg-slate-900 z-50">
                {LANGUAGES.map((lang) => {
                  const Flag = FLAG_ICONS[lang.country];
                  const actual = i18n.language === lang.code;
                  return (
                  <button
                    key={lang.code}
                    type="button"
                    onClick={() => { setLanguage(lang.code as LangCode); setShowLangMenu(false); }}
                    aria-current={actual ? "true" : undefined}
                    className={clsx(
                      "w-full flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm transition-colors",
                      actual
                        ? "bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200"
                        : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/5 dark:hover:text-slate-100"
                    )}>
                    <Flag className="w-4 h-auto rounded-[2px] shrink-0" />
                    <span className="flex-1 text-left text-xs font-medium">{lang.label}</span>
                    {actual && <Check size={14} aria-hidden />}
                  </button>
                  );
                })}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            className={BOTON_PIE}
            aria-label={theme === "dark" ? t("sidebar.toggleToLight") : t("sidebar.toggleToDark")}
            title={theme === "dark" ? t("sidebar.lightMode") : t("sidebar.darkMode")}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>

          <button
            type="button"
            onClick={() => authApi.logout().finally(() => { olvidarDatosDelNavegador(); window.location.href = "/login"; })}
            aria-label={t("common.logout")}
            title={t("common.logout")}
            className={clsx(BOTON_PIE, "hover:!bg-rose-50 hover:!text-rose-600 dark:hover:!bg-rose-500/10 dark:hover:!text-rose-300")}
          >
            <LogOut size={17} />
          </button>
        </div>
        </div>
      </aside>
    </>
  );
}
