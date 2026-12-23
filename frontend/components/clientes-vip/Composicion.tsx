"use client";
// «Cómo se compone» un grupo para accionar (etapa 6, tarjeta #14 de Fidelidad, 22/12/2026): la ventana que se abre
// desde Qué hacer, junto a «Bajar lista» y «Registrar acción». Pide la composición recién al abrirse (una vez por grupo,
// mes, filtro y vuelta: queda guardada en el proveedor) y la dibuja como cinco barras al 100% (sexo, edad, quintil,
// canal y tipo): cada valor con su %, y el «sin dato» al final en gris claro. Solo porcentajes y sobre cuántos: nunca un
// número de cliente ni un monto. Con menos de 10 clientes en el perfil, solo el aviso. Si sexo o edad vienen con «Acá
// va», su línea va en lugar de la barra.
//
// Las barras siguen dataviz (barra partida, una figura: 20 px de alto, 2 px entre tramos; la leyenda con el nombre y el %
// de cada tramo, en el mismo orden; cada tramo dice su % sobre los que tienen el dato al pasar el mouse). Textos en
// clientesVip.etapa6.composicion.
//
// Los colores (la revisión del 23/12/2026: era un arcoíris, con el mismo azul para Femenino, «18 a 24», Q5, Salón y
// Frescos, y el color salía del lugar en la lista): cada valor tiene el suyo (colorDeTramo, en lib/clientes-vip/
// etapa6.ts). Edad y quintil tienen orden: un solo tono, de claro a oscuro. Sexo, canal y tipo son categorías: un color
// fijo por valor, sin los dos verdes parecidos. El «sin dato», gris claro.
import { useEffect } from "react";
import { Loader2 } from "lucide-react";
import { etiquetaEn, mesEn } from "@/lib/clientes-vip/filtro";
import { DIMENSIONES_DE_COMPOSICION, barraAl100, colorDeTramo, pct, type DimensionDeComposicion } from "@/lib/clientes-vip/etapa6";
import { numero, type RepartoPctVip } from "@/lib/clientes-vip/tipos";
import { AcaVaDelServidor, AlPie, EstadoDelCalculo, FUERTE, NOTA, TEXTO } from "./Etapa6Piezas";
import type { GrupoParaComponer } from "./useEtapa6";
import { useVip } from "./ProveedorVip";

const K = "clientesVip.etapa6.composicion";

/** El orden categórico de dataviz (claro y oscuro). */
const COLORES = [
  "bg-[#2a78d6] dark:bg-[#3987e5]", "bg-[#eb6834] dark:bg-[#d95926]", "bg-[#1baf7a] dark:bg-[#199e70]",
  "bg-[#eda100] dark:bg-[#c98500]", "bg-[#e87ba4] dark:bg-[#d55181]", "bg-[#008300] dark:bg-[#0ca30c]",
  "bg-[#6250d6] dark:bg-[#9085e9]", "bg-[#e34948] dark:bg-[#e66767]",
];
const SIN_DATO = "bg-slate-200 dark:bg-slate-700";
/** Un solo tono para lo que tiene orden (edad, quintil): de claro a oscuro (en oscuro, de oscuro a claro). */
const ESCALA = [
  "bg-[#c6dbf7] dark:bg-[#1e3a6b]", "bg-[#9cc0f0] dark:bg-[#24508f]", "bg-[#6fa3e8] dark:bg-[#2f66b3]",
  "bg-[#3f84dc] dark:bg-[#4a82d1]", "bg-[#2a6bc4] dark:bg-[#6c9ee0]", "bg-[#1f539c] dark:bg-[#93b9ec]",
  "bg-[#163c73] dark:bg-[#bcd4f5]",
];

/** La clase del color de un valor (el mismo en cualquier grupo). */
function claseDelColor(dim: DimensionDeComposicion, valor: string): string {
  const c = colorDeTramo(dim, valor);
  if (c.tipo === "gris") return "bg-slate-400 dark:bg-slate-500";
  if (c.tipo === "cat") return COLORES[c.i];
  // Repartidos en la escala de 7: con 5 quintiles, del 0 al 6 salteando.
  return ESCALA[Math.round((c.i * (ESCALA.length - 1)) / Math.max(1, c.de - 1))];
}

