'use strict'
/**
 * Un React de prueba, para correr un hook fuera del navegador
 * (components/clara/oidos.test.js). Alcanza para los oídos de Clara:
 * useState, useRef, useCallback, useMemo, useEffect (con dependencias y su
 * limpieza) y useSyncExternalStore.
 *
 * - `montar(hook)` arma un componente que solo llama a ese hook; `render(props)`
 *   lo corre y después los efectos que cambiaron, como React; `desmontar()`
 *   corre las limpiezas.
 * - Un setState no vuelve a dibujar solo: la prueba llama a `render` cuando
 *   quiere ver lo nuevo (como después de un toque o de un aviso).
 */

let actual = null

function siguiente() {
  if (!actual) throw new Error('Un hook fuera de render()')
  return actual.i++
}

const iguales = (a, b) => !!a && !!b && a.length === b.length && a.every((x, k) => Object.is(x, b[k]))

function useRef(inicial) {
  const k = siguiente()
  const hooks = actual.hooks
  if (!(k in hooks)) hooks[k] = { current: inicial }
  return hooks[k]
}

function useState(inicial) {
  const k = siguiente()
  const hooks = actual.hooks
  if (!(k in hooks)) {
    const h = { v: typeof inicial === 'function' ? inicial() : inicial }
    h.set = nuevo => { h.v = typeof nuevo === 'function' ? nuevo(h.v) : nuevo }
    hooks[k] = h
  }
  return [hooks[k].v, hooks[k].set]
}

/** El valor guardado si las dependencias no cambiaron; si no, el nuevo. */
function recordado(armar, deps) {
  const k = siguiente()
  const hooks = actual.hooks
  const h = hooks[k]
  if (h && iguales(h.deps, deps)) return h.valor
  hooks[k] = { valor: armar(), deps }
  return hooks[k].valor
}

function useMemo(armar, deps) {
  return recordado(armar, deps)
}

function useCallback(fn, deps) {
  return recordado(() => fn, deps)
}

function useEffect(efecto, deps) {
  const k = siguiente()
  const inst = actual
  const h = inst.hooks[k]
  if (h && deps && iguales(h.deps, deps)) return
  const nuevo = { efecto: true, deps, limpiar: undefined }
  inst.hooks[k] = nuevo
  inst.pendientes.push(() => {
    h?.limpiar?.()
    const limpiar = efecto()
    nuevo.limpiar = typeof limpiar === 'function' ? limpiar : undefined
  })
}

function useSyncExternalStore(_suscribir, leer) {
  siguiente()
  return leer()
}

function montar(hook) {
  const inst = { hooks: [], i: 0, pendientes: [] }
  return {
    render(props) {
      actual = inst
      inst.i = 0
      let r
      try {
        r = hook(props)
      } finally {
        actual = null
      }
      const efectos = inst.pendientes
      inst.pendientes = []
      efectos.forEach(f => f())
      return r
    },
    desmontar() {
      inst.hooks.forEach(h => { if (h?.efecto) h.limpiar?.() })
    },
  }
}

module.exports = { useRef, useState, useMemo, useCallback, useEffect, useSyncExternalStore, montar }
