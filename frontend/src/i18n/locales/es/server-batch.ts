/**
 * Spanish text for the messages of the batch apply flow written by the backend and the runner.
 * Merged into `serverEs` by `server.ts`.
 */
export const serverBatchEs: Record<string, string> = {
  'A batch of applications is in progress. Wait for it to finish or stop it.':
    'Hay un lote de candidaturas en curso. Espere a que termine o deténgalo.',
  'Choose the CV to apply with.': 'Elija el CV con el que aplicar.',
  'That batch is no longer active.': 'Ese lote ya no está activo.',
  'That application is not waiting for your decision.': 'Esa candidatura no espera su decisión.',
  'That application does not need your attention.': 'Esa candidatura no requiere su atención.',
  'That application cannot be skipped now.': 'Esa candidatura no puede omitirse ahora.',
  'The agent is applying to this job. Wait for it to finish.': 'El agente está aplicando a esta oferta. Espere a que termine.',
  'The daily limit for {portal} has been reached. The batch resumes tomorrow, or raise the limit to continue today.':
    'Se ha alcanzado el límite diario de {portal}. El lote se reanuda mañana; para continuar hoy, aumente el límite.',
  'Apply to this job again from its application.': 'Vuelva a aplicar a esta oferta desde su candidatura.',
  'Only skipped applications or those that need your attention can be removed.':
    'Solo pueden quitarse las candidaturas omitidas o las que requieren su atención.',
  'The local runner stopped while applying. Check on the portal whether the application was sent.':
    'El ejecutor local se detuvo mientras aplicaba. Compruebe en el portal si la candidatura se envió.',
  'This application was not authorised for submission.': 'Esta candidatura no estaba autorizada para su envío.',
  'Prepared by an earlier version without being sent. Finish it in the browser and mark it as sent, or remove it.':
    'Preparada por una versión anterior sin enviarse. Termínela en el navegador y márquela como enviada, o quítela.',
}
