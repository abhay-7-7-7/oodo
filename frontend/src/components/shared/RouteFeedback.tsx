import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { usePrefersReducedMotion } from '@/lib/usePrefersReducedMotion';

const ROUTE_TITLES: Array<[RegExp, string]> = [
  [/^\/login$/, 'Sign In · Dharti'],
  [/^\/$/, 'Dashboard · Dharti'],
  [/^\/activity/, 'Live Activity · Dharti'],
  [/^\/demo/, 'Demo Split Screen · Dharti'],
  [/^\/map/, 'GeoRoute Map · Dharti'],
  [/^\/agripulse\/plans/, 'AgriPulse Plan · Dharti'],
  [/^\/agripulse/, 'AgriPulse · Dharti'],
  [/^\/bookings\/queue/, 'FairQueue · Dharti'],
  [/^\/bookings/, 'Bookings · Dharti'],
  [/^\/schedule/, 'Scheduler · Dharti'],
  [/^\/jobs/, 'Jobs · Dharti'],
  [/^\/evidence/, 'FieldProof Review · Dharti'],
  [/^\/billing/, 'Billing & Invoices · Dharti'],
  [/^\/farmer/, 'Farmer · Dharti'],
  [/^\/operator/, 'Operator · Dharti'],
];

export function RouteFeedback() {
  const location = useLocation();
  const reduced = usePrefersReducedMotion();
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const match = ROUTE_TITLES.find(([re]) => re.test(location.pathname));
    document.title = match ? match[1] : 'Dharti Agri Rentals | धरती कृषि यंत्र';

    if (reduced) {
      setProgress(0);
      return;
    }
    setProgress(45);
    const t1 = window.setTimeout(() => setProgress(90), 80);
    const t2 = window.setTimeout(() => setProgress(0), 240);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [location.pathname, reduced]);

  if (progress === 0) return null;

  return (
    <div
      aria-hidden="true"
      className="fixed top-0 left-0 right-0 z-50 h-0.5 bg-transparent pointer-events-none"
    >
      <div
        className="h-full bg-primary transition-all duration-150 ease-out"
        style={{ width: `${progress}%` }}
      />
    </div>
  );
}
