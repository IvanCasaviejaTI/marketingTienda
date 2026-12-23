"use client";
// La grilla de herramientas de la entrada de Clientes VIP, con vida (22/12/2026). Ivan, mirándola en modo oscuro: «la
// vista de clientes VIP sigue siendo tara, no es poco amigable, ¿podés animar un poco con diferentes colores o
// detalles?». Antes: seis tarjetas iguales, gris sobre gris, con una línea de estado chiquita.
//
// Cada tarjeta lleva la rayita de arriba y el ícono en el color de su familia (lib/clientes-vip/aspecto.ts y
// components/clientes-vip/aspecto.tsx), su nombre, para qué sirve (en el celular, solo en el menú: la grilla se acorta)
// y abajo, si ya llegó, el número que importa con un mini gráfico (lib/clientes-vip/tarjetas.ts: nada se pide de nuevo
// ni se inventa). Sin fondos tintados, sombras, degradés ni movimiento de adorno: al pasar el mouse el borde toma el
// color de la familia y la flecha se corre 2 px (quieta con «reducir movimiento»). El foco va en el azul de siempre.
//
// Es un sistema: una herramienta nueva (las de las etapas 5 y 6) entra con su familia y su ícono y la grilla la pinta
// sola; con 7 o más se agrupa por familia, con un título cada una (gruposDeLaGrilla).
import { ChevronRight } from "lucide-react";
import { DE_LA_GRILLA, gruposDeLaGrilla, lineasDeEstado, type HerramientaDeLaGrilla } from "@/lib/clientes-vip/herramientas";
import { datosDeLasTarjetas, type DatoDeTarjeta } from "@/lib/clientes-vip/tarjetas";
import EnlaceVip from "./EnlaceVip";
import { ICONO } from "./aspecto";
import { DatoDeLaTarjeta } from "./MiniGraficos";
import { useVip } from "./ProveedorVip";

const TINTA = "text-slate-900 dark:text-slate-100";
const TEXTO_2 = "text-slate-600 dark:text-slate-300";

// La rayita de 3 px es el borde de arriba (el resto, 1 px de gris): sigue el radio de 6 px sin recortes.
const TARJETA = [
  "group flex h-full min-h-[44px] flex-col rounded-md border border-t-[3px] border-slate-200 border-t-[color:var(--vip-acento)] bg-white p-4",
  "transition duration-150 ease-suave hover:border-[color:var(--vip-acento)] hover:bg-slate-50",
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] focus-visible:ring-offset-2 ring-offset-slate-50",
  "dark:border-slate-800 dark:border-t-[color:var(--vip-acento)] dark:bg-slate-900 dark:hover:border-[color:var(--vip-acento)] dark:hover:bg-slate-800/60",
  "dark:focus-visible:ring-[#5ea2ee] dark:ring-offset-slate-950",
].join(" ");

function Tarjeta({ h, dato, linea, tenue }: { h: HerramientaDeLaGrilla; dato?: DatoDeTarjeta; linea: string | null; tenue: boolean }) {
  const { t } = useVip();
  const Icono = ICONO[h];
  return (
    <EnlaceVip a={h} tono className={TARJETA}>
      <span className="flex items-center gap-2">
        <Icono size={18} strokeWidth={1.75} aria-hidden className="shrink-0 text-[color:var(--vip-acento)]" />
        <span className={`min-w-0 text-base font-semibold ${TINTA}`}>{t(`clientesVip.herramientas.nombre.${h}`)}</span>
        <ChevronRight size={16} aria-hidden
                      className="ml-auto shrink-0 text-slate-500 transition-transform duration-150 ease-suave group-hover:translate-x-0.5 motion-reduce:transition-none motion-reduce:group-hover:translate-x-0 dark:text-slate-400" />
      </span>
      <span className={`mt-1 hidden text-sm leading-relaxed sm:block ${TEXTO_2}`}>{t(`clientesVip.herramientas.paraQue.${h}`)}</span>
      {dato ? <DatoDeLaTarjeta d={dato} tenue={tenue} />
        : linea ? <span className={`mt-auto block pt-3 text-xs tabular-nums ${TEXTO_2}`}>{linea}</span> : null}
    </EnlaceVip>
  );
}

export default function GrillaDeHerramientas() {
  const v = useVip();
  const { t, idioma } = v;
  const x = {
    gestion: v.g, acciones: v.acciones.datos, tablero: v.tablero, grupo: v.infoDelGrupo, hayFiltro: v.hay,
    perfil: v.perfilAlDia?.datos ?? null, filtro: v.filtro,
  };
  const lineas = lineasDeEstado(t, idioma, x);
  const datos = datosDeLasTarjetas(t, idioma, x);
  return (
    <div className="space-y-6">
      {gruposDeLaGrilla(DE_LA_GRILLA).map((grupo) => (
        <div key={grupo.familia ?? "todas"}>
          {grupo.familia && <h3 className={`mb-3 text-sm font-semibold ${TINTA}`}>{t(`clientesVip.herramientas.familia.${grupo.familia}`)}</h3>}
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {grupo.herramientas.map((h) => (
              <li key={h} className="min-w-0">
                <Tarjeta h={h} dato={datos[h]} linea={lineas[h]} tenue={!!v.g && !v.viendo} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
