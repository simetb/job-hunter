import type { en } from '../en'
import { coreEs } from './core'
import { documentsEs } from './documents'
import { searchEs } from './search'

/** Typed as a partial of the English shape: unknown keys fail the build, missing ones fall back to English. */
export const es: Partial<typeof en> = { ...coreEs, ...searchEs, ...documentsEs }
