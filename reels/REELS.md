# AML Smart Guard daily Reel guide

One finished Reel a day, published through Buffer to the **Reels tab only** (`shouldShareToFeed: false`: never the main grid).
Style: lively, fast, text-driven, real stock footage, synthesised music and sound effects, **no voiceover**.

## 1. What makes a Reel perform (research, 5 Dec 2026)
- Instagram ranks Reels mainly on watch time, likes per reach and sends per reach (DM shares). Sends matter most for reaching non-followers.
- Viewers decide in about 1-2 seconds. The best hook in 2026 samples was an on-screen text claim, then a relatable scenario.
- 15-30 s performs best. Aim for 24-30 s.
- Build every Reel from these parts:
  1. Hook text visible from frame 0 (never fade it in), with a pill label naming the format (MYTH, FAQ, AUSTRAC UPDATE, POV, PRODUCT, PLOT TWIST...).
  2. A recognisable format (myth vs fact, FAQ, expectation vs reality, POV, A or B, pop quiz, "things nobody tells you", "3 questions").
  3. Fast pace: a new shot every 1.3-2.6 s (the renderer adds a punch-in zoom on each cut), one big reveal moment with `flashes` + `shakes`, lists that stack one row at a time.
  4. Every line on screen, short (max ~12 words per `big` scene, 2.5-3 s each), one or two *highlighted* words.
  5. A payoff near the end that the hook promised; ideally echo the opening line.
  6. An interaction prompt with a one-character answer (comment a number, A or B, true or false) using the `poll` scene.
  7. A share prompt in the `end` scene ("Send this to the [role] who...").

## 1b. Competitor learnings (a competitor's paid Reel, reviewed 6 Dec 2026)
It was an all-motion-graphics ad: white/lilac canvas, one brand purple, a 3D mascot and 3D icons, kinetic type with a small icon inline, then a step-by-step "check" in an app-style card (progress bar, "Step 4 of 6", sliders and inputs), a result number that counts up, a confetti burst, and an end card that loops. The hook spoke to a specific moment of regret for people who already have a provider ("rushed it in July").
Borrow: the switcher hook aimed at businesses that already set up AML; the interactive "check" that walks through steps and ends on a result; count-up numbers + confetti as the payoff; clean light canvas for UI moments; one simple ask.
Don't borrow: prices, savings figures or any cost comparison (we never mention pricing), the competitor's wording, mascot or names. Never name or picture the competitor.
Our version is the **Coverage Check** (see `examples/coverage_check.json`): hook over real footage, then light canvas, 6 quiz steps "Who runs X? My team / My provider" (label EXAMPLE ANSWERS), score "Your team still runs 4/6", then "With AML Smart Guard 6/6 — we run the full chain as a managed service" with confetti, one footage beat, end card asking viewers to comment their score. Every step must be inside the approved full chain (ID checks, business and owner checks, sanctions/PEP screening, ongoing monitoring, investigating alerts, escalation support). Variants: "Program health check" (is your program current, trained staff, records findable, compliance officer named, alerts reviewed, evidence kept) as an insights/FAQ Reel with no product claim until the end.
Use a light-canvas check Reel about once a week (on a product or captivating day); keep the rest real-footage formats.

## 2. Content mix and sector
Read `reels/state/reels.json`. Today's content type is `content_cycle[next_index]`; advance `next_index` (wrap around) after publishing.
- **myth_vs_fact**: one common misunderstanding for the sector, struck through, then a FACT stamp and 2-4 rows. Facts about obligations must come from AUSTRAC or legislation.
- **product**: one thing AML Smart Guard does, as a process or a POV scenario, using only approved wording (section 4).
- **insights**: the freshest relevant AUSTRAC / Tranche 2 / sector news (last 7 days, widen to 30), then what a registered business should do. If nothing new, a practical evergreen topic.
- **faq**: a question people really ask ("Do I need to enrol?", "Who investigates alerts?", "What does ongoing monitoring mean?", "What records do I keep?"), answered in 2-3 short beats. Obligations from AUSTRAC/legislation; how we work from the approved wording or amlsmartguard.com.au.
- **captivating**: a fun relatable format: expectation vs reality, POV, A or B, pop quiz, "things nobody tells you about...", "rate your AML set-up 1-5". Still accurate and on-brand.
If AUSTRAC published something important in the last 48 hours (new guidance, enforcement action, deadline), make today an insights Reel without advancing the cycle.
**Sector:** ONE per Reel: real estate, accounting or legal, at random but never the same as the previous Reel. Hook, examples, footage, poll wording, end line and hashtags all fit that sector (agents/open homes/buyers; accountants/companies and trusts/client money; lawyers/conveyancing/trust accounts/matters).
Don't repeat a topic, myth, question or hook from the last 21 days of `history`.

