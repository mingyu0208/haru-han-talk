import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router";
import { api } from "../api/client";
import { Icon } from "./Icon";

/** 화면 아래 떠 있는 흰 알약 줄. 글자 없이 아이콘만(이름은 aria-label로). 올리기는 달력 화면의 + 버튼. */
export function TabBar() {
  const loc = useLocation();
  const [unread, setUnread] = useState(0);
  const [chatUnread, setChatUnread] = useState(0);

  useEffect(() => {
    // 실시간 푸시는 2단계. MVP는 화면을 옮길 때마다 안 읽은 개수를 다시 받는다.
    api.get<{ count: number }>("/me/notifications/unread-count").then((r) => setUnread(r.count), () => {});
    api.get<{ count: number }>("/chats/unread-count").then((r) => setChatUnread(r.count), () => {});
  }, [loc.pathname]);

  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <nav className="dock" aria-label="메뉴">
      <NavLink to="/" end className={cls} aria-label="달력"><Icon name="calendar" size={26} /></NavLink>
      <NavLink to="/feed" className={cls} aria-label="피드"><Icon name="globe" size={26} /></NavLink>
      <NavLink to="/chats" className={cls} aria-label={chatUnread > 0 ? `대화, 안 읽은 메시지 ${chatUnread}개` : "대화"}>
        <Icon name="message" size={26} />
        {chatUnread > 0 && <span className="badge" aria-hidden>{chatUnread > 99 ? "99+" : chatUnread}</span>}
      </NavLink>
      <NavLink to="/me" end className={cls} aria-label="프로필"><Icon name="user" size={26} /></NavLink>
      <NavLink to="/notifications" className={cls} aria-label="알림">
        <Icon name="bell" size={26} />
        {unread > 0 && <span className="badge" aria-label={`안 읽은 알림 ${unread}개`}>{unread > 99 ? "99+" : unread}</span>}
      </NavLink>
    </nav>
  );
}
