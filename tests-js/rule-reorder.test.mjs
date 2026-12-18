import test from "node:test";
import assert from "node:assert/strict";

import {
  RULE_DRAG_HOLD_MS,
  RULE_DRAG_SLOP_PX,
  moveRuleByInsertIndex,
  ruleDropIndicator,
  ruleDropInsertIndex,
} from "../console/rule-reorder.js";

// 四条规则自上而下的垂直中点：A=10, B=30, C=50, D=70。
const midpoints = [10, 30, 50, 70];

test("拖动条目本身不参与落点计算", () => {
  // 拖动 B（下标 1）：剩余 A/C/D 的中点 10/50/70。
  assert.equal(ruleDropInsertIndex(midpoints, 1, 5), 0);
  assert.equal(ruleDropInsertIndex(midpoints, 1, 20), 1);
  assert.equal(ruleDropInsertIndex(midpoints, 1, 30), 1);
  assert.equal(ruleDropInsertIndex(midpoints, 1, 45), 1);
  assert.equal(ruleDropInsertIndex(midpoints, 1, 51), 2);
  assert.equal(ruleDropInsertIndex(midpoints, 1, 75), 3);
});

test("拖到列表首尾时得到正确的插入位置", () => {
  // 拖动 A 到最后。
  assert.equal(ruleDropInsertIndex(midpoints, 0, 5), 0);
  assert.equal(ruleDropInsertIndex(midpoints, 0, 15), 0);
  assert.equal(ruleDropInsertIndex(midpoints, 0, 31), 1);
  assert.equal(ruleDropInsertIndex(midpoints, 0, 51), 2);
  assert.equal(ruleDropInsertIndex(midpoints, 0, 75), 3);
  // 拖动 D 到最前。
  assert.equal(ruleDropInsertIndex(midpoints, 3, 5), 0);
  assert.equal(ruleDropInsertIndex(midpoints, 3, 15), 1);
  assert.equal(ruleDropInsertIndex(midpoints, 3, 45), 2);
  assert.equal(ruleDropInsertIndex(midpoints, 3, 55), 3);
  assert.equal(ruleDropInsertIndex(midpoints, 3, 75), 3);
});

test("指针恰好在行中点上时视为未越过该行", () => {
  // 拖动 A 时，B 的中点 30 恰好是分界：等于 30 不越过，超过才排到 B 后面。
  assert.equal(ruleDropInsertIndex(midpoints, 0, 30), 0);
  assert.equal(ruleDropInsertIndex(midpoints, 0, 30.01), 1);
});

test("只有一条规则时落点始终是 0", () => {
  assert.equal(ruleDropInsertIndex([20], 0, -100), 0);
  assert.equal(ruleDropInsertIndex([20], 0, 20), 0);
  assert.equal(ruleDropInsertIndex([20], 0, 999), 0);
});

test("插入位置指示只在顺序变化时出现", () => {
  assert.equal(ruleDropIndicator(1, 1, 3), null);
  assert.equal(ruleDropIndicator(0, 0, 0), null);
  assert.deepEqual(ruleDropIndicator(0, 2, 3), { index: 0, position: "before" });
  assert.deepEqual(ruleDropIndicator(1, 0, 3), { index: 1, position: "before" });
  assert.deepEqual(ruleDropIndicator(2, 0, 3), { index: 2, position: "before" });
  assert.deepEqual(ruleDropIndicator(3, 0, 3), { index: 2, position: "after" });
});

test("重排返回新数组且不修改原数组", () => {
  const rules = ["A", "B", "C", "D"];
  assert.deepEqual(moveRuleByInsertIndex(rules, 1, 3), ["A", "C", "D", "B"]);
  assert.deepEqual(moveRuleByInsertIndex(rules, 3, 0), ["D", "A", "B", "C"]);
  assert.deepEqual(moveRuleByInsertIndex(rules, 0, 1), ["B", "A", "C", "D"]);
  assert.deepEqual(moveRuleByInsertIndex(rules, 2, 2), ["A", "B", "C", "D"]);
  assert.deepEqual(rules, ["A", "B", "C", "D"]);
});

test("每一个合法落点都让被拖条目停在该位置", () => {
  const rules = ["A", "B", "C", "D"];
  for (let from = 0; from < rules.length; from += 1) {
    for (let insert = 0; insert < rules.length; insert += 1) {
      const next = moveRuleByInsertIndex(rules, from, insert);
      assert.equal(next.length, rules.length);
      assert.equal(next[insert], rules[from], `from=${from} insert=${insert}`);
      assert.deepEqual([...next].sort(), [...rules].sort());
    }
  }
});

test("非法来源下标不改动列表，越界落点会被收拢到末尾", () => {
  const rules = ["A", "B", "C"];
  assert.deepEqual(moveRuleByInsertIndex(rules, -1, 0), rules);
  assert.deepEqual(moveRuleByInsertIndex(rules, 3, 0), rules);
  assert.deepEqual(moveRuleByInsertIndex(rules, 0, 99), ["B", "C", "A"]);
  assert.deepEqual(moveRuleByInsertIndex([], 0, 0), []);
});

test("长按阈值与防抖容差为合理正值", () => {
  assert.ok(RULE_DRAG_HOLD_MS >= 250 && RULE_DRAG_HOLD_MS <= 600);
  assert.ok(RULE_DRAG_SLOP_PX > 0 && RULE_DRAG_SLOP_PX <= 12);
});
