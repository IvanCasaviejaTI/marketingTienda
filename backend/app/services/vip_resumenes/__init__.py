"""Clientes VIP, etapa 2: los productos y las subcategorías del informe del mes (21/12/2026).

Emilia y Carolina (Fidelidad de Clientes) pidieron, para «¿Qué lo explica?» y «¿Qué podemos hacer?»: qué
categoría, subcategoría y artículo sumó o restó, clientes, visitas y gasto por categoría y subcategoría, los
artículos nuevos y dejados, la alerta temprana, el tipo de cliente por lo que compra y las categorías dejadas y
descubiertas. Y Carolina, en «Dónde compraron», bajar de categoría a subcategoría y a producto.

Todo sale del detalle que el navegador ya sube con cada carga (vip_detalle). Cómo anda:

- Un trabajo aparte (app/jobs/vip_resumenes.py, con app/core/aparte.py: turno, prioridad baja y un proceso
  que al terminar le devuelve al sistema toda su memoria) lee el detalle de a una parte, rearma solo los
  meses que cambiaron y guarda informes chicos, en gzip, en vip_resumen.
- La API no calcula: sirve lo guardado (lectura.py, solo con la biblioteca estándar: no importa numpy).
- Bajar a artículo se arma a pedido con los «cortes» de cada mes (milisegundos).

Los módulos: reglas.py (los umbrales y la versión), plan.py (qué carga manda en cada mes y la huella; puro),
lector.py y calculo.py (numpy: solo los importa el trabajo), lectura.py (la API) y servicio.py (lanzar el
trabajo, su estado y la revisión de cada hora). Etapa 3 (el filtro general): perfil.py, el formato del perfil de
cada cliente en cada mes y del cubo del mes (puro: lo usan el trabajo y la API).

Este archivo no importa nada a propósito: la API importa lectura y servicio sin cargar numpy.
"""
