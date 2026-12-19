import { useEffect, useMemo, useRef, useState } from 'react';
import {
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import L from 'leaflet';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import {
  Compass,
  Minus,
  Navigation,
  Pause,
  Play,
  Plus,
  Route as RouteIcon,
  X,
} from 'lucide-react';
import { Button, DatePicker, SegmentedControl, StatusBadge } from '@/components/ui';
import { request, type Paginated } from '@/lib/api/client';
import type {
  GeoDayPlan,
  GeoFleetItem,
  GeoRoadCollection,
  GeoRouteResponse,
  GeoTravelMatrix,
  GeoVillageCollection,
  GeoVillageFeature,
  Machine,
} from '@/lib/api/types';
import {
  INDORE_CENTER,
  INDORE_DEFAULT_ZOOM,
  interpolateLineString,
  reachColor,
  toLeafletLatLng,
  toLeafletPath,
} from '@/lib/geo';
import { formatINR } from '@/lib/money';
import { minutesSinceMidnightIST, minutesToTimeLabel, todayIST } from '@/lib/dates';
import { useUiStore } from '@/lib/stores/uiStore';
import { DEPOT_ID } from '@/mocks/seedData';
import { cn } from '@/lib/utils';

export type MapLayerMode = 'demand' | 'dues' | 'fleet' | 'roads' | 'reach';

export interface GeoMapProps {
  height?: string | number;
  initialLayer?: MapLayerMode;
  focusVillageId?: string | null;
  showReplay?: boolean;
  showControls?: boolean;
  compact?: boolean;
  pickCoordsMode?: boolean;
  pickedCoords?: { lat: number; lng: number } | null;
  onPickCoords?: (coords: { lat: number; lng: number }) => void;
  roadPickMode?: boolean;
  onRoadVillagePick?: (villageId: string, villageName: string) => void;
  selectedRoadVillageIds?: string[];
  className?: string;
}

const LIGHT_TILES = 'https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png';
const DARK_TILES = 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png';

function CustomMapController({
  focusCoords,
  onZoomReady,
}: {
  focusCoords: [number, number] | null;
  onZoomReady: (map: L.Map) => void;
}) {
  const map = useMap();
  useEffect(() => {
    onZoomReady(map);
  }, [map, onZoomReady]);

  useEffect(() => {
    if (focusCoords) {
      map.flyTo(focusCoords, 12, { duration: 0.9 });
    }
  }, [focusCoords, map]);

  return null;
}

function CoordinateClickListener({
  enabled,
  onPick,
}: {
  enabled: boolean;
  onPick?: (coords: { lat: number; lng: number }) => void;
}) {
  useMapEvents({
    click(e) {
      if (enabled && onPick) {
        onPick({ lat: Number(e.latlng.lat.toFixed(6)), lng: Number(e.latlng.lng.toFixed(6)) });
      }
    },
  });
  return null;
}

function createVillageIcon(params: {
  size: number;
  ringColor: string;
  fillColor: string;
  pulse: boolean;
  isDepot?: boolean;
  badgeText?: string;
  selected?: boolean;
}): L.DivIcon {
  const { size, ringColor, fillColor, pulse, isDepot, badgeText, selected } = params;
  const total = size + 14;
  const html = `
    <div style="position:relative;width:${total}px;height:${total}px;display:flex;align-items:center;justify-content:center;">
      ${
        pulse
          ? `<span class="village-pulse-ring" style="position:absolute;inset:2px;border-radius:9999px;border:2px solid ${ringColor};pointer-events:none;"></span>`
          : ''
      }
      <span style="
        width:${size}px;height:${size}px;border-radius:9999px;
        background:${fillColor};
        border:${selected ? 3.5 : 3}px solid ${ringColor};
        box-shadow:0 3px 8px rgba(0,0,0,0.22), inset 0 1px 2px rgba(255,255,255,0.65);
        display:flex;align-items:center;justify-content:center;
        font-size:9px;font-weight:800;color:${isDepot ? '#fff' : '#1f2d24'};
        font-family:'Plus Jakarta Sans',sans-serif;
      ">${isDepot ? 'HQ' : ''}</span>
      ${
        badgeText
          ? `<span style="position:absolute;top:-6px;right:-10px;background:${ringColor};color:#fff;font-size:10px;font-weight:700;padding:1px 5px;border-radius:999px;white-space:nowrap;box-shadow:0 2px 4px rgba(0,0,0,0.25);">${badgeText}</span>`
          : ''
      }
    </div>
  `;
  return L.divIcon({
    html,
    className: 'dharti-village-icon',
    iconSize: [total, total],
    iconAnchor: [total / 2, total / 2],
    popupAnchor: [0, -total / 2],
  });
}

function createFleetIcon(status: string, label: string): L.DivIcon {
  const ring =
    status === 'broken'
      ? '#b84a39'
      : status === 'on_job'
        ? '#2d6a4f'
        : status === 'in_service'
          ? '#b7791f'
          : '#2c7a7b';
  const html = `
    <div style="display:flex;flex-direction:column;align-items:center;transform:translate(-50%,-50%);">
      <div style="
        width:30px;height:30px;border-radius:9999px;
        background:#f7f4ec;border:3px solid ${ring};
        box-shadow:0 3px 10px rgba(0,0,0,0.28);
        display:flex;align-items:center;justify-content:center;
        font-size:13px;font-weight:800;color:${ring};
      ">🚜</div>
      <span style="margin-top:2px;background:${ring};color:#fff;font-size:9px;font-weight:700;padding:0 5px;border-radius:999px;white-space:nowrap;">${label}</span>
    </div>
  `;
  return L.divIcon({
    html,
    className: 'dharti-fleet-icon',
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });
}

export function GeoMap({
  height = 460,
  initialLayer = 'demand',
  focusVillageId,
  showReplay = false,
  showControls = true,
  compact = false,
  pickCoordsMode = false,
  pickedCoords,
  onPickCoords,
  roadPickMode = false,
  onRoadVillagePick,
  selectedRoadVillageIds = [],
  className,
}: GeoMapProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const theme = useUiStore((s) => s.theme);
  const mapRef = useRef<L.Map | null>(null);

  const [layer, setLayer] = useState<MapLayerMode>(initialLayer);
  const [reachOriginId, setReachOriginId] = useState<string | null>(null);
  const [routeFromId, setRouteFromId] = useState<string | null>(null);
  const [routeToId, setRouteToId] = useState<string | null>(null);
  const [machineType, setMachineType] = useState<string>('tractor');

  // Replay state
  const [replayOpen, setReplayOpen] = useState(false);
  const [replayDate, setReplayDate] = useState(todayIST());
  const [replayResourceId, setReplayResourceId] = useState<string>('');
  const [replayMinutes, setReplayMinutes] = useState<number>(360); // 06:00
  const [replayPlaying, setReplayPlaying] = useState(false);
  const [replaySpeed, setReplaySpeed] = useState<1 | 4 | 16>(4);

  const villagesQ = useQuery({
    queryKey: ['geo-villages'],
    queryFn: () => request<GeoVillageCollection>('/geo/villages'),
    staleTime: 60_000,
  });

  const roadsQ = useQuery({
    queryKey: ['geo-roads'],
    queryFn: () => request<GeoRoadCollection>('/geo/roads'),
    staleTime: 60_000,
  });

  const fleetQ = useQuery({
    queryKey: ['geo-fleet'],
    queryFn: () => request<GeoFleetItem[]>('/geo/fleet'),
    enabled: layer === 'fleet' || showReplay,
    staleTime: 30_000,
  });

  const machinesQ = useQuery({
    queryKey: ['machines-replay'],
    queryFn: () => request<Paginated<Machine>>('/machines?limit=25'),
    enabled: showReplay,
    staleTime: 60_000,
  });

  const activeReplayResourceId = replayResourceId || machinesQ.data?.items[0]?.id || '';

  const dayPlanQ = useQuery({
    queryKey: ['geo-day-plan', replayDate, activeReplayResourceId],
    queryFn: () =>
      request<GeoDayPlan>('/geo/day-plan', {
        query: { date: replayDate, resource_id: activeReplayResourceId },
      }),
    enabled: replayOpen && Boolean(activeReplayResourceId),
  });

  const matrixQ = useQuery({
    queryKey: ['geo-matrix', machineType],
    queryFn: () => request<GeoTravelMatrix>('/geo/travel-matrix', { query: { machine_type: machineType } }),
    enabled: layer === 'reach' || Boolean(reachOriginId),
    staleTime: 60_000,
  });

  const routeQ = useQuery({
    queryKey: ['geo-route', routeFromId, routeToId, machineType],
    queryFn: () =>
      request<GeoRouteResponse>('/geo/route', {
        query: { from: routeFromId, to: routeToId, machine_type: machineType },
      }),
    enabled: Boolean(routeFromId && routeToId),
  });

  // Animation loop for Day Replay
  useEffect(() => {
    if (!replayPlaying || !replayOpen) return;
    let rafId = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dtSec = (now - last) / 1000;
      last = now;
      setReplayMinutes((prev) => {
        const next = prev + dtSec * 8 * replaySpeed;
        if (next >= 1200) {
          setReplayPlaying(false);
          return 1200; // 20:00
        }
        return next;
      });
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [replayPlaying, replayOpen, replaySpeed]);

  // Compute reach minutes lookup map
  const reachMap = useMemo(() => {
    const map = new Map<string, number>();
    const originId = reachOriginId;
    const mat = matrixQ.data;
    if (!originId || !mat) return map;
    const originIdx = mat.villages.findIndex((v) => v.id === originId);
    if (originIdx < 0) return map;
    const row = mat.matrix[originIdx] ?? [];
    mat.villages.forEach((v, idx) => {
      map.set(v.id, row[idx] ?? 0);
    });
    return map;
  }, [reachOriginId, matrixQ.data]);

  const focusCoords = useMemo<[number, number] | null>(() => {
    if (!focusVillageId || !villagesQ.data) return null;
    const f = villagesQ.data.features.find((feat) => feat.properties.id === focusVillageId);
    return f ? toLeafletLatLng(f.geometry.coordinates) : null;
  }, [focusVillageId, villagesQ.data]);

  // Compute animated marker position along day plan
  const replayState = useMemo(() => {
    const plan = dayPlanQ.data;
    if (!replayOpen || !plan || plan.stops.length === 0) return null;

    for (let i = 0; i < plan.stops.length; i++) {
      const stop = plan.stops[i]!;
      const leg = plan.legs[i];
      const stopStart = minutesSinceMidnightIST(stop.start);
      const stopEnd = minutesSinceMidnightIST(stop.end);
      if (leg) {
        const legStart = minutesSinceMidnightIST(leg.depart_at);
        const legEnd = legStart + leg.travel_minutes;
        if (replayMinutes >= legStart && replayMinutes < legEnd && leg.travel_minutes > 0) {
          const frac = (replayMinutes - legStart) / leg.travel_minutes;
          return {
            phase: 'travelling' as const,
            coords: interpolateLineString(leg.geometry.coordinates, frac),
            label: `${plan.resource_label} → ${leg.to_name}`,
            infeasible: leg.infeasible,
          };
        }
        if (replayMinutes >= legEnd && replayMinutes < stopStart) {
          const endCoord = leg.geometry.coordinates[leg.geometry.coordinates.length - 1] ?? [75.8577, 22.7196];
          return {
            phase: 'idle' as const,
            coords: toLeafletLatLng(endCoord),
            label: `${plan.resource_label} (${t('map.idle')} · ${leg.to_name})`,
            infeasible: leg.infeasible,
          };
        }
      }
      if (replayMinutes >= stopStart && replayMinutes <= stopEnd) {
        const legCoord = leg?.geometry.coordinates[leg.geometry.coordinates.length - 1] ?? [75.8577, 22.7196];
        return {
          phase: 'working' as const,
          coords: toLeafletLatLng(legCoord),
          label: `${plan.resource_label} (${stop.service_name})`,
          infeasible: false,
        };
      }
    }
    const lastStop = plan.legs[plan.legs.length - 1];
    const fallbackCoord = lastStop?.geometry.coordinates[lastStop.geometry.coordinates.length - 1] ?? [75.8577, 22.7196];
    return {
      phase: 'idle' as const,
      coords: toLeafletLatLng(fallbackCoord),
      label: plan.resource_label,
      infeasible: false,
    };
  }, [dayPlanQ.data, replayMinutes, replayOpen, t]);

  const villages = villagesQ.data?.features ?? [];
  const roads = roadsQ.data?.features ?? [];

  const getVillageVisual = (f: GeoVillageFeature) => {
    const p = f.properties;
    if (p.is_depot) {
      return { size: 22, ring: '#1f4d31', fill: '#2d5e3a', pulse: false, badge: undefined };
    }
    if (layer === 'reach' && reachOriginId) {
      const min = reachMap.get(p.id) ?? 0;
      const rc = reachColor(min);
      return {
        size: p.id === reachOriginId ? 20 : 14,
        ring: rc.color,
        fill: p.id === reachOriginId ? '#2d5e3a' : '#f7f4ec',
        pulse: false,
        badge: p.id === reachOriginId ? '0m' : `${Math.round(min)}m`,
      };
    }
    const duesNum = Number(p.dues_total || 0);
    if (layer === 'dues') {
      const ring = duesNum > 4000 ? '#b84a39' : duesNum > 0 ? '#b7791f' : '#2d6a4f';
      const size = duesNum > 4000 ? 18 : duesNum > 0 ? 15 : 12;
      return { size, ring, fill: '#f7f4ec', pulse: duesNum > 6000, badge: undefined };
    }
    // Default Demand view
    const pending = p.pending_bookings;
    const size = Math.min(22, 12 + pending * 3);
    const ring = duesNum > 5000 ? '#b84a39' : pending > 0 ? '#b7791f' : '#2d6a4f';
    return { size, ring, fill: '#f7f4ec', pulse: pending > 0, badge: undefined };
  };

  return (
    <div
      className={cn(
        'relative dharti-map-frame',
        theme === 'dark' ? 'dharti-map-dark' : 'dharti-map-light',
        className,
      )}
      style={{ height }}
    >
      <MapContainer
        center={INDORE_CENTER}
        zoom={INDORE_DEFAULT_ZOOM}
        zoomControl={false}
        scrollWheelZoom={!compact}
        className="h-full w-full z-0"
      >
        <TileLayer
          url={theme === 'dark' ? DARK_TILES : LIGHT_TILES}
          attribution='&copy; OpenStreetMap contributors &copy; CARTO'
        />

        <CustomMapController
          focusCoords={focusCoords}
          onZoomReady={(map) => {
            mapRef.current = map;
          }}
        />

        <CoordinateClickListener enabled={pickCoordsMode} onPick={onPickCoords} />

        {/* Roads layer */}
        {(layer === 'roads' || layer === 'demand' || layer === 'reach') &&
          roads.map((road) => {
            const w =
              road.properties.road_type === 'state_highway'
                ? 3.2
                : road.properties.road_type === 'district_road'
                  ? 2.2
                  : 1.4;
            return (
              <Polyline
                key={road.properties.id}
                positions={toLeafletPath(road.geometry.coordinates)}
                pathOptions={{
                  color: theme === 'dark' ? '#5e9670' : '#4a7c59',
                  weight: layer === 'roads' ? w : 1.2,
                  opacity: layer === 'roads' ? 0.72 : 0.32,
                }}
              />
            );
          })}

        {/* Active Route overlay */}
        {routeQ.data && (
          <Polyline
            positions={toLeafletPath(routeQ.data.geometry.coordinates)}
            pathOptions={{
              color: '#1e6b52',
              weight: 4.5,
              dashArray: '8 6',
              className: 'dharti-route-active',
            }}
          />
        )}

        {/* Day Replay Legs */}
        {replayOpen &&
          dayPlanQ.data?.legs.map((leg, i) => (
            <Polyline
              key={`leg-${i}`}
              positions={toLeafletPath(leg.geometry.coordinates)}
              pathOptions={{
                color: leg.infeasible ? '#b84a39' : '#2d6a4f',
                weight: leg.infeasible ? 5 : 3.5,
                dashArray: leg.infeasible ? '6 6' : undefined,
              }}
            />
          ))}

        {/* Village Marker Knobs */}
        {villages.map((feat) => {
          const p = feat.properties;
          const pos = toLeafletLatLng(feat.geometry.coordinates);
          const vis = getVillageVisual(feat);
          const selected = selectedRoadVillageIds.includes(p.id) || focusVillageId === p.id;
          const icon = createVillageIcon({
            size: vis.size,
            ringColor: vis.ring,
            fillColor: vis.fill,
            pulse: vis.pulse && !compact,
            isDepot: p.is_depot,
            badgeText: vis.badge,
            selected,
          });

          return (
            <Marker
              key={`${p.id}-${layer}-${reachOriginId ?? ''}-${selected}`}
              position={pos}
              icon={icon}
              eventHandlers={{
                click: () => {
                  if (roadPickMode && !p.is_depot && onRoadVillagePick) {
                    onRoadVillagePick(p.id, p.name);
                  }
                },
              }}
            >
              <Tooltip direction="top" offset={[0, -10]}>
                <div className="text-xs font-semibold">
                  {p.name}
                  {layer === 'reach' && reachOriginId
                    ? ` · ${Math.round(reachMap.get(p.id) ?? 0)} min`
                    : p.pending_bookings > 0
                      ? ` · ${p.pending_bookings} ${t('map.pending').toLowerCase()}`
                      : ''}
                </div>
              </Tooltip>
              {!roadPickMode && !pickCoordsMode && (
                <Popup minWidth={210}>
                  <div className="space-y-2 p-0.5">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="font-bold text-sm text-foreground">{p.name}</p>
                        <p className="text-[11px] text-muted-foreground">{p.district}</p>
                      </div>
                      {p.is_depot && (
                        <span className="rounded-full bg-primary/15 px-2 py-0.5 text-[10px] font-bold text-primary">
                          Depot
                        </span>
                      )}
                    </div>
                    {!p.is_depot && (
                      <>
                        <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                          <div className="rounded-lg bg-muted/60 px-2 py-1">
                            <span className="text-muted-foreground block">{t('map.farmers')}</span>
                            <span className="font-bold tabular-nums">{p.farmers_count}</span>
                          </div>
                          <div className="rounded-lg bg-muted/60 px-2 py-1">
                            <span className="text-muted-foreground block">{t('map.pending')}</span>
                            <span className="font-bold tabular-nums">{p.pending_bookings}</span>
                          </div>
                          <div className="rounded-lg bg-muted/60 px-2 py-1">
                            <span className="text-muted-foreground block">{t('map.scheduled')}</span>
                            <span className="font-bold tabular-nums">{p.scheduled_bookings}</span>
                          </div>
                          <div className="rounded-lg bg-muted/60 px-2 py-1">
                            <span className="text-muted-foreground block">{t('map.dues')}</span>
                            <span className="font-bold tabular-nums">
                              {formatINR(p.dues_total, { stripZeroDecimals: true })}
                            </span>
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          <Button
                            size="sm"
                            variant="primary"
                            className="h-7 text-[11px] px-2.5"
                            onClick={() => navigate('/bookings/new')}
                          >
                            {t('map.bookHere')}
                          </Button>
                          <Button
                            size="sm"
                            variant="flat"
                            className="h-7 text-[11px] px-2.5"
                            onClick={() => {
                              setRouteFromId(DEPOT_ID);
                              setRouteToId(p.id);
                            }}
                          >
                            {t('map.routeFromDepot')}
                          </Button>
                          <Button
                            size="sm"
                            variant="flat"
                            className="h-7 text-[11px] px-2.5"
                            onClick={() => {
                              setReachOriginId(p.id);
                              setLayer('reach');
                            }}
                          >
                            {t('map.reachFromHere')}
                          </Button>
                        </div>
                      </>
                    )}
                  </div>
                </Popup>
              )}
            </Marker>
          );
        })}

        {/* Picked coordinate marker (for Villages editor) */}
        {pickCoordsMode && pickedCoords && (
          <Marker
            position={[pickedCoords.lat, pickedCoords.lng]}
            icon={createVillageIcon({
              size: 18,
              ringColor: '#b84a39',
              fillColor: '#f7f4ec',
              pulse: true,
              selected: true,
            })}
          />
        )}

        {/* Fleet layer markers */}
        {layer === 'fleet' &&
          !replayOpen &&
          (fleetQ.data ?? []).map((item) => (
            <Marker
              key={item.resource_id}
              position={toLeafletLatLng(item.geometry.coordinates)}
              icon={createFleetIcon(item.status, item.label)}
            >
              <Popup minWidth={180}>
                <div className="space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-sm">{item.label}</span>
                    <StatusBadge status={item.status} />
                  </div>
                  <p className="text-muted-foreground">
                    Location: <strong className="text-foreground">{item.current_village_name}</strong>
                  </p>
                  {item.next_job && (
                    <p className="text-muted-foreground">
                      Next: <strong className="text-foreground">{item.next_job.village_name}</strong>
                    </p>
                  )}
                </div>
              </Popup>
            </Marker>
          ))}

        {/* Day Replay moving marker */}
        {replayState && (
          <Marker
            position={replayState.coords}
            icon={createFleetIcon(replayState.infeasible ? 'broken' : replayState.phase === 'working' ? 'on_job' : 'available', replayState.label)}
          />
        )}
      </MapContainer>

      {/* Top-left Layer Controls */}
      {showControls && !pickCoordsMode && !roadPickMode && (
        <div className="pointer-events-auto absolute left-3 top-3 z-[400] flex flex-wrap items-center gap-2 max-w-[calc(100%-90px)]">
          <div className="rounded-2xl border border-border bg-card/90 backdrop-blur-sm p-1 shadow-neu-raised-sm">
            <SegmentedControl
              ariaLabel="Map layers"
              value={layer}
              onChange={(val) => {
                setLayer(val);
                if (val === 'reach' && !reachOriginId) {
                  setReachOriginId(DEPOT_ID);
                }
              }}
              options={[
                { value: 'demand', label: t('map.layers.demand') },
                { value: 'dues', label: t('map.layers.dues') },
                { value: 'fleet', label: t('map.layers.fleet') },
                { value: 'roads', label: t('map.layers.roads') },
                { value: 'reach', label: t('map.layers.reach') },
              ]}
            />
          </div>
          {showReplay && (
            <Button
              size="sm"
              variant={replayOpen ? 'primary' : 'flat'}
              className="h-9 gap-1.5 rounded-xl bg-card/95 backdrop-blur-sm"
              onClick={() => {
                setReplayOpen((v) => !v);
                setReplayPlaying(false);
              }}
            >
              <Play className="h-3.5 w-3.5" />
              {t('map.replayTitle')}
            </Button>
          )}
        </div>
      )}

      {/* Custom Floating Zoom Controls (bottom-right) */}
      <div className="pointer-events-auto absolute right-3 top-3 z-[400] flex flex-col gap-1.5">
        <button
          type="button"
          aria-label="Zoom in"
          onClick={() => mapRef.current?.zoomIn()}
          className="flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-card/95 text-foreground shadow-neu-raised-sm hover:bg-muted"
        >
          <Plus className="h-4 w-4" />
        </button>
        <button
          type="button"
          aria-label="Zoom out"
          onClick={() => mapRef.current?.zoomOut()}
          className="flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-card/95 text-foreground shadow-neu-raised-sm hover:bg-muted"
        >
          <Minus className="h-4 w-4" />
        </button>
        <button
          type="button"
          aria-label="Center on Indore"
          onClick={() => mapRef.current?.flyTo(INDORE_CENTER, INDORE_DEFAULT_ZOOM)}
          className="flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-card/95 text-primary shadow-neu-raised-sm hover:bg-muted"
        >
          <Compass className="h-4 w-4" />
        </button>
      </div>

      {/* Mode Hint Banner */}
      {(pickCoordsMode || roadPickMode) && (
        <div className="pointer-events-none absolute left-3 top-3 z-[400] rounded-xl border border-primary/40 bg-card/95 px-3 py-1.5 text-xs font-semibold text-primary shadow-neu-raised-sm">
          {pickCoordsMode ? t('map.pickLocationHint') : t('map.pickTwoVillagesHint')}
        </div>
      )}

      {/* Active Route ETA Card */}
      {routeQ.data && !replayOpen && (
        <div className="pointer-events-auto absolute bottom-3 left-3 z-[400] w-[260px] rounded-2xl border border-border bg-card/95 p-3 shadow-neu-raised-lg backdrop-blur-sm space-y-2">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold text-primary">
              <RouteIcon className="h-4 w-4" />
              <span>
                {routeQ.data.path[0]?.name} → {routeQ.data.path[routeQ.data.path.length - 1]?.name}
              </span>
            </div>
            <button
              type="button"
              aria-label="Clear route"
              onClick={() => {
                setRouteFromId(null);
                setRouteToId(null);
              }}
              className="text-muted-foreground hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex items-center justify-between text-xs">
            <span>
              {t('map.distance')}: <strong className="tabular-nums">{routeQ.data.distance_km} km</strong>
            </span>
            <span>
              {t('map.eta')}: <strong className="tabular-nums">{Math.round(routeQ.data.minutes)} min</strong>
            </span>
          </div>
          <select
            value={machineType}
            onChange={(e) => setMachineType(e.target.value)}
            aria-label="Machine speed profile"
            className="h-8 w-full rounded-lg bg-input px-2 text-xs font-medium"
          >
            <option value="tractor">Tractor (18 km/h)</option>
            <option value="combine_harvester">Combine Harvester (12 km/h)</option>
            <option value="straw_reaper">Straw Reaper (16 km/h)</option>
          </select>
        </div>
      )}

      {/* Legend Card */}
      {!compact && !replayOpen && !pickCoordsMode && !roadPickMode && (
        <div className="pointer-events-auto absolute bottom-8 right-3 z-[400] rounded-2xl border border-border bg-card/90 px-3 py-2 text-[11px] font-medium shadow-neu-raised-sm backdrop-blur-sm space-y-1">
          {layer === 'reach' ? (
            <>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#2d6a4f]" /> {t('map.under30')}</div>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#b7791f]" /> {t('map.under60')}</div>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#b84a39]" /> {t('map.over60')}</div>
            </>
          ) : (
            <>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#2d6a4f]" /> Normal / OK</div>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#b7791f]" /> Pending requests</div>
              <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-[#b84a39]" /> High dues / Broken</div>
            </>
          )}
        </div>
      )}

      {/* Floating Day Replay Bar */}
      {showReplay && replayOpen && (
        <div className="pointer-events-auto absolute bottom-3 inset-x-3 z-[400] rounded-2xl border border-border bg-card/95 p-3 shadow-neu-raised-lg backdrop-blur-sm space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Button
                size="icon-sm"
                variant="primary"
                aria-label={replayPlaying ? 'Pause replay' : 'Play replay'}
                onClick={() => setReplayPlaying((p) => !p)}
              >
                {replayPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
              </Button>
              <span className="font-mono text-sm font-bold tabular-nums min-w-[78px]">
                {minutesToTimeLabel(replayMinutes)}
              </span>
              <div className="flex items-center gap-1">
                {([1, 4, 16] as const).map((sp) => (
                  <button
                    key={sp}
                    type="button"
                    onClick={() => setReplaySpeed(sp)}
                    className={cn(
                      'rounded-lg px-2 py-1 text-xs font-bold border',
                      replaySpeed === sp
                        ? 'border-primary bg-primary text-primary-foreground'
                        : 'border-border bg-background text-muted-foreground',
                    )}
                  >
                    {sp}x
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="w-[140px]">
                <DatePicker value={replayDate} onChange={setReplayDate} />
              </div>
              <select
                value={activeReplayResourceId}
                onChange={(e) => setReplayResourceId(e.target.value)}
                aria-label="Replay machine"
                className="h-10 rounded-xl bg-input px-2.5 text-xs font-semibold"
              >
                {(machinesQ.data?.items ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.code} ({m.type})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <input
            type="range"
            min={360}
            max={1200}
            step={5}
            value={replayMinutes}
            onChange={(e) => setReplayMinutes(Number(e.target.value))}
            aria-label="Replay timeline scrubber"
            className="w-full accent-[hsl(var(--primary))]"
          />

          {dayPlanQ.data && (
            <div className="flex flex-wrap items-center gap-3 text-xs">
              <span className="inline-flex items-center gap-1 font-semibold">
                <Navigation className="h-3.5 w-3.5 text-info" />
                {t('map.travelling')}: <strong className="tabular-nums">{dayPlanQ.data.total_travel_minutes} min</strong>
              </span>
              <span className="inline-flex items-center gap-1 font-semibold">
                {t('map.idle')}: <strong className="tabular-nums">{dayPlanQ.data.total_idle_minutes} min</strong>
              </span>
              {dayPlanQ.data.has_infeasible_leg && (
                <span className="rounded-full bg-destructive/15 px-2 py-0.5 text-[11px] font-bold text-destructive">
                  {t('map.infeasibleLeg')}
                </span>
              )}
              <span className="text-muted-foreground ml-auto">
                {dayPlanQ.data.stops.length} stops
              </span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
