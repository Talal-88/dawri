// Chimes made with the Web Audio API, so no audio files are needed. Browsers only allow
// sound after a user gesture, so the AudioContext is created when the user turns sound on.

type AudioContextClass = typeof AudioContext;

let context: AudioContext | null = null;

function audioContextClass(): AudioContextClass | null {
  const w = window as Window & { webkitAudioContext?: AudioContextClass };
  return window.AudioContext ?? w.webkitAudioContext ?? null;
}

export function soundSupported(): boolean {
  return audioContextClass() !== null;
}

/** Must be called from a click or tap handler. */
export async function unlockSound(): Promise<boolean> {
  const Ctor = audioContextClass();
  if (Ctor === null) return false;
  context ??= new Ctor();
  if (context.state === 'suspended') await context.resume();
  return context.state === 'running';
}

function tone(ctx: AudioContext, frequency: number, start: number, duration: number): void {
  const oscillator = ctx.createOscillator();
  const gain = ctx.createGain();
  oscillator.type = 'sine';
  oscillator.frequency.value = frequency;
  // Short attack and exponential decay sound like a bell instead of a beep.
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(0.4, start + 0.02);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
  oscillator.connect(gain).connect(ctx.destination);
  oscillator.start(start);
  oscillator.stop(start + duration + 0.05);
}

/** Two soft notes for "almost your turn", three rising notes repeated for "called". */
export function playChime(kind: 'near' | 'called'): void {
  if (context === null || context.state !== 'running') return;
  const now = context.currentTime;
  const notes = kind === 'near' ? [660, 880] : [523, 659, 784, 523, 659, 784];
  notes.forEach((frequency, index) => {
    const gap = kind === 'called' && index >= 3 ? 0.35 : 0;
    tone(context as AudioContext, frequency, now + index * 0.18 + gap, 0.5);
  });
}

export const VIBRATION_PATTERNS = {
  near: [200, 100, 200],
  called: [500, 200, 500, 200, 800],
} as const;

export function vibrate(kind: 'near' | 'called'): void {
  if (typeof navigator.vibrate === 'function') navigator.vibrate([...VIBRATION_PATTERNS[kind]]);
}
