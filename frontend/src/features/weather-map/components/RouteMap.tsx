import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { LngLatBounds, type MapLayerMouseEvent } from 'mapbox-gl'
import Map, { Layer, NavigationControl, Popup, Source, type MapRef } from 'react-map-gl/mapbox'
import type { Checkpoint, CorridorSample, RouteOption } from '../../../types/analysis'
import { routeColor } from '../routeColors'
import { RISK_COLORS } from '../riskColors'
import { CheckpointPopupContent } from './CheckpointPopup'
import 'mapbox-gl/dist/mapbox-gl.css'

type RouteMapProps = {
  routes: RouteOption[]
  corridor: CorridorSample[]
  forecastHour: number
  selectedRouteId: string | null
  onSelect: (routeId: string) => void
}

type RouteFeatureCollection = {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: { id: string; color: string; selected: number }
    geometry: { type: 'LineString'; coordinates: [number, number][] }
  }>
}

type CheckpointFeatureCollection = {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: { checkpointId: string; routeId: string; riskLevel: string; selected: number }
    geometry: { type: 'Point'; coordinates: [number, number] }
  }>
}

type CorridorFeatureCollection = {
  type: 'FeatureCollection'
  features: Array<{
    type: 'Feature'
    properties: { id: string; risk: number }
    geometry: { type: 'Point'; coordinates: [number, number] }
  }>
}

function riskAtHour(sample: CorridorSample, hour: number): number {
  if (sample.riskByHour.length === 0) return 1
  const index = Math.min(sample.riskByHour.length - 1, Math.max(0, Math.round(hour)))
  return sample.riskByHour[index] ?? 1
}

type MapFeature = {
  layer?: { id?: string }
  properties?: Record<string, unknown>
}

const lineLayout = { 'line-cap': 'round', 'line-join': 'round' } as const

type PopupAnchor = 'top' | 'bottom' | 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right'

function popupAnchor(
  map: {
    project(lngLat: [number, number]): { x: number; y: number }
    getContainer(): HTMLElement
  },
  longitude: number,
  latitude: number,
): PopupAnchor {
  const point = map.project([longitude, latitude])
  const { clientWidth, clientHeight } = map.getContainer()
  const vertical = point.y < clientHeight * 0.45 ? 'top' : 'bottom'
  const horizontal = point.x < 150 ? '-left' : point.x > clientWidth - 150 ? '-right' : ''
  return `${vertical}${horizontal}` as PopupAnchor
}

function readFeatures(event: MapLayerMouseEvent): MapFeature[] {
  return (event.features ?? []) as MapFeature[]
}

function propertyString(feature: MapFeature, key: string): string | null {
  const value = feature.properties?.[key]
  return typeof value === 'string' ? value : null
}

function findOpenCheckpoint(
  routes: RouteOption[],
  popup: { routes: RouteOption[]; checkpointId: string; anchor: PopupAnchor } | null,
) {
  if (!popup || popup.routes !== routes) return null
  for (const route of routes) {
    const checkpoint = route.checkpoints.find((item) => item.id === popup.checkpointId)
    if (checkpoint) return { route, checkpoint, anchor: popup.anchor }
  }
  return null
}

