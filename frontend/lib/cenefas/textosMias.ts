/**
 * Los textos de «Volver a bajar las de antes» (H-201), en los tres idiomas.
 *
 * Van en un archivo propio y no en locales/*.json porque esos los está
 * cambiando otro PR abierto (#287) al mismo tiempo: así no se pisan. Se suman
 * a la traducción en lib/i18n.ts, bajo `cenefasMias.*`, y se usan con t() como
 * cualquier otro texto. Cuando entren los dos, se pueden pasar a los JSON.
 */
export const textosMias = {
  es: {
    link: 'Volver a bajar las de antes (24 horas)',
    titulo: 'Mis cenefas de las últimas 24 horas',
    subtitulo: 'Las que generaste vos. Cada archivo se borra 24 horas después de generarse.',
    vacio: 'No tenés cenefas de las últimas 24 horas',
    volver: 'Volver a Cenefas',
    bajar: 'Bajar',
    bajarTodas: 'Bajar todas ({{n}})',
    seBorraEn: 'Se borra en {{n}} h',
    yaNoEsta: 'Esta cenefa ya se borró: pasaron más de 24 horas. Volvé a generarla.',
    error: 'No se pudo traer la lista. Probá de nuevo en un rato.',
    sinNombre: 'Sin nombre',
  },
  en: {
    link: 'Download earlier ones again (24 hours)',
    titulo: 'My banners from the last 24 hours',
    subtitulo: 'The ones you generated. Each file is deleted 24 hours after it was generated.',
    vacio: "You don't have any banners from the last 24 hours",
    volver: 'Back to Banners',
    bajar: 'Download',
    bajarTodas: 'Download all ({{n}})',
    seBorraEn: 'Deleted in {{n}} h',
    yaNoEsta: 'This banner was already deleted: more than 24 hours have passed. Generate it again.',
    error: "The list couldn't be loaded. Try again in a while.",
    sinNombre: 'Untitled',
  },
  pt: {
    link: 'Baixar de novo as anteriores (24 horas)',
    titulo: 'Minhas faixas das últimas 24 horas',
    subtitulo: 'As que você gerou. Cada arquivo é apagado 24 horas depois de gerado.',
    vacio: 'Você não tem faixas das últimas 24 horas',
    volver: 'Voltar para Faixas',
    bajar: 'Baixar',
    bajarTodas: 'Baixar todas ({{n}})',
    seBorraEn: 'Apagada em {{n}} h',
    yaNoEsta: 'Esta faixa já foi apagada: passaram mais de 24 horas. Gere de novo.',
    error: 'Não foi possível carregar a lista. Tente de novo daqui a pouco.',
    sinNombre: 'Sem nome',
  },
} as const
