const ONBOARDING_KEY = 'onboarding_seen'

export function hasSeenOnboarding(): boolean {
  return localStorage.getItem(ONBOARDING_KEY) === '1'
}

export function markSeen() {
  localStorage.setItem(ONBOARDING_KEY, '1')
}

