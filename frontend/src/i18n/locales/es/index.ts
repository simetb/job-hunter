import type { en } from '../en'
import { alertsEs } from './alerts'
import { aiChoiceEs } from './aiChoice'
import { collapseEs } from './collapse'
import { coreEs } from './core'
import { documentsEs } from './documents'
import { searchEs } from './search'
import { tourEs } from './tour'
import { batchEs } from './batch'

/** Typed as a partial of the English shape: unknown keys fail the build, missing ones fall back to English. */
export const es: Partial<typeof en> = { ...coreEs, ...searchEs, ...documentsEs, ...collapseEs, ...tourEs, ...aiChoiceEs, ...alertsEs, ...batchEs }
