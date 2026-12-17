## Evaluación a partir de un enlace

El candidato ha encontrado esta oferta por su cuenta y quiere saber si le conviene. Solo conoces su enlace, así que además de analizarla tienes que extraer sus datos. Estas reglas prevalecen sobre las anteriores:

- Si hay un bloque `<texto_de_la_oferta>`, lo ha copiado el candidato: úsalo como la oferta completa y no abras ninguna página.
- Si no lo hay, abre el enlace con las reglas de espera y reintento indicadas. Si no consigues leer la descripción, no trabajes con suposiciones: pon en `error` el motivo concreto en una frase y deja el resto con valores vacíos.
- Si el enlace no es de una oferta o publicación de empleo concreta, indícalo también en `error`.

La respuesta tiene tres campos:

- `error`: cadena vacía si has podido leer la oferta.
- `oferta`: los datos que consten, sin deducir los demás.
  - `empresa`: la que contrata, o cadena vacía si no se indica.
  - `modalidad`: `null` si no se indica.
  - `salario_minimo` y `salario_maximo`: importe bruto anual en la moneda del candidato; `null` si no está publicado o está en otra moneda. Si es mensual, conviértelo.
  - `fecha_publicacion`: `AAAA-MM-DD`, o `null`.
  - `tecnologias`: hasta 10 habilidades, herramientas o conocimientos principales, en pocas palabras cada uno.
  - `como_aplicar`: solo si es una publicación de LinkedIn, el medio que indica para postular; en otro caso, cadena vacía.
  - `activa`: `false` si consta que está cerrada o caducada, `true` si admite solicitudes y `null` si no se sabe.
- `analisis`: el análisis descrito más arriba.
