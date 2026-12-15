interface DampedSpring {
  set(target: number): void;
  teleport(target: number): void;
}

export function createDampedSpring(opts: {
  from: number;
  k?: number;
  d?: number;
  onUpdate: (val: number) => void;
}): DampedSpring {
  const reduceMotion = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const s = {
    x: opts.from,
    v: 0,
    target: opts.from,
    k: opts.k || 190,
    d: opts.d || 19,
    raf: 0,
    onUpdate: opts.onUpdate,
  };
  function tick(): void {
    const a = -s.k * (s.x - s.target) - s.d * s.v;
    s.v += a / 60;
    s.x += s.v / 60;
    s.onUpdate(s.x);
    if (Math.abs(s.v) > 0.02 || Math.abs(s.x - s.target) > 0.02) {
      s.raf = requestAnimationFrame(tick);
    } else {
      s.x = s.target;
      s.v = 0;
      s.onUpdate(s.x);
      s.raf = 0;
    }
  }
  return {
    set(target: number): void {
      s.target = target;
      if (reduceMotion) {
        s.x = target;
        s.v = 0;
        s.onUpdate(target);
        return;
      }
      if (!s.raf) s.raf = requestAnimationFrame(tick);
    },
    teleport(target: number): void {
      s.x = target;
      s.target = target;
      s.v = 0;
      if (s.raf) {
        cancelAnimationFrame(s.raf);
        s.raf = 0;
      }
      s.onUpdate(target);
    },
  };
}
