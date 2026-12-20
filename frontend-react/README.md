# ELYRA web app

React 19, TypeScript, Vite, Tailwind CSS v4 and React Router.

## Run it

```sh
npm install
npm run dev
npm run lint
npm run build
```

`VITE_API_URL` sets the API address. Put it in `.env.development.local` for
local work and in the Vercel project settings for production.

## Structure

```
src/
  components/ui/      Reusable controls with no knowledge of the app
  components/         App frame, sign-in guard, error boundary, brand
  features/library/   Textbook list, upload and processing status
  features/chat/      Conversation, answers, sources, chapters
  features/voice/     Recording, transcription, reading aloud
  lib/                API client, auth, streaming parser, preferences
  pages/              One file per route, composed from the above
```

Dependencies point one way: `pages` use `features`, `features` use
`components/ui` and `lib`, and `components/ui` imports nothing from `features`.
The one exception is `lib/auth.tsx`, which clears saved conversations on
sign-out.

| Route | Page |
|---|---|
| `/login` | Sign in or create an account |
| `/` | Next step, recent questions, library |
| `/learn` | Opens the most recently used textbook |
| `/upload` | Upload; `?document=<id>` resumes the progress view |
| `/chat/:documentId` | Chapters, conversation, source page; `?voice` prompts for speech |
| `/settings` | Level, voice, motion, account |

## Where state lives

| State | Owner |
|---|---|
| Signed-in user | `AuthProvider`, read with `useAuth()` |
| Textbooks | `LibraryProvider`, read with `useLibrary()` |
| Level, voice, speed, motion | `lib/preferences.ts`, read with `usePreferences()` |
| One conversation | `useChat(documentId)`, saved to this browser |
| Upload in progress | `useUpload()`, with the document id in the URL |

## Shared components

| Component | Main props |
|---|---|
| `Button` | `variant` (primary, accent, secondary, ghost, danger), `size` (sm, md, lg), `loading`, and any button attribute |
| `ButtonLink` | `to`, `variant`, `size` |
| `IconButton` | `label` (required, becomes the accessible name) |
| `Notice` | `children`, `onRetry?` |
| `EmptyState` | `icon`, `title`, `children`, `action?` |
| `Skeleton`, `PageSpinner` | `className`, `label` |
| `ConfirmDialog` | `title`, `confirmLabel`, `onConfirm` (async), `onClose` |
| `Switch` | `label`, `hint?`, `checked`, `onChange` |
| `RadioCards` | `legend`, `options`, `value`, `onChange` (generic over the value type) |
| `VideoBackdrop` | `scene`, `className?` |

```tsx
<Button variant="accent" loading={saving} onClick={save}>
  Save
</Button>

{confirming && (
  <ConfirmDialog
    title="Delete this textbook?"
    confirmLabel="Delete textbook"
    onConfirm={() => remove(id)} // a rejection is shown inside the dialog
    onClose={() => setConfirming(false)}
  >
    This cannot be undone.
  </ConfirmDialog>
)}

<section className="relative isolate overflow-hidden">
  <VideoBackdrop scene="dashboard" className="-z-10" />
  <h1>Text over video needs a dark layer between the two</h1>
</section>
```

## Conventions

- Call the API through `lib/api.ts`. It refreshes an expired session once and
  turns failures into an `ApiError` with a message a student can read.
- Every view that loads data handles four states: loading, empty, error, ready.
- Show only progress the API reports. The upload view has no invented steps.
- Use the colour names in `index.css`, not hex values. Use `violet` for text
  accents, because `lavender` is too light to read on ivory.
- Speech is always editable before it is sent, and a voice failure never hides
  the text answer.
- `VideoBackdrop` falls back to a still image for reduced motion, data saving,
  or the setting in the app. Put new clips in `public/media` as a compressed
  `.mp4` with a matching `.webp` poster.
- Markdown and equation rendering is loaded with the first answer. Keep it out
  of the main bundle.
