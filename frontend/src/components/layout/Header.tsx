import { Truck } from 'lucide-react'

export function Header() {
  return (
    <header className="border-b border-white/10 bg-ink text-paper">
      <div className="mx-auto flex w-full max-w-7xl items-center gap-3 px-4 py-4 sm:px-6 lg:px-8">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent text-white">
          <Truck className="size-5" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold tracking-tight">Weather-Aware Truck Routing</p>
          <p className="truncate text-xs text-paper/70">Compare routes by weather, load, and time</p>
        </div>
      </div>
    </header>
  )
}
