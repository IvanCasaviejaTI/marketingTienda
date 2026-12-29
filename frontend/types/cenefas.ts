// Tipos TypeScript para el sistema de cenefas v2

export type ComponentType = "text" | "image" | "shape";

export type TextTransform =
  | "none"
  | "price_integer"
  | "price_decimal"
  | "price_full"
  | "combo_quantity"
  | "combo_price"
  | "uppercase"
  | "smart_bold";

export interface ComponentBounds {
  x: number;      // cm desde la izquierda
  y: number;      // cm desde arriba
  width: number;  // cm
  height: number; // cm
}

export interface ComponentStyle {
  font_family?: string;
  font_size?: number;
  font_bold?: boolean;
  strikethrough?: boolean;
  color?: string;
  background_color?: string;
  /**
   * Línea suelta del diseño: el tachado diagonal del precio regular de las
   * plantillas de Exclusivos TI. El importer la trae como `shape` con esta
   * geometría (ver _es_linea en pptx_importer.py) y se dibuja de esquina a
   * esquina de su caja, en el sentido que guarda el PPTX (flip_v: de
   * abajo-izquierda a arriba-derecha), con su grosor y su color. Hasta el
   * 06/10/2026 el importer la descartaba y el editor no la mostraba.
   */
  geometry?: "line";
  line_color?: string;
  line_width_pt?: number;
  flip_h?: boolean;
  flip_v?: boolean;
  align?: "left" | "center" | "right";
  auto_fit?: boolean;
  vertical_align?: string;
  /**
   * Alto de linea del parrafo en puntos, cuando el diseno lo fuerza con un
   * "run espaciador": un espacio en un cuerpo mucho mayor que el texto. Se usa
   * para apoyar un texto chico en la linea de uno grande (el "$" al lado del
   * precio). El export lo escribe como un espacio AL FINAL del parrafo, asi
   * que agranda el ultimo renglon. Ver _populate_text_frame en
   * component_renderer.py.
   */
  line_height_pt?: number;
  /**
   * Voladita (superíndice) como la guarda PowerPoint: 30000 = 30% del cuerpo
   * arriba de la línea de base. Es lo que deja el "$" y los centavos arriba
   * del número grande. La lee el importer; ver _apply_run_style.
   */
  baseline?: number;
}

export interface TextSegment {
  type: "static" | "variable";
  value: string;
  transform?: TextTransform;
  style?: {
    font_size?: number;
    font_bold?: boolean;
    strikethrough?: boolean;
    color?: string;
    font_family?: string;
    /** Ver ComponentStyle.baseline. */
    baseline?: number;
  };
  /**
   * El tamaño de ESTE segmento lo puso una persona a mano en el panel. Manda en
   * su pedazo aunque la caja tenga tamaño manual. Sin la marca, el tamaño que
   * el segmento trae copiado del PPTX al importar es indistinguible del puesto
   * a mano, y el tamaño de la caja pisaba a los dos.
   */
  _manual_font_override?: boolean;
}

export interface CenefaComponent {
  id: string;
  type: ComponentType;
  name: string;
  variable?: string;
  static_value?: string;
  image_data?: string;
  image_ext?: string;
  transform?: TextTransform;
  segments?: TextSegment[];
  style: ComponentStyle;
  base_bounds: ComponentBounds;
  format_overrides: Record<string, Partial<ComponentBounds> & Partial<ComponentStyle>>;
  z_index: number;
  locked: boolean;
  visible: boolean;
  /**
   * true cuando la persona escribió el tamaño de letra a mano en el panel de
   * propiedades (no al redimensionar la caja, que desde 09/2026 ya no toca
   * la letra -- pedido explícito de Ivan: la caja y el tamaño de fuente se
   * controlan por separado, como en PowerPoint). Desde el 14/09/2026 el
   * backend respeta CUALQUIER tamaño tal cual --se eliminó el achique
   * automático y solo lo cambia una regla `set_font_size`--, así que la marca
   * ya no tiene que protegerlo de nada; queda como señal de que el cuerpo lo
   * eligió una persona y no vino del PPTX.
   */
  _manual_font_override?: boolean;
  /**
   * Relación EXPLÍCITA con otro cuadro: el id del componente cuyo valor este
   * cuadro acompaña. La declara la persona en el panel de propiedades, y
   * manda sobre cualquier heurística — donde hay relación declarada el motor
   * no adivina por posición.
   *
   * El caso típico es el "$" suelto del diseño: sin esto, el motor tenía que
   * deducir a qué precio pertenece mirando la geometría, y se equivocaba
   * (lo emparejaba con el cuadro del decimal vacío, o con el "$" de la celda
   * de al lado en la 6xA4).
   */
  vinculado_a?: string | null;
  /**
   * Id de la forma del PPTX fuente que este cuadro reescribe al generar. Lo
   * pone el importer. Hace falta para eliminar el cuadro de verdad: el render
   * parte del PPTX fuente, así que la forma se tiene que anotar en
   * `CenefaTemplate.formas_eliminadas` o seguiría impresa.
   */
  _source_shape_id?: number | null;
}

