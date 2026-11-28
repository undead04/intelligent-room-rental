export interface CityDto {
  id: number;
  name: string;
}

export type AmenityKey =
  | "private_wc"
  | "aircon"
  | "mezzanine"
  | "kitchen"
  | "fridge"
  | "washing_machine"
  | "window_balcony"
  | "furniture"
  | "parking"
  | "elevator"
  | "free_hours"
  | "no_shared_landlord"
  | "pet_allowed"
  | "fingerprint_lock"
  | "camera"
  | "guard"
  | "safe_area";

export interface DistrictDto {
  id: number;
  city_id: number;
  name: string;
}

export interface WardDto {
  id: number;
  district_id: number;
  name: string;
}

export interface RoomTypeDto {
  id: number;
  name: string;
  code?: string;
}

export interface ListingDto {
  id: string;
  title: string;
  source: string | null;
  url: string | null;
  price_vnd: number | null;
  area_m2: number | null;
  address_raw: string | null;
  lat: number | null;
  lng: number | null;
  main_image: string | null;
  price_string: string | null;
  price_score?: number | null;
  amenity_overall?: number | null;
  is_active?: boolean;
  status?: string;
  last_checked_at?: string | null;
  posted_date: string | null;
  city: CityDto | null;
  district: DistrictDto | null;
  ward: WardDto | null;
  room_type: RoomTypeDto | null;
}

export interface ListingDetailDto extends ListingDto {
  description: string | null;
  images: string[] | null;
  price_million_per_m2: number | null;
  deposit: number | null;
  furnishing_code: number | null;
  posted_date: string | null;
  crawled_at: string | null;
  safety_score: number | null;
  concept_scores: Record<string, number> | null;
  poster: UserDto | null;
  is_expired?: boolean;
  status_notice?: string | null;
}

export interface UserDto {
  id: string;
  name: string;
  avatar_url: string | null;
  live_ads: number;
  sold_ads: number;
  is_company: boolean | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ListingQueryDto {
  limit?: number;
  offset?: number;
  search?: string;
  city_id?: number;
  district_id?: number;
  ward_id?: number;
  room_type_id?: number;
  min_price?: number;
  max_price?: number;
  min_area?: number;
  max_area?: number;
  order_by?: string;
  sort_desc?: boolean;
}

export interface ListingCountDto {
  total_listings: number;
}

export interface ResponseDto<T> {
  success: true;
  status: number;
  code: string;
  message: string;
  data: T;
}

export interface PriceStatsDto {
  price_stats_general: {
    total_listings: number;
    average_price_vnd: number | null;
    price_fluctuation_month?: number | null;
    area_hotspot: string | null;
    hotspot_posting_growth_month?: number | null;
  };
  price_stats_by_area: Array<{
    area_id: number;
    area: string;
    total_listings: number;
    fluctuation_month: number | null;
    average_price_vnd: number | null;
    minimum_price_vnd: number | null;
    maximum_price_vnd: number | null;
  }> | null;
}
