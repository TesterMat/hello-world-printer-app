"use client";
import { useEffect } from "react";
import { BASE } from "@/lib/data";

export function SW() {
  useEffect(() => {
    if ("serviceWorker" in navigator && location.hostname !== "localhost") {
      navigator.serviceWorker.register(`${BASE}/sw.js`).catch(() => {});
    }
  }, []);
  return null;
}
