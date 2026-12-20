import { ArrowLeft, ArrowRight } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { Button } from '../components/ui/Button'
import { markSeen } from '../lib/onboarding'
import { usePreferences } from '../lib/preferences'

interface Slide {
  heading: string
  accent: string
  body: string
  video: string
}

const SLIDES: Slide[] = [
  {
    heading: 'Every page holds a',
    accent: 'new universe.',
    body: 'Bring your curiosity. Discover a better way to understand.',
    video: '/media/onboarding-1.mp4',
  },
  {
    heading: 'Your books. Your',
    accent: 'learning universe.',
    body: 'Bring your prescribed textbooks and turn them into a space where every concept makes sense.',
    video: '/media/onboarding-2.mp4',
  },
  {
    heading: 'Questions are',
    accent: 'always welcome.',
    body: 'Type your questions or use your voice. ELYRA is ready to explore concepts with you.',
    video: '/media/onboarding-3.mp4',
  },
  {
    heading: 'Make every',
    accent: 'concept click.',
    body: 'Explore clear explanations grounded in your textbook, with references to the original pages.',
    video: '/media/onboarding-4.mp4',
  },
]

function SlideVideo({ src, active }: { src: string; active: boolean }) {
  const ref = useRef<HTMLVideoElement>(null)
  const { motion } = usePreferences()
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const poster = src.replace('.mp4', '.webp')
  const still = !motion || reduced

  useEffect(() => {
    if (!ref.current || still) return
    if (active) {
      ref.current.currentTime = 0
      ref.current.play().catch(() => {})
    } else {
      ref.current.pause()
    }
  }, [active, still])

  if (still) return <img src={poster} alt="" className="size-full rounded-3xl object-cover" />
  return (
    <video
      ref={ref}
      aria-hidden
      muted
      loop
      playsInline
      preload="none"
      poster={poster}
      src={src}
      className="size-full rounded-3xl object-cover"
    />
  )
}

function Dots({ count, current, onChange }: { count: number; current: number; onChange: (i: number) => void }) {
  return (
    <div className="flex items-center gap-2" role="tablist" aria-label="Slide">
      {Array.from({ length: count }, (_, i) => (
        <button
          key={i}
          role="tab"
          aria-selected={i === current}
          aria-label={`Slide ${i + 1}`}
          onClick={() => onChange(i)}
          className={`rounded-full transition-all duration-300 ${
            i === current ? 'h-3 w-8 bg-violet' : 'size-3 bg-violet/30 hover:bg-violet/50'
          }`}
        />
      ))}
    </div>
  )
}

export function OnboardingPage() {
  const navigate = useNavigate()
  const [index, setIndex] = useState(0)
  const total = SLIDES.length + 1

  const finish = useCallback(() => {
    markSeen()
    navigate('/', { replace: true })
  }, [navigate])

  const skip = useCallback(() => {
    markSeen()
    navigate('/', { replace: true })
  }, [navigate])

  const isFinal = index === SLIDES.length

  return (
    <main className="flex min-h-dvh flex-col bg-gradient-to-br from-[#f3eef9] via-[#f8f5ee] to-[#fdf0ec]">
      {/* Header */}
      <header className="flex items-center justify-between px-6 py-5 sm:px-10">
        <Brand />
        <button
          type="button"
          onClick={skip}
          className="text-sm font-medium text-muted transition hover:text-ink"
        >
          Skip introduction
        </button>
      </header>

      {/* Slide content */}
      <div className="flex flex-1 flex-col justify-center px-6 pb-6 sm:px-10">
        {!isFinal ? (
          <div className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-8 lg:grid-cols-2 lg:gap-12">
            {/* Text */}
            <div className="max-w-lg animate-enter">
              <h1 className="font-display text-4xl leading-[1.1] sm:text-5xl xl:text-6xl">
                {SLIDES[index].heading}{' '}
                <em className="text-violet">{SLIDES[index].accent}</em>
              </h1>
              <p className="mt-5 max-w-md text-lg text-muted">
                {SLIDES[index].body}
              </p>
            </div>

            {/* Video */}
            <div className="relative mx-auto aspect-[4/3] w-full max-w-md overflow-hidden rounded-3xl shadow-lift lg:max-w-none">
              {SLIDES.map((slide, i) => (
                <div
                  key={i}
                  className={`absolute inset-0 transition-opacity duration-500 ${
                    i === index ? 'opacity-100' : 'opacity-0 pointer-events-none'
                  }`}
                >
                  <SlideVideo src={slide.video} active={i === index} />
                </div>
              ))}
            </div>
          </div>
        ) : (
          /* Final slide */
          <div className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-8 lg:grid-cols-2 lg:gap-12">
            <div className="relative mx-auto aspect-[4/3] w-full max-w-md overflow-hidden rounded-3xl shadow-lift lg:max-w-none">
              <SlideVideo src="/media/onboarding-5.mp4" active={isFinal} />
            </div>
            <div className="animate-enter text-center lg:text-left">
              <h1 className="font-display text-4xl leading-[1.1] sm:text-5xl xl:text-6xl">
                Ready to discover more?
              </h1>
              <p className="mt-4 text-lg text-muted">Your learning universe awaits.</p>
              <Button size="lg" variant="accent" onClick={finish} className="mt-8 text-lg!">
                Start your learning journey <ArrowRight aria-hidden className="size-5" />
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Footer nav */}
      <footer className="flex items-center justify-between px-6 pb-6 sm:px-10">
        <Button
          variant="ghost"
          onClick={() => setIndex((i) => Math.max(0, i - 1))}
          disabled={index === 0}
        >
          <ArrowLeft aria-hidden className="size-4" /> Back
        </Button>
        <Dots count={total} current={index} onChange={setIndex} />
        {!isFinal ? (
          <Button onClick={() => setIndex((i) => i + 1)}>
            Next <ArrowRight aria-hidden className="size-4" />
          </Button>
        ) : (
          <div className="w-20" />
        )}
      </footer>
    </main>
  )
}
