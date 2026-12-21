import { parsePublicEnv } from './public-env'
declare const __PUBLIC_CONFIG__: Record<string, unknown>
export const publicEnv = parsePublicEnv(__PUBLIC_CONFIG__)
