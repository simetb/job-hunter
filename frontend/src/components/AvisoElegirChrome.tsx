/** Se muestra mientras Claude espera a que se elija uno de los Chrome conectados. */
export function AvisoElegirChrome({ logs }: { logs: string[] }) {
  if (!logs.at(-1)?.startsWith('[elegir]')) return null
  return (
    <p role="alert" className="border-acento max-w-prose rounded-lg border p-4 text-sm leading-relaxed">
      Tu cuenta tiene varios Chrome conectados. Pulsa «Conectar» en el que quieras utilizar: la pregunta aparece en cada
      uno y espera dos minutos. Tu elección se recordará y puedes cambiarla en «Ajustes».
    </p>
  )
}
