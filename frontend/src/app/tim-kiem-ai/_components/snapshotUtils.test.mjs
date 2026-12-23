import test from "node:test";
import assert from "node:assert/strict";
import {
  buildSnapshotMeta,
  countSnapshots,
  createRoomSnapshot,
  findSnapshotByMessageId,
  getLatestSnapshotMessageId,
  sanitizeWorkspaceForStorage,
  shouldAttachSnapshot,
} from "./snapshotUtils.ts";

const makeRoom = (id, title = `Phòng ${id}`) => ({
  id,
  rank: 1,
  rankText: "Top 1",
  matchScore: 92,
  title,
  price: "4.000.000đ",
  priceNum: 4,
  address: "Thủ Đức, TP.HCM",
  distance: "1.2 km",
  photoCount: 6,
  image: `https://example.com/${id}.jpg`,
  tags: ["25 m²", "Máy lạnh"],
});

test("Nhóm 1: Happy Path - tạo meta, snapshot, tra cứu giữa nhiều lượt tìm kiếm", () => {
  const roomsA = [makeRoom("a1", "Phòng gần UIT"), makeRoom("a2", "Phòng có gác")];
  const metaA = buildSnapshotMeta(
    {
      location_text: "khu vực lân cận UIT",
      max_price: 4_000_000,
      allowed_room_types: ["ROOM"],
      amenities: ["aircon", "mezzanine"],
    },
    "Tìm phòng gần UIT dưới 4tr",
    1,
    roomsA,
  );
  assert.equal(metaA.title, "UIT · ≤ 4tr");
  assert.equal(metaA.subtitle, "Phòng trọ · Máy lạnh, Gác lửng");

  const snap1 = createRoomSnapshot({
    messageId: "msg-ai-1",
    turnNumber: 1,
    rooms: roomsA,
    currentPage: 1,
    totalPages: 2,
    totalRooms: 8,
    preferences: { location_text: "UIT", max_price: 4_000_000 },
    userPrompt: "Tìm phòng gần UIT",
    createdAt: 1000,
  });

  const snap2 = createRoomSnapshot({
    messageId: "msg-ai-2",
    turnNumber: 2,
    rooms: [makeRoom("b1", "Studio Bình Thạnh")],
    currentPage: 1,
    totalPages: 1,
    totalRooms: 1,
    preferences: { location_text: "Bình Thạnh", min_price: 4_000_000, max_price: 6_000_000 },
    userPrompt: "Tìm studio Bình Thạnh",
    selectedRoomId: "b1",
    createdAt: 2000,
  });

  const messages = [
    { id: "msg-welcome", sender: "ai", text: "Xin chào" },
    { id: "msg-u-1", sender: "user", text: "Tìm phòng gần UIT" },
    { id: "msg-ai-1", sender: "ai", text: "Kết quả 1", roomSnapshot: snap1 },
    { id: "msg-u-2", sender: "user", text: "Tìm studio Bình Thạnh" },
    { id: "msg-ai-2", sender: "ai", text: "Kết quả 2", roomSnapshot: snap2 },
  ];

  assert.equal(countSnapshots(messages), 2);
  assert.equal(getLatestSnapshotMessageId(messages), "msg-ai-2");
  assert.equal(findSnapshotByMessageId(messages, "msg-ai-1")?.title, "UIT · ≤ 4tr");
  assert.equal(findSnapshotByMessageId(messages, "msg-ai-2")?.title, "Bình Thạnh · 4-6tr");
  assert.equal(findSnapshotByMessageId(messages, "missing-id"), null);
});

