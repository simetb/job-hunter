
---

## Herramientas de esta ejecución

Solo dispones de `abrir_pagina`, que devuelve el texto y los enlaces de una página. Lo que se diga antes sobre otras herramientas se sustituye por esto:

- No hay ningún buscador. Para encontrar ofertas, abre la página de búsqueda del propio portal con el puesto y la ubicación en la dirección; en LinkedIn, `https://www.linkedin.com/jobs/search?keywords=…&location=…`, con el país en inglés (`Spain`, no `España`). Comprueba en el título del listado que corresponde a la ubicación pedida; si no, corrige la dirección. Si no conoces la de un portal, abre su portada y sigue sus enlaces.
- La herramienta `esperar` no existe: ante un límite de peticiones (429), `abrir_pagina` espera y reintenta por su cuenta.
- Utiliza solo enlaces que aparezcan en las páginas que hayas abierto. Las ofertas con un enlace que no estuviera en ellas se descartan.
- Puedes abrir un máximo de 40 páginas.
- No anuncies lo que vas a hacer sin hacerlo: un mensaje sin llamadas a la herramienta se toma como la respuesta final.
