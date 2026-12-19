import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { MapPin } from 'lucide-react';
import {
  Button,
  Card,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Village } from '@/lib/api/types';
import { GeoMap } from '@/features/map/components/GeoMap';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function VillagesPage() {
  const qc = useQueryClient();
  const [factorEdits, setFactorEdits] = useState<Record<string, string>>({});
  const [pinVillage, setPinVillage] = useState<Village | null>(null);
  const [pickedCoords, setPickedCoords] = useState<{ lat: number; lng: number } | null>(null);

  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });

  const patchFactorMut = useMutation({
    mutationFn: (v: { id: string; factor: string }) =>
      mutate(`/villages/${v.id}`, 'PATCH', { bigha_to_acre: Number(v.factor) }),
    onSuccess: () => {
      toast.success('Updated bigha conversion factor');
      void qc.invalidateQueries({ queryKey: ['villages-all'] });
    },
  });

  const saveCoordsMut = useMutation({
    mutationFn: () =>
      mutate(`/geo/villages/${pinVillage!.id}/coordinates`, 'PUT', pickedCoords),
    onSuccess: () => {
      toast.success('Village coordinates saved & travel matrix rebuilt');
      void qc.invalidateQueries({ queryKey: ['villages-all'] });
      void qc.invalidateQueries({ queryKey: ['geo-villages'] });
      setPinVillage(null);
    },
  });

  if (villagesQ.isLoading) return <TableSkeleton rows={8} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Villages"
        subtitle="40 Indore-area villages · Inline edit bigha_to_acre and map pin coordinates"
      />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 overflow-x-auto">
        <Table variant="minimal">
          <TableHeader>
            <TableRow>
              <TableHead>Village</TableHead>
              <TableHead>District</TableHead>
              <TableHead>Coordinates</TableHead>
              <TableHead>1 Bigha = Acres</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(villagesQ.data?.items ?? []).map((v) => {
              const val = factorEdits[v.id] ?? String(v.bigha_to_acre);
              return (
                <TableRow key={v.id}>
                  <TableCell className="font-bold">{v.name}</TableCell>
                  <TableCell className="text-muted-foreground">{v.district}</TableCell>
                  <TableCell className="font-mono text-xs tabular-nums">
                    {Number(v.lat).toFixed(4)}, {Number(v.lng).toFixed(4)}
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-2">
                      <Input
                        type="number"
                        step="0.005"
                        className="w-24 h-8 text-xs tabular-nums"
                        value={val}
                        onChange={(e) => setFactorEdits((s) => ({ ...s, [v.id]: e.target.value }))}
                      />
                      <Button
                        size="sm"
                        variant="flat"
                        className="h-8 text-xs"
                        onClick={() => patchFactorMut.mutate({ id: v.id, factor: val })}
                      >
                        Save
                      </Button>
                    </div>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="flat"
                      className="gap-1.5"
                      onClick={() => {
                        setPinVillage(v);
                        setPickedCoords({ lat: Number(v.lat), lng: Number(v.lng) });
                      }}
                    >
                      <MapPin className="h-3.5 w-3.5 text-primary" />
                      Edit pin
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Card>

      <Dialog open={Boolean(pinVillage)} onOpenChange={(o) => !o && setPinVillage(null)}>
        <DialogContent size="lg">
          <DialogHeader>
            <DialogTitle>Edit Coordinates — {pinVillage?.name}</DialogTitle>
            <DialogDescription>
              Click anywhere on the map to move the pin. Saving rebuilds the travel matrix.
            </DialogDescription>
          </DialogHeader>
          <GeoMap
            height={360}
            pickCoordsMode
            showControls={false}
            pickedCoords={pickedCoords}
            onPickCoords={setPickedCoords}
            focusVillageId={pinVillage?.id}
          />
          {pickedCoords && (
            <p className="text-xs font-mono text-muted-foreground tabular-nums">
              Selected: {pickedCoords.lat.toFixed(6)}, {pickedCoords.lng.toFixed(6)}
            </p>
          )}
          <DialogFooter>
            <Button variant="flat" onClick={() => setPinVillage(null)}>Cancel</Button>
            <Button variant="primary" onClick={() => saveCoordsMut.mutate()} disabled={saveCoordsMut.isPending}>
              Save Coordinates
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