test("Nhóm 2: Boundary & Edge Cases - không spam snapshot khi follow-up cùng danh sách phòng", () => {
  const rooms = [makeRoom("r1"), makeRoom("r2")];
  const latest = createRoomSnapshot({
    messageId: "m1",
    turnNumber: 1,
    rooms,
    currentPage: 1,
    totalPages: 2,
    totalRooms: 10,
  });

  // Danh sách rỗng -> không gắn
  assert.equal(
    shouldAttachSnapshot({ incomingRooms: [], incomingPage: 1, searched: true, latestSnapshot: null }),
    false,
  );
  // Lượt đầu tiên có phòng -> gắn
  assert.equal(
    shouldAttachSnapshot({ incomingRooms: rooms, incomingPage: 1, searched: false, latestSnapshot: null }),
    true,
  );
  // Follow-up trả về y nguyên bộ phòng, searched=false -> KHÔNG gắn trùng
  assert.equal(
    shouldAttachSnapshot({
      incomingRooms: [makeRoom("r1"), makeRoom("r2")],
      incomingPage: 1,
      searched: false,
      latestSnapshot: latest,
    }),
    false,
  );
  // Người dùng yêu cầu sang trang mới -> gắn
  assert.equal(
    shouldAttachSnapshot({
      incomingRooms: [makeRoom("r3"), makeRoom("r4")],
      incomingPage: 2,
      searched: false,
      latestSnapshot: latest,
    }),
    true,
  );
  // Tìm kiếm mới (searched=true) dù vô tình trùng phòng -> vẫn gắn lượt mới
  assert.equal(
    shouldAttachSnapshot({
      incomingRooms: rooms,
      incomingPage: 1,
      searched: true,
      latestSnapshot: latest,
    }),
    true,
  );

  // Fallback tiêu đề khi không có preferences và prompt dài
  const fallbackMeta = buildSnapshotMeta(
    null,
    "Cho mình hỏi phòng nào yên tĩnh sạch sẽ gần trung tâm thành phố nhất ạ",
    3,
    rooms,
  );
  assert.ok(fallbackMeta.title.endsWith("…"));
  assert.ok(fallbackMeta.title.length <= 46);
  assert.ok(fallbackMeta.subtitle?.startsWith("Top 1:"));
});

test("Nhóm 3: Immutability - clone phòng và tags bên trong createRoomSnapshot", () => {
  const sourceRooms = [makeRoom("c1", "Phòng gốc")];
  const snap = createRoomSnapshot({
    messageId: "m-clone",
    turnNumber: 1,
    rooms: sourceRooms,
    currentPage: 1,
    totalPages: 1,
    totalRooms: 1,
  });

  // Thay đổi input gốc không làm biến đổi snapshot đã lưu
  sourceRooms[0].title = "Đã bị sửa";
  sourceRooms[0].tags.push("Tag lạ");
  assert.equal(snap.rooms[0].title, "Phòng gốc");
  assert.equal(snap.rooms[0].tags.includes("Tag lạ"), false);
});

test("Nhóm 4: Persistence Sanitization - bỏ cờ streaming, bảo toàn roomSnapshot khi nén traceEvents cũ", () => {
  const snap1 = createRoomSnapshot({
    messageId: "ai-1",
    turnNumber: 1,
    rooms: [makeRoom("p1")],
    currentPage: 1,
    totalPages: 1,
    totalRooms: 1,
  });

  const payload = {
    messages: [
      {
        id: "ai-1",
        sender: "ai",
        text: "Kết quả cũ",
        traceEvents: [{ type: "model_response", details: "x".repeat(200) }],
        roomSnapshot: snap1,
      },
      {
        id: "ai-2",
        sender: "ai",
        text: "Đang trả lời",
        isStreaming: true,
        statusText: "Đang viết...",
        traceEvents: [{ type: "node_step", node: "formatter_node" }],
      },
    ],
    rooms: [makeRoom("p1")],
    currentPage: 1,
    totalPages: 1,
    totalRooms: 1,
    preferences: null,
    selectedRoomId: "p1",
    sessionId: "sess-1",
    activeSnapshotMessageId: "ai-1",
  };

  const sanitized = sanitizeWorkspaceForStorage(payload, { maxBytes: 250 });
  assert.equal(sanitized.messages[1].isStreaming, undefined);
  assert.equal(sanitized.messages[1].statusText, undefined);
  // Tin nhắn cũ bị lược traceEvents nhưng roomSnapshot phải còn nguyên
  assert.deepEqual(sanitized.messages[0].traceEvents, []);
  assert.equal(sanitized.messages[0].roomSnapshot?.id, "snap-ai-1");
  // Tin nhắn mới nhất vẫn giữ traceEvents
  assert.equal(sanitized.messages[1].traceEvents.length, 1);

  const roundTrip = JSON.parse(JSON.stringify(sanitized));
  assert.equal(roundTrip.messages[0].roomSnapshot.rooms[0].id, "p1");
});