/** Override efímero de UN componente al confirmar un job (POST
 * /jobs/{id}/confirm) — lo que la persona ajustó en PreviewStep antes de
 * bajar el archivo. Cada campo es opcional y se mergea sobre el componente
 * original del lado del backend (ver confirm_generation_job en jobs.py);
 * lo que no se manda queda como estaba. `style` cubre el font_size que
 * cambia al redimensionar con los 4 puntos (ver Canvas.tsx); `segments` va
 * completo cuando el componente es multi-segmento, porque cada segmento
 * lleva su propio font_size. */
/**
 * Lo que se ajustó de UN cuadro revisando una cenefa, para mandarlo al
 * confirmar. No es el componente entero: solo los campos tocados, que se
 * mergean sobre el `template_def` congelado del job (ver `_con_override` en
 * jobs.py, que tiene la lista espejo de esto).
 *
 * Además de la caja y el estilo van los campos de CONTENIDO. Sin ellos,
 * cambiar la variable de un cuadro en el preview se veía en pantalla y no
 * salía en el archivo.
 *
 * `segments: null` es "volver a modo simple" — distinto de no mandar el
 * campo, que es "no lo toqué".
 */
export interface ComponentOverride {
  id: string;
  base_bounds?: ComponentBounds;
  style?: Partial<ComponentStyle>;
  segments?: TextSegment[] | null;
  variable?: string | null;
  static_value?: string | null;
  transform?: TextTransform;
  vinculado_a?: string | null;
  image_data?: string | null;
  image_ext?: string | null;
  /**
   * El cuerpo de letra lo eligió una persona en el campo "Tamaño (pt)".
   *
   * Viaja explícito desde el 14/09/2026. El backend lo deducía de que el
   * override trajera `style.font_size`, y como `setStyle` manda el objeto
   * `style` ENTERO, tocar la negrita o un color lo marcaba igual -- y con esa
   * marca el export aplasta el cuerpo de todos los segmentos del cuadro al de
   * la caja. Ver aplicar_overrides en backend/app/services/cenefas/jobs.py.
   */
  _manual_font_override?: boolean;
  /** El cuadro se eliminó revisando la cenefa (ver sacarCuadros en lib/cenefas/overrides.ts). */
  eliminado?: boolean;
}

export type RuleOperator =
  | "equals"
  | "not_equals"
  | "greater_than"
  | "less_than"
  | "contains"
  | "is_empty"
  | "is_not_empty"
  /**
   * Largo del TEXTO, no su valor numérico. `greater_than` compara 1599 > 3
   * como números y da verdadero para cualquier precio; estos cuentan
   * caracteres, que es con lo que se declara el cuerpo de un precio.
   */
  | "length_greater_than"
  | "length_less_than";

/**
 * `set_font_size` reemplaza al achique automático, eliminado el 14/09/2026.
 * Aquel medía el texto contra la caja y los vecinos y decidía solo; dependía
 * de métricas de fuente, geometría y ancho de papel, o sea de tres cosas que
 * había que replicar idénticas acá para que el preview no mintiera -- y no se
 * replicaban. Una condición sobre el largo del texto da lo mismo en Python que
 * en TypeScript, así que la divergencia deja de ser posible.
 *
 * `set_width` (08/10/2026) es lo mismo para el ANCHO de la caja, en cm: nació
 * por el cuadro del código, que con un grupo unificado adentro ("504891 -
 * 504893 - 514453") se partía hacia abajo y pisaba la descripción. La caja
 * crece desde su centro (pedido de Ivan) y, si matchean varias, gana la más
 * ancha -- el espejo de "gana la más chica" en el cuerpo. Solo para el cuadro
 * entero, nunca para un pedazo.
 */
