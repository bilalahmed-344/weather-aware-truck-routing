import { LoaderCircle } from 'lucide-react'

type LoadingStateProps = {
  label?: string
}

export function LoadingState({ label = 'Loading routes' }: LoadingStateProps) {
  return (
    <div
      role="status"
      className="flex h-full min-h-48 flex-col items-center justify-center gap-3 text-center"
    >
      <LoaderCircle className="size-5 animate-spin text-accent" aria-hidden="true" />
      <p className="text-sm text-muted">{label}</p>
    </div>
  )
}