export function RouteMap({
  routes,
  corridor,
  forecastHour,
  selectedRouteId,
  onSelect,
}: RouteMapProps) {
  const mapRef = useRef<MapRef>(null)
  const [cursor, setCursor] = useState('grab')
  const [popup, setPopup] = useState<{
    routes: RouteOption[]
    checkpointId: string
    anchor: PopupAnchor
  } | null>(null)
  const accessToken = import.meta.env.VITE_MAPBOX_ACCESS_TOKEN

  const routeData = useMemo<RouteFeatureCollection>(() => {
    const features = routes.map((route) => ({
      type: 'Feature' as const,
      properties: {
        id: route.id,
        color: routeColor(route.id),
        selected: route.id === selectedRouteId ? 1 : 0,
      },
      geometry: {
        type: 'LineString' as const,
        coordinates: route.geometry.map(
          (point) => [point.longitude, point.latitude] as [number, number],
        ),
      },
    }))

    features.sort((left, right) => left.properties.selected - right.properties.selected)
    return { type: 'FeatureCollection', features }
  }, [routes, selectedRouteId])

  const corridorData = useMemo<CorridorFeatureCollection>(() => {
    const features = corridor.map((sample) => ({
      type: 'Feature' as const,
      properties: { id: sample.id, risk: riskAtHour(sample, forecastHour) },
      geometry: {
        type: 'Point' as const,
        coordinates: [sample.longitude, sample.latitude] as [number, number],
      },
    }))
    features.sort((left, right) => left.properties.risk - right.properties.risk)
    return { type: 'FeatureCollection', features }
  }, [corridor, forecastHour])

  const checkpointData = useMemo<CheckpointFeatureCollection>(() => {
    const features = routes.flatMap((route) =>
      route.checkpoints.map((checkpoint) => ({
        type: 'Feature' as const,
        properties: {
          checkpointId: checkpoint.id,
          routeId: route.id,
          riskLevel: checkpoint.riskLevel,
          selected: route.id === selectedRouteId ? 1 : 0,
        },
        geometry: {
          type: 'Point' as const,
          coordinates: [checkpoint.longitude, checkpoint.latitude] as [number, number],
        },
      })),
    )

    features.sort((left, right) => left.properties.selected - right.properties.selected)
    return { type: 'FeatureCollection', features }
  }, [routes, selectedRouteId])

  const activeCheckpoint = findOpenCheckpoint(routes, popup)

  const coordinates = useMemo(
    () =>
      routes.flatMap((route) =>
        route.geometry.map((point) => [point.longitude, point.latitude] as [number, number]),
      ),
    [routes],
  )

  const fitToRoutes = useCallback(() => {
    const map = mapRef.current
    if (!map?.isStyleLoaded() || coordinates.length === 0) return

    const bounds = coordinates.reduce(
      (box, coordinate) => box.extend(coordinate),
      new LngLatBounds(coordinates[0], coordinates[0]),
    )
    map.fitBounds(bounds, { padding: 48, duration: 600, maxZoom: 8 })
  }, [coordinates])

  useEffect(() => {
    fitToRoutes()
  }, [fitToRoutes])

  const handleMapClick = useCallback(
    (event: MapLayerMouseEvent) => {
      const features = readFeatures(event)
      const checkpointHit = features.find((feature) => feature.layer?.id === 'checkpoints')
      if (checkpointHit) {
        const checkpointId = propertyString(checkpointHit, 'checkpointId')
        const routeId = propertyString(checkpointHit, 'routeId')
        if (checkpointId) {
          const checkpoint = routes
            .flatMap((route) => route.checkpoints)
            .find((item) => item.id === checkpointId)
          const anchor = checkpoint
            ? popupAnchor(mapRef.current ?? event.target, checkpoint.longitude, checkpoint.latitude)
            : 'bottom'
          setPopup({ routes, checkpointId, anchor })
        }
        if (routeId) onSelect(routeId)
        return
      }

      setPopup(null)
      const routeHit = features.find(
        (feature) => feature.layer?.id === 'route-lines' || feature.layer?.id === 'route-casing',
      )
      const routeId = routeHit ? propertyString(routeHit, 'id') : null
      if (routeId) onSelect(routeId)
    },
    [onSelect, routes],
  )

  if (!accessToken || accessToken === 'your_mapbox_token') {
    return (
      <div className="flex h-80 items-center justify-center rounded-xl border border-line bg-paper px-6 text-center text-sm text-muted sm:h-96">
        Set VITE_MAPBOX_ACCESS_TOKEN to show the routes.
      </div>
    )
  }

  return (
    <div className="route-map h-80 rounded-xl border border-line sm:h-96" aria-label="Route map">
      <Map
        ref={mapRef}
        mapboxAccessToken={accessToken}
        initialViewState={{ longitude: -85.4, latitude: 41.9, zoom: 5.2 }}
        mapStyle="mapbox://styles/mapbox/light-v11"
        style={{ width: '100%', height: '100%' }}
        reuseMaps
        cursor={cursor}
        interactiveLayerIds={['checkpoints', 'route-casing', 'route-lines']}
        onLoad={fitToRoutes}
        onClick={handleMapClick}
        onMouseMove={(event) => {
          const nextCursor = event.features?.length ? 'pointer' : 'grab'
          setCursor((current) => (current === nextCursor ? current : nextCursor))
        }}
      >
        <NavigationControl position="top-right" showCompass={false} />
        <Source id="corridor" type="geojson" data={corridorData}>
          <Layer
            id="corridor-heat"
            type="circle"
            paint={{
              'circle-color': [
                'step',
                ['get', 'risk'],
                RISK_COLORS.low,
                1.5,
                RISK_COLORS.moderate,
                2.5,
                RISK_COLORS.high,
                3.5,
                RISK_COLORS.severe,
                4.5,
                RISK_COLORS['no-travel'],
              ],
              'circle-radius': ['interpolate', ['linear'], ['zoom'], 5, 30, 6.5, 48, 8, 74],
              'circle-blur': 0.85,
              'circle-opacity': 0.58,
            }}
          />
        </Source>
        <Source id="routes" type="geojson" data={routeData}>
          <Layer
            id="route-casing"
            type="line"
            layout={lineLayout}
            paint={{
              'line-color': '#fffdfb',
              'line-width': ['case', ['==', ['get', 'selected'], 1], 9, 5],
              'line-opacity': 0.95,
            }}
          />
          <Layer
            id="route-lines"
            type="line"
            layout={lineLayout}
            paint={{
              'line-color': ['get', 'color'],
              'line-width': ['case', ['==', ['get', 'selected'], 1], 5, 2.5],
              'line-opacity': ['case', ['==', ['get', 'selected'], 1], 1, 0.55],
            }}
          />
        </Source>
        <Source id="checkpoints" type="geojson" data={checkpointData}>
          <Layer
            id="checkpoints"
            type="circle"
            paint={{
              'circle-color': [
                'match',
                ['get', 'riskLevel'],
                'low',
                RISK_COLORS.low,
                'moderate',
                RISK_COLORS.moderate,
                'high',
                RISK_COLORS.high,
                'severe',
                RISK_COLORS.severe,
                'no-travel',
                RISK_COLORS['no-travel'],
                '#64748b',
              ],
              'circle-radius': ['case', ['==', ['get', 'selected'], 1], 6, 4],
              'circle-stroke-color': '#fffdfb',
              'circle-stroke-width': 1.5,
              'circle-opacity': ['case', ['==', ['get', 'selected'], 1], 1, 0.8],
            }}
          />
        </Source>
        {activeCheckpoint ? (
          <CheckpointPopup
            checkpoint={activeCheckpoint.checkpoint}
            route={activeCheckpoint.route}
            anchor={activeCheckpoint.anchor}
            onClose={() => setPopup(null)}
          />
        ) : null}
      </Map>
    </div>
  )
}

function CheckpointPopup({
  route,
  checkpoint,
  anchor,
  onClose,
}: {
  route: RouteOption
  checkpoint: Checkpoint
  anchor: PopupAnchor
  onClose: () => void
}) {
  return (
    <Popup
      longitude={checkpoint.longitude}
      latitude={checkpoint.latitude}
      anchor={anchor}
      offset={12}
      closeButton
      closeOnClick={false}
      maxWidth="240px"
      className="checkpoint-popup"
      onClose={onClose}
    >
      <CheckpointPopupContent route={route} checkpoint={checkpoint} />
    </Popup>
  )
}
