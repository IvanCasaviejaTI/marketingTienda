"use client";
// Clientes VIP · Resumen (/clientes-vip): la entrada. Desde el 28/12/2026 (segunda vuelta) las herramientas vuelven a ser
// páginas, y esta es solo el inicio. Ivan: «veo mucha información junta, un pum para abajo y no me convence, quiero que
// volvamos a tener las cosas divididas en herramientas… y dentro del análisis que tenemos en el inicio, que está genial,
// deberíamos quizás intentar tener las cosas más como botones que como modales abiertos, reducir el ruido».
//
//   (Desde la tercera vuelta del 28/12/2026, con estética de tablero: los indicadores son tarjetas de número con su
//   minigráfico y cada respuesta lleva el color de su familia y dos o tres números clave: components/clientes-vip/Gestion.tsx.)
//   La frase del mes · los cuatro indicadores · las tres respuestas, cada una con el botón a su herramienta
//   («Ver ¿Cómo nos fue?», «Ver ¿Qué lo explica?», «Ver ¿Qué podemos hacer?») · una fila corta de botones a las demás
//   (Oportunidades, Perfil de clientes, Clientes, Acciones y Datos). Debajo de las respuestas, una línea: si los VIP
//   compraron con promoción (Ecosistema, etapa 4; «Acá va» mientras no llega la promoción de cada línea).
//
// Nada más apilado acá: lo de cada pregunta vive en su ruta (lib/clientes-vip/herramientas.ts) y la lista de
// herramientas, en el submenú de «Clientes VIP» del menú lateral. Las alertas de calidad y el aviso de la etapa 2 siguen
// solo en esta pantalla (los pone el marco) y «Ocultar» las saca del todo.
//
// Lo que se comparte (el filtro, el mes, lo pedido, las ventanas y Valentina) sigue en el layout (ProveedorVip y
// MarcoVip). Los links de antes con un ancla de la página única (#como-nos-fue, #detalle-clientes…) llevan a la
// herramienta que hoy tiene esa parte (MarcoVip, useLinksDeAntes).
import { Loader2 } from "lucide-react";
import { MAS_HERRAMIENTAS } from "@/lib/clientes-vip/herramientas";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { BotonAHerramienta, Resumen } from "@/components/clientes-vip/Gestion";
import { IndicadorDelPeso } from "@/components/clientes-vip/PesoEnLaTienda";
import PromoDelMes from "@/components/clientes-vip/PromoDelMes";

export default function ResumenVip() {
  const { t, g, viendo, tablero, errorGestion, alertas } = useVip();
  useAncla(!!g || !!tablero);

  return (
    <div className="space-y-6">
      {!g && !errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

      {g && (
        <div className={`transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
          <Resumen g={g} alertas={alertas.datos} peso={<IndicadorDelPeso g={g} />} />
          {/* Ecosistema, etapa 4: si los VIP compraron con promoción, en una línea (o su «Acá va»). */}
          <div className="mt-3"><PromoDelMes mes={g.mes} filtrado={!!g.filtro} /></div>
        </div>
      )}

      {/* Las demás herramientas, como botones (las tres preguntas ya tienen el suyo en su respuesta). */}
      {tablero?.ultimo_mes && (
        <nav aria-labelledby="vip-mas-herramientas" className="border-t border-slate-300 pt-4 dark:border-slate-700">
          <h2 id="vip-mas-herramientas" className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {t("clientesVip.pagina.masHerramientas")}
          </h2>
          <ul className="mt-2 flex flex-wrap gap-2">
            {MAS_HERRAMIENTAS.map((h) => <li key={h}><BotonAHerramienta a={h} /></li>)}
          </ul>
        </nav>
      )}
    </div>
  );
}
