import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { usePrefersReducedMotion } from '@/lib/usePrefersReducedMotion';

export interface NumberTickerProps {
  value: number;
  durationMs?: number;
  format?: (val: number) => string;
  className?: string;
}

/**
 * Smoothly animates between numeric values using requestAnimationFrame.
 * Respects `prefers-reduced-motion` by jumping immediately to the target value.
 */
export function NumberTicker({
  value,
  durationMs = 420,
  format = (n) => String(Math.round(n)),
  className = '',
}: NumberTickerProps) {
  const reduced = usePrefersReducedMotion();
  const [display, setDisplay] = useState(value);
  const fromRef = useRef(value);

  useEffect(() => {
    if (reduced || durationMs <= 0 || !Number.isFinite(value)) {
      fromRef.current = value;
      setDisplay(value);
      return;
    }

    const startVal = fromRef.current;
    if (startVal === value) return;

    const startTime = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / durationMs);
      // easeOutCubic
      const eased = 1 - Math.pow(1 - progress, 3);
      const next = startVal + (value - startVal) * eased;
      setDisplay(next);
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      } else {
        fromRef.current = value;
        setDisplay(value);
      }
    };

    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      fromRef.current = value;
    };
  }, [value, durationMs, reduced]);

  return <span className={`tabular-nums ${className}`}>{format(display)}</span>;
}

export interface FlipListProps<T> {
  items: T[];
  getKey: (item: T) => string;
  renderItem: (item: T, index: number) => React.ReactNode;
  className?: string;
  durationMs?: number;
}

/**
 * Animates item position changes using First-Last-Invert-Play (FLIP).
 * Skips transforms under `prefers-reduced-motion`.
 */
export function FlipList<T>({
  items,
  getKey,
  renderItem,
  className = 'space-y-2.5',
  durationMs = 220,
}: FlipListProps<T>) {
  const reduced = usePrefersReducedMotion();
  const nodeRefs = useRef<Map<string, HTMLDivElement>>(new Map());
  const prevTopsRef = useRef<Map<string, number>>(new Map());

  const setNodeRef = (key: string) => (el: HTMLDivElement | null) => {
    if (el) {
      nodeRefs.current.set(key, el);
    } else {
      nodeRefs.current.delete(key);
    }
  };

  useLayoutEffect(() => {
    if (reduced) {
      prevTopsRef.current.clear();
      return;
    }

    const nextTops = new Map<string, number>();
    for (const item of items) {
      const k = getKey(item);
      const el = nodeRefs.current.get(k);
      if (!el) continue;
      const rect = el.getBoundingClientRect();
      nextTops.set(k, rect.top);

      const prevTop = prevTopsRef.current.get(k);
      if (prevTop !== undefined) {
        const deltaY = prevTop - rect.top;
        if (Math.abs(deltaY) > 1) {
          el.style.transition = 'none';
          el.style.transform = `translateY(${deltaY}px)`;
          // Force reflow
          void el.offsetHeight;
          el.style.transition = `transform ${durationMs}ms cubic-bezier(0.22, 1, 0.36, 1)`;
          el.style.transform = 'translateY(0)';
        }
      }
    }
    prevTopsRef.current = nextTops;
  }, [items, getKey, durationMs, reduced]);

  return (
    <div className={className}>
      {items.map((item, idx) => {
        const k = getKey(item);
        return (
          <div key={k} ref={setNodeRef(k)}>
            {renderItem(item, idx)}
          </div>
        );
      })}
    </div>
  );
}