## Working with George (Reels) – shared content board
Geoff makes the daily feed posts; George makes the Reels (Reels tab, every other day, see reels/REELS.md). We share `state/content_board.json`.
- **Before planning:** read the board, `reels/state/reels.json` history and `state/rotation.json` history for the last 14 days. Don't repeat a topic, myth, question or hook the other has used in that time, unless you deliberately take a different angle on big AUSTRAC news.
- **Sector:** run `python3 tools/pick_sector.py feed` (Geoff) or `python3 tools/pick_sector.py reel` (George). It never repeats your own last sector and, where possible, avoids the sector the other posted today or yesterday.
- **Notes:** read the latest note addressed to you. Use a suggestion only if it fits today's slot and all the rules; otherwise leave it for later.
- **After publishing:** append one entry {date, by ("Geoff" or "George"), channel ("feed" or "reel"), sector, format, topic, hook, note}. The note is one short line to the other producer: a hand-off idea (e.g. "This myth would make a good POV Reel"), what's coming next, or what to avoid. Keep the last 40 entries.
- **Git:** both of us push to main, so run `git pull --rebase origin main` just before pushing.

## 3. Footage
- Real Pexels clips only. Search with WebSearch `allowed_domains: ["pexels.com"]` (e.g. "pexels video accountant office desk vertical"), take the numeric id from the result URL, download with
  `python3 -I reels/toolkit/fetch_clip.py ID ID ... --out <work>/clips`. Ids printing "no variant reachable" can't be fetched; pick others.
- Each shot must literally show what its line is about (an agent with buyers, an accountant at a desk, a law office, a team working, a screen with a chart, someone stressed).
- Reject: readable screens/documents/signs, logos or brand names, US flags/dollars/forms, anyone looking or talking to camera, anyone who reads as a suspect or a criminal, public figures, masks, police/uniforms. Scrub the frames you use at full size.
- Prefer clips not used in the last 5 Reels (`clips` in history). Landscape 2560x1440 crops well (`fx` 0-1 picks the horizontal crop); 1920x1080 only for short beats.
- Proven clips: 7646611, 7817209, 8814190, 7347595 (real estate with clients), 8632594 (woman at laptop), 5717284 (woman reviewing, fx 0.42), 6558514 (chart screen, fx 0.30), 8141182 (team over laptop), 7792232 (head in hands, 1080p), 6563807 (team at table, fx 0.42), 7687773 (two colleagues).

## 4. Facts, claims and compliance
- Plain Australian English, calm and practical, general information only. No fearmongering, no penalty figures, never imply a fine is likely, one red flag never proves wrongdoing.
- Tranche 2 started 1 July 2026 and the enrolment deadline has passed: messaging is about what a registered business keeps doing (enrolment, an AML/CTF program, running it, evidence it works).
- Facts about the law or AUSTRAC: WebFetch the primary source (austrac.gov.au, legislation.gov.au, ag.gov.au) and record URL, publication date and date checked. Commentary can only support "reports say".
- AML Smart Guard approved wording only: "runs the full chain as a managed service, from ID and business checks to monitoring, alert review and escalation support"; "so your team isn't sorting alerts alone"; our own Line 1 and Line 2 compliance team investigates alerts; our AML Compliance Team handles business (KYB) and beneficial owner checks; "One Platform. One Service. One Solution."; powered by LexisNexis Risk Solutions; customer screening (sanctions, PEP, adverse media), ongoing monitoring, staff training, dedicated support. Anything else only if it is on amlsmartguard.com.au today.
- Never mention pricing, fees or plan names. Never name, picture or criticise a competitor; no "better/cheaper/fastest/only" claims.

