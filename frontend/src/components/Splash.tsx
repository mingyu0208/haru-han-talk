import { Wave } from "./Glass";

// 로그인 전 로딩 화면: '하루한' 다음에 '톡!'이 기포 터지듯 튀어나온다. 배경 기포는 아래에서 위로.
const BUBBLES = [
  [8, 18, 9], [20, 10, 7], [82, 24, 11], [75, 12, 8], [15, 14, 10], [87, 8, 6],
  [50, 30, 12], [38, 10, 8], [68, 16, 9], [5, 22, 13], [90, 10, 7], [28, 8, 6], [58, 12, 10], [84, 20, 12],
] as const;

/** 배경에서 올라오는 기포(장식) */
export function Fizz({ count = BUBBLES.length }: { count?: number }) {
  return (
    <div className="fizz-box" aria-hidden>
      {BUBBLES.slice(0, count).map(([left, size, dur], i) => (
        <span
          key={i}
          className="fizz"
          style={{ left: `${left}%`, width: size, height: size, animationDuration: `${dur}s`, animationDelay: `${-i * 0.7}s` }}
        />
      ))}
    </div>
  );
}

export function Splash() {
  return (
    <div className="splash" role="status" aria-label="하루한톡! 불러오는 중">
      <div className="splash-liquid" aria-hidden><Wave /></div>
      <Fizz />
      <div className="word">하루한</div>
      <div className="tok">톡!</div>
      <div className="tag">오늘 한 장, 톡! 하고 기록해요</div>
    </div>
  );
}

/** 서버에 닿지 못해 로그인 여부를 모를 때. 로그인 화면으로 보내지 않고 다시 시도하게 한다. */
export function Offline({ onRetry }: { onRetry: () => void }) {
  return (
    <main className="splash">
      <div className="splash-liquid" aria-hidden><Wave /></div>
      <h1 className="title">연결이 안 돼요</h1>
      <p className="tag">인터넷을 확인하고 다시 시도해 주세요.<br />로그인은 그대로 유지돼요.</p>
      <button className="btn" onClick={onRetry}>다시 연결하기</button>
    </main>
  );
}
