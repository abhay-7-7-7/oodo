import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { ArrowLeft, ArrowRight, CheckCircle2, Plus, Tractor } from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  Combobox,
  DatePicker,
  FormField,
  Input,
  RadioGroup,
  RadioGroupItem,
  Stepper,
  Textarea,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type { Booking, Farmer, Field, Service, Village } from '@/lib/api/types';
import { bighaToAcres, formatAcres, formatINR, mulMoney } from '@/lib/money';
import { todayIST } from '@/lib/dates';
import { AreaInput } from '@/components/shared/AreaInput';
import { PageHeader } from '@/components/shared/LayoutHelpers';

export interface BookingWizardProps {
  preselectedFarmerId?: string;
  preselectedServiceId?: string;
  preselectedDate?: string;
  redirectAfter?: string;
  onComplete?: (booking: Booking) => void;
}

export function BookingWizard({
  preselectedFarmerId,
  preselectedServiceId,
  preselectedDate,
  redirectAfter = '/bookings',
  onComplete,
}: BookingWizardProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [step, setStep] = useState(preselectedFarmerId ? 1 : 0);
  const [farmerId, setFarmerId] = useState(preselectedFarmerId ?? '');
  const [creatingFarmer, setCreatingFarmer] = useState(false);
  const [newFarmer, setNewFarmer] = useState({ name: '', phone: '', village_id: '' });

  const [fieldId, setFieldId] = useState('');
  const [addingField, setAddingField] = useState(false);
  const [newField, setNewField] = useState({ name: 'Main Plot', value: '4', unit: 'bigha' as 'acre' | 'bigha', crop: 'soybean' });

  const [serviceId, setServiceId] = useState(preselectedServiceId ?? '');
  const [requestedDate, setRequestedDate] = useState(preselectedDate || todayIST());
  const [windowPref, setWindowPref] = useState('morning');
  const [notes, setNotes] = useState('');

  const farmersQ = useQuery({
    queryKey: ['farmers-all'],
    queryFn: () => request<Paginated<Farmer>>('/farmers?limit=100'),
    enabled: !preselectedFarmerId,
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

  const selectedFarmer = useMemo(
    () => farmersQ.data?.items.find((f) => f.id === farmerId) ?? null,
    [farmersQ.data, farmerId],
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
      toast.success(t('bookings.wizard.bookingCreated'));
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      if (onComplete) {
        onComplete(b);
      } else {
        navigate(redirectAfter);
      }
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to create booking'),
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
                  <Button variant="flat" size="sm" onClick={() => setCreatingFarmer(false)}>Cancel</Button>
                  <Button variant="primary" size="sm" onClick={() => createFarmerMut.mutate()}>Save &amp; Select</Button>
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
                    className={`rounded-2xl border p-4 text-left transition-all ${
                      active
                        ? 'border-primary bg-primary/10 shadow-neu-pressed-sm'
                        : 'border-border bg-background/60 hover:bg-muted'
                    }`}
                  >
                    <p className="font-bold text-foreground">{fld.name}</p>
                    <p className="text-xs text-muted-foreground capitalize">
                      {fld.crop ?? '—'} · {formatAcres(fld.area_acres)}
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
                <FormField label="Field Name" required>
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
                <div className="flex gap-2">
                  <Button variant="flat" size="sm" onClick={() => setAddingField(false)}>Cancel</Button>
                  <Button variant="primary" size="sm" onClick={() => createFieldMut.mutate()}>Save Field</Button>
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
                return (
                  <button
                    key={svc.id}
                    type="button"
                    onClick={() => setServiceId(svc.id)}
                    className={`rounded-2xl border p-4 text-left space-y-1.5 transition-all ${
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
                      Throughput: {svc.throughput_acres_per_hour} ac/h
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
              <RadioGroup value={windowPref} onValueChange={setWindowPref} className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {(['morning', 'afternoon', 'evening', 'anytime'] as const).map((w) => (
                  <label key={w} className="flex items-center gap-2 rounded-xl border border-border bg-background/60 p-3 text-sm font-medium cursor-pointer">
                    <RadioGroupItem value={w} />
                    {t(`bookings.wizard.${w}`)}
                  </label>
                ))}
              </RadioGroup>
            </FormField>
            <FormField label={t('common.notes')}>
              <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Field landmark or remarks..." />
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
                  <strong>{selectedFarmer.name} ({selectedFarmer.village_name})</strong>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.field')}</span>
                <strong>{selectedField?.name} ({formatAcres(estArea)})</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.service')}</span>
                <strong>{selectedService?.name}</strong>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">{t('common.date')}</span>
                <strong>{requestedDate} ({windowPref})</strong>
              </div>
              <div className="flex justify-between pt-2 border-t border-border">
                <span className="text-muted-foreground">{t('bookings.wizard.estimatedCost')}</span>
                <strong className="text-lg text-primary tabular-nums">{formatINR(estCost)}</strong>
              </div>
            </div>
          </CardContent>
        )}

        {/* Footer Controls */}
        <div className="flex items-center justify-between pt-2 border-t border-border/60">
          <Button
            type="button"
            variant="flat"
            disabled={step === (preselectedFarmerId ? 1 : 0)}
            onClick={() => setStep((s) => Math.max(preselectedFarmerId ? 1 : 0, s - 1))}
            className="gap-1.5"
          >
            <ArrowLeft className="h-4 w-4" /> {t('common.back')}
          </Button>

          {step < 4 ? (
            <Button
              type="button"
              variant="primary"
              disabled={!canProceed()}
              onClick={() => setStep((s) => s + 1)}
              className="gap-1.5"
            >
              {t('common.next')} <ArrowRight className="h-4 w-4" />
            </Button>
          ) : (
            <Button
              type="button"
              variant="primary"
              disabled={createBookingMut.isPending}
              onClick={() => createBookingMut.mutate()}
              className="gap-1.5"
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
