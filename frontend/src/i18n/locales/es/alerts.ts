import type { alerts } from '../en/alerts'

export const alertsEs: Partial<typeof alerts> = {
  'alerts.region': 'Notificaciones',
  'alerts.dismiss': 'Descartar la notificación',
  'alerts.dismissAll': 'Descartar las {count} notificaciones',
  'alerts.search_finished': 'La búsqueda de empleo ha terminado. Ofertas encontradas: {count}.',
  'alerts.search_failed': 'La búsqueda de empleo ha fallado. Consulta el panel de progreso para ver los detalles.',
  'alerts.batch_needs_attention': 'La candidatura a {job} en {company} requiere tu atención: {reason}',
  'alerts.batch_daily_limit': 'Se ha alcanzado el límite diario de {limit} candidaturas en {portal}.',
  'alerts.batch_finished': 'El lote de candidaturas ha terminado. Enviadas: {sent}. Omitidas: {skipped}. Sin enviar: {failed}.',
  'alerts.notifyOnSearchFinish': 'Avisarme cuando termine la búsqueda',
  'alerts.permissionDenied': 'El navegador ha bloqueado las notificaciones. Permítelas en la configuración del sitio para recibirlas.',
}
