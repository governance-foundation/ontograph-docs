/* Interactive class diagrams for the research page.
 *
 * Progressive enhancement of each static diagram (<img>, kept for no-JS and print).
 * Content (class names, stereotypes, relation labels, multiplicities) is read from the
 * published OntoUML JSON; geometry from the generator's <slug>.layout.json, which records
 * the SHA-256 of the model it was laid out for. If the hashes or ids do not match, the
 * static diagram stays. gUFO typing in the details panel is read from the projected
 * Turtle. No third-party code.
 */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var GUFO = 'http://purl.org/nemo/gufo#';
  var RDF_TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type';
  var RDFS = 'http://www.w3.org/2000/01/rdf-schema#';
  var OWL_CLASS = 'http://www.w3.org/2002/07/owl#Class';
  var LABEL_LINE = 13, LABEL_PAD = 3;
  var MIN_SCALE = 0.4, MAX_SCALE = 5;

  function el(name, attrs, parent) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function html(tag, attrs, text, parent) {
    var e = document.createElement(tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function labelOf(v) {
    if (v == null) return '';
    if (typeof v === 'string') return v;
    if (typeof v === 'object') { if (v.en) return v.en; for (var k in v) return v[k] || ''; }
    return String(v);
  }

  /* Same reading of the OntoUML JSON as the generator. */
  function parse(model) {
    var els = {}, classes = [], gens = [], gsets = [], rels = [];
    (model.elements || []).forEach(function (e) { if (e.id) els[e.id] = e; });
    Object.keys(els).forEach(function (id) {
      var e = els[id];
      if (e.type === 'Class') classes.push(e);
      else if (e.type === 'Generalization') gens.push(e);
      else if (e.type === 'GeneralizationSet') gsets.push(e);
      else if (e.type === 'BinaryRelation') {
        var ends = (e.properties || []).map(function (pid) { return els[pid]; }).filter(Boolean).map(function (p) {
          return { id: p.id, name: labelOf(p.name), type: p.propertyType, card: p.cardinality, agg: p.aggregationKind || 'NONE' };
        });
        if (ends.length === 2 && ends[0].type && ends[1].type) {
          rels.push({ id: e.id, name: labelOf(e.name), stereotype: e.stereotype || '', ends: ends });
        }
      }
    });
    return { classes: classes, gens: gens, gsets: gsets, rels: rels, els: els };
  }
  function relLines(rel) {
    var s = rel.stereotype, n = rel.name;
    if (s && n && n.toLowerCase() !== s.toLowerCase()) return ['\u00ab' + s + '\u00bb', n];
    if (s) return ['\u00ab' + s + '\u00bb'];
    return n ? [n] : [];
  }
  function wholeEnd(rel) {
    for (var i = 0; i < 2; i++) if (rel.ends[i].agg === 'COMPOSITE' || rel.ends[i].agg === 'SHARED') return i;
    return -1;
  }

  /* Attribute and literal lines per class, and (owner, type) attribute links; same reading as the generator. */
  function membersOf(m) {
    var ids = {}, lines = {}, links = [];
    m.classes.forEach(function (c) { ids[c.id] = true; });
    m.classes.forEach(function (c) {
      var out = [];
      (c.properties || []).forEach(function (pid) {
        var p = m.els[pid];
        if (!p || !labelOf(p.name)) return;
        var t = m.els[p.propertyType], tname = t ? labelOf(t.name) : '';
        out.push(labelOf(p.name) + (tname ? ' : ' + tname : '') + (p.cardinality ? ' [' + p.cardinality + ']' : ''));
        if (ids[p.propertyType] && p.propertyType !== c.id && !links.some(function (l) { return l[0] === c.id && l[1] === p.propertyType; })) links.push([c.id, p.propertyType]);
      });
      (c.literals || []).forEach(function (lid) {
        var l = m.els[lid];
        if (l && labelOf(l.name)) out.push(labelOf(l.name));
      });
      lines[c.id] = out;
    });
    return { lines: lines, links: links };
  }
  function gsetConstraint(gs) {
    var parts = [];
    if (gs.isDisjoint === true) parts.push('disjoint'); else if (gs.isDisjoint === false) parts.push('overlapping');
    if (gs.isComplete === true) parts.push('complete'); else if (gs.isComplete === false) parts.push('incomplete');
    return parts.length ? '{' + parts.join(', ') + '}' : '';
  }
  function gsetLines(gs) {
    var out = [];
    if (labelOf(gs.name)) out.push(labelOf(gs.name));
    if (gsetConstraint(gs)) out.push(gsetConstraint(gs));
    return out;
  }
  /* Generalization sets whose members are all drawn and share one general. */
  function drawnGsets(m) {
    var ids = {}, byId = {}, out = [];
    m.classes.forEach(function (c) { ids[c.id] = true; });
    m.gens.forEach(function (g) { byId[g.id] = g; });
    m.gsets.forEach(function (gs) {
      var members = (gs.generalizations || []).map(function (i) { return byId[i]; }).filter(Boolean);
      if (!members.length || members.some(function (g) { return !ids[g.specific] || !ids[g.general]; })) return;
      out.push({ gs: gs, members: members, general: members[0].general });
    });
    return out;
  }

  function sha256hex(buf) {
    return crypto.subtle.digest('SHA-256', buf).then(function (d) {
      return Array.prototype.map.call(new Uint8Array(d), function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
    });
  }

  /* N-Triples-style projected Turtle: subject, predicate, object per line. */
  function parseTriples(text) {
    var out = [], re = /^<([^>]+)>\s+<([^>]+)>\s+(?:<([^>]+)>|"((?:[^"\\]|\\.)*)"(?:@[\w-]+|\^\^<[^>]+>)?)\s*\.\s*$/;
    text.split(/\r?\n/).forEach(function (line) {
      var m = re.exec(line);
      if (m) out.push({ s: m[1], p: m[2], o: m[3] || null, lit: m[3] ? null : m[4] });
    });
    return out;
  }
  function curie(iri, labels) {
    if (iri.indexOf(GUFO) === 0) return 'gufo:' + iri.slice(GUFO.length);
    if (labels[iri]) return labels[iri];
    return iri.replace(/^.*[#/]/, '');
  }
  function gufoTyping(triples, name, isClass) {
    var labels = {}, candidates = [];
    triples.forEach(function (t) { if (t.p === RDFS + 'label' && t.lit != null) labels[t.s] = t.lit; });
    Object.keys(labels).forEach(function (s) { if (labels[s] === name) candidates.push(s); });
    var subject = candidates.filter(function (s) {
      return triples.some(function (t) { return t.s === s && t.p === RDF_TYPE && (isClass ? t.o === OWL_CLASS : /ObjectProperty$/.test(t.o || '')); });
    })[0];
    if (!subject) return null;
    var types = [], supers = [];
    triples.forEach(function (t) {
      if (t.s !== subject || !t.o) return;
      if (t.p === RDF_TYPE && t.o.indexOf(GUFO) === 0) types.push(curie(t.o, labels));
      if (t.p === RDFS + (isClass ? 'subClassOf' : 'subPropertyOf')) supers.push(curie(t.o, labels));
    });
    return { iri: subject, types: types, supers: supers };
  }

  function Diagram(card, slug) {
    this.card = card;
    this.slug = slug;
    this.figure = card.querySelector('figure');
    this.img = this.figure.querySelector('img');
    var script = document.currentScript || document.querySelector('script[src*="classdiag.js"]');
    this.base = new URL('diagrams/', script ? script.src : document.baseURI).href;
  }

  Diagram.prototype.load = function () {
    var self = this;
    return fetch(this.base + this.slug + '.layout.json').then(function (r) {
      if (!r.ok) throw new Error('layout ' + r.status);
      return r.json();
    }).then(function (lay) {
      self.lay = lay;
      self.modelUrl = new URL(lay.model, new URL(self.base, document.baseURI)).href;
      return fetch(self.modelUrl);
    }).then(function (r) {
      if (!r.ok) throw new Error('model ' + r.status);
      return r.arrayBuffer();
    }).then(function (buf) {
      return sha256hex(buf).then(function (hex) {
        if (hex !== self.lay.model_sha256) throw new Error('layout was made for a different model');
        self.model = parse(JSON.parse(new TextDecoder('utf-8').decode(buf)));
        self.check();
        self.render();
      });
    });
  };

  Diagram.prototype.check = function () {
    var m = this.model, lay = this.lay, ids = {};
    m.classes.forEach(function (c) { ids[c.id] = true; if (!lay.nodes[c.id]) throw new Error('no layout for ' + c.id); });
    if (Object.keys(lay.nodes).length !== m.classes.length) throw new Error('node count');
    var rel = {}, gen = {}, sets = {}, attr = {}, expected = 0, jun = lay.junctions || {};
    this.mem = membersOf(m);
    m.rels.forEach(function (r) { if (ids[r.ends[0].type] && ids[r.ends[1].type]) { rel[r.id] = r; expected++; } });
    m.gens.forEach(function (g) { if (ids[g.specific] && ids[g.general]) { gen[g.id] = g; expected++; } });
    drawnGsets(m).forEach(function (s) { sets[s.gs.id] = s; expected += 1 + (ids[s.gs.categorizer] ? 1 : 0); });
    this.mem.links.forEach(function (l) { attr['attribute:' + l[0] + '>' + l[1]] = l; expected++; });
    if (Object.keys(jun).length !== Object.keys(sets).length) throw new Error('junction count');
    Object.keys(jun).forEach(function (id) { if (!sets[id]) throw new Error('unknown junction ' + id); });
    if (lay.edges.length !== expected) throw new Error('edge count');
    lay.edges.forEach(function (e) {
      var ok = e.kind === 'relation' ? rel[e.id] : e.kind === 'generalization' ? gen[e.id]
        : e.kind === 'generalization-set' ? sets[e.id.slice(5)] : e.kind === 'categorizer' ? sets[e.id.slice(12)]
        : e.kind === 'attribute' ? attr[e.id] : null;
      if (!ok) throw new Error('unknown edge ' + e.id);
    });
    this.relById = rel;
    this.genById = gen;
    this.setById = sets;
  };

  Diagram.prototype.render = function () {
    var self = this, lay = this.lay, m = this.model;
    var title = this.card.querySelector('.diagram-title');
    var desc = this.card.querySelector('.diagram-desc');
    var wrap = html('div', { 'class': 'cd-live' });
    var bar = html('div', { 'class': 'cd-toolbar', role: 'toolbar', 'aria-label': 'Diagram controls' }, null, wrap);
    var mk = function (label, text, fn) {
      var b = html('button', { type: 'button', 'class': 'cd-btn', 'aria-label': label, title: label }, text, bar);
      b.addEventListener('click', fn);
      return b;
    };
    mk('Zoom in', '+', function () { self.zoomBy(1.25); });
    mk('Zoom out', '\u2212', function () { self.zoomBy(0.8); });
    mk('Fit to view', 'Fit', function () { self.fit(); });
    mk('Reset layout', 'Reset layout', function () { self.resetLayout(); });
    html('span', { 'class': 'cd-hint' }, 'Drag to pan \u00b7 Ctrl + scroll or pinch to zoom \u00b7 drag a class to move it \u00b7 Tab to a class, Enter for details, arrows to move', bar);

    var altId = 'cda-' + this.slug;
    html('p', { 'class': 'visually-hidden', id: altId }, this.img.getAttribute('alt'), wrap);
    var stage = html('div', { 'class': 'cd-stage' }, null, wrap);
    var svg = el('svg', {
      'class': 'cd-svg', viewBox: '0 0 ' + lay.width + ' ' + lay.height, role: 'group',
      'aria-roledescription': 'interactive class diagram',
      'aria-labelledby': title ? title.id : '', 'aria-describedby': (desc ? desc.id + ' ' : '') + altId
    }, stage);
    svg.style.aspectRatio = lay.width + ' / ' + lay.height;
    var defs = el('defs', {}, svg);
    var mid = 'cdgen-' + this.slug;
    var mk2 = el('marker', { id: mid, markerWidth: 12, markerHeight: 10, refX: 12, refY: 5, orient: 'auto', markerUnits: 'userSpaceOnUse' }, defs);
    el('path', { d: 'M0,0 L12,5 L0,10 Z', 'class': 'cd-gen-head' }, mk2);
    el('rect', { 'class': 'cd-bg', x: -5000, y: -5000, width: 10000 + lay.width, height: 10000 + lay.height }, svg);
    this.gEdges = el('g', { 'class': 'cd-edges' }, svg);
    this.gLabels = el('g', { 'class': 'cd-labels' }, svg);
    this.gNodes = el('g', { 'class': 'cd-nodes' }, svg);
    this.svg = svg;
    this.markerId = mid;

    this.nodes = {};
    this.edges = [];
    this.incident = {};
    m.classes.forEach(function (c) {
      var n = lay.nodes[c.id];
      var name = labelOf(c.name) || c.id, stereo = c.stereotype || '';
      var g = el('g', {
        'class': 'cd-node', tabindex: 0, role: 'button', 'aria-pressed': 'false',
        'aria-label': (stereo ? '\u00ab' + stereo + '\u00bb ' : '') + name
      }, self.gNodes);
      var rect = el('rect', { rx: 5, width: n.w, height: n.h, 'class': 'cd-box' }, g);
      var t1, t2;
      if (stereo) {
        t1 = el('text', { 'class': 'cd-stereo', 'text-anchor': 'middle', x: n.w / 2, y: 20 }, g); t1.textContent = '\u00ab' + stereo + '\u00bb';
        t2 = el('text', { 'class': 'cd-name', 'text-anchor': 'middle', x: n.w / 2, y: 38 }, g); t2.textContent = name;
      } else {
        t2 = el('text', { 'class': 'cd-name', 'text-anchor': 'middle', x: n.w / 2, y: 32 }, g); t2.textContent = name;
      }
      var mlines = self.mem.lines[c.id] || [];
      if (mlines.length) {
        el('line', { 'class': 'cd-compartment', x1: 0, y1: 52, x2: n.w, y2: 52 }, g);
        mlines.forEach(function (line, i) {
          var tm = el('text', { 'class': 'cd-member', x: 10, y: 70 + 15 * i }, g); tm.textContent = line;
        });
      }
      self.nodes[c.id] = { id: c.id, cls: c, g: g, rect: rect, x: n.x, y: n.y, w: n.w, h: n.h, x0: n.x, y0: n.y };
      self.incident[c.id] = [];
      self.placeNode(self.nodes[c.id]);
    });
    Object.keys(lay.junctions || {}).forEach(function (jid) {
      var j = lay.junctions[jid];
      var g = el('g', { 'class': 'cd-junction' }, self.gNodes);
      el('circle', { 'class': 'cd-junction-dot', cx: j.w / 2, cy: j.h / 2, r: 3.5 }, g);
      self.nodes[jid] = { id: jid, junction: true, g: g, x: j.x, y: j.y, w: j.w, h: j.h, x0: j.x, y0: j.y };
      self.incident[jid] = [];
      self.placeNode(self.nodes[jid]);
    });
    lay.edges.forEach(function (e) {
      var ed = { id: e.id, kind: e.kind, source: e.source, target: e.target, points0: e.points.map(function (p) { return p.slice(); }), labels0: e.labels };
      ed.g = el('g', { 'class': 'cd-edge cd-' + e.kind }, self.gEdges);
      ed.line = el('polyline', { 'class': 'cd-line' }, ed.g);
      if (e.kind === 'generalization' || e.kind === 'generalization-set') {
        if (!(lay.junctions && lay.junctions[e.target])) ed.line.setAttribute('marker-end', 'url(#' + mid + ')');
        if (e.kind === 'generalization-set' && e.labels.name) ed.lab = { name: self.makeLabel(gsetLines(self.setById[e.id.slice(5)].gs), 'cd-label', ed) };
      } else if (e.kind === 'categorizer' || e.kind === 'attribute') {
        if (e.labels.name) ed.lab = { name: self.makeLabel(['\u00abcategorizer\u00bb'], 'cd-label', ed) };
      } else {
        ed.rel = self.relById[e.id];
        var w = wholeEnd(ed.rel);
        if (w >= 0) ed.diamond = el('polygon', { 'class': ed.rel.ends[w].agg === 'COMPOSITE' ? 'cd-diamond cd-filled' : 'cd-diamond' }, ed.g);
        ed.lab = {};
        var lines = relLines(ed.rel);
        if (lines.length && e.labels.name) ed.lab.name = self.makeLabel(lines, 'cd-label', ed);
        ed.rel.ends.forEach(function (end) {
          if (end.card && e.labels[end.id]) ed.lab[end.id] = self.makeLabel([String(end.card)], 'cd-card', ed);
        });
      }
      self.edges.push(ed);
      self.incident[e.source].push(ed);
      if (e.target !== e.source) self.incident[e.target].push(ed);
      self.resetEdge(ed);
    });

    this.panel = html('div', { 'class': 'cd-panel', 'aria-live': 'polite' }, null, wrap);
    html('p', { 'class': 'cd-panel-empty' }, 'Select a class to see its stereotype, gUFO typing and relations.', this.panel);

    this.figure.insertBefore(wrap, this.img);
    this.figure.classList.add('cd-has-live');
    this.view = { x: 0, y: 0, w: lay.width, h: lay.height };
    this.applyView();
    this.bind();
  };

  Diagram.prototype.makeLabel = function (lines, cls, ed) {
    var g = el('g', { 'class': cls + ' cd-edge-label' }, this.gLabels);
    var r = el('rect', { rx: 2, 'class': 'cd-halo' }, g);
    var ts = lines.map(function (line) { var t = el('text', { 'text-anchor': 'middle' }, g); t.textContent = line; return t; });
    return { g: g, rect: r, texts: ts, edge: ed };
  };
  Diagram.prototype.placeLabel = function (lab, box) {
    lab.rect.setAttribute('x', box.x); lab.rect.setAttribute('y', box.y);
    lab.rect.setAttribute('width', box.w); lab.rect.setAttribute('height', box.h);
    lab.texts.forEach(function (t, i) {
      t.setAttribute('x', box.x + box.w / 2);
      t.setAttribute('y', box.y + LABEL_PAD / 2 + LABEL_LINE * (i + 1) - 3);
    });
  };
  Diagram.prototype.placeNode = function (n) {
    n.g.setAttribute('transform', 'translate(' + n.x + ',' + n.y + ')');
  };
  Diagram.prototype.drawLine = function (ed, pts) {
    ed.points = pts;
    ed.line.setAttribute('points', pts.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join(' '));
    if (ed.diamond) {
      var a = pts[pts.length - 1], b = pts[pts.length - 2];
      var dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L, px = -uy, py = ux, s = 6;
      var q = [[a[0], a[1]], [a[0] + ux * s + px * s * 0.7, a[1] + uy * s + py * s * 0.7], [a[0] + ux * 2 * s, a[1] + uy * 2 * s], [a[0] + ux * s - px * s * 0.7, a[1] + uy * s - py * s * 0.7]];
      ed.diamond.setAttribute('points', q.map(function (p) { return p[0].toFixed(1) + ',' + p[1].toFixed(1); }).join(' '));
    }
  };
  Diagram.prototype.resetEdge = function (ed) {
    var s = this.nodes[ed.source], t = this.nodes[ed.target];
    var dx = 0, dy = 0;
    if (ed.source === ed.target) { dx = s.x - s.x0; dy = s.y - s.y0; }
    this.drawLine(ed, ed.points0.map(function (p) { return [p[0] + dx, p[1] + dy]; }));
    if (ed.lab) for (var k in ed.lab) {
      var b = ed.labels0[k];
      this.placeLabel(ed.lab[k], { x: b.x + dx, y: b.y + dy, w: b.w, h: b.h });
    }
  };
  function clip(n, tx, ty) {
    var cx = n.x + n.w / 2, cy = n.y + n.h / 2, dx = tx - cx, dy = ty - cy;
    if (!dx && !dy) return [cx, cy];
    var sx = dx ? (n.w / 2) / Math.abs(dx) : Infinity, sy = dy ? (n.h / 2) / Math.abs(dy) : Infinity, k = Math.min(sx, sy);
    return [cx + dx * k, cy + dy * k];
  }
  /* After a drag: straight edge between the two boxes, labels on it. */
  Diagram.prototype.rerouteEdge = function (ed) {
    if (ed.source === ed.target) return this.resetEdge(ed);
    var s = this.nodes[ed.source], t = this.nodes[ed.target];
    var a = clip(s, t.x + t.w / 2, t.y + t.h / 2), b = clip(t, s.x + s.w / 2, s.y + s.h / 2);
    this.drawLine(ed, [a, b]);
    if (!ed.lab) return;
    var dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L;
    for (var k in ed.lab) {
      var b0 = ed.labels0[k], cx, cy;
      if (k === 'name') { cx = (a[0] + b[0]) / 2; cy = (a[1] + b[1]) / 2; }
      else {
        var atSource = ed.rel.ends.some(function (e) { return e.id === k && e.type === ed.source; });
        var p = atSource ? a : b, sign = atSource ? 1 : -1, off = 14 + b0.w / 2;
        cx = p[0] + sign * ux * off - uy * 10; cy = p[1] + sign * uy * off + ux * 10;
      }
      this.placeLabel(ed.lab[k], { x: cx - b0.w / 2, y: cy - b0.h / 2, w: b0.w, h: b0.h });
    }
  };
  Diagram.prototype.resetLayout = function () {
    var self = this;
    Object.keys(this.nodes).forEach(function (id) { var n = self.nodes[id]; n.x = n.x0; n.y = n.y0; self.placeNode(n); });
    this.edges.forEach(function (ed) { self.resetEdge(ed); });
    this.fit();
  };

  Diagram.prototype.applyView = function () {
    var v = this.view;
    this.svg.setAttribute('viewBox', v.x.toFixed(1) + ' ' + v.y.toFixed(1) + ' ' + v.w.toFixed(1) + ' ' + v.h.toFixed(1));
  };
  Diagram.prototype.fit = function () {
    this.view = { x: 0, y: 0, w: this.lay.width, h: this.lay.height };
    this.applyView();
  };
  Diagram.prototype.zoomBy = function (f, cx, cy) {
    var v = this.view, scale = this.lay.width / v.w;
    var ns = Math.max(MIN_SCALE, Math.min(MAX_SCALE, scale * f));
    f = ns / scale;
    if (cx == null) { cx = v.x + v.w / 2; cy = v.y + v.h / 2; }
    this.view = { x: cx - (cx - v.x) / f, y: cy - (cy - v.y) / f, w: v.w / f, h: v.h / f };
    this.applyView();
  };
  Diagram.prototype.toSvg = function (clientX, clientY) {
    var r = this.svg.getBoundingClientRect(), v = this.view;
    var s = Math.min(r.width / v.w, r.height / v.h);
    var ox = (r.width - v.w * s) / 2, oy = (r.height - v.h * s) / 2;
    return [v.x + (clientX - r.left - ox) / s, v.y + (clientY - r.top - oy) / s, s];
  };

  Diagram.prototype.highlight = function (id, on) {
    var self = this;
    this.svg.classList.toggle('cd-hl', !!on);
    Object.keys(this.nodes).forEach(function (k) { self.nodes[k].g.classList.remove('is-on'); });
    this.edges.forEach(function (ed) {
      ed.g.classList.remove('is-on');
      if (ed.lab) for (var k in ed.lab) ed.lab[k].g.classList.remove('is-on');
    });
    if (!on) return;
    this.nodes[id].g.classList.add('is-on');
    var mark = function (ed) {
      ed.g.classList.add('is-on');
      if (ed.lab) for (var k in ed.lab) ed.lab[k].g.classList.add('is-on');
      self.nodes[ed.source].g.classList.add('is-on');
      self.nodes[ed.target].g.classList.add('is-on');
    };
    this.incident[id].forEach(function (ed) {
      mark(ed);
      [ed.source, ed.target].forEach(function (j) { if (self.nodes[j].junction) self.incident[j].forEach(mark); });
    });
  };
  Diagram.prototype.select = function (id) {
    var self = this;
    if (this.selected) this.nodes[this.selected].g.setAttribute('aria-pressed', 'false');
    this.selected = id || null;
    if (id) this.nodes[id].g.setAttribute('aria-pressed', 'true');
    this.highlight(id, !!id);
    this.showPanel(id);
  };

  Diagram.prototype.triples = function () {
    if (!this._triples) {
      var url = new URL('../outputs/' + this.slug + '.ttl', this.modelUrl.replace(/[^/]+\/model\.json$/, '')).href;
      this.ttlUrl = url;
      this._triples = fetch(url).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(parseTriples);
    }
    return this._triples;
  };

  Diagram.prototype.showPanel = function (id) {
    var self = this, p = this.panel;
    p.textContent = '';
    if (!id) { html('p', { 'class': 'cd-panel-empty' }, 'Select a class to see its stereotype, gUFO typing and relations.', p); return; }
    var n = this.nodes[id], c = n.cls, name = labelOf(c.name) || c.id;
    var names = {};
    this.model.classes.forEach(function (k) { names[k.id] = labelOf(k.name) || k.id; });
    var h = html('h4', {}, null, p);
    if (c.stereotype) html('span', { 'class': 'cd-p-stereo' }, '\u00ab' + c.stereotype + '\u00bb ', h);
    h.appendChild(document.createTextNode(name));
    var dl = html('dl', {}, null, p);
    var typing = html('dd', {}, 'Reading the projected Turtle\u2026');
    html('dt', {}, 'gUFO typing (projected output)', dl); dl.appendChild(typing);
    var sup = this.model.gens.filter(function (g) { return g.specific === id && names[g.general]; }).map(function (g) { return names[g.general]; });
    var sub = this.model.gens.filter(function (g) { return g.general === id && names[g.specific]; }).map(function (g) { return names[g.specific]; });
    if (sup.length) { html('dt', {}, 'Specialises', dl); html('dd', {}, sup.join(', '), dl); }
    if (sub.length) { html('dt', {}, 'Specialised by', dl); html('dd', {}, sub.join(', '), dl); }
    var mlines = this.mem.lines[id] || [];
    if (mlines.length) {
      html('dt', {}, c.stereotype === 'enumeration' ? 'Literals' : 'Attributes', dl);
      var mdd = html('dd', {}, null, dl), mul = html('ul', {}, null, mdd);
      mlines.forEach(function (line) { html('li', {}, line, mul); });
    }
    var inSets = drawnGsets(this.model).filter(function (s) {
      return s.general === id || s.members.some(function (g) { return g.specific === id; });
    });
    if (inSets.length) {
      html('dt', {}, 'Generalization sets', dl);
      var sdd = html('dd', {}, null, dl), sul = html('ul', {}, null, sdd);
      inSets.forEach(function (s) {
        var text = (gsetLines(s.gs).join(' ') || 'unnamed set') + ': ' + s.members.map(function (g) { return names[g.specific]; }).join(', ') + ' specialise ' + names[s.general];
        if (names[s.gs.categorizer]) text += '; categorizer ' + names[s.gs.categorizer];
        html('li', {}, text + '.', sul);
      });
    }
    var rels = this.incident[id].filter(function (ed) { return ed.kind === 'relation'; });
    html('dt', {}, 'Relations', dl);
    var dd = html('dd', {}, null, dl);
    if (!rels.length) dd.textContent = 'none drawn';
    else {
      var ul = html('ul', {}, null, dd);
      rels.forEach(function (ed) {
        var r = ed.rel, here = r.ends[0].type === id ? r.ends[0] : r.ends[1], other = here === r.ends[0] ? r.ends[1] : r.ends[0];
        var w = wholeEnd(r), label = relLines(r).join(' ') || 'unnamed relation';
        var role = r.ends[0].type === r.ends[1].type ? ' (with itself)' : (w < 0 ? '' : (r.ends[w] === other ? ' (whole)' : ' (part)'));
        var li = html('li', {}, label + ' \u2014 ' + names[other.type] + role + '. ', ul);
        html('span', { 'class': 'cd-p-card' }, 'Multiplicity at ' + names[here.type] + ': ' + (here.card || 'not stated') +
          '; at ' + names[other.type] + ': ' + (other.card || 'not stated') + '.', li);
      });
    }
    this.triples().then(function (triples) {
      if (self.selected !== id) return;
      var t = gufoTyping(triples, name, true);
      if (!t) { typing.textContent = 'not found in the projected Turtle'; return; }
      typing.textContent = '';
      var parts = [];
      if (t.types.length) parts.push('rdf:type ' + t.types.join(', '));
      if (t.supers.length) parts.push('rdfs:subClassOf ' + t.supers.join(', '));
      typing.appendChild(document.createTextNode((parts.join('; ') || 'no gUFO type asserted') + ' '));
      var a = html('a', { href: self.ttlUrl }, 'Turtle', typing);
      a.setAttribute('aria-label', 'Projected Turtle for ' + self.slug);
    }).catch(function () { typing.textContent = 'projected Turtle not available'; });
  };

  Diagram.prototype.bind = function () {
    var self = this, svg = this.svg, pointers = {}, drag = null, pinch = null;
    Object.keys(this.nodes).forEach(function (id) {
      var n = self.nodes[id];
      if (n.junction) return;
      n.g.addEventListener('pointerenter', function () { if (!drag && !self.selected) self.highlight(id, true); });
      n.g.addEventListener('pointerleave', function () { if (!drag && !self.selected) self.highlight(id, false); });
      n.g.addEventListener('focus', function () { if (!self.selected) self.highlight(id, true); });
      n.g.addEventListener('blur', function () { if (!self.selected) self.highlight(id, false); });
      n.g.addEventListener('keydown', function (e) {
        var step = e.shiftKey ? 32 : 8, d = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); self.select(self.selected === id ? null : id); }
        else if (d) { e.preventDefault(); self.moveNode(id, d[0], d[1]); if (self.selected !== id) self.select(id); }
      });
    });
    svg.addEventListener('keydown', function (e) {
      if (e.key === '+' || e.key === '=') { self.zoomBy(1.25); e.preventDefault(); }
      else if (e.key === '-' || e.key === '_') { self.zoomBy(0.8); e.preventDefault(); }
      else if (e.key === '0') { self.fit(); e.preventDefault(); }
      else if (e.key === 'Escape' && self.selected) { self.select(null); }
    });
    svg.addEventListener('wheel', function (e) {
      if (!(e.ctrlKey || e.metaKey)) return; // plain scrolling keeps scrolling the page
      e.preventDefault();
      var p = self.toSvg(e.clientX, e.clientY);
      self.zoomBy(Math.exp(-e.deltaY * 0.002), p[0], p[1]);
    }, { passive: false });
    svg.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 && e.pointerType === 'mouse') return;
      pointers[e.pointerId] = [e.clientX, e.clientY];
      var ids = Object.keys(pointers);
      if (ids.length === 2) {
        drag = null;
        var a = pointers[ids[0]], b = pointers[ids[1]];
        pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), m: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] };
        return;
      }
      var g = e.target.closest ? e.target.closest('.cd-node') : null;
      var id = g && Object.keys(self.nodes).filter(function (k) { return self.nodes[k].g === g; })[0];
      var p = self.toSvg(e.clientX, e.clientY);
      drag = { id: id || null, last: p, moved: false, start: [e.clientX, e.clientY] };
      svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener('pointermove', function (e) {
      if (!(e.pointerId in pointers)) return;
      pointers[e.pointerId] = [e.clientX, e.clientY];
      var ids = Object.keys(pointers);
      if (pinch && ids.length === 2) {
        var a = pointers[ids[0]], b = pointers[ids[1]], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        var m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], c = self.toSvg(m[0], m[1]), s = c[2];
        self.view.x -= (m[0] - pinch.m[0]) / s; self.view.y -= (m[1] - pinch.m[1]) / s;
        self.zoomBy(d / pinch.d, c[0], c[1]);
        pinch = { d: d, m: m };
        return;
      }
      if (!drag) return;
      if (!drag.moved && Math.hypot(e.clientX - drag.start[0], e.clientY - drag.start[1]) < 4) return;
      drag.moved = true;
      var p = self.toSvg(e.clientX, e.clientY);
      if (drag.id) { self.moveNode(drag.id, p[0] - drag.last[0], p[1] - drag.last[1]); drag.last = p; }
      else { self.view.x -= p[0] - drag.last[0]; self.view.y -= p[1] - drag.last[1]; self.applyView(); }
    });
    var end = function (e) {
      if (!(e.pointerId in pointers)) return;
      delete pointers[e.pointerId];
      if (pinch) { if (Object.keys(pointers).length < 2) pinch = null; drag = null; return; }
      if (drag && !drag.moved && e.type === 'pointerup') {
        if (drag.id) { self.select(self.selected === drag.id ? null : drag.id); self.nodes[drag.id].g.focus({ preventScroll: true }); }
        else self.select(null);
      }
      drag = null;
    };
    svg.addEventListener('pointerup', end);
    svg.addEventListener('pointercancel', end);
  };
  Diagram.prototype.moveNode = function (id, dx, dy) {
    var self = this, n = this.nodes[id];
    n.x += dx; n.y += dy;
    this.placeNode(n);
    this.incident[id].forEach(function (ed) { self.rerouteEdge(ed); });
  };

  function init() {
    var cards = document.querySelectorAll('.diagram-card[data-classdiag]');
    if (!cards.length || !window.fetch || !window.crypto || !crypto.subtle || !window.URL || !window.TextDecoder) return;
    var start = function (card) {
      var d = new Diagram(card, card.getAttribute('data-classdiag'));
      d.load().catch(function (err) {
        // keep the static diagram
        if (window.console) console.warn('class diagram ' + d.slug + ' stays static: ' + err.message);
      });
    };
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { if (en.isIntersecting) { io.unobserve(en.target); start(en.target); } });
      }, { rootMargin: '400px 0px' });
      Array.prototype.forEach.call(cards, function (c) { io.observe(c); });
    } else Array.prototype.forEach.call(cards, start);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
