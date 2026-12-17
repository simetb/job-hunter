const ENLACE = /(https:\/\/[^\s<>«»"()]*[^\s<>«»"().,;:]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)/

/** Medio para postular que indica una publicación, con los correos y las webs enlazados. */
export function ComoAplicar({ texto }: { texto: string }) {
  return (
    <p className="max-w-prose text-sm leading-relaxed break-words">
      <span className="font-medium">Cómo postular: </span>
      {/* Al dividir por un grupo, los enlaces quedan en las posiciones impares. */}
      {texto
        ? texto.split(ENLACE).map((parte, i) =>
            i % 2 ? (
              <a
                key={i}
                href={parte.startsWith('https://') ? parte : `mailto:${parte}`}
                target={parte.startsWith('https://') ? '_blank' : undefined}
                rel="noopener noreferrer"
                className="text-acento underline underline-offset-4"
              >
                {parte}
              </a>
            ) : (
              parte
            ),
          )
        : 'la publicación no lo indica.'}
    </p>
  )
}
