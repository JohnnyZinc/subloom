/**
 * “策略与分流 → 分流规则”长按拖拽排序的纯逻辑。
 * 插入位置均以“移除被拖动条目后的列表”为基准。
 */

export const RULE_DRAG_HOLD_MS = 360;
export const RULE_DRAG_SLOP_PX = 6;

/**
 * 根据每个条目的垂直中点，计算拖动条目的插入位置。
 * 指针越过某个条目的中点，就排到它后面；被拖动的条目本身不参与计算。
 */
export function ruleDropInsertIndex(midpoints, sourceIndex, pointerY) {
  let insertIndex = 0;
  for (let index = 0; index < midpoints.length; index += 1) {
    if (index === sourceIndex) {
      continue;
    }
    if (midpoints[index] < pointerY) {
      insertIndex += 1;
    }
  }
  return insertIndex;
}

/**
 * 计算插入位置指示。null 表示顺序没有变化，无需显示指示线。
 * 返回值里的 index 指向“移除被拖动条目后的剩余条目”。
 */
export function ruleDropIndicator(insertIndex, sourceIndex, remainingCount) {
  if (!remainingCount || insertIndex === sourceIndex) {
    return null;
  }
  if (insertIndex < remainingCount) {
    return { index: insertIndex, position: "before" };
  }
  return { index: remainingCount - 1, position: "after" };
}

/** 把 fromIndex 移动到 insertIndex（基于移除后的列表），不修改入参。 */
export function moveRuleByInsertIndex(items, fromIndex, insertIndex) {
  if (!Number.isInteger(fromIndex) || fromIndex < 0 || fromIndex >= items.length) {
    return items.slice();
  }
  const next = items.slice();
  const [moved] = next.splice(fromIndex, 1);
  const at = Math.max(0, Math.min(insertIndex, next.length));
  next.splice(at, 0, moved);
  return next;
}
