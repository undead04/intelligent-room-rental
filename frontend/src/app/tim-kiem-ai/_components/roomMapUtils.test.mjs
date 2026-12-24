import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDistanceMeters,
  formatPinDistance,
  resolveOriginForRoom,
  buildGoogleMapsUrls,
} from "./roomMapUtils.ts";

const METRO_ANCHORS = [
  { name: "Ga Thảo Điền", lat: 10.8025, lng: 106.7335 },
  { name: "Ga Thủ Đức", lat: 10.8467, lng: 106.7717 },
  { name: "Ga Đại học Quốc Gia", lat: 10.8663, lng: 106.8012 },
];

test("parseDistanceMeters: parses km and m properly without confusing m²/m2", () => {
  assert.equal(parseDistanceMeters("1.2 km"), 1200);
  assert.equal(parseDistanceMeters("650m"), 650);
  assert.equal(parseDistanceMeters("2.1 km (~6 phút)"), 2100);
  assert.equal(parseDistanceMeters("650m (~2 phút)"), 650);
  assert.equal(parseDistanceMeters("25 m²", 999), 999);
  assert.equal(parseDistanceMeters("25m2", 999), 999);
  assert.equal(parseDistanceMeters("Diện tích 25 m², cách 800m"), 800);
});

test("formatPinDistance: strips travel time notes so SVG badge stays compact", () => {
  assert.equal(formatPinDistance("2.1 km (~6 phút)"), "2.1km");
  assert.equal(formatPinDistance("650m (~2 phút)"), "650m");
  assert.equal(formatPinDistance("~ 1.5 km"), "1.5km");
  assert.equal(formatPinDistance(undefined, 850), "850m");
  assert.equal(formatPinDistance(undefined, 2000), "2km");
});

test("resolveOriginForRoom: prefers nearest_anchor match from anchors list", () => {
  const origin = resolveOriginForRoom({
    nearestAnchorName: "ga thu duc", // không dấu, chữ thường
    anchors: METRO_ANCHORS,
    landmarkLat: 10.87,
    landmarkLng: 106.8,
    locationText: "Các ga Metro số 1",
  });
  assert.ok(origin);
  assert.equal(origin.isNearestAnchor, true);
  assert.equal(origin.label, "Ga Thủ Đức");
  assert.equal(origin.query, "10.8467,106.7717");
});

test("resolveOriginForRoom: customOrigin overrides anchor and landmark", () => {
  const origin = resolveOriginForRoom({
    customOrigin: "ĐH Bách Khoa TP.HCM",
    nearestAnchorName: "Ga Thủ Đức",
    anchors: METRO_ANCHORS,
    landmarkLat: 10.87,
    landmarkLng: 106.8,
  });
  assert.ok(origin);
  assert.equal(origin.isCustom, true);
  assert.equal(origin.query, "ĐH Bách Khoa TP.HCM");
});

test("resolveOriginForRoom: picks closest anchor by Haversine when nearest_anchor is absent", () => {
  const origin = resolveOriginForRoom({
    anchors: METRO_ANCHORS,
    roomLat: 10.865,
    roomLng: 106.8,
  });
  assert.ok(origin);
  assert.equal(origin.isNearestAnchor, true);
  assert.equal(origin.label, "Ga Đại học Quốc Gia");
});

test("buildGoogleMapsUrls: returns directions URLs for driving and walking", () => {
  const driving = buildGoogleMapsUrls({
    originQuery: "10.8467,106.7717",
    destinationQuery: "10.8500,106.7750",
    travelMode: "driving",
  });
  assert.equal(driving.hasDirections, true);
  assert.match(driving.embed, /saddr=10\.8467%2C106\.7717/);
  assert.match(driving.embed, /daddr=10\.8500%2C106\.7750/);
  assert.match(driving.embed, /dirflg=d/);
  assert.match(driving.external, /google\.com\/maps\/dir\/\?api=1/);
  assert.match(driving.external, /travelmode=driving/);

  const walking = buildGoogleMapsUrls({
    originQuery: "Ga Thủ Đức",
    destinationQuery: "10.8500,106.7750",
    travelMode: "walking",
  });
  assert.match(walking.embed, /dirflg=w/);
  assert.match(walking.external, /travelmode=walking/);
});

test("buildGoogleMapsUrls: falls back to single pin when origin is empty", () => {
  const single = buildGoogleMapsUrls({
    originQuery: "",
    destinationQuery: "10.8500,106.7750",
  });
  assert.equal(single.hasDirections, false);
  assert.match(single.embed, /maps\?q=10\.8500%2C106\.7750/);
  assert.match(single.external, /maps\/search\/\?api=1&query=10\.8500%2C106\.7750/);
});
