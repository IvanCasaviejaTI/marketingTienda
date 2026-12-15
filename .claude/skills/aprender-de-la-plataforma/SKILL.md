---
name: aprender-de-la-plataforma
description: Lo que el Escuadrón Lechuza aprende de lo que la gente corrige en la plataforma. Valentina, Lucía y Ramiro trabajan con la API en Precios, Finanzas, Cenefas y el Convertidor y Redes Sociales; cada día hábil, después de las campañas, Valentina junta las correcciones, revisa las suyas y les pasa a Lucía y a Ramiro las de ellos, y cada uno las vuelve lecciones de su memoria. Usalo al final de la rutina de campañas de Valentina.
---

# Aprender de la plataforma

Ivan (15/12/2026): «quiero conexión, aprendizaje». Cada agente del Escuadrón es
uno solo, con dos maneras de trabajar:

- **Con la API, dentro de Core Tienda, al instante** (`backend/app/services/agentes.py`):
  - Valentina en **Precios**: buscar, filtrar, los gemelos y el reporte. Antes era Doña Tina.
  - Valentina en **Finanzas**: las facturas y el presupuesto. Antes era DogTi.
  - Lucía en **Cenefas y el Convertidor**: las descripciones, las columnas y las categorías. Antes era Tinín.
  - Ramiro en la **validación de Redes Sociales**. Antes era CatTi.
- **En sus rutinas, con la cuenta de Claude de Ivan**: lo de fondo.

Las une la memoria. Lo que la gente corrige de lo que hicieron con la API queda
como **señal** (tabla `agente_senales`). Acá lo revisan y, si enseña algo, lo
anotan en su **memoria** (`agente_memoria`). La plataforma lee esa memoria la
próxima vez que trabajan ahí.

## Cuándo

Al final de la rutina de campañas de Valentina, de lunes a viernes. Es la que
tiene la cuenta de agente de la plataforma (`VIP_EMAIL` / `VIP_CLAVE`). Si no
hay señales, termina en segundos.

## Paso a paso

```bash
A=.claude/skills/aprender-de-la-plataforma/scripts/aprender.py
python3 $A resumen                # cuántas sin revisar tiene cada uno
```

Si da `total: 0`, listo. Si no, por cada agente con señales pendientes:

1. **Bajá sus señales y su memoria.**

   ```bash
   python3 $A senales lucia > $S/senales-lucia.json
   python3 $A memoria lucia --ambito cenefas > $S/memoria-lucia.json
   ```

2. **Que las revise quien las hizo.**
   - Las de Valentina (`precios`, `finanzas`) las revisás vos.
   - Las de Lucía y las de Ramiro se las pasás a cada uno como subagente, con su archivo de `.claude/agents/`, las señales y su memoria. Que te devuelva las notas a anotar y a retirar.
3. **Cómo se decide** (lo mismo para los tres):
   - **Una lección es una regla general, no un caso.** Por ejemplo: «En los gemelos de lácteos, la persona descarta los que difieren en el tamaño aunque coincida la marca». Esto otro, en cambio, no sirve: «el yogur X no es el Y».
   - **Anotá cuando lo mismo se corrigió dos veces o más, o cuando una sola corrección es clarísima.** Una aislada y dudosa queda solo como revisada.
   - **Si una corrección contradice una nota que ya está, retirá la vieja y anotá la nueva.** No se borra: queda en el historial.
   - **`tema`** corto («Gemelos: tamaños», «Descripciones: mayúsculas», «Placas: precios con IVA»). **`texto`**: la regla, concreta, en una o dos frases. **`fuente`**: «N correcciones del DD/MM al DD/MM».
   - **Sin datos personales:** nunca un nombre ni un mail. La persona viene como un número, y solo sirve para saber si fue la misma.
   - **Como mucho 5 notas nuevas por agente por día.** La memoria es corta a propósito: lo que no entra en 30 notas, no se usa.
4. **Anotá, retirá y marcá todo como revisado** (también lo que no enseñaba nada):

   ```bash
   python3 $A anotar lucia --ambito cenefas --tema "..." --texto "..." --fuente "..."
   python3 $A retirar lucia 12
   python3 $A revisadas lucia 31 32 33
   ```

5. **Contalo en una línea en el mail de campañas a Ivan**, solo si hubo notas nuevas. Por ejemplo: «Hoy aprendimos: Lucía 2 (descripciones), Ramiro 1 (placas)».

## Qué no hacer

- No toques Clientes VIP acá: tiene su memoria y sus reglas aparte (skill `clientes-vip-analisis`).
- No cambies código ni prompts: lo que se aprende va a la memoria. Si una corrección muestra un error de la plataforma, anotalo como pedido técnico en el cuaderno (como en `soporte-scrapeo`).
