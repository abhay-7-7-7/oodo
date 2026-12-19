import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  ArrowLeft,
  ArrowRight,
  Bell,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  IndianRupee,
  ListOrdered,
  Plus,
  Tractor,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  Combobox,
  DatePicker,
  ErrorState,
  FormField,
  Input,
  RadioGroup,
  RadioGroupItem,
  Stepper,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Booking, FairQueueEntry, Farmer, Field, Service, Village } from '@/lib/api/types';
import { bighaToAcres, formatAcres, formatINR, mulMoney } from '@/lib/money';
import { todayIST } from '@/lib/dates';
import { AreaInput } from '@/components/shared/AreaInput';
import { PageHeader } from '@/components/shared/LayoutHelpers';

export interface BookingWizardProps {
  preselectedFarmerId?: string;
  preselectedServiceId?: string;
  preselectedDate?: string;
  redirectAfter?: string;
  showSuccessChecklist?: boolean;
  onComplete?: (booking: Booking) => void;
}

const SERVICE_DESCRIPTIONS: Record<string, { en: string; hi: string }> = {
  tractor_rotavator: {
    en: 'Diesel included; billed on tractor hour-meter reading',
    hi: 'डीजल सहित; ट्रैक्टर के घंटे के मीटर के आधार पर बिल',
  },
  seed_drill: {
    en: 'Precision row sowing; billed per verified acre',
    hi: 'सटीक बुवाई; सत्यापित एकड़ के आधार पर बिल',
  },
  combine_harvester: {
    en: 'High-capacity harvesting; billed per verified acre',
    hi: 'तेज़ कटाई; सत्यापित एकड़ के आधार पर बिल',
  },
  straw_reaper: {
    en: 'Stubble clearing & bhusa making; billed per verified acre',
    hi: 'पराली न जलाएँ — भूसा व सफाई; सत्यापित एकड़ पर बिल',
  },
};

