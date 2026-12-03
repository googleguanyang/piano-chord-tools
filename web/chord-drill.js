/**
 * 随机和弦练琴核心引擎（与 desktop-chordmini/chord_gen.py 100% 同源算法）
 * 支持三和弦 / 七和弦 / 挂留六九和弦共 16 种、严格音级字母拼写、无重复洗牌袋抽卡
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) {
    module.exports = factory();
  } else {
    root.ChordDrill = factory();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var LETTERS = 'CDEFGAB';
  var NAT_PC = [0, 2, 4, 5, 7, 9, 11];
  var SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  var FLAT  = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];
  var WHITE_SET = { 'C': 1, 'D': 1, 'E': 1, 'F': 1, 'G': 1, 'A': 1, 'B': 1 };
  var BLACK_SET = { 'C#': 1, 'D#': 1, 'F#': 1, 'G#': 1, 'A#': 1 };

  var TRIPLET_LETTERS = [0, 2, 4];
  var SEVENTH_LETTERS = [0, 2, 4, 6];
  var NINTH_LETTERS   = [0, 2, 4, 6, 1];

  var CHORD_TYPES = {
    // ── 三和弦 ──
    'maj':   { cn: '大三', fullCn: '大三和弦', symbol: '',      intervals: [0, 4, 7],         degree: ['1', '3', '5'],           letters: TRIPLET_LETTERS, group: 'triad',   color: '#59c2ff' },
    'min':   { cn: '小三', fullCn: '小三和弦', symbol: 'm',     intervals: [0, 3, 7],         degree: ['1', 'b3', '5'],          letters: TRIPLET_LETTERS, group: 'triad',   color: '#c792ea' },
    'dim':   { cn: '减三', fullCn: '减三和弦', symbol: 'dim',   intervals: [0, 3, 6],         degree: ['1', 'b3', 'b5'],         letters: TRIPLET_LETTERS, group: 'triad',   color: '#ff9f6b' },
    'aug':   { cn: '增三', fullCn: '增三和弦', symbol: 'aug',   intervals: [0, 4, 8],         degree: ['1', '3', '#5'],          letters: TRIPLET_LETTERS, group: 'triad',   color: '#e3b341' },
    // ── 七和弦 ──
    'maj7':  { cn: '大七', fullCn: '大七和弦', symbol: 'maj7',  intervals: [0, 4, 7, 11],     degree: ['1', '3', '5', '7'],      letters: SEVENTH_LETTERS, group: 'seventh', color: '#59c2ff' },
    'm7':    { cn: '小七', fullCn: '小七和弦', symbol: 'm7',    intervals: [0, 3, 7, 10],     degree: ['1', 'b3', '5', 'b7'],    letters: SEVENTH_LETTERS, group: 'seventh', color: '#c792ea' },
    '7':     { cn: '属七', fullCn: '属七和弦', symbol: '7',     intervals: [0, 4, 7, 10],     degree: ['1', '3', '5', 'b7'],     letters: SEVENTH_LETTERS, group: 'seventh', color: '#59c2ff' },
    'm7b5':  { cn: '半减七', fullCn: '半减七和弦', symbol: 'm7b5', intervals: [0, 3, 6, 10],  degree: ['1', 'b3', 'b5', 'b7'],   letters: SEVENTH_LETTERS, group: 'seventh', color: '#c792ea' },
    'dim7':  { cn: '减七', fullCn: '减七和弦', symbol: 'dim7',  intervals: [0, 3, 6, 9],      degree: ['1', 'b3', 'b5', 'bb7'],  letters: SEVENTH_LETTERS, group: 'seventh', color: '#ff9f6b' },
    // ── 挂留 / 六 / 九和弦 ──
    'sus4':  { cn: '挂四', fullCn: '挂四和弦', symbol: 'sus4',  intervals: [0, 5, 7],         degree: ['1', '4', '5'],           letters: [0, 3, 4],       group: 'ext',     color: '#5fd3b3' },
    '7sus4': { cn: '属七挂四', fullCn: '属七挂四', symbol: '7sus4', intervals: [0, 5, 7, 10], degree: ['1', '4', '5', 'b7'],     letters: [0, 3, 4, 6],    group: 'ext',     color: '#5fd3b3' },
    '6':     { cn: '大六', fullCn: '大六和弦', symbol: '6',     intervals: [0, 4, 7, 9],      degree: ['1', '3', '5', '6'],      letters: [0, 2, 4, 5],    group: 'ext',     color: '#59c2ff' },
    'm6':    { cn: '小六', fullCn: '小六和弦', symbol: 'm6',    intervals: [0, 3, 7, 9],      degree: ['1', 'b3', '5', '6'],     letters: [0, 2, 4, 5],    group: 'ext',     color: '#c792ea' },
    '9':     { cn: '属九', fullCn: '属九和弦', symbol: '9',     intervals: [0, 4, 7, 10, 14], degree: ['1', '3', '5', 'b7', '9'], letters: NINTH_LETTERS,  group: 'ext',     color: '#59c2ff' },
    'maj9':  { cn: '大九', fullCn: '大九和弦', symbol: 'maj9',  intervals: [0, 4, 7, 11, 14], degree: ['1', '3', '5', '7', '9'], letters: NINTH_LETTERS,   group: 'ext',     color: '#59c2ff' },
    'm9':    { cn: '小九', fullCn: '小九和弦', symbol: 'm9',    intervals: [0, 3, 7, 10, 14], degree: ['1', 'b3', '5', 'b7', '9'], letters: NINTH_LETTERS, group: 'ext',     color: '#c792ea' }
  };

  var ALL_KEYS     = Object.keys(CHORD_TYPES);
  var TRIAD_KEYS   = ALL_KEYS.filter(function (k) { return CHORD_TYPES[k].group === 'triad'; });
  var SEVENTH_KEYS = ALL_KEYS.filter(function (k) { return CHORD_TYPES[k].group === 'seventh'; });
  var EXT_KEYS     = ALL_KEYS.filter(function (k) { return CHORD_TYPES[k].group === 'ext'; });

  function mod(n, m) {
    return ((n % m) + m) % m;
  }

  function repeatChar(ch, count) {
    var out = '';
    for (var i = 0; i < count; i++) out += ch;
    return out;
  }

  function spell(letterIdx, pc, preferFlat) {
    var li = mod(letterIdx, 7);
    var base = NAT_PC[li];
    var diff = mod(pc - base, 12);
    if (diff > 6) diff -= 12;
    if (diff > 2 || diff < -2) {
      return (preferFlat ? FLAT : SHARP)[mod(pc, 12)];
    }
    var sign = diff > 0 ? '#' : 'b';
    return LETTERS.charAt(li) + repeatChar(sign, Math.abs(diff));
  }

  function parseNote(text) {
    if (!text) return null;
    var t = String(text).trim().replace(/♯/g, '#').replace(/♭/g, 'b');
    if (!t) return null;
    var letter = t.charAt(0).toUpperCase();
    var li = LETTERS.indexOf(letter);
    if (li === -1) return null;
    var acc = 0;
    for (var i = 1; i < t.length; i++) {
      var ch = t.charAt(i);
      if (ch === '#') acc += 1;
      else if (ch === 'b') acc -= 1;
      else return null;
    }
    return { li: li, acc: acc, pc: mod(NAT_PC[li] + acc, 12) };
  }

  function parseRoots(expr) {
    if (!expr || !String(expr).trim()) return [];
    var tokens = String(expr).replace(/[\/，\s]+/g, ',').split(',');
    var out = [];
    for (var i = 0; i < tokens.length; i++) {
      if (!tokens[i]) continue;
      var parsed = parseNote(tokens[i]);
      if (parsed) out.push(parsed);
    }
    return out;
  }

  var MINOR_LIKE_TYPES = {
    min: 1, m7: 1, m9: 1, m6: 1, m7b5: 1, dim: 1, dim7: 1, mMaj7: 1
  };
  var PRACTICAL_MINOR = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B'];
  var PRACTICAL_MAJOR = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];

  function resolveRootForPc(pc, accidental, rngFn, ctype) {
    var rand = rngFn || Math.random;
    if (accidental === 'practical') {
      var tbl = MINOR_LIKE_TYPES[ctype] ? PRACTICAL_MINOR : PRACTICAL_MAJOR;
      return parseNote(tbl[pc]);
    }
    if (accidental === 'flat') return parseNote(FLAT[pc]);
    if (accidental === 'mixed') {
      var pickFlat = rand() < 0.5;
      return parseNote((pickFlat ? FLAT : SHARP)[pc]);
    }
    return parseNote(SHARP[pc]);
  }

  function getRootPcs(rootMode, customExpr) {
    if (rootMode === 'custom') {
      var parsed = parseRoots(customExpr);
      if (parsed.length) {
        var seen = {}, pcs = [];
        for (var i = 0; i < parsed.length; i++) {
          if (!seen[parsed[i].pc]) {
            seen[parsed[i].pc] = 1;
            pcs.push(parsed[i].pc);
          }
        }
        return pcs;
      }
    }
    var all = [];
    for (var pc = 0; pc < 12; pc++) {
      var s = SHARP[pc];
      if (rootMode === 'white' && !WHITE_SET[s]) continue;
      if (rootMode === 'black' && !BLACK_SET[s]) continue;
      all.push(pc);
    }
    return all.length ? all : [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
  }

  function buildChord(rootObj, ctypeKey, octave, simple, preferFlat) {
    var spec = CHORD_TYPES[ctypeKey] || CHORD_TYPES['maj7'];
    var oct = (octave === undefined || octave === null) ? 4 : octave;
    var li = rootObj.li, acc = rootObj.acc, pc = rootObj.pc;
    var rootName = LETTERS.charAt(li) + repeatChar(acc > 0 ? '#' : 'b', Math.abs(acc));

    var notes = [], midis = [];
    for (var i = 0; i < spec.intervals.length; i++) {
      var iv = spec.intervals[i];
      var degLetter = spec.letters[i];
      var targetPc = mod(pc + iv, 12);
      var midi = (oct + 1) * 12 + pc + iv;
      var noteName;
      if (iv === 0) {
        noteName = rootName;
      } else if (simple) {
        noteName = (preferFlat ? FLAT : SHARP)[targetPc];
      } else {
        noteName = spell(li + degLetter, targetPc, preferFlat);
      }
      notes.push(noteName);
      midis.push(midi);
    }

    return {
      key: pc + ':' + ctypeKey,
      name: rootName + spec.symbol,
      type: ctypeKey,
      typeCn: spec.cn,
      typeFullCn: spec.fullCn,
      color: spec.color,
      root: rootName,
      rootPc: pc,
      degree: spec.degree.slice(),
      notes: notes,
      midis: midis
    };
  }

  function shuffleArray(arr, rngFn) {
    var rand = rngFn || Math.random;
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(rand() * (i + 1));
      var tmp = arr[i];
      arr[i] = arr[j];
      arr[j] = tmp;
    }
    return arr;
  }

  /**
   * 洗牌袋实例：保证同屏绝不重复（除非总组合数 < count）
   */
  function createDeck(rngFn) {
    var bag = [];
    var rand = rngFn || Math.random;

    function refill(pcs, types) {
      bag = [];
      for (var i = 0; i < pcs.length; i++) {
        for (var j = 0; j < types.length; j++) {
          bag.push({ pc: pcs[i], type: types[j] });
        }
      }
      shuffleArray(bag, rand);
    }

    function nextBatch(cfg) {
      var count = Math.max(1, Math.min(12, parseInt(cfg.count, 10) || 4));
      var types = (cfg.types && cfg.types.length)
        ? cfg.types.filter(function (t) { return !!CHORD_TYPES[t]; })
        : ['maj', 'min', 'maj7', 'm7'];
      if (!types.length) types = ['maj7', 'm7'];

      var pcs = getRootPcs(cfg.rootMode || 'all', cfg.rootList || '');
      var space = pcs.length * types.length;
      var accidental = cfg.accidental || 'flat';
      var simple = cfg.spelling === 'simple';
      var octave = cfg.octave || 4;

      // 过滤掉袋中已不在当前配置范围内的旧项
      var pcMap = {}, typeMap = {};
      pcs.forEach(function (p) { pcMap[p] = 1; });
      types.forEach(function (t) { typeMap[t] = 1; });
      bag = bag.filter(function (item) { return pcMap[item.pc] && typeMap[item.type]; });

      var picked = [];
      var usedKeys = {};
      var guard = 0;

      while (picked.length < count && guard < 500) {
        guard++;
        if (!bag.length) refill(pcs, types);

        // 从袋尾找一个同屏未出现过的组合
        var foundIdx = -1;
        for (var k = bag.length - 1; k >= 0; k--) {
          var key = bag[k].pc + ':' + bag[k].type;
          if (!usedKeys[key] || Object.keys(usedKeys).length >= space) {
            foundIdx = k;
            break;
          }
        }

        if (foundIdx === -1) {
          refill(pcs, types);
          continue;
        }

        var chosen = bag.splice(foundIdx, 1)[0];
        var ckey = chosen.pc + ':' + chosen.type;
        usedKeys[ckey] = 1;

        var rootObj;
        if (cfg.rootMode === 'custom') {
          var customParsed = parseRoots(cfg.rootList || '');
          var match = null;
          for (var c = 0; c < customParsed.length; c++) {
            if (customParsed[c].pc === chosen.pc) { match = customParsed[c]; break; }
          }
          rootObj = match || resolveRootForPc(chosen.pc, accidental, rand, chosen.type);
        } else {
          rootObj = resolveRootForPc(chosen.pc, accidental, rand, chosen.type);
        }

        var preferFlat = (accidental === 'flat') || (rootObj.acc < 0) || (rootObj.li === 3 && rootObj.acc === 0);
        picked.push(buildChord(rootObj, chosen.type, octave, simple, preferFlat));
      }

      return picked;
    }

    function reset() {
      bag = [];
    }

    return {
      nextBatch: nextBatch,
      reset: reset
    };
  }

  return {
    CHORD_TYPES: CHORD_TYPES,
    ALL_KEYS: ALL_KEYS,
    TRIAD_KEYS: TRIAD_KEYS,
    SEVENTH_KEYS: SEVENTH_KEYS,
    EXT_KEYS: EXT_KEYS,
    spell: spell,
    parseNote: parseNote,
    parseRoots: parseRoots,
    getRootPcs: getRootPcs,
    buildChord: buildChord,
    createDeck: createDeck
  };
}));
