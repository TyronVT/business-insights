import '@testing-library/jest-dom/vitest'

// jsdom has no ResizeObserver (tooltips watch whether text is cut off).
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
} as unknown as typeof ResizeObserver
