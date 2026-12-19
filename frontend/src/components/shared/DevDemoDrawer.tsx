import { useTranslation } from 'react-i18next';
import { CloudRain, Wrench } from 'lucide-react';
import { Button, Sheet, SheetContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui';
import { useUiStore } from '@/lib/stores/uiStore';

/**
 * Seam for future demo simulation controls (dev only).
 * Buttons remain intentionally disabled in this version.
 */
export function DevDemoDrawer() {
  const { t } = useTranslation();
  const open = useUiStore((s) => s.devDrawerOpen);
  const setOpen = useUiStore((s) => s.setDevDrawerOpen);

  if (!import.meta.env.DEV) return null;

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetContent side="right" className="space-y-5">
        <DialogHeader>
          <DialogTitle>{t('seams.devDrawerTitle')}</DialogTitle>
          <DialogDescription>{t('seams.devDrawerNote')}</DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <Button variant="flat" disabled className="w-full justify-start gap-2 opacity-60">
            <CloudRain className="h-4 w-4 text-info" />
            {t('seams.simulateRainfall')}
          </Button>
          <Button variant="flat" disabled className="w-full justify-start gap-2 opacity-60">
            <Wrench className="h-4 w-4 text-destructive" />
            {t('seams.breakMachine')}
          </Button>
        </div>
      </SheetContent>
    </Sheet>
  );
}
