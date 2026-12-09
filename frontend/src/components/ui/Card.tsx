import type { ReactNode } from 'react'
import { cn } from '../../utils/cn'

type CardProps = {
  title?: string
  description?: string
  children?: ReactNode
  className?: string
}

export function Card({ title, description, children, className }: CardProps) {
  return (
    <section
      className={cn(
        'flex flex-col rounded-2xl border border-line bg-panel p-5 shadow-sm',
        className,
      )}
    >
      {title || description ? (
        <header className={children ? 'mb-4' : undefined}>
          {title ? <h2 className="text-base font-semibold tracking-tight">{title}</h2> : null}
          {description ? <p className="mt-1 text-sm leading-relaxed text-muted">{description}</p> : null}
        </header>
      ) : null}
      <div className="flex flex-1 flex-col">{children}</div>
    </section>
  )
}
