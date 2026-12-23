"use client";

import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import SiteLayout from "@/components/SiteLayout";
import PropertyGallery from "@/components/PropertyGallery";
import LocationMap from "@/components/LocationMap";
import DetailBreadcrumb from "./_components/DetailBreadcrumb";
import LandlordCard from "./_components/LandlordCard";
import AmenitiesGrid from "./_components/AmenitiesGrid";
import ListingDescription from "./_components/ListingDescription";
import SimilarListings from "./_components/SimilarListings";
import ListingKeyDetails from "./_components/ListingKeyDetails";
import ListingPriceHeader from "./_components/ListingPriceHeader";
import { useListingDetail } from "./_hooks/useListingDetail";
import { useSimilarListings } from "./_hooks/useSimilarListings";
import {
  FALLBACK_LISTING_AREA,
  FALLBACK_LISTING_LOCATION,
  FALLBACK_LISTING_TITLE,
} from "./_constants/fallbackListing";
import DetailPageSkeleton from "@/components/skeleton/DetailPageSkeleton";
import { DEFAULT_PROPERTY_IMAGE } from "@/lib/constants/property";
import { formatPrice, resolveListingImages } from "@/lib/utils/listing";
import { toAmenities, toFurnishingLabel } from "@/lib/utils/amenities";
import BackendConnectionError from "@/components/BackendConnectionError";
import { useFavorites } from "@/context/FavoritesContext";
import { toFavoriteFromListingDetail } from "@/lib/storage/favorites";

export default function PropertyDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [selectedImgIdx, setSelectedImgIdx] = useState(0);
  const { isFavorite, isHydrated, toggleFavorite } = useFavorites();

  const { listing, apiError, isLoading } = useListingDetail(params.id);
  const { listings: similarListings } = useSimilarListings(listing);

  const images = resolveListingImages(listing?.images);
  const title = listing?.title || FALLBACK_LISTING_TITLE;
  const location = listing?.address_raw || FALLBACK_LISTING_LOCATION;
  const price = listing?.price_string || formatPrice(listing?.price_vnd);
  const area = listing?.area_m2 ? `${listing.area_m2} m²` : FALLBACK_LISTING_AREA;
  const listingId = String(listing?.id ?? params.id);
  const isSaved = isHydrated && isFavorite(listingId);

  const handleToggleSave = () => {
    toggleFavorite(
      toFavoriteFromListingDetail(listingId, {
        title,
        location,
        price,
        area,
        image: images[0] || DEFAULT_PROPERTY_IMAGE,
        badge: listing?.room_type?.name || "Phòng trọ",
        source: listing?.source ?? undefined,
      }),
    );
  };

  if (isLoading) {
    return <SiteLayout className="bg-[#FAF8F4]"><DetailPageSkeleton /></SiteLayout>;
  }

  return (
    <SiteLayout className="bg-[#FAF8F4]">

      <DetailBreadcrumb listing={listing} title={title} />

      {/* Main Content Layout */}
      <main className="max-w-[1380px] mx-auto px-4 lg:px-8 py-6 w-full flex-1">
        {/* Banner cảnh báo tin đăng hết hạn */}
        {(listing?.is_expired || listing?.is_active === false) && (
          <div className="mb-6 rounded-2xl border border-[#FCD34D] bg-[#FFFBEB] p-4 sm:p-5 shadow-xs">
            <div className="flex items-start gap-3.5">
              <span className="material-symbols-outlined text-[26px] text-[#D97706] shrink-0 mt-0.5">
                warning
              </span>
              <div>
                <h3 className="font-['Plus_Jakarta_Sans'] text-base font-bold text-[#92400E]">
                  Tin đăng này đã hết hạn hoặc đã ngừng cho thuê
                </h3>
                <p className="mt-1 text-xs sm:text-sm text-[#B45309]">
                  {listing?.status_notice ||
                    "Bài đăng này đã hết hạn hoặc được người cho thuê gỡ bài trên nguồn gốc. Các thông tin dưới đây chỉ mang tính chất tham khảo lưu trữ."}
                </p>
              </div>
            </div>
          </div>
        )}

        {apiError && (
          <BackendConnectionError
            message={apiError}
            variant="banner"
            className="mb-4"
            onRetry={() => window.location.reload()}
          />
        )}
        <button
          type="button"
          onClick={() => {
            if (window.history.length > 1) router.back();
            else router.push("/tim-kiem");
          }}
          className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-[#DCECE4] bg-white px-4 py-2 text-xs font-semibold text-[#0F5F4A] shadow-xs transition-colors hover:bg-[#E6F4EE]"
        >
          <span className="material-symbols-outlined text-[17px]">arrow_back</span>
          Quay lại danh sách
        </button>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Column (8 cols) */}
          <div className="lg:col-span-8 flex flex-col gap-6">
            <PropertyGallery
              images={images}
              selectedIndex={selectedImgIdx}
              onSelect={setSelectedImgIdx}
            />

            <ListingPriceHeader
              title={title}
              location={location}
              price={price}
              area={area}
              isSaved={isSaved}
              onToggleSave={handleToggleSave}
              isExpired={listing?.is_expired || listing?.is_active === false}
            />

            <LocationMap address={location} latitude={listing?.lat} longitude={listing?.lng} />

            <ListingKeyDetails
              area={area}
              roomType={listing?.room_type?.name || "Phòng trọ"}
              furnishing={toFurnishingLabel(listing?.furnishing_code)}
              deposit={formatPrice(listing?.deposit)}
            />

            <AmenitiesGrid amenities={toAmenities(listing?.concept_scores)} />

            <ListingDescription description={listing?.description} />
          </div>

          <LandlordCard
            listing={listing}
            defaultImage={DEFAULT_PROPERTY_IMAGE}
          />
        </div>

        <SimilarListings listings={similarListings} />
      </main>

    </SiteLayout>
  );
}