export type RuleAction = "show" | "hide" | "set_font_size" | "set_width";

export interface RuleCondition {
  field?: string;
  operator: RuleOperator | "and" | "or" | "not";
  value?: string | number;
  conditions?: RuleCondition[];
  condition?: RuleCondition;
}

export interface CenefaRule {
  id: string;
  name: string;
  target_component_id: string;
  /**
   * Índice del segmento al que apunta la regla, dentro de `segments` del
   * cuadro. Sin esto, la regla apunta al CUADRO ENTERO (el caso de siempre).
   *
   * Existe para condicionar un pedazo de un texto compuesto sin tocar el
   * resto: la palabra "unidad" al lado del precio, que solo corresponde
   * cuando la cenefa es de una categoría unificada. En un cuadro aparte
   * quedaba desalineada del precio; con una regla sobre el cuadro, ocultarla
   * se llevaba puesto también al precio.
   */
  target_segment_index?: number;
  condition: RuleCondition;
  /** `value`: el cuerpo en pt para `set_font_size`, el ancho en cm para `set_width`. */
  action: { type: RuleAction; value?: number };
  /**
   * Regla que impone el sistema, no una persona. El backend la vuelve a
   * poner en cada guardado, en cada import y en cada generación (ver
   * `reglas_fijas.py`), así que borrarla acá no la borra: reaparece.
   *
   * Por eso se muestra sin botón de borrar y no se puede editar. Ofrecer un
   * botón que no hace nada sería peor que no ofrecerlo — y esconderla del
   * todo es justamente lo que había que evitar: la razón de que estas reglas
   * vivan en el panel, y no adentro del motor, es que se entienda de dónde
   * sale cada cosa (criterio de Ivan, 17/09/2026).
   */
  bloqueada?: boolean;
}

export interface CenefaVariable {
  name: string;
  type: "text" | "price" | "number" | "image_url" | "boolean";
  required: boolean;
  csv_column: string;
  default_value?: string;
}

/** Aviso de auto-corrección al importar un PPTX (ver _autocorregir_geometria
 * en pptx_importer.py) — misma forma que CenefaRevisionItem, pero es un
 * "ya se corrigió esto", no un pendiente. Solo viaja en la respuesta de
 * POST /import-pptx, nunca en una plantilla ya guardada. */
export interface CenefaImportWarning {
  nivel: "alto" | "medio" | "info";
  tipo: string;
  titulo: string;
  detalle: string;
  sugerencia: string;
  detalle_datos?: { variable?: string | null; [key: string]: unknown };
}

export interface CenefaTemplate {
  version: string;
  name: string;
  master_format: string;
  formats: string[];
  variables: CenefaVariable[];
  components: CenefaComponent[];
  rules: CenefaRule[];
  /**
   * Formas del PPTX fuente (por `_source_shape_id`) de cuadros eliminados. El
   * render las saca de la hoja antes de copiarla; sin esto la forma original
   * seguiría impresa aunque el cuadro ya no esté en `components`.
   */
  formas_eliminadas?: number[];
  /** Solo presente en la respuesta de POST /import-pptx. */
  import_warnings?: CenefaImportWarning[];
  /**
   * EL PAPEL: cuánto mide la hoja de esta plantilla, medido del PPTX que se
   * importó (`prs.slide_width/height`).
   *
   * Hasta el 22/09/2026 este número se leía al importar y se tiraba: se
   * guardaba `master_format`, que es una ETIQUETA. El preview entonces sacaba
   * el tamaño de una tabla de formatos y, si el contenido no le entraba,
   * agrandaba la hoja hasta que entrara -- así un cuadro fuera del papel se
   * veía adentro y salía cortado de la impresora.
   *
   * No lo leas directo: usá `papelDeLaPlantilla()` de lib/cenefas/formatosDeHoja.ts,
   * que es la única puerta y el espejo de `hoja_de_definicion()` del backend.
   */
  hoja?: {
    ancho_cm: number;
    alto_cm: number;
    origen?: string;
    formato_declarado?: string | null;
    /** Si el formato se pudo reconocer por el tamaño del slide, al importar. */
    formato_reconocido?: boolean | null;
  } | null;
}

