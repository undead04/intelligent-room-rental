import test from "node:test";
import assert from "node:assert/strict";
import { toAmenities, toFurnishingLabel } from "./amenities.ts";

test("Nhóm 1: Happy Path - ánh xạ mã nội thất chuẩn Chợ Tốt và lọc tiện ích đạt ngưỡng >= 0.5", () => {
  assert.equal(toFurnishingLabel(1), "Nội thất cao cấp");
  assert.equal(toFurnishingLabel(2), "Nội thất đầy đủ");
  assert.equal(toFurnishingLabel(3), "Nhà trống");

  const result = toAmenities({
    private_wc: 1,
    aircon: 0.75,
    camera: 0.5,
    free_hours: 0.2,
    wifi: 0.9,
    water_heater: 0.5,
  });

  const keys = result.map((item) => item.key);
  assert.deepEqual(keys, ["private_wc", "aircon", "camera", "water_heater", "wifi"]);

  const camera = result.find((item) => item.key === "camera");
  assert.deepEqual(camera, {
    key: "camera",
    icon: "videocam",
    label: "Camera an ninh 24/7",
    category: "safety",
    available: true,
  });

  const wifi = result.find((item) => item.key === "wifi");
  assert.deepEqual(wifi, {
    key: "wifi",
    icon: "wifi",
    label: "Wifi / Internet",
    category: "core",
    available: true,
  });
});

test("Nhóm 2: Boundary & Edge Cases - giá trị rỗng/không hợp lệ và biên ngưỡng 0.4999 vs 0.5", () => {
  for (const invalid of [null, undefined, 0, 4, -1, Number.NaN]) {
    assert.equal(toFurnishingLabel(invalid), "Không xác định");
  }

  assert.deepEqual(toAmenities(null), []);
  assert.deepEqual(toAmenities(undefined), []);
  assert.deepEqual(toAmenities({}), []);

  const boundary = toAmenities({
    private_wc: 0.4999,
    aircon: 0.5,
    mezzanine: 0,
    kitchen: Number.NaN,
    wifi: 0.4999,
    water_heater: 0.5,
  });
  assert.deepEqual(
    boundary.map((item) => item.key),
    ["aircon", "water_heater"],
  );
});

test("Nhóm 3: State Mutation & Immutability - không sửa đổi đầu vào và trả về mảng độc lập", () => {
  const scores = Object.freeze({
    private_wc: 1,
    aircon: 0.8,
    guard: 0.6,
    wifi: 0.7,
  });

  const first = toAmenities(scores);
  const second = toAmenities(scores);

  assert.notEqual(first, second);
  assert.deepEqual(first, second);
  first.pop();
  assert.equal(second.length, 4);
  assert.equal(scores.private_wc, 1);
  assert.equal(scores.wifi, 0.7);
});

test("Nhóm 4: Contract Consistency - bất biến với Crawler/Backend và không trùng khóa tiện ích", () => {
  // Theo crawler/schema/listing.py & backend/app/repositories/listing_repository.py:
  // furnishing_code trong [1, 2] là phòng có nội thất; mã 3 là nhà trống.
  const furnishedLabels = [toFurnishingLabel(1), toFurnishingLabel(2)];
  for (const label of furnishedLabels) {
    assert.notEqual(label, "Nhà trống");
    assert.notEqual(label, "Không có nội thất");
    assert.notEqual(label, "Không xác định");
    assert.match(label, /Nội thất/);
  }
  assert.equal(toFurnishingLabel(3), "Nhà trống");

  const allScores = {
    private_wc: 1,
    aircon: 1,
    mezzanine: 1,
    kitchen: 1,
    fridge: 1,
    washing_machine: 1,
    window_balcony: 1,
    furniture: 1,
    parking: 1,
    elevator: 1,
    free_hours: 1,
    no_shared_landlord: 1,
    pet_allowed: 1,
    fingerprint_lock: 1,
    camera: 1,
    guard: 1,
    safe_area: 1,
    water_heater: 1,
    wifi: 1,
  };
  const allAmenities = toAmenities(allScores);
  const keys = allAmenities.map((item) => item.key);
  assert.equal(keys.length, new Set(keys).size);
  assert.equal(keys.length, Object.keys(allScores).length);
  for (const item of allAmenities) {
    assert.equal(item.available, true);
    assert.ok(["core", "lifestyle", "safety"].includes(item.category));
    assert.ok(item.icon.length > 0);
    assert.ok(item.label.length > 0);
  }
});
