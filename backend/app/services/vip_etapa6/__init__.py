"""Clientes VIP, etapa 6: lo que se calcula aparte (numpy), como la etapa 2.

- seleccion.py (#15): la regla con que se eligió a los VIP (cargada o deducida), quiénes serían VIP hoy y el control de
  la caída (cuánto es pérdida real y cuánto es haberlos elegido en su mejor año).
- loyalty.py (#16): los totales de Loyalty por mes, canje y permanencia y los blobs de cada mes y de cada cliente.
- servicio.py: lanzar el trabajo aparte (app/jobs/vip_etapa6.py) con su turno, su estado y la revisión de cada hora.

Este archivo no importa nada a propósito: la API importa servicio sin cargar numpy. seleccion.py y loyalty.py los
importa solo el trabajo (y las pruebas).
"""
