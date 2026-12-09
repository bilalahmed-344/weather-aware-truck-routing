import { useState, type FormEvent } from 'react'
import { Button } from '../../../components/ui/Button'
import { Input } from '../../../components/ui/Input'
import { Select } from '../../../components/ui/Select'
import {
  CHECKPOINT_INTERVALS,
  type AnalysisRequest,
  type CheckpointIntervalMiles,
} from '../../../types/analysis'

const FORECAST_WINDOW_MS = 48 * 60 * 60 * 1000

type JourneyFormProps = {
  submitting?: boolean
  onSubmit: (request: AnalysisRequest) => void
}

type FormValues = {
  origin: string
  destination: string
  departureAt: string
  loadWeightLb: string
  checkpointIntervalMiles: string
}

type FormErrors = Partial<Record<keyof FormValues, string>>

function nextHourLocalValue(): string {
  const date = new Date()
  date.setMinutes(0, 0, 0)
  date.setHours(date.getHours() + 1)
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:00`
}

function isCheckpointInterval(value: number): value is CheckpointIntervalMiles {
  return CHECKPOINT_INTERVALS.some((interval) => interval === value)
}

function validate(values: FormValues): { errors: FormErrors; request?: AnalysisRequest } {
  const errors: FormErrors = {}
  const origin = values.origin.trim()
  const destination = values.destination.trim()

  if (!origin) errors.origin = 'Enter an origin.'
  if (!destination) errors.destination = 'Enter a destination.'
  if (origin && destination && origin.toLowerCase() === destination.toLowerCase()) {
    errors.destination = 'Destination must be different from the origin.'
  }

  const departure = new Date(values.departureAt)
  if (!values.departureAt || Number.isNaN(departure.getTime())) {
    errors.departureAt = 'Enter a departure date and time.'
  } else if (departure.getTime() < Date.now() - 60_000) {
    errors.departureAt = 'Departure time has already passed.'
  } else if (departure.getTime() > Date.now() + FORECAST_WINDOW_MS) {
    errors.departureAt = 'Departure must be within the next 48 hours.'
  }

  const loadWeightLb = Number(values.loadWeightLb)
  if (!values.loadWeightLb.trim() || !Number.isFinite(loadWeightLb)) {
    errors.loadWeightLb = 'Enter a load weight in pounds.'
  } else if (loadWeightLb <= 0) {
    errors.loadWeightLb = 'Load weight must be greater than zero.'
  } else if (loadWeightLb > 100_000) {
    errors.loadWeightLb = 'Load weight must be 100,000 lb or less.'
  }

  const interval = Number(values.checkpointIntervalMiles)
  if (!isCheckpointInterval(interval)) {
    errors.checkpointIntervalMiles = 'Choose a checkpoint interval of 10, 25, or 50 miles.'
  }

  if (Object.keys(errors).length > 0 || !isCheckpointInterval(interval)) {
    return { errors }
  }

  return {
    errors,
    request: {
      origin,
      destination,
      departureAt: departure.toISOString(),
      loadWeightLb,
      checkpointIntervalMiles: interval,
    },
  }
}

export function JourneyForm({ submitting = false, onSubmit }: JourneyFormProps) {
  const [values, setValues] = useState<FormValues>({
    origin: 'Chicago, IL',
    destination: 'Detroit, MI',
    departureAt: nextHourLocalValue(),
    loadWeightLb: '25000',
    checkpointIntervalMiles: '25',
  })
  const [errors, setErrors] = useState<FormErrors>({})

  function update(field: keyof FormValues, value: string) {
    setValues((current) => ({ ...current, [field]: value }))
    setErrors((current) => ({ ...current, [field]: undefined }))
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const result = validate(values)
    setErrors(result.errors)
    if (result.request) onSubmit(result.request)
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={handleSubmit} noValidate>
      <Input
        label="Origin"
        name="origin"
        value={values.origin}
        error={errors.origin}
        disabled={submitting}
        autoComplete="off"
        onChange={(event) => update('origin', event.target.value)}
        required
      />
      <Input
        label="Destination"
        name="destination"
        value={values.destination}
        error={errors.destination}
        disabled={submitting}
        autoComplete="off"
        onChange={(event) => update('destination', event.target.value)}
        required
      />
      <Input
        label="Departure"
        type="datetime-local"
        name="departureAt"
        value={values.departureAt}
        hint="Must fall within the next 48 hours."
        error={errors.departureAt}
        disabled={submitting}
        onChange={(event) => update('departureAt', event.target.value)}
        required
      />
      <Input
        label="Load weight"
        type="number"
        name="loadWeightLb"
        inputMode="numeric"
        min={1}
        max={100000}
        step={1}
        value={values.loadWeightLb}
        hint="Pounds. Wind limits get stricter above 30,000 and 40,000 lb."
        error={errors.loadWeightLb}
        disabled={submitting}
        onChange={(event) => update('loadWeightLb', event.target.value)}
        required
      />
      <Select
        label="Checkpoint interval"
        name="checkpointIntervalMiles"
        value={values.checkpointIntervalMiles}
        hint="Weather is sampled at this spacing along each route."
        error={errors.checkpointIntervalMiles}
        disabled={submitting}
        options={CHECKPOINT_INTERVALS.map((interval) => ({
          value: String(interval),
          label: `${interval} miles`,
        }))}
        onChange={(event) => update('checkpointIntervalMiles', event.target.value)}
        required
      />
      <Button type="submit" className="w-full" disabled={submitting}>
        {submitting ? 'Comparing routes' : 'Compare routes'}
      </Button>
    </form>
  )
}
