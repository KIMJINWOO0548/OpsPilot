export type DiffSource = {source_id: string; text: string};
export type DiffLine = {source: string; text: string; tone: 'fail' | 'pass'};

function groupedLines(documents: DiffSource[]) {
  const groups = new Map<string, string[]>();
  for (const document of documents) {
    const lines = groups.get(document.source_id) ?? [];
    for (const line of document.text.split(/\r?\n/)) {
      if (line.trim()) lines.push(line);
    }
    groups.set(document.source_id, lines);
  }
  return groups;
}

export function changedLines(before: DiffSource[], after: DiffSource[]): DiffLine[] | null {
  const previous = groupedLines(before);
  const next = groupedLines(after);
  const lines: DiffLine[] = [];
  let cellsLeft = 1_000_000;

  for (const source of new Set([...previous.keys(), ...next.keys()])) {
    const left = previous.get(source) ?? [];
    const right = next.get(source) ?? [];
    const stride = right.length + 1;
    const cells = (left.length + 1) * stride;
    cellsLeft -= cells;
    if (cellsLeft < 0) return null;

    // Keep the longest sequence of shared lines so a move appears as a removal and addition.
    const shared = new Uint32Array(cells);
    for (let i = left.length - 1; i >= 0; i--) {
      for (let j = right.length - 1; j >= 0; j--) {
        const position = i * stride + j;
        shared[position] = left[i] === right[j] ? 1 + shared[position + stride + 1] :
          Math.max(shared[position + stride], shared[position + 1]);
      }
    }
    let i = 0;
    let j = 0;
    while (i < left.length || j < right.length) {
      const position = i * stride + j;
      if (i < left.length && j < right.length && left[i] === right[j]) {
        i++;
        j++;
      } else if (i < left.length && (j === right.length || shared[position + stride] >= shared[position + 1])) {
        lines.push({source, text: left[i++], tone: 'fail'});
      } else {
        lines.push({source, text: right[j++], tone: 'pass'});
      }
    }
  }
  return lines;
}
