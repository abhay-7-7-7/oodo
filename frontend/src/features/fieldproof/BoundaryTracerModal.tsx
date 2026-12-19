import { useEffect, useMemo, useRef, useState } from 'react';
import { MapContainer, Marker, Polygon, TileLayer } from 'react-leaflet';
import { useTranslation } from 'react-i18next';
import { Compass, Play, Sparkles, Square, Trash2 } from 'lucide-react';
import {
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui';
import { computePolygonAreaAcres, type LatLngPoint } from '@/lib/fieldproof';

export interface BoundaryTracerModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  center: LatLngPoint;
  typedAreaAcres: string;
  initialPoints?: LatLngPoint[] | null;
  onApply: (points: LatLngPoint[], gpsAreaAcres: number) => void;
}

export function BoundaryTracerModal({
  open,
  onOpenChange,
  center,
  typedAreaAcres,
  initialPoints,
  onApply,
}: BoundaryTracerModalProps) {
  const { t } = useTranslation();
  const [points, setPoints] = useState<LatLngPoint[]>(initialPoints ?? []);
  const [watching, setWatching] = useState(false);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const watchIdRef = useRef<number | null>(null);

  useEffect(() => {
    if (open && initialPoints && initialPoints.length > 0) {
      setPoints(initialPoints);
    }
  }, [open, initialPoints]);

  useEffect(() => {
    return () => {
      if (watchIdRef.current !== null && typeof navigator !== 'undefined' && navigator.geolocation) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
    };
  }, []);

  const stopWatch = () => {
    if (watchIdRef.current !== null && typeof navigator !== 'undefined' && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current);
      watchIdRef.current = null;
    }
    setWatching(false);
  };

  const startWatch = () => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setGpsError('Geolocation is unavailable on this browser.');
      return;
    }
    setGpsError(null);
    setWatching(true);
    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => {
        const pt = { lat: Number(pos.coords.latitude.toFixed(6)), lng: Number(pos.coords.longitude.toFixed(6)) };
        setPoints((prev) => {
          const last = prev[prev.length - 1];
          if (last && Math.abs(last.lat - pt.lat) < 0.00001 && Math.abs(last.lng - pt.lng) < 0.00001) {
            return prev;
          }
          return [...prev, pt];
        });
      },
      (err) => {
        setGpsError(err.code === 1 ? t('fieldproof.gpsDenied') : err.message);
        stopWatch();
      },
      { enableHighAccuracy: true, maximumAge: 2000, timeout: 10000 },
    );
  };

  const simulateTrace = () => {
    const targetAcres = Math.max(1, Number(typedAreaAcres || 2));
    // Approximate rectangle near center matching targetAcres (1 acre = 4046.856 m^2)
    const sideM = Math.sqrt(targetAcres * 4046.8564);
    const dLat = (sideM / 2 / 6371000) * (180 / Math.PI);
    const dLng =
      ((sideM / 2 / 6371000) * (180 / Math.PI)) / Math.cos((center.lat * Math.PI) / 180);
    setGpsError(null);
    setPoints([
      { lat: Number((center.lat - dLat).toFixed(6)), lng: Number((center.lng - dLng).toFixed(6)) },
      { lat: Number((center.lat - dLat).toFixed(6)), lng: Number((center.lng + dLng).toFixed(6)) },
      { lat: Number((center.lat + dLat).toFixed(6)), lng: Number((center.lng + dLng).toFixed(6)) },
      { lat: Number((center.lat + dLat).toFixed(6)), lng: Number((center.lng - dLng).toFixed(6)) },
    ]);
  };

  const polyEval = useMemo(() => computePolygonAreaAcres(points), [points]);
  const typedNum = Number(typedAreaAcres || 0);
  const diffPct =
    polyEval.valid && typedNum > 0
      ? ((Math.abs(polyEval.acres - typedNum) / polyEval.acres) * 100).toFixed(1)
      : null;

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) stopWatch();
        onOpenChange(o);
      }}
    >
      <DialogContent size="lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Compass className="h-5 w-5 text-primary" />
            {t('fieldproof.traceBoundary')}
          </DialogTitle>
          <DialogDescription>
            Walk or drive the field perimeter (min 4 points). Polygon auto-closes and checks for crossings.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {!watching ? (
              <Button size="sm" variant="primary" className="h-11 gap-1.5" onClick={startWatch}>
                <Play className="h-4 w-4" /> Start GPS trace
              </Button>
            ) : (
              <Button size="sm" variant="destructive" className="h-11 gap-1.5" onClick={stopWatch}>
                <Square className="h-4 w-4" /> Stop trace
              </Button>
            )}
            {import.meta.env.DEV && (
              <Button size="sm" variant="flat" className="h-11 gap-1.5" onClick={simulateTrace}>
                <Sparkles className="h-4 w-4 text-primary" /> {t('fieldproof.simulateTrace')}
              </Button>
            )}
            <Button
              size="sm"
              variant="flat"
              className="h-11 gap-1.5 ml-auto"
              onClick={() => setPoints([])}
            >
              <Trash2 className="h-4 w-4" /> Clear ({points.length})
            </Button>
          </div>

          {gpsError && (
            <p className="rounded-xl border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {gpsError}
            </p>
          )}

          <div className="h-56 overflow-hidden rounded-2xl border border-border">
            <MapContainer
              center={[center.lat, center.lng]}
              zoom={16}
              zoomControl={false}
              className="h-full w-full"
            >
              <TileLayer url="https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png" />
              {points.map((pt, i) => (
                <Marker key={i} position={[pt.lat, pt.lng]} />
              ))}
              {points.length >= 3 && (
                <Polygon
                  positions={points.map((p) => [p.lat, p.lng])}
                  pathOptions={{ color: polyEval.valid ? '#2d6a4f' : '#b84a39', fillOpacity: 0.25 }}
                />
              )}
            </MapContainer>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            {polyEval.valid ? (
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="success">GPS Area: {polyEval.acres.toFixed(2)} ac</Badge>
                {diffPct !== null && (
                  <Badge variant={Number(diffPct) > 15 ? 'warning' : 'secondary'}>
                    {diffPct}% vs typed ({typedAreaAcres} ac)
                  </Badge>
                )}
              </div>
            ) : (
              <span className="text-destructive font-medium">{polyEval.error}</span>
            )}
          </div>
        </div>

        <DialogFooter>
          <Button variant="flat" className="h-11" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            variant="primary"
            className="h-11"
            disabled={!polyEval.valid}
            onClick={() => {
              if (polyEval.valid) {
                stopWatch();
                onApply(points, polyEval.acres);
                onOpenChange(false);
              }
            }}
          >
            Use GPS boundary
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