export function BookingWizard({
  preselectedFarmerId,
  preselectedServiceId,
  preselectedDate,
  redirectAfter = '/bookings',
  showSuccessChecklist = false,
  onComplete,
}: BookingWizardProps) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [step, setStep] = useState(preselectedFarmerId ? 1 : 0);
  const [farmerId, setFarmerId] = useState(preselectedFarmerId ?? '');
  const [creatingFarmer, setCreatingFarmer] = useState(false);
  const [newFarmer, setNewFarmer] = useState({ name: '', phone: '', village_id: '' });

  const [fieldId, setFieldId] = useState('');
  const [addingField, setAddingField] = useState(false);
  const [newField, setNewField] = useState({
    name: 'Main Plot',
    value: '4',
    unit: 'bigha' as 'acre' | 'bigha',
    crop: 'soybean',
  });

  const [serviceId, setServiceId] = useState(preselectedServiceId ?? '');
  const [requestedDate, setRequestedDate] = useState(preselectedDate || todayIST());
  const [windowPref, setWindowPref] = useState('morning');
  const [notes, setNotes] = useState('');
  const [createdBooking, setCreatedBooking] = useState<Booking | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const farmersQ = useQuery({
    queryKey: ['farmers-all'],
    queryFn: () => request<Paginated<Farmer>>('/farmers?limit=100'),
    enabled: !preselectedFarmerId,
  });
  const preselectedFarmerQ = useQuery({
    queryKey: ['farmer-me', farmerId],
    queryFn: () => request<Farmer>(`/farmers/${farmerId}`),
    enabled: Boolean(preselectedFarmerId && farmerId),
  });
  const villagesQ = useQuery({
    queryKey: ['villages-all'],
    queryFn: () => request<Paginated<Village>>('/villages?limit=100'),
  });
  const servicesQ = useQuery({
    queryKey: ['services-active'],
    queryFn: () => request<Paginated<Service>>('/services?active_only=true&limit=20'),
  });
  const fieldsQ = useQuery({
    queryKey: ['farmer-fields', farmerId],
    queryFn: () => request<Field[]>(`/farmers/${farmerId}/fields`),
    enabled: Boolean(farmerId),
  });
  const myPosQ = useQuery({
    queryKey: ['fairqueue-my-position', createdBooking?.id],
    queryFn: () => request<FairQueueEntry[]>('/fairqueue/my-position'),
    enabled: Boolean(showSuccessChecklist && createdBooking),
    refetchInterval: showSuccessChecklist && createdBooking ? 10_000 : false,
  });

  const selectedFarmer = useMemo(
    () =>
      preselectedFarmerQ.data ??
      farmersQ.data?.items.find((f) => f.id === farmerId) ??
      null,
    [preselectedFarmerQ.data, farmersQ.data, farmerId],
  );
  const selectedField = useMemo(
    () => fieldsQ.data?.find((f) => f.id === fieldId) ?? null,
    [fieldsQ.data, fieldId],
  );
  const selectedService = useMemo(
    () => servicesQ.data?.items.find((s) => s.id === serviceId) ?? null,
    [servicesQ.data, serviceId],
  );
  const villageFactor = useMemo(() => {
    const vid = selectedFarmer?.village_id ?? newFarmer.village_id;
    return villagesQ.data?.items.find((v) => v.id === vid)?.bigha_to_acre ?? '0.6250';
  }, [villagesQ.data, selectedFarmer, newFarmer.village_id]);

  const createFarmerMut = useMutation({
    mutationFn: () =>
      mutate<Farmer>('/farmers', 'POST', {
        name: newFarmer.name,
        phone: newFarmer.phone,
        village_id: newFarmer.village_id || villagesQ.data?.items[0]?.id,
      }),
    onSuccess: (f) => {
      setFarmerId(f.id);
      setCreatingFarmer(false);
      void qc.invalidateQueries({ queryKey: ['farmers-all'] });
      toast.success(f.is_existing ? `Existing farmer selected: ${f.name}` : `Created ${f.name}`);
      setStep(1);
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : t('common.errorTitle')),
  });

  const createFieldMut = useMutation({
    mutationFn: () =>
      mutate<Field>('/fields', 'POST', {
        farmer_id: farmerId,
        village_id: selectedFarmer?.village_id,
        name: newField.name,
        entered_value: Number(newField.value),
        entered_unit: newField.unit,
        crop: newField.crop,
      }),
    onSuccess: (fld) => {
      setFieldId(fld.id);
      setAddingField(false);
      void qc.invalidateQueries({ queryKey: ['farmer-fields', farmerId] });
      toast.success('Field added');
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : t('common.errorTitle')),
  });

  const createBookingMut = useMutation({
    mutationFn: () =>
      mutate<Booking>('/bookings', 'POST', {
        farmer_id: farmerId,
        field_id: fieldId,
        service_id: serviceId,
        requested_date: requestedDate,
        preferred_window: windowPref,
        notes: notes.trim() || undefined,
      }),
    onSuccess: (b) => {
      setSubmitError(null);
      toast.success(t('bookings.wizard.bookingCreated'));
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      void qc.invalidateQueries({ queryKey: ['farmer-bookings', farmerId] });
      void qc.invalidateQueries({ queryKey: ['fairqueue-my-position'] });
      void qc.invalidateQueries({ queryKey: ['farmer-activity', farmerId] });
      if (showSuccessChecklist) {
        setCreatedBooking(b);
      } else if (onComplete) {
        onComplete(b);
      } else {
        navigate(redirectAfter);
      }
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : 'Failed to create booking';
      setSubmitError(msg);
      toast.error(msg);
    },
  });

  const steps = [
    { label: t('bookings.wizard.stepFarmer') },
    { label: t('bookings.wizard.stepField') },
    { label: t('bookings.wizard.stepService') },
    { label: t('bookings.wizard.stepDate') },
    { label: t('bookings.wizard.stepReview') },
  ];

  const estArea = selectedField ? String(selectedField.area_acres) : bighaToAcres(newField.value, villageFactor);
  const estHours = selectedService
    ? Math.max(0.5, Number(estArea) / Number(selectedService.throughput_acres_per_hour || 1))
    : 1;
  const estCost = selectedService
    ? selectedService.billing_basis === 'hour'
      ? mulMoney(selectedService.rate, estHours.toFixed(2))
      : mulMoney(selectedService.rate, estArea)
    : '0.00';

  const canProceed = () => {
    if (step === 0) return Boolean(farmerId);
    if (step === 1) return Boolean(fieldId);
    if (step === 2) return Boolean(serviceId);
    if (step === 3) return Boolean(requestedDate);
    return true;
  };

  const queueMatch = useMemo(
    () => (createdBooking ? myPosQ.data?.find((q) => q.booking_id === createdBooking.id) ?? null : null),
    [createdBooking, myPosQ.data],
  );

  if (showSuccessChecklist && createdBooking) {
    const isHi = i18n.language === 'hi';
    const queueReason = queueMatch
      ? isHi
        ? queueMatch.explanation_hi || queueMatch.explanation
        : queueMatch.explanation || queueMatch.explanation_hi
      : null;

    const checklistItems = [
      {
        id: 'received',
        icon: <ClipboardCheck className="h-4 w-4 text-success shrink-0" />,
        title: t('farmerExt.checklistReceived', {
          service: createdBooking.service_name ?? selectedService?.name ?? t('common.service'),
          date: createdBooking.requested_date,
        }),
        subtitle: `${selectedField?.name ?? ''} (${formatAcres(createdBooking.area_acres)})`,
        done: true,
      },
      {
        id: 'queue',
        icon: <ListOrdered className="h-4 w-4 text-primary shrink-0" />,
        title: queueMatch
          ? t('farmerExt.checklistQueue', {
              rank: queueMatch.rank,
              total: queueMatch.queue_size ?? '—',
            })
          : t('farmerExt.checklistQueuePending'),
        subtitle: queueReason ?? undefined,
        done: Boolean(queueMatch),
      },
      {
        id: 'window',
        icon: <CalendarClock className="h-4 w-4 text-primary shrink-0" />,
        title: t('farmerExt.checklistWindow', {
          window: t(`bookings.wizard.${windowPref}`),
          date: createdBooking.requested_date,
        }),
        subtitle: `${t('common.status')}: ${createdBooking.status}`,
        done: true,
      },
      {
        id: 'estimate',
        icon: <IndianRupee className="h-4 w-4 text-success shrink-0" />,
        title: t('farmerExt.checklistEstimate', {
          amount: formatINR(createdBooking.estimated_amount ?? estCost),
        }),
        subtitle: t('common.noGstNote'),
        done: true,
      },
      {
        id: 'notify',
        icon: <Bell className="h-4 w-4 text-success shrink-0" />,
        title: t('farmerExt.checklistNotification'),
        subtitle: selectedFarmer?.phone ?? undefined,
        done: true,
      },
    ];

    return (
      <div className="space-y-4 max-w-xl mx-auto">
        <Card variant="flat" className="rounded-[24px] p-5 border border-success/40 bg-success/5 space-y-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-success text-white shadow-neu-raised-sm shrink-0">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-lg font-extrabold text-foreground">
                {t('bookings.wizard.bookingCreated')}
              </h1>
              <p className="text-xs font-semibold text-muted-foreground">
                {t('farmerExt.whatHappensNext')}
              </p>
            </div>
          </div>

          <ol className="space-y-2.5" aria-label={t('farmerExt.whatHappensNext')}>
            {checklistItems.map((item, idx) => (
              <li
                key={item.id}
                style={{ animationDelay: `${idx * 70}ms` }}
                className="flex items-start gap-3 rounded-2xl border border-border/60 bg-card/85 p-3 transition-all animate-in fade-in slide-in-from-bottom-1"
              >
                <div className="mt-0.5 flex h-7 w-7 items-center justify-center rounded-xl bg-muted shrink-0">
                  {item.icon}
                </div>
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-bold text-foreground leading-snug">{item.title}</p>
                    <Badge variant={item.done ? 'success' : 'secondary'} className="shrink-0">
                      {item.done ? '✓' : '…'}
                    </Badge>
                  </div>
                  {item.subtitle && (
                    <p className="text-xs text-muted-foreground leading-relaxed">{item.subtitle}</p>
                  )}
                </div>
              </li>
            ))}
          </ol>

          <div className="flex flex-col sm:flex-row gap-2.5 pt-1">
            <Button
              variant="primary"
              className="flex-1 h-12 font-bold"
              onClick={() => navigate('/farmer/bookings')}
            >
              {t('farmerExt.viewMyRequests')}
            </Button>
            <Button
              variant="flat"
              className="flex-1 h-12 font-bold"
              onClick={() => navigate('/farmer/home')}
            >
              {t('farmerExt.backToHome')}
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-3xl mx-auto">
      {!preselectedFarmerId && (
        <PageHeader title={t('bookings.newBooking')} subtitle="Create a machinery booking in 5 quick steps" />
      )}

      <Card variant="flat" className="rounded-[24px] p-5 border border-border/60 space-y-6">
        <Stepper steps={steps} current={step} />

        {/* Step 0: Farmer */}
        {step === 0 && (
          <div className="space-y-4">
            {!creatingFarmer ? (
              <>
                <FormField label={t('common.farmer')} required>
                  <Combobox
                    value={farmerId}
                    onChange={(id) => {
                      setFarmerId(id);
                      setFieldId('');
                    }}
                    placeholder="Search farmer by name or phone..."
                    options={(farmersQ.data?.items ?? []).map((f) => ({
                      value: f.id,
                      label: f.name,
                      sublabel: `${f.village_name ?? ''} · ${f.phone}`,
                    }))}
                  />
                </FormField>
                <Button variant="flat" size="sm" className="gap-1.5" onClick={() => setCreatingFarmer(true)}>
                  <Plus className="h-4 w-4" /> {t('bookings.wizard.createFarmerInline')}
                </Button>
              </>
            ) : (
              <div className="space-y-3 rounded-2xl border border-border p-4 bg-muted/30">
                <FormField label="Name" required>
                  <Input value={newFarmer.name} onChange={(e) => setNewFarmer((s) => ({ ...s, name: e.target.value }))} />
                </FormField>
                <FormField label="Phone" required>
                  <Input value={newFarmer.phone} onChange={(e) => setNewFarmer((s) => ({ ...s, phone: e.target.value }))} />
                </FormField>
                <FormField label="Village" required>
                  <select
                    value={newFarmer.village_id || villagesQ.data?.items[0]?.id || ''}
                    onChange={(e) => setNewFarmer((s) => ({ ...s, village_id: e.target.value }))}
                    className="h-10 w-full rounded-xl bg-input px-3 text-sm"
                  >
                    {(villagesQ.data?.items ?? []).map((v) => (
                      <option key={v.id} value={v.id}>{v.name}</option>
                    ))}
                  </select>
                </FormField>
                <div className="flex gap-2">
                  <Button variant="flat" size="sm" onClick={() => setCreatingFarmer(false)}>
                    {t('common.cancel')}
                  </Button>
                  <Button variant="primary" size="sm" onClick={() => createFarmerMut.mutate()}>
                    Save &amp; Select
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Step 1: Field */}
        {step === 1 && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {(fieldsQ.data ?? []).map((fld) => {
                const active = fieldId === fld.id;
                return (
                  <button
                    key={fld.id}
                    type="button"
                    onClick={() => setFieldId(fld.id)}
                    className={`rounded-2xl border p-4 text-left transition-all min-h-[44px] ${
                      active
                        ? 'border-primary bg-primary/10 shadow-neu-pressed-sm'
                        : 'border-border bg-background/60 hover:bg-muted'
                    }`}
                  >
                    <p className="font-bold text-foreground">{fld.name}</p>
                    <p className="text-xs text-muted-foreground capitalize">
                      {fld.crop ?? '—'} · {formatAcres(fld.area_acres)}
                      {fld.entered_unit === 'bigha' ? ` (${fld.entered_value} ${t('common.bigha')})` : ''}
                    </p>
                  </button>
                );
              })}
            </div>

            {!addingField ? (
              <Button variant="flat" size="sm" className="gap-1.5" onClick={() => setAddingField(true)}>
                <Plus className="h-4 w-4" /> {t('bookings.wizard.addFieldInline')}
              </Button>
            ) : (
              <div className="space-y-3 rounded-2xl border border-border p-4 bg-muted/30">
                <FormField label={t('common.field')} required>
                  <Input value={newField.name} onChange={(e) => setNewField((s) => ({ ...s, name: e.target.value }))} />
                </FormField>
                <FormField label="Area" required>
                  <AreaInput
                    value={newField.value}
                    unit={newField.unit}
                    bighaToAcreFactor={villageFactor}
                    onChangeValue={(v) => setNewField((s) => ({ ...s, value: v }))}
                    onChangeUnit={(u) => setNewField((s) => ({ ...s, unit: u }))}
                  />
                </FormField>
                <FormField label={t('farmerExt.cropLabel')}>
                  <select
                    value={newField.crop}
                    onChange={(e) => setNewField((s) => ({ ...s, crop: e.target.value }))}
                    className="h-10 w-full rounded-xl bg-input px-3 text-sm"
                  >
                    <option value="soybean">{t('farmerExt.crops.soybean')}</option>
                    <option value="wheat">{t('farmerExt.crops.wheat')}</option>
                    <option value="other">{t('farmerExt.crops.other')}</option>
                  </select>
                </FormField>
                <div className="flex gap-2">
                  <Button variant="flat" size="sm" onClick={() => setAddingField(false)}>
                    {t('common.cancel')}
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={createFieldMut.isPending}
                    onClick={() => createFieldMut.mutate()}
                  >
                    {t('common.save')}
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Step 2: Service */}
        {step === 2 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {(servicesQ.data?.items ?? [])
              .filter((s) => s.code !== 'small_tools')
              .map((svc) => {
                const active = serviceId === svc.id;
                const desc = SERVICE_DESCRIPTIONS[svc.code];
                return (
                  <button
                    key={svc.id}
                    type="button"
                    onClick={() => setServiceId(svc.id)}
                    className={`rounded-2xl border p-4 text-left space-y-1.5 transition-all min-h-[44px] ${
                      active
                        ? 'border-primary bg-primary/10 shadow-neu-pressed-sm'
                        : 'border-border bg-background/60 hover:bg-muted'
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <Tractor className="h-5 w-5 text-primary" />
                      <span className="font-bold">{svc.name}</span>
                    </div>
                    <p className="text-sm font-extrabold text-primary tabular-nums">
                      {formatINR(svc.rate)} / {svc.billing_basis}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {desc
                        ? i18n.language === 'hi'
                          ? desc.hi
                          : desc.en
                        : `Throughput: ${svc.throughput_acres_per_hour} ac/h`}
                    </p>
                  </button>
                );
              })}
          </div>
        )}

        {/* Step 3: Date & Window */}
        {step === 3 && (
          <div className="space-y-4">
            <FormField label={t('common.date')} required>
              <DatePicker value={requestedDate} onChange={setRequestedDate} />
            </FormField>
            <FormField label={t('bookings.wizard.preferredWindow')}>
              <RadioGroup
                value={windowPref}
                onValueChange={setWindowPref}
                className="grid grid-cols-1 sm:grid-cols-2 gap-2"
              >
                {(['morning', 'afternoon', 'evening', 'anytime'] as const).map((w) => (
                  <label
                    key={w}
                    className="flex items-center gap-2 rounded-xl border border-border bg-background/60 p-3 text-sm font-medium cursor-pointer"
                  >
                    <RadioGroupItem value={w} />
                    {t(`bookings.wizard.${w}`)}
                  </label>
                ))}
              </RadioGroup>
            </FormField>
            <FormField label={t('common.notes')}>
              <Textarea
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Field landmark or remarks..."
              />
            </FormField>
          </div>
        )}

        {/* Step 4: Review */}
        {step === 4 && (
          <CardContent className="p-0 space-y-3">
            <div className="rounded-2xl border border-border bg-muted/30 p-4 space-y-2 text-sm">
              {selectedFarmer && (
                <div className="flex justify-between">
                  <span className="text-muted-foreground">{t('common.farmer')}</span>
                  <strong>
                    {selectedFarmer.name} ({selectedFarmer.village_name})
                  </strong>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.field')}</span>
                <strong>
                  {selectedField?.name} ({formatAcres(estArea)})
                </strong>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.service')}</span>
                <strong>{selectedService?.name}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.date')}</span>
                <strong>
                  {requestedDate} ({t(`bookings.wizard.${windowPref}`)})
                </strong>
              </div>
              <div className="flex justify-between pt-2 border-t border-border">
                <span className="text-muted-foreground">{t('bookings.wizard.estimatedCost')}</span>
                <strong className="text-lg text-primary tabular-nums">{formatINR(estCost)}</strong>
              </div>
            </div>
            {submitError && (
              <ErrorState title={t('common.errorTitle')} message={submitError} />
            )}
          </CardContent>
        )}

        {/* Footer Controls */}
        <div className="flex items-center justify-between pt-2 border-t border-border/60">
          <Button
            type="button"
            variant="flat"
            disabled={step === (preselectedFarmerId ? 1 : 0)}
            onClick={() => setStep((s) => Math.max(preselectedFarmerId ? 1 : 0, s - 1))}
            className="gap-1.5 min-h-[44px]"
          >
            <ArrowLeft className="h-4 w-4" /> {t('common.back')}
          </Button>

          {step < 4 ? (
            <Button
              type="button"
              variant="primary"
              disabled={!canProceed()}
              onClick={() => setStep((s) => s + 1)}
              className="gap-1.5 min-h-[44px]"
            >
              {t('common.next')} <ArrowRight className="h-4 w-4" />
            </Button>
          ) : (
            <Button
              type="button"
              variant="primary"
              disabled={createBookingMut.isPending}
              onClick={() => createBookingMut.mutate()}
              className="gap-1.5 min-h-[44px]"
            >
              <CheckCircle2 className="h-4 w-4" />
              {createBookingMut.isPending ? t('common.loading') : t('common.submit')}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}
