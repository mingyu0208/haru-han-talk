import { useMemo } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import type { Profile, Room, Streak } from "../api/types";
import { useMe } from "../auth";
import { Icon } from "../components/Icon";
import { ErrorBox, Loading } from "../components/ui";
import { errorText, useLoad } from "../lib/hooks";
import { blocksOf, RoomView } from "../room/RoomView";
import { Walker } from "../room/Walker";

const enc = encodeURIComponent;

/** 방에 들어온 화면("/me/room", "/u/:handle/room"). 캐릭터가 돌아다니고, 내 방이면 꾸미기·캐릭터로 갈 수 있다. */
export function RoomPage() {
  const me = useMe();
  const { handle = me.handle } = useParams();
  const mine = handle === me.handle;
  const nav = useNavigate();
  const loc = useLocation();
  const room = useLoad(() => api.get<Room>(`/users/${enc(handle)}/room`), [handle]);
  const who = useLoad(() => api.get<Profile>(`/users/${enc(handle)}`), [handle]);
  const streak = useLoad(() => (mine ? api.get<Streak>("/me/streak") : Promise.resolve(null)), [mine]);
  const layout = room.data?.layout;
  const blocks = useMemo(() => (layout ? blocksOf(layout) : []), [layout]);
  const name = who.data?.display_name ?? "";
  const look = room.data?.character;

  const s = streak.data;
  const says = mine
    ? [
        s?.today_done ? `오늘 기록했어요! ${s.current}일째예요` : "오늘은 아직 기록이 없어요",
        "액자에 좋아하는 사진을 걸어 봐요",
        "여기가 우리 방이에요",
      ]
    : ["놀러 와 줘서 고마워요", `여기는 ${name}님의 방이에요`, "천천히 구경하고 가요"];

  const back = () => (loc.key === "default" ? nav(mine ? "/me" : `/u/${enc(handle)}`, { replace: true }) : nav(-1));
  return (
    <div className="screen bare room-home">
      <div className="bar">
        <button className="icon-btn" aria-label="뒤로" onClick={back}><Icon name="chevron-left" size={26} /></button>
        <h1 className="title grow">{mine ? "내 방" : name && `${name}님의 방`}</h1>
      </div>
      {room.error ? <ErrorBox text={errorText(room.error)} onRetry={room.reload} /> : !room.data ? <Loading /> : (
        <>
          <RoomView layout={room.data.layout} photos={room.data.photos} title={mine ? "내 방" : `${name}님의 방`}>
            {look && <Walker look={look} blocks={blocks} name={mine ? "내" : `${name}님의`} says={says} />}
          </RoomView>
          {look && <p className="meta room-hint">캐릭터를 누르면 말을 해요.</p>}
          {mine && (
            <>
              {!look && <p className="room-hint">아직 방이 비어 있어요. 내 캐릭터를 만들어 살게 해 주세요.</p>}
              <div className="room-doors">
                <Link className={look ? "btn ghost" : "btn pop"} to="/me/character"><Icon name="user" size={20} />{look ? "캐릭터 바꾸기" : "캐릭터 만들기"}</Link>
                <Link className={look ? "btn pop" : "btn ghost"} to="/me/room/edit"><Icon name="pencil" size={20} />방 꾸미기</Link>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
