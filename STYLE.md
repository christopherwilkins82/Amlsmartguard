# AML Smart Guard Instagram post style

Every feed post is 1080x1350 and rendered with `tools/post_engine.py` so it matches the existing grid. The renderer automatically applies the brand look: purple/warm colour grade and purple-tinted fades on photos, warm gradient with lilac glow on light posts, glowing network nodes on purple posts, and fine film grain on everything.

## Rotation (alternate colour and imagery)
The grid repeats a four-post cycle:

1. **purple** – deep violet gradient, glowing bottom-right, faint network globe, white type
2. **photo** – full-bleed photograph related to the topic (category rotates: people / place / detail / nature)
3. **light** – warm off-white (#F6EFEB), faint lilac network globe, deep purple type
4. **photo** – the other photo subject

So: purple → photo → light → photo → purple …
`state/rotation.json` records the style history and `photo_history`. Read it to pick the next post and update it after publishing.

## Content themes and weekly plan
| Day (Sydney) | Theme | Format |
|---|---|---|
| Monday | **Value** (see "Cost and value posts") | standard rotation |
| Tuesday | follows the format in `bold_cycle`: bignum → **Differentiator** (a verified figure, e.g. "60 seconds" ID check), myth → **Myth vs fact**, carousel → **FAQ** (3 questions, one per slide) | grid concept |
| Wednesday | **News & AUSTRAC updates** for the day's sector (fallback: practical compliance scenario) | standard rotation |
| Thursday | **Value** | grid concept from `value_cycle` |
| Friday | **Red Flag Friday** | redflag |
| Saturday | alternates via `weekend_cycle.saturday`: **What they don't tell you** ↔ **Differentiator** | standard rotation |
| Sunday | alternates via `weekend_cycle.sunday`: **FAQ** ↔ **Myth vs fact** | standard rotation (a myth vs fact on Sunday uses `"style":"myth"`) |
Important AUSTRAC news (new guidance, enforcement action, deadlines) published in the last 48 hours may replace the theme on Wednesday, Saturday or Sunday.

**Variety rule:** never use the same format (style) as any of the previous 3 posts, and never put the same format directly above or below itself in the grid (3 posts apart). If a cycle would break this, skip to the next format in that cycle (or, for standard days, use the other standard style) and leave the skipped one as next.

**Myth vs fact** – a common misunderstanding in the sector and the accurate correction, backed by AUSTRAC or the legislation (e.g. myth "AML is just\nan ID check." / fact "It's checks, *monitoring*,\ntraining and alerts."; myth "Every lawyer is\ncovered by AML/CTF." / fact "Only *designated*\n*services* are.").

**What they don't tell you** – kicker "<SECTOR> • What they don't tell you". A true, general point about AML services that buyers often miss, answered by how AML Smart Guard works. Examples: "Software doesn't\ninvestigate *alerts*." / "People do. Ours is a Line 1\nand Line 2 compliance team."; "An ID check isn't\nyour whole *program*."; "Your program still\nneeds *running*." The point must be true of AML services in general – never claim or imply that a particular provider, or "other providers", hides things, does something badly or lacks a feature. Never name or picture a competitor.

**Differentiators** – what makes AML Smart Guard different, using ONLY facts from amlsmartguard.com.au (re-check on the day) and the company facts: one platform + one service ("One Platform. One Service. One Solution."); our own Line 1 and Line 2 compliance team investigates alerts; AML Compliance Team handles KYB and beneficial owners; due diligence through to alert triage and investigations; powered by LexisNexis Risk Solutions; workflows designed for Tranche 2 sectors and mapped to AUSTRAC guidance; client ID verification through IDVerse in about 60 seconds; managed onboarding; 24/7 support. No comparisons ("better than", "only provider", "fastest") unless the website itself says so.

**FAQ** – kicker "FAQ • <SECTOR>", headline is the question (ends with ?), sub-line is the short answer. Questions people actually ask: Do I need to enrol? Who investigates alerts? How long does a client ID check take? What does ongoing monitoring mean? Do I need an AML/CTF program before I start? What records do I keep? Answers must come from AUSTRAC/legislation (for obligations) or the website (for how AML Smart Guard works); if unsure, pick another question. Carousel FAQs: cover "*3 questions*\nwe hear from\n<sector>.", one Q&A per slide (title = question, body = answer).

## Cost and value posts (about 30% of posts) – content only
**Monday and Thursday** (Sydney) are cost/value posts, so about 2 in 7 posts talk about the cost of doing AML and the value of an all-in-one managed service. They use the existing designs only:
- **Monday:** whatever the standard rotation says is next (purple / photo / light / split).
- **Thursday:** a grid-concept format, cycling through `value_cycle` in state/rotation.json: **myth → carousel → split → myth …** (e.g. myth "AML is just\nan ID check." / fact "It's checks, *monitoring*,\ntraining and alerts."; carousel "*5 things*\nyour AML service\nshould cover." with one slide per inclusion; split with a value headline over a sector photo).
**Never mention pricing:** no dollar amounts, prices, plan names, fees, discounts or "from $…", on the image or in the caption.
**Angles to rotate (written to the day's sector):**
- the hidden cost of piecing AML together from separate tools and providers
- the staff time AML takes when you do it all in-house (checks, monitoring, investigating alerts, record keeping)
- one service, one team, one platform: due diligence through to alert investigations, handled
- what a good AML service should include (screening, KYB and beneficial owners, ongoing monitoring, training, a team that investigates alerts)
- getting back to the work you're paid for: selling, advising, settling matters
- the cost of getting it wrong: rework, gaps and stress, never exaggerated penalties
**Content ideas that work (same designs):**
- "Paying for AML\nin *pieces*?" with sub "Checks, monitoring, training\nand a team. One service."
- "One service.\n*All of this.*" with a checklist (`items`) of 3–5 short inclusions, e.g. KYC, KYB and beneficial owner checks / Sanctions, PEP and media screening / Ongoing transaction monitoring / Staff training / A team that investigates alerts
- Speak to the sector directly in the headline when it fits ("Real estate agencies,\nstill doing AML *in-house*?")
**Optional icons:** standard posts can show up to 2 brand-tinted 3D icons after the headline (`"icons": ["receipt","coin"]`). Available: coin, receipt, money_bag, money_with_wings, abacus, package, puzzle_piece, balance_scale, shield, key, locked, magnifying_glass_tilted_left, clipboard, light_bulb, bar_chart, house, check_mark_button. Use them sparingly (value posts, not every post) and only where they fit; never on photo posts.
**Rules:** don't say "cheaper", "cheapest", "lowest cost" or "better than other providers", and never name or picture a competitor. "All-in-one" and "one platform, one service" are fine – the website describes "One Platform. One Service. One Solution."

## Weekly schedule (bold formats)
The standard rotation (purple → photo → light → photo) runs most days. Two days are special (Sydney time):
- **Friday = Red Flag Friday** (`"style":"redflag"`): one real-world warning sign for today's sector as the headline (e.g. "Cash for\nthe *deposit*?"), a 2-line "what to do" sub ("Pause. Ask why.\nRecord the answer."), footer naming the sector. Highlighted word renders orange. Never imply a red flag proves wrongdoing.
- **Tuesday = bold post**, cycling through `bold_cycle` in state/rotation.json: **bignum → myth → carousel → bignum …**
  - `bignum`: one striking, VERIFIED figure (a date, a day count, a number from an AUSTRAC source) as `number`, a short `unit`, and a 2-line `sub` explaining it. Never invent or round a figure; the source must be primary.
  - `myth`: a common misunderstanding in today's sector (`myth`, faded) and the accurate correction (`fact`, bold, 1–2 key words highlighted). The fact must be backed by AUSTRAC or the legislation.
  - `carousel`: cover headline with a number (`big`), 3 `slides` of {title (highlight one word), body (one sentence)}, plus a CTA slide. Publish all images in order as one Instagram carousel post.
Special posts don't change the standard rotation: work out the next standard style from the history entries whose style is purple, photo or light.

**Photo posts alternate layout:** every second photo post uses `"style":"split"` (photo on top, purple panel below, `tag` pill naming the sector) instead of the full-bleed overlay. Check the last photo-type post in history (photo or split) and use the other one.

## Audience: one sector per post, randomised
Every post speaks to ONE sector: **accounting**, **real estate** or **legal**. Never mix sectors in one post.
Pick it at random, but never the same sector as the previous post in `history`:
`python3 -c "import random,json; h=json.load(open('state/rotation.json'))['history']; last=h[-1].get('audience'); print(random.choice([a for a in ['accounting','real estate','legal'] if a!=last]))"`
Then make everything fit that sector:
- **Kicker** names it: `ACCOUNTING • ...`, `REAL ESTATE • ...`, `LEGAL • ...`
- **Topic and example** come from that sector's real day-to-day work:
  - accounting: setting up companies and trusts, managing client money, source of funds and wealth, beneficial owners behind entities, SMRs
  - real estate: buyer and seller checks, deposits from third parties, buyers using trusts or companies, cash and unusual payment patterns, agency AML programs
  - legal: conveyancing, trust accounts, company and trust formation, privilege and SMRs, client and matter risk assessment
- **News** is used only if it matters to that sector; explain what it means for them specifically.
- **Footer** names it: "Practical AML for accounting firms." / "Practical AML for real estate." / "Practical AML for legal firms."
- **Hashtags** include the sector (#AccountingAustralia, #RealEstateAustralia, #LawFirmsAustralia).
- **Photo** (when a photo post) fits the sector and topic: an accountant's desk, an open home, a law office, keys, a contract, etc.
Record `audience` in each `history` entry.

## Layout (same on every style)
- Logo top-left (white on purple/dark photos, purple on light/light photos)
- Small uppercase kicker with wide tracking, e.g. `REAL ESTATE • CHOOSING AML SUPPORT`, `INDUSTRY UPDATE` + date, `AUSTRAC REPORTING INSIGHT` (optional on photo posts)
- Headline: Instrument Sans, 2–3 short lines, sentence case, ends with a full stop or question mark. Wrap ONE key word in *asterisks* so it renders in brand purple (lilac on dark) – e.g. `It's the *work*,\nnot the title.`
- Accent bar: short #8638EC bar with a faint extension
- Sub-line: max TWO short lines (about 32 characters each). Detail goes in the caption, not on the image
- Thin divider + small footer naming the audience: "Practical AML for real estate." / "…for accounting firms." / "…for legal firms."
- `amlsmartguard.com.au` on purple and light posts (optional on photos)
- "Powered by LexisNexis" pill bottom-left

## Photos: related to the post, never samey
**Relevance first.** The photo must connect to that day's topic, either literally or as a clear metaphor a viewer gets in a second:
- enrolment / first steps -> a path, a doorway, a starting line, keys being handed over
- beneficial ownership / control -> a boardroom table, a chess board, a ship's helm
- source of funds -> a deposit being signed at a table, a bank branch exterior
- record keeping / evidence -> filing cabinets, a notebook and pen, an archive shelf
- property transactions -> Australian homes, a "sold" street scene without readable signs, keys on a table, an apartment interior
Write one line in your notes: "Photo relates because ...". If you can't finish the sentence, pick another photo.

**Variety.** Rotate across four photo categories and don't repeat a category until the others have had a turn (check `photo_history` in state/rotation.json):
1. **people** – professionals or clients at work: meetings, a conversation at a desk, a handshake, someone on a call
2. **place** – architecture and settings: Australian streetscapes, homes, office lobbies, city buildings, interiors
3. **detail** – close-up objects: keys, pens and documents (unreadable), a calculator, hands signing, a coffee beside a file
4. **nature** – landscape metaphors: mist, mountains, desert, coast, forest, sky
Also vary within the series. Against the last 6 photo posts, don't repeat:
- the same scene (e.g. two misty mountains, two women reading papers)
- the same shot type (wide / medium / close-up / overhead / from below)
- the same mood (dark and moody / bright and airy / warm golden / cool blue)
Record each photo in `photo_history` with category, scene, shot, mood and Pexels id.

**Quality rules.**
- Editorial, natural light, calm and premium. People are never shown as suspects or criminals.
- The subject sits on the right; the left 55% must be calm (wall, sky, mist, sand, blurred background) so text reads. `tone` is `dark` for dark photos (white text) and `light` for light photos (purple text). Landscapes may be mirrored with `"flip": true` to put the calm side on the left; never flip people or anything with text.
- The renderer prints a text-area check. If it says TOO BUSY, change `focus_x`, `tone`, `flip` or the photo.
- No readable screens, documents, signs, logos, brand names, flags, currency notes or public figures.
- Source: free Pexels photos (pexels.com). Download with `https://images.pexels.com/photos/<id>/pexels-photo-<id>.jpeg?auto=compress&cs=tinysrgb&h=1800`.

## Spec example
```json
{"style":"photo","photo":"photo.jpg","tone":"light","focus_x":0.2,
 "headline":"Who really\ncalls the shots?","sub":"Beneficial ownership includes control.",
 "footer":"AML for accounting firms","website":false}
```
