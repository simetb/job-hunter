import type { documents } from '../en/documents'

export const documentsEs: Partial<typeof documents> = {
  // Applications
  'applications.stage.ready': 'Preparada',
  'applications.stage.submitted': 'Enviada',
  'applications.stage.interview': 'Entrevista',
  'applications.stage.offer': 'Oferta',
  'applications.progress': 'Progreso',
  'applications.cv': 'CV: {name}',
  'applications.pendingData': 'Datos pendientes de completar:',
  'applications.awaitingCv': 'La IA ha creado un CV para esta oferta. Revísalo antes de continuar.',
  'applications.viewCv': 'Ver CV',
  'applications.approve': 'Aprobar y continuar',
  'applications.discard': 'Descartar propuesta',
  'applications.readyPost': 'Envía tu CV por el medio indicado y marca la propuesta como enviada.',
  'applications.readyJob': 'Revisa la solicitud en Chrome, envíala y márcala aquí como enviada.',
  'applications.notSubmitted': 'Sin enviar',
  'applications.removeFromQueueLabel': 'Quitar de la cola {title}',
  'applications.removeFromQueue': 'Quitar de la cola',
  'applications.changeCv': 'Cambiar CV',
  'applications.prepareAgain': 'Preparar de nuevo',
  'applications.viewPost': 'Ver publicación en {portal}',
  'applications.viewJob': 'Ver en {portal}',
  'applications.log': 'Registro ({count})',
  'applications.empty':
    'Todavía no hay propuestas. Selecciona una o varias ofertas en «Resultados»: Claude abrirá cada solicitud en tu Chrome, adjuntará el CV y se detendrá antes de enviarla.',
  'applications.count.submitted': 'Enviadas',
  'applications.count.interview': 'En entrevista',
  'applications.count.offer': 'Con oferta',
  'applications.count.rejected': 'Rechazadas',
  'applications.section': 'Propuestas aplicadas',
  'applications.awaitingMany': 'Hay {count} CV esperando tu aprobación.',
  'applications.approveAll': 'Aprobar los {count}',

  // ApplyDialog
  'applyDialog.title.one': 'Aplicar a 1 oferta',
  'applyDialog.title.other': 'Aplicar a {count} ofertas',
  'applyDialog.cvLegend': 'CV que se utilizará',
  'applyDialog.default': 'Utilizar el CV por defecto',
  'applyDialog.defaultDesc':
    '«{name}», excepto en las ofertas que ya dispongan de un CV propio o en las que se haya seleccionado otro.',
  'applyDialog.noCv': 'No hay ningún CV disponible.',
  'applyDialog.create': 'Crear un CV para cada oferta',
  'applyDialog.createDesc':
    'La IA lo adapta a cada oferta con los datos de tu perfil. Requiere más tiempo y consume más cuota.',
  'applyDialog.needsProfile': 'Requiere tu perfil profesional. Complétalo en «CV y perfil».',
  'applyDialog.improve': 'Maximizar antes la compatibilidad',
  'applyDialog.improveMax': 'Disponible para un máximo de {max} ofertas.',
  'applyDialog.improveDesc':
    'La IA analiza las ofertas y te pregunta una sola vez por lo que falta en tu perfil. Después crea un CV para cada una. Es la opción que más cuota consume.',
  'applyDialog.reviewLegend': 'Revisión de los CV',
  'applyDialog.askApproval': 'Solicitar mi aprobación',
  'applyDialog.askApprovalDesc': 'Cada CV espera en «Propuestas aplicadas» hasta que lo apruebes.',
  'applyDialog.noApproval': 'Continuar sin aprobación',
  'applyDialog.noApprovalDesc': 'Claude adjunta cada CV en cuanto está creado.',
  'applyDialog.note':
    'Claude completa las solicitudes de los portales en tu Chrome y se detiene antes de enviarlas. En las publicaciones, se muestra el medio indicado para postular. El envío final siempre lo realizas tú.',
  'applyDialog.cancel': 'Cancelar',
  'applyDialog.continue': 'Continuar',
  'applyDialog.apply': 'Aplicar',

  // Browser
  'browser.heading': 'Chrome para aplicar',
  'browser.chosen': 'Las solicitudes se abren en «{name}».',
  'browser.unchosen':
    'Si tu cuenta de Claude tiene varios Chrome conectados, se te pedirá que elijas uno la primera vez que apliques.',
  'browser.forget': 'Elegir otro la próxima vez',

  // Companies
  'companies.heading': 'Empresas de interés',
  'companies.intro':
    'Se buscan primero sus vacantes: en los portales, en su página de empleo y, si se incluyen las publicaciones, en su muro de LinkedIn. También se muestran ofertas de otras empresas.',
  'companies.noCareers': 'Sin página de empleo',
  'companies.removeLabel': 'Quitar {name}',
  'companies.remove': 'Quitar',
  'companies.company': 'Empresa',
  'companies.careers': 'Página de empleo (opcional)',
  'companies.careersPlaceholder': 'careers.empresa.com',
  'companies.add': 'Añadir',
  'companies.max': 'Se ha alcanzado el máximo de {max} empresas. Elimina una para añadir otra.',
  'companies.duplicate': 'Esa empresa ya está en la lista.',
  'companies.recommendedHeading': 'Empresas recomendadas',
  'companies.recommendedIntro':
    'La IA busca en internet qué empresas contratan {titles} en {locations}, y localiza su página de empleo.',
  'companies.fallbackTitles': 'tus puestos',
  'companies.fallbackLocations': 'tus ubicaciones',
  'companies.recommendAgain': 'Volver a recomendar',
  'companies.recommend': 'Recomendar empresas',
  'companies.addAll': 'Añadir las {count}',
  'companies.searching': 'Buscando empresas',
  'companies.outdated':
    'Estas recomendaciones son para {titles} en {locations}. Has cambiado la búsqueda desde entonces.',
  'companies.openings': 'Con vacantes recientes de este tipo de puesto.',
  'companies.noOpenings': 'Sin vacantes recientes confirmadas.',
  'companies.added': 'Añadida',
  'companies.addLabel': 'Añadir {name}',

  // CvReview
  'cvReview.noCoverage':
    'Añade tu perfil y repite la revisión para saber qué experiencia falta en este CV.',
  'cvReview.coverage': 'Expresa el {percent} de la experiencia relevante de tu perfil.',
  'cvReview.omissions': 'Experiencia no reflejada',
  'cvReview.improvements': 'Mejoras',
  'cvReview.discrepancies': 'No coincide con tu perfil',

  // CvSelector
  'cvSelector.generated': '{name} (creado con IA)',

  // Documents
  'documents.profile.heading': 'Perfil profesional',
  'documents.profile.intro':
    'Trayectoria profesional completa en Markdown: puestos con fechas, proyectos, herramientas, logros, formación, idiomas y contacto. Es la base para crear los CV y analizar tu compatibilidad con cada oferta.',
  'documents.profile.completeHint':
    'Completa la información pendiente de tu perfil con los datos de un CV o con un breve cuestionario.',
  'documents.profile.createHint': 'La IA puede redactar tu perfil a partir de un CV o de un breve cuestionario.',
  'documents.profile.createHintWithCv':
    'La IA puede redactar tu perfil a partir de un CV o de un breve cuestionario, que también tiene en cuenta los CV ya subidos.',
  'documents.profile.completeFromPdf': 'Completar desde un CV en PDF',
  'documents.profile.createFromPdf': 'Crear desde un CV en PDF',
  'documents.profile.completeWithQuestions': 'Completar con preguntas',
  'documents.profile.createWithQuestions': 'Crear con preguntas',
  'documents.profile.saveFirst': 'Guarda antes los cambios del perfil.',
  'documents.profile.placeholder':
    '# Nombre y apellidos\n\n## Experiencia\n\n### Puesto, empresa (2021 a 2024)\n- Responsabilidad o logro, herramientas utilizadas y resultado obtenido',
  'documents.profile.save': 'Guardar perfil',
  'documents.profile.uploadMd': 'Subir archivo .md',
  'documents.profile.unsaved': 'Cambios sin guardar',
  'documents.profile.saved': 'Guardado',
  'documents.template.heading': 'Plantilla para los CV creados con IA',
  'documents.template.intro':
    'Sube un CV de referencia. Los CV creados con IA adoptarán su diseño, estructura y estilo, con los datos de tu perfil. No se copian sus datos ni se reproducen las fotos y los iconos.',
  'documents.template.change': 'Cambiar plantilla',
  'documents.template.upload': 'Subir plantilla en PDF',
  'documents.template.view': 'Ver PDF',
  'documents.template.remove': 'Quitar plantilla',
  'documents.cvs.heading': 'Mis CV',
  'documents.cvs.upload': 'Subir CV en PDF',
  'documents.cvs.createGeneral': 'Crear CV general desde el perfil',
  'documents.cvs.needsProfile': 'Para crear un CV se requiere tu perfil profesional.',
  'documents.cvs.withTemplate': 'Con el formato de «{name}»',
  'documents.cvs.creating': 'Creando el CV',
  'documents.cvs.defaultNote':
    'El CV por defecto se usa al buscar y al aplicar. El texto de los CV y del perfil se envía al proveedor de IA elegido.',
  'documents.cvs.default': 'Por defecto',
  'documents.cvs.createdByAi': 'Creado con IA el {date}',
  'documents.cvs.uploaded': 'Subido el {date}',
  'documents.cvs.warnings': 'Revisa antes de usarlo:',
  'documents.cvs.viewPdf': 'Ver PDF',
  'documents.cvs.reviewAgain': 'Repetir revisión',
  'documents.cvs.review': 'Revisar y mejorar',
  'documents.cvs.completeProfile': 'Completar mi perfil con este CV',
  'documents.cvs.createProfile': 'Crear mi perfil con este CV',
  'documents.cvs.makeDefault': 'Usar por defecto',
  'documents.cvs.removeLabel': 'Quitar {name}',
  'documents.cvs.remove': 'Quitar',
  'documents.cvs.reviewing': 'Revisando el CV',
  'documents.cvs.empty': 'Todavía no hay ningún CV.',

  // Improvement
  'improvement.heading': 'Maximizar la compatibilidad',
  'improvement.intro.single':
    'La IA pregunta por la experiencia que pide la oferta y que tu perfil no recoge. Responde solo con experiencia real: tendrás que explicarla en una entrevista.',
  'improvement.intro.multiple':
    'La IA pregunta por la experiencia que piden las ofertas y que tu perfil no recoge. Responde solo con experiencia real: tendrás que explicarla en una entrevista.',
  'improvement.target': 'Compatibilidad objetivo',
  'improvement.reached': 'Objetivo alcanzado',
  'improvement.pointsAway.one': 'A {count} punto del objetivo',
  'improvement.pointsAway.other': 'A {count} puntos del objetivo',
  'improvement.gaps': 'Requisitos sin cubrir ({count})',
  'improvement.analyzing.one': 'Analizando antes los requisitos de 1 oferta…',
  'improvement.analyzing.other': 'Analizando antes los requisitos de {count} ofertas…',
  'improvement.comparing': 'Comparando tu perfil con los requisitos',
  'improvement.retry': 'Reintentar',
  'improvement.changes': 'Cambios en tu perfil',
  'improvement.noChanges': 'Todavía no hay cambios.',
  'improvement.viewProfile': 'Ver el perfil completo',
  'improvement.finishNow': 'Puedes terminar ahora o responder antes a las preguntas pendientes.',
  'improvement.noMoreQuestions': 'No hay más preguntas: este es el máximo alcanzable con tu experiencia.',
  'improvement.approvalRequired': 'Cada CV esperará tu aprobación en «Propuestas aplicadas».',
  'improvement.approvalNotRequired': 'Las propuestas se prepararán sin esperar tu aprobación.',
  'improvement.backup': 'Se conserva una copia del perfil anterior en la carpeta de datos (profile.previous.md).',
  'improvement.saveApply.one': 'Guardar el perfil, crear el CV y aplicar',
  'improvement.saveApply.other': 'Guardar el perfil, crear {count} CV y aplicar',
  'improvement.saveCreate.one': 'Guardar el perfil y crear el CV',
  'improvement.saveCreate.other': 'Guardar el perfil y crear {count} CV',
  'improvement.saveOnly': 'Guardar solo el perfil',
  'improvement.cancel': 'Cancelar',
  'improvement.discard': 'Descartar sin guardar',

  // Interview
  'interview.q1': '¿Cuáles son tu nombre y tus datos de contacto?',
  'interview.h1':
    'Nombre y apellidos, correo, teléfono, ciudad y enlaces profesionales, como LinkedIn o un portafolio.',
  'interview.q2': '¿Cuál es tu profesión y qué tipo de puesto buscas?',
  'interview.h2': 'Una o dos frases son suficientes.',
  'interview.q3': '¿Cuál es tu trayectoria laboral?',
  'interview.h3':
    'Puesto, empresa y fechas aproximadas de cada experiencia. Los detalles se solicitan en la siguiente ronda.',
  'interview.q4': '¿Cuáles son tus principales competencias y qué herramientas utilizas?',
  'interview.h4':
    'Por ejemplo, negociación, atención al cliente, Excel, SAP o manejo de maquinaria. Distingue entre uso habitual y conocimientos básicos.',
  'interview.q5': '¿Cuál es tu formación académica?',
  'interview.h5': 'Títulos, cursos y certificaciones, con el centro y el año.',
  'interview.q6': '¿Qué idiomas dominas y con qué nivel?',
  'interview.h6': 'Incluye tu idioma materno.',
  'interview.submit': 'Enviar respuestas',
  'interview.skip': 'Omitir estas preguntas',
  'interview.progress': '{answered} de {total} respondidas. Las respuestas son opcionales.',
  'interview.reading': 'Leyendo tus datos y preparando las siguientes preguntas',
  'interview.retry': 'Reintentar',
  'interview.answersSaved': 'Tus respuestas están guardadas.',
  'interview.noMore': 'No hay más preguntas: tu perfil está listo para que lo revises.',
  'interview.draft': 'Borrador de tu perfil',
  'interview.draftNote':
    'Puedes guardarlo ya o seguir respondiendo para completarlo. Al guardar termina la entrevista y podrás corregirlo a mano.',
  'interview.replaces':
    'Sustituye a tu perfil actual, del que se conserva una copia en la carpeta de datos (profile.previous.md).',
  'interview.save': 'Guardar como mi perfil',
  'interview.discard': 'Descartar la entrevista',
  'interview.cancel': 'Cancelar',

  // ProfileDraft
  'profileDraft.reading': 'Leyendo el CV y redactando tu perfil',
  'profileDraft.title': 'Borrador de tu perfil a partir del CV',
  'profileDraft.review': 'Conviene revisar:',
  'profileDraft.after': 'Después de guardarlo podrás editarlo o completarlo con preguntas.',
  'profileDraft.merged':
    'Incluye los datos de tu perfil actual y los que aporta el CV. Se conserva una copia del anterior en la carpeta de datos (profile.previous.md).',
  'profileDraft.save': 'Guardar como mi perfil',
  'profileDraft.retry': 'Reintentar',
  'profileDraft.discard': 'Descartar',

  // Settings (portals)
  'settings.access.open': 'Sus ofertas se pueden leer sin iniciar sesión.',
  'settings.access.limited':
    'Bloquea a la IA o pide iniciar sesión: puede dar pocos resultados. Si un agente no obtiene resultados, se recomienda utilizar el otro.',
  'settings.access.unchecked': 'No se ha podido comprobar si la IA puede leer sus ofertas.',
  'settings.heading': 'Portales en los que se busca',
  'settings.removeLabel': 'Quitar {name}',
  'settings.remove': 'Quitar',
  'settings.addWebsite': 'Añadir otra web',
  'settings.websitePlaceholder': 'infojobs.net',
  'settings.add': 'Añadir',
  'settings.max': 'Se ha alcanzado el máximo de {max} portales. Elimina uno para añadir otro.',
  'settings.duplicate': 'Ese portal ya está en la lista.',
  'settings.addHint':
    'Un mayor número de portales aumenta la duración de la búsqueda y reduce las ofertas revisadas en cada uno.',
  'settings.recommendedHeading': 'Portales recomendados',
  'settings.recommendedIntro':
    'La IA busca en internet qué portales, generales y especializados, se usan para {titles} en {locations}, y comprueba si puede leer sus ofertas.',
  'settings.fallbackTitles': 'tus puestos',
  'settings.fallbackLocations': 'tus ubicaciones',
  'settings.recommendAgain': 'Volver a recomendar',
  'settings.recommend': 'Recomendar portales',
  'settings.searching': 'Buscando portales',
  'settings.outdated':
    'Estas recomendaciones son para {titles} en {locations}. Has cambiado la búsqueda desde entonces.',
  'settings.specialized': 'Especializado',
  'settings.general': 'General',
  'settings.added': 'Añadido',
  'settings.addLabel': 'Añadir {name}',
}
