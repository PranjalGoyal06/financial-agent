import { useLocalStorage } from "@mantine/hooks";

import type { ModelCatalog } from "../api/types";

export interface ModelChoice {
  provider: string;
  model: string;
}

const KEY = "paisa.model";

/** The chat model the user picked; null means "use the backend's chat route default". */
export function useModelChoice() {
  return useLocalStorage<ModelChoice | null>({
    key: KEY,
    defaultValue: null,
    getInitialValueInEffect: false,
  });
}

export interface ModelOption {
  group: string;
  items: { value: string; label: string }[];
}

export const encodeChoice = (c: ModelChoice) => `${c.provider}::${c.model}`;

export function decodeChoice(value: string | null): ModelChoice | null {
  if (!value) return null;
  const i = value.indexOf("::");
  if (i < 0) return null;
  return { provider: value.slice(0, i), model: value.slice(i + 2) };
}

/** Group configured providers' models for a Select; local models are labelled so they are easy to avoid. */
export function modelOptions(catalog: ModelCatalog | undefined): ModelOption[] {
  if (!catalog) return [];
  return catalog.providers
    .filter((p) => p.configured && p.models.length > 0)
    .map((p) => ({
      group: p.label,
      items: p.models.map((m) => ({
        value: encodeChoice({ provider: p.id, model: m }),
        label: p.local ? `${m} (local)` : m,
      })),
    }));
}

/** Keep a stored choice only while the catalog still offers it. */
export function validChoice(
  choice: ModelChoice | null,
  catalog: ModelCatalog | undefined,
): ModelChoice | null {
  if (!choice || !catalog) return null;
  const provider = catalog.providers.find((p) => p.id === choice.provider && p.configured);
  return provider?.models.includes(choice.model) ? choice : null;
}
