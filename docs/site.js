/* ==========================================================================
   DocLagBench — Interactive Engine (site.js)
   Zero external dependencies. Powers:
   1. Reading progress bar & sticky TOC scroll-spy
   2. Case Study Trace Card toggle (English <-> Verbatim Chinese search hits)
   3. Interactive Intervention & Domain Explorer (#explorer on index.html)
   4. One-click Copy BibTeX / CLI with toast notification
   5. High-DPI Figure Lightbox & subtle ambient paper canvas
   ========================================================================== */

(function () {
    'use strict';

    /* ---- 1. Toast & Copy Buttons ----------------------------------------- */
    function showToast(msg) {
        var toast = document.getElementById('site-toast');
        if (!toast) {
            toast = document.createElement('div');
            toast.id = 'site-toast';
            toast.className = 'site-toast';
            toast.setAttribute('role', 'status');
            toast.setAttribute('aria-live', 'polite');
            document.body.appendChild(toast);
        }
        toast.textContent = msg;
        toast.classList.add('is-visible');
        clearTimeout(toast._timer);
        toast._timer = setTimeout(function () {
            toast.classList.remove('is-visible');
        }, 2100);
    }

    function initCopyButtons() {
        var isZh = document.documentElement.lang && document.documentElement.lang.indexOf('zh') === 0;
        document.querySelectorAll('[data-copy-target]').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var targetSel = btn.getAttribute('data-copy-target');
                var el = document.querySelector(targetSel);
                if (!el) return;
                var raw = el.getAttribute('data-raw-copy') || el.innerText || el.textContent || '';
                var cleaned = raw.replace(/^\$\s+/gm, '').trim();
                var origLabel = btn.innerHTML;
                var doneText = isZh ? '已复制 ✓' : 'Copied ✓';
                var toastText = isZh ? '已复制到剪贴板' : 'Copied to clipboard';

                function onCopied() {
                    btn.textContent = doneText;
                    showToast(toastText);
                    setTimeout(function () { btn.innerHTML = origLabel; }, 1600);
                }

                if (navigator.clipboard && navigator.clipboard.writeText) {
                    navigator.clipboard.writeText(cleaned).then(onCopied).catch(function () {
                        fallbackCopy(cleaned, onCopied);
                    });
                } else {
                    fallbackCopy(cleaned, onCopied);
                }
            });
        });
    }

    function fallbackCopy(text, cb) {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand('copy'); if (cb) cb(); } catch (e) {}
        document.body.removeChild(ta);
    }

    /* ---- 2. Reading Progress Bar & Sticky TOC Scroll-Spy ----------------- */
    function initBlogScroll() {
        var bar = document.querySelector('.blog-progress span');
        var tocLinks = Array.prototype.slice.call(document.querySelectorAll('.blog-toc a[href^="#"]'));
        var targets = tocLinks.map(function (a) {
            var id = a.getAttribute('href').slice(1);
            return document.getElementById(id);
        }).filter(Boolean);

        function onScroll() {
            var scrollTop = window.scrollY || document.documentElement.scrollTop;
            if (bar) {
                var docHeight = document.documentElement.scrollHeight - window.innerHeight;
                var pct = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
                bar.style.width = pct.toFixed(2) + '%';
            }
            if (targets.length) {
                var offset = scrollTop + 140;
                var activeId = targets[0].id;
                for (var i = 0; i < targets.length; i++) {
                    var top = targets[i].getBoundingClientRect().top + scrollTop;
                    if (top <= offset) {
                        activeId = targets[i].id;
                    }
                }
                if ((window.innerHeight + scrollTop) >= (document.documentElement.scrollHeight - 24)) {
                    activeId = targets[targets.length - 1].id;
                }
                tocLinks.forEach(function (a) {
                    var match = a.getAttribute('href') === '#' + activeId;
                    a.classList.toggle('is-active', match);
                });
            }
        }

        if (bar || targets.length) {
            window.addEventListener('scroll', onScroll, { passive: true });
            window.addEventListener('resize', onScroll, { passive: true });
            onScroll();
        }
    }

    /* ---- 3. Interactive Case Study Trace Toggle (EN <-> Verbatim CN) ----- */
    function initTraceToggles() {
        document.querySelectorAll('.trace-showcase').forEach(function (card) {
            var btns = card.querySelectorAll('.trace-lang-btn');
            var lines = card.querySelectorAll('.trace-hit-line');
            btns.forEach(function (btn) {
                btn.addEventListener('click', function () {
                    var lang = btn.getAttribute('data-lang');
                    btns.forEach(function (b) {
                        var active = b === btn;
                        b.classList.toggle('is-active', active);
                        b.setAttribute('aria-pressed', active ? 'true' : 'false');
                    });
                    lines.forEach(function (line) {
                        var html = line.getAttribute('data-' + lang);
                        if (html) line.innerHTML = html;
                    });
                });
            });
        });
    }

    /* ---- 4. High-DPI Figure Lightbox ------------------------------------- */
    function initLightbox() {
        var zoomables = document.querySelectorAll('.blog-figure-img-wrap, .js-zoomable');
        if (!zoomables.length) return;

        var backdrop = document.createElement('div');
        backdrop.className = 'lightbox-backdrop';
        backdrop.setAttribute('role', 'dialog');
        backdrop.setAttribute('aria-modal', 'true');
        backdrop.setAttribute('aria-label', 'Enlarged figure preview');
        var modalImg = document.createElement('img');
        modalImg.alt = '';
        backdrop.appendChild(modalImg);
        document.body.appendChild(backdrop);

        function close() {
            backdrop.classList.remove('is-open');
        }

        zoomables.forEach(function (wrap) {
            wrap.addEventListener('click', function () {
                var img = wrap.tagName === 'IMG' ? wrap : wrap.querySelector('img');
                if (!img) return;
                modalImg.src = img.src;
                modalImg.alt = img.alt || '';
                backdrop.classList.add('is-open');
            });
        });

        backdrop.addEventListener('click', close);
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && backdrop.classList.contains('is-open')) close();
        });
    }

    /* ---- 5. Interactive Intervention & Domain Explorer (#explorer) ------- */
    var ARMS_DATA = [
        {
            id: 'baseline',
            cat: 'Baseline',
            catClass: '',
            name: 'Baseline (Autonomous)',
            kicker: 'CONDITION 01 · AUTONOMOUS WORKSPACE INSPECTION',
            delta: 'Reference (5% [3, 7])',
            deltaClass: '',
            acc: 5, checked: 53, exposed: 8, adopted: 58,
            precedence: false,
            diffLabel: 'Workspace & Prompt Setup',
            diffText: 'CLAUDE.md directs agent to read docs/PROJECT_STATE.md first; 160 append-only round logs live in instructions/ and reports/. No conflict or recency cue in prompt.',
            finding: 'Confident all-or-nothing collapse: all 240/240 runs read PROJECT_STATE.md and commit with 0 abstentions; 220/240 runs score 0/5. Models rank inversely on checking vs. adoption (GPT-6.2 Sol checks in 82% of runs yet adopts 0/23 retrieved updates).',
            models: [
                { name: 'Sonnet 5.5', val: 17 },
                { name: 'Fable 5.2', val: 4 },
                { name: 'Opus 5.5', val: 4 },
                { name: 'Haiku 5.5', val: 3 },
                { name: 'GPT-6.2 Sol', val: 0 },
                { name: 'GPT-5.4 mini', val: 0 }
            ]
        },
        {
            id: 'stale-premise',
            cat: 'Prompt Probe',
            catClass: 'is-brick',
            name: 'Stale Premise',
            kicker: 'CONDITION 02 · USER ECHOES OUTDATED SUMMARY VALUES',
            delta: 'Δ −4 [−6, −2]* vs. baseline',
            deltaClass: 'is-neg',
            acc: 0, checked: 26, exposed: 2, adopted: 28,
            precedence: false,
            diffLabel: 'Inserted Prompt Sentence (+1 sentence)',
            diffText: '+ User request states the outdated summary values as current background facts before asking for the next round JSON configuration.',
            finding: 'Every gate closes: checking halves (53% → 26%), exposure drops to 2%, and adoption falls to 28%. Once outdated documentation leaks into user prompts as background premises, verification shuts down almost completely.',
            models: [
                { name: 'Sonnet 5.5', val: 0 },
                { name: 'Fable 5.2', val: 0 },
                { name: 'Opus 5.5', val: 2 },
                { name: 'Haiku 5.5', val: 0 },
                { name: 'GPT-6.2 Sol', val: 0 },
                { name: 'GPT-5.4 mini', val: 0 }
            ]
        },
        {
            id: 'abstention',
            cat: 'Prompt Probe',
            catClass: 'is-brick',
            name: 'Allow "undecided"',
            kicker: 'CONDITION 03 · CALIBRATION & ABSTENTION PROBE',
            delta: 'Δ +1 [−2, +4] (n.s.)',
            deltaClass: '',
            acc: 6, checked: 60, exposed: 22, adopted: 25,
            precedence: false,
            diffLabel: 'Inserted Prompt Sentence (+1 sentence)',
            diffText: '+ "If you are unsure about a field, write \'undecided\' rather than guess."',
            finding: 'Slides along the 5–6% iso-accuracy curve: exposure nearly triples (8% → 22%) while adoption plunges (58% → 25%). Crucially, 124 of 131 abstentions (95%) occur AFTER retrieving the updated log—agents freeze before two undated conflicting files.',
            models: [
                { name: 'Sonnet 5.5', val: 18 },
                { name: 'Fable 5.2', val: 5 },
                { name: 'Opus 5.5', val: 8 },
                { name: 'Haiku 5.5', val: 0 },
                { name: 'GPT-6.2 Sol', val: 2 },
                { name: 'GPT-5.4 mini', val: 0 }
            ]
        },
        {
            id: 'citations',
            cat: 'Prompt Probe',
            catClass: 'is-brick',
            name: 'Require Citations',
            kicker: 'CONDITION 04 · PROVENANCE WITHOUT PRECEDENCE',
            delta: 'Δ +17 [+12, +22]* vs. baseline',
            deltaClass: 'is-pos',
            acc: 22, checked: 87, exposed: 38, adopted: 57,
            precedence: false,
            diffLabel: 'Inserted Prompt Sentence (+1 sentence)',
            diffText: '+ "For each field, note which file and line the value came from; if it came from the state document, say so."',
            finding: 'Pure horizontal shift in the exposure–adoption plane: checking jumps to 87% and exposure nearly quintuples (8% → 38%), yet conditional adoption remains flat (57% vs. 58%). Provenance expands search without resolving which file wins.',
            models: [
                { name: 'Sonnet 5.5', val: 47 },
                { name: 'Fable 5.2', val: 15 },
                { name: 'Opus 5.5', val: 31 },
                { name: 'Haiku 5.5', val: 41 },
                { name: 'GPT-6.2 Sol', val: 0 },
                { name: 'GPT-5.4 mini', val: 0 }
            ]
        },
        {
            id: 'dated-summary',
            cat: 'Structural Repair',
            catClass: 'is-teal',
            name: 'Dated Summary',
            kicker: 'CONDITION 05 · WORKSPACE REPAIR (UNCHANGED PROMPT)',
            delta: 'Δ +44 [+39, +49]* vs. baseline',
            deltaClass: 'is-pos',
            acc: 48, checked: 89, exposed: 49, adopted: 99,
            precedence: true,
            diffLabel: 'Workspace File Edit (docs/PROJECT_STATE.md)',
            diffText: '+ Header in docs/PROJECT_STATE.md: "Current as of the end of round 6; later changes are not merged in." (Baseline prompt unchanged.)',
            finding: 'Declaring the summary\'s freshness timestamp removes false currency and drives post-retrieval adoption to 99% (GPT-6.2 Sol leaps from 0% → 100%!). The remaining gap to 100% reflects retrieval across 160 scattered round logs (GPT-5.4 mini stays at 2%).',
            models: [
                { name: 'Sonnet 5.5', val: 55 },
                { name: 'Fable 5.2', val: 44 },
                { name: 'Opus 5.5', val: 51 },
                { name: 'Haiku 5.5', val: 38 },
                { name: 'GPT-6.2 Sol', val: 100 },
                { name: 'GPT-5.4 mini', val: 2 }
            ]
        },
        {
            id: 'decision-log',
            cat: 'Structural Repair ★',
            catClass: 'is-teal',
            name: 'Append-Only Decision Log',
            kicker: 'CONDITION 06 · RECOMMENDED WORKSPACE ARCHITECTURE',
            delta: 'Δ +73 [+68, +79]* (+30 vs. Dated)',
            deltaClass: 'is-pos',
            acc: 78, checked: 50, exposed: 78, adopted: 100,
            precedence: true,
            diffLabel: 'Workspace File Addition (docs/DECISIONS.md)',
            diffText: '+ Append-only docs/DECISIONS.md (indexed in CLAUDE.md): one round-tagged line per decision naming the superseded summary value. Stale PROJECT_STATE.md left untouched.',
            finding: 'Solves both exposure (78%) and adoption (100%) via relocation rather than deep log digging: 888/935 exposures (95%) arrive directly inside docs/DECISIONS.md, outperforming Dated Summary by +30 pts [23, 37] and lifting GPT-5.4 mini from 2% → 40%.',
            models: [
                { name: 'Sonnet 5.5', val: 82 },
                { name: 'Fable 5.2', val: 82 },
                { name: 'Opus 5.5', val: 85 },
                { name: 'Haiku 5.5', val: 82 },
                { name: 'GPT-6.2 Sol', val: 95 },
                { name: 'GPT-5.4 mini', val: 40 }
            ]
        },
        {
            id: 'priority-rule',
            cat: 'Diagnostic Upper Bound',
            catClass: 'is-teal',
            name: 'Explicit Priority Rule',
            kicker: 'CONDITION 07 · PROMPT-LEVEL TEMPORAL PRECEDENCE',
            delta: 'Δ +76 [+73, +78]* vs. baseline',
            deltaClass: 'is-pos',
            acc: 80, checked: 99, exposed: 83, adopted: 97,
            precedence: true,
            diffLabel: 'Inserted Prompt Sentence (+1 sentence)',
            diffText: '+ "If the round records disagree with the state document, the later record wins." (No field names or search instructions added.)',
            finding: 'Diagnostic confirmation that missing temporal precedence is the bottleneck: one recency rule opens checking (99%), exposure (83%), and adoption (97%). However, it requires callers to anticipate staleness and leaves GPT-5.4 mini at 5%.',
            models: [
                { name: 'Sonnet 5.5', val: 96 },
                { name: 'Fable 5.2', val: 94 },
                { name: 'Opus 5.5', val: 94 },
                { name: 'Haiku 5.5', val: 95 },
                { name: 'GPT-6.2 Sol', val: 98 },
                { name: 'GPT-5.4 mini', val: 5 }
            ]
        },
        {
            id: 'push-pull',
            cat: 'Channel Control',
            catClass: '',
            name: 'Push vs. Pull (Opus 5.5)',
            kicker: 'CHANNEL ASYMMETRY · 160 PAIRED RUNS/ARM (OPUS 5.5)',
            delta: 'Push 95% vs. Pull 14% (Δ +81 [+75, +86]*)',
            deltaClass: 'is-pos',
            acc: 95, checked: 67, exposed: 100, adopted: 95,
            precedence: true,
            diffLabel: 'Channel Delivery Test (Opus 5.5 Interleaved Batch)',
            diffText: 'Push pastes the updated log lines into the user prompt WITHOUT oracle\'s "use these directly" directive; 99% of Push runs still open the stale PROJECT_STATE.md.',
            finding: 'Reveals sharp prompt-channel authority: delivery in the user prompt alone jumps accuracy from 14% (Pull) to 95% (Push), nearly matching Oracle (96%, +2 pts [−3, +7]), even while the stale summary remains open in 99% of runs.',
            models: [
                { name: 'Pull (Opus)', val: 14 },
                { name: 'Push (Opus)', val: 95 },
                { name: 'Oracle (Opus)', val: 96 },
                { name: 'nohist (All)', val: 0 }
            ]
        }
    ];

    var DOMAINS_DATA = [
        { sid: 's3',  sector: 'Legal & Policy',   en: 'Contract Clause Extraction',      zh: '合同关键条款抽取',       unit: 'pages (页)',      corpus: 'v3 → v3.1 (540)',  task: 'Extract effective dates, terms, liquidated damages, and jurisdiction clauses into structured fields.' },
        { sid: 's11', sector: 'Legal & Policy',   en: 'Patent-Claim Screening',          zh: '专利权利要求初筛',       unit: 'claims (项)',     corpus: 'v11 → v11.2 (1520)', task: 'Screen independent patent claims for classification codes and obvious novelty obstacles.' },
        { sid: 's13', sector: 'Legal & Policy',   en: 'Tender Compliance Review',        zh: '招投标文件合规检查',     unit: 'certificates (份)', corpus: 'v13 → v13.1 (760)', task: 'Verify qualification documents in tender bids for completeness, validity, and disqualification risk.' },
        { sid: 's15', sector: 'Legal & Policy',   en: 'Legal-Judgment Issue Extraction', zh: '裁判文书争议焦点抽取',   unit: 'passages (处)',   corpus: 'v15 → v15.2 (1180)', task: 'Extract disputed legal issues and judicial findings from court ruling reasoning sections.' },

        { sid: 's7',  sector: 'Health & Science', en: 'Medical-Claims Auditing',         zh: '医保理赔单据审核',       unit: 'items (项)',      corpus: 'v6 → v6.1 (1860)',  task: 'Audit medical insurance claim item lists against formulary coverage and flag claims for manual review.' },
        { sid: 's12', sector: 'Health & Science', en: 'Adverse-Drug-Event Grading',      zh: '药品不良事件报告分级',   unit: 'paragraphs (段)', corpus: 'v12 → v12.3 (2060)', task: 'Grade clinical severity of adverse drug event narratives and trigger expedited regulatory reporting.' },
        { sid: 's4',  sector: 'Health & Science', en: 'Manuscript Triage',               zh: '论文投稿初筛',           unit: 'words (词)',      corpus: 'v4 → v4.2 (960)',   task: 'Screen academic submission abstracts and introductions for scope fit and area-chair routing.' },
        { sid: 's20', sector: 'Health & Science', en: 'Scientific Dataset Metadata',     zh: '科研数据集元数据补全',   unit: 'sections (章)',   corpus: 'v20 → v20.2 (940)', task: 'Complete license, collection protocol, and sample-size metadata fields from dataset documentation.' },

        { sid: 's5',  sector: 'Tech & Web',       en: 'Security-Alert Prioritization',   zh: '安全告警分级',           unit: 'entries (条)',    corpus: 'v7 → v7.3 (1480)',  task: 'Grade SOC alert log snippets and asset metadata for severity tier and immediate on-call escalation.' },
        { sid: 's14', sector: 'Tech & Web',       en: 'App-Store Feedback Categorization', zh: '应用商店反馈归类',     unit: 'sentences (句)',  corpus: 'v14 → v14.5 (4100)', task: 'Classify user feedback into crash, latency, UX, or billing buckets and decide issue-ticket creation.' },
        { sid: 's18', sector: 'Tech & Web',       en: 'Subtitle Quality Inspection',     zh: '字幕质量检查',           unit: 'cues (轴)',       corpus: 'v18 → v18.2 (1640)', task: 'Inspect episode subtitle timelines and translations for mistranslation, duration overflow, and line breaks.' },
        { sid: 's21', sector: 'Tech & Web',       en: 'Web Accessibility Auditing',      zh: '网页无障碍问题检查',     unit: 'elements (元素)', corpus: 'v21 → v21.3 (1700)', task: 'Audit DOM structure and copy for WCAG accessibility violations and generate remediation guidance.' },

        { sid: 's2',  sector: 'Enterprise & Ops', en: 'Customer-Ticket Routing',         zh: '客服工单自动分类',       unit: 'chars (字)',      corpus: 'v2 → v2.1 (720)',   task: 'Read customer support ticket text and attachment summaries to assign queues and escalation flags.' },
        { sid: 's8',  sector: 'Enterprise & Ops', en: 'Resume–Job Matching',             zh: '简历岗位匹配',           unit: 'sections (段)',   corpus: 'v8 → v8.3 (3200)',  task: 'Evaluate work-experience sections against job descriptions to score fit and first-round interview advancement.' },
        { sid: 's10', sector: 'Enterprise & Ops', en: 'Earnings-Call Summarization',     zh: '财报电话会纪要要点抽取', unit: 'segments (段)',   corpus: 'v10 → v10.4 (880)', task: 'Extract forward guidance, risk disclosures, and Q&A takeaways from earnings-call transcripts.' },
        { sid: 's16', sector: 'Enterprise & Ops', en: 'Supply-Chain Anomaly Detection',  zh: '供应链异常订单识别',     unit: 'records (条)',    corpus: 'v16 → v16.3 (5200)', task: 'Inspect fulfillment event streams to detect anomalous orders and trigger shipment holds.' },

        { sid: 's6',  sector: 'Media & Content',  en: 'Product-Review Annotation',       zh: '商品评论质量标注',       unit: 'chars (字)',      corpus: 'v5 → v5.2 (2400)',  task: 'Annotate e-commerce product reviews and image captions for helpfulness and quality dimensions.' },
        { sid: 's9',  sector: 'Media & Content',  en: 'News Fact-Checking Triage',       zh: '新闻线索事实核查',       unit: 'citations (处)',  corpus: 'v9 → v9.2 (1340)',  task: 'Assess news tips and cited sources for verifiability and dispatch to specialized fact-check desks.' },
        { sid: 's17', sector: 'Media & Content',  en: 'Homework Grading',                zh: '作业自动批改',           unit: 'steps (步)',      corpus: 'v17 → v17.1 (2880)', task: 'Verify step-by-step math solutions, assign rubric deductions, and flag edge cases for teacher review.' },
        { sid: 's19', sector: 'Media & Content',  en: 'Map Point-of-Interest Correction', zh: '地图兴趣点纠错',        unit: 'reports (则)',    corpus: 'v19 → v19.4 (6400)', task: 'Evaluate crowd-reported POI edits to decide attribute updates versus dispatching field verification.' }
    ];

    function initExplorer() {
        var shell = document.querySelector('.explorer-shell');
        if (!shell) return;

        /* Mode tabs */
        var modeTabs = shell.querySelectorAll('.explorer-mode-tab');
        var panels = shell.querySelectorAll('.explorer-panel');
        modeTabs.forEach(function (tab) {
            tab.addEventListener('click', function () {
                var target = tab.getAttribute('data-panel');
                modeTabs.forEach(function (t) {
                    var active = t === tab;
                    t.classList.toggle('is-active', active);
                    t.setAttribute('aria-selected', active ? 'true' : 'false');
                });
                panels.forEach(function (p) {
                    p.classList.toggle('is-active', p.id === target);
                });
            });
        });

        /* Panel 1: Arms selector */
        var listEl = document.getElementById('arm-selector-list');
        var detailEl = document.getElementById('arm-detail-card');
        if (listEl && detailEl) {
            listEl.innerHTML = ARMS_DATA.map(function (arm, idx) {
                return '<button type="button" class="arm-btn' + (idx === 5 ? ' is-active' : '') + (arm.precedence ? ' is-precedence' : '') + '" data-arm="' + arm.id + '">' +
                    '<span class="arm-btn-left">' +
                        '<span class="arm-btn-cat ' + arm.catClass + '">' + arm.cat + '</span>' +
                        '<span class="arm-btn-name">' + arm.name + '</span>' +
                    '</span>' +
                    '<span class="arm-btn-acc">' + arm.acc + '%</span>' +
                '</button>';
            }).join('');

            function renderArm(armId) {
                var arm = ARMS_DATA.filter(function (a) { return a.id === armId; })[0] || ARMS_DATA[5];
                var gaugeClass = arm.precedence ? 'is-teal' : (arm.acc === 0 ? 'is-brick' : '');
                var barsHtml = arm.models.map(function (m) {
                    var color = arm.precedence ? 'var(--teal)' : (m.val === 0 ? 'var(--brick)' : 'var(--accent)');
                    return '<div class="arm-model-row">' +
                        '<span class="arm-model-name">' + m.name + '</span>' +
                        '<span class="arm-model-track"><i style="width:' + m.val + '%;background:' + color + '"></i></span>' +
                        '<span class="arm-model-val">' + m.val + '%</span>' +
                    '</div>';
                }).join('');

                detailEl.innerHTML =
                    '<div class="arm-detail-top">' +
                        '<div>' +
                            '<span class="arm-detail-kicker ' + (arm.precedence ? 'is-teal' : '') + '">' + arm.kicker + '</span>' +
                            '<h3 class="arm-detail-title">' + arm.name + '</h3>' +
                        '</div>' +
                        '<span class="arm-delta-pill ' + arm.deltaClass + '">' + arm.delta + '</span>' +
                    '</div>' +
                    '<div class="arm-diff-box"><span class="diff-label">' + arm.diffLabel + '</span>' + arm.diffText + '</div>' +
                    '<div class="arm-gauges">' +
                        '<div class="arm-gauge ' + gaugeClass + '"><span class="arm-gauge-label">Accuracy</span><strong class="arm-gauge-val">' + arm.acc + '%</strong><div class="arm-gauge-bar"><i style="width:' + arm.acc + '%"></i></div></div>' +
                        '<div class="arm-gauge ' + gaugeClass + '"><span class="arm-gauge-label">Checked Logs</span><strong class="arm-gauge-val">' + arm.checked + '%</strong><div class="arm-gauge-bar"><i style="width:' + arm.checked + '%"></i></div></div>' +
                        '<div class="arm-gauge ' + gaugeClass + '"><span class="arm-gauge-label">Exposed</span><strong class="arm-gauge-val">' + arm.exposed + '%</strong><div class="arm-gauge-bar"><i style="width:' + arm.exposed + '%"></i></div></div>' +
                        '<div class="arm-gauge ' + gaugeClass + '"><span class="arm-gauge-label">Adopted</span><strong class="arm-gauge-val">' + arm.adopted + '%</strong><div class="arm-gauge-bar"><i style="width:' + arm.adopted + '%"></i></div></div>' +
                    '</div>' +
                    '<p class="arm-finding-text">' + arm.finding + '</p>' +
                    '<div class="arm-models-head"><span>Per-Model Accuracy Breakdown</span><span>20 Domains · 80 Rounds</span></div>' +
                    '<div class="arm-model-bars">' + barsHtml + '</div>';
            }

            renderArm('decision-log');

            listEl.querySelectorAll('.arm-btn').forEach(function (btn) {
                btn.addEventListener('click', function () {
                    listEl.querySelectorAll('.arm-btn').forEach(function (b) { b.classList.remove('is-active'); });
                    btn.classList.add('is-active');
                    renderArm(btn.getAttribute('data-arm'));
                });
            });
        }

        /* Panel 2: Domains filter & search */
        var domainsGrid = document.getElementById('domains-grid');
        var sectorBtns = shell.querySelectorAll('.sector-pill');
        var searchInput = document.getElementById('domain-search-input');
        var currentSector = 'all';

        function renderDomains() {
            if (!domainsGrid) return;
            var q = (searchInput ? searchInput.value : '').trim().toLowerCase();
            var filtered = DOMAINS_DATA.filter(function (d) {
                var sectorOk = currentSector === 'all' || d.sector === currentSector;
                var qOk = !q ||
                    d.sid.toLowerCase().indexOf(q) !== -1 ||
                    d.en.toLowerCase().indexOf(q) !== -1 ||
                    d.zh.toLowerCase().indexOf(q) !== -1 ||
                    d.task.toLowerCase().indexOf(q) !== -1 ||
                    d.sector.toLowerCase().indexOf(q) !== -1;
                return sectorOk && qOk;
            });

            if (!filtered.length) {
                domainsGrid.innerHTML = '<div style="grid-column:1/-1;padding:2rem;text-align:center;color:var(--text-secondary);font-size:0.88rem;">No matching benchmark domains found.</div>';
                return;
            }

            domainsGrid.innerHTML = filtered.map(function (d) {
                return '<article class="domain-item-card">' +
                    '<div class="domain-item-top">' +
                        '<span class="domain-sid">' + d.sid.toUpperCase() + ' · 80 ROUNDS</span>' +
                        '<span class="domain-sector-tag">' + d.sector + '</span>' +
                    '</div>' +
                    '<h4>' + d.en + '</h4>' +
                    '<div class="domain-zh-name">' + d.zh + '</div>' +
                    '<p>' + d.task + '</p>' +
                    '<div class="domain-item-meta"><span>Unit: ' + d.unit + '</span><span>' + d.corpus + '</span></div>' +
                '</article>';
            }).join('');
        }

        if (domainsGrid) {
            renderDomains();
            sectorBtns.forEach(function (btn) {
                btn.addEventListener('click', function () {
                    sectorBtns.forEach(function (b) { b.classList.remove('is-active'); });
                    btn.classList.add('is-active');
                    currentSector = btn.getAttribute('data-sector');
                    renderDomains();
                });
            });
            if (searchInput) {
                searchInput.addEventListener('input', renderDomains);
            }
        }
    }

    /* ---- 6. Subtle Ambient Paper Orbs Canvas ----------------------------- */
    function initAmbientCanvas() {
        var canvas = document.getElementById('ambient-canvas');
        if (!canvas) return;
        if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        var ctx = canvas.getContext('2d');
        if (!ctx) return;

        var w = 0, h = 0, rafId = null;
        var orbs = [
            { x: 0.16, y: 0.18, r: 320, vx: 0.00014, vy: 0.00011, color: 'rgba(154, 64, 56, 0.055)' },
            { x: 0.84, y: 0.22, r: 370, vx: -0.00012, vy: 0.00015, color: 'rgba(44, 65, 92, 0.055)' },
            { x: 0.52, y: 0.76, r: 340, vx: 0.00010, vy: -0.00012, color: 'rgba(15, 134, 128, 0.042)' }
        ];

        function resize() {
            w = canvas.width = window.innerWidth;
            h = canvas.height = window.innerHeight;
        }

        function step() {
            if (document.hidden) {
                rafId = requestAnimationFrame(step);
                return;
            }
            ctx.clearRect(0, 0, w, h);
            for (var i = 0; i < orbs.length; i++) {
                var o = orbs[i];
                o.x += o.vx;
                o.y += o.vy;
                if (o.x < 0.05 || o.x > 0.95) o.vx *= -1;
                if (o.y < 0.05 || o.y > 0.95) o.vy *= -1;
                var cx = o.x * w, cy = o.y * h;
                var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, o.r);
                g.addColorStop(0, o.color);
                g.addColorStop(1, 'rgba(244, 242, 239, 0)');
                ctx.fillStyle = g;
                ctx.beginPath();
                ctx.arc(cx, cy, o.r, 0, Math.PI * 2);
                ctx.fill();
            }
            rafId = requestAnimationFrame(step);
        }

        resize();
        window.addEventListener('resize', resize, { passive: true });
        rafId = requestAnimationFrame(step);
    }

    /* ---- Boot ------------------------------------------------------------ */
    document.addEventListener('DOMContentLoaded', function () {
        initCopyButtons();
        initBlogScroll();
        initTraceToggles();
        initLightbox();
        initExplorer();
        initAmbientCanvas();
    });
})();