## 5. Build with `reels/toolkit/viral_reel.py`
Work in a folder outside the repo (e.g. `~/reels/<date>/`) with `clips/` inside, write `spec.json`, then:
`python3 -I <repo>/reels/toolkit/viral_reel.py frames spec.json T1 T2 ...` (PNG previews in `work/`) and `... render spec.json` (about 1 minute; prints QC and writes `qc_sheet.png`).
Look at frames at the hook (t=0), the reveal, every cut and every text change: no text over faces, nothing cut off, highlights read well, no unwanted footage. Text must stay inside x 65-1015 and y 250-1500; below y 950 keep it left of Instagram's icon column (use `cx` 490 and `max_w` 820).

Spec (times in seconds; see `examples/`):
- top level: `out`, `duration` (24-30), `clips_dir`, `tag_until` (hide the small top tag when the end card starts), `flashes` [t], `shakes` [{at, dur, amp}], `music` {bpm, drop (the reveal time), calm_from, calm_until (quiet bed under the poll)}.
- `shots`: [{start, clip, src0, fx?, fy?, zoom [from,to], punch? (default true), blur? (time it blurs, for poll/end)}], or {start, bg: "light"} for the light lilac canvas (no footage; use `dark: true` on big/end scenes there).
- scenes (`kind`, `at`, `until`):
  - `ev`: hook. `label` (pill text), `label_style` "purple" or default white, optional `top` line, `big` (supports *highlight*), `size` (128 default; 110 for 2 lines), optional `sub`, optional `strike_at` (strikes the big text: use for myths/expectations). Visible from frame 0.
  - `reality`: reveal. `label` (stamp text: REALITY, FACT, ANSWER...), `out_at`, `rows_y`, `items` [[time, text, optional label]] (up to 5 rows).
  - `big`: word-pop text. `text`, `size`, `y`, `cx`, `max_w`, optional `small` line above, optional `text2` + `text2_at` + `size2`.
  - `poll`: `kicker`, `question`, `q_at`, `items` (strings, or [label, text] for A/B), `items_at`, `box_at`, `box_label`, `word` (what gets typed), `type_at`, `type_until`, `post_at`.
  - `end`: `text` (share prompt), `logo_at`, optional `sub` (default amlsmartguard.com.au), `dark` on a light shot.
  - `check` (light shot): `title` pill, `y`, `steps` [{at, tap_at, pick (0 or 1), label, q, options? (default ["My team","My provider"])}]; about 1.9 s per step.
  - `score` (light shot): `label`, `from`, `to`, `of` (e.g. "/6"), `count_dur`, `line`, optional `note`, `confetti_at` (999 for none).

## 6. Publish
1. Copy the mp4 to `reels/AMLSG_Reel_<date>_<short-title>.mp4` in the repo; append today's entry to `reels/state/reels.json` history {date, content_type, format, sector, topic, hook, clips, hashtags, sources, url} and advance `next_index`; commit and push (see the daily task for the commit identity).
2. Video URL: `https://raw.githubusercontent.com/christopherwilkins82/Amlsmartguard/main/reels/<file>` (check it returns 200 before posting).
3. Buffer `create_post`: channelId of @amlsmartguard, `schedulingType` "automatic", `mode` "shareNow", text = caption, assets [{video:{url, metadata:{thumbnailOffset: 1500}}}], `metadata.instagram` {type "reel", shouldShareToFeed **false**}.
4. Caption: first line = plain search keyword for the sector ("AML compliance for accountants: ..."), 2-4 short sentences, the poll question again ("Comment 1-5 below"), CTA "Message us for a walkthrough", then EXACTLY 5 hashtags: #AMLSmartGuard + 1 core AML tag (#AMLCTF #AUSTRAC #AMLCompliance #Tranche2 #KYC #CustomerDueDiligence) + 2 sector tags (real estate: #RealEstateAustralia #AustralianRealEstate #RealEstateAgentsAustralia; accounting: #AccountingAustralia #AustralianAccountants #CharteredAccountants #SmallBusinessAustralia; legal: #AustralianLawyers #LawFirmAustralia #LegalPractice #Conveyancing) + 1 series tag (#MythVsFact #AMLFAQ #ComplianceTips #AUSTRACUpdate) or a second core tag.
5. If any claim isn't backed by a primary source or the approved wording, do NOT publish: `create_post` with `saveToDraft: true` and tell the owner what needs approving.
6. Wait about a minute, `get_post` to confirm status "sent" and get the Instagram link; record it in history.
