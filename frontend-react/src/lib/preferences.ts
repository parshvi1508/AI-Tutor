import { useSyncExternalStore } from 'react'

export const LEARNING_LEVELS = ['beginner', 'intermediate', 'advanced'] as const
export type LearningLevel = (typeof LEARNING_LEVELS)[number]

/** Saved in this browser only; the API has no preferences endpoint. */
export interface Preferences {
  level: LearningLevel
  voice: boolean
  speed: number
  motion: boolean
}

const listeners = new Set<() => void>()
let cached: Preferences | null = null

function read(): Preferences {
  const level = localStorage.getItem('learning_level') as LearningLevel
  return {
    level: LEARNING_LEVELS.includes(level) ? level : 'intermediate',
    voice: localStorage.getItem('voice_enabled') !== 'false',
    speed: Number(localStorage.getItem('voice_speed')) || 1,
    motion: localStorage.getItem('background_motion') !== 'false',
  }
}

export function getPreferences(): Preferences {
  cached ??= read()
  return cached
}

export function savePreferences(change: Partial<Preferences>) {
  const next = { ...getPreferences(), ...change }
  localStorage.setItem('learning_level', next.level)
  localStorage.setItem('voice_enabled', String(next.voice))
  localStorage.setItem('voice_speed', String(next.speed))
  localStorage.setItem('background_motion', String(next.motion))
  cached = next
  listeners.forEach((notify) => notify())
}

function subscribe(notify: () => void) {
  listeners.add(notify)
  return () => listeners.delete(notify)
}

export const usePreferences = () => useSyncExternalStore(subscribe, getPreferences)
