import "@testing-library/jest-dom";

// Polyfill ResizeObserver for Recharts ResponsiveContainer inside jsdom tests.
class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

globalThis.ResizeObserver = MockResizeObserver as unknown as typeof ResizeObserver;
