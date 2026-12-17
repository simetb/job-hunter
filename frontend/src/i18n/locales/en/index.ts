import { core } from './core'
import { documents } from './documents'
import { search } from './search'

/** English is the source catalog: every key must exist here. */
export const en = { ...core, ...search, ...documents }
