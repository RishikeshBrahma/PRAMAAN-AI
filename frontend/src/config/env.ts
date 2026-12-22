import type { PublicEnv } from './public-env'
// Vite validates this allowlisted configuration before serving or building.
declare const __PUBLIC_CONFIG__: PublicEnv
export const publicEnv = __PUBLIC_CONFIG__
