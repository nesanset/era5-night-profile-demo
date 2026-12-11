export type RangeId = "cold" | "target" | "warm";

export interface City {
  id: string;
  name: string;
  timezone: string;
}

export interface NightSummary {
  date: string;
  q: number;
  t21: number;
  t08: number;
  complete: boolean;
  event: boolean | null;
}

export interface NightsResponse {
  city: string;
  month: number;
  range: RangeId;
  page: number;
  page_size: number;
  total: number;
  pages: number;
  summary: {
    complete: number;
    incomplete: number;
    with_event: number;
    without_event: number;
    outside_ranges: number;
    unclassifiable: number;
  };
  items: NightSummary[];
}

export interface ProfilePoint {
  time: string;
  temperature: number | null;
}

export interface ProfileSeries {
  cell: string;
  name: string;
  location: string;
  category: "center" | "inside" | "outside";
  points: ProfilePoint[];
}

export interface NightProfile {
  city: string;
  city_name: string;
  date: string;
  q: number | null;
  t21: number | null;
  t08: number | null;
  complete: boolean;
  event: boolean | null;
  series: ProfileSeries[];
}
