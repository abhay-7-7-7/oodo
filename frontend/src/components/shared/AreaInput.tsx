import { useTranslation } from 'react-i18next';
import { Input, SegmentedControl } from '@/components/ui';
import { acresToBigha, bighaToAcres } from '@/lib/money';

export interface AreaInputProps {
  value: string;
  unit: 'acre' | 'bigha';
  bighaToAcreFactor?: string | number;
  onChangeValue: (value: string) => void;
  onChangeUnit: (unit: 'acre' | 'bigha') => void;
  id?: string;
}

export function AreaInput({
  value,
  unit,
  bighaToAcreFactor = '0.6250',
  onChangeValue,
  onChangeUnit,
  id,
}: AreaInputProps) {
  const { t } = useTranslation();
  const num = Number(value);
  const hasVal = value !== '' && Number.isFinite(num) && num > 0;
  const convertedAcres = hasVal
    ? unit === 'bigha'
      ? Number(bighaToAcres(value, bighaToAcreFactor)).toFixed(2)
      : Number(value).toFixed(2)
    : '0.00';
  const convertedBigha = hasVal
    ? unit === 'acre'
      ? Number(acresToBigha(value, bighaToAcreFactor)).toFixed(2)
      : Number(value).toFixed(2)
    : '0.00';

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          id={id}
          type="number"
          step="0.1"
          min="0.1"
          value={value}
          onChange={(e) => onChangeValue(e.target.value)}
          placeholder={unit === 'bigha' ? 'e.g. 4' : 'e.g. 2.5'}
          className="flex-1 min-w-[120px] tabular-nums"
        />
        <SegmentedControl
          ariaLabel="Area unit"
          value={unit}
          onChange={onChangeUnit}
          options={[
            { value: 'acre', label: t('common.acres') },
            { value: 'bigha', label: t('common.bigha') },
          ]}
        />
      </div>
      <p className="text-xs font-medium text-muted-foreground tabular-nums">
        {unit === 'bigha'
          ? t('bookings.wizard.liveConversion', {
              acres: convertedAcres,
              factor: Number(bighaToAcreFactor).toFixed(3),
            })
          : `= ${convertedBigha} ${t('common.bigha')} (1 ${t('common.bigha')} = ${Number(bighaToAcreFactor).toFixed(3)} ac)`}
      </p>
    </div>
  );
}
