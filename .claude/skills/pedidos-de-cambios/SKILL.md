---
name: pedidos-de-cambios
description: Los pedidos de cambios que un admin le hace a un agente del Escuadrón en su chat de Core Tienda (queda en la pizarra de la oficina). Armar el plan con Sofía y Tomás, pasarle a la noche lo aprobado y seguir cada pedido hasta que Ivan decide. Usalo en cada rutina de Valentina (campañas a las 8, Clientes VIP a las 9 y a las 15).
---

# Los pedidos de cambios

## De dónde salen

Ivan (15/12/2026): «viene Emi y le pide quiero hacer cambios en la plataforma (esto solo puede pedirlo un administrador) y ahí Valentina escucha y sugiere; si no se puede con lo que hay, recomienda desarrollo, le pide al Escuadrón, se arma un plan y manda mensaje en el chat con el plan… Emi dice che me parece ok… y desde ahí yo doy el ok a pruebas o a producción o el no, como siempre».

En la plataforma, un admin le habla a un agente en su chat:
- Valentina, en Clientes VIP o en Finanzas.
- Lucía, en Cenefas y el Convertidor.

Si lo que pide no se puede con lo que hay, el agente lo anota en la pizarra de la oficina como **pedido de cambio** y a Ivan le llega a la campanita.

## Cómo sigue

Cada vuelta, en este orden:

1. **El estado.** Corré `python3 .claude/skills/pedidos-de-cambios/scripts/pedidos.py lista` (con `VIP_API`, `VIP_EMAIL` y `VIP_CLAVE`). Si no hay nada abierto, listo.

2. **«anotado»: armá el plan.**
   - Lanzá a Sofía (qué necesita la persona y en qué pantalla) y a Tomás (si conviene, cómo y los riesgos) como subagentes, con su archivo de `.claude/agents/`.
   - Lanzá también al agente al que se lo pidieron, si no sos vos.
   - Si el pedido trae `respuesta`, es lo que la persona quería cambiar del plan anterior: el plan nuevo lo tiene que resolver.
   - El plan va corto, en castellano, para alguien que no programa:
     - **Qué se va a hacer:** 2 a 5 puntos, en palabras de la pantalla.
     - **Dónde se va a ver.**
     - **Qué no cambia.**
     - **Cuánto lleva:** una noche, o dos o tres.
     - **Riesgos:** una línea, si los hay.
   - Sin datos de clientes y sin nombres.
   - Ponelo con `pedidos.py plan N --archivo plan.md`. A quien lo pidió le llega a la campanita (y al mail si lo tiene prendido) con «Me parece bien» y «Quiero cambiar algo».
   - Si no conviene hacerlo, explicalo en el plan igual: que lo decida la persona con Ivan.

3. **«aprobado»: pasáselo a la noche.**
   - Escribí `cuaderno/pedidos/N.md` en la rama `equipo-nocturno/cuaderno`, con el título y el plan. Es el repo público: sin datos de clientes, sin nombres y sin mails.
   - Commiteá y pusheá ese archivo.
   - Pasalo a `en_curso` con `pedidos.py estado N en_curso`.

4. **«en_curso»: buscá el PR.**
   - Buscalo con `gh pr list --state all --search "Pedido #N"`.
   - Si está abierto, pasalo a `para_ivan` con su link: `pedidos.py estado N para_ivan --pr <url>`. Ivan lo recibe en el informe de Clara, como siempre, y decide A PRUEBAS, A PRODUCCIÓN o NO.

5. **«para_ivan»: mirá qué decidió.**
   - Si el PR se mergeó, el pedido pasa a `hecho`.
   - Si se cerró sin mergear, pasa a `descartado`.
   - En los dos casos a quien lo pidió le llega a la campanita.

## La noche

La noche (`docs/equipo-nocturno/README.md`) mira `cuaderno/pedidos/` antes de elegir qué hacer:
- Un pedido aprobado por un admin va primero, antes que lo que encontró el recorrido.
- El PR se titula `🌙 Pedido #N: …`.
- Al abrirlo, la noche agrega `hecho: <fecha>` al final del archivo del pedido.

Lo que se publica lo sigue decidiendo solo Ivan.

## Qué no hacer

- No anotes pedidos acá: los anota el agente cuando un admin se lo pide en su chat. Los que llegan por mail siguen como siempre (`correo-del-equipo`).
- No apruebes ningún plan vos: lo aprueba quien lo pidió (o un admin) en la plataforma.
- Nada de datos de clientes, nombres ni mails en el cuaderno ni en el PR.
