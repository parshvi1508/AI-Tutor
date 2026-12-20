import { Check, FileText, FileUp, Loader2, Sparkles, X } from 'lucide-react'
import { useState, type DragEvent, type ReactNode } from 'react'
import { Button, ButtonLink, IconButton } from '../components/ui/Button'
import { Notice } from '../components/ui/Feedback'
import { VideoBackdrop } from '../components/ui/VideoBackdrop'
import { checkDocument, useUpload } from '../features/library/useUpload'
import type { DocumentStatus } from '../lib/types'

function DropZone({ onFile }: { onFile: (file: File) => void }) {
  const [over, setOver] = useState(false)
  function drop(e: DragEvent) {
    e.preventDefault()
    setOver(false)
    if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0])
  }
  return (
    <label
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={`relative flex cursor-pointer flex-col items-center rounded-3xl border-2 border-dashed px-6 py-12 text-center transition duration-200 has-focus-visible:outline-2 has-focus-visible:outline-offset-4 has-focus-visible:outline-violet ${
        over ? 'border-violet bg-lavender/25' : 'border-ink/25 bg-paper hover:border-violet'
      }`}
    >
      <span className="flex size-14 items-center justify-center rounded-2xl bg-lavender/40">
        <FileUp aria-hidden className="size-7" strokeWidth={1.5} />
      </span>
      <span className="mt-4 text-lg font-semibold">{over ? 'Drop it here' : 'Choose a PDF, JPG, PNG or TIFF'}</span>
      <span className="mt-1 text-sm text-muted">or drag one onto this box. Up to 100 MB and 500 pages.</span>
      <input
        type="file"
        accept=".pdf,.jpg,.jpeg,.png,.tif,.tiff"
        className="sr-only"
        onChange={(e) => {
          if (e.target.files?.[0]) onFile(e.target.files[0])
          e.target.value = ''
        }}
      />
    </label>
  )
}

type StepState = 'todo' | 'active' | 'done'

function Step({ state, title, children }: { state: StepState; title: string; children?: ReactNode }) {
  const look = { todo: 'border-2 border-ink/20', active: 'bg-lavender/50', done: 'bg-lime' }[state]
  return (
    <li aria-current={state === 'active' ? 'step' : undefined} className="flex gap-4">
      <span aria-hidden className={`mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full ${look}`}>
        {state === 'active' && <Loader2 className="size-4 animate-spin" />}
        {state === 'done' && <Check className="size-4" strokeWidth={3} />}
      </span>
      <div className="min-w-0 flex-1 pb-6">
        <p className={`font-semibold ${state === 'todo' ? 'text-muted' : ''}`}>{title}</p>
        {children && <div className="mt-0.5 text-sm text-muted">{children}</div>}
      </div>
    </li>
  )
}

/** Only stages the API actually reports: the page count appears once reading
 * finishes, and the status turns `completed` once indexing does. */
function Progress({
  uploading,
  status,
  reconnecting,
}: {
  uploading: number | null
  status: DocumentStatus | null
  reconnecting: boolean
}) {
  const sent = uploading === null
  const pages = status?.total_pages
  const ready = status?.status === 'completed'
  const percent = Math.round((uploading ?? 1) * 100)
  return (
    <ol aria-live="polite">
      <Step state={sent ? 'done' : 'active'} title={sent ? 'Uploaded' : `Uploading, ${percent}%`}>
        {!sent && (
          <progress value={percent} max={100} aria-label="Upload progress" className="mt-2 h-2 w-full accent-violet" />
        )}
      </Step>
      <Step
        state={!sent ? 'todo' : pages || ready ? 'done' : 'active'}
        title={pages ? `Read ${pages} ${pages === 1 ? 'page' : 'pages'}` : 'Reading the pages'}
      >
        {sent && !pages && !ready && 'Scanned pages take longer than digital text.'}
      </Step>
      <Step state={ready ? 'done' : pages ? 'active' : 'todo'} title={ready ? 'Ready for questions' : 'Preparing it for questions'}>
        {reconnecting && 'Reconnecting. Your textbook is still being processed.'}
      </Step>
    </ol>
  )
}

