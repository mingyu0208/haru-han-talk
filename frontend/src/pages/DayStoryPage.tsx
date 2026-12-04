import { Link, useLocation, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import type { DayPhoto } from "../api/types";
import { StoryPlayer } from "../components/StoryPlayer";
import { ErrorBox, Loading } from "../components/ui";
import { formatDay } from "../lib/date";
import { errorText, useLoad } from "../lib/hooks";
import { reducedMotion } from "../lib/streak";

const enc = encodeURIComponent;

/**
 * 달력에서 기록한 날 칸을 누르면: 그날 사진을 화면 가득 한 장씩 넘겨 본다.
 * 무엇이 보일지는 날짜 API(서버 권한)가 정한다. 좋아요·댓글·고치기는 "그날 기록 보기"에서.
 */
export function DayStoryPage() {
  const { handle = "", date = "" } = useParams();
  const nav = useNavigate();
  const loc = useLocation();
  const day = useLoad(() => api.get<{ photos: DayPhoto[] }>(`/users/${enc(handle)}/days/${enc(date)}`), [handle, date]);
  const items = day.data?.photos ?? [];
  const dayLink = `/u/${enc(handle)}/day/${date}`;

  function close() {
    if (loc.key === "default") nav("/", { replace: true });
    else nav(-1);
  }

  return (
    <div className={reducedMotion() ? "recap-screen calm" : "recap-screen"}>
      {day.loading && !day.data && <Loading />}
      {day.error && <ErrorBox text={errorText(day.error)} />}
      {day.data && !items.length && (
        <div className="recap-end">
          <p className="recap-big">볼 수 있는 기록이 없어요</p>
          <button className="btn pop wide" onClick={close}>닫기</button>
        </div>
      )}
      {items.length > 0 && (
        <StoryPlayer items={items} prefix="day-story" onClose={close} onDone={close}
          top={() => <b className="story-who">{formatDay(date)}</b>}
          bottom={(it) => (
            <div className="recap-label story-foot">
              {it.label && <p>{it.label}</p>}
              <Link to={dayLink} replace onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()}>
                그날 기록 보기
              </Link>
            </div>
          )} />
      )}
    </div>
  );
}
