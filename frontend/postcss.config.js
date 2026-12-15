const path = require("path");

module.exports = {
  plugins: {
    tailwindcss: {},
    // Después de Tailwind, para que también pase lo que arma él (text-[11px]).
    // Con la ruta entera: Turbopack busca los plugins desde su carpeta de build.
    [path.join(__dirname, "postcss-px-a-rem.js")]: {},
    autoprefixer: {},
  },
};
