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

## Price and value posts (about 30% of posts)
**Monday and Thursday** (Sydney) are price/value posts, so about 2 in 7 posts are about cost and the all-in-one service. They cycle through `price_cycle` in state/rotation.json: **price → included → price → bignum → …**
- `price` (inspired by bold ad layouts): white/lilac background, big gradient headline that calls out the sector ("Real estate\nagencies,"), a soft-lilac second headline with ONE word in *asterisks* rendered as bold purple capitals ("paying for AML\nin *pieces*?"), two 3D `icons` from assets/icons (coin, receipt, money_bag, abacus, money_with_wings, package, puzzle_piece, balance_scale, shield, key, locked, magnifying_glass_tilted_left, clipboard, light_bulb, bar_chart, house), a 1–2 line `sub` plus a bold `sub_bold` line, and a dark `cta` bar ("See plans at amlsmartguard.com.au").
- `included`: "One fee.\n*All of this.*" checklist of 4–5 short inclusions (each under ~36 characters), a `price` line and a `note` line, plus the CTA bar.
- `bignum` for a price point, e.g. number "$349", unit "a month", sub "for checks, monitoring, training\nand a team that investigates alerts."
**Angles to rotate:** one monthly price instead of paying for AML in pieces; what's included (platform + compliance team + screening + monitoring + training); no upfront fees, no surprise charges; Flex plan from $99/month for low-volume firms; "compare what your AML fee actually covers"; the cost of doing it in-house (staff time) vs a managed service.
**Rules for price claims (Australian Consumer Law – claims must not mislead):**
- Prices and inclusions come ONLY from amlsmartguard.com.au, re-checked on the day (WebFetch the home page). Use the exact figure and wording ("From $349 a month"). The site doesn't say whether prices include GST, so don't say "inc GST"; the caption ends with "Prices as listed on amlsmartguard.com.au."
- Never name or picture a competitor.
- Don't say "cheaper", "cheapest", "lowest price" or "better than other providers" unless `price_comparison_basis` in state/rotation.json holds evidence supplied by the owner (e.g. a dated price comparison). Until then use value framing that is true on its own: one price, all-in-one, no upfront fees, no surprise charges, compare what your fee covers.
- "All-in-one" is fine: the website describes "One Platform. One Service. One Solution."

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
