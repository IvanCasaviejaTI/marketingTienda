// Las medidas en px de la hoja de estilos pasan a rem (16px = 1rem), así toda
// la plataforma crece y se achica junto con la letra de la página
// (globals.css, «El tamaño de todo»). Sin esto, lo escrito en px
// (text-[11px], min-h-[40px]: más de 700 lugares) quedaba del mismo tamaño
// mientras lo demás se achicaba, y se desarmaban las proporciones.
//
// No se tocan:
//  - las líneas finas (1px): un borde de 0,8px se ve borroso;
//  - bordes, contornos, sombras y desenfoques: son detalle, no tamaño;
//  - las variables (--algo): las lee el código en px (el ancho de la etiqueta
//    del calendario, por ejemplo, lo usa lib/calendario/rejilla.ts);
//  - los @media: los cortes de pantalla siguen siendo de la pantalla.
const NO_SE_ESCALA = /^(--|border(?!-radius)|outline|box-shadow|text-shadow|filter|backdrop-filter|stroke|-webkit-text-stroke)/;
const PX = /(-?\d*\.?\d+)px\b/g;

function pxARem() {
  return {
    postcssPlugin: "px-a-rem",
    Declaration(decl) {
      if (!decl.value.includes("px") || NO_SE_ESCALA.test(decl.prop)) return;
      decl.value = decl.value.replace(PX, (todo, numero) => {
        const n = parseFloat(numero);
        if (Math.abs(n) < 2) return todo;
        return `${Number((n / 16).toFixed(4))}rem`;
      });
    },
  };
}
pxARem.postcss = true;

module.exports = pxARem;
