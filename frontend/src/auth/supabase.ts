import { createClient } from '@supabase/supabase-js'
import { publicEnv } from '../config/env'

// The public demo and mock mode never initialize the hosted auth client.
export const supabase =
  publicEnv.VITE_DATA_MODE === 'live' && publicEnv.VITE_SUPABASE_URL && publicEnv.VITE_SUPABASE_ANON_KEY
    ? createClient(publicEnv.VITE_SUPABASE_URL, publicEnv.VITE_SUPABASE_ANON_KEY, {
        auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false },
      })
    : null
