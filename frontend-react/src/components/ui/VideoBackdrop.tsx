import { useEffect, useRef, useSyncExternalStore } from 'react'
import { usePreferences } from '../../lib/preferences'

export type Scene = 'login' | 'dashboard' | 'upload' | 'workspace' | 'settings' | 'onboarding'

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')

function subscribe(notify: () => void) {
  reducedMotion.addEventListener('change', notify)
  return () => reducedMotion.removeEventListener('change', notify)
}

const savesData = () =>
  (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData === true

/** Decorative looping scene that fills its positioned parent. Shows only the
 * poster when the student prefers less motion, is saving data, or turned
 * background motion off; plays only while on screen. */
export function VideoBackdrop({ scene, className = '' }: { scene: Scene; className?: string }) {
  const ref = useRef<HTMLVideoElement>(null)
  const { motion } = usePreferences()
  const reduced = useSyncExternalStore(subscribe, () => reducedMotion.matches)
  const still = !motion || reduced || savesData()
  const look = `absolute inset-0 size-full object-cover ${className}`

  useEffect(() => {
    const video = ref.current
    if (!video) return
    const observer = new IntersectionObserver(([entry]) => {
      // play() rejects when the browser blocks autoplay; the poster stays up.
      if (entry.isIntersecting) video.play().catch(() => {})
      else video.pause()
    })
    observer.observe(video)
    return () => observer.disconnect()
  }, [still])

  if (still) return <img src={`/media/${scene}.webp`} alt="" className={look} />
  return (
    <video
      ref={ref}
      aria-hidden
      tabIndex={-1}
      muted
      loop
      playsInline
      preload="none"
      poster={`/media/${scene}.webp`}
      src={`/media/${scene}.mp4`}
      className={look}
    />
  )
}
