import { useTranslation } from 'react-i18next';
import { PageHeader } from '@/components/shared/LayoutHelpers';
import { LiveActivityFeed } from './LiveActivityFeed';

export function ActivityPage() {
  const { t } = useTranslation();
  return (
    <div className="space-y-4">
      <PageHeader title={t('activity.title')} subtitle={t('activity.subtitle')} />
      <LiveActivityFeed limit={80} />
    </div>
  );
}
