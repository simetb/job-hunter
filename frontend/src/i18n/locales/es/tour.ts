import type { tour } from '../en/tour'

export const tourEs: Partial<typeof tour> = {
  'tour.guide': 'Guía',
  'tour.guideTitle': 'Realizar la visita guiada de la aplicación',
  'tour.dialog': 'Visita guiada',
  'tour.counter': 'Paso {current} de {total}',
  'tour.back': 'Anterior',
  'tour.next': 'Siguiente',
  'tour.skip': 'Omitir visita',
  'tour.done': 'Finalizar',

  'tour.language.title': 'Idioma de la interfaz',
  'tour.language.text': 'Seleccione aquí inglés o español. El cambio se aplica de inmediato y se conserva.',
  'tour.ai.title': 'Asistente de IA',
  'tour.ai.text':
    'Seleccione la IA que realiza el trabajo: Claude Code, Codex o un proveedor externo mediante su API. Ninguna es obligatoria.',
  'tour.titles.title': 'Puestos y ubicaciones',
  'tour.titles.text':
    'Indique los puestos que busca y los lugares donde trabajaría. Ambos datos son necesarios para iniciar una búsqueda.',
  'tour.portals.title': 'Portales y empresas',
  'tour.portals.text':
    'Las ofertas se buscan en estos portales de empleo y en las páginas de empleo de las empresas que añada. Puede editar ambas listas en Configuración o solicitar recomendaciones a la IA.',
  'tour.search.title': 'Buscar ofertas',
  'tour.search.text':
    'Desde aquí se guardan las preferencias y se inicia la búsqueda. También puede activar la opción de notificación junto a este botón para recibir un aviso al terminar.',
  'tour.results.title': 'Resultados',
  'tour.results.text':
    'Aquí se muestran las ofertas encontradas, con su adecuación a su perfil. Desde cada una puede evaluarla o preparar una candidatura.',
  'tour.evaluate.title': 'Evaluar una oferta',
  'tour.evaluate.text':
    'Pegue el enlace o la descripción de cualquier oferta que haya encontrado por su cuenta y la IA valorará su adecuación a su perfil.',
  'tour.applications.title': 'Candidaturas',
  'tour.applications.text':
    'Las candidaturas pueden prepararse una a una o por lotes. Puede revisar cada oferta antes del envío o continuar sin interrupciones y revisar el resultado después.',
  'tour.documents.title': 'CV y perfil',
  'tour.documents.text':
    'Suba sus CV y mantenga su perfil actualizado. La IA se basa únicamente en esta información y nunca inventa experiencia.',
  'tour.settings.title': 'Configuración',
  'tour.settings.text':
    'Configure la IA externa, los portales, las empresas, el navegador y las comprobaciones de la instalación.',
  'tour.start.title': 'Primeros pasos',
  'tour.start.text':
    'Esta sección comprueba que todo está listo. Sigue disponible desde Configuración, y esta guía puede repetirse en cualquier momento con el botón Guía.',
}
