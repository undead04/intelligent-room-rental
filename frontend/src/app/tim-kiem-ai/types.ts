import type {
  AnchorPoint,
  RoomItem,
  UserPreferenceState,
  AgentResponse,
  AgentTraceEvent,
} from "@/types/dto/agent";

export type {
  AnchorPoint,
  RoomItem,
  UserPreferenceState,
  AgentResponse,
  AgentTraceEvent,
};

export interface RoomResultSnapshot {
  id: string;
  turnNumber: number;
  title: string;
  subtitle?: string;
  createdAt: number;
  rooms: RoomItem[];
  currentPage: number;
  totalPages: number;
  totalRooms: number;
  preferences?: UserPreferenceState | null;
  selectedRoomId?: string;
}

export interface ChatMessage {
  id: string;
  sender: "user" | "ai";
  text: string;
  avatar?: string;
  mandatoryCriteria?: string[];
  priorityCriteria?: string[];
  summaryCount?: number;
  followUpQuestions?: string[];
  groundingReport?: Record<string, unknown> | null;
  traceEvents?: AgentTraceEvent[];
  isStreaming?: boolean;
  statusText?: string;
  roomSnapshot?: RoomResultSnapshot;
  requiresApiKeyAction?: boolean;
}