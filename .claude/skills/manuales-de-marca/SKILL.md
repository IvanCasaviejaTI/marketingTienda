---
name: manuales-de-marca
description: Los manuales de marca de Tienda Inglesa y de Red Expres (logo, isotipo, colores con Pantone/RGB/CMYK/hex, tipografías, eslogan, colores de las secciones y cómo va cada pieza: mailing, placas de TV y posts de RRSS). Usalo para revisar o validar cualquier pieza o material (placas, cenefas, mailings, banners), para diseñar algo de la plataforma con la marca, y cuando alguien pregunte por la marca.
---

# Los manuales de marca

Ivan (15/12/2026): «es necesario empezar a tener los manuales de marca y que el Escuadrón Lechuza también
los tenga, para que a futuro, cuando usemos calendario y tareas y todo, ya podamos contar con ello para la
validación de las placas y materiales».

## Dónde están

- **`backend/app/data/marcas.json`**: los dos manuales en datos. Es la única fuente. Si un manual cambia,
  se cambia ahí, y lo leen la plataforma (`app/services/marcas.py`) y ustedes.
- Los PDF originales («Manual de Marca Tienda Inglesa» y «Red Expres - Manual de marca V3») **no van al
  repo**, porque es público: va lo que dicen.
- Para tenerlo en texto:
  `cd backend && python -c "from app.services import marcas; print(marcas.para_agentes('red_expres'))"`
  (o `tienda_inglesa`).

## Lo que no se discute

- **Tienda Inglesa:**
  - Colores: azul `#1A55A6` (Pantone 2728 C) y rojo `#EE3049` (Pantone 032 C).
  - Tipografía: Gotham Rounded. Secundarias: HighVoltage Rough y Darkline.
  - La margarita (el isotipo) va siempre completa, con sus siete pétalos y la «i» abajo.
  - Logo a color: «TIENDA» azul e «inglesa» roja. También va en blanco sobre cápsula azul, roja o negra, o en negro.
- **Red Expres:**
  - Colores: azul `#00609C` (Pantone 3015 C) y rojo `#E1261D` (Pantone 485 C).
  - Tipografía: Poppins. Secundarias: Horseland y Oraqle Script.
  - Eslogan: «Más ahorro. Más cerca.»
  - Cada sección tiene su par de colores: Carnicería, Fiambrería, Panadería, Vinos, Frutas y verduras y Rotisería.

## Para validar una pieza (Ramiro) o revisarla (Lucía)

Mirá la pieza contra el manual de su marca y anotá lo que no coincide, con evidencia (la captura):

1. **El logo:**
   - Es una de las versiones del manual, entero y sin deformar.
   - En Tienda Inglesa, la margarita completa.
   - En Red Expres, la «x» roja en la versión a color.
2. **Los colores:**
   - Los de la marca, o los de la sección en Red Expres.
   - El precio de oferta de Red Expres va en rojo: un círculo o una etiqueta.
3. **La tipografía:** Gotham Rounded en Tienda Inglesa y Poppins en Red Expres. Las secundarias, solo para títulos o
   detalles.
4. **Cómo va cada pieza de Red Expres** (`piezas` en el JSON):
   - **Mailing:** la vigencia en una cápsula en la tapa y el eslogan bajo el logo.
   - **Placas de TV:** el logo arriba a la derecha y el precio en un círculo rojo, con «unidad» o con «Antes» tachado
     y «Ahora».
   - **Posts de RRSS:** el logo arriba a la izquierda y la vigencia arriba a la derecha («Del 25 de enero al 25 de
     febrero»).
5. Lo que el manual no dice no es un error: anotalo como duda, no como falla.

La validación de RRSS de hoy compara texto contra el mailing o la planilla (precio, descripción, legales,
fechas). Lo de la marca (logo, colores, tipografía) se suma con esto: si lo construís, leelo de
`marcas.json` y nunca escribas un color o una regla a mano en el código.
