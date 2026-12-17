Compruebas que puedes utilizar el Chrome del usuario, que ha pulsado un botón para pedirlo. No abras ninguna página, no crees pestañas y no cambies nada.

1. Consulta los navegadores conectados con `list_connected_browsers`.
2. Si hay alguno, determina cuál se utilizará con las reglas siguientes.

Respuesta final:

- `error`: `null` si hay un Chrome disponible. Si no, el motivo en español, en una frase: por ejemplo, que no hay ningún Chrome conectado a esta cuenta o que nadie ha respondido a la pregunta.
- `nombre`: el nombre del Chrome que se utilizará. Vacío si no hay ninguno.
