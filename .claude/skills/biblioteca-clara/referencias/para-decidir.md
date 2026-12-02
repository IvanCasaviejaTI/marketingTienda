# Escribir para que Ivan decida

## Quién lee y qué necesita

Ivan lo lee a la mañana en el celular, entre otras cosas. Es la jefatura:
quiere el panorama, aprobar y que nada trabe al equipo
(`recorrido-humano/criterios.md`). No programa ni conoce cómo trabaja el
escuadrón. El resto del hilo quiere saber qué le cambia en su trabajo; quien
revisa el PR, verificar (eso va en el detalle). Escribí para Ivan: si le
sirve a él, les sirve a los demás.

## Las cuatro preguntas de quien decide

1. **¿Qué cambia?** → «✨ Qué cambia»: quién lo nota, dónde y qué ve ahora.
2. **¿Por qué importa?** → «🤔 Por qué»: el caso real y qué le costaba a
   alguien (tiempo, errores, confianza).
3. **¿Qué tengo que decidir?** → el pie fijo (A PRUEBAS, A PRODUCCIÓN o NO) y, si hace falta, una
   sola duda en «⚠️ Ojo».
4. **¿Qué puede salir mal?** → «⚠️ Ojo» y lo no probado en «✅ Probado».

«👀 Cómo verlo» le da cómo comprobarlo él mismo; «🛠️ En qué anduvo el
equipo» y «🔎 Además encontramos», el panorama de la noche.

## La frase madre

Minto pide que arriba de todo haya una sola idea que conteste la pregunta
del lector. La del mail es «¿qué cambió y para quién?»:

> En <pantalla, explicada>, <quién> ahora <ve o puede qué>.

El molde del README trae el ejemplo: «En "Mi pedido", el encargado del local
ahora ve un cartel verde cuando su pedido ya está confirmado, y a quién
pedirle si necesita cambiar algo.»

- **Escribila antes que el resto.** Si no sale, falta entender el cambio,
  no redactarlo: preguntale al coordinador.
- **La prueba:** con el asunto y esta frase, ¿Ivan sabe qué está aprobando?
- **Un paquete del mismo flujo** tiene una sola frase madre: lo que gana la
  persona con el conjunto.

## Contar con un caso

Lo abstracto se olvida y lo concreto queda: Chip y Dan Heath (*Made to
Stick*) explican que las ideas que perduran son simples, inesperadas,
concretas, creíbles, emotivas y vienen con una historia. El caso del «Por
qué» tiene cuatro piezas: **quién** (un encargado de local, una diseñadora
de agencia, alguien de promo y marca; nunca «el usuario»), **qué quiso
hacer**, **qué le pasó** (con las palabras de la pantalla) y **qué le
costaba**.

El mail modelo lo hace en dos frases: «Probando como un encargado de local,
quisimos corregir 300 cenefas a 30 y no se podía: el pedido ya estaba
confirmado, pero la pantalla no lo decía ni a quién pedirle. Un local de
verdad terminaría mandando un WhatsApp.» La última es la que hace que
importe.

**Contalo como lo que fue:** lo probamos nosotros haciendo de encargado. No
digas que le pasó a un local de verdad si no le pasó.

## Números: pocos, redondos y honestos

- **Un número entra si cambia la decisión o vuelve concreto el caso**
  («encontrar la Planilla llevó 11 pasos»). Los que muestran esfuerzo
  (cuántas pruebas, cuántas pantallas) van al PR.
- **Redondeá a lo que el lector necesita:** «casi 6.000 pruebas», «unos 60
  locales», «1 de cada 3». La precisión falsa («33,3 %») cansa.
- **El exacto, cuando es el punto:** en «300 cenefas a 30», los números son
  el error; redondearlos lo borra.
- **Compará con algo conocido:** «el doble que antes».
- **Nunca redondees hacia la conclusión que te gusta:** si 2 de 6 consignas
  terminaron abandonadas, no escribas «casi todas salieron bien».
- **Cada número se tiene que poder rastrear:** el mail no lleva fuentes; el
  detalle del PR, sí.

Cole Nussbaumer Knaflic (*Storytelling with Data*; armó su curso de
visualización en el equipo de People Analytics de Google) dedica un capítulo
a que el desorden es el enemigo y otro a llevar la atención a lo que
importa. Un número de más es desorden.

## El riesgo, en una línea

La forma: **si pasa tal cosa, le pasa esto a tal persona** (y, si lo sabés,
qué tan probable es o cómo se evita). El mail modelo: «Si alguien confirma
el pedido mientras el local está escribiendo en otra pestaña, el aviso que
ve el local está pensado para el equipo ("desconfirmalo en la Planilla").»

- **Uno, el que más importa;** los demás, al PR. Sale del plan de Tomás y de
  lo que encontró Ramiro al intentar romperla.
- **Real, no teórico:** «todo cambio puede tener efectos inesperados» es
  ruido.
- **Si no hay, «Nada que veamos».** Si hay, no lo escondas para que el mail
  quede limpio.

## Que la decisión cueste una palabra

- **La decisión principal la pide el pie fijo** («Respondé **A PRUEBAS**
  para verlo primero en el entorno de pruebas, y después **A PRODUCCIÓN**
  para publicarlo (**NO** lo descarta)»). No la repitas ni la cambies.
- **Si Lucía o Tomás dejaron dudas para Ivan,** elegí la que importa y
  escribila en «⚠️ Ojo» como pregunta cerrada, con lo que queda si no
  contesta: «¿El cartel va en verde o en azul? Así como está, queda verde.»
  Las demás, al detalle.
- **Nunca de sí o no:** en ese hilo, un «no» de Ivan descarta el PR y un
  «sí» deja la duda (`conversacion-por-mail.md`). Tampoco
  «¿qué te parece?»: abre una charla cuando hace falta una decisión.

## «Además encontramos»: el panorama en tres líneas

- **Hasta 3, de lo que más le cuesta a la gente:** gravedad × cuánta gente ×
  cuán seguido (`recorrido-humano/criterios.md`).
- **A quién le pasa y qué le pasa, en una línea:** «El local no puede mandar
  una foto panorámica de la góndola: la rechaza.»
- **Sin la solución** (salvo que sea obvia) **y sin prometer cuándo.**

## La noche sin cambios

Es información, no un fracaso que haya que disimular. El título
`### 🌙 Esta noche no hubo cambios` y una frase con el porqué verdadero (por
ejemplo: «el arreglo rompía la carga de fotos del local y no llegamos a
dejarlo bien»). Después, «En qué anduvo el equipo» y «Además encontramos».
Sin disculpas largas.
