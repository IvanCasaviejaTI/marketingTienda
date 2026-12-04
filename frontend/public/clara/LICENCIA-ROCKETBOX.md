# El modelo 3D de Clara: atribución y licencia

`clara.glb` es Clara en 3D, la que se ve en la pantalla **/clara** de Core Tienda.
Está hecho a partir del avatar **Female_Adult_08** de **Microsoft Rocketbox**
(https://github.com/microsoft/Microsoft-Rocketbox), publicado por Microsoft con
la licencia MIT que va abajo.

Lo que se cambió del original (diciembre de 2026, equipo de Core Tienda):

- Se pasó de FBX a glTF binario (GLB), con la geometría comprimida (meshopt) y
  las texturas en WebP de 1024 px.
- Se dejaron solo los 67 gestos de la cara que se usan: los 15 visemas y los 52
  de ARKit.
- La piel, un poco más bronceada, y la remera, de otro color.
- En la costura entre el pecho y la remera, las normales de los dos lados
  quedan iguales y suavizadas (dos anillos de vértices de cada lado): el borde
  del escote de la remera doblaba 40° a 100° y se veía como un arco claro
  sobre el saco. La forma no cambia.
- En la plataforma, la ropa se ve como un saco con una blusa (se pinta al
  dibujarla: `frontend/components/clara/escena3d.ts`).
- Lleva adentro tres tomas de captura de movimiento de **Microsoft Rocketbox**
  (misma licencia MIT, de `Assets/Animations/all_animations_max_motextr_static`):
  `f_gestic_talk_neutral_01` y `f_gestic_talk_relaxed_01` (hablar; la
  segunda, solo de 0 a 23,8 s: después la actriz sacude la cabeza y encoge
  los hombros) y `f_gestic_listen_neutral_01` (escuchar). Solo la columna, el
  cuello, la cabeza y las clavículas, guardadas como la diferencia con la pose
  promedio de cada toma, suavizadas (sin el temblor de la captura) y en 16
  bits: +52 KB. La geometría y las texturas no cambian.

Clara no se parece a ninguna persona real: es una asistente virtual hecha con
inteligencia artificial, y lo dice en pantalla.

---

MIT License

Copyright (c) 2020 Microsoft

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
