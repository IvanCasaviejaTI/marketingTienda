"""El servidor del ENTORNO DE PRUEBAS FIJO, con la IA simulada.

Ivan (01/12/2026): «todos los cambios que van a empezar a venir de la gente que
va a empezar a pedir cambios al Escuadrón Lechuza, yo no los voy a poder ver si
no tenemos una sección de pruebas». Los cambios pasan primero por la rama
`pruebas` (solo los que Ivan manda con A PRUEBAS), que se despliega sola en un
servidor de Render aparte (con su propia base, nunca la de producción) y en una
web de Vercel con el cartel amarillo; con su A PRODUCCIÓN recién van a `main`.

Eligió la IA SIMULADA: Don Tino, el Escuadrón, el dictado de briefs y la revisión de
piezas contestan con reglas (tests/ia_simulada.py), sin la API real y sin gastar.
Sirve para ver pantallas, permisos y flujos; no para juzgar lo que diría
Claude. Lo demás que usa una clave (Meta, Google, la API real de Anthropic)
acá no tiene clave: no anda, y no gasta.

Es el comando de arranque SOLO del servicio de pruebas en Render
(`python scripts/servidor_de_pruebas.py`). Producción arranca con el CMD del
Dockerfile (uvicorn app.main:app) y en `app/` no hay ninguna variable que
cambie la IA: este camino existe únicamente en este proceso. Y se niega a
arrancar sin ENTORNO_DE_PRUEBAS=true, que producción no tiene nunca (con esa
variable se crean las cuentas de prueba al arrancar).

Escucha en 0.0.0.0, en el puerto que pone Render (PORT).
"""
import os
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

# Una clave de mentira, puesta a propósito encima de cualquier otra: aunque el
# servicio tuviera una de verdad, este proceso no la usa.
os.environ["ANTHROPIC_API_KEY"] = "sk-ant-simulada-no-es-una-clave"


def puede_arrancar(entorno_de_pruebas: bool) -> str | None:
    """None si puede arrancar; si no, por qué. Pura."""
    if not entorno_de_pruebas:
        return ("Esto es solo para el entorno de pruebas: falta ENTORNO_DE_PRUEBAS=true. "
                "Producción arranca con el CMD del Dockerfile, no con este script.")
    return None


def main() -> None:
    from app.core.config import settings

    motivo = puede_arrancar(settings.ENTORNO_DE_PRUEBAS)
    if motivo:
        sys.exit(motivo)

    import ia_simulada
    from app.services import ia_cliente

    ia_cliente.cliente_anthropic = lambda: ia_simulada.cliente_con(ia_simulada.SimuladorDeDonTino())
    print("ENTORNO DE PRUEBAS · IA SIMULADA: Don Tino, el Escuadrón, el dictado y la revisión de piezas contestan con "
          "reglas, sin la API real.", flush=True)

    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
