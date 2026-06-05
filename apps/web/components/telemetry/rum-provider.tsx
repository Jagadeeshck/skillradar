"use client";

import { useEffect } from "react";
import { initRum } from "@/lib/rum";

export function RUMProvider() {
  useEffect(() => {
    initRum();
  }, []);

  return null;
}
