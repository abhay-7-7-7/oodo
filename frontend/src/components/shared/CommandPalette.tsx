import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Command } from 'cmdk';
import { useQuery } from '@tanstack/react-query';
import { CalendarDays, FileText, Map, Search, Tractor, Users, Wrench } from 'lucide-react';
import { request, type Paginated } from '@/lib/api/client';
import type { Booking, Farmer, Invoice, Machine } from '@/lib/api/types';
import { useUiStore } from '@/lib/stores/uiStore';
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog';
import { formatINR } from '@/lib/money';

export function CommandPalette() {
  const open = useUiStore((s) => s.commandOpen);
  const setOpen = useUiStore((s) => s.setCommandOpen);
  const [search, setSearch] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(!open);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, setOpen]);

  const farmersQ = useQuery({
    queryKey: ['cmd-farmers'],
    queryFn: () => request<Paginated<Farmer>>('/farmers?limit=15'),
    enabled: open,
    staleTime: 30_000,
  });

  const bookingsQ = useQuery({
    queryKey: ['cmd-bookings'],
    queryFn: () => request<Paginated<Booking>>('/bookings?limit=12'),
    enabled: open,
    staleTime: 30_000,
  });

  const invoicesQ = useQuery({
    queryKey: ['cmd-invoices'],
    queryFn: () => request<Paginated<Invoice>>('/invoices?limit=10'),
    enabled: open,
    staleTime: 30_000,
  });

  const machinesQ = useQuery({
    queryKey: ['cmd-machines'],
    queryFn: () => request<Paginated<Machine>>('/machines?limit=25'),
    enabled: open,
    staleTime: 30_000,
  });

  const go = (path: string) => {
    setOpen(false);
    setSearch('');
    navigate(path);
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent size="lg" className="p-0 overflow-hidden gap-0">
        <DialogTitle className="sr-only">Global Search</DialogTitle>
        <Command label="Global Search" className="bg-card text-foreground">
          <div className="flex items-center gap-2 border-b border-border px-4 py-3">
            <Search className="h-4 w-4 text-primary shrink-0" />
            <Command.Input
              value={search}
              onValueChange={setSearch}
              placeholder="Search farmers, bookings, invoices, machines..."
              className="w-full !border-0 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
          </div>
          <Command.List className="max-h-[380px] overflow-y-auto p-2 space-y-2">
            <Command.Empty className="py-8 text-center text-sm text-muted-foreground">
              No matching records found.
            </Command.Empty>

            <Command.Group heading="Quick Navigation" className="text-xs font-semibold text-muted-foreground px-2">
              <Command.Item onSelect={() => go('/')} className="flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted">
                <Map className="h-4 w-4 text-primary" /> Dashboard
              </Command.Item>
              <Command.Item onSelect={() => go('/map')} className="flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted">
                <Map className="h-4 w-4 text-primary" /> Full Coverage Map
              </Command.Item>
              <Command.Item onSelect={() => go('/schedule')} className="flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted">
                <CalendarDays className="h-4 w-4 text-primary" /> Scheduler
              </Command.Item>
              <Command.Item onSelect={() => go('/bookings/new')} className="flex cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted">
                <CalendarDays className="h-4 w-4 text-primary" /> New Booking
              </Command.Item>
            </Command.Group>

            {(farmersQ.data?.items?.length ?? 0) > 0 && (
              <Command.Group heading="Farmers" className="text-xs font-semibold text-muted-foreground px-2">
                {farmersQ.data!.items.map((f) => (
                  <Command.Item
                    key={f.id}
                    value={`${f.name} ${f.phone} ${f.village_name ?? ''}`}
                    onSelect={() => go(`/farmers/${f.id}`)}
                    className="flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <Users className="h-4 w-4 text-primary shrink-0" />
                      <span className="truncate font-medium">{f.name}</span>
                    </span>
                    <span className="text-xs text-muted-foreground shrink-0">
                      {f.village_name} · {f.phone}
                    </span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {(bookingsQ.data?.items?.length ?? 0) > 0 && (
              <Command.Group heading="Bookings" className="text-xs font-semibold text-muted-foreground px-2">
                {bookingsQ.data!.items.map((b) => (
                  <Command.Item
                    key={b.id}
                    value={`${b.farmer_name} ${b.service_name} ${b.village_name} ${b.status}`}
                    onSelect={() => go(`/bookings/${b.id}`)}
                    className="flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <CalendarDays className="h-4 w-4 text-info shrink-0" />
                      <span className="truncate font-medium">{b.service_name} — {b.farmer_name}</span>
                    </span>
                    <span className="text-xs text-muted-foreground shrink-0">{b.village_name}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {(invoicesQ.data?.items?.length ?? 0) > 0 && (
              <Command.Group heading="Invoices" className="text-xs font-semibold text-muted-foreground px-2">
                {invoicesQ.data!.items.map((inv) => (
                  <Command.Item
                    key={inv.id}
                    value={`${inv.invoice_number} ${inv.farmer_name}`}
                    onSelect={() => go(`/billing/invoices/${inv.id}`)}
                    className="flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      <FileText className="h-4 w-4 text-warning shrink-0" />
                      <span className="truncate font-medium">{inv.invoice_number} · {inv.farmer_name}</span>
                    </span>
                    <span className="text-xs tabular-nums text-muted-foreground shrink-0">{formatINR(inv.balance)}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}

            {(machinesQ.data?.items?.length ?? 0) > 0 && (
              <Command.Group heading="Machines" className="text-xs font-semibold text-muted-foreground px-2">
                {machinesQ.data!.items.map((m) => (
                  <Command.Item
                    key={m.id}
                    value={`${m.code} ${m.type} ${m.status}`}
                    onSelect={() => go(`/fleet/machines/${m.id}`)}
                    className="flex cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm text-foreground aria-selected:bg-muted"
                  >
                    <span className="flex items-center gap-2 min-w-0">
                      {m.status === 'broken' ? (
                        <Wrench className="h-4 w-4 text-destructive shrink-0" />
                      ) : (
                        <Tractor className="h-4 w-4 text-success shrink-0" />
                      )}
                      <span className="font-medium">{m.code}</span>
                    </span>
                    <span className="text-xs text-muted-foreground capitalize">{m.type.replace(/_/g, ' ')}</span>
                  </Command.Item>
                ))}
              </Command.Group>
            )}
          </Command.List>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
