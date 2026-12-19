import { Toaster as SonnerToaster } from 'sonner';
import { useUiStore } from '@/lib/stores/uiStore';

export function Toaster() {
  const theme = useUiStore((s) => s.theme);
  return (
    <SonnerToaster
      theme={theme}
      position="top-right"
      richColors
      closeButton
      toastOptions={{
        className:
          '!rounded-[18px] !border !border-border !bg-popover !text-popover-foreground !shadow-neu-raised',
      }}
    />
  );
}
