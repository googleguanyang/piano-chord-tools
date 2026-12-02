/* chord-core.js — 音名 / MIDI → 和弦识别 → 调内/离调功能分析 → 进行匹配 → 声部连接
 *
 * 识别模型：
 *   1. 每个输入音都可能是根音，逐个试
 *   2. 用和弦模板做骨架匹配，允许合理省略（五音 / 三音 / 13和弦的5+11）
 *   3. 模板之外多出来的音必须是合法张力音（♭9 9 ♯9 11 ♯11 ♭13 13），
 *      以括号附加到和弦名上，而不是直接判失败
 *   4. 支持 Slash / 上层结构（如 F/G、Dm7/G）：低音固定，上方声部构成清晰和弦
 *   5. 同根音冗余拆分去重，把候选位留给更有价值的转位或上层结构解读
 *   6. 调性分析校验构成音，精准区分：调内自然和弦 / 副属和弦 / 同主调借用 / 调外色彩
 */
(function (global) {
  'use strict';

  var ACC = { '#': 1, '♯': 1, 'b': -1, '♭': -1, '': 0, '♮': 0 };
  var BASE = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };
  var SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  var FLAT  = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];

  // 默认角色名（根音相对半音 → 音程名）
  var DEFAULT_ROLE = {
    0: 'R', 1: '♭9', 2: '9', 3: '♭3', 4: '3', 5: '11',
    6: '♭5', 7: '5', 8: '♯5', 9: '13', 10: '♭7', 11: '7'
  };

  // 允许作为「附加张力」出现在模板之外的音
  var EXTRA_LABEL = { 1: '♭9', 2: '9', 3: '♯9', 5: '11', 6: '♯11', 8: '♭13', 9: '13' };

  // 模板顺序 = 常见度，越靠前越优先
  // iv 用真实音程（9 度 = 14 半音，11 度 = 17，13 度 = 21），这样角色和构成音的顺序都是 R 3 5 7 9 …
  // opt: 允许额外省略的半音（默认允许省略纯五 7）
  var TEMPLATES = [
    { s: '',        zh: '大三和弦',   iv: [0, 4, 7] },
    { s: 'm',       zh: '小三和弦',   iv: [0, 3, 7] },
    { s: 'dim',     zh: '减三和弦',   iv: [0, 3, 6] },
    { s: 'aug',     zh: '增三和弦',   iv: [0, 4, 8] },
    { s: 'sus4',    zh: '挂四和弦',   iv: [0, 5, 7],           roles: ['R', '4', '5'] },
    { s: 'sus2',    zh: '挂二和弦',   iv: [0, 2, 7],           roles: ['R', '2', '5'] },
    { s: '5',       zh: '强力和弦',   iv: [0, 7],              roles: ['R', '5'] },

    { s: '6',       zh: '大六和弦',   iv: [0, 4, 7, 9],        roles: ['R', '3', '5', '6'] },
    { s: 'm6',      zh: '小六和弦',   iv: [0, 3, 7, 9],        roles: ['R', '♭3', '5', '6'] },
    { s: 'maj7',    zh: '大七和弦',   iv: [0, 4, 7, 11] },
    { s: '7',       zh: '属七和弦',   iv: [0, 4, 7, 10] },
    { s: 'm7',      zh: '小七和弦',   iv: [0, 3, 7, 10] },
    { s: 'm7b5',    zh: '半减七和弦', iv: [0, 3, 6, 10],       roles: ['R', '♭3', '♭5', '♭7'] },
    { s: 'dim7',    zh: '减七和弦',   iv: [0, 3, 6, 9],        roles: ['R', '♭3', '♭5', '𝄫7'] },
    { s: 'mMaj7',   zh: '小大七和弦', iv: [0, 3, 7, 11] },
    { s: '7sus4',   zh: '属七挂四',   iv: [0, 5, 7, 10],       roles: ['R', '4', '5', '♭7'] },
    { s: 'maj7sus4',zh: '大七挂四',   iv: [0, 5, 7, 11],       roles: ['R', '4', '5', '7'] },

    { s: 'add9',    zh: '加九和弦',   iv: [0, 4, 7, 14],       roles: ['R', '3', '5', '9'] },
    { s: 'madd9',   zh: '小加九和弦', iv: [0, 3, 7, 14],       roles: ['R', '♭3', '5', '9'] },
    { s: 'add11',   zh: '加十一和弦', iv: [0, 4, 7, 17],       roles: ['R', '3', '5', '11'] },
    { s: 'madd11',  zh: '小加十一',   iv: [0, 3, 7, 17],       roles: ['R', '♭3', '5', '11'] },

    { s: '6/9',     zh: '六九和弦',   iv: [0, 4, 7, 9, 14],    roles: ['R', '3', '5', '6', '9'] },
    { s: 'm6/9',    zh: '小六九和弦', iv: [0, 3, 7, 9, 14],    roles: ['R', '♭3', '5', '6', '9'] },
    { s: '9',       zh: '属九和弦',   iv: [0, 4, 7, 10, 14],   roles: ['R', '3', '5', '♭7', '9'] },
    { s: 'maj9',    zh: '大九和弦',   iv: [0, 4, 7, 11, 14],   roles: ['R', '3', '5', '7', '9'] },
    { s: 'm9',      zh: '小九和弦',   iv: [0, 3, 7, 10, 14],   roles: ['R', '♭3', '5', '♭7', '9'] },
    { s: 'm9b5',    zh: '半减九和弦', iv: [0, 3, 6, 10, 14],   roles: ['R', '♭3', '♭5', '♭7', '9'] },
    { s: 'mMaj9',   zh: '小大九和弦', iv: [0, 3, 7, 11, 14],   roles: ['R', '♭3', '5', '7', '9'] },
    { s: '9sus4',   zh: '九挂四',     iv: [0, 5, 7, 10, 14],   roles: ['R', '4', '5', '♭7', '9'] },

    { s: '7b5',     zh: '属七降五',   iv: [0, 4, 6, 10],       roles: ['R', '3', '♭5', '♭7'] },
    { s: '7#5',     zh: '属七升五',   iv: [0, 4, 8, 10],       roles: ['R', '3', '♯5', '♭7'] },
    { s: 'maj7#5',  zh: '大七升五',   iv: [0, 4, 8, 11],       roles: ['R', '3', '♯5', '7'] },
    { s: 'maj7#11', zh: '大七升十一', iv: [0, 4, 7, 11, 18],   roles: ['R', '3', '5', '7', '♯11'] },
    { s: '7b13',    zh: '属七降十三', iv: [0, 4, 7, 10, 20],   roles: ['R', '3', '5', '♭7', '♭13'] },
    { s: '7#11',    zh: '属七升十一', iv: [0, 4, 7, 10, 18],   roles: ['R', '3', '5', '♭7', '♯11'] },
    { s: '7b9',     zh: '属七降九',   iv: [0, 4, 7, 10, 13],   roles: ['R', '3', '5', '♭7', '♭9'] },
    { s: '7#9',     zh: '属七升九',   iv: [0, 4, 7, 10, 15],   roles: ['R', '3', '5', '♭7', '♯9'] },
    { s: '7b9b13',  zh: '变化属七',   iv: [0, 4, 10, 13, 20],  roles: ['R', '3', '♭7', '♭9', '♭13'] },
    { s: '7#9b13',  zh: '变化属七',   iv: [0, 4, 10, 15, 20],  roles: ['R', '3', '♭7', '♯9', '♭13'] },

    { s: '11',      zh: '属十一和弦', iv: [0, 4, 7, 10, 14, 17], roles: ['R', '3', '5', '♭7', '9', '11'], opt: [4, 7] },
    { s: 'm11',     zh: '小十一和弦', iv: [0, 3, 7, 10, 14, 17], roles: ['R', '♭3', '5', '♭7', '9', '11'], opt: [7, 2] },
    { s: 'maj11',   zh: '大十一和弦', iv: [0, 4, 7, 11, 14, 17], roles: ['R', '3', '5', '7', '9', '11'], opt: [7] },

    { s: '13',      zh: '属十三和弦', iv: [0, 4, 7, 10, 14, 17, 21], roles: ['R', '3', '5', '♭7', '9', '11', '13'], opt: [7, 5, 2] },
    { s: 'm13',     zh: '小十三和弦', iv: [0, 3, 7, 10, 14, 17, 21], roles: ['R', '♭3', '5', '♭7', '9', '11', '13'], opt: [7, 5, 2] },
    { s: 'maj13',   zh: '大十三和弦', iv: [0, 4, 7, 11, 14, 17, 21], roles: ['R', '3', '5', '7', '9', '11', '13'], opt: [7, 5, 2] },
    { s: '13b9',    zh: '十三降九',   iv: [0, 4, 7, 10, 13, 17, 21], roles: ['R', '3', '5', '♭7', '♭9', '11', '13'], opt: [7, 5] }
  ];

  // 快速查询模板
  var TPL_BY_SUFFIX = {};
  TEMPLATES.forEach(function (t) { TPL_BY_SUFFIX[t.s] = t; });

  var SCALES = {
    major: {
      zh: '自然大调',
      iv: [0, 2, 4, 5, 7, 9, 11],
      func: { 1: 'T', 2: 'S', 3: 'T', 4: 'S', 5: 'D', 6: 'T', 7: 'D' },
      next: { 1: [4, 5, 6, 2, 3], 2: [5, 7], 3: [6, 4], 4: [5, 1, 2], 5: [1, 6], 6: [2, 4, 5], 7: [1] }
    },
    minor: {
      zh: '自然小调',
      iv: [0, 2, 3, 5, 7, 8, 10],
      func: { 1: 'T', 2: 'S', 3: 'T', 4: 'S', 5: 'D', 6: 'T', 7: 'D' },
      next: { 1: [4, 5, 7, 6, 3], 2: [5], 3: [6, 4], 4: [5, 1, 7], 5: [1, 6], 6: [7, 3, 4, 5], 7: [1, 3] }
    }
  };

  var PROGRESSIONS = [
    { name: 'I–V–vi–IV（卡农简化/流行万能）', degs: [1, 5, 6, 4] },
    { name: 'I–vi–IV–V（50s 经典进行）',     degs: [1, 6, 4, 5] },
    { name: 'IV–V–iii–vi（日系王道）',       degs: [4, 5, 3, 6], only: 'major' },
    { name: 'ii–V–I（爵士/流行核心终止）',   degs: [2, 5, 1] },
    { name: 'vi–IV–I–V（史诗/抒情进行）',    degs: [6, 4, 1, 5] },
    { name: 'I–IV–V',                        degs: [1, 4, 5] },
    { name: 'I–V–IV',                        degs: [1, 5, 4] },
    { name: '卡农进行',                       degs: [1, 5, 6, 3, 4, 1, 4, 5] },
    { name: '下行低音线',                     degs: [1, 5, 6, 4, 3, 2, 5] },
    { name: '小调 i–VI–III–VII',             degs: [1, 6, 3, 7], only: 'minor' },
    { name: '小调 i–VII–VI–V（安达卢西亚）', degs: [1, 7, 6, 5], only: 'minor' },
    { name: '小调 i–iv–V',                   degs: [1, 4, 5], only: 'minor' },
    { name: '十二小节布鲁斯',                 degs: [1, 1, 1, 1, 4, 4, 1, 1, 5, 4, 1, 5] }
  ];

  var FUNC_ZH = { T: '主功能', S: '下属功能', D: '属功能' };
  var FUNC_DESC = {
    T: '稳定、像"家"，一段进行回落到这里就有结束感',
    S: '离开主和弦，制造"往前推"的张力，常接属和弦',
    D: '最不稳定，急着解决回主和弦（V→I 的核心动力）'
  };

  var ROMANS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII'];

  var RN = {
    '': [1, ''], 'm': [0, ''], 'dim': [0, '°'], 'aug': [1, '+'],
    'sus2': [1, 'sus2'], 'sus4': [1, 'sus4'], '5': [1, '5'],
    'maj7': [1, 'maj7'], '7': [1, '7'], 'm7': [0, '7'],
    'm7b5': [0, 'ø7'], 'dim7': [0, '°7'], 'mMaj7': [0, 'maj7'],
    '7sus4': [1, '7sus4'], 'maj7sus4': [1, 'maj7sus4'],
    '6': [1, '6'], 'm6': [0, '6'], 'add9': [1, 'add9'], 'madd9': [0, 'add9'],
    'add11': [1, 'add11'], 'madd11': [0, 'add11'],
    '6/9': [1, '6/9'], 'm6/9': [0, '6/9'],
    '9': [1, '9'], 'maj9': [1, 'maj9'], 'm9': [0, '9'], 'm9b5': [0, 'ø9'], 'mMaj9': [0, 'maj9'],
    '9sus4': [1, '9sus4'], '7b9': [1, '7♭9'], '7#9': [1, '7♯9'],
    '7b9b13': [1, '7alt'], '7#9b13': [1, '7alt'],
    '7b5': [1, '7♭5'], '7#5': [1, '7♯5'], 'maj7#5': [1, 'maj7♯5'], 'maj7#11': [1, 'maj7♯11'],
    '7b13': [1, '7♭13'], '7#11': [1, '7♯11'],
    '11': [1, '11'], 'm11': [0, '11'], 'maj11': [1, 'maj11'],
    '13': [1, '13'], 'm13': [0, '13'], 'maj13': [1, 'maj13'], '13b9': [1, '13♭9']
  };

  // 属和弦家族后缀（用于副属和弦与和声小调大属识别）
  var DOM_QUALITIES = {
    '': 1, '7': 1, '9': 1, '11': 1, '13': 1, '7sus4': 1, '9sus4': 1,
    '7b9': 1, '7#9': 1, '7b5': 1, '7#5': 1, '7b13': 1, '7#11': 1,
    '13b9': 1, '7b9b13': 1, '7#9b13': 1
  };
  var MINOR_QUALITIES = {
    'm': 1, 'm7': 1, 'm6': 1, 'm9': 1, 'm11': 1, 'm13': 1, 'madd9': 1, 'madd11': 1, 'm6/9': 1, 'mMaj7': 1, 'mMaj9': 1
  };
  var MAJOR_QUALITIES = {
    '': 1, 'maj7': 1, '6': 1, 'add9': 1, 'add11': 1, '6/9': 1, 'maj9': 1, 'maj11': 1, 'maj13': 1, 'maj7#11': 1
  };

  function pcsOf(ivs) {
    var out = [], seen = {};
    for (var i = 0; i < ivs.length; i++) {
      var v = ((ivs[i] % 12) + 12) % 12;
      if (!seen[v]) { seen[v] = 1; out.push(v); }
    }
    return out.sort(function (a, b) { return a - b; });
  }

  function spellTable(tonicPc, mode) {
    var root = mode === 'minor' ? (tonicPc + 3) % 12 : tonicPc;
    // F(5), Bb(10), Eb(3), Ab(8), Db(1), Gb(6) 用降号表
    var flatKeys = { 5: 1, 10: 1, 3: 1, 8: 1, 1: 1, 6: 1 };
    return flatKeys[root] ? FLAT : SHARP;
  }

  // ---------- 音名 / MIDI ----------

  var RE_TOKEN = /^([A-Ga-g])([#b♯♭]?)(-?\d+)?$/;

  function mkNote(letter, acc, oct) {
    var pc = ((BASE[letter.toLowerCase()] + ((acc in ACC) ? ACC[acc] : 0)) % 12 + 12) % 12;
    return {
      pc: pc,
      spell: letter.toUpperCase() + (acc || '').replace('♯', '#').replace('♭', 'b'),
      oct: (oct === undefined || oct === null || oct === '') ? null : parseInt(oct, 10)
    };
  }

  function parseNotes(text) {
    text = String(text || '').trim();
    if (!text) return [];
    var tokens = text.split(/[\s,;/|、，＋+]+/).filter(Boolean);
    var notes = [];
    if (tokens.length && tokens.every(function (t) { return RE_TOKEN.test(t); })) {
      tokens.forEach(function (t) {
        var m = t.match(RE_TOKEN);
        notes.push(mkNote(m[1], m[2], m[3]));
      });
      return notes;
    }
    var re = /([A-G])([#b♯♭]?)(-?\d+)?/g, m;
    while ((m = re.exec(text)) !== null) notes.push(mkNote(m[1], m[2], m[3]));
    return notes;
  }

  function midiToNote(n, table) {
    n = Math.round(n);
    var pc = ((n % 12) + 12) % 12;
    var oct = Math.floor(n / 12) - 1;
    var spell = (table || SHARP)[pc];
    return { pc: pc, spell: spell, oct: oct, name: spell + oct, midi: n };
  }

  function noteToMidi(name) {
    var m = String(name).trim().match(RE_TOKEN);
    if (!m) return null;
    var n = mkNote(m[1], m[2], m[3]);
    if (n.oct === null) return null;
    return (n.oct + 1) * 12 + n.pc;
  }

  function noteToFreq(n) { return 440 * Math.pow(2, (n - 69) / 12); }

  function missingLabel(x) {
    if (x === 7) return '5';
    if (x === 4 || x === 3) return '3';
    if (x === 5) return '11';
    if (x === 2) return '9';
    return String(x);
  }

  // ---------- 和弦识别 ----------

  function identifyPcs(notes, table) {
    notes = notes || [];
    var spTbl = table || SHARP;
    if (!notes.length) return { notes: [], results: [], bassPc: 0, bassName: '' };

    var bassPc = notes[0].pc;
    var spell = {};
    notes.forEach(function (n) {
      if (!(n.pc in spell)) spell[n.pc] = table ? spTbl[n.pc] : n.spell;
    });

    var uniq = [];
    notes.forEach(function (n) { if (uniq.indexOf(n.pc) < 0) uniq.push(n.pc); });

    var found = [];

    // 1. 常规根音遍历（原位 + 精确转位）
    uniq.forEach(function (rootPc) {
      var rels = uniq.map(function (p) { return (p - rootPc + 12) % 12; })
                     .sort(function (a, b) { return a - b; });
      var relSet = {};
      rels.forEach(function (r) { relSet[r] = 1; });

      TEMPLATES.forEach(function (tpl, ti) {
        var tplIvs = pcsOf(tpl.iv);
        var tplSet = {};
        tplIvs.forEach(function (x) { tplSet[x] = 1; });

        var missing = tplIvs.filter(function (x) { return !relSet[x]; });
        var extra = rels.filter(function (x) { return !tplSet[x]; });

        var isRootPosition = (rootPc === bassPc);
        if (!isRootPosition) {
          // 转位解读：允许精确匹配，或七/九和弦仅省略纯五音
          if (extra.length) return;
          if (missing.length > 1) return;
          if (missing.length === 1 && (missing[0] !== 7 || tplIvs.length < 4)) return;
        } else {
          // 原位：允许省略模板声明的可省音（如 13 和弦的 5/11/9），或单省略 5/3
          if (tpl.opt && tpl.opt.length) {
            if (missing.length > tpl.opt.length) return;
            for (var mi = 0; mi < missing.length; mi++) {
              if (tpl.opt.indexOf(missing[mi]) < 0) return;
            }
          } else {
            if (missing.length > 1) return;
            if (missing.length === 1) {
              var missPc = missing[0];
              var allowMiss3 = (missPc === 3 && !tplSet[4]); // 仅真正的小三度可省略，7#9 的 ♯9 不可省略
              if (missPc !== 7 && missPc !== 4 && !allowMiss3) return;
            }
          }
          if (extra.length > 2) return;
          for (var k = 0; k < extra.length; k++) {
            if (!(extra[k] in EXTRA_LABEL)) return;
            // ♯9(半音3) 只有在大三度(4)存在时才合理，避免和小三度混淆
            if (extra[k] === 3 && !tplSet[4]) return;
          }
        }

        // 打分：完整匹配 > 合理省略 > 附加张力；冷门模板轻罚
        var score = 100;
        if (tpl.opt && tpl.opt.length) {
          // 11/13 和弦在钢琴上省略 5/11 是常规操作，惩罚轻一些
          score -= missing.length * 6;
        } else {
          score -= missing.length * 14;
        }
        score -= extra.length * 12;
        score -= ti * 0.12;
        if (missing.length === 0 && extra.length === 0) score += 12;
        if (isRootPosition) score += 18;
        if (tplIvs.length <= 2 && uniq.length > 2) score -= 12;

        var rolesByRel = {};
        for (var ri = 0; ri < tpl.iv.length; ri++) {
          var rpc = ((tpl.iv[ri] % 12) + 12) % 12;
          rolesByRel[rpc] = tpl.roles ? tpl.roles[ri] : DEFAULT_ROLE[rpc];
        }

        found.push({
          rootPc: rootPc,
          tpl: tpl,
          tplIvs: tplIvs,
          tplSet: tplSet,
          rolesByRel: rolesByRel,
          missing: missing,
          extra: extra,
          isUpperSlash: false,
          score: score,
          order: ti
        });
      });
    });

    // 2. Slash / 上层结构识别（如 F/G, Dm7/G, D/C）：低音独立，上方声部精确构成常见三/七和弦
    if (uniq.length >= 4) {
      var upperPcs = uniq.filter(function (p) { return p !== bassPc; });
      var SLASH_TPLS = TEMPLATES.slice(0, 15); // 仅限三和弦与常见七/六和弦，避免垃圾解
      upperPcs.forEach(function (rootPc) {
        var rels = upperPcs.map(function (p) { return (p - rootPc + 12) % 12; })
                           .sort(function (a, b) { return a - b; });
        var relSet = {};
        rels.forEach(function (r) { relSet[r] = 1; });

        SLASH_TPLS.forEach(function (tpl, ti) {
          var tplIvs = pcsOf(tpl.iv);
          if (tplIvs.length < 3 || tplIvs.length !== upperPcs.length) return;
          var tplSet = {};
          tplIvs.forEach(function (x) { tplSet[x] = 1; });
          for (var j = 0; j < tplIvs.length; j++) if (!relSet[tplIvs[j]]) return;

          var rolesByRel = {};
          for (var ri = 0; ri < tpl.iv.length; ri++) {
            var rpc = ((tpl.iv[ri] % 12) + 12) % 12;
            rolesByRel[rpc] = tpl.roles ? tpl.roles[ri] : DEFAULT_ROLE[rpc];
          }
          // 低音作为外置低音角色
          var bassRel = (bassPc - rootPc + 12) % 12;
          rolesByRel[bassRel] = '低音';

          found.push({
            rootPc: rootPc,
            tpl: tpl,
            tplIvs: tplIvs,
            tplSet: tplSet,
            rolesByRel: rolesByRel,
            missing: [],
            extra: [],
            isUpperSlash: true,
            score: 106 - ti * 0.15,
            order: 100 + ti
          });
        });
      });
    }

    // 排序：分数高优先
    found.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.order - b.order;
    });

    var seen = {}, results = [];
    // 同根音去重：
    // 1. 已有完整匹配（无缺音无多余音）的根音，不再展示该根音的缺音/多余音冗余变体
    // 2. 已有更少 extra 的解读时，过滤掉同根音拆碎的冗余项
    var exactRoot = {};
    var bestRootExtra = {};

    found.forEach(function (f) {
      var rootKey = f.rootPc + ':' + (f.rootPc === bassPc ? 'R' : 'S');
      if (exactRoot[rootKey] && (f.missing.length > 0 || f.extra.length > 0)) {
        return;
      }
      if (f.extra.length > 0 && (rootKey in bestRootExtra) && f.extra.length >= bestRootExtra[rootKey]) {
        return;
      }

      var rootName = spell[f.rootPc] || spTbl[f.rootPc];
      var name = rootName + f.tpl.s;

      if (f.extra.length) {
        var lbl = f.extra.slice().sort(function (a, b) { return a - b; })
                              .map(function (x) { return EXTRA_LABEL[x]; });
        name += '(' + lbl.join(' ') + ')';
      }
      if (f.missing.length) {
        name += '(no' + f.missing.map(missingLabel).join(',') + ')';
      }
      if (f.rootPc !== bassPc) name += '/' + (spell[bassPc] || spTbl[bassPc]);

      if (seen[name]) return;
      seen[name] = 1;
      if (f.missing.length === 0 && f.extra.length === 0) exactRoot[rootKey] = 1;
      if (!(rootKey in bestRootExtra) || f.extra.length < bestRootExtra[rootKey]) {
        bestRootExtra[rootKey] = f.extra.length;
      }

      var roles = notes.map(function (n) {
        var rel = (n.pc - f.rootPc + 12) % 12;
        var inTpl = !!f.tplSet[rel];
        var label;
        if (f.isUpperSlash && n.pc === bassPc && !inTpl) {
          label = 'Bass';
        } else {
          label = inTpl ? f.rolesByRel[rel] : (EXTRA_LABEL[rel] || DEFAULT_ROLE[rel]);
        }
        return {
          name: table ? (spTbl[n.pc] + (n.oct !== null && n.oct !== undefined ? n.oct : '')) : (n.name || n.spell),
          pc: n.pc,
          rel: rel,
          label: label,
          isExtra: !inTpl && !(f.isUpperSlash && n.pc === bassPc),
          isRoot: rel === 0,
          isBass: n.pc === bassPc
        };
      });

      results.push({
        name: name,
        rootPc: f.rootPc,
        rootName: rootName,
        quality: f.tpl.s,
        qualityZh: f.tpl.zh,
        slash: f.rootPc !== bassPc,
        isUpperSlash: !!f.isUpperSlash,
        bassPc: bassPc,
        bassName: spell[bassPc] || spTbl[bassPc],
        extra: f.extra.map(function (x) { return EXTRA_LABEL[x]; }),
        missing: f.missing.map(missingLabel),
        roles: roles,
        _score: f.score,
        confidence: 0,
        tones: f.tpl.iv.map(function (iv) {
          return spell[(f.rootPc + iv) % 12] || spTbl[(f.rootPc + iv) % 12];
        })
      });
    });

    var maxScore = 0;
    results.forEach(function (r) { if (r._score > maxScore) maxScore = r._score; });
    if (maxScore > 0) {
      results.forEach(function (r) {
        r.confidence = Math.max(5, Math.round(r._score / maxScore * 100));
        delete r._score;
      });
    }

    return {
      notes: notes,
      results: results,
      bassPc: bassPc,
      bassName: spell[bassPc] || spTbl[bassPc],
      pitchCount: uniq.length
    };
  }

  function identify(text, table) {
    var notes = parseNotes(text);
    var r = identifyPcs(notes, table);
    r.input = text;
    return r;
  }

  // ---------- 调内 / 离调分析 ----------

  function degreeOf(rootPc, tonicPc, mode) {
    var iv = (SCALES[mode] || SCALES.major).iv;
    for (var i = 0; i < iv.length; i++) if ((tonicPc + iv[i]) % 12 === rootPc) return i + 1;
    return 0;
  }

  function romanOf(quality, degree) {
    var dec = RN[quality] || [1, ''];
    var base = ROMANS[degree - 1];
    return (dec[0] ? base : base.toLowerCase()) + dec[1];
  }

  function diatonicTriadQuality(mode, deg) {
    var iv = SCALES[mode].iv;
    var pick = function (k) {
      var idx = deg - 1 + k;
      return iv[idx % 7] + 12 * Math.floor(idx / 7);
    };
    var rel = [(pick(2) - pick(0) + 12) % 12, (pick(4) - pick(0) + 12) % 12].join(',');
    if (rel === '3,7') return 'm';
    if (rel === '3,6') return 'dim';
    if (rel === '4,8') return 'aug';
    return '';
  }

  function diatonicSeventhQuality(mode, deg) {
    var iv = SCALES[mode].iv;
    var pick = function (k) {
      var idx = deg - 1 + k;
      return iv[idx % 7] + 12 * Math.floor(idx / 7);
    };
    var rel = [0, 2, 4, 6].map(function (k) { return (pick(k) - pick(0) + 12) % 12; })
                          .sort(function (a, b) { return a - b; }).join(',');
    var map = {
      '0,4,7,11': 'maj7', '0,4,7,10': '7', '0,3,7,10': 'm7',
      '0,3,6,10': 'm7b5', '0,3,6,9': 'dim7', '0,3,7,11': 'mMaj7'
    };
    return map[rel] || '';
  }

  function diatonicTriadName(tonicPc, mode, deg) {
    mode = SCALES[mode] ? mode : 'major';
    var rootPc = (tonicPc + SCALES[mode].iv[deg - 1]) % 12;
    return spellTable(tonicPc, mode)[rootPc] + diatonicTriadQuality(mode, deg);
  }

  function diatonicSeventhName(tonicPc, mode, deg) {
    mode = SCALES[mode] ? mode : 'major';
    var rootPc = (tonicPc + SCALES[mode].iv[deg - 1]) % 12;
    return spellTable(tonicPc, mode)[rootPc] + diatonicSeventhQuality(mode, deg);
  }

  function makeNextItem(tonicPc, mode, d) {
    var q = diatonicTriadQuality(mode, d);
    var q7 = diatonicSeventhQuality(mode, d);
    var rootPc = (tonicPc + SCALES[mode].iv[d - 1]) % 12;
    var tbl = spellTable(tonicPc, mode);
    return {
      degree: d,
      rootPc: rootPc,
      quality: q,
      seventhQuality: q7,
      roman: romanOf(q, d),
      roman7: romanOf(q7, d),
      chord: tbl[rootPc] + q,
      seventh: tbl[rootPc] + q7
    };
  }

  function scalePcSet(tonicPc, mode) {
    var set = {};
    SCALES[mode].iv.forEach(function (x) { set[(tonicPc + x) % 12] = 1; });
    return set;
  }

  function analyzeKey(rootPc, quality, tonicPc, mode) {
    mode = SCALES[mode] ? mode : 'major';
    var deg = degreeOf(rootPc, tonicPc, mode);
    var tbl = spellTable(tonicPc, mode);
    var scaleSet = scalePcSet(tonicPc, mode);
    var tpl = TPL_BY_SUFFIX[quality] || TEMPLATES[0];

    // 检查构成音是否全部落在本调自然音阶内
    var outNotes = [];
    pcsOf(tpl.iv).forEach(function (iv) {
      var pc = (rootPc + iv) % 12;
      if (!scaleSet[pc]) outNotes.push(tbl[pc]);
    });

    var isStrictlyDiatonic = (deg > 0 && outNotes.length === 0);
    var res = {
      inKey: isStrictlyDiatonic,
      rootInKey: deg > 0,
      kind: isStrictlyDiatonic ? 'diatonic' : 'chromatic',
      kindZh: isStrictlyDiatonic ? '调内自然' : '调外和弦',
      degree: deg,
      tonicPc: tonicPc,
      mode: mode,
      modeZh: SCALES[mode].zh,
      tonicName: tbl[tonicPc],
      roman: null,
      func: null,
      funcZh: null,
      funcDesc: null,
      outNotes: outNotes,
      next: []
    };

    var relSemi = (rootPc - tonicPc + 12) % 12;

    // 1. 严格调内自然和弦
    if (isStrictlyDiatonic) {
      res.roman = romanOf(quality, deg);
      var f = SCALES[mode].func[deg];
      res.func = f;
      res.funcZh = FUNC_ZH[f];
      res.funcDesc = FUNC_DESC[f];
      res.next = (SCALES[mode].next[deg] || []).map(function (d) {
        return makeNextItem(tonicPc, mode, d);
      });
      return res;
    }

    // 2. 小调和声大属 V / V7（极高频，实战必用）
    if (mode === 'minor' && deg === 5 && DOM_QUALITIES[quality]) {
      res.kind = 'harmonic';
      res.kindZh = '和声小调属和弦';
      res.roman = romanOf(quality, 5);
      res.func = 'D';
      res.funcZh = '属功能（导音回归）';
      res.funcDesc = '升高第 7 音制造强烈导音倾向，是小调里最具解决感的属和弦';
      res.next = [1, 6].map(function (d) { return makeNextItem(tonicPc, mode, d); });
      return res;
    }

    // 3. 副属和弦（Secondary Dominant: V/x，向下纯五度解决到调内某级）
    if (DOM_QUALITIES[quality]) {
      var targetPc = (rootPc + 5) % 12;
      var targetDeg = degreeOf(targetPc, tonicPc, mode);
      if (targetDeg > 0 && targetDeg !== 1 && !(mode === 'major' && targetDeg === 7) && !(mode === 'minor' && targetDeg === 2)) {
        var targetQ = diatonicTriadQuality(mode, targetDeg);
        var targetRoman = romanOf(targetQ, targetDeg);
        res.kind = 'secondary';
        res.kindZh = '副属和弦';
        res.roman = 'V' + (quality === '' ? '' : quality) + '/' + targetRoman;
        res.func = 'D';
        res.funcZh = '临时属功能';
        res.funcDesc = '把 ' + tbl[targetPc] + targetQ + '（' + targetRoman + ' 级）临时当成主和弦，制造强烈的推进与离调色彩';
        res.next = [makeNextItem(tonicPc, mode, targetDeg)];
        if (targetDeg !== 1) res.next.push(makeNextItem(tonicPc, mode, 1));
        return res;
      }
    }

    // 4. 大调里的同主小调借用（Modal Interchange）
    if (mode === 'major') {
      if (deg === 4 && MINOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.roman = romanOf(quality, 4);
        res.func = 'S';
        res.funcZh = '柔和下属（借用）';
        res.funcDesc = '从同主小调借来的小下属和弦（如 IV→iv→I），带柔和忧郁的收束感';
        res.next = [1, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 8 && MAJOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.roman = '♭VI' + (quality === '' ? '' : quality);
        res.func = 'S';
        res.funcZh = '戏剧色彩（借用）';
        res.funcDesc = '同主小调借用的 ♭VI，常见于 ♭VI–♭VII–I 史诗进行或接属和弦 V';
        res.next = [5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 10 && MAJOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.roman = '♭VII' + (quality === '' ? '' : quality);
        res.func = 'S';
        res.funcZh = '摇滚/流行借用';
        res.funcDesc = '同主小调借用的 ♭VII（如 ♭VII→I 或 IV→♭VII→I），开阔有力量感';
        res.next = [1, 4, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 3 && MAJOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.roman = '♭III' + (quality === '' ? '' : quality);
        res.func = 'T';
        res.funcZh = '调式交替（借用）';
        res.funcDesc = '同主小调借用的 ♭III，可制造摇滚/电影配乐式的突然明亮转折';
        res.next = [4, 5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (deg === 2 && (quality === 'm7b5' || quality === 'm9b5' || quality === 'dim')) {
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.roman = romanOf(quality, 2);
        res.func = 'S';
        res.funcZh = '半减下属（借用）';
        res.funcDesc = '借用同主小调的 iiø7，接 V7→I 会让爵士/流行终止更深沉';
        res.next = [5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
    }

    // 5. 小调里的多利亚大下属 IV 或皮卡第三度 I
    if (mode === 'minor') {
      if (deg === 4 && MAJOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '多利亚色彩';
        res.roman = romanOf(quality, 4);
        res.func = 'S';
        res.funcZh = '明亮下属（多利亚）';
        res.funcDesc = '升高第 6 音带来的多利亚大下属（i→IV），常见于 Funk / 民谣 / 流行';
        res.next = [1, 7, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (deg === 1 && MAJOR_QUALITIES[quality]) {
        res.kind = 'borrowed';
        res.kindZh = '大调借用';
        res.roman = romanOf(quality, 1);
        res.func = 'T';
        res.funcZh = '明亮主和弦';
        res.funcDesc = '皮卡第三度（小调末尾改用大主和弦收束），带来豁然开朗的结束感';
        res.next = [4, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
    }

    // 6. 其他调外/变音和弦
    if (deg > 0) {
      res.roman = romanOf(quality, deg);
      res.hint = '根音在调内，但含调外音 ' + outNotes.join(' / ') + ' —— 属于变音/离调色彩和弦';
      res.next = (SCALES[mode].next[deg] || []).map(function (d) {
        return makeNextItem(tonicPc, mode, d);
      });
    } else {
      res.hint = '调外音级（含调外音 ' + outNotes.join(' / ') + '）—— 可作为经过和弦、三全音替代或转调桥梁';
    }
    return res;
  }

  // ---------- 声部连接（为编曲构思生成顺滑排列） ----------

  function buildVoicing(rootPc, quality, prevMidis) {
    var tpl = TPL_BY_SUFFIX[quality] || TEMPLATES[0];
    // 左手低音放在 C3–B3 (48..59) 附近，偏高则落到 C2–B2 (36..47)
    var bass = 48 + rootPc;
    if (bass > 55) bass -= 12; // G2 以上落低八度，低音更沉稳

    // 计算参考中心音高（默认 E4 = 64）
    var center = 64;
    if (prevMidis && prevMidis.length > 1) {
      var upper = prevMidis.slice(1);
      var sum = 0;
      for (var i = 0; i < upper.length; i++) sum += upper[i];
      center = Math.round(sum / upper.length);
      center = Math.max(58, Math.min(72, center));
    }

    // 选出要放在右手的音级（对于 11/13 和弦自动省略 5 音避免太挤）
    var ivs = tpl.iv.slice();
    if (ivs.length >= 6) {
      ivs = ivs.filter(function (x) { return x !== 7; });
    }

    // 将每个声部音放到离 center 最近的舒适音域 (55..79)
    var right = ivs.map(function (iv) {
      var pc = (rootPc + iv) % 12;
      var best = null, bestDist = 999;
      for (var oct = 3; oct <= 5; oct++) {
        var m = (oct + 1) * 12 + pc;
        if (m <= bass + 4 || m > 79) continue;
        var d = Math.abs(m - center);
        if (d < bestDist) { bestDist = d; best = m; }
      }
      return best !== null ? best : (60 + pc);
    });

    // 去重并排序
    var out = [bass];
    right.sort(function (a, b) { return a - b; }).forEach(function (m) {
      if (out.indexOf(m) < 0) out.push(m);
    });
    return out;
  }

  // ---------- 进行匹配 ----------

  function matchProgression(degrees, mode) {
    var seq = (degrees || []).filter(function (d) { return d >= 1 && d <= 7; });
    if (seq.length < 2) return null;
    var best = null;
    PROGRESSIONS.forEach(function (p) {
      if (p.only && p.only !== mode) return;
      var n = Math.min(p.degs.length, seq.length);
      for (var len = n; len >= 2; len--) {
        var pTail = p.degs.slice(0, len);
        var sTail = seq.slice(seq.length - len);
        var hit = true;
        for (var i = 0; i < len; i++) if (pTail[i] !== sTail[i]) { hit = false; break; }
        if (hit) {
          if (!best || len > best.matched) {
            best = { name: p.name, matched: len, degs: pTail.slice(), full: p.degs.slice() };
          }
          break;
        }
      }
    });
    return best;
  }

  var API = {
    parseNotes: parseNotes,
    identify: identify,
    identifyPcs: identifyPcs,
    midiToNote: midiToNote,
    noteToMidi: noteToMidi,
    noteToFreq: noteToFreq,
    analyzeKey: analyzeKey,
    degreeOf: degreeOf,
    romanOf: romanOf,
    diatonicTriadQuality: diatonicTriadQuality,
    diatonicSeventhQuality: diatonicSeventhQuality,
    diatonicTriadName: diatonicTriadName,
    diatonicSeventhName: diatonicSeventhName,
    spellTable: spellTable,
    buildVoicing: buildVoicing,
    matchProgression: matchProgression,
    TEMPLATES: TEMPLATES,
    SCALES: SCALES,
    PROGRESSIONS: PROGRESSIONS,
    DEFAULT_ROLE: DEFAULT_ROLE,
    EXTRA_LABEL: EXTRA_LABEL,
    SHARP: SHARP,
    FLAT: FLAT
  };

  if (typeof module === 'object' && module.exports) module.exports = API;
  else global.ChordCore = API;

})(typeof globalThis !== 'undefined' ? globalThis : this);
