import { NavLink } from "react-router";
import { Icon } from "./Icon";

/** 화면 아래 메뉴: 달력, 친구, 나. 글자 없이 아이콘만(이름은 aria-label로). 올리기는 달력의 + 버튼, 알림은 위쪽 종. */
export function TabBar() {
  const cls = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <nav className="dock" aria-label="메뉴">
      <NavLink to="/" end className={cls} aria-label="달력"><Icon name="calendar" size={26} /></NavLink>
      <NavLink to="/friends" className={cls} aria-label="친구"><Icon name="users" size={26} /></NavLink>
      <NavLink to="/me" end className={cls} aria-label="나"><Icon name="user" size={26} /></NavLink>
    </nav>
  );
}