/**
 * Un cuadro cuya TINTA se imprime FUERA del papel. Ver `detectar_desbordes` en
 * component_renderer.py.
 *
 * Se mide la tinta y no la caja declarada a propósito: los diseños usan cajas
 * mucho más anchas que la hoja para que el precio quede centrado tenga 2 o 5
 * dígitos, y marcarlas daría un aviso por cartel que nadie leería.
 *
 * Viene UNO por cuadro y lado, con su peor caso de toda la corrida: el backend
 * mira TODAS las filas del Excel (`detectar_desbordes_del_lote`), así que el
 * mismo cuadro saliéndose en 30 filas llega como un aviso con `filas: 30`.
 */
export interface AvisoDesborde {
  component_id: string;
  lado: "izquierda" | "derecha" | "arriba" | "abajo";
  /** Cuántos centímetros se pasa del borde. */
  cm: number;
  /** El costado es el que CORTA el texto al imprimir. */
  corta_texto: boolean;
  font_size?: number;
  texto?: string;
  /** [ancho, alto] del papel contra el que se midió. */
  hoja_cm?: [number, number];
  /** En cuántas filas del Excel pasa. */
  filas?: number;
  /** La fila del peor caso; 1 es la primera del Excel. */
  fila?: number;
}

/**
 * Un cuadro cuyo texto se imprime ENCIMA de otro. Ver `detectar_solapes` en
 * component_renderer.py y el comentario de `avisos_solape` en CenefaJob.
 *
 * Viene UNO por par de cuadros, con su peor caso de toda la corrida: desde el
 * 20/09/2026 el backend mira TODAS las filas del Excel y no solo la primera
 * (`detectar_solapes_del_lote`), así que el mismo choque repetido en 30 filas
 * llega como un aviso con `filas: 30`, no como 30 avisos.
 */
export interface AvisoSolape {
  component_id: string;
  contra_id:    string;
  area_cm2:     number;
  font_size?:   number;
  texto?:       string;
  /** En cuántas filas del Excel pasa este choque. */
  filas?:       number;
  /** La fila del peor caso; 1 es la primera del Excel. */
  fila?:        number;
}

/** Una cenefa dentro de un lote: un Excel contra una plantilla. */
export interface CenefaLoteItem {
  job_id?: string;
  id?: string;
  excel: string;
  template: string;
  template_id?: string;
  status?: string;
  format?: string;
  row_count?: number | null;
  template_def?: CenefaTemplate;
  preview_product?: Record<string, string>;
  preview_products?: Record<string, string>[];
  slot_bands?: string[][];
  avisos_solape?: AvisoSolape[];
  avisos_desborde?: AvisoDesborde[];
  hoja?: { ancho_cm: number; alto_cm: number; origen?: string };
  validation_report?: { error?: string } | null;
  /** Una persona confirmó que esta corrida salió bien (decide la retención del archivo). */
  verificado?: boolean;
  /** Revisión del Excel contra esta plantilla, antes de confirmar. Nunca bloquea. */
  revision?: CenefaRevisionItem[];
}

/** Un hallazgo de la revisión previa: qué va a salir mal y cómo arreglarlo. */
export interface CenefaRevisionItem {
  nivel: "alto" | "medio" | "info";
  tipo: string;
  titulo: string;
  detalle: string;
  sugerencia: string;
}

/** Un lote: todas las cenefas que se pidieron juntas. */
export interface CenefaLote {
  lote_id: string;
  /** running | preview | done | parcial | error */
  status: string;
  total: number;
  cenefas: CenefaLoteItem[];
}

/** Un "mundo" de cenefas. Son datos, no código: se crean desde la UI. */
export interface CenefaDestino {
  slug: string;
  /** De qué mundo de la plataforma es (lib/mundos.ts). */
  mundo?: string;
  nombre: string;
  descripcion: string;
  icono: string;
  color: string;
  /**
   * Si el trabajo de este mundo se valoriza en el informe de produccion.
   * Redexpres y el mundo de pruebas van en false: pasan por el motor pero no
   * son trabajo facturable.
   */
  cobrable?: boolean;
  /** Cenefas hechas antes de que el job registrara el mundo (declaradas). */
  cenefas_previas?: number;
}

