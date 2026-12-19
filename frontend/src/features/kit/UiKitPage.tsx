import { useState } from 'react';
import { Moon, Sun, Tractor, Users, AlertTriangle } from 'lucide-react';
import {
  Avatar,
  AvatarFallback,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Checkbox,
  ConfirmDialog,
  DatePicker,
  EmptyState,
  ErrorState,
  FormField,
  Heading,
  Input,
  Pagination,
  Progress,
  RadioGroup,
  RadioGroupItem,
  SegmentedControl,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  Separator,
  Slider,
  StatTile,
  StatusBadge,
  Stepper,
  Switch,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Text,
  Textarea,
  Timeline,
  TimePicker,
} from '@/components/ui';
import { AreaInput } from '@/components/shared/AreaInput';
import { useUiStore } from '@/lib/stores/uiStore';

export function UiKitPage() {
  const theme = useUiStore((s) => s.theme);
  const toggleTheme = useUiStore((s) => s.toggleTheme);
  const [checked, setChecked] = useState(true);
  const [sw, setSw] = useState(false);
  const [sliderVal, setSliderVal] = useState(1.2);
  const [date, setDate] = useState('2026-12-19');
  const [time, setTime] = useState('09:30');
  const [seg, setSeg] = useState<'today' | 'week' | 'season'>('today');
  const [radio, setRadio] = useState('upi');
  const [area, setArea] = useState('4');
  const [areaUnit, setAreaUnit] = useState<'acre' | 'bigha'>('bigha');
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [offset, setOffset] = useState(0);

  return (
    <div className="min-h-screen bg-background p-6 sm:p-10 space-y-8 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Heading size="h1">Dharti UI Kit (Kitchen Sink)</Heading>
          <Text variant="muted">
            Neumorphic components from gisketch-neumorphism + custom Radix wrappers
          </Text>
        </div>
        <Button variant="flat" onClick={toggleTheme} className="gap-2">
          {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          {theme === 'dark' ? 'Switch to Light' : 'Switch to Dark'}
        </Button>
      </div>

      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatTile label="Income (Season)" value="₹12,48,500.00" subtext="+14% vs last season" icon={<Tractor className="h-5 w-5" />} tone="primary" />
        <StatTile label="Outstanding Dues" value="₹1,14,200.50" subtext="18 open invoices" icon={<AlertTriangle className="h-5 w-5" />} tone="warning" />
        <StatTile label="Active Farmers" value="1,204" subtext="40 villages" icon={<Users className="h-5 w-5" />} tone="info" />
        <StatTile label="Utilisation" value="74%" subtext="25 machines" tone="success" />
      </section>

      <Card variant="flat" className="rounded-[24px]">
        <CardHeader>
          <CardTitle>Buttons &amp; Badges</CardTitle>
          <CardDescription>All real gisketch-neumorphism variants</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <Button variant="primary">Primary</Button>
            <Button variant="flat">Flat</Button>
            <Button variant="pressed">Pressed</Button>
            <Button variant="success">Success</Button>
            <Button variant="warning">Warning</Button>
            <Button variant="destructive" onClick={() => setConfirmOpen(true)}>Destructive</Button>
            <Button variant="ghost">Ghost</Button>
          </div>
          <Separator />
          <div className="flex flex-wrap gap-2 items-center">
            <Badge variant="primary">Primary</Badge>
            <Badge variant="success">Verified</Badge>
            <Badge variant="warning">Requested</Badge>
            <Badge variant="destructive">Broken</Badge>
            <StatusBadge status="in_progress" />
            <StatusBadge status="overdue" />
            <StatusBadge status="paid" />
            <Avatar>
              <AvatarFallback>DP</AvatarFallback>
            </Avatar>
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card variant="flat" className="rounded-[24px]">
          <CardHeader>
            <CardTitle>Form Controls</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <FormField label="Farmer Name" required description="Hindi or English name">
              <Input placeholder="रामेश पटेल" />
            </FormField>
            <FormField label="Field Area">
              <AreaInput value={area} unit={areaUnit} onChangeValue={setArea} onChangeUnit={setAreaUnit} />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Date">
                <DatePicker value={date} onChange={setDate} />
              </FormField>
              <FormField label="Start Time">
                <TimePicker value={time} onChange={setTime} />
              </FormField>
            </div>
            <FormField label="Service">
              <Select defaultValue="rotavator">
                <SelectTrigger placeholder="Choose service" />
                <SelectContent>
                  <SelectItem value="rotavator">Tractor + Rotavator</SelectItem>
                  <SelectItem value="seed_drill">Seed Drill</SelectItem>
                  <SelectItem value="combine">Combine Harvester</SelectItem>
                </SelectContent>
              </Select>
            </FormField>
            <FormField label="Notes">
              <Textarea placeholder="Field landmarks or remarks..." />
            </FormField>
            <div className="flex flex-wrap items-center gap-6">
              <label className="flex items-center gap-2 text-sm font-medium">
                <Checkbox checked={checked} onCheckedChange={setChecked} />
                Billable
              </label>
              <label className="flex items-center gap-2 text-sm font-medium">
                <Switch checked={sw} onCheckedChange={setSw} />
                Active
              </label>
            </div>
            <RadioGroup value={radio} onValueChange={setRadio} orientation="horizontal" className="gap-4">
              <label className="flex items-center gap-2 text-sm"><RadioGroupItem value="cash" /> Cash</label>
              <label className="flex items-center gap-2 text-sm"><RadioGroupItem value="upi" /> UPI</label>
              <label className="flex items-center gap-2 text-sm"><RadioGroupItem value="bank" /> Bank</label>
            </RadioGroup>
            <div className="space-y-2">
              <Text variant="small">Rain multiplier: {sliderVal.toFixed(1)}x</Text>
              <Slider min={1} max={2} step={0.1} value={sliderVal} onValueChange={setSliderVal} />
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card variant="convex" className="rounded-[24px] p-6 space-y-4">
            <CardTitle>Navigation &amp; Progress</CardTitle>
            <SegmentedControl
              value={seg}
              onChange={setSeg}
              options={[
                { value: 'today', label: 'Today' },
                { value: 'week', label: 'Week' },
                { value: 'season', label: 'Season' },
              ]}
            />
            <Tabs defaultValue="tab1">
              <TabsList>
                <TabsTrigger value="tab1">Overview</TabsTrigger>
                <TabsTrigger value="tab2">Timeline</TabsTrigger>
              </TabsList>
              <TabsContent value="tab1" className="space-y-3">
                <Text variant="small">Service progress (182 / 250 h)</Text>
                <Progress value={72} indicatorVariant="warning" />
                <Progress value={95} indicatorVariant="destructive" />
                <Progress value={40} indicatorVariant="success" />
              </TabsContent>
              <TabsContent value="tab2">
                <Timeline
                  events={[
                    { id: '1', label: 'Requested', timestamp: '09:00 AM', state: 'done' },
                    { id: '2', label: 'Scheduled (TR-01)', timestamp: '10:30 AM', state: 'current' },
                    { id: '3', label: 'Completed & Verified', state: 'pending' },
                  ]}
                />
              </TabsContent>
            </Tabs>
            <Stepper
              steps={[{ label: 'Farmer' }, { label: 'Field' }, { label: 'Service' }, { label: 'Review' }]}
              current={2}
            />
            <Pagination total={60} limit={10} offset={offset} onPageChange={setOffset} />
          </Card>

          <EmptyState title="No bookings yet" description="Create a booking to see it here." action={<Button variant="primary" size="sm">New booking</Button>} />
          <ErrorState message="Mock error preview" onRetry={() => undefined} />
        </div>
      </div>

      <ConfirmDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title="Confirm destructive action"
        description="This action cannot be undone. Are you sure?"
        destructive
        onConfirm={() => setConfirmOpen(false)}
      />
    </div>
  );
}