function Barra({ dim, titulo, r }: { dim: DimensionDeComposicion; titulo: string; r: RepartoPctVip }) {
  const { t } = useVip();
  if ("aca_va" in r) return <AcaVaDelServidor compacto titulo={titulo} texto={r.aca_va} clave={r.aca_va_clave} />;
  const tramos = barraAl100(r) ?? [];
  const nombre = (valor: string) => etiquetaEn(t, valor);
  const ayuda = (x: (typeof tramos)[number]) => x.sinDato ? `${nombre(x.valor)}: ${pct(x.pct)}`
    : `${nombre(x.valor)}: ${pct(x.pct)}${x.deLosConDato !== null ? ` (${t(`${K}.deLosConDato`, { pct: pct(x.deLosConDato) })})` : ""}`;
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className={`text-sm font-semibold ${FUERTE}`}>{titulo}</h3>
        <span className={`text-xs ${NOTA}`}>{t(`${K}.conDato`, { n: numero(r.con_dato), de: numero(r.de) })}</span>
      </div>
      <div role="img" aria-label={`${titulo}: ${tramos.map(ayuda).join("; ")}`} className="mt-2 flex h-5 w-full gap-0.5">
        {tramos.map((x) => (
          <span key={x.valor} title={ayuda(x)} style={{ width: `${x.ancho}%` }}
                className={`block h-full rounded ${x.sinDato ? SIN_DATO : claseDelColor(dim, x.valor)}`} />
        ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {tramos.map((x) => (
          <li key={x.valor} className={`flex items-center gap-1.5 ${x.sinDato ? NOTA : TEXTO}`} title={ayuda(x)}>
            <span aria-hidden className={`inline-block h-2.5 w-2.5 shrink-0 rounded-sm ${x.sinDato ? SIN_DATO : claseDelColor(dim, x.valor)}`} />
            {nombre(x.valor)} <span className="tabular-nums">{pct(x.pct)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Lo de adentro de la ventana «Cómo se compone». */
export default function Composicion({ grupo }: { grupo: GrupoParaComponer }) {
  const { t, idioma, e6 } = useVip();
  const { pedirComposicion } = e6;
  useEffect(() => { pedirComposicion(grupo); }, [grupo, pedirComposicion]);
  const c = e6.composiciones.get(e6.claveDeComposicion(grupo));
  const d = c?.datos;
  return (
    <div className="space-y-5">
      <div>
        <p className={`text-base font-semibold ${FUERTE}`}>{d?.grupo ?? grupo.nombre}</p>
        {/* Si hay clientes del grupo que no están en el perfil, lo dice el servidor con los dos números; si no, corto. */}
        {d && <p className={`mt-0.5 text-sm ${TEXTO}`}>{d.en_el_perfil === d.clientes_del_grupo
          ? t(`${K}.sobre`, { n: numero(d.clientes_del_grupo), mes: mesEn(d.mes, idioma) }) : d.sobre}</p>}
      </div>
      {!c && <p role="status" className={`flex items-center gap-2 text-sm ${NOTA}`}><Loader2 size={14} className="animate-spin" aria-hidden />{t("clientesVip.etapa6.trayendo")}</p>}
      {c?.error && <EstadoDelCalculo que="error" error={c.error} onReintentar={() => pedirComposicion(grupo, true)} />}
      {d && !d.composicion && d.aviso && <p className={`text-sm ${TEXTO}`}>{d.aviso}</p>}
      {d?.composicion && (
        <>
          {DIMENSIONES_DE_COMPOSICION.map((k) => <Barra key={k} dim={k} titulo={t(`${K}.dim.${k}`)} r={d.composicion![k]} />)}
          {/* «Sobre cuántos» ya va arriba: al pie, solo cómo se lee (antes repetía «Sobre 713 de 713…»). */}
          <AlPie>
            <p>{t(`${K}.base`)}</p>
          </AlPie>
        </>
      )}
    </div>
  );
}
