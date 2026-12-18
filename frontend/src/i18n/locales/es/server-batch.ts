/**
 * Spanish text for the messages of the batch apply flow written by the backend and the runner.
 * Merged into `serverEs` by `server.ts`.
 */
export const serverBatchEs: Record<string, string> = {
  'A batch of applications is in progress. Wait for it to finish or stop it.':
    'Hay un lote de candidaturas en curso. Espera a que termine o detenlo.',
  'Choose the CV to apply with.': 'Elige el CV con el que aplicar.',
  'An application for "{title}" at {company} is already in progress or submitted through another link.':
    'Ya hay una candidatura a «{title}» en {company} en curso o enviada desde otro enlace.',
  'Choose between 1 and {max} jobs.': 'Elige entre 1 y {max} ofertas.',
  'the maximum minutes are below the minimum': 'los minutos máximos son inferiores a los mínimos',
  'Alert not found': 'No se encuentra el aviso',
  'That batch is no longer active.': 'Ese lote ya no está activo.',
  'That application is not waiting for your decision.': 'Esa candidatura no espera tu decisión.',
  'That application does not need your attention.': 'Esa candidatura no requiere tu atención.',
  'That application cannot be skipped now.': 'Esa candidatura no puede omitirse ahora.',
  'The agent is applying to this job. Wait for it to finish.': 'El agente está aplicando a esta oferta. Espera a que termine.',
  'The daily limit for {portal} has been reached. The batch resumes tomorrow, or raise the limit to continue today.':
    'Se ha alcanzado el límite diario de {portal}. El lote se reanuda mañana; para continuar hoy, aumenta el límite.',
  'Apply to this job again from its application.': 'Vuelve a aplicar a esta oferta desde su candidatura.',
  'Only skipped applications or those that need your attention can be removed.':
    'Solo pueden quitarse las candidaturas omitidas o las que requieren tu atención.',
  'The local runner stopped while applying. Check on the portal whether the application was sent.':
    'El ejecutor local se detuvo mientras aplicaba. Comprueba en el portal si la candidatura se envió.',
  'The portal did not show a confirmation after submitting. Check whether the application was sent.':
    'El portal no mostró ninguna confirmación tras el envío. Comprueba si la candidatura se envió.',
  'Check the post for how to submit your application.': 'Consulta en la publicación cómo enviar tu candidatura.',
  'The agent could not complete the application.': 'El agente no pudo completar la candidatura.',
  'The local runner was stopped.': 'El ejecutor local se detuvo.',
  'This application was not authorised for submission.':'Esta candidatura no estaba autorizada para su envío.',
  'Prepared by an earlier version without being sent. Finish it in the browser and mark it as sent, or remove it.':
    'Preparada por una versión anterior sin enviarse. Termínala en el navegador y márcala como enviada, o quítala.',
}
