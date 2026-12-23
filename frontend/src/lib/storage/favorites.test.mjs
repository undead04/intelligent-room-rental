import test from "node:test";
import assert from "node:assert/strict";
import {
  FAVORITES_STORAGE_KEY,
  MAX_FAVORITE_ROOMS,
  clearFavoriteItems,
  readFavorites,
  removeFavoriteItem,
  toFavoriteFromListingCard,
  toFavoriteFromListingDetail,
  toFavoriteFromRoomItem,
  toggleFavoriteItem,
  writeFavorites,
} from "./favorites.ts";

function createMemoryStorage() {
  const map = new Map();
  return {
    getItem(key) {
      return map.has(key) ? map.get(key) : null;
    },
    setItem(key, value) {
      map.set(key, String(value));
    },
    removeItem(key) {
      map.delete(key);
    },
    _map: map,
  };
}

test("Nhóm 1: Happy Path - lưu, bỏ lưu, xóa từng phòng, xóa tất cả và adapters", () => {
  const roomCard = {
    id: "room-101",
    title: "Phòng trọ mới có gác gần UIT",
    location: "Linh Trung, Thủ Đức",
    price: "3.5 triệu/tháng",
    badge: "Phòng trọ",
    source: "Chợ Tốt",
    image: "https://example.com/a.jpg",
    time: "2 giờ trước",
    area: "22 m²",
  };
  const payload = toFavoriteFromListingCard(roomCard);
  assert.equal(payload.price, "3.5 triệu");
  assert.equal(payload.area, "22 m²");

  const added = toggleFavoriteItem([], payload, 1000);
  assert.equal(added.saved, true);
  assert.equal(added.items.length, 1);
  assert.equal(added.items[0].savedAt, 1000);

  const aiRoom = {
    id: "room-202",
    rank: 1,
    rankText: "Top 1",
    matchScore: 95,
    title: "Studio ban công thoáng mát",
    price: "4.800.000đ/tháng",
    priceNum: 4.8,
    address: "Bình Thạnh, TP.HCM",
    distance: "900 m",
    photoCount: 8,
    image: "https://example.com/b.jpg",
    tags: ["28 m²", "Máy lạnh"],
  };
  const fromAi = toFavoriteFromRoomItem(aiRoom);
  assert.equal(fromAi.price, "4.800.000đ");
  assert.equal(fromAi.area, "28 m²");
  assert.equal(fromAi.badge, "Top 1");

  const addedSecond = toggleFavoriteItem(added.items, fromAi, 2000);
  assert.equal(addedSecond.saved, true);
  assert.equal(addedSecond.items[0].id, "room-202");

  const toggledOff = toggleFavoriteItem(addedSecond.items, payload, 3000);
  assert.equal(toggledOff.saved, false);
  assert.equal(toggledOff.items.length, 1);
  assert.equal(toggledOff.items[0].id, "room-202");

  const fromDetail = toFavoriteFromListingDetail("room-303", {
    title: "Căn hộ mini full nội thất",
    location: "Quận 7",
    price: "5.2 triệu / tháng",
    area: "30 m²",
    image: "https://example.com/c.jpg",
  });
  assert.equal(fromDetail.price, "5.2 triệu");

  const afterRemove = removeFavoriteItem(addedSecond.items, "room-202");
  assert.equal(afterRemove.length, 1);
  assert.equal(afterRemove[0].id, "room-101");

  assert.deepEqual(clearFavoriteItems(), []);
});

