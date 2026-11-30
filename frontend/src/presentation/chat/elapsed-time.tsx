"use client";

import { useEffect, useState } from "react";

export function ElapsedTime({ className = "" }: { className?: string }) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const startedAt = Date.now();
    const interval = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000));
    }, 1000);
    return () => window.clearInterval(interval);
  }, []);

  if (elapsed === 0) return null;

  return (
    <span aria-hidden="true" className={`tabular-nums ${className}`}>
      · {elapsed}s
    </span>
  );
}
