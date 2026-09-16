import { create } from "zustand";

interface AppState {
  threshold: number;
  speed: number;
  live: boolean;
  cursor: number;
  setThreshold: (t: number) => void;
  setSpeed: (s: number) => void;
  toggleLive: () => void;
  setLive: (v: boolean) => void;
  setCursor: (c: number) => void;
  advanceCursor: (max: number) => void;
  restart: () => void;
}

export const useAppStore = create<AppState>((set) => ({
  threshold: 0.4,
  speed: 12,
  live: false,
  cursor: 0,
  setThreshold: (threshold) => set({ threshold }),
  setSpeed: (speed) => set({ speed }),
  toggleLive: () => set((s) => ({ live: !s.live })),
  setLive: (live) => set({ live }),
  setCursor: (cursor) => set({ cursor }),
  advanceCursor: (max) =>
    set((s) => ({ cursor: Math.min(s.cursor + s.speed, max) })),
  restart: () => set({ cursor: 0 }),
}));
