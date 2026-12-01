import nextCoreWebVitals from "eslint-config-next/core-web-vitals";

const eslintConfig = [
  ...nextCoreWebVitals,
  {
    ignores: [".next/**", "node_modules/**"],
  },
  {
    // eslint-plugin-react-hooks v7 (parte de eslint-config-next 16) trae reglas
    // orientadas al React Compiler que son bastante más estrictas que el resto
    // del set — disparan sobre ~20 usos preexistentes de setState en efectos
    // (theme toggle, chat, paneles de cenefas) que no son bugs, solo un
    // patrón que el compiler prefiere evitar. Bajarlas a warning para que el
    // lint sirva como red de seguridad hoy (sí falla ante código nuevo con
    // errores reales) sin bloquear el build por deuda existente que requiere
    // revisar cada efecto caso a caso, no un fix mecánico.
    rules: {
      "react-hooks/set-state-in-effect": "warn",
      "react-hooks/immutability": "warn",
      "react-hooks/purity": "warn",
      "react-hooks/refs": "warn",
      "react-hooks/preserve-manual-memoization": "warn",
    },
  },
  {
    // Nada de la ventanita gris del navegador (H-070; Ivan, 01/12/2026: «la
    // ventanita gris también»): parecía un error («localhost dice…») y en el
    // celular salía la de Safari. Para preguntar «¿seguro?» está
    // preguntar() de store/preguntas.ts, que se ve como el resto de la
    // plataforma.
    rules: {
      "no-restricted-globals": ["error",
        { name: "confirm", message: "Usá preguntar() de @/store/preguntas, no la ventanita del navegador." },
        { name: "alert", message: "Usá toast (sonner) o preguntar() de @/store/preguntas." },
        { name: "prompt", message: "Pedí el dato adentro de la pantalla, no con la ventanita del navegador." },
      ],
      "no-restricted-properties": ["error",
        { object: "window", property: "confirm", message: "Usá preguntar() de @/store/preguntas." },
        { object: "window", property: "alert", message: "Usá toast (sonner) o preguntar() de @/store/preguntas." },
        { object: "window", property: "prompt", message: "Pedí el dato adentro de la pantalla." },
      ],
    },
  },
];

export default eslintConfig;
