import { Navigate, Outlet, Route, Routes, useParams } from "react-router";
import { AuthProvider, useAuth } from "./auth";
import { Offline, Splash } from "./components/Splash";
import { TabBar } from "./components/TabBar";
import { CalendarPage } from "./pages/CalendarPage";
import { CameraPage } from "./pages/CameraPage";
import { ChatRoomPage } from "./pages/ChatRoomPage";
import { ChatsPage } from "./pages/ChatsPage";
import { DayPage } from "./pages/DayPage";
import { DayStoryPage } from "./pages/DayStoryPage";
import { FeedPage } from "./pages/FeedPage";
import { FriendsPage } from "./pages/FriendsPage";
import { Login } from "./pages/Login";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ProfileEditPage } from "./pages/ProfileEditPage";
import { ProfilePage } from "./pages/ProfilePage";
import { StoriesPage } from "./pages/StoriesPage";
import { AdminPage, AdminUserPage } from "./pages/AdminPage";
import { CharacterPage } from "./pages/CharacterPage";
import { RoomPage } from "./pages/RoomPage";
import { RoomEditPage } from "./pages/RoomEditPage";
import { PrivacyPage } from "./pages/PrivacyPage";
import { SettingsPage } from "./pages/SettingsPage";
import { Signup } from "./pages/Signup";
import { SocialSignup } from "./pages/SocialSignup";
import { StreakPage } from "./pages/StreakPage";
import { UploadPage } from "./pages/UploadPage";

/** 개인정보 안내(/privacy)를 뺀 모든 화면은 로그인 필요(요구사항: 비로그인 접근 없음). 서버도 401로 막는다. */
function RequireAuth() {
  const { state, retry } = useAuth();
  if (state.status === "loading") return <Splash />;
  if (state.status === "offline") return <Offline onRetry={retry} />;
  if (state.status === "out") return <Navigate to="/login" replace />;
  return <Outlet />;
}

function GuestOnly() {
  const { state, retry } = useAuth();
  if (state.status === "loading") return <Splash />;
  if (state.status === "offline") return <Offline onRetry={retry} />;
  if (state.status === "in") return <Navigate to="/" replace />;
  return <Outlet />;
}

function WithTabs() {
  return (
    <>
      <Outlet />
      <TabBar />
    </>
  );
}

export function App() {
  return (
    <AuthProvider>
      <div className="app">
        <Routes>
          <Route element={<GuestOnly />}>
            <Route path="/login" element={<Login />} />
            <Route path="/signup" element={<Signup />} />
            <Route path="/signup/social" element={<SocialSignup />} />
          </Route>
          <Route element={<RequireAuth />}>
            <Route element={<WithTabs />}>
              <Route path="/" element={<CalendarPage />} />
              <Route path="/me" element={<ProfilePage />} />
              <Route path="/u/:handle" element={<OtherProfile />} />
              <Route path="/feed" element={<FeedPage />} />
              <Route path="/notifications" element={<NotificationsPage />} />
              <Route path="/chats" element={<ChatsPage />} />
            </Route>
            <Route path="/u/:handle/day/:date" element={<DayPage />} />
            <Route path="/u/:handle/story/:date" element={<DayStoryPage />} />
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/camera" element={<CameraPage />} />
            <Route path="/streak" element={<StreakPage />} />
            <Route path="/stories" element={<StoriesPage />} />
            <Route path="/friends" element={<FriendsPage />} />
            <Route path="/chats/:handle" element={<ChatRoomPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/admin/u/:handle" element={<AdminUserPage />} />
            <Route path="/me/edit" element={<ProfileEditPage />} />
            <Route path="/me/room" element={<RoomPage />} />
            <Route path="/me/room/edit" element={<RoomEditPage />} />
            <Route path="/me/character" element={<CharacterPage />} />
            <Route path="/u/:handle/room" element={<RoomPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </AuthProvider>
  );
}

/** 사람이 바뀌면 화면 상태(탭·필터)를 새로 시작한다. */
function OtherProfile() {
  const { handle } = useParams();
  return <ProfilePage key={handle} />;
}
