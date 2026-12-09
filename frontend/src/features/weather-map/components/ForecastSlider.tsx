import { useId } from 'react'
import { FORECAST_HOURS } from '../../../types/analysis'
import { formatForecastHour } from '../../../utils/format'

type ForecastSliderProps = {
  hour: number
  departureAt: string
  onChange: (hour: number) => void
}

export function ForecastSlider({ hour, departureAt, onChange }: ForecastSliderProps) {
  const inputId = useId()
  const valueText = formatForecastHour(departureAt, hour)

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <label htmlFor={inputId} className="text-sm font-medium text-ink">
          Forecast hour
        </label>
        <p className="text-right text-sm text-ink">{valueText}</p>
      </div>
      <input
        id={inputId}
        type="range"
        min={0}
        max={FORECAST_HOURS}
        step={1}
        value={hour}
        aria-valuemin={0}
        aria-valuemax={FORECAST_HOURS}
        aria-valuenow={hour}
        aria-valuetext={valueText}
        onChange={(event) => onChange(Number(event.target.value))}
        className="h-2 w-full cursor-pointer accent-accent"
      />
      <div className="flex justify-between text-xs text-muted" aria-hidden>
        <span>0 h</span>
        <span>24 h</span>
        <span>48 h</span>
      </div>
    </div>
  )
}
