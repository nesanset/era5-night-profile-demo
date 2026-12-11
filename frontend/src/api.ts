import type {
  City,
  NightProfile,
  NightsResponse,
  RangeId,
} from "./types";

async function requestJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: string }
      | null;
    throw new Error(body?.detail ?? `Ошибка запроса: ${response.status}`);
  }
  return (await response.json()) as T;
}

export function getCities(): Promise<City[]> {
  return requestJson("/api/cities");
}

export function getNights(
  city: string,
  month: number,
  range: RangeId,
  page: number,
): Promise<NightsResponse> {
  const query = new URLSearchParams({
    city,
    month: String(month),
    range,
    page: String(page),
  });
  return requestJson(`/api/nights?${query}`);
}

export function getNightProfile(
  city: string,
  date: string,
): Promise<NightProfile> {
  const query = new URLSearchParams({ city });
  return requestJson(`/api/nights/${date}/profile?${query}`);
}
