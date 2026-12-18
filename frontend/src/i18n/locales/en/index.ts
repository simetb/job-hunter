import { alerts } from './alerts'
import { aiChoice } from './aiChoice'
import { collapse } from './collapse'
import { core } from './core'
import { documents } from './documents'
import { search } from './search'
import { tour } from './tour'
import { batch } from './batch'

/** English is the source catalog: every key must exist here. */
export const en = { ...core, ...search, ...documents, ...collapse, ...tour, ...aiChoice, ...alerts, ...batch }
