/** Asks the browser for permission. Called only when the person turns the option on. */
export async function askNotificationPermission(): Promise<NotificationPermission | 'unsupported'> {
  if (typeof Notification === 'undefined') return 'unsupported'
  return Notification.permission === 'default' ? Notification.requestPermission() : Notification.permission
}

/** Shows a Web Notification when the window is not in focus and the permission is granted. */
export function showWebNotification(text: string): void {
  if (typeof Notification === 'undefined' || Notification.permission !== 'granted' || document.hasFocus()) return
  try {
    new Notification('Job Hunter', { body: text })
  } catch {
    // Some browsers only allow notifications from a service worker.
  }
}