test("Nhóm 2: Boundary & Edge Cases - JSON hỏng, storage ném lỗi, lọc bản ghi lỗi, khử trùng và giới hạn MAX", () => {
  const brokenStorage = createMemoryStorage();
  brokenStorage.setItem(FAVORITES_STORAGE_KEY, "{not-valid-json");
  assert.deepEqual(readFavorites(brokenStorage), []);

  brokenStorage.setItem(FAVORITES_STORAGE_KEY, JSON.stringify({ id: "not-an-array" }));
  assert.deepEqual(readFavorites(brokenStorage), []);

  const throwingStorage = {
    getItem() {
      throw new Error("SecurityError");
    },
    setItem() {
      throw new Error("QuotaExceededError");
    },
  };
  assert.deepEqual(readFavorites(throwingStorage), []);
  assert.equal(writeFavorites([], throwingStorage), false);
  assert.deepEqual(readFavorites(null), []);
  assert.equal(writeFavorites([], null), false);

  // Lọc bỏ item thiếu id/title, khử trùng giữ savedAt lớn nhất, sắp xếp giảm dần
  const dirtyStorage = createMemoryStorage();
  dirtyStorage.setItem(
    FAVORITES_STORAGE_KEY,
    JSON.stringify([
      { id: "", title: "Thiếu id", price: "2tr", location: "", image: "", savedAt: 100 },
      { id: "x", title: "", price: "2tr", location: "", image: "", savedAt: 100 },
      { id: "dup", title: "Bản cũ", price: "2tr", location: "A", image: "", savedAt: 100 },
      { id: "dup", title: "Bản mới", price: "3tr", location: "B", image: "", savedAt: 500 },
      { id: "other", title: "Phòng khác", price: "4tr", location: "C", image: "", savedAt: 300 },
    ]),
  );
  const cleaned = readFavorites(dirtyStorage);
  assert.equal(cleaned.length, 2);
  assert.equal(cleaned[0].id, "dup");
  assert.equal(cleaned[0].title, "Bản mới");
  assert.equal(cleaned[1].id, "other");

  // Giới hạn MAX_FAVORITE_ROOMS
  let list = [];
  for (let i = 0; i < MAX_FAVORITE_ROOMS + 10; i += 1) {
    list = toggleFavoriteItem(
      list,
      { id: `id-${i}`, title: `Phòng ${i}`, price: "3tr", location: "HCM", image: "" },
      i,
    ).items;
  }
  assert.equal(list.length, MAX_FAVORITE_ROOMS);
  assert.equal(list[0].id, `id-${MAX_FAVORITE_ROOMS + 9}`);

  // Bỏ qua id rỗng
  const unchanged = toggleFavoriteItem([], { id: "   ", title: "Lỗi", price: "", location: "", image: "" });
  assert.equal(unchanged.saved, false);
  assert.equal(unchanged.items.length, 0);
});

test("Nhóm 3: Immutability - toggleFavoriteItem và removeFavoriteItem không mutate mảng input", () => {
  const initial = Object.freeze([
    Object.freeze({
      id: "r1",
      title: "Phòng 1",
      price: "3tr",
      location: "Thủ Đức",
      image: "",
      savedAt: 100,
    }),
  ]);

  const added = toggleFavoriteItem(
    [...initial],
    { id: "r2", title: "Phòng 2", price: "4tr", location: "Bình Thạnh", image: "" },
    200,
  );
  assert.equal(initial.length, 1);
  assert.equal(added.items.length, 2);

  const removed = removeFavoriteItem(added.items, "r1");
  assert.equal(added.items.length, 2);
  assert.equal(removed.length, 1);
  assert.equal(removed[0].id, "r2");
});

test("Nhóm 4: Persistence Round-trip - ghi và đọc lại nguyên vẹn từ storage", () => {
  const storage = createMemoryStorage();
  const res1 = toggleFavoriteItem(
    [],
    {
      id: "persist-1",
      title: "Phòng trọ persist",
      price: "3.2 triệu",
      location: "Dĩ An",
      image: "https://example.com/p1.jpg",
      area: "20 m²",
      badge: "Studio",
      source: "Homigo",
    },
    1700000000000,
  );
  assert.equal(writeFavorites(res1.items, storage), true);

  const loaded = readFavorites(storage);
  assert.deepEqual(loaded, res1.items);

  const afterClear = clearFavoriteItems();
  assert.equal(writeFavorites(afterClear, storage), true);
  assert.deepEqual(readFavorites(storage), []);
});
