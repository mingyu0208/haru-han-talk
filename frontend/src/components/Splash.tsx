// 로그인 전 로딩 화면: '하루한' 다음에 '톡!'이 기포 터지듯 튀어나온다. 배경 기포는 아래에서 위로.
const BUBBLES = [
  [8, 18, 9], [20, 10, 7], [82, 24, 11], [75, 12, 8], [15, 14, 10], [87, 8, 6],
  [50, 30, 12], [38, 10, 8], [68, 16, 9], [5, 22, 13], [90, 10, 7], [28, 8, 6], [58, 12, 10], [84, 20, 12],
] as const;

export function Splash() {
  return (
    <div className="splash" role="status" aria-label="하루한톡! 불러오는 중">
      {BUBBLES.map(([left, size, dur], i) => (
        <span
          key={i}
          className="bubble"
          style={{ left: `${left}%`, width: size, height: size, animationDuration: `${dur}s`, animationDelay: `${-i * 0.7}s` }}
        />
      ))}
      <div className="word">하루한</div>
      <div className="tok">톡!</div>
      <div className="tag">오늘 한 장, 톡! 하고 기록해요</div>
    </div>
  );
}