export function UploadPage() {
  const { documentId, uploading, status, error, setError, reconnecting, upload, uploadSample, reset } = useUpload()
  const [file, setFile] = useState<File | null>(null)
  const working = uploading !== null || documentId !== null
  const failed = status?.status === 'failed'
  const unclear = status?.low_confidence_pages ?? 0

  function choose(next: File) {
    const problem = checkDocument(next)
    setError(problem ?? '')
    setFile(problem ? null : next)
  }
  function startOver() {
    setFile(null)
    reset()
  }

  return (
    <div className="grid min-h-full lg:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)]">
      <div className="relative min-h-44 overflow-hidden bg-mint lg:order-last lg:min-h-0">
        <VideoBackdrop scene="upload" className="object-[60%_center]" />
      </div>
      <div className="mx-auto w-full max-w-xl animate-enter space-y-6 px-5 py-8 sm:px-8 lg:my-auto lg:py-12">
        <div>
          <h1 className="font-display text-4xl leading-tight sm:text-5xl">
            Bring your textbook. Let's make it understandable.
          </h1>
          <p className="mt-3 text-muted">
            ELYRA reads every page, then answers your questions and shows the pages it used.
          </p>
        </div>

        {error && <Notice>{error}</Notice>}

        {!working && !file && (
          <>
            <DropZone onFile={choose} />
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-mint px-5 py-4">
              <p className="text-sm">
                <strong className="font-semibold">No textbook nearby?</strong> Try a three-page sample on algorithms.
              </p>
              <Button variant="secondary" size="sm" onClick={uploadSample}>
                <Sparkles aria-hidden className="size-4" /> Use the sample
              </Button>
            </div>
          </>
        )}

        {!working && file && (
          <div className="rounded-3xl border border-line bg-paper p-5 shadow-card">
            <div className="flex items-center gap-3">
              <span className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-peach/40">
                <FileText aria-hidden className="size-6" strokeWidth={1.5} />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{file.name}</p>
                <p className="text-sm text-muted">{Math.max(0.1, file.size / 1024 / 1024).toFixed(1)} MB</p>
              </div>
              <IconButton label="Remove file" onClick={() => setFile(null)}>
                <X aria-hidden className="size-5" />
              </IconButton>
            </div>
            <Button size="lg" className="mt-5 w-full" onClick={() => void upload(file)}>
              Upload and start reading
            </Button>
          </div>
        )}

        {working && !failed && (
          <div className="rounded-3xl border border-line bg-paper p-6 shadow-card">
            <Progress uploading={uploading} status={status} reconnecting={reconnecting} />
            {status?.status === 'completed' && (
              <div className="space-y-3">
                {unclear > 0 && (
                  <p className="rounded-xl bg-peach/25 px-4 py-3 text-sm">
                    {unclear === 1 ? '1 page was' : `${unclear} pages were`} hard to read, so answers from there may be
                    less reliable. A clearer scan would help.
                  </p>
                )}
                <ButtonLink to={`/chat/${documentId}`} size="lg" className="w-full">
                  Start asking questions
                </ButtonLink>
                <Button variant="ghost" className="w-full" onClick={startOver}>
                  Add another textbook
                </Button>
              </div>
            )}
            {uploading === null && status?.status !== 'completed' && (
              <p className="text-sm text-muted">
                You can leave this page. Your textbook will appear in your library when it is ready.
              </p>
            )}
          </div>
        )}

        {failed && (
          <div className="space-y-4">
            <Notice>
              <strong className="font-semibold">This textbook could not be read.</strong>
              <p className="mt-1">{status.error_message || 'The file may be damaged or protected.'}</p>
            </Notice>
            <Button onClick={startOver}>Choose another file</Button>
          </div>
        )}
      </div>
    </div>
  )
}
