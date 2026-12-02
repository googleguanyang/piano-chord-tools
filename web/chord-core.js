/* chord-core.js — 音名 / MIDI ↔ 和弦正反查 → 阿拉伯级数调内/离调分析 → 顺滑声部连接
 *
 * 核心能力：
 *   1. 正向识别：任意音高集合 → 遍历根音与 Slash 上层结构，输出最佳匹配与备选解读
 *   2. 反向解析：输入标准和弦记号（如 Ebm7b5、G7b9、F/G）→ 生成舒适双音区把位 MIDI
 *   3. 调性分析：全阿拉伯数字级数（1 / 2m / 4maj7 / 5⁷ / ♭6 / 5⁷/6m），零罗马数字冗余
 */
(function (global) {
  'use strict';

  var ACC = { '#': 1, '♯': 1, 'b': -1, '♭': -1, '': 0, '♮': 0 };
  var BASE = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };
  var SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  var FLAT  = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];

  // 允许作为「附加张力」出现在模板之外的音
  var EXTRA_LABEL = { 1: '♭9', 2: '9', 3: '♯9', 5: '11', 6: '♯11', 8: '♭13', 9: '13' };

  // 模板顺序 = 常见度，越靠前越优先
  var TEMPLATES = [
    { s: '',        zh: '大三和弦',   iv: [0, 4, 7] },
    { s: 'm',       zh: '小三和弦',   iv: [0, 3, 7] },
    { s: 'dim',     zh: '减三和弦',   iv: [0, 3, 6] },
    { s: 'aug',     zh: '增三和弦',   iv: [0, 4, 8] },
    { s: 'sus4',    zh: '挂四和弦',   iv: [0, 5, 7] },
    { s: 'sus2',    zh: '挂二和弦',   iv: [0, 2, 7] },
    { s: '5',       zh: '五度和弦',   iv: [0, 7] },

    { s: '6',       zh: '大六和弦',   iv: [0, 4, 7, 9] },
    { s: 'm6',      zh: '小六和弦',   iv: [0, 3, 7, 9] },
    { s: 'maj7',    zh: '大七和弦',   iv: [0, 4, 7, 11] },
    { s: '7',       zh: '属七和弦',   iv: [0, 4, 7, 10] },
    { s: 'm7',      zh: '小七和弦',   iv: [0, 3, 7, 10] },
    { s: 'm7b5',    zh: '半减七和弦', iv: [0, 3, 6, 10] },
    { s: 'dim7',    zh: '减七和弦',   iv: [0, 3, 6, 9] },
    { s: 'mMaj7',   zh: '小大七和弦', iv: [0, 3, 7, 11] },
    { s: '7sus4',   zh: '属七挂四',   iv: [0, 5, 7, 10] },
    { s: 'maj7sus4',zh: '大七挂四',   iv: [0, 5, 7, 11] },

    { s: 'add9',    zh: '加九和弦',   iv: [0, 4, 7, 14] },
    { s: 'madd9',   zh: '小加九和弦', iv: [0, 3, 7, 14] },
    { s: 'add11',   zh: '加十一和弦', iv: [0, 4, 7, 17] },
    { s: 'madd11',  zh: '小加十一',   iv: [0, 3, 7, 17] },

    { s: '6/9',     zh: '六九和弦',   iv: [0, 4, 7, 9, 14] },
    { s: 'm6/9',    zh: '小六九和弦', iv: [0, 3, 7, 9, 14] },
    { s: '9',       zh: '属九和弦',   iv: [0, 4, 7, 10, 14] },
    { s: 'maj9',    zh: '大九和弦',   iv: [0, 4, 7, 11, 14] },
    { s: 'm9',      zh: '小九和弦',   iv: [0, 3, 7, 10, 14] },
    { s: 'm9b5',    zh: '半减九和弦', iv: [0, 3, 6, 10, 14] },
    { s: 'mMaj9',   zh: '小大九和弦', iv: [0, 3, 7, 11, 14] },
    { s: '9sus4',   zh: '九挂四',     iv: [0, 5, 7, 10, 14] },

    { s: '7b5',     zh: '属七降五',   iv: [0, 4, 6, 10] },
    { s: '7#5',     zh: '属七升五',   iv: [0, 4, 8, 10] },
    { s: 'maj7#5',  zh: '大七升五',   iv: [0, 4, 8, 11] },
    { s: 'maj7#11', zh: '大七升十一', iv: [0, 4, 7, 11, 18] },
    { s: '7b13',    zh: '属七降十三', iv: [0, 4, 7, 10, 20] },
    { s: '7#11',    zh: '属七升十一', iv: [0, 4, 7, 10, 18] },
    { s: '7b9',     zh: '属七降九',   iv: [0, 4, 7, 10, 13] },
    { s: '7#9',     zh: '属七升九',   iv: [0, 4, 7, 10, 15] },
    { s: '7b9b13',  zh: '变化属七',   iv: [0, 4, 10, 13, 20] },
    { s: '7#9b13',  zh: '变化属七',   iv: [0, 4, 10, 15, 20] },

    { s: '11',      zh: '属十一和弦', iv: [0, 4, 7, 10, 14, 17], opt: [4, 7] },
    { s: 'm11',     zh: '小十一和弦', iv: [0, 3, 7, 10, 14, 17], opt: [7, 2] },
    { s: 'maj11',   zh: '大十一和弦', iv: [0, 4, 7, 11, 14, 17], opt: [7] },

    { s: '13',      zh: '属十三和弦', iv: [0, 4, 7, 10, 14, 17, 21], opt: [7, 5, 2] },
    { s: 'm13',     zh: '小十三和弦', iv: [0, 3, 7, 10, 14, 17, 21], opt: [7, 5, 2] },
    { s: 'maj13',   zh: '大十三和弦', iv: [0, 4, 7, 11, 14, 17, 21], opt: [7, 5, 2] },
    { s: '13b9',    zh: '十三降九',   iv: [0, 4, 7, 10, 13, 17, 21], opt: [7, 5] }
  ];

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

  var FUNC_ZH = { T: '主功能', S: '下属功能', D: '属功能' };
  var FUNC_DESC = {
    T: '稳定、像“家”，一段进行回落到这里就有收束感',
    S: '离开主和弦，制造向前推进的流动感，常接 5 级属和弦',
    D: '最不稳定，急着解决回 1 级主和弦（5 → 1 的核心动力）'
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
    var flatKeys = { 5: 1, 10: 1, 3: 1, 8: 1, 1: 1, 6: 1 };
    return flatKeys[root] ? FLAT : SHARP;
  }

  // ---------- 阿拉伯数字级数表达（0 罗马数字） ----------

  function prettyQuality(q) {
    if (!q) return '';
    if (q === '7b9b13' || q === '7#9b13') return '7alt';
    return String(q).replace(/#/g, '♯').replace(/b/g, '♭');
  }

  /**
   * 生成清晰的阿拉伯数字级数：
   *   - 字母开头后缀直接拼接：1maj7、2m、2m7、6m7、7dim、4m、♭6maj7
   *   - 数字开头后缀采用上标防歧义：5 + 7 -> html: "5<sup>7</sup>", text: "5(7)"
   */
  function degreeInfoOf(quality, degPrefix) {
    var base = String(degPrefix);
    var q = quality || '';
    if (!q) return { text: base, html: base };
    var pq = prettyQuality(q);
    if (/^\d/.test(pq)) {
      return {
        text: base + '(' + pq + ')',
        html: base + '<sup>' + pq + '</sup>'
      };
    }
    return {
      text: base + pq,
      html: base + pq
    };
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
          if (extra.length) return;
          if (missing.length > 1) return;
          if (missing.length === 1 && (missing[0] !== 7 || tplIvs.length < 4)) return;
        } else {
          if (tpl.opt && tpl.opt.length) {
            if (missing.length > tpl.opt.length) return;
            for (var mi = 0; mi < missing.length; mi++) {
              if (tpl.opt.indexOf(missing[mi]) < 0) return;
            }
          } else {
            if (missing.length > 1) return;
            if (missing.length === 1) {
              var missPc = missing[0];
              var allowMiss3 = (missPc === 3 && !tplSet[4]);
              if (missPc !== 7 && missPc !== 4 && !allowMiss3) return;
            }
          }
          if (extra.length > 2) return;
          for (var k = 0; k < extra.length; k++) {
            if (!(extra[k] in EXTRA_LABEL)) return;
            if (extra[k] === 3 && !tplSet[4]) return;
          }
        }

        var score = 100;
        if (tpl.opt && tpl.opt.length) score -= missing.length * 6;
        else score -= missing.length * 14;
        score -= extra.length * 12;
        score -= ti * 0.12;
        if (missing.length === 0 && extra.length === 0) score += 12;
        if (isRootPosition) score += 18;
        if (tplIvs.length <= 2 && uniq.length > 2) score -= 12;

        found.push({
          rootPc: rootPc,
          tpl: tpl,
          tplIvs: tplIvs,
          tplSet: tplSet,
          missing: missing,
          extra: extra,
          isUpperSlash: false,
          score: score,
          order: ti
        });
      });
    });

    // 2. Slash / 上层结构识别（如 F/G, Dm7/G, D/C）
    if (uniq.length >= 4) {
      var upperPcs = uniq.filter(function (p) { return p !== bassPc; });
      var SLASH_TPLS = TEMPLATES.slice(0, 15);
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

          found.push({
            rootPc: rootPc,
            tpl: tpl,
            tplIvs: tplIvs,
            tplSet: tplSet,
            missing: [],
            extra: [],
            isUpperSlash: true,
            score: 106 - ti * 0.15,
            order: 100 + ti
          });
        });
      });
    }

    found.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.order - b.order;
    });

    var seen = {}, results = [];
    var exactRoot = {};
    var bestRootExtra = {};

    found.forEach(function (f) {
      var rootKey = f.rootPc + ':' + (f.rootPc === bassPc ? 'R' : 'S');
      if (exactRoot[rootKey] && (f.missing.length > 0 || f.extra.length > 0)) return;
      if (f.extra.length > 0 && (rootKey in bestRootExtra) && f.extra.length >= bestRootExtra[rootKey]) return;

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

  // ---------- 调内 / 离调分析（全阿拉伯数字级数） ----------

  function degreeOf(rootPc, tonicPc, mode) {
    var iv = (SCALES[mode] || SCALES.major).iv;
    for (var i = 0; i < iv.length; i++) if ((tonicPc + iv[i]) % 12 === rootPc) return i + 1;
    return 0;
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
    var d3 = degreeInfoOf(q, d);
    var d7 = degreeInfoOf(q7, d);
    return {
      degree: d,
      rootPc: rootPc,
      quality: q,
      seventhQuality: q7,
      degText: d3.text,
      degHtml: d3.html,
      deg7Text: d7.text,
      deg7Html: d7.html,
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
      kindZh: isStrictlyDiatonic ? '调内顺阶' : '调外和弦',
      degree: deg,
      tonicPc: tonicPc,
      mode: mode,
      modeZh: SCALES[mode].zh,
      tonicName: tbl[tonicPc],
      degreeText: null,
      degreeHtml: null,
      func: null,
      funcZh: null,
      funcDesc: null,
      outNotes: outNotes,
      next: []
    };

    var relSemi = (rootPc - tonicPc + 12) % 12;

    // 1. 严格调内自然和弦
    if (isStrictlyDiatonic) {
      var di = degreeInfoOf(quality, deg);
      res.degreeText = di.text;
      res.degreeHtml = di.html;
      var f = SCALES[mode].func[deg];
      res.func = f;
      res.funcZh = FUNC_ZH[f];
      res.funcDesc = FUNC_DESC[f];
      res.next = (SCALES[mode].next[deg] || []).map(function (d) {
        return makeNextItem(tonicPc, mode, d);
      });
      return res;
    }

    // 2. 小调和声大属 5 / 5⁷
    if (mode === 'minor' && deg === 5 && DOM_QUALITIES[quality]) {
      var hi = degreeInfoOf(quality, 5);
      res.kind = 'harmonic';
      res.kindZh = '和声小调属和弦';
      res.degreeText = hi.text;
      res.degreeHtml = hi.html;
      res.func = 'D';
      res.funcZh = '属功能（导音回归）';
      res.funcDesc = '升高第 7 音制造强烈导音倾向，是小调里最具解决回 1m 级动力的属和弦';
      res.next = [1, 6].map(function (d) { return makeNextItem(tonicPc, mode, d); });
      return res;
    }

    // 3. 副属和弦（5/x，向下纯五度解决到调内某级）
    if (DOM_QUALITIES[quality]) {
      var targetPc = (rootPc + 5) % 12;
      var targetDeg = degreeOf(targetPc, tonicPc, mode);
      if (targetDeg > 0 && targetDeg !== 1 && !(mode === 'major' && targetDeg === 7) && !(mode === 'minor' && targetDeg === 2)) {
        var targetQ = diatonicTriadQuality(mode, targetDeg);
        var targetInfo = degreeInfoOf(targetQ, targetDeg);
        var domInfo = degreeInfoOf(quality, 5);
        res.kind = 'secondary';
        res.kindZh = '副属和弦';
        res.degreeText = domInfo.text + '/' + targetInfo.text;
        res.degreeHtml = domInfo.html + '/' + targetInfo.html;
        res.func = 'D';
        res.funcZh = '临时属功能';
        res.funcDesc = '把 ' + tbl[targetPc] + targetQ + '（' + targetInfo.text + ' 级）临时当成主和弦推进，常见离调色彩';
        res.next = [makeNextItem(tonicPc, mode, targetDeg)];
        if (targetDeg !== 1) res.next.push(makeNextItem(tonicPc, mode, 1));
        return res;
      }
    }

    // 4. 大调里的同主小调借用（Modal Interchange）
    if (mode === 'major') {
      if (deg === 4 && MINOR_QUALITIES[quality]) {
        var b4 = degreeInfoOf(quality, 4);
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.degreeText = b4.text;
        res.degreeHtml = b4.html;
        res.func = 'S';
        res.funcZh = '柔和下属（借用）';
        res.funcDesc = '从同主小调借来的 4m 小下属（如 4 → 4m → 1），带柔和忧郁的收束感';
        res.next = [1, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 8 && MAJOR_QUALITIES[quality]) {
        var b6 = degreeInfoOf(quality, '♭6');
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.degreeText = b6.text;
        res.degreeHtml = b6.html;
        res.func = 'S';
        res.funcZh = '戏剧色彩（借用）';
        res.funcDesc = '同主小调借用的 ♭6 级，常见于 ♭6 → ♭7 → 1 史诗进行或接 5 级属和弦';
        res.next = [5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 10 && MAJOR_QUALITIES[quality]) {
        var b7 = degreeInfoOf(quality, '♭7');
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.degreeText = b7.text;
        res.degreeHtml = b7.html;
        res.func = 'S';
        res.funcZh = '流行/摇滚借用';
        res.funcDesc = '同主小调借用的 ♭7 级（如 ♭7 → 1 或 4 → ♭7 → 1），开阔有力量感';
        res.next = [1, 4, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (relSemi === 3 && MAJOR_QUALITIES[quality]) {
        var b3 = degreeInfoOf(quality, '♭3');
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.degreeText = b3.text;
        res.degreeHtml = b3.html;
        res.func = 'T';
        res.funcZh = '调式交替（借用）';
        res.funcDesc = '同主小调借用的 ♭3 级，可制造电影配乐式的突然明亮转折';
        res.next = [4, 5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (deg === 2 && (quality === 'm7b5' || quality === 'm9b5' || quality === 'dim')) {
        var b2 = degreeInfoOf(quality, 2);
        res.kind = 'borrowed';
        res.kindZh = '小调借用';
        res.degreeText = b2.text;
        res.degreeHtml = b2.html;
        res.func = 'S';
        res.funcZh = '半减下属（借用）';
        res.funcDesc = '借用同主小调的 2m7♭5，接 5 → 1 会让流行/爵士终止更深沉';
        res.next = [5, 1].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
    }

    // 5. 小调里的多利亚大下属 4 或皮卡第大主 1
    if (mode === 'minor') {
      if (deg === 4 && MAJOR_QUALITIES[quality]) {
        var m4 = degreeInfoOf(quality, 4);
        res.kind = 'borrowed';
        res.kindZh = '多利亚色彩';
        res.degreeText = m4.text;
        res.degreeHtml = m4.html;
        res.func = 'S';
        res.funcZh = '明亮下属（多利亚）';
        res.funcDesc = '升高第 6 音带来的多利亚大下属（1m → 4），常见于律动/民谣/流行';
        res.next = [1, 7, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
      if (deg === 1 && MAJOR_QUALITIES[quality]) {
        var m1 = degreeInfoOf(quality, 1);
        res.kind = 'borrowed';
        res.kindZh = '大调借用';
        res.degreeText = m1.text;
        res.degreeHtml = m1.html;
        res.func = 'T';
        res.funcZh = '明亮主和弦';
        res.funcDesc = '皮卡第三度（小调末尾改用 1 级大主和弦收束），带来豁然开朗的结束感';
        res.next = [4, 5].map(function (d) { return makeNextItem(tonicPc, mode, d); });
        return res;
      }
    }

    // 6. 其他调外/变音和弦
    if (deg > 0) {
      var ci = degreeInfoOf(quality, deg);
      res.degreeText = ci.text;
      res.degreeHtml = ci.html;
      res.hint = '根音在调内，但含调外音 ' + outNotes.join(' / ') + ' —— 属于变化/离调色彩和弦';
      res.next = (SCALES[mode].next[deg] || []).map(function (d) {
        return makeNextItem(tonicPc, mode, d);
      });
    } else {
      res.hint = '调外音级（含调外音 ' + outNotes.join(' / ') + '）—— 可作为经过和弦、半音替代或转调桥梁';
    }
    return res;
  }

  // ---------- 顺滑声部连接与反向和弦解析 ----------

  function buildVoicing(rootPc, quality, prevMidis, bassPcOpt) {
    var tpl = TPL_BY_SUFFIX[quality] || TEMPLATES[0];
    var targetBassPc = (bassPcOpt === undefined || bassPcOpt === null) ? rootPc : bassPcOpt;

    var bass = 48 + targetBassPc;
    if (bass > 55) bass -= 12; // G2 以上落低八度，低音浑厚沉稳

    var center = 64; // E4
    if (prevMidis && prevMidis.length > 1) {
      var upper = prevMidis.slice(1);
      var sum = 0;
      for (var i = 0; i < upper.length; i++) sum += upper[i];
      center = Math.round(sum / upper.length);
      center = Math.max(58, Math.min(72, center));
    }

    var ivs = tpl.iv.slice();
    if (ivs.length >= 6) {
      ivs = ivs.filter(function (x) { return x !== 7; });
    }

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

    var out = [bass];
    right.sort(function (a, b) { return a - b; }).forEach(function (m) {
      if (out.indexOf(m) < 0) out.push(m);
    });
    return out;
  }

  var QUALITY_ALIASES = {
    '': '', 'maj': '', 'major': '', 'M': '',
    'm': 'm', 'min': 'm', '-': 'm', 'minor': 'm',
    'dim': 'dim', 'o': 'dim', '°': 'dim',
    'aug': 'aug', '+': 'aug', '+5': 'aug',
    'sus': 'sus4', 'sus4': 'sus4', 'sus2': 'sus2', '5': '5',
    '6': '6', 'maj6': '6', 'M6': '6',
    'm6': 'm6', 'min6': 'm6', '-6': 'm6',
    '69': '6/9', '6/9': '6/9', 'm69': 'm6/9', 'm6/9': 'm6/9', '-6/9': 'm6/9',
    'maj7': 'maj7', 'M7': 'maj7', 'Δ': 'maj7', 'Δ7': 'maj7', 'ma7': 'maj7',
    '7': '7', 'dom7': '7',
    'm7': 'm7', 'min7': 'm7', '-7': 'm7', 'mi7': 'm7',
    'm7b5': 'm7b5', 'min7b5': 'm7b5', '-7b5': 'm7b5', 'ø': 'm7b5', 'ø7': 'm7b5',
    'dim7': 'dim7', 'o7': 'dim7', '°7': 'dim7',
    'mMaj7': 'mMaj7', 'mmaj7': 'mMaj7', 'mM7': 'mMaj7', 'minmaj7': 'mMaj7', '-Δ7': 'mMaj7', '-maj7': 'mMaj7',
    '7sus': '7sus4', '7sus4': '7sus4', 'maj7sus4': 'maj7sus4', 'M7sus4': 'maj7sus4',
    'add9': 'add9', 'add2': 'add9', '2': 'add9',
    'madd9': 'madd9', 'madd2': 'madd9', '-add9': 'madd9',
    'add11': 'add11', 'add4': 'add11', 'madd11': 'madd11',
    '9': '9', 'dom9': '9',
    'maj9': 'maj9', 'M9': 'maj9', 'Δ9': 'maj9',
    'm9': 'm9', 'min9': 'm9', '-9': 'm9',
    'm9b5': 'm9b5', 'ø9': 'm9b5',
    'mMaj9': 'mMaj9', 'mmaj9': 'mMaj9', 'mM9': 'mMaj9',
    '9sus': '9sus4', '9sus4': '9sus4',
    '7b5': '7b5', '7-5': '7b5',
    '7#5': '7#5', '7+5': '7#5', '+7': '7#5', 'aug7': '7#5',
    'maj7#5': 'maj7#5', 'M7#5': 'maj7#5', 'Δ7#5': 'maj7#5',
    'maj7#11': 'maj7#11', 'M7#11': 'maj7#11', 'Δ#11': 'maj7#11',
    '7b13': '7b13', '7#11': '7#11',
    '7b9': '7b9', '7-9': '7b9',
    '7#9': '7#9', '7+9': '7#9',
    '7alt': '7b9b13', '7b9b13': '7b9b13', '7#9b13': '7#9b13',
    '11': '11', 'm11': 'm11', 'min11': 'm11', '-11': 'm11', 'maj11': 'maj11', 'M11': 'maj11',
    '13': '13', 'm13': 'm13', 'min13': 'm13', '-13': 'm13', 'maj13': 'maj13', 'M13': 'maj13',
    '13b9': '13b9'
  };

  function normalizeQualityToken(raw) {
    if (!raw) return '';
    var s = String(raw).trim()
      .replace(/♯/g, '#')
      .replace(/♭/g, 'b')
      .replace(/[()（）\s]/g, '');
    if (s in TPL_BY_SUFFIX) return s;
    if (s in QUALITY_ALIASES) return QUALITY_ALIASES[s];
    var lower = s.toLowerCase();
    for (var k in QUALITY_ALIASES) {
      if (Object.prototype.hasOwnProperty.call(QUALITY_ALIASES, k) && k.toLowerCase() === lower) {
        if (k === 'M' || k === 'M7' || k === 'M9' || k === 'M6' || k === 'M11' || k === 'M13') continue;
        return QUALITY_ALIASES[k];
      }
    }
    return null;
  }

  /**
   * 反向解析和弦符号（如 "Ebm7b5", "G7b9", "F/G", "Dm7/G", "C6/9"）
   * 若输入为多音符序列（如 "C E G Bb"）则返回 null，交由 parseNotes 处理
   */
  function parseChordSymbol(input, prevMidis) {
    var raw = String(input || '').trim();
    if (!raw) return null;

    // 多音符空格/逗号分隔（如 "C E G" 或 "D4 F#4 A4"，不含斜杠和弦 "/"）直接走音符列表模式
    if (raw.indexOf('/') === -1) {
      var parts = raw.split(/[\s,;|、，＋+]+/).filter(Boolean);
      if (parts.length >= 2 && parts.every(function (t) { return RE_TOKEN.test(t); })) {
        return null;
      }
    }

    var compact = raw.replace(/\s+/g, '');
    var bassObj = null;

    // 提取末尾斜杠低音（排除 6/9）
    var slashMatch = compact.match(/^(.*)\/([A-Ga-g][#b♯♭]?)$/);
    if (slashMatch) {
      compact = slashMatch[1];
      var bm = slashMatch[2].match(/^([A-Ga-g])([#b♯♭]?)$/);
      if (bm) bassObj = mkNote(bm[1], bm[2], null);
    }

    var rootMatch = compact.match(/^([A-Ga-g])([#b♯♭]?)(.*)$/);
    if (!rootMatch) return null;

    var rootObj = mkNote(rootMatch[1], rootMatch[2], null);
    var qNorm = normalizeQualityToken(rootMatch[3]);
    if (qNorm === null) return null;

    var bassPc = bassObj ? bassObj.pc : rootObj.pc;
    var midis = buildVoicing(rootObj.pc, qNorm, prevMidis, bassPc);
    var hasFlat = (rootMatch[2] === 'b' || rootMatch[2] === '♭') ||
                  (bassObj && (bassObj.spell.indexOf('b') > 0)) ||
                  (rootObj.spell === 'F' && !bassObj);
    var hasSharp = (rootMatch[2] === '#' || rootMatch[2] === '♯') ||
                   (bassObj && (bassObj.spell.indexOf('#') > 0));

    return {
      name: rootObj.spell + qNorm + (bassObj && bassObj.pc !== rootObj.pc ? '/' + bassObj.spell : ''),
      rootPc: rootObj.pc,
      rootName: rootObj.spell,
      quality: qNorm,
      bassPc: bassPc,
      bassName: bassObj ? bassObj.spell : rootObj.spell,
      preferAccidental: hasFlat ? 'flat' : (hasSharp ? 'sharp' : null),
      midis: midis
    };
  }

  // ==================== 和声知识 & 严格本音好听排列（Voicing） ====================
  function makeVoicingMidis(rootPc, offsets) {
    // 基准根音放在 C3–G3 (48–55) 或 G#2–B2 (44–47)，保证整体落在 C2(36)–C6(84) 舒适钢琴音区
    var base = 48 + (((rootPc % 12) + 12) % 12);
    if (base > 55) base -= 12;
    var ms = [];
    for (var i = 0; i < offsets.length; i++) {
      var m = base + offsets[i];
      if (m >= 36 && m <= 84 && ms.indexOf(m) < 0) ms.push(m);
    }
    return ms.sort(function (a, b) { return a - b; });
  }

  function getChordVoicings(rootPc, quality, tbl) {
    var t = tbl || FLAT;
    var q = quality || '';
    var tpl = TPL_BY_SUFFIX[q];
    var iv = tpl ? tpl.iv.slice() : [0, 4, 7];
    var knowledge = '';
    var specs = [];

    if (q === '') {
      knowledge = '明亮稳定、阳光开阔。弹流行伴奏时，把 3 音放到高声部（开放十度）比密集原位更清透；进阶还可悄悄加 9 音（add9）增色。';
    } else if (q === 'm') {
      knowledge = '内敛忧郁、富有叙事感。开放十度排列能拉出宽广的电影配乐呼吸感；进阶可叠入 9 音（madd9）或 11 音。';
    } else if (q === 'maj7' || q === 'maj9' || q === 'maj11' || q === 'maj13' || q === 'maj7#11') {
      knowledge = '温暖通透、带都市微甜与梦幻感（R&B / City Pop 灵魂）。把 7 音与 3 音错开在不同八度（Drop 2）最显高级。';
    } else if (q === 'm7' || q === 'm9' || q === 'm11' || q === 'm13') {
      knowledge = '柔和松弛、既不沉重又自带律动，是流行 6-4-5-1 与爵士 2-5-1 中最百搭的桥梁和弦。';
    } else if (q === '7' || q === '9' || q === '11' || q === '13') {
      knowledge = '内部藏着 3 音与 ♭7 音的三全音张力，像拉满的弓弦，天然想解决回 1 级主和弦。';
    } else if (q === '7sus4' || q === '9sus4' || q === 'sus4' || q === 'sus2' || q === 'maj7sus4') {
      knowledge = '用 4 音或 2 音暂时替代 3 音，制造悬空、期待与现代漂浮感；常作为属和弦前的缓冲（如 5sus4 → 5 → 1）。';
    } else if (q === 'm7b5' || q === 'm9b5') {
      knowledge = '暗淡、悲情且充满推动力，是小调 2-5-1（如 Bm7b5 → E7 → Am）的标志性起手和弦。';
    } else if (q === 'dim' || q === 'dim7') {
      knowledge = '全由小三度对称叠成，充满戏剧悬疑感，最常用于半音经过连接（如 1 → #1dim7 → 2m7）。';
    } else if (q === 'mMaj7' || q === 'mMaj9') {
      knowledge = '小三度底色叠加大七度，冷艳神秘带复古侦探片氛围，常作小调结尾和弦或下行线条过渡（m → mMaj7 → m7）。';
    } else if (q === 'add9' || q === 'madd9' || q === '6' || q === 'm6' || q === '6/9' || q === 'm6/9' || q === 'add11' || q === 'madd11') {
      knowledge = '在三和弦骨架上添入清透色彩音，既有稳定的根基，又比普通三和弦多了几分精致与空气感。';
    } else if (DOM_QUALITIES[q]) {
      knowledge = '变化属和弦（Altered）：通过 ♭9 / ♯9 / ♭13 制造极强黑人福音与爵士张力，解决到主和弦时极其过瘾。';
    } else if (q === 'aug' || q === 'maj7#5') {
      knowledge = '大三度对称扩张，带奇幻漂浮与向上牵引感，常用于 1 → 1aug → 4 或属和弦的色彩替代。';
    } else {
      knowledge = '简洁有力的和声骨架，可在左手铺根音与五度，右手按旋律线条自由展开高音区。';
    }

    // 严格只使用当前和弦模板自身的音级（iv），确保点击上键后 100% 保持原和弦不跳变
    if (iv.length === 2) {
      specs = [
        { name: '开放五度 (1-5-1)', tip: '干净厚实', iv: [0, iv[1], 12, iv[1] + 12] },
        { name: '紧凑原位 (1-5)', tip: '极简有力', iv: [0, iv[1]] }
      ];
    } else if (iv.length === 3) {
      var a3 = iv[1], b3 = iv[2];
      specs = [
        { name: '开放十度 (1-5-高3)', tip: '清透抒情', iv: [0, b3, a3 + 12] },
        { name: '宽阔双手 (1-5 + 1-3-5)', tip: '饱满大气', iv: [0, b3, 12, a3 + 12, b3 + 12] },
        { name: '高音明亮 (1-5-高3-高1)', tip: '旋律感强', iv: [0, b3, a3 + 12, 24] }
      ];
    } else if (iv.length === 4) {
      var a4 = iv[1], b4 = iv[2], c4 = iv[3];
      var c4Low = c4 >= 12 ? c4 : c4;
      specs = [
        { name: 'Drop 2 开放', tip: '声部均衡', iv: [0, b4, c4Low, a4 + 12] },
        { name: '壳式双手展开', tip: '现代高级', iv: [0, c4Low, a4 + 12, b4 + 12] },
        { name: '原位完整排列', tip: '清晰直观', iv: [0, a4, b4, c4Low] }
      ];
    } else {
      // 5 音及以上（九/十一/十三/变化属七）：严格取原模板所有音，做高低音区分手展开
      var spread = [0];
      var mid = iv[3] !== undefined ? iv[3] : iv[2];
      if (mid !== undefined && mid < 12) spread.push(mid);
      for (var k = 1; k < iv.length; k++) {
        var tone = iv[k];
        if (tone === mid && mid < 12) continue;
        spread.push(tone < 12 ? tone + 12 : tone);
      }
      specs = [
        { name: '开放双手排列', tip: '舒展不打架', iv: spread },
        { name: '原位紧凑排列', tip: '一眼看清构成', iv: iv }
      ];
    }

    var rootName = t[((rootPc % 12) + 12) % 12];
    var advSpecs = [];
    if (q === '') {
      advSpecs = [
        { name: rootName + 'add9 流行开放', tip: '加9音', iv: [0, 7, 14, 16, 19] },
        { name: rootName + '6/9 爵士微甜', tip: '加6/9音', iv: [0, 12, 16, 21, 26] }
      ];
    } else if (q === 'm') {
      advSpecs = [
        { name: rootName + 'madd9 抒情', tip: '加9音', iv: [0, 7, 14, 15, 19] },
        { name: rootName + 'm11 空灵', tip: '加11音', iv: [0, 7, 15, 17, 19] }
      ];
    } else if (q === 'maj7') {
      advSpecs = [
        { name: rootName + 'maj9 都市', tip: '加9音', iv: [0, 7, 11, 14, 16] },
        { name: rootName + 'maj13 R&B', tip: '加6/9音', iv: [0, 11, 16, 21, 26] }
      ];
    } else if (q === 'm7') {
      advSpecs = [
        { name: rootName + 'm9 柔和', tip: '加9音', iv: [0, 7, 10, 14, 15] },
        { name: rootName + 'm11 现代', tip: '四度堆叠', iv: [0, 10, 15, 17, 19] }
      ];
    } else if (q === '7') {
      advSpecs = [
        { name: rootName + '13 丝滑属十三', tip: '爵士/流行', iv: [0, 10, 16, 21, 26] },
        { name: rootName + '7♭9♭13 变化属', tip: '强力解决', iv: [0, 10, 16, 20, 25] }
      ];
    } else if (q === 'sus4' || q === '7sus4') {
      advSpecs = [
        { name: rootName + '9sus4 高级悬空', tip: '加9音', iv: [0, 7, 10, 14, 17] }
      ];
    } else if (q === 'm7b5') {
      advSpecs = [
        { name: rootName + 'm11b5 深邃', tip: '加11音', iv: [0, 10, 15, 18, 29] }
      ];
    }

    var mapSpec = function (sp) {
      var midis = makeVoicingMidis(rootPc, sp.iv);
      var notes = midis.map(function (m) { return t[((m % 12) + 12) % 12]; });
      return { name: sp.name, tip: sp.tip, midis: midis, notes: notes };
    };

    return {
      knowledge: knowledge,
      voicings: specs.map(mapSpec),
      advanced: advSpecs.map(mapSpec)
    };
  }

  var API = {
    parseNotes: parseNotes,
    parseChordSymbol: parseChordSymbol,
    identify: identify,
    identifyPcs: identifyPcs,
    midiToNote: midiToNote,
    noteToMidi: noteToMidi,
    noteToFreq: noteToFreq,
    analyzeKey: analyzeKey,
    degreeOf: degreeOf,
    degreeInfoOf: degreeInfoOf,
    diatonicTriadQuality: diatonicTriadQuality,
    diatonicSeventhQuality: diatonicSeventhQuality,
    diatonicTriadName: diatonicTriadName,
    diatonicSeventhName: diatonicSeventhName,
    spellTable: spellTable,
    buildVoicing: buildVoicing,
    getChordVoicings: getChordVoicings,
    TEMPLATES: TEMPLATES,
    SCALES: SCALES,
    EXTRA_LABEL: EXTRA_LABEL,
    SHARP: SHARP,
    FLAT: FLAT
  };

  if (typeof module === 'object' && module.exports) module.exports = API;
  else global.ChordCore = API;

})(typeof globalThis !== 'undefined' ? globalThis : this);
