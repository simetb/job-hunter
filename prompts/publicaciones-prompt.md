## Publicaciones de LinkedIn

Muchas vacantes se anuncian en el muro de una empresa o de un reclutador y no llegan a los portales. Encuentra las de los puestos y ubicaciones de las preferencias. Estas reglas se suman a las anteriores y prevalecen en las publicaciones.

**Cómo encontrarlas.** Usa las dos vías:

1. **Buscador.** Combina cada puesto, sus nombres equivalentes y la ubicación con las expresiones de estos mensajes: «estamos buscando», «buscamos», «estamos contratando», «únete a nuestro equipo», «envía tu CV», «vacante», «#empleo», «hiring». Prueba primero con `site:linkedin.com/posts` y, si no da resultados, sin `site:` y con las palabras «publicación LinkedIn».
2. **Muro de las empresas.** Abre su página pública, `https://www.linkedin.com/company/<identificador>`, que muestra las publicaciones recientes con su enlace y antigüedad. Pide a la herramienta el texto de todas, con su enlace exacto, y quédate con las que anuncien vacantes.
   - Si `empresas` tiene elementos, revisa el muro de todas antes que ningún otro.
   - Si está vacía, elige entre 5 y 8 que contraten esos puestos en esas ubicaciones: empresas del sector y consultoras de selección.
   - Averigua el identificador con el buscador («<empresa> <país> LinkedIn company») y comprueba al abrir la página que es la empresa y el país correctos: muchas comparten nombre. Si no la encuentras tras dos intentos, sigue con la siguiente e indícalo en `resumen`.

**Cuáles valen.**

- Solo las que anuncian una vacante concreta, con un puesto identificable. Descarta las de personas que buscan trabajo, las felicitaciones por incorporaciones, los consejos, los cursos y las campañas de empleo sin puesto.
- Abre cada candidata para leer su texto completo. Si no se abre, inclúyela solo si el muro o el buscador muestran su enlace y el texto que anuncia la vacante, e indícalo en `motivo_compatibilidad`.
- Descarta las que digan que el proceso está cerrado o la vacante cubierta.
- Si el mensaje enlaza a una oferta de un portal que también estás revisando, incluye solo la oferta.
- Suelen dar pocos datos. Que no consten el salario, la modalidad o el nivel no las descarta por sí solo, salvo que las preferencias lo exijan; explica en `motivo_compatibilidad` qué falta por confirmar.

**Campos.**

- `url`: el enlace exacto de la publicación, `https://…linkedin.com/posts/…-activity-<número>-…`, copiado de tus herramientas. Nunca el de la empresa o la persona, ni uno construido por ti.
- `id`: `linkedin-` y el número de la publicación.
- `empresa`: la que contrata. Si una consultora no la revela, «Confidencial, a través de <consultora o autor>».
- `fecha_publicacion`: la aplicación la calcula a partir del enlace. Descarta las que superen con claridad `antiguedad_maxima_dias`.
- `como_aplicar`: una frase con el medio exacto que indica la publicación: correo y asunto, enlace, o mensaje a su autor, con su nombre. Copia literalmente los correos y enlaces. Si no lo indica, dilo.

No escribas a nadie, no comentes ni reacciones, y no incluyas datos de contacto que la publicación no ofrezca para postular.
