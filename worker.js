/* 흰둥이 초간단 식단 v2.8.1 — worker.js (Web Worker)
 * ─────────────────────────────────────────────────────────────────────────────
 * 「200선 × 151종」 식단 조합(buildPlan) · 예산 최적화(optimizePlanForBudget) ·
 * 장바구니 계산(calcCart) 을 메인 스레드 밖에서 실행해 UI 멈춤(main-thread blocking)을 없앱니다.
 *
 * 메시지 규약
 *   main → worker : { type: 'init', skus, recipesCore }            데이터 주입(1회)
 *                   { type: 'compute', seq, sig, settings }          계산 요청
 *   worker → main : { type: 'ready', recipes, items }
 *                   { type: 'result', seq, sig, result }
 *                   { type: 'result', seq, sig, error }
 *
 * 계산 결과는 index.html 의 메인 스레드 계산(buildPlan → summarizePlan → calcCart)과
 * 같은 함수를 그대로 옮긴 것이라, 같은 settings 에서는 숫자·메뉴가 100% 같습니다.
 * (scripts/verify_v280.py 가 두 결과의 완전 일치를 검증합니다.)
 *
 * 이 파일은 localStorage · document · window 를 쓰지 않습니다 (Worker 전역에서 실행).
 */
'use strict';

var W_ITEMS = {};
var W_PANTRY = {};
var W_RECIPES = [];
var W_UNIT_PRICE = {};
var W_EXCLUDE_GROUPS = [];
var W_CONTAINERS = null;
var W_FREE_SHIP_COUPANG = 0;
var W_FREE_SHIP_NAVER = 0;
var W_SHIP_FEE_DEFAULT = 0;
var W_DATA = false;

// 현재 계산 요청의 설정 스냅샷 (한 번에 하나씩 동기로 계산하므로 모듈 전역으로 둡니다)
var S = null;

var MIN_ELIGIBLE_RECIPES = 4;
var DAY_NAMES = ['월', '화', '수', '목', '금', '토', '일'];
var CONTAINER_FALLBACK = {
  minMainCap: 2, subThreshold: 2, subCount: 1,
  pricingTiers: [
    { maxTotal: 3, coupang: 7980, naver: 9800 },
    { maxTotal: 5, coupang: 12900, naver: 12400 },
    { maxTotal: null, coupang: 15900, naver: 14900 }
  ]
};

function formatWon(n) { return Math.round(n).toLocaleString('ko-KR'); }
function round1(n) { return Math.round(n * 10) / 10; }
function round2(n) { return Math.round(n * 100) / 100; }
function pad2(n) { return n < 10 ? '0' + n : '' + n; }

