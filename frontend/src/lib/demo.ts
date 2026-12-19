export function useDemoFixtures(): boolean {
  return process.env.NEXT_PUBLIC_USE_DEMO_FIXTURES === "true";
}
