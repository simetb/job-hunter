import type { aiChoice } from '../en/aiChoice'

export const aiChoiceEs: Partial<typeof aiChoice> = {
  'aiChoice.checking': 'Comprobando qué IA están disponibles…',
  'aiChoice.none': 'Todavía no hay ninguna IA configurada.',
  'aiChoice.noneLink': 'Configurar una IA en Primeros pasos',
  'aiChoice.addAnother': 'Añadir otra IA',
  'aiChoice.notConfigured': '{provider} está seleccionada, pero ya no está configurada. Elija otra IA o vuelva a configurarla en Primeros pasos.',
  'aiChoice.setUpAgain': 'Configurar {provider} de nuevo',
}
