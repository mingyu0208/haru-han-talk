import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router";
import { api } from "../api/client";
import { Icon } from "./Icon";

/** 화면 아래 떠 있는 유리 바. 아이콘은 테두리 없는 라인 아이콘만 쓴다. */
export function TabBar() {
  const loc = useLocation();
  const [unread, setUnread] = useState(0);
  const touch = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

  useEffect(() => {
    // 실시간 푸시는 2단계. MVP는 화면을 옮길 때마다 안 읽은 개수를 다시 받는다.
    api.get<{ count: number }>("/me/notifications/unread-count").then((r) => setUnread(r.count), () => {});
  }, [loc.pathname]);

  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <nav className="dock" aria-label="메뉴">
      <NavLink to="/" end className={cls}><Icon name="calendar" />달력</NavLink>
      <NavLink to="/feed" className={cls}><Icon name="globe" />피드</NavLink>
      {/* 휴대폰(터치 화면)은 앱 카메라로, 컴퓨터는 바로 앨범 올리기로 */}
      <NavLink to={touch ? "/camera" : "/upload"} className="shoot" aria-label="사진 올리기"><Icon name="plus" size={26} /></NavLink>
      <NavLink to="/friends" className={cls}><Icon name="users" />친구</NavLink>
      <NavLink to="/notifications" className={cls}>
        <Icon name="bell" />알림
        {unread > 0 && <span className="badge" aria-label={`안 읽은 알림 ${unread}개`}>{unread > 99 ? "99+" : unread}</span>}
      </NavLink>
    </nav>
  );
}
