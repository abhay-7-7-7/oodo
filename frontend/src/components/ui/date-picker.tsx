import { useState } from 'react';
import { DayPicker } from 'react-day-picker';
import { Calendar as CalendarIcon, Clock } from 'lucide-react';
import { format, parseISO, isValid } from 'date-fns';
import { Button } from 'gisketch-neumorphism';
import { Popover, PopoverContent, PopoverTrigger } from './overlays';
import { cn } from '@/lib/utils';

export function Calendar({
  className,
  ...props
}: React.ComponentProps<typeof DayPicker>) {
  return (
    <DayPicker
      className={cn('p-2', className)}
      classNames={{
        months: 'flex flex-col sm:flex-row gap-4',
        month: 'space-y-3',
        caption: 'flex justify-center pt-1 relative items-center font-semibold text-sm',
        caption_label: 'text-sm font-bold',
        nav: 'space-x-1 flex items-center',
        nav_button:
          'h-7 w-7 inline-flex items-center justify-center rounded-lg border border-border bg-background hover:bg-muted text-foreground',
        nav_button_previous: 'absolute left-1',
        nav_button_next: 'absolute right-1',
        table: 'w-full border-collapse space-y-1',
        head_row: 'flex',
        head_cell: 'text-muted-foreground rounded-md w-9 font-semibold text-xs',
        row: 'flex w-full mt-1',
        cell: 'h-9 w-9 text-center text-sm p-0 relative',
        day: 'h-9 w-9 p-0 font-medium rounded-xl hover:bg-muted transition-colors inline-flex items-center justify-center',
        day_selected:
          'bg-primary text-primary-foreground hover:bg-primary/90 font-bold shadow-neu-raised-sm',
        day_today: 'border border-primary text-primary font-bold',
        day_outside: 'text-muted-foreground/50',
        day_disabled: 'text-muted-foreground/40 cursor-not-allowed',
      }}
      {...props}
    />
  );
}

export interface DatePickerProps {
  value?: string; // YYYY-MM-DD
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  id?: string;
}

export function DatePicker({
  value,
  onChange,
  placeholder = 'Pick a date',
  disabled,
  className,
  id,
}: DatePickerProps) {
  const [open, setOpen] = useState(false);
  const parsed = value ? parseISO(`${value}T12:00:00`) : undefined;
  const selected = parsed && isValid(parsed) ? parsed : undefined;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          type="button"
          variant="flat"
          disabled={disabled}
          className={cn(
            'w-full justify-start gap-2 text-left font-medium border border-border shadow-neu-pressed-sm rounded-xl px-3.5 h-10',
            !selected && 'text-muted-foreground',
            className,
          )}
        >
          <CalendarIcon className="h-4 w-4 text-primary shrink-0" />
          <span className="truncate">{selected ? format(selected, 'dd MMM yyyy') : placeholder}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-1" align="start">
        <Calendar
          mode="single"
          selected={selected}
          onSelect={(date) => {
            if (date) {
              onChange(format(date, 'yyyy-MM-dd'));
              setOpen(false);
            }
          }}
          initialFocus
        />
      </PopoverContent>
    </Popover>
  );
}

export interface TimePickerProps {
  value: string; // HH:mm
  onChange: (value: string) => void;
  minHour?: number;
  maxHour?: number;
  stepMinutes?: number;
  id?: string;
  className?: string;
}

export function TimePicker({
  value,
  onChange,
  minHour = 6,
  maxHour = 20,
  stepMinutes = 15,
  id,
  className,
}: TimePickerProps) {
  const options: string[] = [];
  for (let h = minHour; h <= maxHour; h++) {
    for (let m = 0; m < 60; m += stepMinutes) {
      if (h === maxHour && m > 0) break;
      options.push(`${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`);
    }
  }
  if (value && !options.includes(value)) {
    options.push(value);
    options.sort();
  }

  return (
    <div className={cn('relative flex items-center', className)}>
      <Clock className="pointer-events-none absolute left-3 h-4 w-4 text-primary" />
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-10 w-full rounded-xl bg-input pl-9 pr-3 text-sm font-medium text-foreground shadow-neu-pressed-sm focus-visible:ring-2 focus-visible:ring-ring"
      >
        {options.map((opt) => (
          <option key={opt} value={opt}>
            {opt}
          </option>
        ))}
      </select>
    </div>
  );
}
