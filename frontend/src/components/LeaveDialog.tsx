/** 저장하지 않고 나가려 할 때 화면 안에서 한 번 묻는다 */
export function LeaveDialog({ stay, onStay, onLeave }: { stay: string; onStay: () => void; onLeave: () => void }) {
  return (
    <div className="room-dialog-back" onClick={onStay}>
      <div className="room-dialog" role="dialog" aria-modal="true" aria-labelledby="leave-title" onClick={(e) => e.stopPropagation()}>
        <p id="leave-title" className="lead">저장하지 않고 나갈까요?</p>
        <p className="meta">바꾼 내용은 사라져요.</p>
        <button className="btn pop wide" onClick={onStay}>{stay}</button>
        <button className="btn ghost wide" onClick={onLeave}>나가기</button>
      </div>
    </div>
  );
}
