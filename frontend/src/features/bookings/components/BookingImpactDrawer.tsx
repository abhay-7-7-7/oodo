import { useTranslation } from 'react-i18next';
import { Sparkles } from 'lucide-react';
import { DialogDescription, DialogHeader, DialogTitle, Sheet, SheetContent } from '@/components/ui';
import { useUiStore } from '@/lib/stores/uiStore';
import { BookingImpactView } from './BookingImpactView';

export function BookingImpactDrawer() {
  const { t } = useTranslation();
  const impactBookingId = useUiStore((s) => s.impactBookingId);
  const setImpactBookingId = useUiStore((s) => s.setImpactBookingId);

  return (
    <Sheet open={Boolean(impactBookingId)} onOpenChange={(open) => !open && setImpactBookingId(null)}>
      <SheetContent side="right" className="w-[min(820px,96vw)] sm:max-w-[820px]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-primary" />
            {t('impact.title')}
          </DialogTitle>
          <DialogDescription>{t('impact.drawerSubtitle')}</DialogDescription>
        </DialogHeader>
        {impactBookingId && (
          <BookingImpactView
            bookingId={impactBookingId}
            onCloseDrawer={() => setImpactBookingId(null)}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}
