import { createClient } from '@supabase/supabase-js'
import { publicEnv } from '../config/env'

// Configured for a future authorized integration. The mock screens never call this client.
export const supabase =
  publicEnv.VITE_SUPABASE_URL && publicEnv.VITE_SUPABASE_ANON_KEY
    ? createClient(publicEnv.VITE_SUPABASE_URL, publicEnv.VITE_SUPABASE_ANON_KEY)
    : null
