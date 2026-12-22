/** 글자 그림 → 색마다 path 하나(가로로 이어진 칸은 한 조각). 요소 수가 색 수만큼이라 많이 그려도 가볍다. */
export function pixelPaths(rows: string[], ox = 0, oy = 0): [string, string][] {
  const d = new Map<string, string>();
  rows.forEach((row, y) => {
    for (let x = 0; x < row.length;) {
      const ch = row[x];
      let run = 1;
      while (row[x + run] === ch) run++;
      if (ch !== ".") d.set(ch, `${d.get(ch) ?? ""}M${ox + x} ${oy + y}h${run}v1h-${run}z`);
      x += run;
    }
  });
  return [...d];
}
