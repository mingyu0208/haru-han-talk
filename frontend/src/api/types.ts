// 백엔드 응답 형식 (backend/app/api/*.py 의 pydantic 모델과 같게 유지)

export type Visibility = "public" | "followers" | "private";
export type MediaType = "image" | "video";
export type AiStatus = "pending" | "done" | "low_confidence" | "failed" | "disabled";

export type Me = { id: string; handle: string; display_name: string; bio: string; is_private: boolean; avatar_url: string | null; reminders_enabled: boolean; recap_seen_month: string | null; is_admin: boolean; has_password: boolean };
export type UserRef = { handle: string; display_name: string; avatar_url: string | null };
export type Category = { id: string; name: string; is_system: boolean };

export type UploadedPhoto = {
  id: string;
  media_type?: MediaType;
  status: string;
  ai_status: AiStatus;
  taken_date: string;
  date_source: string;
  thumb_url: string;
};

export type Photo = {
  id: string;
  status: "draft" | "published";
  visibility: Visibility;
  hidden: boolean;
  taken_date: string;
  date_source: string;
  label: string | null;
  memo: string | null;
  width: number;
  height: number;
  category_ids: string[];
  ai: { status: AiStatus; label: string | null; confidence: number | null; suggested_category_ids: string[] } | null;
  image_url: string; // 영상이면 첫 화면(포스터)
  thumb_url: string;
  media_type: MediaType;
  video_url: string | null;
  duration_ms: number | null;
};

export type CalendarDay = { date: string; count: number; cover_thumb_url: string };

export type DayPhoto = {
  id: string;
  label: string | null;
  memo: string | null;
  visibility: Visibility;
  hidden: boolean; // 숨김 버튼으로 나만 보기가 된 상태(원래 나만 보기와 구분)
  categories: { id: string; name: string }[];
  image_url: string;
  thumb_url: string;
  media_type: MediaType;
  video_url: string | null;
  duration_ms: number | null;
  like_count: number;
  comment_count: number;
  liked_by_me: boolean;
};

export type FollowStatus = "none" | "pending" | "accepted";
export type Profile = {
  handle: string;
  display_name: string;
  bio: string;
  is_private: boolean;
  avatar_url: string | null;
  can_view_posts: boolean; // 비공개 계정이고 친구가 아니면 false(머리 부분만 보임)
  relation: { i_follow: FollowStatus; follows_me: FollowStatus };
  counts: { posts: number; followers: number; following: number };
};

export type FollowRequest = UserRef & { id: string; created_at: string };

export type Comment = {
  id: string;
  author: UserRef;
  body: string | null;
  deleted: boolean;
  created_at: string;
};

export type Notification = {
  id: string;
  type: "follow_request" | "follow_accepted" | "like" | "comment";
  actor: UserRef;
  photo_id: string | null;
  comment_id: string | null;
  read: boolean;
  created_at: string;
};

export type ListPhoto = { id: string; taken_date: string; label: string | null; thumb_url: string; media_type: MediaType };
// 피드 한 칸 = 한 사람의 같은 날 기록 묶음(옆으로 넘김). 사진은 올린 순서, 최대 20장
export type FeedPost = {
  owner: UserRef;
  taken_date: string;
  photos: { id: string; label: string | null; thumb_url: string; image_url: string; video_url: string | null; duration_ms: number | null; media_type: MediaType }[];
  count: number;
};
export type Page<K extends string, T> = { [k in K]: T[] } & { next_cursor: string | null };

export const VISIBILITY_LABEL: Record<Visibility, string> = {
  public: "전체 공개",
  followers: "친구 공개",
  private: "나만 보기",
};

export type StreakDay = "done" | "frozen" | "missed" | "today" | "future";

/** GET /me/streak */
export type Streak = {
  current: number;
  best: number;
  today_done: boolean;
  freeze_used_this_week: boolean;
  week: StreakDay[];
};

export type RecapItem = {
  id: string;
  date: string;
  label: string | null;
  media_type: MediaType;
  image_url: string;
  video_url: string | null;
  duration_ms: number | null;
};
export type Recap = { month: string; days: number; items: RecapItem[] };

export type RoomKind = "wallpaper" | "floor" | "furniture" | "wall" | "frame";
export type RoomItemDef = {
  id: string; kind: RoomKind; name: string; w: number; h: number; flat: boolean;
  unlock: { best_streak?: number; posts?: number } | null; unlocked: boolean; unlocked_at: string | null;
};
export type PartSlot = "hair" | "face" | "top" | "bottom" | "shoes" | "hat" | "glasses";
export type PartDef = { id: string; slot: PartSlot; name: string; unlock: RoomItemDef["unlock"]; unlocked: boolean };
/** friend: 친구가 있어 모두 열렸는지 */
export type RoomItems = { best_streak: number; posts: number; friend: boolean; items: RoomItemDef[]; parts: PartDef[] };
/** 캐릭터가 고른 모양·색의 id (backend/app/room/character.py) */
export type Look = {
  skin: string; hair: string; hair_color: string; face: string;
  top: string; top_color: string; bottom: string; bottom_color: string; shoes: string; shoes_color: string;
  hat: string | null; glasses: string | null;
};
export type RoomPlaced = { id: string; x: number; y: number; flip: boolean; photo_id: string | null };
export type RoomLayout = { wallpaper: string; floor: string; items: RoomPlaced[] };
export type Room = { layout: RoomLayout; photos: Record<string, string>; character: Look | null };

export type StoryScope = "all" | "following";
export type StoryEntry = RecapItem & { published_at: string };
export type StoryPerson = {
  handle: string; display_name: string; avatar_url: string | null;
  seen: boolean; latest_at: string; items: StoryEntry[];
};
export type Stories = { people: StoryPerson[] };

/** 관리자(/api/v1/admin) */
export type AdminSummary = { users: number; joined_today: number; posted_today: number };
export type AdminUser = {
  handle: string; display_name: string; created_at: string; posts: number;
  last_active: string | null; is_private: boolean;
};
export type AdminPhoto = {
  id: string; date: string; label: string | null; visibility: Visibility | "hidden"; media_type: MediaType;
  thumb_url: string; image_url: string; video_url: string | null;
};
export type AdminUserDetail = { user: AdminUser; photos: AdminPhoto[] };
export type AuditItem = { at: string; admin_handle: string; action: string; target_handle: string };

// 친구 메신저
export type ChatSummary = {
  handle: string;
  display_name: string;
  avatar_url: string | null;
  last: { body: string | null; has_photo: boolean; at: string; mine: boolean } | null;
  unread: number;
  can_send: boolean;
};
export type ChatMessage = {
  id: string;
  mine: boolean;
  body: string | null;
  image_url: string | null;
  thumb_url: string | null;
  at: string;
  read: boolean;
};
