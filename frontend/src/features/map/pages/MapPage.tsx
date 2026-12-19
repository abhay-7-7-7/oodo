import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { GeoMap } from '../components/GeoMap';
import { PageHeader } from '@/components/shared/LayoutHelpers';
import { Combobox } from '@/components/ui';
import { request, type Paginated } from '@/lib/api/client';
import type { Village } from '@/lib/api/types';
import { useUiStore } from '@/lib/stores/uiStore';

export function MapPage() {
  const { t } = useTranslation();
  const selectedVillageId = useUiStore((s) => s.selectedMapVillageId);
  const setSelectedVillageId = useUiStore((s) => s.setSelectedMapVillageId);
  const [flyId, setFlyId] = useState<string | null>(selectedVillageId);

  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });

  return (
    <div className="space-y-4">
      <PageHeader
        title={t('map.title')}
        subtitle={`${(villagesQ.data?.items ?? []).filter((v) => !(v as Village & { is_depot?: boolean }).is_depot).length || 7} Indore villages + Dharti Yard · Live road graph, reachability, fleet & day replay`}
        actions={
          <div className="w-60">
            <Combobox
              options={(villagesQ.data?.items ?? []).map((v) => ({
                value: v.id,
                label: v.name,
                sublabel: v.district,
              }))}
              value={flyId ?? ''}
              onChange={(val) => {
                setFlyId(val);
                setSelectedVillageId(val);
              }}
              placeholder="Fly to village..."
              searchPlaceholder="Search village..."
            />
          </div>
        }
      />

      <GeoMap height="calc(100vh - 190px)" focusVillageId={flyId} showReplay showControls />
    </div>
  );
}