export interface CenefaTemplateRecord {
  id: string;
  name: string;
  formats: string[];
  category?: string | null;
  is_builtin: boolean;
  created_at: string;
  updated_at: string;
  definition?: CenefaTemplate;
}

export interface CenefaFormat {
  id: string;
  label: string;
  /** La CELDA: lo que ocupa UNA cenefa, en cm. Es lo que se escala entre formatos. */
  width_cm: number;
  height_cm: number;
  /** El PAPEL que sale de la impresora, en cm. Para 3xA4 es una A4 entera
   *  aunque la celda sea una franja de 9,9. Es lo que hay que mostrarle a la
   *  persona como "el tamaño del formato". */
  papel_cm?: { ancho: number; alto: number };
  slots: number;
  slot_cols: number;
  slot_rows: number;
}

export interface CenefaJobIssue {
  row: number;
  product: string;
  type: string;
  detail: string;
}

export interface CenefaJob {
  id: string;
  status: "pending" | "running" | "preview" | "done" | "error";
  format: string;
  export_type: string;
  // Solo presente cuando el job se generó desde una plantilla del equipo
  // (no builtin_slug ni template_upload) — decide si tiene sentido ofrecer
  // "guardar estos cambios en la plantilla" al confirmar (ver PreviewStep).
  template_id?: string | null;
  row_count?: number;
  error_count: number;
  created_at: string;
  completed_at?: string;
  missing_vars?: string[];
  errors?: CenefaJobIssue[];
  warnings?: CenefaJobIssue[];
  validation_summary?: {
    total: number;
    correct: number;
    with_warnings: number;
    critical_errors: number;
    status: "ok" | "warning" | "error";
  };
  // Solo presente cuando status === "error" (ver _job_to_dict en cenefas_v2.py)
  validation_report?: { error?: string };
  // Solo en el listado del Historial (GET /jobs, _para_el_historial, H-202):
  // qué Excel y qué plantilla eran, el lote y su tipo de cenefa para retomar
  // una «Esperando confirmación», por qué falló una en «Error» y si es de
  // quien mira (solo esa se puede retomar).
  excel?: string | null;
  template?: string | null;
  lote_id?: string | null;
  categoria?: string | null;
  motivo?: string | null;
  es_mia?: boolean;
  // Solo presentes cuando status === "preview" (ver PreviewStep)
  template_def?: CenefaTemplate;
  preview_product?: Record<string, string>;
  // Solo presentes cuando el template es multi-banda (ej. 3xA4) — ver
  // _detect_slot_bands en component_renderer.py y su uso en _job_to_dict.
  // slot_bands[i] = ids de componentes que le corresponden al producto
  // preview_products[i].
  slot_bands?: string[][];
  preview_products?: Record<string, string>[];
  /**
   * Cuadros cuyo texto se va a imprimir ENCIMA de otro, para esta fila.
   *
   * Hasta el 14/09/2026 el motor no avisaba de esto: los achicaba solo hasta
   * despejar. Ese achique se eliminó (ver `set_font_size` en RuleAction), así
   * que el choque ahora se muestra y lo resuelve una persona poniéndole una
   * regla de tamaño al cuadro que invade. Ver `detectar_solapes`.
   */
  avisos_solape?: AvisoSolape[];
  /** Cuadros cuya tinta se imprime FUERA del papel. Ver `detectar_desbordes`. */
  avisos_desborde?: AvisoDesborde[];
  /** El papel contra el que se midió el desborde, en cm. */
  hoja?: { ancho_cm: number; alto_cm: number; origen?: string };
}

export interface ValidationReport {
  total: number;
  errors: { row: number; product: string; type: string; detail: string }[];
  warnings: { row: number; product: string; type: string; detail: string }[];
  status: "ok" | "warning" | "error";
}

// Una cenefa mía de las últimas 24 horas que todavía se puede bajar
// (GET /tools/cenefas/v2/mias, H-201). Sin nada del Excel ni del archivo.
export interface CenefaMia {
  job_id: string;
  // null = una cenefa suelta; si no, el lote con el que se pidió.
  lote_id: string | null;
  plantilla: string | null;
  excel: string | null;
  formato: string;
  completed_at: string;
  // Cuándo se borra el archivo (completed_at + retención).
  vence_at: string;
}
