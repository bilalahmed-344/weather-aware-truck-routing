import { EmptyState } from '../components/common/EmptyState'
import { ErrorState } from '../components/common/ErrorState'
import { LoadingState } from '../components/common/LoadingState'
import { Card } from '../components/ui/Card'
import { JourneyForm } from '../features/route-search/components/JourneyForm'
import { useRouteAnalysis } from '../features/route-search/hooks/useRouteAnalysis'
import { RouteComparison } from '../features/route-results/components/RouteComparison'
import { MapPanel } from '../features/weather-map/components/MapPanel'
import { cn } from '../utils/cn'

export function DashboardPage() {
  const { status, result, selectedRouteId, errorMessage, submit, selectRoute, retry } =
    useRouteAnalysis()

  return (
    <div className="grid min-w-0 items-start gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
      <Card title="Trip details" className="min-w-0">
        <JourneyForm submitting={status === 'loading'} onSubmit={(request) => void submit(request)} />
      </Card>

      <Card
        title="Routes"
        description={
          result && status !== 'error'
            ? undefined
            : 'Recommended route, checkpoints, and the forecast corridor.'
        }
        className="min-h-128 min-w-0"
      >
        {status === 'loading' && !result ? <LoadingState label="Comparing routes" /> : null}
        {status === 'error' ? (
          <ErrorState
            title="Analysis failed"
            message={errorMessage ?? 'The route analysis could not be completed.'}
            onRetry={retry}
          />
        ) : null}
        {result && status !== 'error' ? (
          <div
            className={cn(
              'flex flex-col gap-4',
              status === 'loading' && 'pointer-events-none opacity-60',
            )}
          >
            <MapPanel
              analysis={result}
              selectedRouteId={selectedRouteId}
              onSelect={selectRoute}
            />
            <RouteComparison
              analysis={result}
              selectedRouteId={selectedRouteId}
              onSelect={selectRoute}
            />
          </div>
        ) : null}
        {status === 'idle' ? (
          <EmptyState
            title="No trip yet"
            description="Submit a journey to compare three routes, their risk, and arrival weather."
          />
        ) : null}
      </Card>
    </div>
  )
}
