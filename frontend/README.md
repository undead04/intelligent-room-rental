# Next.js Frontend - Smart Housing Decision Support System

Giao diện người dùng cho **Hệ Thống Hỗ Trợ Quyết Định Thuê Phòng Trọ Thông Minh** (Đồ án tốt nghiệp UIT), được xây dựng trên nền tảng **Next.js 16 (App Router)**, **React 19**, **Tailwind CSS v4** và **TypeScript**.

---

## 🛠 Công Nghệ Sử Dụng

* **Framework**: [Next.js 16](https://nextjs.org/) (App Router)
* **Thư viện UI**: [React 19](https://react.dev/)
* **Styling**: [Tailwind CSS v4](https://tailwindcss.com/)
* **Ngôn ngữ**: TypeScript 5
* **Bản đồ & Trực quan hóa**: Custom SVG Radar Map (`RoomMapPanel`) kết hợp Google Maps Embed (`<iframe>` tại `LocationMap` & tab Google Map trong `RoomMapPanel`)
* **Font & Icon**: Be Vietnam Pro, Plus Jakarta Sans, Google Material Symbols Outlined
* **API Communication**: Fetch API kết nối FastAPI backend & AI Agent (REST + SSE, hỗ trợ BYOK header `X-Gemini-Api-Key`)

---

## 📁 Cấu Trúc Thư Mục

```text
frontend/
├── public/                      # Static assets (hình ảnh, icons, placeholder)
├── src/
│   ├── app/                     # App Router Pages & Layouts
│   │   ├── layout.tsx           # Root layout chung (Fonts, metadata)
│   │   ├── error.tsx / not-found.tsx # Error boundary & Trang 404
│   │   ├── page.tsx             # Trang chủ (Hero search, tin mới đăng, khu vực hot)
│   │   ├── _components/         # HeroSearch, AiSearchPromo, WhyChooseHomigo
│   │   ├── _hooks/              # useHomeListings
│   │   ├── tim-kiem/            # Trang tìm kiếm & lọc phòng trọ
│   │   │   ├── page.tsx
│   │   │   ├── _components/     # SearchToolbar
│   │   │   └── _hooks/          # useSearchResults
│   │   ├── phong-tro/[id]/      # Trang chi tiết phòng trọ
│   │   │   ├── page.tsx
│   │   │   ├── _components/     # DetailBreadcrumb, LandlordCard, SimilarListings...
│   │   │   └── _hooks/          # useListingDetail, useSimilarListings
│   │   ├── tim-kiem-ai/         # Không gian làm việc AI Agent (/tim-kiem-ai)
│   │   │   ├── page.tsx         # Giao diện 3 cột: Chat AI, Danh sách phòng Rerank, Bản đồ & Đánh giá tiêu chí
│   │   │   ├── types.ts         # Types riêng cho AI Workspace
│   │   │   ├── _components/     # AiChatPanel, RoomResultsPanel, RoomMapPanel, AgentInsightPanel, AgentTracePanel, GeminiKeyModal, RoomSnapshotCard
│   │   │   └── _hooks/          # useAiChat, useGeminiApiKey
│   │   └── tra-cuu-gia-tro/     # Trang tra cứu & phân tích thị trường giá trọ
│   │       ├── page.tsx
│   │       ├── _components/     # PriceStatsOverview, PriceStatsFilterBar, PriceStatsTable
│   │       └── _hooks/          # usePriceStats
│   ├── components/              # Các components tái sử dụng (SiteLayout, Navbar, Footer, FavoritesDrawer,
│   │                            # FilterModal, KpiCard, Breadcrumbs, BackendConnectionError, skeleton/...)
│   ├── hooks/                   # Custom React Hooks (useFilterOptions, useLocations...)
│   ├── lib/
│   │   ├── api/                 # API Client gọi đến FastAPI Backend (client.ts)
│   │   ├── constants/           # Hằng số (sort options, property defaults)
│   │   └── utils/               # Helper functions (formatPrice, filter, priceStats...)
│   └── types/                   # Định nghĩa kiểu dữ liệu TypeScript
│       ├── dto/                 # Data Transfer Objects đồng bộ 1-1 với Backend (ListingDto, RoomTypeDto, PriceStatsDto...)
│       └── index.ts             # View-models & types chung cho UI
├── package.json                 # Khai báo thư viện & scripts
├── tsconfig.json                # Cấu hình TypeScript
└── README.md                    # Tài liệu hướng dẫn Frontend
```

---

## 🌟 Các Tính Năng Chính

1. **Trang Chủ (`/`)**:
   - Hero banner tích hợp thanh tìm kiếm thông minh theo từ khóa và vị trí.
   - Thẻ hiển thị các phòng trọ mới nhất (kèm nhãn loại phòng `room_type.name`) và danh mục phòng trọ theo khu vực.
2. **Tìm Kiếm & Bộ Lọc Nâng Cao (`/tim-kiem`)**:
   - Lọc đa tiêu chí: Tỉnh/Thành phố, Quận/Huyện, Phường/Xã, Loại phòng, Khoảng giá, Diện tích (`min_area`, `max_area`).
   - Sắp xếp linh hoạt: Tin mới nhất, Giá tăng dần/giảm dần, Diện tích.
   - Phân trang kết quả tìm kiếm với URL query params đồng bộ.
3. **Không Gian Tìm Kiếm & Ra Quyết Định Cùng AI (`/tim-kiem-ai`)**:
   - Giao diện trực quan gồm: Khung hội thoại đa lượt (`AiChatPanel`), Danh sách phòng được xếp hạng (`RoomResultsPanel`, kèm lưu nhanh `RoomSnapshotCard`), Bản đồ tương tác **Custom SVG Radar + Google Maps Embed** (`RoomMapPanel`, hỗ trợ ghim đa điểm mốc Multi-Anchor và mở modal phóng to), Bảng đánh giá độ phù hợp theo tiêu chí (`AgentInsightPanel`), Theo dõi vết suy luận thời gian thực (`AgentTracePanel`) và Hộp thoại gắn Gemini API Key cá nhân (`GeminiKeyModal` — chế độ BYOK stateless).
4. **Chi Tiết Phòng Trọ (`/phong-tro/[id]`)**:
   - Thư viện hình ảnh thực tế, mô tả chi tiết, bản đồ vị trí, thông số cốt lõi (diện tích, loại phòng, nội thất, tiền cọc).
   - **Tiện ích & Trang thiết bị thông minh**: Trích xuất từ `concept_scores` theo bộ 17 mã tiện ích chuẩn (`AmenityKey`) chia làm 3 nhóm (*Tiện ích phòng*, *Quy định & Lối sống*, *An ninh & An toàn*), chỉ hiển thị các tiện ích phòng hiện có.
   - Thông tin người đăng tin / chủ trọ và gợi ý phòng tương tự (`SimilarListings`).
5. **Tra Cứu & Báo Cáo Biến Động Giá (`/tra-cuu-gia-tro`)**:
   - Báo cáo thời gian thực về giá trung bình thị trường, mức độ biến động giá theo tháng và khu vực sôi động nhất (Hotspot).

---

## 🚀 Hướng Dẫn Cài Đặt & Chạy Ứng Dụng

### 1. Yêu cầu hệ thống
* **Node.js**: Phiên bản `>= 18.18.0` hoặc `20.x`
* **Package Manager**: `npm`, `yarn` hoặc `pnpm`

### 2. Cài đặt Dependencies

Từ thư mục `frontend/`:
```bash
npm install
```

### 3. Cấu hình biến môi trường

Tạo file `.env.local` trong thư mục `frontend/` với nội dung:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
NEXT_PUBLIC_AI_AGENT_URL=http://localhost:8001
```
*(Trỏ tới URL của FastAPI Backend và AI Agent đang chạy)*

### 4. Khởi chạy Development Server

```bash
npm run dev
```

Mở trình duyệt và truy cập: [http://localhost:3000](http://localhost:3000)

---

## 📦 Scripts Khả Dụng

| Lệnh | Ý nghĩa |
| :--- | :--- |
| `npm run dev` | Khởi động Next.js ở chế độ Development (Hot reload tại port 3000) |
| `npm run build` | Build ứng dụng cho môi trường Production |
| `npm run start` | Khởi chạy server production sau khi đã build |
| `npm run lint` | Kiểm tra lỗi cú pháp và code style với ESLint |
| `npx tsc --noEmit` | Kiểm tra toàn bộ kiểu dữ liệu TypeScript không xuất file |
| `node --test src/app/tim-kiem-ai/_components/*.test.mjs src/lib/storage/*.test.mjs src/lib/utils/*.test.mjs` | Chạy 27 Frontend Node unit tests (`roomMapUtils`, `snapshotUtils`, `traceUtils`, `favorites`, `geminiKey`, `amenities`) |

---

## 🔗 Liên Kết Với Backend

Frontend giao tiếp trực tiếp với Backend FastAPI thông qua module [`src/lib/api/client.ts`](src/lib/api/client.ts). 
Đảm bảo Backend đang được khởi chạy ở cổng `8000` trước khi thao tác các tính năng tìm kiếm, phân tích và chi tiết phòng.