// ---- 랜덤 (시드 고정) — index.html 과 동일 ----
function mulberry32(a) {
  return function () {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    var t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
function strHash(s) {
  var h = 2166136261;
  for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

// ---- 데이터 주입 (index.html applyData 의 계산 부분과 동일) ----
function computeRecipeUsageCost(r) {
  var sum = 0;
  for (var k in r.need) {
    if (r.need.hasOwnProperty(k) && !W_PANTRY[k]) sum += W_UNIT_PRICE[k] * r.need[k];
  }
  return sum;
}
function applyData(skus, recipesData) {
  skus = skus || {};
  recipesData = recipesData || {};
  W_ITEMS = skus.items || {};
  W_PANTRY = {};
  W_EXCLUDE_GROUPS = [];
  Object.keys(W_ITEMS).forEach(function (k) {
    if (W_ITEMS[k].pantry) W_PANTRY[k] = true;
  });
  (skus.excludeGroups || []).forEach(function (g) {
    var keys = (g.keys || []).filter(function (k) { return !!W_ITEMS[k]; });
    if (keys.length) W_EXCLUDE_GROUPS.push({ key: g.key, label: g.label, keys: keys });
  });
  var dv = skus.delivery || {};
  W_FREE_SHIP_COUPANG = (dv.coupang && dv.coupang.freeShipThreshold) || 19800;
  W_FREE_SHIP_NAVER = (dv.naver && dv.naver.freeShipThreshold) || 30000;
  W_SHIP_FEE_DEFAULT = dv.defaultShipFee || 3000;
  W_CONTAINERS = skus.containers || null;

  W_RECIPES = recipesData.recipes || [];
  W_UNIT_PRICE = {};
  Object.keys(W_ITEMS).forEach(function (k) { W_UNIT_PRICE[k] = W_ITEMS[k].coupang / W_ITEMS[k].packSize; });
  W_RECIPES.forEach(function (r) {
    r.tags = Object.keys(r.need); // 제외 필터·장바구니 품목은 need 키와 항상 일치
    r.cost = computeRecipeUsageCost(r);
  });
  W_DATA = true;
}

function goalScore(r, goal) {
  var value = r.cost / r.kcal; // 원/kcal
  if (goal === 'protein') return r.protein * 0.7 + (2.8 - value) * 0.5;
  if (goal === 'diet') return r.fiber * 1.1 + r.protein * 0.20 - r.kcal * 0.028 - (r.sodium > 1100 ? 1.2 : 0) - (r.fat > 22 ? 0.8 : 0);
  if (goal === 'lowcarb') return r.protein * 0.30 + r.fiber * 1.4 - r.carbs * 0.35 - (r.sodium > 1150 ? 0.8 : 0);
  if (goal === 'normal') return r.protein * 0.16 + r.fiber * 0.35 - Math.abs(r.kcal - 520) * 0.008 - (r.sodium > 1000 ? 0.8 : 0) - (r.fat > 22 ? 0.5 : 0) - value * 0.3;
  return -value * 4.5; // budget: 원/칼로리 가성비
}

function makeCell(dIdx, slotIdx, slotKey, slotLabel, recipe, isLunch, isPrep) {
  var title = recipe.title;
  if (isLunch) title = title + ' 도시락';
  if (isPrep) title = title + ' (2인분 조리)';
  return {
    id: 'd' + (dIdx + 1) + 'm' + (slotIdx + 1),
    dayIndex: dIdx, slotKey: slotKey, slotLabel: slotLabel,
    recipe: recipe, title: title,
    isLunch: isLunch, isPrep: isPrep, isLeftover: false,
    prepLabel: '', hasLiquid: false,
    steps: recipe.steps, yt: recipe.yt
  };
}

// ---- 용기 계산 (skus.json containers) ----
function calcContainers(count) {
  if (count <= 0) return { minMain: 0, fullMain: 0, subCount: 0, totalLabel: '필요 없음', estCoupang: 0, estNaver: 0 };
  var cfg = W_CONTAINERS || CONTAINER_FALLBACK;
  var minMain = Math.min(count, cfg.minMainCap);
  var fullMain = count;
  var subCount = count >= cfg.subThreshold ? cfg.subCount : 0;
  var totalNeeded = fullMain + subCount;
  var estCoupang = 0, estNaver = 0;
  var tiers = cfg.pricingTiers || CONTAINER_FALLBACK.pricingTiers;
  for (var ti = 0; ti < tiers.length; ti++) {
    if (tiers[ti].maxTotal === null || tiers[ti].maxTotal === undefined || totalNeeded <= tiers[ti].maxTotal) {
      estCoupang = tiers[ti].coupang;
      estNaver = tiers[ti].naver;
      break;
    }
  }
  return {
    minMain: minMain,
    fullMain: fullMain,
    subCount: subCount,
    totalNeeded: totalNeeded,
    totalLabel: '메인 ' + minMain + '~' + fullMain + '개' + (subCount ? ' + 서브 ' + subCount + '개' : ''),
    estCoupang: estCoupang,
    estNaver: estNaver
  };
}

function getDynamicItems() {
  var lc = S.lunchCount;
  var cInfo = calcContainers(lc);
  var map = {};
  Object.keys(W_ITEMS).forEach(function (k) { map[k] = W_ITEMS[k]; });
  if (S.buyContainers) {
    var cc = W_CONTAINERS || {};
    map['containers'] = {
      name: (cc.namePrefix || '도시락 밀폐용기 세트') + ' (' + cInfo.fullMain + '개' + (cInfo.subCount ? ' + ' + (cc.subLabel || '소형') + ' ' + cInfo.subCount + '개' : '') + ')',
      unit: cc.unit || '초기 1회',
      coupang: cInfo.estCoupang,
      naver: cInfo.estNaver,
      note: (cc.noteTemplate || '750mL 전자레인지용 · 교대 세척이면 최소 {minMain}개만 있어도 OK').replace('{minMain}', cInfo.minMain)
    };
  }
  return map;
}

// ---- 장바구니 가격 계산 핵심 (예산 최적화에서도 같은 계산을 씁니다) ----
function cartBestTotal(cGoods, nGoods, splitC, splitN) {
  var cShipAll = cGoods === 0 ? 0 : (cGoods >= W_FREE_SHIP_COUPANG ? 0 : W_SHIP_FEE_DEFAULT);
  var nShipAll = nGoods === 0 ? 0 : (nGoods >= W_FREE_SHIP_NAVER ? 0 : W_SHIP_FEE_DEFAULT);
  var cShipSplit = splitC === 0 ? 0 : (splitC >= W_FREE_SHIP_COUPANG ? 0 : W_SHIP_FEE_DEFAULT);
  var nShipSplit = splitN === 0 ? 0 : (splitN >= W_FREE_SHIP_NAVER ? 0 : W_SHIP_FEE_DEFAULT);
  return Math.min(cGoods + cShipAll, nGoods + nShipAll, splitC + cShipSplit + splitN + nShipSplit);
}

function computeNeedMap(cells) {
  var need = {};
  cells.forEach(function (cell) {
    var n = cell.recipe.need || {};
    for (var k in n) {
      if (n.hasOwnProperty(k)) need[k] = (need[k] || 0) + n[k];
    }
  });
  return need;
}
function itemPackCount(key, it, needMap) {
  if (key === 'containers' || !it || !it.packSize) return 1;
  var need = needMap && needMap[key] ? needMap[key] : 0;
  if (need <= 0) return 1; // 장바구니에 담긴 품목은 최소 1묶음
  return Math.max(1, Math.ceil(need / it.packSize - 1e-9));
}
function isChecked(k) { return !!(S.checked && S.checked[k]); }

function computeCartCore(keys, needMap, dynArg) {
  var dynItems = dynArg || getDynamicItems();
  var selected = keys.filter(function (k) { return isChecked(k); });
  var cGoods = 0, nGoods = 0, splitC = 0, splitN = 0;
  var splitListC = [], splitListN = [];
  var packs = {};

  selected.forEach(function (k) {
    var it = dynItems[k];
    var pc = itemPackCount(k, it, needMap);
    packs[k] = pc;
    var cp = it.coupang * pc;
    var np = it.naver * pc;
    cGoods += cp;
    nGoods += np;
    if (cp <= np) { splitC += cp; splitListC.push(k); }
    else { splitN += np; splitListN.push(k); }
  });

  var cShipAll = cGoods === 0 ? 0 : (cGoods >= W_FREE_SHIP_COUPANG ? 0 : W_SHIP_FEE_DEFAULT);
  var nShipAll = nGoods === 0 ? 0 : (nGoods >= W_FREE_SHIP_NAVER ? 0 : W_SHIP_FEE_DEFAULT);
  var cShipSplit = splitC === 0 ? 0 : (splitC >= W_FREE_SHIP_COUPANG ? 0 : W_SHIP_FEE_DEFAULT);
  var nShipSplit = splitN === 0 ? 0 : (splitN >= W_FREE_SHIP_NAVER ? 0 : W_SHIP_FEE_DEFAULT);

  var totalC = cGoods + cShipAll;
  var totalN = nGoods + nShipAll;
  var totalSplit = splitC + cShipSplit + splitN + nShipSplit;

  var plans = [
    { id: 'coupang', name: '쿠팡 몰아 사기', goods: cGoods, ship: cShipAll, total: totalC, desc: '상품 ' + formatWon(cGoods) + ' + 배송 ' + formatWon(cShipAll) },
    { id: 'naver', name: '네이버 몰아 사기', goods: nGoods, ship: nShipAll, total: totalN, desc: '상품 ' + formatWon(nGoods) + ' + 배송 ' + formatWon(nShipAll) },
    { id: 'split', name: '쿠팡+네이버 분할', goods: splitC + splitN, ship: cShipSplit + nShipSplit, total: totalSplit,
      desc: '쿠팡 ' + splitListC.length + '개(' + formatWon(splitC + cShipSplit) + ') · 네이버 ' + splitListN.length + '개(' + formatWon(splitN + nShipSplit) + ')' }
  ];
  var best = plans.reduce(function (a, b) { return a.total <= b.total ? a : b; });
  var worstSingle = Math.max(totalC, totalN);

  return { dynItems: dynItems, selected: selected, plans: plans, best: best, splitListC: splitListC, splitListN: splitListN, saveVsSingle: Math.max(0, worstSingle - best.total), packs: packs, needMap: needMap || {} };
}

function getActiveItemKeys(plan) {
  var set = {};
  plan.cells.forEach(function (cell) {
    cell.recipe.tags.forEach(function (t) { if (W_ITEMS[t]) set[t] = true; });
  });
  return Object.keys(W_ITEMS).filter(function (k) { return set[k]; });
}

function calcCart(plan) {
  var keys = getActiveItemKeys(plan);
  var ingCount = keys.length;
  var activeMap = {};
  keys.forEach(function (k) { activeMap[k] = true; });
  var extraAdded = [];
  (S.extras || []).forEach(function (k) {
    if (W_ITEMS[k] && !activeMap[k]) { activeMap[k] = true; keys.push(k); extraAdded.push(k); }
  });
  if (!plan.empty && S.buyContainers) keys.push('containers');
  var needMap = computeNeedMap(plan.cells);
  var core = computeCartCore(keys, needMap);
  core.keys = keys;
  core.ingCount = ingCount;
  core.needMap = needMap;
  core.extraAdded = extraAdded;
  return core;
}

// ---- 예산 반응형 식단 최적화 (index.html 과 같은 알고리즘) ----
var BUDGET_REPEAT_PEN = 3.2;

function buildViewGroups(viewCells) {
  var groups = [], byKey = {};
  viewCells.forEach(function (cell) {
    if (cell.isLeftover) return;
    var g = { slotKey: cell.slotKey, needPrep: Boolean(cell.isPrep), cells: [cell], weight: 1, classIdx: 0 };
    groups.push(g);
    byKey[cell.dayIndex + ':' + cell.slotKey] = g;
  });
  viewCells.forEach(function (cell) {
    if (!cell.isLeftover) return;
    var src = byKey[(cell.dayIndex - 1) + ':d'];
    if (src) { src.cells.push(cell); src.weight += 1; }
    else groups.push({ slotKey: 'd', needPrep: false, cells: [cell], weight: 1, classIdx: 0 });
  });
  return groups;
}

function viewClassCandidates(slotKey, needPrep, avail) {
  var list = avail.filter(function (r) {
    return r.slots.indexOf(slotKey) >= 0 && (!needPrep || r.prep);
  });
  if (list.length === 0 && needPrep) list = avail.filter(function (r) { return r.slots.indexOf(slotKey) >= 0; });
  if (list.length === 0) list = avail.slice();
  return list;
}

function applyRecipeToViewCell(cell, recipe) {
  cell.recipe = recipe;
  if (cell.isLeftover) {
    cell.title = recipe.title + ' 도시락';
    cell.hasLiquid = Boolean(recipe.liquid);
    cell.steps = [
      recipe.liquid ? '국물이 새지 않도록 서브통(300mL) 밀폐를 확인하세요.' : '전날 저녁에 덜어 냉장 보관한 메인통(750mL)을 꺼내요.',
      '뚜껑을 살짝 열어 전자레인지 2분 데워 드세요.'
    ];
    cell.yt = recipe.yt;
  } else {
    cell.title = recipe.title + (cell.isLunch ? ' 도시락' : '') + (cell.isPrep ? ' (2인분 조리)' : '');
    cell.steps = recipe.steps;
    cell.yt = recipe.yt;
  }
}

function optimizePlanForBudget(viewCells, avail, shape, goal, lc, targetBudget, seed) {
  var groups = buildViewGroups(viewCells);
  if (!groups.length) return null;

  // 그룹을 같은 후보 메뉴를 쓰는 클래스로 묶습니다 (slotKey | needPrep)
  var classes = [], classIdxByKey = {};
  for (var gi = 0; gi < groups.length; gi++) {
    var g = groups[gi];
    var key = g.slotKey + '|' + (g.needPrep ? '1' : '0');
    if (classIdxByKey[key] === undefined) {
      classIdxByKey[key] = classes.length;
      classes.push({ key: key, slotKey: g.slotKey, needPrep: g.needPrep, weightSum: 0, groupCount: 0 });
    }
    g.classIdx = classIdxByKey[key];
    classes[g.classIdx].weightSum += g.weight;
    classes[g.classIdx].groupCount += 1;
  }

  var dyn = getDynamicItems();
  var extraKeys = (S.buyContainers && dyn['containers']) ? ['containers'] : [];

  // v2.7.0: SKU 가 151종으로 늘어 2^n 부분집합 탐색은 불가능합니다.
  //   대신 '장바구니에 이미 담긴 SKU 는 추가 비용 0' 이라는 점을 이용한 공유 장바구니 탐욕 구성 + 지역 개선으로
  //   예산 안에서 목표 점수와 메뉴 다양성(반복 감점)을 함께 높입니다.
  var MAX_CHEAP = 36, MAX_SCORE = 12;
  for (var ci = 0; ci < classes.length; ci++) {
    var cls = classes[ci];
    var all = viewClassCandidates(cls.slotKey, cls.needPrep, avail);
    var byCost = all.slice().sort(function (a, b) { return (a.cost - b.cost) || (a.id < b.id ? -1 : (a.id > b.id ? 1 : 0)); });
    var byGoal = all.slice().sort(function (a, b) { return (goalScore(b, goal) - goalScore(a, goal)) || (a.cost - b.cost) || (a.id < b.id ? -1 : 1); });
    var pick = [], seen = {};
    for (var i1 = 0; i1 < byCost.length && pick.length < MAX_CHEAP; i1++) { if (!seen[byCost[i1].id]) { seen[byCost[i1].id] = true; pick.push(byCost[i1]); } }
    for (var i2 = 0; i2 < byGoal.length && i2 < MAX_SCORE; i2++) { if (!seen[byGoal[i2].id]) { seen[byGoal[i2].id] = true; pick.push(byGoal[i2]); } }
    pick.sort(function (a, b) { return (a.cost - b.cost) || (a.id < b.id ? -1 : (a.id > b.id ? 1 : 0)); });
    cls.cands = pick;
  }

  var scoreCache = {};
  function scoreOf(r) {
    if (scoreCache[r.id] === undefined) {
      scoreCache[r.id] = goalScore(r, goal) + ((strHash(String(seed) + '|' + r.id) % 1000) / 1000) * 2.0;
    }
    return scoreCache[r.id];
  }

  var nG = groups.length;
  var OPT_REPEAT_PEN = 8.0;
  var rng = mulberry32((strHash('opt|' + goal + '|' + lc + '|' + seed + '|' + targetBudget) ^ 0x9e3779b9) >>> 0);

  function evalAssign(assign) {
    var usage = 0, need = {}, counts = {};
    for (var i = 0; i < nG; i++) {
      var w = groups[i].weight, r = assign[i];
      usage += w * r.cost;
      counts[r.id] = (counts[r.id] || 0) + w;
      for (var k in r.need) {
        if (r.need.hasOwnProperty(k)) need[k] = (need[k] || 0) + w * r.need[k];
      }
    }
    var keys = Object.keys(need).filter(function (k) { return W_ITEMS[k]; });
    for (var e = 0; e < extraKeys.length; e++) keys.push(extraKeys[e]);
    var core = computeCartCore(keys, need, dyn);
    var quality = 0;
    for (var id in counts) if (counts.hasOwnProperty(id)) { var c = counts[id]; quality -= OPT_REPEAT_PEN * c * (c - 1) / 2; }
    for (var j = 0; j < nG; j++) quality += groups[j].weight * scoreOf(assign[j]);
    var violation = Math.max(0, core.best.total - targetBudget) + Math.max(0, usage - targetBudget);
    var unique = 0;
    for (var uid in counts) if (counts.hasOwnProperty(uid)) unique++;
    return { pack: core.best.total, usage: usage, quality: quality, violation: violation, unique: unique };
  }

  // ---- 공유 장바구니 탐욕 구성 ----
  function greedyPlan(lambda, shuffled) {
    var assign = new Array(nG);
    var need = {}, counts = {}, usage = 0, curPack = 0;
    var order = [];
    for (var oi = 0; oi < nG; oi++) order.push(oi);
    if (shuffled) {
      for (var si = nG - 1; si > 0; si--) {
        var sj = Math.floor(rng() * (si + 1));
        var tmp = order[si]; order[si] = order[sj]; order[sj] = tmp;
      }
    }
    for (var o = 0; o < nG; o++) {
      var i = order[o];
      var w = groups[i].weight;
      var cands = classes[groups[i].classIdx].cands;
      var bestR = null, bestU = -1e18, bestNeed = null, bestPack = 0, bestUsage = 0;
      for (var j = 0; j < cands.length; j++) {
        var r = cands[j];
        var tneed = {};
        for (var k in need) if (need.hasOwnProperty(k)) tneed[k] = need[k];
        for (var k2 in r.need) if (r.need.hasOwnProperty(k2)) tneed[k2] = (tneed[k2] || 0) + w * r.need[k2];
        var keys = Object.keys(tneed).filter(function (kk) { return W_ITEMS[kk]; });
        for (var e = 0; e < extraKeys.length; e++) keys.push(extraKeys[e]);
        var pack = computeCartCore(keys, tneed, dyn).best.total;
        var newUsage = usage + w * r.cost;
        var contrib = w * scoreOf(r) - OPT_REPEAT_PEN * w * (counts[r.id] || 0);
        var overU = Math.max(0, newUsage - targetBudget) - Math.max(0, usage - targetBudget);
        var u = contrib - lambda * ((pack - curPack) + overU * 0.5);
        if (u > bestU) { bestU = u; bestR = r; bestNeed = tneed; bestPack = pack; bestUsage = newUsage; }
      }
      assign[i] = bestR;
      need = bestNeed; curPack = bestPack; usage = bestUsage;
      counts[bestR.id] = (counts[bestR.id] || 0) + w;
    }
    return assign;
  }

  function localQuality(startAssign, capV, minU) {
    var assign = startAssign.slice();
    var cur = evalAssign(assign);
    if (cur.violation > capV + 1e-6 || cur.unique < minU) return { assign: assign, ev: cur };
    for (var iter = 0; iter < 20; iter++) {
      var bestI = -1, bestJ = -1, bestEval = null;
      for (var i = 0; i < nG; i++) {
        var cls = classes[groups[i].classIdx];
        var r0 = assign[i];
        for (var j = 0; j < cls.cands.length; j++) {
          var r1 = cls.cands[j];
          if (r1.id === r0.id) continue;
          assign[i] = r1;
          var ev = evalAssign(assign);
          assign[i] = r0;
          if (ev.violation <= capV + 1e-6 && ev.unique >= minU && ev.quality > cur.quality + 1e-9 && (!bestEval || ev.quality > bestEval.quality + 1e-9)) {
            bestEval = ev; bestI = i; bestJ = j;
          }
        }
      }
      if (bestI < 0) break;
      assign[bestI] = classes[groups[bestI].classIdx].cands[bestJ];
      cur = bestEval;
    }
    return { assign: assign, ev: cur };
  }

  // 최소 장바구니 결제액(가장 싼 재료 조합) = 예산 현실 카드의 '최소 N원' 안내
  var cheapAssign = [];
  for (var g0 = 0; g0 < nG; g0++) cheapAssign.push(classes[groups[g0].classIdx].cands[0]);

  // λ(원당 품질 가중치)를 여러 값으로 탐색 + 순서 섞기
  var lambdas = [0.0005, 0.0012, 0.002, 0.0035, 0.0055, 0.008, 0.012, 0.018, 0.027, 0.04, 0.06];
  var results = [];
  for (var li = 0; li < lambdas.length; li++) {
    var a1 = greedyPlan(lambdas[li], false);
    results.push({ assign: a1, ev: evalAssign(a1) });
  }
  for (var ls = 0; ls < 4; ls++) {
    var lam = lambdas[1 + Math.floor(rng() * (lambdas.length - 1))];
    var a2 = greedyPlan(lam, true);
    results.push({ assign: a2, ev: evalAssign(a2) });
  }
  // 최저가 시작도 후보에 넣습니다
  results.push({ assign: cheapAssign, ev: evalAssign(cheapAssign) });
  // 가장 싼 재료 조합의 장바구니 결제액 = '새로 장 보면 최소 N원부터' 안내
  var minUpfront = Infinity;
  for (var mui = 0; mui < results.length; mui++) if (results[mui].ev.pack < minUpfront) minUpfront = results[mui].ev.pack;

  // v2.7.0-b: 예산 초과(violation)와 품질·다양성(quality)을 하나의 점수로 비교합니다.
  var VIO_W = 0.006;
  function fScore(ev) { return ev.quality - VIO_W * ev.violation; }
  function localSoft(startAssign) {
    var assign = startAssign.slice();
    var cur = evalAssign(assign);
    for (var iter = 0; iter < 24; iter++) {
      var bestI = -1, bestJ = -1, bestEval = null, bestF = fScore(cur);
      for (var i = 0; i < nG; i++) {
        var cls = classes[groups[i].classIdx];
        var r0 = assign[i];
        for (var j = 0; j < cls.cands.length; j++) {
          var r1 = cls.cands[j];
          if (r1.id === r0.id) continue;
          assign[i] = r1;
          var ev = evalAssign(assign);
          assign[i] = r0;
          var fv = fScore(ev);
          if (fv > bestF + 1e-9 && (!bestEval || fv > bestF + 1e-9)) { bestF = fv; bestEval = ev; bestI = i; bestJ = j; }
        }
      }
      if (bestI < 0) break;
      assign[bestI] = classes[groups[bestI].classIdx].cands[bestJ];
      cur = bestEval;
    }
    return { assign: assign, ev: cur };
  }

  results.sort(function (a, b) { return fScore(b.ev) - fScore(a.ev); });
  var qBest = null;
  var tryN = Math.min(4, results.length);
  for (var qi = 0; qi < tryN; qi++) {
    var qr = localSoft(results[qi].assign);
    if (!qBest || fScore(qr.ev) > fScore(qBest.ev) + 1e-9) qBest = qr;
  }
  if (!qBest) qBest = results[0];
  // 한 번 더: 최선 해를 살짝 흔들었다가 다시 개선 (지역 최적 탈출 + 다시 짜기 때 시드별 변화)
  for (var pr = 0; pr < 2; pr++) {
    var pert = qBest.assign.slice();
    for (var p1 = 0; p1 < nG; p1++) {
      if (rng() < (pr === 0 ? 0.25 : 0.5)) {
        var cs = classes[groups[p1].classIdx].cands;
        pert[p1] = cs[Math.floor(rng() * cs.length)];
      }
    }
    var qr2 = localSoft(pert);
    if (fScore(qr2.ev) > fScore(qBest.ev) + 1e-9) qBest = qr2;
  }

  var bestAssign = qBest.assign;
  var bestEv = qBest.ev;
  for (var g4 = 0; g4 < groups.length; g4++) {
    var grp = groups[g4];
    for (var cc = 0; cc < grp.cells.length; cc++) applyRecipeToViewCell(grp.cells[cc], bestAssign[g4]);
  }
  return { applied: true, usage: bestEv.usage, minUpfront: minUpfront, feasible: bestEv.violation <= 1e-6 };
}

// ---- 식단 생성 (index.html buildPlan 과 같은 알고리즘 · 설정은 S 에서 읽음) ----
function buildPlan() {
  var days = S.days, mpd = S.mpd;
  var lc = S.lunchCount;
  var goal = S.goal;
  var seed = S.seed;
  var todayIdx = S.todayIdx;
  var excl = S.excl || {};
  var shape = { days: days, mpd: mpd, meals: days * mpd, fracNum: days, fracDen: 7 };

  var avail = W_RECIPES.filter(function (r) {
    return !r.tags.some(function (t) { return excl[t]; });
  });

  if (avail.length < MIN_ELIGIBLE_RECIPES) {
    return {
      empty: true, availCount: avail.length, goal: goal, seed: seed, lc: lc,
      shape: shape, todayIdx: todayIdx, days: [], cells: [], dayIdxs: [],
      weekUsageCost: 0, weekItemCount: 0, totalCells: shape.meals
    };
  }

  var rand = mulberry32((strHash(goal + '|' + lc + '|' + mpd + '|' + seed) ^ Math.imul(seed, 2654435761)) >>> 0);

  function cands(slot, needPrep) {
    var list = avail.filter(function (r) { return r.slots.indexOf(slot) >= 0 && (!needPrep || r.prep); });
    if (list.length === 0 && needPrep) list = avail.filter(function (r) { return r.slots.indexOf(slot) >= 0; });
    if (list.length === 0) list = avail.filter(function (r) { return !needPrep || r.prep; });
    if (list.length === 0) list = avail;
    return list;
  }

  var used = {};
  function sharedTags(a, b) {
    var n = 0;
    for (var i = 0; i < a.tags.length; i++) {
      if (b.tags.indexOf(a.tags[i]) >= 0) n++;
    }
    return n;
  }
  function pick(list, pen, avoid) {
    var best = null, bestScore = -1e9;
    for (var i = 0; i < list.length; i++) {
      var r = list[i];
      var s = rand() * 2.6 + goalScore(r, goal) - (used[r.id] || 0) * 3.2;
      if (pen && pen[r.id]) s -= pen[r.id];
      if (avoid) {
        for (var j = 0; j < avoid.length; j++) {
          if (avoid[j] && avoid[j].recipe) s -= sharedTags(r, avoid[j].recipe) * avoid[j].w;
        }
      }
      if (s > bestScore) { bestScore = s; best = r; }
    }
    used[best.id] = (used[best.id] || 0) + 1;
    return best;
  }
  function addPen(p, recipe, w) {
    if (!recipe) return p;
    p[recipe.id] = (p[recipe.id] || 0) + w;
    return p;
  }

  var daysArr = [], cells = [];
  for (var d = 0; d < 7; d++) {
    var prevDay = d > 0 ? daysArr[d - 1] : null;
    var prevLunch = prevDay ? prevDay[mpd === 3 ? 1 : 0] : null;
    var prevDinner = prevDay ? prevDay[prevDay.length - 1] : null;

    var bRec = null, dRec = null, bCell = null, dCell = null, lCell = null;

    // 1) 아침 (3끼일 때만)
    if (mpd === 3) {
      var bPen = {};
      if (prevDay) addPen(bPen, prevDay[0].recipe, 3.0);
      bRec = pick(cands('b', false), bPen);
      bCell = makeCell(d, 0, 'b', '아침', bRec, false, false);
    }

    // 2) 저녁 (2끼·3끼) — 도시락 N회면 월~N요일 저녁은 2인분 조리
    var isPrep = mpd >= 2 && d < lc;
    if (mpd >= 2) {
      var dPen = {};
      if (bRec) addPen(dPen, bRec, 5.0);
      if (prevDinner) addPen(dPen, prevDinner.recipe, 2.5);
      dRec = pick(cands('d', isPrep), dPen, bRec ? [{ recipe: bRec, w: 1.1 }] : null);
      dCell = makeCell(d, 2, 'd', '저녁', dRec, false, isPrep);
      if (isPrep) dCell.prepLabel = DAY_NAMES[d + 1] + ' 도시락 1인분';
    }

    // 3) 점심 — 도시락 N회면 화~N+1요일 점심은 전날 저녁 2인분의 남은 1인분
    if (mpd >= 2 && d >= 1 && d <= lc) {
      var prevRec = prevDinner.recipe;
      used[prevRec.id] = (used[prevRec.id] || 0) + 1;
      lCell = makeCell(d, 1, 'l', '점심', prevRec, true, false);
      lCell.isLeftover = true;
      lCell.hasLiquid = Boolean(prevRec.liquid);
      lCell.steps = [
        prevRec.liquid ? '국물이 새지 않도록 서브통(300mL) 밀폐를 확인하세요.' : '전날 저녁에 덜어 냉장 보관한 메인통(750mL)을 꺼내요.',
        '뚜껑을 살짝 열어 전자레인지 2분 데워 드세요.'
      ];
      lCell.yt = prevRec.yt;
    } else {
      var lPen = {};
      if (bRec) addPen(lPen, bRec, 5.0);
      if (dRec) addPen(lPen, dRec, 4.0);
      if (prevLunch) addPen(lPen, prevLunch.recipe, 2.5);
      var lRec = pick(cands('l', false), lPen, [{ recipe: bRec, w: 1.0 }, { recipe: dRec, w: 1.2 }]);
      lCell = makeCell(d, 1, 'l', '점심', lRec, false, false);
    }

    var day;
    if (mpd === 3) day = [bCell, lCell, dCell];
    else if (mpd === 2) day = [lCell, dCell];
    else day = [lCell];
    daysArr.push(day);
    for (var ci = 0; ci < day.length; ci++) cells.push(day[ci]);
  }

  // ---- 7일 전체 사용량 (장바구니 비교 기준) ----
  var weekUsageCost = 0, weekTagSet = {};
  daysArr.forEach(function (dd) {
    dd.forEach(function (c) {
      weekUsageCost += c.recipe.cost || 0;
      c.recipe.tags.forEach(function (t) { if (W_ITEMS[t]) weekTagSet[t] = true; });
    });
  });
  var weekItemCount = Object.keys(weekTagSet).length;

  // ---- 고른 일수만 보여 주기 ----
  var viewDays = [], dayIdxs = [], viewCells = [];
  if (days === 1) {
    viewDays = [daysArr[todayIdx]];
    dayIdxs = [todayIdx];
    viewCells = daysArr[todayIdx].slice();
  } else {
    viewDays = daysArr.slice(0, days);
    for (var di = 0; di < days; di++) {
      dayIdxs.push(di);
      viewCells = viewCells.concat(daysArr[di]);
    }
  }

  // ---- 예산 반응형 최적화 ----
  var targetBudget = Math.round(S.budget * days / 7);
  var viewUsage = 0;
  viewCells.forEach(function (c) { viewUsage += c.recipe.cost || 0; });
  var viewKeys = getActiveItemKeys({ cells: viewCells });
  if (S.buyContainers) viewKeys.push('containers');
  var viewPack = computeCartCore(viewKeys, computeNeedMap(viewCells)).best.total;
  var budgetMinUpfront = null;
  var budgetOptimized = false;
  if (viewUsage > targetBudget || viewPack > targetBudget) {
    var opt = optimizePlanForBudget(viewCells, avail, shape, goal, lc, targetBudget, seed);
    if (opt && opt.applied) {
      budgetOptimized = true;
      budgetMinUpfront = opt.minUpfront;
      viewUsage = 0;
      var viewTags = {};
      viewCells.forEach(function (c) {
        viewUsage += c.recipe.cost || 0;
        c.recipe.tags.forEach(function (t) { if (W_ITEMS[t]) viewTags[t] = true; });
      });
      weekItemCount = Object.keys(viewTags).length;
      weekUsageCost = days === 7 ? viewUsage : Math.round(viewUsage / days * 7);
    }
  }

  return {
    days: viewDays, cells: viewCells, goal: goal, seed: seed, lc: lc,
    shape: shape, todayIdx: todayIdx, dayIdxs: dayIdxs,
    weekUsageCost: weekUsageCost, weekItemCount: weekItemCount, totalCells: shape.meals,
    empty: false, availCount: avail.length,
    budgetTarget: targetBudget, budgetOptimized: budgetOptimized, budgetMinUpfront: budgetMinUpfront
  };
}

function summarizePlan(plan) {
  var keys = ['kcal', 'protein', 'carbs', 'fat', 'fiber', 'vitD', 'iron', 'sodium', 'cost'];
  var sum = {}, dayTotals = [];
  keys.forEach(function (k) { sum[k] = 0; });
  plan.days.forEach(function (day) {
    var dt = {};
    keys.forEach(function (k) { dt[k] = 0; });
    day.forEach(function (cell) {
      keys.forEach(function (k) { dt[k] += cell.recipe[k] || 0; sum[k] += cell.recipe[k] || 0; });
    });
    dayTotals.push(dt);
  });
  var nDays = plan.days.length || 1;
  var avg = {};
  keys.forEach(function (k) { avg[k] = sum[k] / nDays; });
  return { sum: sum, avg: avg, dayTotals: dayTotals };
}

// ---- 한 번의 계산 요청 처리 ----
function compute(settings) {
  S = {
    budget: settings.budget,
    days: settings.days,
    mpd: settings.mpd,
    lunchCount: settings.lunchCount,
    goal: settings.goal,
    seed: settings.seed,
    buyContainers: !!settings.buyContainers,
    excl: settings.excl || {},
    checked: settings.checked || {},
    extras: settings.extras || [],
    todayIdx: settings.todayIdx
  };
  var plan = buildPlan();
  var summary = summarizePlan(plan);
  var cart = calcCart(plan);

  // 셀 → 직렬화 가능한 형태 (레시피 객체는 recipeId 로 바꿔 전달)
  plan.cells.forEach(function (c, i) { c.__i = i; });
  var cellsOut = plan.cells.map(function (c) {
    return {
      id: c.id, dayIndex: c.dayIndex, slotKey: c.slotKey, slotLabel: c.slotLabel,
      recipeId: c.recipe.id, title: c.title,
      isLunch: !!c.isLunch, isPrep: !!c.isPrep, isLeftover: !!c.isLeftover,
      prepLabel: c.prepLabel || '', hasLiquid: !!c.hasLiquid,
      steps: c.steps, yt: c.yt
    };
  });
  var daysOut = plan.days.map(function (day) {
    return day.map(function (c) { return c.__i; });
  });

  var cartOut = {
    keys: cart.keys, ingCount: cart.ingCount, extraAdded: cart.extraAdded,
    selected: cart.selected, plans: cart.plans, best: cart.best,
    splitListC: cart.splitListC, splitListN: cart.splitListN,
    saveVsSingle: cart.saveVsSingle, packs: cart.packs, needMap: cart.needMap
  };

  return {
    empty: !!plan.empty, availCount: plan.availCount, goal: plan.goal, seed: plan.seed, lc: plan.lc,
    todayIdx: plan.todayIdx, dayIdxs: plan.dayIdxs,
    weekUsageCost: plan.weekUsageCost, weekItemCount: plan.weekItemCount, totalCells: plan.totalCells,
    budgetTarget: plan.budgetTarget, budgetOptimized: !!plan.budgetOptimized,
    budgetMinUpfront: plan.budgetMinUpfront == null ? null : plan.budgetMinUpfront,
    cells: cellsOut, days: daysOut, summary: summary, cart: cartOut
  };
}

// ---- 메시지 처리 ----
function handleMessage(msg) {
  if (!msg || !msg.type) return null;
  if (msg.type === 'init') {
    applyData(msg.skus, msg.recipesCore);
    return { type: 'ready', recipes: W_RECIPES.length, items: Object.keys(W_ITEMS).length };
  }
  if (msg.type === 'compute') {
    try {
      if (!W_DATA) throw new Error('데이터가 아직 준비되지 않았어요');
      return { type: 'result', seq: msg.seq, sig: msg.sig, result: compute(msg.settings) };
    } catch (err) {
      return { type: 'result', seq: msg.seq, sig: msg.sig, error: String((err && err.message) || err) };
    }
  }
  return null;
}

if (typeof self !== 'undefined' && typeof self.postMessage === 'function') {
  self.onmessage = function (ev) {
    var out = handleMessage(ev && ev.data);
    if (out) self.postMessage(out);
  };
}

// 검증 스크립트(scripts/verify_v280.py · quickjs)에서 직접 부를 수 있도록 노출
if (typeof self !== 'undefined') {
  self.__mealWorker = { handleMessage: handleMessage, compute: compute, applyData: applyData };
}
